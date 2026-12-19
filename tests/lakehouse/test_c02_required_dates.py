"""Contract & fail-fast negative tests for C02: zero hardcoded dates and required explicit parameters."""
from __future__ import annotations

from argparse import Namespace
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from core_cpp.native_bridge import build_route_baseline_native
from modules.eta.baseline.baseline_matrix_builder import build_and_evaluate_baseline_matrix
from modules.ingestion.crawler.dataset_sync import sync_from_hf
from modules.lakehouse.hdfs import gold_features_spark
from modules.lakehouse.hdfs.spark_adapter import cli_spec
from modules.lakehouse.pipeline.baseline import GOLD_BASELINE_COLUMNS
from modules.lakehouse.pipeline.spec import PipelineSpec
from modules.lakehouse.serving_sync import sync_gold_to_serving_db

ROOT = Path(__file__).resolve().parents[2]


def test_ac2_1_zero_date_literals_in_config():
    pattern = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
    hits: list[str] = []
    for p in sorted((ROOT / "config").glob("*.py")):
        for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
            if pattern.search(line):
                hits.append(f"{p.relative_to(ROOT).as_posix()}:{idx}: {line.strip()}")
    assert hits == [], f"Hardcoded dates remain in config/: {hits}"


def test_ac2_2_zero_active_references_to_removed_date_constants():
    pattern = re.compile(
        r"\b(?:CANONICAL_START_DATE|BASELINE_FIT_END_DATE|TRAIN_SPLIT_END_DATE|"
        r"TEST_SPLIT_START_DATE|TEST_SPLIT_END_DATE|MODEL_VALIDATION_START_DATE|POOL_START_DATE)\b"
    )
    hits: list[str] = []
    for base in ("config", "modules", "scripts", "core_cpp"):
        for p in (ROOT / base).rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            for idx, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
                if pattern.search(line):
                    hits.append(f"{p.relative_to(ROOT).as_posix()}:{idx}: {line.strip()}")
    assert hits == [], f"Removed date constants still referenced: {hits}"


def test_ac2_3_pipeline_spec_fail_fast_missing_and_invalid_dates():
    # Case 1: silver missing silver_start
    with pytest.raises(ValueError, match="silver_start"):
        PipelineSpec(stages=("silver",), routes=("02",))

    # Case 2: baseline missing fit_end_date
    with pytest.raises(ValueError, match="fit_end_date"):
        PipelineSpec(stages=("baseline",), routes=("02",), silver_start="2026-12-01")

    # Case 3: serving missing fit_end_date
    with pytest.raises(ValueError, match="fit_end_date"):
        PipelineSpec(stages=("serving",), routes=("02",))

    # Case 4: features missing from_day/to_day/test_start
    with pytest.raises(ValueError, match="from_day"):
        PipelineSpec(stages=("features",), routes=("02",))

    # Case 5: silver+baseline+features missing to_day/test_start
    with pytest.raises(ValueError, match="to_day"):
        PipelineSpec(
            stages=("silver", "baseline", "features"),
            routes=("02",),
            silver_start="2026-12-01",
            fit_end_date="2026-12-02",
        )
    with pytest.raises(ValueError, match="test_start"):
        PipelineSpec(
            stages=("silver", "baseline", "features"),
            routes=("02",),
            silver_start="2026-12-01",
            fit_end_date="2026-12-02",
            to_day="2026-12-05",
        )

    # Case 6: malformed & reversed dates
    for bad in ("2026-13-40", "", "   "):
        with pytest.raises(ValueError):
            PipelineSpec(stages=("silver",), routes=("02",), silver_start=bad)
    with pytest.raises(ValueError):
        PipelineSpec(stages=("silver", "baseline"), routes=("02",), silver_start="2026-12-05", fit_end_date="2026-12-04")
    with pytest.raises(ValueError):
        PipelineSpec(
            stages=("silver", "baseline", "features"),
            routes=("02",),
            silver_start="2026-12-01",
            fit_end_date="2026-12-05",
            from_day="2026-12-05",
            to_day="2026-12-06",
            test_start="2026-12-06",
        )
    with pytest.raises(ValueError):
        PipelineSpec(
            stages=("silver", "baseline", "features"),
            routes=("02",),
            silver_start="2026-12-01",
            fit_end_date="2026-12-02",
            from_day="2026-12-03",
            to_day="2026-12-02",
            test_start="2026-12-03",
        )
    with pytest.raises(ValueError):
        PipelineSpec(
            stages=("silver", "baseline", "features"),
            routes=("02",),
            silver_start="2026-12-01",
            fit_end_date="2026-12-02",
            from_day="2026-12-03",
            validation_start="2026-12-06",
            test_start="2026-12-05",
            to_day="2026-12-06",
        )


    # Case 6b: empty-string optional date fields must fail fast
    with pytest.raises(ValueError):
        PipelineSpec(stages=("baseline",), routes=("02",), silver_start="", fit_end_date="2026-12-02")
    with pytest.raises(ValueError):
        PipelineSpec(stages=("silver",), routes=("02",), silver_start="2026-12-01", fit_end_date="")
    with pytest.raises(ValueError):
        PipelineSpec(
            stages=("silver", "baseline", "features"),
            routes=("02",),
            silver_start="2026-12-01",
            fit_end_date="2026-12-02",
            from_day="2026-12-03",
            validation_start="",
            test_start="2026-12-05",
            to_day="2026-12-06",
        )


def test_ac2_3_sync_native_builder_crawler_and_cli_fail_fast(tmp_path, monkeypatch):
    # Case 7: sync_gold_to_serving_db with no fit_end_date in manifest or arg
    gold_dir = tmp_path / "gold"
    gold_dir.mkdir()
    empty_table = pa.table({col: [] for col in GOLD_BASELINE_COLUMNS})
    pq.write_table(empty_table, gold_dir / "part-00000.parquet")
    with pytest.raises(ValueError, match="fit_end_date"):
        sync_gold_to_serving_db(gold_parquet_dir=gold_dir, output_db=tmp_path / "out.db")

    # Case 8: build_route_baseline_native requires fit_end_date (8 args before fit_end_date)
    empty_i = np.array([], dtype=np.int32)
    empty_f = np.array([], dtype=np.float64)
    with pytest.raises(TypeError):
        build_route_baseline_native(
            100.0, [], 100.0, [], empty_i, empty_i, empty_f, empty_f  # type: ignore[call-arg]
        )
    with pytest.raises(ValueError, match="fit_end_date"):
        build_route_baseline_native(100.0, [], 100.0, [], empty_i, empty_i, empty_f, empty_f, "")

    # Case 8b: build_and_evaluate_baseline_matrix requires fit_end_date
    with pytest.raises(TypeError):
        build_and_evaluate_baseline_matrix()  # type: ignore[call-arg]

    # Case 9: sync_from_hf requires from_date and to_date (Python + CLI)
    with pytest.raises(TypeError):
        sync_from_hf()  # type: ignore[call-arg]
    res_sync = subprocess.run(
        [sys.executable, "scripts/crawl.py", "sync"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=30,
    )
    assert res_sync.returncode == 2, res_sync.stderr

    # Case 10: Spark HDFS CLI subcommands require date flags
    for argv in (
        ["scripts/batch.py", "hdfs", "silver", "--reference", "r", "--all-received"],
        ["scripts/batch.py", "hdfs", "baseline", "--snapshot", "0" * 64],
        ["scripts/batch.py", "hdfs", "features", "--snapshot", "0" * 64],
    ):
        res = subprocess.run([sys.executable, *argv], cwd=str(ROOT), capture_output=True, text=True, timeout=30)
        assert res.returncode == 2, f"Expected exit 2 for {argv}, got {res.returncode}: {res.stderr}"

    # Case 10b: cli_spec rejects missing required dates
    with pytest.raises(ValueError, match="silver_start"):
        cli_spec(Namespace(routes=["02"], all_routes=False), ("silver",))

    # Case 11: gold_features_spark.execute rejects missing baseline_manifest['fit_end_date'] before SparkSession
    import types

    fake_pyspark = types.ModuleType("pyspark")
    fake_sql = types.ModuleType("pyspark.sql")
    fake_sql.SparkSession = object
    fake_sql.functions = types.SimpleNamespace()
    monkeypatch.setitem(sys.modules, "pyspark", fake_pyspark)
    monkeypatch.setitem(sys.modules, "pyspark.sql", fake_sql)

    spec = PipelineSpec(
        stages=("features",),
        routes=("02",),
        from_day="2026-12-03",
        to_day="2026-12-05",
        test_start="2026-12-04",
    )
    fake_args = Namespace(snapshot="0" * 64, forecast_every=120.0, partitions=1)
    with pytest.raises(ValueError, match="missing required fit_end_date"):
        gold_features_spark.execute(spec, fake_args, {}, {})
