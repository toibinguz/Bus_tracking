"""Contract & integration tests for B04: Serving auto-adaptation, fail-closed pointer, and baseline-model guard."""
from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
import shutil
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from config.system_config import TZ_HANOI
from modules.eta.serving.dto import BusVehicleDTO, RouteLiveResponse
from modules.eta.serving.model_runtime import ModelRuntime
from modules.eta.serving.serving_service import BusMapServingService
from modules.lakehouse.layout import DataLayout
from modules.lakehouse.release_bundle import ServingReleaseError, package_release, publish_release
from tests.lakehouse.test_b03_release_bundle import _build_full_ml_artifacts


def _make_fixed_live_vehicle(service: BusMapServingService, route_code: str = "02", *, now_epoch: float):
    rid = service.resolve_route_id(route_code)
    assert rid is not None
    pts = service._da.get_shape_points(rid, "go")
    st_resp = service._da.get_route_stations(rid, "go")
    assert pts and st_resp and len(st_resp.stations) >= 6
    target_st = st_resp.stations[5]
    target_order = target_st.station_order
    # Pick a shape point strictly between station 1 and station 3, with tangent heading
    s_min = st_resp.stations[1].cum_distance_m + 50.0
    s_max = min(target_st.cum_distance_m - 300.0, st_resp.stations[3].cum_distance_m)
    bus_idx = next((i for i, p in enumerate(pts[:-1]) if s_min <= p[3] <= s_max), 2)
    bus_pt = pts[bus_idx]
    next_pt = pts[min(bus_idx + 1, len(pts) - 1)]
    d_lat = next_pt[1] - bus_pt[1]
    d_lon = (next_pt[2] - bus_pt[2]) * math.cos(math.radians(bus_pt[1]))
    deg = math.degrees(math.atan2(d_lon, d_lat)) % 360.0
    iso_now = datetime.fromtimestamp(now_epoch, tz=TZ_HANOI).isoformat()
    v = BusVehicleDTO(
        id=9001,
        plate="29B99901",
        route_id=rid,
        direction=0,
        lat=bus_pt[1],
        lng=bus_pt[2],
        deg=deg,
        speed_kmh=22.0,
        updated_at=iso_now,
    )
    prev_idx = max(0, bus_idx - 2)
    prev_pt = pts[prev_idx]
    v_prev = v.model_copy(
        update={
            "lat": prev_pt[1],
            "lng": prev_pt[2],
            "updated_at": datetime.fromtimestamp(now_epoch - 180.0, tz=TZ_HANOI).isoformat(),
        }
    )
    return rid, target_order, v, v_prev


def test_ac4_1_zero_pointer_fails_closed(tmp_path, monkeypatch):
    empty_root = tmp_path / "empty_data"
    empty_root.mkdir(parents=True)

    # Absent serving_current.json with explicit data_root -> fail-closed
    with pytest.raises(ServingReleaseError, match="serving_current.json"):
        BusMapServingService(data_root=empty_root)

    # Absent serving_current.json with BUS_DATA_ROOT -> fail-closed
    monkeypatch.setenv("BUS_DATA_ROOT", str(empty_root))
    with pytest.raises(ServingReleaseError, match="serving_current.json"):
        BusMapServingService()

    # Absent serving_current.json even if legacy-named DB sits in data_root -> still fail-closed
    (empty_root / "serving_bus_system.db").write_bytes(b"legacy-ignored")
    with pytest.raises(ServingReleaseError, match="serving_current.json"):
        BusMapServingService(data_root=empty_root)

    # ModelRuntime.load(None) returns unavailable (no CAUSAL_MODEL_DIR fallback)
    assert ModelRuntime.load(None).available is False


def test_ac4_2_corrupt_pointer_fails_closed_without_legacy_fallback(tmp_path):
    layout, staging_db, res = _build_full_ml_artifacts(tmp_path)
    r1 = package_release(
        layout.data_root,
        serving_db_src=staging_db,
        mode="baseline_only",
        snapshot_id=res["silver"]["snapshot_id"],
        baseline_build_id=res["baseline"]["build_id"],
        fit_end_date=res["baseline"]["fit_end_date"],
        routes=res["baseline"]["routes"],
        release_id="rel-ok",
    )
    publish_release(layout.data_root, r1)

    # Case 1: corrupt JSON in serving_current.json
    saved_ptr = layout.current_pointer.read_bytes()
    layout.current_pointer.write_text("{bad-json", encoding="utf-8")
    with pytest.raises(ServingReleaseError):
        BusMapServingService(data_root=layout.data_root)

    # Case 2: pointer references missing release dir
    layout.current_pointer.write_text(
        json.dumps({"release_id": "missing-rel", "release_relpath": "releases/missing-rel"}),
        encoding="utf-8",
    )
    with pytest.raises(ServingReleaseError):
        BusMapServingService(data_root=layout.data_root)

    # Case 3: corrupted DB byte inside pointed release
    layout.current_pointer.write_bytes(saved_ptr)
    db_file = r1 / "serving_bus_system.db"
    raw = bytearray(db_file.read_bytes())
    raw[-1] ^= 0xFF
    db_file.write_bytes(bytes(raw))
    with pytest.raises(ServingReleaseError):
        BusMapServingService(data_root=layout.data_root)


def test_ac4_3_valid_pointer_auto_adaptation_and_health_metadata(tmp_path, monkeypatch):
    layout, staging_db, res = _build_full_ml_artifacts(tmp_path)

    r_ml = package_release(
        layout.data_root,
        serving_db_src=staging_db,
        mode="full_ml",
        snapshot_id=res["silver"]["snapshot_id"],
        baseline_build_id=res["baseline"]["build_id"],
        fit_end_date=res["baseline"]["fit_end_date"],
        routes=res["baseline"]["routes"],
        model_dir_src=res["train"]["model_dir"],
        release_id="rel-ml",
    )
    publish_release(layout.data_root, r_ml)

    # Auto-adapt via BUS_DATA_ROOT without db_path or model_dir
    monkeypatch.setenv("BUS_DATA_ROOT", str(layout.data_root))
    svc_ml = BusMapServingService()
    assert svc_ml._runtime.available is True
    assert svc_ml.source_info["release_id"] == "rel-ml"
    assert svc_ml.source_info["release_mode"] == "full_ml"
    assert svc_ml.source_info["batch_snapshot_id"] == res["silver"]["snapshot_id"]
    assert svc_ml.source_info["batch_build_id"] == res["baseline"]["build_id"]
    assert svc_ml.source_info["batch_fit_end_date"] == res["baseline"]["fit_end_date"]
    assert svc_ml.source_info["baseline_parity"] == "verified"

    # Verify /api/health reports release metadata cleanly
    from modules.eta.web_demo import app as web_app

    monkeypatch.setattr(web_app, "service", svc_ml)
    monkeypatch.setattr(web_app, "_SPEED_LAYER_MODE", "embedded")
    monkeypatch.setattr(web_app, "speed_poller", SimpleNamespace(get_health_snapshot=lambda: {"status": "running", "circuit_state": "CLOSED"}))
    client = TestClient(web_app.app)
    health_ml = client.get("/api/health").json()
    assert health_ml["status"] == "healthy"
    assert health_ml["model_status"] == "candidate_unverified"
    assert health_ml["model_available"] is True
    assert health_ml["release_id"] == "rel-ml"
    assert health_ml["batch_snapshot_id"] == res["silver"]["snapshot_id"]
    assert health_ml["batch_build_id"] == res["baseline"]["build_id"]
    assert health_ml["batch_fit_end_date"] == res["baseline"]["fit_end_date"]
    assert health_ml["baseline_parity"] == "verified"

    # Now switch to baseline_only release: model_status == "baseline_only" and health stays healthy
    r_base = package_release(
        layout.data_root,
        serving_db_src=staging_db,
        mode="baseline_only",
        snapshot_id=res["silver"]["snapshot_id"],
        baseline_build_id=res["baseline"]["build_id"],
        fit_end_date=res["baseline"]["fit_end_date"],
        routes=res["baseline"]["routes"],
        release_id="rel-base",
    )
    publish_release(layout.data_root, r_base)

    svc_base = BusMapServingService(data_root=layout.data_root)
    assert svc_base._runtime.available is False
    assert svc_base.source_info["model_status"] == "baseline_only"
    assert svc_base.source_info["baseline_parity"] == "baseline_only"
    assert svc_base.source_info["release_id"] == "rel-base"

    monkeypatch.setattr(web_app, "service", svc_base)
    health_base = client.get("/api/health").json()
    assert health_base["status"] == "healthy"
    assert health_base["model_available"] is False
    assert health_base["model_status"] == "baseline_only"
    assert health_base["release_id"] == "rel-base"
    assert health_base["baseline_parity"] == "baseline_only"


def test_ac4_4_ac4_5_baseline_model_mismatch_and_missing_provenance_fail_closed(tmp_path, monkeypatch):
    layout, staging_db, res = _build_full_ml_artifacts(tmp_path)

    # AC4.4: DB build_id=A paired with Model having provenance.baseline_build_id=B -> disabled_baseline_mismatch
    mismatched_model = tmp_path / "mismatched_model"
    shutil.copytree(res["train"]["model_dir"], mismatched_model)
    m_doc = json.loads((mismatched_model / "manifest.json").read_text(encoding="utf-8"))
    m_doc["provenance"]["baseline_build_id"] = "deadbeef" * 4
    (mismatched_model / "manifest.json").write_text(json.dumps(m_doc), encoding="utf-8")

    svc_mismatch = BusMapServingService(db_path=str(staging_db), model_dir=str(mismatched_model))
    assert svc_mismatch._runtime.available is False
    assert svc_mismatch.source_info["model_status"] == "disabled_baseline_mismatch"
    assert svc_mismatch.source_info["baseline_parity"] == "mismatch"

    # Calling get_station_eta falls back cleanly to baseline with fallback_reason="model_unavailable"
    fixed_now = time.time()
    rid, target_order, v, _v_prev = _make_fixed_live_vehicle(svc_mismatch, "02", now_epoch=fixed_now)
    class _FixedDtMismatch(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(fixed_now, tz=tz)

    monkeypatch.setattr("modules.eta.serving.serving_service.datetime", _FixedDtMismatch)
    monkeypatch.setattr(
        "modules.eta.serving.serving_service.fetch_live_vehicles_for_route",
        lambda route_id, direction: RouteLiveResponse(
            route_id=route_id, route_code="02", direction=direction, direction_str="go",
            timestamp=v.updated_at, count=1, vehicles=[v], upstream_status="ok",
        ),
    )
    svc_mismatch._da.get_timbus_anchors = lambda *args, **kwargs: (False, [])
    resp = svc_mismatch.get_station_eta("02", 0, target_order)
    assert resp is not None
    assert len(resp.buses) == 1
    assert resp.buses[0].eta_seconds >= 5.0
    assert resp.buses[0].prediction_source == "baseline_fallback"
    assert resp.buses[0].fallback_reason == "model_unavailable"

    # Also mismatch on fit_end_date alone disables ML
    mismatched_fit = tmp_path / "mismatched_fit"
    shutil.copytree(res["train"]["model_dir"], mismatched_fit)
    mf_doc = json.loads((mismatched_fit / "manifest.json").read_text(encoding="utf-8"))
    mf_doc["provenance"]["baseline_fit_end_date"] = "2026-12-01"
    (mismatched_fit / "manifest.json").write_text(json.dumps(mf_doc), encoding="utf-8")
    svc_fit_mismatch = BusMapServingService(db_path=str(staging_db), model_dir=str(mismatched_fit))
    assert svc_fit_mismatch._runtime.available is False
    assert svc_fit_mismatch.source_info["model_status"] == "disabled_baseline_mismatch"

    # AC4.5: Model without provenance.baseline_build_id -> disabled fail-closed ("missing_provenance")
    missing_prov_model = tmp_path / "missing_prov_model"
    shutil.copytree(res["train"]["model_dir"], missing_prov_model)
    leg_doc = json.loads((missing_prov_model / "manifest.json").read_text(encoding="utf-8"))
    leg_doc["provenance"].pop("baseline_build_id", None)
    leg_doc["provenance"].pop("baseline_fit_end_date", None)
    (missing_prov_model / "manifest.json").write_text(json.dumps(leg_doc), encoding="utf-8")

    svc_no_prov = BusMapServingService(db_path=str(staging_db), model_dir=str(missing_prov_model))
    assert svc_no_prov._runtime.available is False
    assert svc_no_prov.source_info["baseline_parity"] == "missing_provenance"
    assert svc_no_prov.source_info["model_status"] == "disabled_missing_provenance"

    # Isolated custom data_root without pointer fails closed even if legacy DB filename exists
    isolated_root = tmp_path / "isolated_no_ptr"
    isolated_root.mkdir(parents=True)
    shutil.copy2(staging_db, isolated_root / "serving_bus_system.db")
    with pytest.raises(ServingReleaseError, match="serving_current.json"):
        BusMapServingService(data_root=isolated_root)
