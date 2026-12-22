"""Unit & integration tests for Speed Layer health, 3-state velocity maturity, per-route crawl timing, and restart hydration."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules.eta.features.causal_eta import CausalFeatures, Observation
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.model_runtime import ModelRuntime
from modules.eta.serving.serving_service import BusMapServingService
from modules.eta.serving.speed_poller import SpeedLayerPoller
from modules.eta.serving.speed_view_store import SpeedViewStore


class _StubData:
    def get_shape_points(self, route_id, direction):
        return [(0, 21.000, 105.800, 0.0), (1, 21.050, 105.800, 5550.0)]

    def get_corridor_stations(self, route_id, direction):
        return [(i, 100 + i, f"St {i}", i * 500.0) for i in range(10)]


def test_causal_features_3_state_maturity_and_sweep_stale():
    cf = CausalFeatures(_StubData())
    t0 = 1_795_000_000.0

    # Vehicle A: 1 ping only -> fallback for both 3m and 5m
    cf.observe(
        Observation(
            route_id=2, direction=0, vehicle="29B00001",
            epoch=t0 + 340.0, received=t0 + 355.0,
            lat=21.010, lng=105.800, source="busmap", signature=None, s_bus_m=1000.0,
        )
    )
    w3_a, w5_a, st3_a, st5_a = cf.vehicle_speed_windows(2, 0, "29B00001")
    assert w3_a == 0.0 and w5_a == 0.0
    assert st3_a == "fallback" and st5_a == "fallback"

    # Vehicle W: 90s span (3 pings @ 45s) -> warmup for BOTH 3m (<150s) and 5m (<270s)
    for idx in range(3):
        ep = t0 + 270.0 + idx * 45.0
        cf.observe(
            Observation(
                route_id=2, direction=0, vehicle="29B00003",
                epoch=ep, received=ep + 3.0,
                lat=21.005 + idx * 0.001, lng=105.800, source="busmap", signature=None,
                s_bus_m=500.0 + idx * 200.0,
            )
        )
    w3_w, w5_w, st3_w, st5_w = cf.vehicle_speed_windows(2, 0, "29B00003")
    assert w3_w == pytest.approx(90.0, abs=1.0) and st3_w == "warmup"
    assert w5_w == pytest.approx(90.0, abs=1.0) and st5_w == "warmup"

    # Vehicle B: 7 pings spanning 360s -> ready for BOTH 3m (>=150s) and 5m (>=270s)
    for idx in range(7):
        ep = t0 + idx * 60.0
        cf.observe(
            Observation(
                route_id=2, direction=0, vehicle="29B00002",
                epoch=ep, received=ep + 5.0,
                lat=21.001 + idx * 0.002, lng=105.800, source="busmap", signature=None,
                s_bus_m=200.0 + idx * 300.0,
            )
        )
    w3_b, w5_b, st3_b, st5_b = cf.vehicle_speed_windows(2, 0, "29B00002")
    assert st3_b == "ready" and w3_b == pytest.approx(180.0, abs=1.0)
    assert st5_b == "ready" and w5_b == pytest.approx(300.0, abs=1.0)

    now = t0 + 370.0
    snap = cf.route_query_health_snapshot(now, route_code_fn=lambda rid: "02" if rid == 2 else str(rid))
    r2 = snap[2]
    assert r2["active_vehicles"] == 3
    assert (r2["ready_3m"], r2["warmup_3m"], r2["fallback_3m"]) == (1, 1, 1)
    assert (r2["ready_5m"], r2["warmup_5m"], r2["fallback_5m"]) == (1, 1, 1)

    # Sweep stale after 2 hours evicts all 3 idle vehicles cleanly
    evicted = cf.sweep_stale(now + 7200.0, max_idle_sec=3600.0)
    assert evicted >= 3
    assert len(cf._states) == 0
    assert len(cf._directions) == 0
    assert len(cf._fingerprints) == 0


def test_speed_poller_per_route_crawl_timestamps_and_3_state_report(capsys):
    clock = [1_795_000_500.0]

    def _now():
        return clock[0]

    def _mk_v(rid, plate, dev_age):
        return BusVehicleDTO(
            id=100 + rid,
            plate=plate,
            route_id=rid,
            direction=0,
            lat=21.01,
            lng=105.80,
            speed_kmh=15.0,
            updated_at=datetime.fromtimestamp(clock[0] - dev_age, tz=timezone.utc).isoformat(),
            matched_projection=(1200.0, 5.0, 1),
        )

    ingested_ts = {}

    class _StubService:
        _da = SimpleNamespace(get_route_code=lambda rid: "01" if rid == 1 else "02")

        def get_poller_route_ids(self):
            return [1, 2]

        def ingest_speed_layer_vehicles(self, route_id, dir_int, vehicles, now_ts):
            if dir_int == 0:
                ingested_ts[route_id] = now_ts
            return vehicles

        def get_timbus_anchors(self, route_id, dir_int):
            return (True, [555]) if (route_id == 2 and dir_int == 0) else (False, [])

        def get_recent_timbus_plates(self, route_id, dir_int, now_ts, max_age_sec=45.0):
            return set()

        def ingest_speed_layer_timbus_hit(self, route_id, dir_int, bm_v, tb_rec, now_ts):
            return bm_v

        def get_speed_route_health(self, now_epoch):
            return {
                1: {
                    "route_id": 1, "route_code": "01", "active_vehicles": 1,
                    "newest_device_age_sec": {"min": 15.0, "avg": 15.0, "max": 15.0},
                    "newest_crawl_age_sec": {"min": now_epoch - ingested_ts[1], "avg": now_epoch - ingested_ts[1], "max": now_epoch - ingested_ts[1]},
                    "window_3m_span_sec": {"min": 90.0, "avg": 90.0, "max": 90.0},
                    "window_5m_span_sec": {"min": 90.0, "avg": 90.0, "max": 90.0},
                    "ready_3m": 0, "warmup_3m": 1, "fallback_3m": 0,
                    "ready_5m": 0, "warmup_5m": 1, "fallback_5m": 0,
                },
                2: {
                    "route_id": 2, "route_code": "02", "active_vehicles": 1,
                    "newest_device_age_sec": {"min": 5.0, "avg": 5.0, "max": 5.0},
                    "newest_crawl_age_sec": {"min": now_epoch - ingested_ts[2], "avg": now_epoch - ingested_ts[2], "max": now_epoch - ingested_ts[2]},
                    "window_3m_span_sec": {"min": 180.0, "avg": 180.0, "max": 180.0},
                    "window_5m_span_sec": {"min": 300.0, "avg": 300.0, "max": 300.0},
                    "ready_3m": 1, "warmup_3m": 0, "fallback_3m": 0,
                    "ready_5m": 1, "warmup_5m": 0, "fallback_5m": 0,
                },
            }

    def _fetch(rid, d):
        # Simulate route 1 fetched at t+0s, route 2 fetched at t+10s
        if d == 0 and rid == 2:
            clock[0] += 10.0
        return SimpleNamespace(upstream_status="ok", vehicles=[_mk_v(rid, f"29B0000{rid}", 90.0 if rid == 2 else 15.0)] if d == 0 else [])

    poller = SpeedLayerPoller(
        _StubService(),
        stagger_delay_sec=0.0,
        route_fetcher=_fetch,
        timbus_fetcher=lambda **kw: ({"29B00002": {"lat": 21.01, "lng": 105.80}}, 1, 0, None),
        incident_fetcher=lambda: (None, "skip"),
        now_fn=_now,
    )
    res = poller.run_once()
    assert res["timbus_queries"] == 1 and res["RECOVERED_LIVE"] == 1
    # Route 2 was fetched 10s AFTER Route 1 -> its ingested timestamp must be 10s newer (not frozen to cycle start!)
    assert ingested_ts[2] - ingested_ts[1] == pytest.approx(10.0, abs=0.1)

    snap = poller.get_health_snapshot()
    by_code = {r["route_code"]: r for r in snap["route_health"]}
    assert by_code["01"]["newest_crawl_age_sec"]["avg"] > by_code["02"]["newest_crawl_age_sec"]["avg"]

    # Advance wall-clock by 20s -> get_health_snapshot() shifts ages dynamically by +20s
    clock[0] += 20.0
    snap_later = poller.get_health_snapshot()
    by_code_later = {r["route_code"]: r for r in snap_later["route_health"]}
    assert by_code_later["02"]["newest_crawl_age_sec"]["avg"] == pytest.approx(
        by_code["02"]["newest_crawl_age_sec"]["avg"] + 20.0, abs=0.2
    )

    out = capsys.readouterr().out
    assert "ready(>=150s)=1 warmup=1 fallback=0 / 2" in out
    assert "ready(>=270s)=1 warmup=1 fallback=0 / 2" in out
    assert "R/W/F" in out


def test_speed_worker_restart_hydrates_from_speed_view_db_without_reset(tmp_path):
    """Simulates stopping and restarting SpeedWorker quickly: 3m/5m windows & counts survive restart."""
    rel_db = Path("data/releases/3026d7f899514b4d80ed0d669df1108c/serving_bus_system.db")
    if not rel_db.is_file():
        pytest.skip("active release serving DB not present")

    view_db = tmp_path / "speed_view.db"
    store1 = SpeedViewStore(view_db, read_only=False)
    svc1 = BusMapServingService(db_path=str(rel_db), load_model=False)
    shape_pts = svc1._da.get_shape_points(2, "go")
    assert len(shape_pts) >= 20

    # Pick 7 points along Route 02 'go' spaced ~250m apart
    sample_pts = [shape_pts[0]]
    for pt in shape_pts[1:]:
        if pt[3] - sample_pts[-1][3] >= 250.0:
            sample_pts.append(pt)
        if len(sample_pts) >= 7:
            break
    assert len(sample_pts) == 7

    t0 = 1_795_100_000.0
    clock = [t0]
    step_idx = [0]

    def _fetch(rid, d):
        if rid == 2 and d == 0:
            pt = sample_pts[step_idx[0]]
            v = BusVehicleDTO(
                id=9999,
                plate="29B-777.77",
                route_id=2,
                direction=0,
                lat=pt[1],
                lng=pt[2],
                speed_kmh=18.0,
                updated_at=datetime.fromtimestamp(clock[0] - 5.0, tz=timezone.utc).isoformat(),
            )
            return SimpleNamespace(upstream_status="ok", vehicles=[v])
        return SimpleNamespace(upstream_status="ok", vehicles=[])

    # Run 6 cycles (0..250s -> 6 pings, 50s apart -> span 250s => 3m READY, 5m WARMUP)
    svc1.get_poller_route_ids = lambda: [2]
    poller1 = SpeedLayerPoller(
        svc1,
        stagger_delay_sec=0.0,
        route_fetcher=_fetch,
        incident_fetcher=lambda: (None, "skip"),
        now_fn=lambda: clock[0],
        view_store=store1,
        writer_session_id="sess-1",
    )
    for i in range(6):
        step_idx[0] = i
        clock[0] = t0 + i * 50.0
        poller1.run_once()
    store1.close()

    # Restart SpeedWorker 10s later with brand new empty BusMapServingService + new session!
    clock[0] = t0 + 260.0
    store2 = SpeedViewStore(view_db, read_only=False)
    svc2 = BusMapServingService(db_path=str(rel_db), load_model=False)
    svc2.get_poller_route_ids = lambda: [2]
    poller2 = SpeedLayerPoller(
        svc2,
        stagger_delay_sec=0.0,
        route_fetcher=_fetch,
        incident_fetcher=lambda: (None, "skip"),
        now_fn=lambda: clock[0],
        view_store=store2,
        writer_session_id="sess-2",
    )
    hyd = poller2.hydrate_from_store(lookback_sec=600.0)
    assert hyd["batches"] == 6
    assert hyd["vehicles"] == 1
    assert poller2._cycle_count == 6

    # Immediately run 1 more cycle (at t0 + 300s -> 7th ping => span 300s -> BOTH 3m and 5m READY!)
    step_idx[0] = 6
    clock[0] = t0 + 300.0
    poller2.run_once()

    w3, w5, st3, st5 = svc2._causal.vehicle_speed_windows(2, 0, "29B77777")
    assert st3 == "ready" and w3 >= 150.0
    assert st5 == "ready" and w5 >= 270.0

    # Verify reader load_health also shifts ages when queried 25s later
    reader = SpeedViewStore(view_db, read_only=True)
    h0 = reader.load_health(clock[0])
    h25 = reader.load_health(clock[0] + 25.0)
    r0 = [r for r in h0["route_health"] if r["route_code"] == "02"][0]
    r25 = [r for r in h25["route_health"] if r["route_code"] == "02"][0]
    assert r0["ready_3m"] == 1 and r0["ready_5m"] == 1
    assert r25["newest_crawl_age_sec"]["avg"] == pytest.approx(r0["newest_crawl_age_sec"]["avg"] + 25.0, abs=0.2)
    reader.close()
    store2.close()


def test_model_runtime_exposes_dataset_summary_on_active_release():
    model_dir = Path("data/releases/3026d7f899514b4d80ed0d669df1108c/model")
    if not (model_dir / "manifest.json").is_file():
        pytest.skip("active release model not present")
    rt = ModelRuntime.load(str(model_dir))
    assert rt.available
    ds = rt.identity.get("dataset")
    assert isinstance(ds, dict)
    assert ds["fit_start"] == "2026-11-04"
    assert ds["fit_end"] == "2026-11-17"
    assert ds["train_start"] == "2026-11-18"
    assert ds["train_end"] == "2026-12-05"
    assert ds["validation_start"] == "2026-12-11"
    assert ds["validation_end"] == "2026-12-12"
    assert ds["test_start"] == "2026-12-13"
    assert ds["test_end"] == "2026-12-19"
    assert ds["rows_by_split"]["train"] > 0
    assert ds["test_metrics"]["model_mae"] > 0


def test_serving_app_rejects_embedded_mode_and_supports_external_or_disabled(monkeypatch):
    from fastapi.testclient import TestClient
    from modules.eta.web_demo import app as web_app

    assert not hasattr(web_app, "speed_poller")

    monkeypatch.delenv("DISABLE_SPEED_POLLER", raising=False)
    monkeypatch.delenv("SPEED_LAYER_MODE", raising=False)
    assert web_app._resolve_speed_layer_mode() == "external"

    monkeypatch.setenv("SPEED_LAYER_MODE", "disabled")
    assert web_app._resolve_speed_layer_mode() == "disabled"

    monkeypatch.setenv("SPEED_LAYER_MODE", "external")
    monkeypatch.setenv("DISABLE_SPEED_POLLER", "1")
    assert web_app._resolve_speed_layer_mode() == "disabled"

    monkeypatch.delenv("DISABLE_SPEED_POLLER", raising=False)
    monkeypatch.setenv("SPEED_LAYER_MODE", "embedded")
    with pytest.raises(ValueError, match="Unsupported SPEED_LAYER_MODE"):
        web_app._resolve_speed_layer_mode()

    # Verify /api/health in disabled (no speed) mode stays healthy
    monkeypatch.setattr(web_app, "_SPEED_LAYER_MODE", "disabled")
    monkeypatch.setattr(web_app, "speed_view_store", None)
    client = TestClient(web_app.app)
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["poller"]["mode"] == "disabled"
    assert body["poller"]["status"] == "disabled"
    assert body["healthy"] is True
