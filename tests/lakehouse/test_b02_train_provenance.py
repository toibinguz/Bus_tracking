"""Contract & integration tests for B02: immutable train stage, provenance lock, validation purity, legacy model parity."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest

from modules.eta.features.causal_eta import FEATURES
from modules.eta.serving.model_runtime import CAUSAL_MODEL_DIR, ModelRuntime
from modules.eta.training.causal_eta_training import ResidualETA, digest
from modules.eta.training.partition_checkpoint_fitter import run as fit_checkpoints
from modules.ingestion.gtfs import ingest_busmap_canonical as gtfs
from modules.lakehouse.layout import DataLayout, WindowPolicy, discover_raw_days
from modules.lakehouse.local_adapter import LocalAdapter
from modules.lakehouse.pipeline.spec import PipelineSpec, run_pipeline
from tests.lakehouse.test_b01_layout_window_contract import _build_multi_day_data_root


def _snapshot_tree_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_ac2_1_ac2_2_ac2_3_immutable_train_stage_and_provenance(tmp_path):
    days = ("2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09")
    root = tmp_path / "b02_data"
    layout, reference = _build_multi_day_data_root(root, days, route_code="02")
    policy = WindowPolicy(fit_days=2, valid_days=1, test_days=2, min_train_days=2)
    win = policy.resolve(discover_raw_days(layout.raw_dir), require_features=True)

    static_db = tmp_path / "static.sqlite"
    gtfs.main(static_db)

    adapter = LocalAdapter(
        layout.raw_dir,
        layout.lakehouse_dir,
        reference,
        static_db,
        layout.legacy_serving_db,
        "b02-test",
        workers=1,
        train_rounds=10,
        train_max_depth=3,
        train_device="cpu",
        train_use_validation=True,
    )
    # Run silver -> baseline -> features first so we can hash features dir before train
    spec_sbf = PipelineSpec(
        stages=("silver", "baseline", "features"),
        routes=("02",),
        silver_start=win["silver_start"],
        fit_end_date=win["fit_end_date"],
        from_day=win["from_day"],
        validation_start=win["validation_start"],
        test_start=win["test_start"],
        to_day=win["to_day"],
    )
    res_sbf = run_pipeline(spec_sbf, adapter)
    feat_build_dir = Path(res_sbf["features"]["data_path"]).parent
    before_hashes = _snapshot_tree_hashes(feat_build_dir)

    # Now run train stage (pinning silver, baseline, features automatically)
    spec_train = PipelineSpec(
        stages=("train",),
        routes=("02",),
        silver_start=win["silver_start"],
        fit_end_date=win["fit_end_date"],
        from_day=win["from_day"],
        validation_start=win["validation_start"],
        test_start=win["test_start"],
        to_day=win["to_day"],
    )
    res_train = run_pipeline(spec_train, adapter)
    after_hashes = _snapshot_tree_hashes(feat_build_dir)

    # AC2.1: Features build directory completely untouched; model lives under lakehouse/models/builds/<id>/
    assert before_hashes == after_hashes
    train_out = res_train["train"]
    model_dir = Path(train_out["model_dir"])
    assert model_dir.parent == layout.models_dir / "builds"
    assert (model_dir / "model.json").is_file()
    assert (model_dir / "manifest.json").is_file()

    # Stage manifest on disk uses relative model_relpath (no host path)
    disk_stage_manifest = json.loads((layout.models_dir / "manifest.json").read_text(encoding="utf-8"))
    assert "model_dir" not in disk_stage_manifest
    assert disk_stage_manifest["model_relpath"] == f"models/builds/{model_dir.name}"

    # AC2.2: Model manifest provenance chain & relative feature_files
    model_manifest = json.loads((model_dir / "manifest.json").read_text(encoding="utf-8"))
    prov = model_manifest["provenance"]
    assert prov["snapshot_id"] == res_sbf["silver"]["snapshot_id"]
    assert prov["baseline_build_id"] == res_sbf["baseline"]["build_id"]
    assert prov["features_build_id"] == res_sbf["features"]["build_id"]
    assert prov["baseline_fit_end_date"] == win["fit_end_date"]
    assert prov["from_day"] == win["from_day"]
    assert prov["to_day"] == win["to_day"]
    assert prov["routes"] == ["02"]
    assert list(model_manifest["feature_files"].keys()) == ["02.parquet"]
    assert prov["feature_files"] == model_manifest["feature_files"]

    # Both ResidualETA.load and ModelRuntime.load succeed on the new bundle
    restored = ResidualETA.load(model_dir)
    rt = ModelRuntime.load(str(model_dir))
    assert rt.available
    assert restored.best_iteration == model_manifest["best_iteration"]

    # AC2.3: Validation purity (no early stop on test)
    assert model_manifest["early_stopped_on_test"] is False

    # AC2.2 negative: mismatched baseline_build_id or snapshot_id must fail fast
    bad_feat_manifest = dict(res_sbf["features"], baseline_build_id="0" * 32)
    with pytest.raises(ValueError, match="features and baseline build mismatch"):
        adapter.train(spec_train, {"silver": res_sbf["silver"], "baseline": res_sbf["baseline"], "features": bad_feat_manifest})
    bad_snap_manifest = dict(res_sbf["features"], snapshot_id="0" * 64)
    with pytest.raises(ValueError, match="features and Silver snapshot mismatch"):
        adapter.train(spec_train, {"silver": res_sbf["silver"], "baseline": res_sbf["baseline"], "features": bad_snap_manifest})

    # Standalone PipelineSpec(stages=("train",)) after relocating data_root preserves true from_day/to_day and pin("train") works
    moved_root = tmp_path / "relocated_b02"
    shutil.move(str(root), str(moved_root))
    moved_layout = DataLayout(moved_root)
    moved_adapter = LocalAdapter(
        moved_layout.raw_dir,
        moved_layout.lakehouse_dir,
        reference,
        static_db,
        moved_layout.legacy_serving_db,
        "b02-test",
        workers=1,
        train_rounds=5,
        train_max_depth=2,
        train_device="cpu",
        train_use_validation=True,
    )
    pinned_train = moved_adapter.pin("train", {})
    assert pinned_train["build_id"] == train_out["build_id"]
    assert Path(pinned_train["model_dir"]).is_dir()

    standalone_res = run_pipeline(PipelineSpec(stages=("train",), routes=("02",)), moved_adapter)
    standalone_manifest = json.loads((Path(standalone_res["train"]["model_dir"]) / "manifest.json").read_text(encoding="utf-8"))
    assert standalone_manifest["provenance"]["from_day"] == win["from_day"]
    assert standalone_manifest["provenance"]["to_day"] == win["to_day"]
    assert standalone_manifest["provenance"]["baseline_build_id"] == res_sbf["baseline"]["build_id"]


def test_ac2_3_rejects_unseen_route_in_test_split(tmp_path):
    # Create synthetic 1-route checkpoint where train/val have route_id_idx=0 and test introduces route_id_idx=99
    feat_root = tmp_path / "feat_build"
    feat_dir = feat_root / "features"
    feat_dir.mkdir(parents=True)
    out_dir = tmp_path / "model_out"

    rows = []
    for split, start_t, r_idx in (("train", 100.0, 0), ("validation", 200.0, 0), ("test", 300.0, 99)):
        for k in range(4):
            row = {f: 1.0 for f in FEATURES}
            row["route_id_idx"] = r_idx
            row["direction_id"] = 0
            row["day_type"] = 0
            row["hour_slot"] = 8
            row["baseline_eta_p50_sec"] = 120.0
            row["route"] = "02"
            row["vehicle"] = "v1"
            row["journey"] = 10 + k
            row["target"] = 2
            row["split"] = split
            row["as_of"] = start_t + k
            row["eta_seconds"] = 130.0
            row["bracket_before"] = start_t + k + 5.0
            row["bracket_after"] = start_t + k + 10.0
            row["crossing_epoch"] = start_t + k + 8.0
            row["history_seconds"] = 200.0
            rows.append(row)
    pd.DataFrame(rows).to_parquet(feat_dir / "02.parquet", index=False)
    (feat_dir / "02.json").write_text('{"route_code": "02"}', encoding="utf-8")
    (feat_root / "feature_inputs.json").write_text(json.dumps({"routes": ["02"]}), encoding="utf-8")

    with pytest.raises(ValueError, match="absent from training"):
        fit_checkpoints(feat_root, rounds=5, max_depth=2, use_validation=True, device="cpu", output_dir=out_dir)


def test_ac2_4_legacy_causal_eta_v3_compatibility():
    model_dir = Path(CAUSAL_MODEL_DIR)
    if not (model_dir / "model.json").is_file():
        pytest.skip("legacy causal_eta_v3 artifact not present")

    expected_sha = digest(model_dir / "model.json")
    rt1 = ModelRuntime.load(str(model_dir))
    rt2 = ModelRuntime.load(str(model_dir))
    assert rt1.available and rt2.available
    assert rt1.identity["model_sha256"] == expected_sha

    sample_vectors = []
    for k in range(5):
        vec = {f: float(k + 1) for f in FEATURES}
        vec.update(
            {
                "route_id_idx": k,
                "direction_id": k % 2,
                "day_type": 0,
                "hour_slot": 8 + k,
                "baseline_eta_p50_sec": 180.0 + k * 30.0,
            }
        )
        sample_vectors.append(vec)

    preds_1 = np.array([rt1.predict_p50(v) for v in sample_vectors], dtype=float)
    preds_2 = np.array([rt2.predict_p50(v) for v in sample_vectors], dtype=float)
    assert np.all(np.isfinite(preds_1))
    assert np.all(preds_1 >= 5.0)
    assert float(np.max(np.abs(preds_1 - preds_2))) == 0.0
