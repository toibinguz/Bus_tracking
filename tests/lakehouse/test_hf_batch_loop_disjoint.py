"""Offline tests for standardized dataset_sync, disjoint causal ranges, and HF batch loop wiring."""
from __future__ import annotations

import importlib
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.ingestion.crawler import dataset_sync as ds
from modules.lakehouse.layout import WindowPolicy
from modules.lakehouse.pipeline.spec import PipelineSpec


def _write_local_day(root: Path, day: str, categories=("bus", "incidents")) -> None:
    for cat in categories:
        d = root / day / cat
        d.mkdir(parents=True, exist_ok=True)
        (d / "chunk_000.jsonl").write_text('{"ok":true}\n', encoding="utf-8")


def test_dataset_sync_plan_incremental_refresh_and_prune(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, "get_hf_token", lambda: "fake-token")
    out = tmp_path / "raw"
    _write_local_day(out, "2026-10-08")
    _write_local_day(out, "2026-10-09")
    _write_local_day(out, "2026-10-01")  # extra outside target

    remote = [
        "raw_data/2026-10-08/bus/a.jsonl",
        "raw_data/2026-10-08/incidents/a.jsonl",
        "raw_data/2026-10-09/bus/a.jsonl",
        "raw_data/2026-10-09/incidents/a.jsonl",
        "raw_data/2026-10-12/bus/a.jsonl",
        "raw_data/2026-10-12/incidents/a.jsonl",
        # 2026-10-13 missing incidents on HF
        "raw_data/2026-10-13/bus/a.jsonl",
    ]
    plan = ds.plan_sync(
        ["2026-10-08", "2026-10-12", "2026-10-13"],
        output_dir=out,
        remote_files=remote,
    )
    assert plan["already_local_days"] == ["2026-10-08"]
    assert plan["missing_local_days"] == ["2026-10-12", "2026-10-13"]
    assert plan["missing_on_hf_days"] == ["2026-10-13"]
    assert plan["extra_local_days"] == ["2026-10-01", "2026-10-09"]

    calls = []

    def fake_download(*, repo_id, repo_type, local_dir, allow_patterns, token):
        calls.append(allow_patterns)
        for pat in allow_patterns:
            # pat = raw_data/YYYY-MM-DD/<cat>/*.jsonl
            _, day, cat, _ = pat.split("/")
            dst = Path(local_dir) / "raw_data" / day / cat
            dst.mkdir(parents=True, exist_ok=True)
            (dst / "fetched.jsonl").write_text('{"x":1}\n', encoding="utf-8")

    # Incremental: downloads ONLY missing day 2026-10-12, keeps extra dirs when prune_extra=False
    rep1 = ds.sync_dates_from_hf(
        dates=["2026-10-08", "2026-10-12"],
        output_dir=out,
        refresh=False,
        prune_extra=False,
        check_remote=True,
        snapshot_download_fn=fake_download,
        list_repo_files_fn=lambda **kw: remote,
    )
    assert rep1["download_days"] == ["2026-10-12"]
    assert len(calls) == 1
    assert set(calls[0]) == {
        "raw_data/2026-10-12/bus/*.jsonl",
        "raw_data/2026-10-12/incidents/*.jsonl",
    }
    assert (out / "2026-10-12" / "bus" / "fetched.jsonl").is_file()
    assert (out / "2026-10-01").is_dir()  # untouched because prune_extra=False

    # Second incremental call skips network completely
    rep2 = ds.sync_dates_from_hf(
        dates=["2026-10-08", "2026-10-12"],
        output_dir=out,
        refresh=False,
        snapshot_download_fn=fake_download,
    )
    assert rep2["download_days"] == []
    assert len(calls) == 1

    # Refresh downloads both days regardless of local presence
    rep3 = ds.sync_dates_from_hf(
        dates=["2026-10-08", "2026-10-12"],
        output_dir=out,
        refresh=True,
        snapshot_download_fn=fake_download,
    )
    assert rep3["download_days"] == ["2026-10-08", "2026-10-12"]
    assert len(calls) == 2

    # Post-publish prune removes only days outside keep_days
    removed = ds.prune_outside_days(out, ["2026-10-08", "2026-10-12"])
    assert removed == ["2026-10-01", "2026-10-09"]
    assert (out / "2026-10-08").is_dir()
    assert (out / "2026-10-12").is_dir()


def test_disjoint_causal_ranges_spec_and_validation():
    spec = PipelineSpec(
        stages=("silver", "baseline", "features", "train", "serving"),
        routes=("02",),
        silver_start="2026-10-08",
        fit_end_date="2026-10-10",
        from_day="2026-10-12",
        train_end="2026-10-13",
        validation_start="2026-10-15",
        validation_end="2026-10-16",
        test_start="2026-10-18",
        to_day="2026-10-19",
    )
    assert spec.train_end_date == "2026-10-13"
    assert spec.required_days() == [
        "2026-10-08", "2026-10-09", "2026-10-10",
        "2026-10-12", "2026-10-13",
        "2026-10-15", "2026-10-16",
        "2026-10-18", "2026-10-19",
    ]
    for included in ("2026-10-12", "2026-10-13", "2026-10-15", "2026-10-16", "2026-10-18", "2026-10-19"):
        assert spec.includes_features(included) is True
    for gap in ("2026-10-11", "2026-10-14", "2026-10-17"):
        assert spec.includes_features(gap) is False
        assert spec.includes_silver("02", gap) is False
    assert spec.includes_silver("02", "2026-10-08") is True

    # Invalid overlaps / reversed ranges fail fast
    bad_cases = [
        dict(train_end="2026-10-15", validation_start="2026-10-15", validation_end="2026-10-16"),
        dict(train_end="2026-10-13", validation_start="2026-10-15", validation_end="2026-10-18"),
        dict(train_end="2026-10-13", validation_start=None, validation_end="2026-10-16"),
        dict(train_end="2026-10-11", validation_start="2026-10-15", validation_end="2026-10-16"),
        dict(train_end="2026-10-18", validation_start=None, validation_end=None),
    ]
    for overrides in bad_cases:
        params = dict(
            silver_start="2026-10-08",
            fit_end_date="2026-10-10",
            from_day="2026-10-12",
            test_start="2026-10-18",
            to_day="2026-10-19",
            **overrides,
        )
        with pytest.raises(ValueError):
            PipelineSpec(stages=("silver", "baseline", "features"), routes=("02",), **params)
        with pytest.raises(ValueError):
            WindowPolicy.validate_explicit_window(**params, require_features=True)


def test_batch_cli_hf_loop_flags_and_crawl_dates_validation(tmp_path):
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    batch = importlib.import_module("batch")

    with patch("modules.lakehouse.continuous_pipeline.run_continuous_batch") as mock_run:
        mock_run.return_value = {"release_id": "r-hf", "published": True}
        rc = batch.main([
            "run", "--data-root", str(tmp_path), "--release-mode", "full_ml",
            "--fit-start", "2026-10-08", "--fit-end", "2026-10-10",
            "--train-start", "2026-10-12", "--train-end", "2026-10-13",
            "--valid-start", "2026-10-15", "--valid-end", "2026-10-16",
            "--test-start", "2026-10-18", "--test-end", "2026-10-19",
            "--sync-hf", "--refresh-raw", "--prune-raw",
        ])
        assert rc == 0
        kw = mock_run.call_args.kwargs
        assert kw["sync_hf"] is True
        assert kw["refresh_raw"] is True
        assert kw["prune_outside_window"] is True
        assert kw["explicit_window"]["train_end"] == "2026-10-13"
        assert kw["explicit_window"]["validation_end"] == "2026-10-16"

    for bad_argv in (
        ["run", "--data-root", str(tmp_path), "--sync-hf"],
        ["run", "--data-root", str(tmp_path), "--prune-raw"],
        ["run", "--data-root", str(tmp_path), "--fit-start", "2026-10-08", "--fit-end", "2026-10-10", "--release-mode", "baseline_only", "--refresh-raw"],
    ):
        with pytest.raises(SystemExit) as exc:
            batch.main(bad_argv)
        assert exc.value.code == 2

    with pytest.raises(SystemExit) as exc:
        ds.main(["--dates", "2026-10-08", "--from-date", "2026-10-08", "--to-date", "2026-10-09"])
    assert exc.value.code == 2


def test_batch_run_log_writes_structured_file(tmp_path):
    from modules.lakehouse.run_log import batch_run_log, format_hardware_summary

    hw_line = format_hardware_summary({
        "cpu_physical": 6,
        "cpu_logical": 12,
        "ram_avail_gb": 8.5,
        "ram_total_gb": 16.0,
        "disk_free_gb": 120.0,
        "gpu": {"name": "RTX 3050", "vram_free_mb": 5900, "vram_total_mb": 6144, "temp_c": 52},
    })
    assert "RTX 3050" in hw_line and "cpu=6P/12L" in hw_line

    with batch_run_log(tmp_path / "logs", tag="unit_test") as (log, log_path):
        log.info("hardware: %s", hw_line)
        log.warning("missing_days=['2026-10-10']")

    assert log_path.is_file()
    content = log_path.read_text(encoding="utf-8")
    assert "[INFO] hardware: cpu=6P/12L" in content
    assert "[WARNING] missing_days=['2026-10-10']" in content
