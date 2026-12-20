"""Contract & integration tests for B05: continuous batch reprocessing pipeline and workspace GC."""
from __future__ import annotations

from argparse import Namespace
from datetime import datetime
import json
from pathlib import Path
import time

import pytest

from config.system_config import TZ_HANOI
from modules.eta.serving.dto import RouteLiveResponse
from modules.eta.serving.serving_service import BusMapServingService
from modules.lakehouse.continuous_pipeline import cleanup_workspace, run_continuous_batch
from modules.lakehouse.hdfs.spark_adapter import SparkAdapter, cli_spec
from modules.lakehouse.layout import DataLayout, WindowPolicy, find_temp_artifacts
from modules.lakehouse.pipeline.spec import PipelineSpec, logic_version
from modules.lakehouse.release_bundle import (
    ServingReleaseError,
    read_current_pointer,
    rollback_release,
    verify_release,
)
from tests.eta.test_b04_serving_release_adaptation import _make_fixed_live_vehicle
from tests.lakehouse.test_b01_layout_window_contract import _build_multi_day_data_root

_POLICY = WindowPolicy(fit_days=2, valid_days=1, test_days=2, min_train_days=2)


def test_ac5_1_single_data_root_end_to_end_and_serving_prediction(tmp_path, monkeypatch):
    days = (
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    )
    layout, _ = _build_multi_day_data_root(tmp_path / "data", days, route_code="02")
    receipt = run_continuous_batch(
        layout.data_root,
        release_mode="full_ml",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        train_rounds=8,
        train_max_depth=3,
        train_device="cpu",
        train_use_validation=True,
        release_id="r1",
    )

    assert receipt["release_id"] == "r1"
    assert receipt["published"] is True
    assert receipt["model_build_id"] is not None
    assert receipt["baseline_build_id"] is not None
    assert receipt["snapshot_id"] is not None
    assert receipt["window"] == {
        "silver_start": "2026-12-03",
        "fit_end_date": "2026-12-04",
        "from_day": "2026-12-05",
        "validation_start": "2026-12-07",
        "test_start": "2026-12-08",
        "to_day": "2026-12-09",
    }

    ptr = read_current_pointer(layout.data_root)
    assert ptr is not None and ptr["release_id"] == "r1"
    assert find_temp_artifacts(layout.data_root) == []

    monkeypatch.setenv("BUS_DATA_ROOT", str(layout.data_root))
    svc = BusMapServingService()
    assert svc.source_info["release_id"] == "r1"
    assert svc.source_info["release_mode"] == "full_ml"
    assert svc._runtime.available is True

    fixed_now = time.time()
    rid, target_order, v, v_prev = _make_fixed_live_vehicle(svc, "02", now_epoch=fixed_now)
    svc.ingest_speed_layer_vehicles(rid, 0, [v_prev], fixed_now - 180.0, update_live_cache=False)

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(fixed_now, tz=tz)

    monkeypatch.setattr("modules.eta.serving.serving_service.datetime", _FixedDatetime)
    monkeypatch.setattr(
        "modules.eta.serving.serving_service.fetch_live_vehicles_for_route",
        lambda route_id, direction: RouteLiveResponse(
            route_id=route_id,
            route_code="02",
            direction=direction,
            direction_str="go",
            timestamp=v.updated_at,
            count=1,
            vehicles=[v],
            upstream_status="ok",
        ),
    )
    svc._da.get_timbus_anchors = lambda *args, **kwargs: (False, [])
    resp = svc.get_station_eta("02", 0, target_order)
    assert resp is not None and len(resp.buses) == 1
    assert resp.buses[0].prediction_source == "ml_calibrated"
    assert resp.buses[0].fallback_reason == "ok"


def test_ac5_1b_baseline_only_explicit_window_and_upfront_validation(tmp_path, monkeypatch):
    days = ("2026-12-03", "2026-12-04", "2026-12-05")
    data_root = tmp_path / "data_base"
    _build_multi_day_data_root(data_root, days, route_code="02")

    # Baseline-only explicit window without feature keys must succeed cleanly
    receipt = run_continuous_batch(
        data_root,
        release_mode="baseline_only",
        explicit_window={"silver_start": "2026-12-03", "fit_end_date": "2026-12-05"},
        routes=("02",),
        workers=1,
    )
    assert receipt["release_mode"] == "baseline_only"
    assert receipt["model_build_id"] is None
    assert receipt["features_build_id"] is None
    assert receipt["published"] is True

    svc = BusMapServingService(data_root=data_root)
    assert svc.source_info["release_id"] == receipt["release_id"]
    assert svc.source_info["release_mode"] == "baseline_only"
    assert svc.source_info["model_status"] == "baseline_only"

    fixed_now = time.time()
    rid, target_order, v, v_prev = _make_fixed_live_vehicle(svc, "02", now_epoch=fixed_now)
    svc.ingest_speed_layer_vehicles(rid, 0, [v_prev], fixed_now - 180.0, update_live_cache=False)

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(fixed_now, tz=tz)

    monkeypatch.setattr("modules.eta.serving.serving_service.datetime", _FixedDatetime)
    monkeypatch.setattr(
        "modules.eta.serving.serving_service.fetch_live_vehicles_for_route",
        lambda route_id, direction: RouteLiveResponse(
            route_id=route_id, route_code="02", direction=direction, direction_str="go",
            timestamp=v.updated_at, count=1, vehicles=[v], upstream_status="ok",
        ),
    )
    svc._da.get_timbus_anchors = lambda *args, **kwargs: (False, [])
    resp = svc.get_station_eta("02", 0, target_order)
    assert resp is not None and len(resp.buses) == 1
    assert resp.buses[0].prediction_source == "baseline_fallback"

    # Upfront fail-fast guards must abort BEFORE calling run_pipeline
    called = False

    def _boom(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("run_pipeline should not run")

    monkeypatch.setattr("modules.lakehouse.continuous_pipeline.run_pipeline", _boom)
    with pytest.raises(ValueError, match="validation_start"):
        run_continuous_batch(
            data_root,
            release_mode="full_ml",
            explicit_window={
                "silver_start": "2026-12-03",
                "fit_end_date": "2026-12-03",
                "from_day": "2026-12-04",
                "test_start": "2026-12-05",
                "to_day": "2026-12-05",
            },
            routes=("02",),
            train_use_validation=True,
        )
    with pytest.raises(ServingReleaseError, match="already exists"):
        run_continuous_batch(
            data_root,
            release_mode="baseline_only",
            explicit_window={"silver_start": "2026-12-03", "fit_end_date": "2026-12-05"},
            routes=("02",),
            release_id=receipt["release_id"],
        )
    assert called is False


def test_ac5_2_new_raw_day_expands_window_and_rollback_switches_back(tmp_path):
    base_days = (
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    )
    data_root = tmp_path / "data"
    layout, _ = _build_multi_day_data_root(data_root, base_days, route_code="02")
    r1 = run_continuous_batch(
        data_root,
        release_mode="full_ml",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        train_rounds=8,
        train_max_depth=3,
        release_id="r1",
    )

    # Append a new day in raw/ without updating any config file
    _build_multi_day_data_root(data_root, ("2026-12-10",), route_code="02")
    r2 = run_continuous_batch(
        data_root,
        release_mode="full_ml",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        train_rounds=8,
        train_max_depth=3,
        release_id="r2",
    )

    assert r2["window"]["to_day"] == "2026-12-10"
    assert r2["window"]["to_day"] != r1["window"]["to_day"]
    assert r2["snapshot_id"] != r1["snapshot_id"]
    assert r2["baseline_build_id"] != r1["baseline_build_id"]

    ptr2 = read_current_pointer(data_root)
    assert ptr2 is not None
    assert ptr2["release_id"] == "r2"
    assert ptr2["previous_release_id"] == "r1"

    svc2 = BusMapServingService(data_root=data_root)
    assert svc2.source_info["release_id"] == "r2"
    assert svc2.source_info["batch_snapshot_id"] == r2["snapshot_id"]

    rollback_release(data_root)
    svc_rb = BusMapServingService(data_root=data_root)
    assert svc_rb.source_info["release_id"] == "r1"
    assert svc_rb.source_info["batch_snapshot_id"] == r1["snapshot_id"]


def test_ac5_3_dry_run_no_publish_preserves_pointer(tmp_path):
    days = (
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    )
    data_root = tmp_path / "data"
    _build_multi_day_data_root(data_root, days, route_code="02")
    run_continuous_batch(
        data_root,
        release_mode="baseline_only",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        release_id="r-live",
        publish=True,
    )
    ptr_before = read_current_pointer(data_root)
    assert ptr_before is not None and ptr_before["release_id"] == "r-live"

    dry = run_continuous_batch(
        data_root,
        release_mode="baseline_only",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        release_id="r-dry",
        publish=False,
    )
    assert dry["published"] is False
    assert dry["pointer"] is None
    assert dry["preflight_passed"] is True
    assert dry["release_manifest"]["release_id"] == "r-dry"
    assert (DataLayout(data_root).releases_dir / "r-dry").is_dir()
    assert verify_release(dry["release_dir"])["release_id"] == "r-dry"
    assert find_temp_artifacts(data_root) == []

    ptr_after = read_current_pointer(data_root)
    assert ptr_after == ptr_before
    svc = BusMapServingService(data_root=data_root)
    assert svc.source_info["release_id"] == "r-live"


def test_ac5_4_spark_cli_spec_dynamic_post_nov19_window_parity(tmp_path, monkeypatch):
    stages = ("silver", "baseline", "features", "serving")
    local_spec = PipelineSpec(
        stages=stages,
        routes=("02",),
        silver_start="2026-12-01",
        fit_end_date="2026-12-04",
        from_day="2026-12-05",
        validation_start="2026-12-07",
        test_start="2026-12-08",
        to_day="2026-12-10",
    )
    args = Namespace(
        routes=["02"],
        all_routes=False,
        silver_start="2026-12-01",
        fit_end_date="2026-12-04",
        from_day="2026-12-05",
        validation_start="2026-12-07",
        test_start="2026-12-08",
        to_day="2026-12-10",
        no_valid=False,
        forecast_every=local_spec.forecast_every,
        feature_routes=None,
        snapshot="0" * 64,
        baseline_build_id="1" * 32,
    )
    spark_spec = cli_spec(args, stages)
    assert spark_spec == local_spec

    # Wire SparkAdapter through gold_args/baseline/features with mocked spark runners
    adapter = SparkAdapter(args)
    gold_args = adapter.gold_args(spark_spec, {"silver": {"snapshot_id": "a" * 64}})
    assert gold_args.fit_end_date == "2026-12-04"
    assert gold_args.from_day == "2026-12-05"
    assert gold_args.to_day == "2026-12-10"
    assert gold_args.test_start == "2026-12-08"
    assert gold_args.snapshot == "a" * 64
    assert gold_args.no_valid is False

    seen = {}

    def _fake_baseline(spec_in, args_in, silver_in):
        seen["baseline"] = (spec_in, args_in, silver_in)
        return {"build_id": "b" * 32, "snapshot_id": silver_in["snapshot_id"], "logic_version": logic_version()}

    def _fake_features(spec_in, args_in, silver_in, base_in):
        seen["features"] = (spec_in, args_in, silver_in, base_in)
        return {"build_id": "c" * 32, "baseline_build_id": base_in["build_id"], "logic_version": logic_version()}

    monkeypatch.setattr("modules.lakehouse.hdfs.gold_baseline_spark.execute", _fake_baseline)
    monkeypatch.setattr("modules.lakehouse.hdfs.gold_features_spark.execute", _fake_features)
    base_res = adapter.baseline(spark_spec, {"silver": {"snapshot_id": "a" * 64}})
    feat_res = adapter.features(spark_spec, {"silver": {"snapshot_id": "a" * 64}, "baseline": base_res})
    assert base_res["logic_version"] == feat_res["logic_version"] == logic_version()
    assert seen["baseline"][0] == spark_spec
    assert seen["features"][3]["build_id"] == "b" * 32

    data_root = tmp_path / "hdfs_stub"
    _build_multi_day_data_root(data_root, ("2026-12-03", "2026-12-04", "2026-12-05"), route_code="02")
    with pytest.raises(NotImplementedError, match=r"scripts/batch\.py hdfs"):
        run_continuous_batch(
            data_root,
            mode="hdfs-spark",
            release_mode="baseline_only",
            explicit_window={"silver_start": "2026-12-03", "fit_end_date": "2026-12-05"},
            routes=("02",),
        )
    with pytest.raises(ValueError, match="mode"):
        run_continuous_batch(data_root, mode="bad-mode")
    with pytest.raises(ValueError, match="release_mode"):
        run_continuous_batch(data_root, release_mode="bad-release")


def test_ac5_5_workspace_garbage_collection_across_3_runs(tmp_path):
    days_r1 = (
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    )
    data_root = tmp_path / "data"
    layout, _ = _build_multi_day_data_root(data_root, days_r1, route_code="02")
    layout.metadata_dir.mkdir(parents=True, exist_ok=True)
    meta_sentinel = layout.metadata_dir / "checkpoint.json"
    meta_sentinel.write_text('{"keep": true}\n', encoding="utf-8")
    legacy_db = layout.data_root / "serving_bus_system.db"
    legacy_db.write_bytes(b"legacy-db-sentinel")
    raw_before = sorted(
        (p.relative_to(layout.raw_dir).as_posix(), p.read_bytes())
        for p in layout.raw_dir.rglob("*")
        if p.is_file()
    )

    r1 = run_continuous_batch(
        data_root,
        release_mode="full_ml",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        train_rounds=6,
        train_max_depth=3,
        release_id="r1",
        prune=False,
    )

    _build_multi_day_data_root(data_root, ("2026-12-10",), route_code="02")
    r2 = run_continuous_batch(
        data_root,
        release_mode="full_ml",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        train_rounds=6,
        train_max_depth=3,
        release_id="r2",
        prune=False,
    )

    # Inject incomplete layer/release build directories, orphan root parquet, & leftover temp files before R3 pruned run
    incomplete_dir = layout.baseline_dir / "builds" / "deadbeefincomplete"
    incomplete_dir.mkdir(parents=True, exist_ok=True)
    (incomplete_dir / "partial.parquet").write_bytes(b"incomplete")
    orphan_root_pq = layout.baseline_dir / "part-00000.snappy.parquet"
    orphan_root_pq.write_bytes(b"legacy-orphan")
    incomplete_rel = layout.releases_dir / "broken-rel"
    incomplete_rel.mkdir(parents=True, exist_ok=True)
    (incomplete_rel / "partial.db").write_bytes(b"partial")
    leftover_tmp = layout.data_root / "serving_bus_system.db.tmp"
    leftover_tmp.write_bytes(b"tmp")
    staging_leftover = layout.releases_dir / ".staging-orphan"
    staging_leftover.mkdir(parents=True, exist_ok=True)
    (staging_leftover / "junk.txt").write_text("junk", encoding="utf-8")

    _build_multi_day_data_root(data_root, ("2026-12-11",), route_code="02")
    r3 = run_continuous_batch(
        data_root,
        release_mode="full_ml",
        window_policy=_POLICY,
        routes=("02",),
        workers=1,
        train_rounds=6,
        train_max_depth=3,
        release_id="r3",
        prune=True,
        keep_releases=2,
        keep_builds=1,
    )

    assert r3["cleanup"] is not None
    assert not incomplete_dir.exists()
    assert not orphan_root_pq.exists()
    assert not incomplete_rel.exists()
    assert not leftover_tmp.exists()
    assert not staging_leftover.exists()
    assert find_temp_artifacts(data_root) == []

    # Standardized lakehouse layout: logs live under data/logs/, builds separate data/audit/artifact/eval
    assert layout.logs_dir.is_dir() and any(layout.logs_dir.glob("batch_*.log"))
    assert not (layout.lakehouse_dir / "logs").exists()
    assert (layout.silver_dir / "builds" / r3["snapshot_id"] / "data" / "route_projected_telemetry").is_dir()
    assert (layout.silver_dir / "builds" / r3["snapshot_id"] / "audit" / "reference.json").is_file()
    assert (layout.features_dir / "builds" / r3["features_build_id"] / "data").is_dir()
    assert (layout.features_dir / "builds" / r3["features_build_id"] / "audit" / "feature_inputs.json").is_file()
    assert (layout.models_dir / "builds" / r3["model_build_id"] / "manifest.json").is_file()
    assert (layout.models_dir / "builds" / r3["model_build_id"] / "artifact" / "model.json").is_file()
    assert (layout.models_dir / "builds" / r3["model_build_id"] / "eval" / "test_predictions").is_dir()

    # With keep_builds=1 and self-contained releases/, only active R3 builds remain in lakehouse/
    assert r3["cleanup"]["removed_builds"]
    for layer_dir, r1_id, r2_id, r3_id in (
        (layout.silver_dir, r1["snapshot_id"], r2["snapshot_id"], r3["snapshot_id"]),
        (layout.baseline_dir, r1["baseline_build_id"], r2["baseline_build_id"], r3["baseline_build_id"]),
        (layout.features_dir, r1["features_build_id"], r2["features_build_id"], r3["features_build_id"]),
        (layout.models_dir, r1["model_build_id"], r2["model_build_id"], r3["model_build_id"]),
    ):
        present = {p.name for p in (layer_dir / "builds").iterdir() if p.is_dir()}
        assert present == {r3_id}
        assert r1_id not in present and r2_id not in present

    remaining_releases = sorted(p.name for p in layout.releases_dir.iterdir() if p.is_dir())
    assert remaining_releases == ["r2", "r3"]
    assert verify_release(layout.releases_dir / "r3")["release_id"] == "r3"
    rollback_release(data_root)
    assert verify_release(layout.releases_dir / "r2")["release_id"] == "r2"

    # raw/, metadata/, and legacy files remain untouched
    for rel, content in raw_before:
        assert (layout.raw_dir / rel).read_bytes() == content
    assert meta_sentinel.read_text(encoding="utf-8") == '{"keep": true}\n'
    assert legacy_db.read_bytes() == b"legacy-db-sentinel"

    # Corrupt layer manifest fails closed without deleting protected builds
    saved_manifest = (layout.baseline_dir / "manifest.json").read_text(encoding="utf-8")
    (layout.baseline_dir / "manifest.json").write_text("{corrupt", encoding="utf-8")
    with pytest.raises(ServingReleaseError):
        cleanup_workspace(data_root)
    (layout.baseline_dir / "manifest.json").write_text(saved_manifest, encoding="utf-8")


def test_stop_condition_3_no_temp_leftover_on_stage_failure(tmp_path, monkeypatch):
    data_root = tmp_path / "data_fail"
    layout, _ = _build_multi_day_data_root(data_root, ("2026-12-03", "2026-12-04", "2026-12-05"), route_code="02")
    bad_tmp = layout.data_root / "serving.tmp"
    bad_tmp.write_text("leftover", encoding="utf-8")

    def _fail_sync(*args, **kwargs):
        raise RuntimeError("injected serving sync failure")

    monkeypatch.setattr("modules.lakehouse.local_adapter.sync_gold_to_serving_db", _fail_sync)
    with pytest.raises(RuntimeError, match="injected serving sync failure"):
        run_continuous_batch(
            data_root,
            release_mode="baseline_only",
            explicit_window={"silver_start": "2026-12-03", "fit_end_date": "2026-12-05"},
            routes=("02",),
            workers=1,
        )
    assert find_temp_artifacts(data_root) == []
    assert not layout.current_pointer.exists()
