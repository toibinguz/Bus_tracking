"""Regression tests cho 6 lỗi đã xác nhận trong docs/specs/speed-serving-current-code-audit.md (F01-F06)."""

from __future__ import annotations

from datetime import datetime
import sqlite3
import threading
import time
from types import SimpleNamespace
from typing import Any, List, Optional

from config.system_config import TZ_HANOI
from modules.eta.serving.dto import BusVehicleDTO, RouteLiveResponse
from modules.eta.serving.serving_service import BusMapServingService
from modules.eta.serving.speed_poller import SpeedLayerPoller
from modules.eta.serving.speed_view_store import SpeedViewStore, SpeedViewSyncer


def _make_bare_serving_service(store: Optional[SpeedViewStore] = None) -> BusMapServingService:
    svc = BusMapServingService.__new__(BusMapServingService)
    svc._incident_lock = threading.Lock()
    svc._live_incidents_raw = []
    svc._live_incidents_fetched_at = None
    svc._live_incidents_epoch = 0.0
    svc._live_incidents_gen = 0
    svc._live_incidents_by_route = {}
    svc._speed_view_store = store
    svc._speed_view_last_seq = 0
    svc._speed_view_session_id = None
    svc._speed_view_db_id = None
    svc._speed_view_incidents_epoch = 0.0
    svc._speed_view_batch_error = None
    svc._speed_view_sync_lock = threading.Lock()
    return svc


def _sample_vehicle(
    plate: str = "29B-111.11",
    updated_at: str = "2026-11-28T10:00:00+07:00",
    veh_id: int = 101,
) -> BusVehicleDTO:
    return BusVehicleDTO(
        id=veh_id,
        route_id=1,
        direction=0,
        plate=plate,
        lat=21.0285,
        lng=105.8542,
        speed_kmh=25.0,
        heading=90.0,
        updated_at=updated_at,
        matched_projection=(1200.0, 5.0, 0.0),
    )


class _DummyShapeModel:
    def project_point(self, lat: float, lon: float):
        return 100.0, 1.0, 0.0


# --------------------------------------------------------------------------- F01
def test_f01_incident_projection_consistent_with_epoch_on_concurrent_update():
    t_a = datetime(2026, 11, 28, 12, 0, 0, tzinfo=TZ_HANOI).timestamp()
    t_b = datetime(2026, 11, 28, 12, 5, 0, tzinfo=TZ_HANOI).timestamp()
    t_c = datetime(2026, 11, 28, 12, 10, 0, tzinfo=TZ_HANOI).timestamp()
    iso_a = "2026-11-28T12:00:00+07:00"
    iso_b = "2026-11-28T12:05:00+07:00"
    iso_c = "2026-11-28T12:10:00+07:00"

    inc_a = {
        "incident_id": "inc-A",
        "description": "Jam A",
        "geometry_type": "Point",
        "coordinates": [105.85, 21.02],
        "delay_seconds": 300.0,
        "length_meters": 500.0,
    }
    inc_b = {
        "incident_id": "inc-B",
        "description": "Jam B",
        "geometry_type": "Point",
        "coordinates": [105.85, 21.02],
        "delay_seconds": 180.0,
        "length_meters": 300.0,
    }
    inc_c = {
        "incident_id": "inc-C",
        "description": "Jam C",
        "geometry_type": "Point",
        "coordinates": [105.85, 21.02],
        "delay_seconds": 60.0,
        "length_meters": 100.0,
    }

    # Case 1: A -> empty B occurs during projection -> retries and returns empty B consistently
    svc = _make_bare_serving_service()
    svc.ingest_live_incidents({"fetched_at": iso_a, "incidents": [inc_a]}, now_epoch=t_a)
    injected = {"done": False}

    def _shape_hook_empty(route_id: int, dir_str: str):
        if not injected["done"]:
            injected["done"] = True
            svc.ingest_live_incidents({"fetched_at": iso_b, "incidents": []}, now_epoch=t_b)
        return _DummyShapeModel()

    svc._get_shape_model = _shape_hook_empty
    inc_list, inc_at, inc_epoch = svc._get_live_incidents_for_route_with_epoch(1, 0, now_epoch=t_b)
    assert inc_list == []
    assert inc_at is None
    assert inc_epoch == 0.0

    # Case 2: A -> non-empty B occurs during projection -> retries and returns B geometry + B epoch
    svc2 = _make_bare_serving_service()
    svc2.ingest_live_incidents({"fetched_at": iso_a, "incidents": [inc_a]}, now_epoch=t_a)
    injected2 = {"done": False}

    def _shape_hook_b(route_id: int, dir_str: str):
        if not injected2["done"]:
            injected2["done"] = True
            svc2.ingest_live_incidents({"fetched_at": iso_b, "incidents": [inc_b]}, now_epoch=t_b)
        return _DummyShapeModel()

    svc2._get_shape_model = _shape_hook_b
    inc_list2, inc_at2, inc_epoch2 = svc2._get_live_incidents_for_route_with_epoch(1, 0, now_epoch=t_b)
    assert [x.incident_id for x in inc_list2] == ["inc-B"]
    assert inc_at2 == iso_b
    assert inc_epoch2 == t_b

    # Cache hit returns exact same consistent triple
    inc_list_hit, inc_at_hit, inc_epoch_hit = svc2._get_live_incidents_for_route_with_epoch(1, 0, now_epoch=t_b)
    assert [x.incident_id for x in inc_list_hit] == ["inc-B"]
    assert inc_at_hit == iso_b
    assert inc_epoch_hit == t_b

    # Case 3: Rapid updates on BOTH attempts (A -> B on attempt 1, B -> C on attempt 2)
    # Still returns internally consistent snapshot B (never A geometry with C epoch) and does not poison cache.
    svc3 = _make_bare_serving_service()
    svc3.ingest_live_incidents({"fetched_at": iso_a, "incidents": [inc_a]}, now_epoch=t_a)
    proj_calls = {"n": 0}

    class _ShiftingShapeModel:
        def project_point(self, lat: float, lon: float):
            proj_calls["n"] += 1
            if proj_calls["n"] == 1:
                svc3.ingest_live_incidents({"fetched_at": iso_b, "incidents": [inc_b]}, now_epoch=t_b)
            elif proj_calls["n"] == 2:
                svc3.ingest_live_incidents({"fetched_at": iso_c, "incidents": [inc_c]}, now_epoch=t_c)
            return 100.0, 1.0, 0.0

    svc3._get_shape_model = lambda route_id, dir_str: _ShiftingShapeModel()
    inc_list3, inc_at3, inc_epoch3 = svc3._get_live_incidents_for_route_with_epoch(1, 0, now_epoch=t_c)
    assert [x.incident_id for x in inc_list3] == ["inc-B"]
    assert inc_at3 == iso_b
    assert inc_epoch3 == t_b
    assert (1, 0) not in svc3._live_incidents_by_route


# --------------------------------------------------------------------------- F02
def test_f02_poller_stop_timeout_does_not_spawn_duplicate_thread():
    entered = threading.Event()
    release = threading.Event()
    run_calls = {"n": 0}
    daytime = datetime(2026, 11, 28, 10, 0, 0, tzinfo=TZ_HANOI).timestamp()

    stub_svc = SimpleNamespace(get_poller_route_ids=lambda: [])
    poller = SpeedLayerPoller(
        stub_svc,
        poll_interval_sec=45.0,
        now_fn=lambda: daytime,
        route_fetcher=lambda rid, d: RouteLiveResponse(
            route_id=rid, direction=d, count=0, vehicles=[], timestamp="2026-11-28T10:00:00+07:00"
        ),
        timbus_fetcher=lambda **kw: ({}, 0, 0, None),
        incident_fetcher=lambda: ({"fetched_at": "2026-11-28T10:00:00+07:00", "incidents": []}, None),
    )

    def _blocking_run_once(now_epoch=None):
        run_calls["n"] += 1
        entered.set()
        release.wait(timeout=5.0)
        return {}

    poller.run_once = _blocking_run_once
    poller.start()
    try:
        assert entered.wait(timeout=2.0)
        first_thread = poller._thread
        assert first_thread is not None and first_thread.is_alive()

        # Stop times out while thread is still blocked -> must keep thread ref & mark stopping
        poller.stop(timeout=0.05)
        assert poller._thread is first_thread
        assert first_thread.is_alive()
        assert poller.get_health_snapshot()["status"] == "stopping"

        # Calling start() while old thread is still alive must NOT spawn a second thread
        poller.start()
        assert poller._thread is first_thread
        assert run_calls["n"] == 1
    finally:
        release.set()

    first_thread.join(timeout=2.0)
    assert not first_thread.is_alive()
    assert poller._thread is None
    assert poller.get_health_snapshot()["status"] == "stopped"


def test_f02_syncer_stop_timeout_does_not_spawn_duplicate_thread(tmp_path):
    entered = threading.Event()
    release = threading.Event()
    sync_calls = {"n": 0}

    class _BlockingSvc:
        def sync_from_speed_view(self):
            sync_calls["n"] += 1
            if sync_calls["n"] >= 2:
                entered.set()
                release.wait(timeout=5.0)
            return 0

    store = SpeedViewStore(tmp_path / "syncer_lifecycle.db", read_only=False)
    syncer = SpeedViewSyncer(_BlockingSvc(), store, poll_interval_sec=0.2)
    try:
        syncer.start()
        assert entered.wait(timeout=2.0)
        first_thread = syncer._thread
        assert first_thread is not None and first_thread.is_alive()

        syncer.stop(timeout=0.05)
        assert syncer._thread is first_thread
        assert first_thread.is_alive()

        syncer.start()
        assert syncer._thread is first_thread
    finally:
        release.set()
        store.close()

    first_thread.join(timeout=2.0)
    assert not first_thread.is_alive()
    assert syncer._thread is None


def test_f02_gap_fill_aborts_queued_requests_and_late_record_on_stop():
    now_ts = datetime(2026, 11, 28, 10, 0, 0, tzinfo=TZ_HANOI).timestamp()
    calls: List[str] = []
    ingested: List[str] = []

    stub_svc = SimpleNamespace(
        ingest_speed_layer_timbus_hit=lambda rid, d, bm_v, tb_rec, ts: (ingested.append(bm_v.plate) or bm_v),
        get_route_endpoint_s=lambda rid, dir_str: (0.0, 10000.0),
    )

    poller: Optional[SpeedLayerPoller] = None

    def _timbus_fetcher(**kwargs):
        plate = kwargs["plates"][0]
        calls.append(plate)
        # Simulate stop() arriving while request #1 is in flight
        assert poller is not None
        poller._stop_event.set()
        return ({plate: SimpleNamespace(lat=21.0285, lng=105.8542, speed_kmh=20.0)}, 1, 0, None)

    poller = SpeedLayerPoller(
        stub_svc,
        timbus_workers=1,
        stagger_delay_sec=0.05,
        now_fn=lambda: now_ts,
        timbus_fetcher=_timbus_fetcher,
    )

    candidates = [
        (1, 0, 100, _sample_vehicle(f"29B-000.0{i}"), 120.0, 5.0)
        for i in range(5)
    ]
    stats = poller._run_timbus_gap_fill(candidates, now_ts)

    assert len(calls) == 1, f"Expected 0 queued requests after stop, got {calls}"
    assert ingested == [], "Late callback after stop must not mutate serving/poller state"
    assert stats["RECOVERED_LIVE"] == 0
    assert poller._counts["recovered_live"] == 0


# --------------------------------------------------------------------------- F03
def test_f03_corrupt_dto_preserves_valid_prefix_stops_cursor_and_still_syncs_incidents(tmp_path):
    now_ts = datetime(2026, 11, 28, 12, 0, 0, tzinfo=TZ_HANOI).timestamp()
    db_path = tmp_path / "f03_bad_dto.db"
    writer = SpeedViewStore(db_path, read_only=False)
    reader = SpeedViewStore(db_path, read_only=True)
    try:
        seq1 = writer.append_busmap_batch("sess-1", 1, 0, now_ts, [_sample_vehicle("29B-100.01")])
        assert seq1 == 1

        # Insert invalid DTO row at seq=2 and another valid batch at seq=3
        with writer._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO speed_batches
                    (writer_session_id, kind, route_id, dir_int, observed_epoch, payload_json, created_at)
                VALUES ('sess-1', 'busmap_route', 1, 0, ?, '[{}]', ?)
                """,
                (now_ts + 1.0, now_ts + 1.0),
            )
        seq3 = writer.append_busmap_batch("sess-1", 1, 0, now_ts + 2.0, [_sample_vehicle("29B-100.03")])
        assert seq3 == 3

        writer.save_incidents(
            {
                "fetched_at": "2026-11-28T12:00:05+07:00",
                "incidents": [
                    {"incident_id": "inc-live", "geometry_type": "Point", "coordinates": [105.85, 21.02]}
                ],
            },
            now_ts + 5.0,
        )

        svc = _make_bare_serving_service(store=reader)
        ingested_plates: List[str] = []

        def _ingest_vehicles(route_id, dir_int, vehicles, obs_epoch, update_live_cache=True):
            assert update_live_cache is False
            ingested_plates.extend(v.plate for v in vehicles)
            return vehicles

        svc.ingest_speed_layer_vehicles = _ingest_vehicles

        replayed_1 = svc.sync_from_speed_view(now_epoch=now_ts + 10.0)
        assert replayed_1 == 1
        assert ingested_plates == ["29B-100.01"]
        assert svc._speed_view_last_seq == 1  # prefix committed; bad seq=2 NOT silently ACKed
        assert svc._speed_view_batch_error is not None
        assert svc._speed_view_batch_error["seq"] == 2
        # Incidents MUST still sync despite GPS batch error
        inc_snap = svc.get_live_incidents_snapshot(now_epoch=now_ts + 10.0)
        assert inc_snap["count"] == 1
        assert inc_snap["fetched_at"] == "2026-11-28T12:00:05+07:00"

        # Second sync must NOT replay seq=1 again
        replayed_2 = svc.sync_from_speed_view(now_epoch=now_ts + 12.0)
        assert replayed_2 == 0
        assert ingested_plates == ["29B-100.01"]
        assert svc._speed_view_last_seq == 1
    finally:
        reader.close()
        writer.close()


def test_f03_corrupt_json_row_isolated_and_incidents_still_synced(tmp_path):
    now_ts = datetime(2026, 11, 28, 12, 0, 0, tzinfo=TZ_HANOI).timestamp()
    db_path = tmp_path / "f03_bad_json.db"
    writer = SpeedViewStore(db_path, read_only=False)
    reader = SpeedViewStore(db_path, read_only=True)
    try:
        writer.append_busmap_batch("sess-1", 1, 0, now_ts, [_sample_vehicle("29B-200.01")])
        with writer._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO speed_batches
                    (writer_session_id, kind, route_id, dir_int, observed_epoch, payload_json, created_at)
                VALUES ('sess-1', 'busmap_route', 1, 0, ?, '{corrupt-json', ?)
                """,
                (now_ts + 1.0, now_ts + 1.0),
            )
        writer.save_incidents(
            {
                "fetched_at": "2026-11-28T12:01:00+07:00",
                "incidents": [
                    {"incident_id": "inc-json-test", "geometry_type": "Point", "coordinates": [105.85, 21.02]}
                ],
            },
            now_ts + 60.0,
        )

        svc = _make_bare_serving_service(store=reader)
        ingested_plates: List[str] = []
        svc.ingest_speed_layer_vehicles = lambda rid, d, vs, ep, update_live_cache=True: (
            ingested_plates.extend(v.plate for v in vs) or vs
        )

        replayed = svc.sync_from_speed_view(now_epoch=now_ts + 65.0)
        assert replayed == 1
        assert ingested_plates == ["29B-200.01"]
        assert svc._speed_view_last_seq == 1
        assert svc._speed_view_batch_error is not None
        assert svc._speed_view_batch_error["seq"] == 2
        assert "JSONDecodeError" in svc._speed_view_batch_error["error"]
        assert svc.get_live_incidents_snapshot(now_epoch=now_ts + 65.0)["count"] == 1
    finally:
        reader.close()
        writer.close()


def test_f03_empty_valid_batch_advances_cursor(tmp_path):
    now_ts = datetime(2026, 11, 28, 12, 0, 0, tzinfo=TZ_HANOI).timestamp()
    db_path = tmp_path / "f03_empty_batch.db"
    writer = SpeedViewStore(db_path, read_only=False)
    reader = SpeedViewStore(db_path, read_only=True)
    try:
        with writer._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO speed_batches
                    (writer_session_id, kind, route_id, dir_int, observed_epoch, payload_json, created_at)
                VALUES ('sess-1', 'busmap_route', 1, 0, ?, '[]', ?)
                """,
                (now_ts, now_ts),
            )
        svc = _make_bare_serving_service(store=reader)
        svc.ingest_speed_layer_vehicles = lambda rid, d, vs, ep, update_live_cache=True: vs
        replayed = svc.sync_from_speed_view(now_epoch=now_ts + 5.0)
        assert replayed == 1
        assert svc._speed_view_last_seq == 1
        assert svc._speed_view_batch_error is None
    finally:
        reader.close()
        writer.close()


# --------------------------------------------------------------------------- F04
def test_f04_incidents_monotonic_in_serving_and_store(tmp_path):
    t_old = datetime(2026, 11, 28, 12, 5, 0, tzinfo=TZ_HANOI).timestamp()
    t_mid = datetime(2026, 11, 28, 12, 10, 0, tzinfo=TZ_HANOI).timestamp()
    t_new = datetime(2026, 11, 28, 12, 15, 0, tzinfo=TZ_HANOI).timestamp()

    snap_mid = {
        "fetched_at": "2026-11-28T12:10:00+07:00",
        "incidents": [{"incident_id": "inc-mid", "geometry_type": "Point", "coordinates": [105.85, 21.02]}],
    }
    snap_old = {
        "fetched_at": "2026-11-28T12:05:00+07:00",
        "incidents": [{"incident_id": "inc-old", "geometry_type": "Point", "coordinates": [105.85, 21.02]}],
    }
    snap_malformed = {
        "fetched_at": "not-a-timestamp",
        "incidents": [{"incident_id": "inc-bad", "geometry_type": "Point", "coordinates": [105.85, 21.02]}],
    }
    snap_missing_ts = {
        "incidents": [{"incident_id": "inc-no-ts", "geometry_type": "Point", "coordinates": [105.85, 21.02]}],
    }
    snap_same_ts = {
        "fetched_at": "2026-11-28T12:10:00+07:00",
        "incidents": [{"incident_id": "inc-mid-v2", "geometry_type": "Point", "coordinates": [105.85, 21.02]}],
    }
    snap_new_empty = {
        "fetched_at": "2026-11-28T12:15:00+07:00",
        "incidents": [],
    }

    # 1. BusMapServingService.ingest_live_incidents
    svc = _make_bare_serving_service()
    assert svc.ingest_live_incidents(snap_mid, now_epoch=t_mid) == 1
    assert svc._live_incidents_fetched_at == "2026-11-28T12:10:00+07:00"

    # Older rejected
    svc.ingest_live_incidents(snap_old, now_epoch=t_new)
    assert svc._live_incidents_fetched_at == "2026-11-28T12:10:00+07:00"
    assert [i["incident_id"] for i in svc._live_incidents_raw] == ["inc-mid"]

    # Malformed rejected (must NOT fallback to now_epoch=t_new)
    svc.ingest_live_incidents(snap_malformed, now_epoch=t_new)
    assert svc._live_incidents_fetched_at == "2026-11-28T12:10:00+07:00"
    assert [i["incident_id"] for i in svc._live_incidents_raw] == ["inc-mid"]

    # Missing fetched_at rejected when authoritative snapshot exists
    svc.ingest_live_incidents(snap_missing_ts, now_epoch=t_new)
    assert svc._live_incidents_fetched_at == "2026-11-28T12:10:00+07:00"

    # Equal timestamp accepted
    svc.ingest_live_incidents(snap_same_ts, now_epoch=t_mid)
    assert [i["incident_id"] for i in svc._live_incidents_raw] == ["inc-mid-v2"]

    # Newer empty snapshot accepted
    assert svc.ingest_live_incidents(snap_new_empty, now_epoch=t_new) == 0
    assert svc._live_incidents_fetched_at == "2026-11-28T12:15:00+07:00"
    assert svc._live_incidents_raw == []

    # 2. SpeedViewStore.save_incidents
    store = SpeedViewStore(tmp_path / "f04_incidents.db", read_only=False)
    try:
        assert store.save_incidents(snap_mid, t_mid) is True
        assert store.save_incidents(snap_old, t_new) is False
        assert store.save_incidents(snap_malformed, t_new) is False
        assert store.save_incidents(snap_missing_ts, t_new) is False

        loaded_payload, loaded_epoch = store.load_incidents()
        assert loaded_payload["fetched_at"] == "2026-11-28T12:10:00+07:00"
        assert loaded_epoch == t_mid

        assert store.save_incidents(snap_same_ts, t_mid) is True
        assert store.save_incidents(snap_new_empty, t_new) is True
        loaded_payload2, loaded_epoch2 = store.load_incidents()
        assert loaded_payload2["fetched_at"] == "2026-11-28T12:15:00+07:00"
        assert loaded_payload2["incidents"] == []
        assert loaded_epoch2 == t_new
    finally:
        store.close()


# --------------------------------------------------------------------------- F05
def test_f05_incident_store_error_does_not_abort_gps_cycle_and_recovers(tmp_path):
    t1 = datetime(2026, 11, 28, 10, 0, 0, tzinfo=TZ_HANOI).timestamp()
    t2 = t1 + 45.0
    busmap_calls: List[tuple] = []
    store = SpeedViewStore(tmp_path / "f05_store.db", read_only=False)
    orig_save_incidents = store.save_incidents
    fail_once = {"fail": True}

    def _flaky_save_incidents(payload, updated_epoch):
        if fail_once["fail"]:
            fail_once["fail"] = False
            raise OSError("simulated disk full on save_incidents")
        return orig_save_incidents(payload, updated_epoch)

    store.save_incidents = _flaky_save_incidents

    stub_svc = SimpleNamespace(
        get_poller_route_ids=lambda: [1],
        ingest_speed_layer_vehicles=lambda rid, d, vs, ts: vs,
        get_timbus_anchors=lambda rid, d: (False, []),
        ingest_live_incidents=lambda payload, ts: len(payload.get("incidents") or []),
    )

    def _route_fetcher(rid: int, dir_int: int) -> RouteLiveResponse:
        busmap_calls.append((rid, dir_int))
        return RouteLiveResponse(
            route_id=rid,
            direction=dir_int,
            count=1,
            vehicles=[_sample_vehicle("29B-500.01", updated_at="2026-11-28T10:00:00+07:00")],
            timestamp="2026-11-28T10:00:00+07:00",
        )

    inc_payload = {
        "fetched_at": "2026-11-28T10:00:00+07:00",
        "incidents": [{"incident_id": "inc-1", "geometry_type": "Point", "coordinates": [105.85, 21.02]}],
    }
    poller = SpeedLayerPoller(
        stub_svc,
        view_store=store,
        incident_sync_interval_sec=300.0,
        now_fn=lambda: t1,
        route_fetcher=_route_fetcher,
        timbus_fetcher=lambda **kw: ({}, 0, 0, None),
        incident_fetcher=lambda: (inc_payload, None),
    )

    try:
        # Cycle 1: save_incidents fails, but GPS polling STILL completes and writes batches
        res1 = poller.run_once(now_epoch=t1)
        assert res1["busmap_ok"] == 2
        assert len(busmap_calls) == 2
        health1 = poller.get_health_snapshot()
        assert health1["incidents"]["error"] is not None
        assert "OSError" in health1["incidents"]["error"]
        batches, _, _, _, _ = store.fetch_batches_since(0, None, min_epoch=t1 - 60.0)
        assert len(batches) == 2

        # Cycle 2: retries immediately (since _last_incident_sync_epoch was not advanced) and recovers
        res2 = poller.run_once(now_epoch=t2)
        assert res2["busmap_ok"] == 2
        health2 = poller.get_health_snapshot()
        assert health2["incidents"]["error"] is None
        assert health2["incidents"]["count"] == 1
        assert store.load_incidents() is not None
    finally:
        store.close()


# --------------------------------------------------------------------------- F06
def test_f06_timbus_hit_projection_rejected_or_persist_error_not_counted_as_recovered(tmp_path):
    now_ts = datetime(2026, 11, 28, 10, 0, 0, tzinfo=TZ_HANOI).timestamp()
    bm_v = _sample_vehicle("29B-600.01")
    tb_rec = SimpleNamespace(lat=21.0285, lng=105.8542, speed_kmh=20.0)
    appended: List[str] = []

    class _MockStore:
        def __init__(self, raise_err: bool = False):
            self.raise_err = raise_err

        def append_timbus_hit(self, *args, **kwargs):
            if self.raise_err:
                raise OSError("sqlite locked")
            appended.append("hit")
            return 1

    # Case A: projection rejected (ingest returns None) -> NOT recovered_live, cooldown set, no persist
    svc_reject = SimpleNamespace(
        ingest_speed_layer_timbus_hit=lambda rid, d, v, rec, ts: None,
        get_route_endpoint_s=lambda rid, dir_str: (0.0, 10000.0),
    )
    poller_a = SpeedLayerPoller(svc_reject, view_store=_MockStore(), now_fn=lambda: now_ts)
    label_a = poller_a._classify_and_record(1, 0, bm_v, 10.0, tb_rec, 0, None, now_ts)
    assert label_a == "ON_CORRIDOR_GAP"
    assert poller_a._counts["recovered_live"] == 0
    assert poller_a._counts["on_corridor_gap"] == 1
    assert poller_a._is_in_cooldown(1, 0, "29B60001", now_ts + 1.0) is True
    assert appended == []

    # Case B: ingest succeeds, but append_timbus_hit fails -> NOT recovered_live
    svc_accept = SimpleNamespace(
        ingest_speed_layer_timbus_hit=lambda rid, d, v, rec, ts: bm_v,
        get_route_endpoint_s=lambda rid, dir_str: (0.0, 10000.0),
    )
    poller_b = SpeedLayerPoller(svc_accept, view_store=_MockStore(raise_err=True), now_fn=lambda: now_ts)
    label_b = poller_b._classify_and_record(1, 0, bm_v, 10.0, tb_rec, 0, None, now_ts)
    assert label_b == "PERSIST_ERROR"
    assert poller_b._counts["recovered_live"] == 0
    assert poller_b._last_error is not None and "OSError" in poller_b._last_error

    # Case C: ingest succeeds and persist succeeds -> RECOVERED_LIVE, cooldown cleared
    poller_c = SpeedLayerPoller(svc_accept, view_store=_MockStore(raise_err=False), now_fn=lambda: now_ts)
    poller_c._cooldowns[(1, 0, "29B60001")] = now_ts + 300.0
    label_c = poller_c._classify_and_record(1, 0, bm_v, 10.0, tb_rec, 0, None, now_ts)
    assert label_c == "RECOVERED_LIVE"
    assert poller_c._counts["recovered_live"] == 1
    assert poller_c._is_in_cooldown(1, 0, "29B60001", now_ts + 1.0) is False
    assert appended == ["hit"]


# --------------------------------------------------------------------------- Codex follow-up fixes
def test_codex1_same_fetched_at_content_change_propagates_writer_to_reader_to_serving(tmp_path):
    t_source = datetime(2026, 11, 28, 12, 10, 0, tzinfo=TZ_HANOI).timestamp()
    t_write_1 = t_source + 5.0
    t_write_2 = t_source + 15.0
    db_path = tmp_path / "codex1_same_fetched_at.db"
    writer = SpeedViewStore(db_path, read_only=False)
    reader = SpeedViewStore(db_path, read_only=True)
    try:
        snap_1 = {
            "fetched_at": "2026-11-28T12:10:00+07:00",
            "incidents": [
                {"incident_id": "inc-1", "geometry_type": "Point", "coordinates": [105.85, 21.02]}
            ],
        }
        snap_2_empty_same_ts = {
            "fetched_at": "2026-11-28T12:10:00+07:00",
            "incidents": [],
        }
        snap_3_updated_same_ts = {
            "fetched_at": "2026-11-28T12:10:00+07:00",
            "incidents": [
                {"incident_id": "inc-2", "geometry_type": "Point", "coordinates": [105.86, 21.03]}
            ],
        }

        svc = _make_bare_serving_service(store=reader)

        assert writer.save_incidents(snap_1, t_write_1) is True
        svc.sync_from_speed_view(now_epoch=t_write_1)
        assert [i["incident_id"] for i in svc._live_incidents_raw] == ["inc-1"]
        assert svc._live_incidents_epoch == t_source

        # Same fetched_at AND same updated_epoch, but incidents cleared -> MUST propagate to Serving
        assert writer.save_incidents(snap_2_empty_same_ts, t_write_1) is True
        svc.sync_from_speed_view(now_epoch=t_write_1 + 2.0)
        assert svc._live_incidents_raw == []
        assert svc.get_live_incidents_snapshot(now_epoch=t_write_1 + 2.0)["count"] == 0

        # Same fetched_at, newer write epoch, new incident -> MUST propagate and keep source epoch
        assert writer.save_incidents(snap_3_updated_same_ts, t_write_2) is True
        svc.sync_from_speed_view(now_epoch=t_write_2 + 2.0)
        assert [i["incident_id"] for i in svc._live_incidents_raw] == ["inc-2"]
        assert svc._live_incidents_epoch == t_source
    finally:
        reader.close()
        writer.close()


def test_codex2_incident_callback_does_not_save_or_ingest_after_stop(tmp_path):
    now_ts = datetime(2026, 11, 28, 10, 0, 0, tzinfo=TZ_HANOI).timestamp()
    store = SpeedViewStore(tmp_path / "codex2_stop_inc.db", read_only=False)
    ingested: List[dict] = []
    poller: Optional[SpeedLayerPoller] = None

    def _slow_incident_fetcher():
        assert poller is not None
        poller._stop_event.set()
        return (
            {
                "fetched_at": "2026-11-28T10:00:00+07:00",
                "incidents": [
                    {"incident_id": "late-inc", "geometry_type": "Point", "coordinates": [105.85, 21.02]}
                ],
            },
            None,
        )

    stub_svc = SimpleNamespace(
        ingest_live_incidents=lambda payload, ts: (ingested.append(payload) or len(payload.get("incidents") or [])),
    )
    poller = SpeedLayerPoller(
        stub_svc,
        view_store=store,
        now_fn=lambda: now_ts,
        incident_fetcher=_slow_incident_fetcher,
    )
    try:
        poller._maybe_sync_incidents(now_ts)
        assert store.load_incidents() is None, "Incident callback after stop must not write to SQLite"
        assert ingested == [], "Incident callback after stop must not ingest into Serving"
        assert poller._last_incident_sync_epoch == 0.0
    finally:
        store.close()


def test_codex3_persist_error_tracked_in_cycle_stats_and_marks_degraded(tmp_path):
    now_ts = datetime(2026, 11, 28, 10, 5, 0, tzinfo=TZ_HANOI).timestamp()
    stale_iso = "2026-11-28T10:00:00+07:00"
    stale_v = _sample_vehicle("29B-700.01", updated_at=stale_iso, veh_id=701)

    store = SpeedViewStore(tmp_path / "codex3_persist_err.db", read_only=False)
    store.append_timbus_hit = lambda *args, **kwargs: (_ for _ in ()).throw(OSError("sqlite write failed"))

    stub_svc = SimpleNamespace(
        get_poller_route_ids=lambda: [1],
        ingest_speed_layer_vehicles=lambda rid, d, vs, ts: vs,
        get_timbus_anchors=lambda rid, d: (True, [100]) if d == 0 else (False, []),
        get_recent_timbus_plates=lambda rid, d, ts, max_age_sec=45.0: set(),
        ingest_speed_layer_timbus_hit=lambda rid, d, bm_v, tb_rec, ts: bm_v,
        get_route_endpoint_s=lambda rid, dir_str: (0.0, 10000.0),
    )

    def _route_fetcher(rid: int, dir_int: int) -> RouteLiveResponse:
        vs = [stale_v] if dir_int == 0 else []
        return RouteLiveResponse(route_id=rid, direction=dir_int, count=len(vs), vehicles=vs, timestamp=stale_iso)

    def _timbus_fetcher(**kwargs):
        plate = kwargs["plates"][0]
        return ({plate: SimpleNamespace(lat=21.0285, lng=105.8542, speed_kmh=20.0)}, 1, 0, None)

    poller = SpeedLayerPoller(
        stub_svc,
        view_store=store,
        stagger_delay_sec=0.0,
        now_fn=lambda: now_ts,
        route_fetcher=_route_fetcher,
        timbus_fetcher=_timbus_fetcher,
        incident_fetcher=lambda: ({"fetched_at": "2026-11-28T10:05:00+07:00", "incidents": []}, None),
    )
    try:
        res = poller.run_once(now_epoch=now_ts)
        assert res["candidates"] == 1
        assert res["PERSIST_ERROR"] == 1
        assert res["RECOVERED_LIVE"] == 0
        health = poller.get_health_snapshot()
        assert health["counts"]["persist_error"] == 1
        assert health["counts"]["recovered_live"] == 0
        assert health["status"] == "degraded"
        assert health["last_error"] is not None and "OSError" in health["last_error"]
    finally:
        store.close()
