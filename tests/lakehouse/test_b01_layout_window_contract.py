"""Contract & integration tests for B01: DataLayout, relative manifests, WindowPolicy, zero-leakage, and temp cleanup."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import sqlite3
from unittest.mock import patch

import pyarrow.parquet as pq
import pytest

from config.system_config import TZ_HANOI
from modules.ingestion.gtfs import ingest_busmap_canonical as gtfs
from modules.lakehouse.hdfs import hf_bronze
from modules.lakehouse.hdfs.reference_export import load_reference
from modules.lakehouse.hdfs.spark_adapter import cli_spec
from modules.lakehouse.layout import (
    DataLayout,
    WindowPolicy,
    discover_raw_days,
    find_temp_artifacts,
    resolve_manifest,
    strip_abs_paths_for_disk,
)
from modules.lakehouse.local_adapter import LocalAdapter
from modules.lakehouse.pipeline.baseline import compute_route_baseline
from modules.lakehouse.pipeline.spec import PipelineSpec, encoded, logic_version, run_pipeline
from modules.lakehouse.serving_sync import SERVING_TABLES, _resolve_local_gold_dir, sync_gold_to_serving_db


def _run_local_helper(
    *,
    data_root: Path,
    routes: list[str],
    silver_start: str | None = None,
    fit_end_date: str | None = None,
    window_policy: WindowPolicy | None = None,
    export_features: bool = False,
    workers: int = 1,
) -> dict:
    from tempfile import TemporaryDirectory

    layout = DataLayout(data_root)
    if window_policy is not None:
        win = window_policy.resolve(discover_raw_days(layout.raw_dir), require_features=export_features)
        silver_start = silver_start or win["silver_start"]
        fit_end_date = fit_end_date or win["fit_end_date"]
        from_day = win["from_day"]
        to_day = win["to_day"]
        test_start = win["test_start"]
        val_start = win["validation_start"]
    else:
        from_day = to_day = test_start = val_start = None
    stages = ("silver", "baseline", "features", "serving") if export_features else ("silver", "baseline", "serving")
    spec = PipelineSpec(
        stages=stages,
        routes=tuple(sorted(set(routes))),
        silver_start=silver_start,
        fit_end_date=fit_end_date,
        from_day=from_day,
        to_day=to_day,
        test_start=test_start,
        validation_start=val_start,
    )
    layout.lakehouse_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=layout.lakehouse_dir) as tmp:
        static_db = Path(tmp) / "catalog.sqlite"
        gtfs.main(static_db)
        adapter = LocalAdapter(layout.raw_dir, layout.lakehouse_dir, load_reference(static_db), static_db, layout.data_root / "serving_bus_system.db", "test", workers)
        result = run_pipeline(spec, adapter)
    return dict(silver=result["silver"], gold_baseline=result["baseline"], serving_db=result["serving"])


def _build_multi_day_data_root(root: Path, days: tuple[str, ...], *, route_code: str = "02") -> tuple[DataLayout, dict]:
    layout = DataLayout(root)
    layout.raw_dir.mkdir(parents=True, exist_ok=True)
    tmp_ref_db = root / "_fixture_ref.sqlite"
    gtfs.main(tmp_ref_db)
    reference = load_reference(tmp_ref_db)
    tmp_ref_db.unlink()

    route_ids = {code: rid for rid, code in reference["routes"].items()}
    rid = route_ids[route_code]
    points = reference["shapes"][rid]["go"]
    selected = [points[0]]
    for pt in points[1:]:
        if pt[3] - selected[-1][3] >= 100:
            selected.append(pt)

    for day_idx, day in enumerate(days):
        bus_dir = layout.raw_dir / day / "bus"
        inc_dir = layout.raw_dir / day / "incidents"
        bus_dir.mkdir(parents=True, exist_ok=True)
        inc_dir.mkdir(parents=True, exist_ok=True)
        # Emit two separate runs per day so baseline fit has valid segments and features has train/val/test rows
        for trip_offset, hh in enumerate(("08:00:00", "14:00:00")):
            start = datetime.fromisoformat(f"{day}T{hh}+07:00")
            lines = []
            for i, (_, lat, lon, _) in enumerate(selected):
                stamp = (start + timedelta(seconds=i * 25)).isoformat()
                lines.append(
                    encoded(
                        {
                            "route_id": int(rid),
                            "vehicle_id": 200 + trip_offset,
                            "plate": f"FIX-{route_code}-{trip_offset}",
                            "lat": lat,
                            "lon": lon,
                            "device_update_time": stamp,
                            "crawled_at": stamp,
                            "direction": 0,
                        }
                    )
                )
            (bus_dir / f"trip_{day_idx}_{trip_offset}.jsonl").write_bytes(b"\n".join(lines) + b"\n")
    return layout, reference


def _assert_no_abs_paths_in_manifest(data: object, forbidden_substrings: tuple[str, ...]) -> None:
    if isinstance(data, dict):
        for k, v in data.items():
            assert not k.endswith("_path"), f"unexpected *_path key on disk manifest: {k}"
            _assert_no_abs_paths_in_manifest(v, forbidden_substrings)
    elif isinstance(data, list):
        for item in data:
            _assert_no_abs_paths_in_manifest(item, forbidden_substrings)
    elif isinstance(data, str):
        assert not (len(data) >= 3 and data[1:3] in (":\\", ":/")), f"Windows drive path leaked: {data}"
        assert not data.startswith("/Users/") and not data.startswith("/home/"), f"Unix home path leaked: {data}"
        for bad in forbidden_substrings:
            if bad:
                assert bad not in data, f"Host path fragment {bad!r} leaked in {data!r}"


def test_ac1_1_post_nov19_window_and_logic_version_invariance(tmp_path):
    # Post-2026-11-19 window must work without touching config/system_config.py
    spec_a = PipelineSpec(
        stages=("silver", "baseline", "features", "serving"),
        routes=("02",),
        silver_start="2026-12-01",
        fit_end_date="2026-12-05",
        from_day=None,
        validation_start="2026-12-10",
        test_start="2026-12-12",
        to_day="2026-12-15",
    )
    assert spec_a.from_day == "2026-12-06"
    assert spec_a.train_end_date == "2026-12-11"

    spec_b = PipelineSpec(
        stages=("silver", "baseline", "features", "serving"),
        routes=("02",),
        silver_start="2026-12-10",
        fit_end_date="2026-12-12",
        from_day="2026-12-13",
        test_start="2026-12-16",
        to_day="2026-12-18",
    )
    assert logic_version() == logic_version()
    assert spec_a.fit_end_date != spec_b.fit_end_date

    # Spark cli_spec must also accept post-2026-11-19 fit_end_date without TRAIN_SPLIT_END_DATE rejection
    from types import SimpleNamespace

    args = SimpleNamespace(
        routes=["02"],
        all_routes=False,
        silver_start="2026-12-01",
        fit_end_date="2026-12-05",
        to_day="2026-12-15",
        test_start="2026-12-12",
        validation_start="2026-12-10",
        no_valid=False,
        forecast_every=120.0,
        feature_routes=None,
    )
    spark_spec = cli_spec(args, ("silver", "baseline", "features"))
    assert spark_spec.from_day == "2026-12-06"
    assert spark_spec.train_end_date == "2026-12-11"

    # compute_route_baseline with dynamic post-2026-11-19 dates must succeed (native or Python fallback)
    ref_db = tmp_path / "ref.db"
    gtfs.main(ref_db)
    reference = load_reference(ref_db)
    from modules.lakehouse.pipeline.baseline import build_reference_lookup

    shapes, stations = build_reference_lookup(reference)
    rid = next(r for r, c in reference["routes"].items() if c == "02")
    pts = reference["shapes"][rid]["go"][:20]
    t0 = datetime.fromisoformat("2026-12-04T08:00:00+07:00").timestamp()
    rows = [(1, "go", t0 + i * 20.0, pt[3], "2026-12-04") for i, pt in enumerate(pts)]
    engines = set()
    cells = compute_route_baseline(
        "02", rows, shapes, stations, "2026-12-05", engines.add, train_end_date="2026-12-11"
    )
    assert len(cells) > 0
    assert engines <= {"cpp_native", "python"}


def test_ac1_2_window_policy_auto_resolve_and_fail_fast(tmp_path):
    days = tuple(f"2026-12-0{d}" for d in range(1, 8))
    layout, _ = _build_multi_day_data_root(tmp_path / "data", days)
    discovered = discover_raw_days(layout.raw_dir)
    assert discovered == list(days)

    policy = WindowPolicy(fit_days=3, valid_days=1, test_days=2, min_train_days=1)
    resolved = policy.resolve(discovered, require_features=True)
    assert resolved == {
        "silver_start": "2026-12-01",
        "fit_end_date": "2026-12-03",
        "from_day": "2026-12-04",
        "validation_start": "2026-12-05",
        "test_start": "2026-12-06",
        "to_day": "2026-12-07",
    }

    # Insufficient days must fail fast
    with pytest.raises(ValueError, match="insufficient days"):
        policy.resolve(days[:2], require_features=True)

    # Overlapping / reversed explicit windows must fail fast
    with pytest.raises(ValueError, match="from_day"):
        WindowPolicy.validate_explicit_window(
            silver_start="2026-12-01",
            fit_end_date="2026-12-03",
            from_day="2026-12-03",
            validation_start=None,
            test_start="2026-12-05",
            to_day="2026-12-07",
        )
    with pytest.raises(ValueError, match="validation_start"):
        WindowPolicy.validate_explicit_window(
            silver_start="2026-12-01",
            fit_end_date="2026-12-03",
            from_day="2026-12-04",
            validation_start="2026-12-07",
            test_start="2026-12-06",
            to_day="2026-12-07",
        )
    with pytest.raises(ValueError, match="test_start"):
        WindowPolicy.validate_explicit_window(
            silver_start="2026-12-01",
            fit_end_date="2026-12-03",
            from_day="2026-12-04",
            validation_start="2026-12-05",
            test_start="2026-12-08",
            to_day="2026-12-07",
        )


def test_ac1_3_ac1_4_ac1_5_relocatable_manifests_zero_leakage_and_no_circular_db(tmp_path):
    days = ("2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09")
    root_a = tmp_path / "host_a" / "data"
    layout_a, reference = _build_multi_day_data_root(root_a, days, route_code="02")
    serving_db_a = layout_a.data_root / "serving_bus_system.db"
    assert not serving_db_a.exists()

    # Step A: run silver + baseline on root_a
    policy = WindowPolicy(fit_days=2, valid_days=1, test_days=2, min_train_days=2)
    win = policy.resolve(discover_raw_days(layout_a.raw_dir), require_features=True)
    static_db = tmp_path / "static_ref.sqlite"
    gtfs.main(static_db)

    adapter_a = LocalAdapter(
        layout_a.raw_dir, layout_a.lakehouse_dir, reference, static_db, serving_db_a, "b01-test", workers=1
    )
    spec_sb = PipelineSpec(
        stages=("silver", "baseline"),
        routes=("02",),
        silver_start=win["silver_start"],
        fit_end_date=win["fit_end_date"],
        from_day=win["from_day"],
        validation_start=win["validation_start"],
        test_start=win["test_start"],
        to_day=win["to_day"],
    )
    res_sb = run_pipeline(spec_sb, adapter_a)
    lv_a = res_sb["silver"]["logic_version"]
    assert res_sb["baseline"]["train_end_date"] == "2026-12-07"

    # AC1.3: Verify zero absolute paths in every on-disk manifest.json
    manifest_files = list(layout_a.lakehouse_dir.rglob("manifest.json"))
    assert len(manifest_files) >= 4
    for mf in manifest_files:
        raw_manifest = json.loads(mf.read_text(encoding="utf-8"))
        _assert_no_abs_paths_in_manifest(raw_manifest, (str(tmp_path), tmp_path.as_posix()))

    # Relocate entire data_root to host_b/moved_data
    root_b = tmp_path / "host_b" / "moved_data"
    root_b.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(root_a), str(root_b))
    layout_b = DataLayout(root_b)
    serving_db_b = layout_b.data_root / "serving_bus_system.db"
    assert not serving_db_b.exists()

    # Continue features + serving on relocated data_root WITHOUT passing any build path
    adapter_b = LocalAdapter(
        layout_b.raw_dir, layout_b.lakehouse_dir, reference, static_db, serving_db_b, "b01-test", workers=1
    )
    spec_fs = PipelineSpec(
        stages=("features", "serving"),
        routes=("02",),
        silver_start=win["silver_start"],
        fit_end_date=win["fit_end_date"],
        from_day=win["from_day"],
        validation_start=win["validation_start"],
        test_start=win["test_start"],
        to_day=win["to_day"],
    )
    res_fs = run_pipeline(spec_fs, adapter_b)
    feat_manifest = res_fs["causal_features" if "causal_features" in res_fs else "features"]
    assert feat_manifest["logic_version"] == lv_a
    feat_path = Path(feat_manifest["data_path"])
    assert feat_path.is_dir()
    assert str(root_b.resolve()) in str(feat_path.resolve())

    # AC1.3 check on features manifests on disk too
    for mf in layout_b.features_dir.rglob("manifest.json"):
        _assert_no_abs_paths_in_manifest(json.loads(mf.read_text(encoding="utf-8")), (str(tmp_path), tmp_path.as_posix()))

    # AC1.4: Zero temporal leakage on 100% of rows
    tbl = pq.ParquetFile(feat_path / "02.parquet").read()
    rows = tbl.to_pylist()
    assert len(rows) > 0
    fit_cutoff = (datetime.fromisoformat(win["fit_end_date"]).replace(tzinfo=TZ_HANOI) + timedelta(days=1)).timestamp()
    val_ep = spec_fs.validation_epoch
    test_ep = spec_fs.test_epoch
    splits_seen = set()
    for r in rows:
        splits_seen.add(r["split"])
        assert r["as_of"] >= fit_cutoff
        if r["split"] == "train":
            assert r["as_of"] < val_ep
            assert r["bracket_after"] < val_ep
        elif r["split"] == "validation":
            assert val_ep <= r["as_of"] < test_ep
            assert r["bracket_after"] < test_ep
        elif r["split"] == "test":
            assert r["as_of"] >= test_ep
        else:
            raise AssertionError(f"unexpected split {r['split']}")
    assert splits_seen == {"train", "validation", "test"}

    # AC1.5: Serving DB created cleanly with no prior DB (and test direct sync_gold_to_serving_db(source_db=None))
    standalone_db = tmp_path / "standalone_serving.db"
    summary = sync_gold_to_serving_db(
        source_db=None,
        output_db=standalone_db,
        gold_parquet_dir=layout_b.baseline_dir,
        fit_end_date=win["fit_end_date"],
    )
    assert set(summary["tables"]) == set(SERVING_TABLES)
    with sqlite3.connect(standalone_db) as conn:
        row = conn.execute(
            "SELECT fit_end_date, train_end_date, test_start_date, snapshot_id, build_id FROM eta_baseline_manifest"
        ).fetchone()
        assert row == (
            win["fit_end_date"],
            "2026-12-07",
            win["test_start"],
            res_sb["silver"]["snapshot_id"],
            res_sb["baseline"]["build_id"],
        )

    # AC1.6: Zero temp artifacts left after full run
    assert find_temp_artifacts(root_b) == []


def test_ac1_6_zero_temp_leak_on_failures(tmp_path):
    days = ("2026-12-03", "2026-12-04", "2026-12-05")
    root = tmp_path / "fail_data"
    layout, _ = _build_multi_day_data_root(root, days, route_code="02")

    # Failure 1: crash inside os.replace during atomic_write
    with patch("modules.lakehouse.hdfs.hf_bronze.os.replace", side_effect=OSError("disk full")):
        with pytest.raises(OSError, match="disk full"):
            _run_local_helper(
                data_root=root,
                silver_start="2026-12-03",
                fit_end_date="2026-12-04",
                routes=["02"],
                export_features=False,
                workers=1,
            )
    assert find_temp_artifacts(root) == []

    # Run clean baseline_only first, then inject failure inside serving_sync os.replace
    res = _run_local_helper(
        data_root=root,
        window_policy=WindowPolicy(fit_days=3),
        routes=["02"],
        export_features=False,
        workers=1,
    )
    assert res["serving_db"]["fit_end_date"] == "2026-12-05"
    assert find_temp_artifacts(root) == []

    with patch("modules.lakehouse.serving_sync.os.replace", side_effect=OSError("replace failed")):
        with pytest.raises(OSError, match="replace failed"):
            sync_gold_to_serving_db(
                source_db=None,
                output_db=tmp_path / "out.db",
                gold_parquet_dir=layout.baseline_dir,
                fit_end_date="2026-12-05",
            )
    assert find_temp_artifacts(root) == []
    assert list(tmp_path.glob("*.tmp")) == []


def test_b01_audit_regression_post_nov19_baseline_and_relpath_safety(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import numpy as np
    from core_cpp import native_bridge
    from modules.eta.baseline.baseline_core import extract_fit_segment_samples
    from modules.lakehouse.pipeline.baseline import build_reference_lookup

    # Bug 1 & 4: post-2026-11-19 baseline_only without window_policy must retain observed samples and match logic_version
    days = ("2026-12-03", "2026-12-04", "2026-12-05")
    root_1 = tmp_path / "run_1"
    root_2 = tmp_path / "run_2"
    layout_1, reference = _build_multi_day_data_root(root_1, days, route_code="02")
    _build_multi_day_data_root(root_2, days, route_code="02")

    res_1 = _run_local_helper(
        data_root=root_1,
        silver_start="2026-12-03",
        fit_end_date="2026-12-05",
        routes=["02"],
        export_features=False,
        workers=1,
    )
    res_2 = _run_local_helper(
        data_root=root_2,
        silver_start="2026-12-03",
        fit_end_date="2026-12-04",
        routes=["02"],
        export_features=False,
        workers=1,
    )
    assert res_1["silver"]["logic_version"] == res_2["silver"]["logic_version"]
    assert res_1["gold_baseline"]["logic_version"] == res_2["gold_baseline"]["logic_version"]
    assert res_1["gold_baseline"]["train_end_date"] == "2026-12-05"

    with sqlite3.connect(layout_1.data_root / "serving_bus_system.db") as conn:
        sample_sum = conn.execute("SELECT SUM(sample_count) FROM agg_segment_travel_times").fetchone()[0]
        manifest_row = conn.execute(
            "SELECT fit_end_date, train_end_date, test_start_date FROM eta_baseline_manifest"
        ).fetchone()
    assert sample_sum > 0
    assert manifest_row == ("2026-12-05", "2026-12-05", "2026-12-06")

    # Spark cli_spec baseline-only post-2026-11-19 must not clamp train_end_date to 2026-11-19
    spark_args = SimpleNamespace(
        routes=["02"], all_routes=False, fit_end_date="2026-12-05", partitions=2, feature_routes=None
    )
    spark_base_spec = cli_spec(spark_args, ("baseline",))
    assert spark_base_spec.train_end_date == "2026-12-05"
    assert spark_base_spec.test_start == "2026-12-06"

    # Bug 2 & 4: native_bridge without train_end_date and Python fallback must match on post-2026-11-19 data
    shapes, stations = build_reference_lookup(reference)
    rid = next(r for r, c in reference["routes"].items() if c == "02")
    raw_pts = reference["shapes"][rid]["go"]
    pts = [raw_pts[0]]
    for pt in raw_pts[1:]:
        if pt[3] - pts[-1][3] >= 120:
            pts.append(pt)
            if len(pts) >= 25:
                break
    t0 = datetime.fromisoformat("2026-12-04T08:00:00+07:00").timestamp()
    native_cells = native_bridge.build_route_baseline_native(
        shapes[("02", "go")],
        stations[("02", "go")],
        shapes[("02", "re")],
        stations[("02", "re")],
        np.array([1] * len(pts), dtype=np.int32),
        np.array([0] * len(pts), dtype=np.int32),
        np.array([t0 + i * 25.0 for i in range(len(pts))], dtype=np.float64),
        np.array([pt[3] for pt in pts], dtype=np.float64),
        fit_end_date="2026-12-05",
    )
    if native_cells is not None:
        assert sum(c["sample_count"] for c in native_cells) > 0

    # Cross-2026-11-12 trip in Python fallback must NOT split at hardcoded TRAIN_SPLIT_END_DATE when fit_end_date > 2026-11-12
    cross_start = datetime.fromisoformat("2026-11-12T23:59:30+07:00")
    pings = [
        ((cross_start + timedelta(seconds=i * 25)).strftime("%Y-%m-%d"), cross_start.timestamp() + i * 25.0, pt[3], None)
        for i, pt in enumerate(pts)
    ]
    samples_py = extract_fit_segment_samples(
        pings, shapes[("02", "go")], stations[("02", "go")], fit_end_date="2026-11-15"
    )
    assert len(samples_py) > 0

    # Python fallback via compute_route_baseline with native disabled
    monkeypatch.setattr(native_bridge, "_LIB", None)
    monkeypatch.setattr(native_bridge, "_LOAD_TRIED", True)
    py_cells = compute_route_baseline(
        "02",
        [(1, "go", t0 + i * 25.0, pt[3], "2026-12-04") for i, pt in enumerate(pts)],
        shapes,
        stations,
        "2026-12-05",
        train_end_date="2026-12-05",
    )
    if native_cells is not None:
        assert len(py_cells) == len(native_cells)
        assert sum(row[11] for row in py_cells) == sum(c["sample_count"] for c in native_cells)

    # Bug 3: _resolve_local_gold_dir must reject traversal/abs paths and _read_gold_from_local must work on builds/<id>/data directly
    for unsafe in ("../escape", "/abs/path", "C:\\abs\\path"):
        with pytest.raises(ValueError, match="unsafe relative manifest path"):
            _resolve_local_gold_dir(layout_1.baseline_dir, {"gold_data_relpath": unsafe})

    build_data_dir = Path(res_1["gold_baseline"]["gold_data_path"])
    direct_db = tmp_path / "direct_build.db"
    sync_gold_to_serving_db(
        source_db=None,
        output_db=direct_db,
        gold_parquet_dir=build_data_dir,
        fit_end_date="2026-12-05",
    )
    with sqlite3.connect(direct_db) as conn:
        direct_row = conn.execute("SELECT fit_end_date, snapshot_id, build_id FROM eta_baseline_manifest").fetchone()
    assert direct_row == ("2026-12-05", res_1["silver"]["snapshot_id"], res_1["gold_baseline"]["build_id"])
