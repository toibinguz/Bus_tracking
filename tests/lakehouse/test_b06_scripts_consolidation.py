"""Contract & smoke tests for B06: scripts/ 22 -> 3 consolidation and caller integrity."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]

REMOVED_OR_MOVED = (
    "run_local_batch_pipeline.py",
    "hdfs_build_history_snapshot.py",
    "hdfs_build_gold_baseline.py",
    "hdfs_build_causal_features.py",
    "hdfs_import_history.py",
    "verify_hdfs_history_import.py",
    "export_hdfs_history_reference.py",
    "sync_gold_to_serving_db.py",
    "train_causal_eta.py",
    "ingest_canonical_busmap_master.py",
    "cloud_crawler_step.py",
    "run_production_crawler.py",
    "sync_from_hf.py",
    "daily_catalog_refresh.py",
    "r04_measure.py",
    "r05_compare.py",
    "r05_docker_prep.py",
    "render_report_charts.py",
    "hdfs_demo.ps1",
    "hdfs_provision_namespace.sh",
    "provision_speed_nats.py",
)


def test_ac6_1_scripts_contains_exact_three_entrypoints_and_targets_moved():
    scripts_dir = ROOT / "scripts"
    entries = sorted(
        p.name
        for p in scripts_dir.iterdir()
        if p.name != "__pycache__" and not p.name.endswith(".pyc")
    )
    assert entries == ["batch.py", "crawl.py", "run_speed_layer.py"]

    report_dir = ROOT / "docs" / "bao-cao" / "kiem-chung" / "scripts"
    for name in ("r04_measure.py", "r05_compare.py", "r05_docker_prep.py", "render_report_charts.py"):
        assert (report_dir / name).is_file(), f"missing moved report script: {name}"
    for name in ("r04_measure.py", "r05_docker_prep.py", "render_report_charts.py"):
        text = (report_dir / name).read_text(encoding="utf-8")
        assert "parents[4]" in text, f"{name} must resolve ROOT via parents[4]"

    assert (ROOT / "infra" / "hdfs" / "hdfs_demo.ps1").is_file()
    assert (ROOT / "infra" / "hdfs" / "hdfs_provision_namespace.sh").is_file()
    assert (ROOT / "infra" / "speed" / "provision_speed_nats.py").is_file()

    hdfs_demo = (ROOT / "infra" / "hdfs" / "hdfs_demo.ps1").read_text(encoding="utf-8")
    assert r"..\..\docker-compose.hdfs.yml" in hdfs_demo
    assert (ROOT / "docker-compose.hdfs.yml").is_file()


def test_ac6_2_zero_dangling_old_script_references():
    pattern = re.compile(
        r"scripts[/\\](?:" + "|".join(re.escape(name) for name in REMOVED_OR_MOVED) + r")\b"
    )
    scan_roots = [
        ROOT / "modules",
        ROOT / "tests",
        ROOT / ".github",
        ROOT / "infra",
        ROOT / "experiments",
        *ROOT.glob("docker-compose*.yml"),
        *ROOT.glob("run_*.ps1"),
    ]
    matches: list[str] = []
    for target in scan_roots:
        files = [target] if target.is_file() else [p for p in target.rglob("*") if p.is_file()]
        for file_path in files:
            if file_path.suffix in {".pyc", ".db", ".sqlite", ".parquet", ".png", ".pdf"}:
                continue
            if "__pycache__" in file_path.parts:
                continue
            if file_path.resolve() == Path(__file__).resolve():
                continue
            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in pattern.finditer(content):
                matches.append(f"{file_path.relative_to(ROOT).as_posix()}: {m.group(0)}")
    assert matches == []


@pytest.mark.parametrize(
    "argv",
    [
        ["scripts/batch.py", "--help"],
        ["scripts/batch.py", "run", "--help"],
        ["scripts/batch.py", "cleanup", "--help"],
        ["scripts/batch.py", "rollback", "--help"],
        ["scripts/batch.py", "hdfs", "--help"],
        ["scripts/batch.py", "hdfs", "export-ref", "--help"],
        ["scripts/batch.py", "gtfs", "--help"],
        ["scripts/crawl.py", "--help"],
        ["scripts/crawl.py", "cloud", "--help"],
        ["scripts/run_speed_layer.py", "--help"],
    ],
)
def test_ac6_3_cli_help_succeeds_without_errors(argv):
    res = subprocess.run(
        [sys.executable, *argv],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip()


def test_ac6_3_ci_workflow_uses_crawl_cloud_with_minimal_imports():
    wf = (ROOT / ".github" / "workflows" / "crawl_bus.yml").read_text(encoding="utf-8")
    assert "python scripts/crawl.py cloud" in wf
    assert "cloud_crawler_step.py" not in wf

    code = (
        "import sys, types; "
        "called = []; "
        "fake = types.ModuleType('modules.ingestion.crawler.cloud_crawler_runner'); "
        "fake.main = lambda: called.append(list(sys.argv)); "
        "sys.modules['modules.ingestion.crawler.cloud_crawler_runner'] = fake; "
        "sys.path.insert(0, 'scripts'); "
        "import crawl; "
        "rc = crawl.main(['cloud']); "
        "heavy = [m for m in ('pyarrow', 'xgboost', 'fastapi') if m in sys.modules]; "
        "assert rc == 0 and called == [['crawl.py cloud']] and not heavy, (rc, called, heavy)"
    )
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr


def test_ac6_3_batch_run_cleanup_rollback_and_hdfs_export_ref_dispatch(tmp_path):
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    batch = importlib.import_module("batch")

    with patch("modules.lakehouse.continuous_pipeline.run_continuous_batch") as mock_run:
        mock_run.return_value = {"release_id": "r-cli", "published": False}
        rc = batch.main(["run", "--data-root", str(tmp_path), "--release-mode", "baseline_only", "--routes", "02", "--dry-run"])
        assert rc == 0
        mock_run.assert_called_once()
        kwargs = mock_run.call_args.kwargs
        assert kwargs["release_mode"] == "baseline_only"
        assert kwargs["routes"] == ["02"]
        assert kwargs["publish"] is False

    with patch("modules.lakehouse.continuous_pipeline.cleanup_workspace") as mock_cleanup:
        mock_cleanup.return_value = {"removed_temps": [], "removed_releases": [], "removed_incomplete": [], "removed_builds": []}
        assert batch.main(["cleanup", "--data-root", str(tmp_path), "--keep-releases", "3", "--keep-builds", "2"]) == 0
        mock_cleanup.assert_called_once_with(tmp_path, keep_releases=3, keep_builds=2)

    with patch("modules.lakehouse.release_bundle.rollback_release") as mock_rb:
        mock_rb.return_value = {"release_id": "r-prev"}
        assert batch.main(["rollback", "--data-root", str(tmp_path)]) == 0
        mock_rb.assert_called_once_with(tmp_path)

    with patch("modules.lakehouse.hdfs.reference_export.main") as mock_exp:
        assert batch.main(["hdfs", "export-ref", "in.db", "out.json"]) == 0
        mock_exp.assert_called_once_with("in.db", "out.json")

    for removed_cmd in ("local", "train"):
        res = subprocess.run(
            [sys.executable, "scripts/batch.py", removed_cmd],
            cwd=str(ROOT), capture_output=True, text=True, timeout=30,
        )
        assert res.returncode != 0, f"Removed subcommand {removed_cmd!r} should fail"


def test_batch_run_explicit_dates_missing_days_and_baseline_fit_days(tmp_path):
    from modules.lakehouse.layout import WindowPolicy, find_missing_calendar_days

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    batch = importlib.import_module("batch")

    # 1. Explicit 6 flags pass explicit_window cleanly
    with patch("modules.lakehouse.continuous_pipeline.run_continuous_batch") as mock_run:
        mock_run.return_value = {"release_id": "r-exp", "published": False}
        rc = batch.main([
            "run", "--data-root", str(tmp_path), "--release-mode", "full_ml",
            "--silver-start", "2026-10-08", "--fit-end-date", "2026-10-21",
            "--from-day", "2026-10-22", "--validation-start", "2026-11-12",
            "--test-start", "2026-11-13", "--to-day", "2026-11-19", "--dry-run",
        ])
        assert rc == 0
        kw = mock_run.call_args.kwargs
        assert kw["window_policy"] is None
        assert kw["explicit_window"] == {
            "silver_start": "2026-10-08",
            "fit_end_date": "2026-10-21",
            "from_day": "2026-10-22",
            "validation_start": "2026-11-12",
            "test_start": "2026-11-13",
            "to_day": "2026-11-19",
        }

    # 2. Mixing explicit dates and day counts, or omitting required explicit flags -> exit 2
    bad_argvs = [
        ["run", "--data-root", str(tmp_path), "--silver-start", "2026-10-08", "--fit-end-date", "2026-10-21", "--fit-days", "14"],
        ["run", "--data-root", str(tmp_path), "--release-mode", "baseline_only", "--fit-end-date", "2026-10-21"],
        ["run", "--data-root", str(tmp_path), "--release-mode", "full_ml", "--silver-start", "2026-10-08", "--fit-end-date", "2026-10-21"],
    ]
    for argv in bad_argvs:
        with pytest.raises(SystemExit) as exc:
            batch.main(argv)
        assert exc.value.code == 2

    # 3. Missing calendar day detection & baseline_only honoring fit_days
    days = ["2026-10-08", "2026-10-09", "2026-10-11", "2026-10-12"]
    assert find_missing_calendar_days(days, "2026-10-08", "2026-10-12") == ["2026-10-10"]
    win = WindowPolicy(fit_days=2).resolve(days, require_features=False)
    assert win["silver_start"] == "2026-10-08"
    assert win["fit_end_date"] == "2026-10-09"
