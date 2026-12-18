"""Contract & fault-injection tests for B03: ServingReleaseBundle, 6-gate Preflight, atomic switch, rollback, cleanup."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sqlite3

import pytest

from modules.ingestion.gtfs import ingest_busmap_canonical as gtfs
from modules.lakehouse.layout import DataLayout, WindowPolicy, discover_raw_days, find_temp_artifacts
from modules.lakehouse.local_adapter import LocalAdapter
from modules.lakehouse.pipeline.spec import PipelineSpec, run_pipeline
from modules.lakehouse.release_bundle import (
    ServingReleaseError,
    cleanup_releases,
    package_release,
    publish_release,
    read_current_pointer,
    rollback_release,
    verify_release,
)
from tests.lakehouse.test_b01_layout_window_contract import _assert_no_abs_paths_in_manifest, _build_multi_day_data_root


def _build_full_ml_artifacts(tmp_path: Path, name: str = "data"):
    days = ("2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09")
    root = tmp_path / name
    layout, reference = _build_multi_day_data_root(root, days, route_code="02")
    win = WindowPolicy(fit_days=2, valid_days=1, test_days=2, min_train_days=2).resolve(
        discover_raw_days(layout.raw_dir), require_features=True
    )
    static_db = tmp_path / f"{name}_static.sqlite"
    gtfs.main(static_db)
    staging_db = tmp_path / f"{name}_serving_staging.db"
    adapter = LocalAdapter(
        layout.raw_dir,
        layout.lakehouse_dir,
        reference,
        static_db,
        staging_db,
        "b03-test",
        workers=1,
        train_rounds=8,
        train_max_depth=3,
        train_device="cpu",
        train_use_validation=True,
    )
    spec = PipelineSpec(
        stages=("silver", "baseline", "features", "train", "serving"),
        routes=("02",),
        silver_start=win["silver_start"],
        fit_end_date=win["fit_end_date"],
        from_day=win["from_day"],
        validation_start=win["validation_start"],
        test_start=win["test_start"],
        to_day=win["to_day"],
    )
    res = run_pipeline(spec, adapter)
    return layout, staging_db, res


def test_ac3_1_self_contained_releases_full_ml_and_baseline_only(tmp_path):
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
        release_id="rel-full-ml-1",
    )
    ptr_ml = publish_release(layout.data_root, r_ml)
    assert ptr_ml["release_id"] == "rel-full-ml-1"
    assert ptr_ml["previous_release_id"] is None

    r_base = package_release(
        layout.data_root,
        serving_db_src=staging_db,
        mode="baseline_only",
        snapshot_id=res["silver"]["snapshot_id"],
        baseline_build_id=res["baseline"]["build_id"],
        fit_end_date=res["baseline"]["fit_end_date"],
        routes=res["baseline"]["routes"],
        release_id="rel-base-1",
    )
    ptr_base = publish_release(layout.data_root, r_base)
    assert ptr_base["release_id"] == "rel-base-1"
    assert ptr_base["previous_release_id"] == "rel-full-ml-1"

    # Zero host paths on disk in release manifests and pointer
    for rel_dir in (r_ml, r_base):
        raw_rel = json.loads((rel_dir / "release_manifest.json").read_text(encoding="utf-8"))
        _assert_no_abs_paths_in_manifest(raw_rel, (str(tmp_path), tmp_path.as_posix()))
    raw_ptr = json.loads(layout.current_pointer.read_text(encoding="utf-8"))
    _assert_no_abs_paths_in_manifest(raw_ptr, (str(tmp_path), tmp_path.as_posix()))

    # AC3.1: Deleting lakehouse builds does not break self-contained releases
    shutil.rmtree(layout.lakehouse_dir)
    assert verify_release(r_ml)["mode"] == "full_ml"
    assert verify_release(r_base)["mode"] == "baseline_only"
    assert find_temp_artifacts(layout.data_root) == []


def test_ac3_2_ac3_3_preflight_5_faults_fail_closed_and_clean_staging(tmp_path):
    layout, staging_db, res = _build_full_ml_artifacts(tmp_path)
    r_good = package_release(
        layout.data_root,
        serving_db_src=staging_db,
        mode="full_ml",
        snapshot_id=res["silver"]["snapshot_id"],
        baseline_build_id=res["baseline"]["build_id"],
        fit_end_date=res["baseline"]["fit_end_date"],
        routes=res["baseline"]["routes"],
        model_dir_src=res["train"]["model_dir"],
        release_id="rel-good",
    )
    publish_release(layout.data_root, r_good)
    ptr_bytes_before = layout.current_pointer.read_bytes()

    # Fault 1 (package time): missing 1 SQLite table
    bad_db_1 = tmp_path / "bad_missing_table.db"
    shutil.copy2(staging_db, bad_db_1)
    conn = sqlite3.connect(bad_db_1)
    try:
        conn.execute("DROP TABLE canonical_shape_master")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ServingReleaseError, match="SQLite tables mismatch"):
        package_release(
            layout.data_root,
            serving_db_src=bad_db_1,
            mode="full_ml",
            snapshot_id=res["silver"]["snapshot_id"],
            baseline_build_id=res["baseline"]["build_id"],
            fit_end_date=res["baseline"]["fit_end_date"],
            routes=res["baseline"]["routes"],
            model_dir_src=res["train"]["model_dir"],
            release_id="rel-bad-1",
        )
    assert not (layout.releases_dir / "rel-bad-1").exists()

    # Fault 2 (publish time): corrupted DB byte (db_sha256 mismatch)
    r_bad_2 = package_release(
        layout.data_root,
        serving_db_src=staging_db,
        mode="baseline_only",
        snapshot_id=res["silver"]["snapshot_id"],
        baseline_build_id=res["baseline"]["build_id"],
        fit_end_date=res["baseline"]["fit_end_date"],
        routes=res["baseline"]["routes"],
        release_id="rel-bad-2",
    )
    db_file_2 = r_bad_2 / "serving_bus_system.db"
    raw_bytes = bytearray(db_file_2.read_bytes())
    raw_bytes[-1] ^= 0xFF
    db_file_2.write_bytes(bytes(raw_bytes))
    with pytest.raises(ServingReleaseError):
        publish_release(layout.data_root, r_bad_2)

    # Fault 3 (package time): baseline_build_id mismatch between DB and Model
    bad_model_3 = tmp_path / "bad_model_3"
    shutil.copytree(res["train"]["model_dir"], bad_model_3)
    m3 = json.loads((bad_model_3 / "manifest.json").read_text(encoding="utf-8"))
    m3["provenance"]["baseline_build_id"] = "f" * 32
    (bad_model_3 / "manifest.json").write_text(json.dumps(m3), encoding="utf-8")
    with pytest.raises(ServingReleaseError, match="baseline_build_id"):
        package_release(
            layout.data_root,
            serving_db_src=staging_db,
            mode="full_ml",
            snapshot_id=res["silver"]["snapshot_id"],
            baseline_build_id=res["baseline"]["build_id"],
            fit_end_date=res["baseline"]["fit_end_date"],
            routes=res["baseline"]["routes"],
            model_dir_src=bad_model_3,
            release_id="rel-bad-3",
        )

    # Fault 4 (package time): missing route in model route_id_idx / routes
    bad_model_4 = tmp_path / "bad_model_4"
    shutil.copytree(res["train"]["model_dir"], bad_model_4)
    m4 = json.loads((bad_model_4 / "manifest.json").read_text(encoding="utf-8"))
    m4["provenance"]["routes"] = ["01", "02"]
    (bad_model_4 / "manifest.json").write_text(json.dumps(m4), encoding="utf-8")
    with pytest.raises(ServingReleaseError, match="route_id_idx"):
        package_release(
            layout.data_root,
            serving_db_src=staging_db,
            mode="full_ml",
            snapshot_id=res["silver"]["snapshot_id"],
            baseline_build_id=res["baseline"]["build_id"],
            fit_end_date=res["baseline"]["fit_end_date"],
            routes=res["baseline"]["routes"],
            model_dir_src=bad_model_4,
            release_id="rel-bad-4",
        )

    # Fault 5 (package time): truncated model.json
    bad_model_5 = tmp_path / "bad_model_5"
    shutil.copytree(res["train"]["model_dir"], bad_model_5)
    m_bytes = (bad_model_5 / "model.json").read_bytes()
    (bad_model_5 / "model.json").write_bytes(m_bytes[:100])
    with pytest.raises(ServingReleaseError, match="ModelRuntime"):
        package_release(
            layout.data_root,
            serving_db_src=staging_db,
            mode="full_ml",
            snapshot_id=res["silver"]["snapshot_id"],
            baseline_build_id=res["baseline"]["build_id"],
            fit_end_date=res["baseline"]["fit_end_date"],
            routes=res["baseline"]["routes"],
            model_dir_src=bad_model_5,
            release_id="rel-bad-5",
        )

    # AC3.3: serving_current.json unchanged byte-for-byte; zero .staging-* or *.tmp leftovers
    assert layout.current_pointer.read_bytes() == ptr_bytes_before
    assert find_temp_artifacts(layout.data_root) == []
    assert [p for p in layout.releases_dir.iterdir() if p.name.startswith(".staging-")] == []


def test_ac3_4_ac3_5_atomic_switch_verified_rollback_and_cleanup(tmp_path):
    layout, staging_db, res = _build_full_ml_artifacts(tmp_path)

    def _make_and_publish(rid: str) -> Path:
        rdir = package_release(
            layout.data_root,
            serving_db_src=staging_db,
            mode="baseline_only",
            snapshot_id=res["silver"]["snapshot_id"],
            baseline_build_id=res["baseline"]["build_id"],
            fit_end_date=res["baseline"]["fit_end_date"],
            routes=res["baseline"]["routes"],
            release_id=rid,
        )
        publish_release(layout.data_root, rdir)
        return rdir

    r1 = _make_and_publish("rel-001")
    r2 = _make_and_publish("rel-002")
    r3 = _make_and_publish("rel-003")

    ptr = read_current_pointer(layout.data_root)
    assert ptr["release_id"] == "rel-003"
    assert ptr["previous_release_id"] == "rel-002"

    # AC3.5: cleanup_releases(keep=2) deletes rel-001, protects active rel-003 & previous rel-002
    removed = cleanup_releases(layout.data_root, keep=2)
    assert removed == [r1]
    assert not r1.exists()
    assert r2.is_dir() and r3.is_dir()

    # Even keep=1 must never delete active or previous
    assert cleanup_releases(layout.data_root, keep=1) == []
    assert r2.is_dir() and r3.is_dir()

    # AC3.4: Rollback R3 -> R2 succeeds and verifies R2
    rb_ptr = rollback_release(layout.data_root)
    assert rb_ptr["release_id"] == "rel-002"
    assert rb_ptr["previous_release_id"] == "rel-003"
    assert verify_release(r2)["release_id"] == "rel-002"
    assert verify_release(r3)["release_id"] == "rel-003"

    # Corrupting previous release (rel-003) causes rollback to fail closed and keep rel-002 active
    (r3 / "release_manifest.json").write_text("{corrupt", encoding="utf-8")
    ptr_before = layout.current_pointer.read_bytes()
    with pytest.raises(ServingReleaseError):
        rollback_release(layout.data_root)
    assert layout.current_pointer.read_bytes() == ptr_before
    assert read_current_pointer(layout.data_root)["release_id"] == "rel-002"

    # AC3.2/3.3/3.5 additional hardening checks: backslash traversal, non-contiguous domain, os.replace crash, raw/metadata untouched
    from unittest.mock import patch

    raw_snapshot = {p.relative_to(layout.raw_dir).as_posix(): p.read_bytes() for p in sorted(layout.raw_dir.rglob("*")) if p.is_file()}
    assert cleanup_releases(layout.data_root, keep=2) == []
    assert {p.relative_to(layout.raw_dir).as_posix(): p.read_bytes() for p in sorted(layout.raw_dir.rglob("*")) if p.is_file()} == raw_snapshot

    # Backslash traversal in release_manifest must be rejected
    bad_rel_dir = layout.releases_dir / "rel-backslash"
    shutil.copytree(r2, bad_rel_dir)
    rm = json.loads((bad_rel_dir / "release_manifest.json").read_text(encoding="utf-8"))
    rm["release_id"] = "rel-backslash"
    rm["db_relpath"] = "..\\rel-002\\serving_bus_system.db"
    (bad_rel_dir / "release_manifest.json").write_text(json.dumps(rm), encoding="utf-8")
    with pytest.raises(ServingReleaseError, match="unsafe db_relpath"):
        publish_release(layout.data_root, bad_rel_dir)
    assert layout.current_pointer.read_bytes() == ptr_before

    # Crash inside atomic_write os.replace during publish leaves serving_current.json intact and zero .tmp leftovers
    with patch("modules.lakehouse.hdfs.hf_bronze.os.replace", side_effect=OSError("io fail")):
        with pytest.raises(OSError, match="io fail"):
            publish_release(layout.data_root, r2)
    assert layout.current_pointer.read_bytes() == ptr_before
    assert find_temp_artifacts(layout.data_root) == []
