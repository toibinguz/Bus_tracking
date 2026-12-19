"""Integration & DoD verification tests for decoupled unidirectional Speed Layer (SQLite WAL)."""

from datetime import datetime
import importlib
import json
import math
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from config.system_config import TZ_HANOI
from modules.eta.serving.dto import BusVehicleDTO, RouteLiveResponse
from modules.eta.serving.serving_service import BusMapServingService
from modules.eta.serving.speed_poller import SpeedLayerPoller
from modules.eta.serving.speed_view_store import SpeedViewStore, SpeedViewSyncer


def _make_live_dto(
    plate: str,
    now_ts: float,
    age_sec: float = 10.0,
    lat: float = 21.0285,
    lng: float = 105.8542,
    speed_kmh: float = 24.0,
    route_id: int = 2,
    direction: int = 0,
    vid: int = 101,
) -> BusVehicleDTO:
    iso = datetime.fromtimestamp(now_ts - age_sec, tz=TZ_HANOI).isoformat()
    return BusVehicleDTO(
        id=vid,
        plate=plate,
        route_id=route_id,
        direction=direction,
        lat=lat,
        lng=lng,
        speed_kmh=speed_kmh,
        raw_speed_kmh=speed_kmh,
        updated_at=iso,
    )


def _pick_route_and_point(svc: BusMapServingService, prefer_both_dirs: bool = False):
    """Pick a real baseline route with shape, stations, and TimBus anchors."""
    fallback = None
    for rid in svc.get_poller_route_ids():
        ok0, anchors0 = svc.get_timbus_anchors(rid, 0)
        ok1, anchors1 = svc.get_timbus_anchors(rid, 1)
        shape0 = svc.get_route_shape(rid, 0)
        stations0 = svc.get_route_stations(rid, 0)
        if ok0 and anchors0 and shape0 and shape0.coordinates and stations0 and stations0.stations:
            mid = shape0.coordinates[len(shape0.coordinates) // 2]
            item = (rid, anchors0[0], float(mid[0]), float(mid[1]))
            if not prefer_both_dirs or (ok1 and anchors1):
                return item
            if fallback is None:
                fallback = item
    if fallback is not None:
        return fallback
    raise AssertionError("No route with TimBus anchors and shape found in Serving DB")


def _corridor_points(coords, count: int = 5):
    pts = [coords[1]]
    idx = 1
    while len(pts) < count and idx + 1 < len(coords):
        a, b = pts[-1], coords[idx + 1]
        d = math.hypot((b[0] - a[0]) * 111320.0, (b[1] - a[1]) * 111320.0 * math.cos(math.radians(a[0])))
        if d < 180.0:
            idx += 1
        elif d > 400.0:
            frac = 250.0 / d
            pts.append((a[0] + frac * (b[0] - a[0]), a[1] + frac * (b[1] - a[1])))
        else:
            pts.append(b)
            idx += 1
    assert len(pts) == count
    return pts


def test_dod1_speed_worker_has_zero_fastapi_or_uvicorn_import():
    """DoD-1: Importing speed_worker must never import fastapi or uvicorn."""
    code = (
        "import sys; "
        "import modules.eta.serving.speed_worker; "
        "bad = [m for m in ('fastapi', 'uvicorn') if m in sys.modules]; "
        "assert not bad, f'Unexpected web imports: {bad}'"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr or res.stdout


def test_dod2_strict_readonly_wal_4_tables_and_prune(tmp_path):
    """DoD-2: Reader enforces mode=ro + never creates DB; WAL commits visible live; 4 tables only."""
    db_path = tmp_path / "nested" / "speed_view.db"
    reader = SpeedViewStore(db_path, read_only=True)
    # Missing view must NOT create file or directory
    assert not db_path.exists()
    assert not db_path.parent.exists()
    assert reader._get_conn() is None

    writer = SpeedViewStore(db_path, read_only=False)
    try:
        conn_w = writer._get_conn()
        assert conn_w is not None
        mode = conn_w.execute("PRAGMA journal_mode").fetchone()[0]
        tables = {
            r[0]
            for r in conn_w.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        assert str(mode).lower() == "wal"
        assert tables == {
            "speed_batches",
            "live_incidents_snapshot",
            "poller_health",
            "store_meta",
        }

        # Actual reader SQLite connection MUST reject DML/DDL
        conn_r = reader._get_conn()
        assert conn_r is not None
        with pytest.raises(sqlite3.OperationalError):
            conn_r.execute(
                "INSERT INTO speed_batches (writer_session_id, kind, route_id, dir_int, observed_epoch, payload_json, created_at) "
                "VALUES ('x', 'busmap_route', 1, 0, 1.0, '[]', 1.0)"
            )
        with pytest.raises(sqlite3.OperationalError):
            conn_r.execute("DELETE FROM speed_batches")
        with pytest.raises(sqlite3.OperationalError):
            reader.save_health("x", 1, {"status": "running"}, 1.0)
        with pytest.raises(sqlite3.OperationalError):
            reader.prune_expired(100.0)

        now_ts = 1_700_000_000.0
        session_id = "sess-wal-ro"

        def write_worker():
            for idx in range(1, 26):
                dto = _make_live_dto("29B-111.11", now_ts + idx, lat=21.02 + idx * 1e-4, vid=idx)
                writer.append_busmap_batch(session_id, 2, 0, now_ts + idx, [dto])
                writer.save_health(
                    session_id,
                    os.getpid(),
                    {"status": "running", "cycle_count": idx, "last_cycle_epoch": now_ts + idx},
                    now_ts + idx,
                )

        def read_worker():
            seen = 0
            last_seq = 0
            db_id = None
            for _ in range(25):
                batches, last_seq, _, db_id, _ = reader.fetch_batches_since(
                    last_seq, session_id, min_epoch=0.0, known_db_id=db_id
                )
                seqs = [b["seq"] for b in batches]
                assert seqs == sorted(seqs)
                seen += len(batches)
            batches, last_seq, _, db_id, _ = reader.fetch_batches_since(
                last_seq, session_id, min_epoch=0.0, known_db_id=db_id
            )
            seen += len(batches)
            return seen

        with ThreadPoolExecutor(max_workers=2) as pool:
            wf = pool.submit(write_worker)
            rf = pool.submit(read_worker)
            wf.result()
            _ = rf.result()

        # Live WAL visibility without recreating reader
        all_batches, end_seq, _, _, _ = reader.fetch_batches_since(0, None, min_epoch=0.0)
        assert [b["seq"] for b in all_batches] == list(range(1, 26))
        assert end_seq == 25

        # Prune older than TTL=10s relative to now_ts + 25
        removed = writer.prune_expired(now_ts + 25, ttl_sec=10.0)
        assert removed > 0
        rem_batches, _, _, _, _ = reader.fetch_batches_since(0, None, min_epoch=0.0)
        assert len(rem_batches) > 0
        assert all(b["observed_epoch"] >= now_ts + 15 for b in rem_batches)
    finally:
        reader.close()
        writer.close()


def test_dod3_live_query_baseline_and_cross_layer_independence(tmp_path, monkeypatch):
    """DoD-3: Replay never alters Serving query decisions; Web focus never alters Speed queries."""
    import modules.eta.serving.serving_service as serving_mod
    from modules.eta.serving.timbus_client import TimBusClient

    probe = BusMapServingService(load_model=False)
    rid, _, _, _ = _pick_route_and_point(probe, prefer_both_dirs=True)
    coords0 = probe.get_route_shape(rid, 0).coordinates
    coords1 = probe.get_route_shape(rid, 1).coordinates
    p0 = coords0[min(2, len(coords0) - 1)]
    p1 = coords1[min(2, len(coords1) - 1)]
    now_ts = datetime(2026, 11, 28, 12, 0, tzinfo=TZ_HANOI).timestamp()

    class _FixedDatetime(datetime):
        current_ts = now_ts

        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(cls.current_ts, tz=tz)

    monkeypatch.setattr(serving_mod, "datetime", _FixedDatetime)

    def _run_serving_scenario(store_for_serving, preload_speed_replay: bool):
        queries = []
        _FixedDatetime.current_ts = now_ts
        svc = BusMapServingService(load_model=False, speed_view_store=store_for_serving)
        if preload_speed_replay:
            assert svc.sync_from_speed_view(now_epoch=now_ts) >= 2

        bm0 = _make_live_dto("29B-777.77", now_ts, age_sec=80.0, lat=float(p0[0]), lng=float(p0[1]), route_id=rid, direction=0, vid=701)
        bm1 = _make_live_dto("29B-777.78", now_ts, age_sec=80.0, lat=float(p1[0]), lng=float(p1[1]), route_id=rid, direction=1, vid=702)

        monkeypatch.setattr(
            serving_mod,
            "fetch_live_vehicles_for_route",
            lambda route_id, direction: (
                queries.append(("busmap", route_id, direction, (), ())),
                RouteLiveResponse(
                    route_id=route_id,
                    direction=direction,
                    count=1,
                    timestamp="t",
                    vehicles=[bm0 if direction == 0 else bm1],
                ),
            )[1],
        )

        def fake_tb(**kw):
            d = kw.get("direction", 0)
            sids = tuple(kw.get("station_ids") or ())
            plates = tuple(kw.get("plates") or ())
            queries.append(("timbus", rid, d, sids, plates))
            pt = p0 if d == 0 else p1
            plate = "29B77777" if d == 0 else "29B77778"
            if plate in plates:
                rec = types.SimpleNamespace(
                    plate=plate, route="", latitude=float(pt[0]), longitude=float(pt[1]), speed_kmh=21.0, fetch_timestamp=_FixedDatetime.current_ts
                )
                return {plate: rec}, len(sids), 0, None
            return {}, len(sids), 0, None

        monkeypatch.setattr(TimBusClient, "query_central_vehicles_with_status", staticmethod(fake_tb))

        # 1) Empty live cache -> calls BusMap & TimBus (both supported dirs)
        r_live1 = svc.get_live_vehicles(rid, 0)
        assert r_live1.count == 1
        # 2) Within TIMBUS_LIVE_CACHE_TTL_SEC (t + 2s) -> skips TimBus identically across modes
        _FixedDatetime.current_ts = now_ts + 2.0
        r_eta = svc.get_station_eta(rid, 0, station_order=2)
        assert r_eta is not None
        return queries

    # Baseline (no external view)
    trace_no_view = sorted(_run_serving_scenario(None, preload_speed_replay=False))
    assert any(q[0] == "timbus" and q[2] == 0 for q in trace_no_view)

    # External mode with empty view
    empty_db = tmp_path / "empty.db"
    w_empty = SpeedViewStore(empty_db, read_only=False)
    r_empty = SpeedViewStore(empty_db, read_only=True)
    try:
        trace_empty_view = sorted(_run_serving_scenario(r_empty, preload_speed_replay=False))
        assert trace_empty_view == trace_no_view
    finally:
        r_empty.close()
        w_empty.close()

    # External mode AFTER replaying Speed timbus_hit + busmap_route for the SAME vehicle 29B77777
    pop_db = tmp_path / "populated.db"
    w_pop = SpeedViewStore(pop_db, read_only=False)
    r_pop = SpeedViewStore(pop_db, read_only=True)
    try:
        bm_prev = _make_live_dto("29B-777.77", now_ts - 5.0, age_sec=10.0, lat=float(p0[0]), lng=float(p0[1]), route_id=rid, direction=0, vid=701)
        tb_prev = types.SimpleNamespace(
            plate="29B77777", route="", latitude=float(p0[0]), longitude=float(p0[1]), speed_kmh=20.0, fetch_timestamp=now_ts - 2.0
        )
        w_pop.append_busmap_batch("sess-p", rid, 0, now_ts - 5.0, [bm_prev])
        w_pop.append_timbus_hit("sess-p", rid, 0, bm_prev, tb_prev, now_ts - 2.0)

        trace_replayed = sorted(_run_serving_scenario(r_pop, preload_speed_replay=True))
        assert trace_replayed == trace_no_view
    finally:
        r_pop.close()
        w_pop.close()

    # Verify Speed Worker queries are identical whether Web is off or Web focused 29B77777
    def _run_worker_cycle(shared_db_path, web_focused_first: bool):
        stale_bm = _make_live_dto("29B-777.77", now_ts + 10.0, age_sec=90.0, lat=float(p0[0]), lng=float(p0[1]), route_id=rid, direction=0, vid=701)
        if web_focused_first:
            w_r = SpeedViewStore(shared_db_path, read_only=True)
            _run_serving_scenario(w_r, preload_speed_replay=False)
            w_r.close()
        sp_store = SpeedViewStore(shared_db_path, read_only=False)
        sp_svc = BusMapServingService(load_model=False)
        queried = []
        poller = SpeedLayerPoller(
            sp_svc,
            poll_interval_sec=45.0,
            stagger_delay_sec=0.0,
            route_fetcher=lambda r_id, d: RouteLiveResponse(
                route_id=r_id, direction=d, count=1 if d == 0 else 0, timestamp="t", vehicles=[stale_bm] if d == 0 else []
            ),
            timbus_fetcher=lambda station_ids, plates, direction=0, timeout=3: (
                queried.append((direction, tuple(station_ids), tuple(plates))),
                ({}, len(station_ids), 0, None),
            )[1],
            incident_fetcher=lambda: (None, None),
            now_fn=lambda: now_ts + 10.0,
            view_store=sp_store,
        )
        poller._service = types.SimpleNamespace(
            get_poller_route_ids=lambda: [rid],
            get_timbus_anchors=sp_svc.get_timbus_anchors,
            get_recent_timbus_plates=sp_svc.get_recent_timbus_plates,
            ingest_speed_layer_vehicles=sp_svc.ingest_speed_layer_vehicles,
            ingest_speed_layer_timbus_hit=sp_svc.ingest_speed_layer_timbus_hit,
            get_route_endpoint_s=sp_svc.get_route_endpoint_s,
            sweep_stale_state=sp_svc.sweep_stale_state,
        )
        try:
            poller.run_once(now_epoch=now_ts + 10.0)
        finally:
            sp_store.close()
        return queried

    q_web_off = _run_worker_cycle(tmp_path / "worker_off.db", web_focused_first=False)
    q_web_on = _run_worker_cycle(tmp_path / "worker_on.db", web_focused_first=True)
    assert q_web_off == q_web_on
    assert q_web_off and "29B77777" in q_web_off[0][2]


def test_dod4_live_priority_over_older_replay_and_gen_reset(tmp_path, monkeypatch):
    """DoD-4: Newer live ping/snapshot preserved over older replay; replay gen-reset never wipes live cache."""
    import modules.eta.serving.serving_service as serving_mod
    from modules.eta.serving.timbus_client import TimBusClient

    db_path = tmp_path / "speed_view.db"
    writer = SpeedViewStore(db_path, read_only=False)
    reader = SpeedViewStore(db_path, read_only=True)
    probe = BusMapServingService(load_model=False)
    rid, _, _, _ = _pick_route_and_point(probe)
    coords = probe.get_route_shape(rid, 0).coordinates
    p1, p2 = coords[1], coords[min(8, len(coords) - 1)]
    now_ts = datetime(2026, 11, 28, 12, 0, tzinfo=TZ_HANOI).timestamp()

    class _FixedDatetime(datetime):
        current_ts = now_ts + 10.0

        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(cls.current_ts, tz=tz)

    monkeypatch.setattr(serving_mod, "datetime", _FixedDatetime)
    svc = BusMapServingService(load_model=False, speed_view_store=reader)
    try:
        live_bus = _make_live_dto("29B-NEW.02", now_ts + 10.0, age_sec=0.0, lat=float(p2[0]), lng=float(p2[1]), route_id=rid, vid=801)
        monkeypatch.setattr(
            serving_mod,
            "fetch_live_vehicles_for_route",
            lambda route_id, direction: RouteLiveResponse(
                route_id=route_id, direction=direction, count=1 if direction == 0 else 0, timestamp="t", vehicles=[live_bus] if direction == 0 else []
            ),
        )
        tb_calls = []

        def fake_tb(**kw):
            tb_calls.append(kw.get("direction"))
            if kw.get("direction") == 0:
                rec = types.SimpleNamespace(
                    plate="29BNEW02", route="", latitude=float(p2[0]), longitude=float(p2[1]), speed_kmh=33.0, fetch_timestamp=now_ts + 10.0
                )
                return {"29BNEW02": rec}, 1, 0, None
            return {}, 1, 0, None

        monkeypatch.setattr(TimBusClient, "query_central_vehicles_with_status", staticmethod(fake_tb))
        r1 = svc.get_live_vehicles(rid, 0)
        assert r1.count == 1
        assert svc._causal._snapshots[(rid, 0)] == (now_ts + 10.0, frozenset({"29BNEW02"}), True)
        calls_after_first = list(tb_calls)

        # Now replay an OLDER batch (T - 5s) with OLD1 + an older TimBus hit for 29BNEW02 at p1
        old_other = _make_live_dto("29B-OLD.01", now_ts + 5.0, age_sec=0.0, lat=float(p1[0]), lng=float(p1[1]), route_id=rid, vid=802)
        old_tb = types.SimpleNamespace(
            plate="29BNEW02", route="", latitude=float(p1[0]), longitude=float(p1[1]), speed_kmh=12.0, fetch_timestamp=now_ts + 2.0
        )
        writer.append_busmap_batch("sess-old", rid, 0, now_ts + 5.0, [old_other])
        writer.append_timbus_hit("sess-old", rid, 0, live_bus, old_tb, now_ts + 2.0)
        assert svc.sync_from_speed_view(now_epoch=now_ts + 12.0) == 2

        # Snapshot and live _tb_last_valid at T+10 MUST be preserved
        assert svc._causal._snapshots[(rid, 0)] == (now_ts + 10.0, frozenset({"29BNEW02"}), True)
        kept_ts, _, kept_dto = svc._tb_last_valid[(rid, 0, "29BNEW02")]
        assert kept_ts == now_ts + 10.0
        assert kept_dto.speed_kmh == 33.0

        # Subsequent live query at T+12 still hits Serving's fresh live cache -> zero extra TimBus call for dir 0
        _FixedDatetime.current_ts = now_ts + 12.0
        r2 = svc.get_live_vehicles(rid, 0)
        assert r2.vehicles[0].telemetry_source == "timbus"
        assert r2.vehicles[0].raw_speed_kmh == 33.0
        assert tb_calls.count(0) == calls_after_first.count(0)
    finally:
        reader.close()
        writer.close()


def test_dod5_bootstrap_macro_speed_restart_and_db_replacement(tmp_path):
    """DoD-5: Bootstrap matches continuous ingest; restart keeps cursor; DB swap resets batches & incidents."""
    db_path = tmp_path / "speed_view.db"
    now_ts = datetime(2026, 11, 28, 12, 0, tzinfo=TZ_HANOI).timestamp()
    writer = SpeedViewStore(db_path, read_only=False)
    reader = SpeedViewStore(db_path, read_only=True)
    restarted_svc = BusMapServingService(load_model=False, speed_view_store=reader)
    continuous_svc = BusMapServingService(load_model=False)
    try:
        rid, _, _, _ = _pick_route_and_point(restarted_svc)
        coords = restarted_svc.get_route_shape(rid, 0).coordinates
        pts = _corridor_points(coords, count=5)

        for i, pt in enumerate(pts):
            obs_t = now_ts + i * 45.0
            dto = _make_live_dto("29B-454.54", obs_t, age_sec=0.0, lat=float(pt[0]), lng=float(pt[1]), speed_kmh=22.0, route_id=rid, vid=301)
            writer.append_busmap_batch("sess-A", rid, 0, obs_t, [dto])
            continuous_svc.ingest_speed_layer_vehicles(rid, 0, [dto], obs_t)

        writer.save_incidents(
            {"fetched_at": "2026-11-28T12:03:00+07:00", "count": 1, "incidents": [{"incident_id": "inc-A"}]},
            now_ts + 180.0,
        )
        writer.save_health("sess-A", 1234, {"status": "running", "cycle_count": 5}, now_ts + 180.0)

        replayed = restarted_svc.sync_from_speed_view(now_epoch=now_ts + 200.0)
        assert replayed == 5
        assert restarted_svc._speed_view_last_seq == 5
        assert restarted_svc._speed_view_session_id == "sess-A"
        assert [i["incident_id"] for i in restarted_svc._live_incidents_raw] == ["inc-A"]
        assert restarted_svc._speed_tracker._history[(rid, 0, "29B45454")] == continuous_svc._speed_tracker._history[(rid, 0, "29B45454")]
        assert restarted_svc._speed_tracker._ema[(rid, 0, "29B45454")] == pytest.approx(continuous_svc._speed_tracker._ema[(rid, 0, "29B45454")])
        assert restarted_svc._speed_tracker._last_win_dt[(rid, 0, "29B45454")] >= 120.0
        assert len(restarted_svc._causal._states[(rid, "29B45454")].observations) == len(continuous_svc._causal._states[(rid, "29B45454")].observations)

        # Normal worker restart on SAME DB: monotonic seq=6 -> replays ONLY [6], does NOT replay 1..5
        dto6 = _make_live_dto("29B-454.54", now_ts + 225.0, age_sec=0.0, lat=float(pts[-1][0]), lng=float(pts[-1][1]), speed_kmh=22.0, route_id=rid, vid=301)
        writer.save_health("sess-A2", 1235, {"status": "running", "cycle_count": 1}, now_ts + 225.0)
        writer.append_busmap_batch("sess-A2", rid, 0, now_ts + 225.0, [dto6])
        assert restarted_svc.sync_from_speed_view(now_epoch=now_ts + 230.0) == 1
        assert restarted_svc._speed_view_last_seq == 6
        assert restarted_svc._speed_view_session_id == "sess-A2"

        # Replace DB with a brand new DB having 7 batches (>= cursor 6) & an OLDER incident snapshot
        prev_db_id = restarted_svc._speed_view_db_id
        writer.close()
        reader.close()
        for ext in ("", "-wal", "-shm"):
            p = db_path.with_name(db_path.name + ext)
            if p.exists():
                p.unlink()

        writer_b = SpeedViewStore(db_path, read_only=False)
        writer_b.save_health("sess-B", 2345, {"status": "running", "cycle_count": 7}, now_ts + 260.0)
        writer_b.save_incidents(
            {"fetched_at": "2026-11-28T12:02:00+07:00", "count": 1, "incidents": [{"incident_id": "inc-B"}]},
            now_ts + 120.0,
        )
        for idx in range(7):
            pt = coords[min(idx + 1, len(coords) - 1)]
            vx = _make_live_dto("29B-666.66", now_ts + 240.0 + idx, age_sec=0.0, lat=float(pt[0]), lng=float(pt[1]), route_id=rid, vid=302)
            writer_b.append_busmap_batch("sess-B", rid, 0, now_ts + 240.0 + idx, [vx])
        assert restarted_svc.sync_from_speed_view(now_epoch=now_ts + 265.0) == 7
        assert restarted_svc._speed_view_last_seq == 7
        assert restarted_svc._speed_view_db_id != prev_db_id
        assert [i["incident_id"] for i in restarted_svc._live_incidents_raw] == ["inc-B"]

        # Replace DB B with DB C containing NO incidents snapshot -> clears inc-B
        writer_b.close()
        reader.close()
        for ext in ("", "-wal", "-shm"):
            p = db_path.with_name(db_path.name + ext)
            if p.exists():
                p.unlink()

        writer_c = SpeedViewStore(db_path, read_only=False)
        writer_c.append_busmap_batch("sess-C", rid, 0, now_ts + 280.0, [dto6])
        assert restarted_svc.sync_from_speed_view(now_epoch=now_ts + 285.0) == 1
        assert restarted_svc._live_incidents_raw == []
        writer_c.close()
    finally:
        reader.close()
        writer.close()


def test_p2_reader_handles_legacy_schema_with_focus_table_and_no_store_meta(tmp_path):
    """Legacy DB missing store_meta and having extra recent_timbus_focus table remains readable."""
    db_path = tmp_path / "legacy_speed_view.db"
    now_ts = datetime(2026, 11, 28, 12, 0, tzinfo=TZ_HANOI).timestamp()

    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;
        CREATE TABLE speed_batches (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            writer_session_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            route_id INTEGER NOT NULL,
            dir_int INTEGER NOT NULL,
            observed_epoch REAL NOT NULL,
            payload_json TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TABLE recent_timbus_focus (
            route_id INTEGER NOT NULL,
            dir_int INTEGER NOT NULL,
            plate_norm TEXT NOT NULL,
            tb_ts REAL NOT NULL,
            PRIMARY KEY (route_id, dir_int, plate_norm)
        );
        CREATE TABLE live_incidents_snapshot (
            singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
            payload_json TEXT NOT NULL,
            fetched_at TEXT,
            updated_epoch REAL NOT NULL
        );
        CREATE TABLE poller_health (
            singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
            writer_session_id TEXT NOT NULL,
            pid INTEGER NOT NULL,
            heartbeat_epoch REAL NOT NULL,
            snapshot_json TEXT NOT NULL
        );
        """
    )
    probe = BusMapServingService(load_model=False)
    rid, _, _, _ = _pick_route_and_point(probe)
    pt = probe.get_route_shape(rid, 0).coordinates[1]
    dto = _make_live_dto("29B-202.02", now_ts, age_sec=1.0, lat=float(pt[0]), lng=float(pt[1]), route_id=rid, vid=402)
    conn.execute(
        """
        INSERT INTO speed_batches (writer_session_id, kind, route_id, dir_int, observed_epoch, payload_json, created_at)
        VALUES (?, 'busmap_route', ?, 0, ?, ?, ?)
        """,
        ("legacy-sess", rid, now_ts, json.dumps([dto.model_dump(mode="json")]), now_ts),
    )
    conn.commit()
    conn.close()

    reader = SpeedViewStore(db_path, read_only=True)
    svc = BusMapServingService(load_model=False, speed_view_store=reader)
    try:
        assert svc.sync_from_speed_view(now_epoch=now_ts + 5.0) == 1
        assert svc._speed_view_last_seq == 1
        assert (rid, "29B20202") in svc._causal._states
    finally:
        reader.close()


def test_dod6_graceful_degradation_health_and_syncer_sweep(tmp_path, monkeypatch):
    """DoD-6: External mode serves live traffic without view, reports stale health, recovers & sweeps."""
    import modules.eta.serving.serving_service as serving_mod
    from modules.eta.serving.timbus_client import TimBusClient

    missing_view = tmp_path / "nonexistent_speed_view.db"
    monkeypatch.setenv("SPEED_LAYER_MODE", "external")
    monkeypatch.delenv("DISABLE_SPEED_POLLER", raising=False)
    monkeypatch.setenv("SPEED_VIEW_DB_PATH", str(missing_view))

    from modules.eta.web_demo import app as web_app

    importlib.reload(web_app)
    try:
        rid, _, lat, lng = _pick_route_and_point(web_app.service)
        live_bus = _make_live_dto("29B-303.03", time.time(), age_sec=5.0, lat=lat, lng=lng, route_id=rid, vid=501)
        monkeypatch.setattr(
            serving_mod,
            "fetch_live_vehicles_for_route",
            lambda route_id, direction: RouteLiveResponse(
                route_id=route_id, direction=direction, count=1 if direction == 0 else 0, timestamp="t", vehicles=[live_bus] if direction == 0 else []
            ),
        )
        monkeypatch.setattr(TimBusClient, "query_central_vehicles_with_status", staticmethod(lambda **kw: ({}, 1, 0, None)))

        with TestClient(web_app.app) as client:
            r = client.get("/api/health")
            assert r.status_code == 200
            body = r.json()
            assert body["poller"]["mode"] == "external"
            assert body["poller"]["status"] == "waiting_external"
            assert web_app.speed_poller._thread is None

            r_live = client.get(f"/api/live-vehicles?route_id={rid}&direction=0")
            assert r_live.status_code == 200 and r_live.json()["count"] == 1
            r_eta = client.get(f"/api/station-eta?route_id={rid}&direction=0&station_order=2")
            assert r_eta.status_code == 200

        # Overnight dead worker (off_hours) -> noon reports stale
        noon_ts = datetime(2026, 11, 28, 12, 0, tzinfo=TZ_HANOI).timestamp()
        writer = SpeedViewStore(missing_view, read_only=False)
        try:
            writer.save_health("sess-night", 444, {"status": "off_hours", "cycle_count": 10}, noon_ts - 36000.0)
        finally:
            writer.close()
        health_snap = web_app.speed_view_store.load_health(noon_ts, stale_after_sec=120.0)
        assert health_snap["operating_hours"] is True
        assert health_snap["status"] == "stale"

        # Periodic sweep inside SpeedViewSyncer
        swept_event = threading.Event()
        syncer = SpeedViewSyncer(
            types.SimpleNamespace(sync_from_speed_view=lambda: 0, sweep_stale_state=lambda ep: swept_event.set() or 0),
            web_app.speed_view_store,
            poll_interval_sec=0.1,
            sweep_interval_sec=1.0,
        )
        syncer._last_sweep_mono = time.monotonic() - 2.0
        syncer.start()
        try:
            assert swept_event.wait(timeout=3.0)
        finally:
            syncer.stop(timeout=0.5)
    finally:
        if getattr(web_app, "speed_view_store", None) is not None:
            web_app.speed_view_store.close()
        monkeypatch.delenv("SPEED_LAYER_MODE", raising=False)
        monkeypatch.delenv("SPEED_VIEW_DB_PATH", raising=False)
        importlib.reload(web_app)


def test_dod6_unreadable_db_at_startup_still_boots_and_recovers(tmp_path, monkeypatch):
    """P1 DoD-6: Unreadable/locked view at startup must not crash Web lifespan; syncer starts & recovers."""
    view_db = tmp_path / "locked_speed_view.db"
    now_ts = datetime(2026, 11, 28, 12, 0, tzinfo=TZ_HANOI).timestamp()
    writer = SpeedViewStore(view_db, read_only=False)
    probe = BusMapServingService(load_model=False)
    rid, _, _, _ = _pick_route_and_point(probe)
    pt = probe.get_route_shape(rid, 0).coordinates[1]
    dto = _make_live_dto("29B-404.04", now_ts, age_sec=1.0, lat=float(pt[0]), lng=float(pt[1]), route_id=rid, vid=601)
    writer.append_busmap_batch("sess-lock", rid, 0, now_ts, [dto])
    writer.close()

    monkeypatch.setenv("SPEED_LAYER_MODE", "external")
    monkeypatch.delenv("DISABLE_SPEED_POLLER", raising=False)
    monkeypatch.setenv("SPEED_VIEW_DB_PATH", str(view_db))

    from modules.eta.web_demo import app as web_app

    importlib.reload(web_app)
    orig_get_conn = web_app.speed_view_store._get_conn
    fail_open = True

    def flaky_get_conn():
        if fail_open:
            raise sqlite3.OperationalError("unable to open database file")
        return orig_get_conn()

    monkeypatch.setattr(web_app.speed_view_store, "_get_conn", flaky_get_conn)
    try:
        with TestClient(web_app.app) as client:
            assert web_app.speed_view_syncer._thread is not None and web_app.speed_view_syncer._thread.is_alive()
            r = client.get("/api/health")
            assert r.status_code == 200
            assert r.json()["poller"]["status"] == "waiting_external"

            # Clear lock/error and verify sync recovers cleanly
            fail_open = False
            replayed = web_app.service.sync_from_speed_view(now_epoch=now_ts + 5.0)
            assert replayed == 1
            assert (rid, "29B40404") in web_app.service._causal._states
    finally:
        if getattr(web_app, "speed_view_store", None) is not None:
            web_app.speed_view_store.close()
        monkeypatch.delenv("SPEED_LAYER_MODE", raising=False)
        monkeypatch.delenv("SPEED_VIEW_DB_PATH", raising=False)
        importlib.reload(web_app)


def test_dod7_real_two_process_worker_smoke_and_clean_stop(tmp_path):
    """DoD-7 smoke: Spawn real Worker + real Web Uvicorn on same WAL view, verify health, stop cleanly."""
    import socket
    import urllib.request

    view_db = tmp_path / "proc_smoke_view.db"
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    popen_kwargs = {}
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        web_port = sock.getsockname()[1]

    worker_proc = subprocess.Popen(
        [sys.executable, "scripts/run_speed_layer.py", "--view-db", str(view_db), "--interval", "60"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
        **popen_kwargs,
    )
    web_env = dict(env, SPEED_LAYER_MODE="external", SPEED_VIEW_DB_PATH=str(view_db))
    web_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "modules.eta.web_demo.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(web_port),
            "--timeout-graceful-shutdown",
            "1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=web_env,
        **popen_kwargs,
    )
    reader = SpeedViewStore(view_db, read_only=True)
    try:
        # 1. Wait for standalone worker heartbeat (do not require Popen.pid == worker_pid due to Windows .venv launcher shim)
        deadline = time.monotonic() + 25.0
        health = None
        while time.monotonic() < deadline:
            if view_db.exists():
                h = reader.load_health(time.time())
                if isinstance(h.get("worker_pid"), int) and h["worker_pid"] > 0 and h.get("writer_session_id"):
                    health = h
                    break
            time.sleep(0.25)
        assert health is not None, "Standalone worker did not publish poller_health in time"
        assert health["mode"] == "external"
        assert health["status"] in ("starting", "running", "off_hours", "degraded")

        # 2. Wait for real Web process /api/health and verify it sees worker's writer_session_id over WAL
        web_health = None
        web_deadline = time.monotonic() + 25.0
        while time.monotonic() < web_deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{web_port}/api/health", timeout=1.5) as resp:
                    if resp.status == 200:
                        web_health = json.loads(resp.read().decode("utf-8"))
                        break
            except Exception:
                time.sleep(0.25)
        assert web_health is not None, "Standalone web process did not respond on /api/health in time"
        assert web_health["poller"]["mode"] == "external"
        assert web_health["poller"]["writer_session_id"] == health["writer_session_id"]

        # 3. Single interrupt signal stops both processes cleanly and releases web port
        if sys.platform == "win32":
            os.kill(web_proc.pid, signal.CTRL_BREAK_EVENT)
            os.kill(worker_proc.pid, signal.CTRL_BREAK_EVENT)
        else:
            web_proc.send_signal(signal.SIGINT)
            worker_proc.send_signal(signal.SIGINT)

        ret_worker = worker_proc.wait(timeout=8)
        ret_web = web_proc.wait(timeout=8)
        assert ret_worker == 0
        # On Windows .venv shim/uvicorn, CTRL_BREAK_EVENT may return 0 or STATUS_CONTROL_C_EXIT / 1;
        # the critical invariant is single-signal termination within timeout and port release.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check_sock:
            assert check_sock.connect_ex(("127.0.0.1", web_port)) != 0
    finally:
        reader.close()
        for p in (web_proc, worker_proc):
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)


def test_poller_loop_records_end_of_cycle_heartbeat_epoch(tmp_path):
    """_run_loop must stamp cycle completion and heartbeat_epoch at end_ts, not cycle start."""
    from types import SimpleNamespace

    view_db = tmp_path / "speed_view.db"
    store = SpeedViewStore(view_db, read_only=False)
    try:
        noon_ts = datetime(2026, 10, 20, 12, 0, 0, tzinfo=TZ_HANOI).timestamp()
        clock = [noon_ts]

        def now_fn():
            return clock[0]

        def route_fetcher(route_id, direction):
            # Simulate a 30s poll cycle elapsed before cycle completes
            clock[0] = noon_ts + 30.0
            return SimpleNamespace(upstream_status="ok", vehicles=[])

        svc = SimpleNamespace(
            get_poller_route_ids=lambda: [32],
            ingest_speed_layer_vehicles=lambda *a, **kw: [],
            get_timbus_anchors=lambda *a, **kw: (False, []),
            get_recent_timbus_plates=lambda *a, **kw: set(),
            sweep_stale_state=lambda *a, **kw: None,
        )
        poller = SpeedLayerPoller(
            svc,
            poll_interval_sec=45.0,
            route_fetcher=route_fetcher,
            now_fn=now_fn,
            view_store=store,
        )
        # Stop after first cycle sleeps
        orig_wait = poller._stop_event.wait

        def stop_on_sleep(timeout=None):
            poller._stop_event.set()
            return True

        poller._stop_event.wait = stop_on_sleep
        poller._run_loop()
        poller._stop_event.wait = orig_wait

        saved = store.load_health(clock[0])
        assert saved["cycle_count"] == 1
        assert saved["last_cycle_epoch"] == noon_ts + 30.0
        assert saved["heartbeat_epoch"] == noon_ts + 30.0
    finally:
        store.close()
