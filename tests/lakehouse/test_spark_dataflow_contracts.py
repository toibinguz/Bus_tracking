"""Unit & contract tests for IT4931 PySpark distributed dataflow primitives."""

from __future__ import annotations

from argparse import Namespace
import json
from pathlib import Path
import subprocess
import sys

import pytest

from modules.lakehouse.hdfs import (
    gold_baseline_spark,
    gold_features_spark,
    silver_spark_job,
)
from modules.lakehouse.hdfs.spark_adapter import SparkAdapter, cli_spec

HDFS_DIR = Path(__file__).resolve().parents[2] / "modules" / "lakehouse" / "hdfs"


def test_spark_jobs_avoid_groupbykey_and_include_cyclic_hmm_policy():
    for name in ("silver_spark_job.py", "gold_baseline_spark.py", "gold_features_spark.py"):
        src = (HDFS_DIR / name).read_text(encoding="utf-8")
        assert ".groupByKey(" not in src, f"groupByKey anti-pattern found in {name}"
    assert "HMM_HUB_LAYOVER_MAX_SEC" in silver_spark_job.SILVER_POLICY_KEYS
    assert "HMM_TIEBREAK_DELTA" in silver_spark_job.SILVER_POLICY_KEYS
    silver_src = (HDFS_DIR / "silver_spark_job.py").read_text(encoding="utf-8")
    assert "sc.broadcast(reference)" in silver_src
    assert "repartitionAndSortWithinPartitions" in silver_src
    baseline_src = (HDFS_DIR / "gold_baseline_spark.py").read_text(encoding="utf-8")
    assert "repartitionAndSortWithinPartitions" in baseline_src


def test_silver_projection_stats_monoid_is_associative_and_o1():
    s1 = silver_spark_job._session_stats(
        {"input_events": 120, "worker_peak_rss_kib": 50000, "executor_host": "worker-1", "engine": "cpp_native"}
    )
    s2 = silver_spark_job._session_stats(
        {"input_events": 450, "worker_peak_rss_kib": 42000, "executor_host": "worker-2", "engine": "cpp_native"}
    )
    s3 = silver_spark_job._session_stats(
        {"input_events": 80, "worker_peak_rss_kib": None, "executor_host": "worker-1", "engine": "python"}
    )
    merge = silver_spark_job._merge_projection_stats
    empty = silver_spark_job._EMPTY_PROJECTION_STATS

    left = merge(merge(s1, s2), s3)
    right = merge(s1, merge(s2, s3))
    assert left == right
    assert merge(empty, left) == left
    assert left["vehicle_sessions"] == 3
    assert left["largest_session_events"] == 450
    assert left["peak_worker_rss_kib"] == 50000
    assert left["executor_hosts"] == frozenset({"worker-1", "worker-2"})
    assert left["engines"] == frozenset({"cpp_native", "python"})


def test_baseline_secondary_sort_partitioner_and_empty_route_tier3_marker():
    p1 = gold_baseline_spark._baseline_route_partition(("02", 1, "go", 100.0, 10.0))
    p2 = gold_baseline_spark._baseline_route_partition(("02", 99, "re", 999.0, 500.0))
    assert p1 == p2 and p1 >= 0

    stations = [
        (0, 100, "Origin", 0.0),
        (1, 101, "Stop A", 200.0),
        (2, 102, "Stop B", 500.0),
        (3, 103, "Stop C", 800.0),
        (4, 104, "Dest", 1000.0),
    ]
    shape_len_map = {("01", "go"): 1000.0, ("01", "re"): 1000.0, ("02", "go"): 1000.0, ("02", "re"): 1000.0}
    stations_map = {
        ("01", "go"): stations,
        ("01", "re"): stations,
        ("02", "go"): stations,
        ("02", "re"): stations,
    }
    # Route 01 has 0 fit pings (only sentinel marker); Route 02 has sorted pings.
    raw_pairs = [
        gold_baseline_spark._baseline_empty_marker("01"),
        gold_baseline_spark._baseline_empty_marker("02"),
        gold_baseline_spark._baseline_sort_pair(
            {"route_code": "02", "vehicle_id": 7, "direction": "go", "device_epoch_s": 1794445200.0, "s_bus_m": 150.0, "dt": "2026-11-12"}
        ),
        gold_baseline_spark._baseline_sort_pair(
            {"route_code": "02", "vehicle_id": 7, "direction": "go", "device_epoch_s": 1794445260.0, "s_bus_m": 550.0, "dt": "2026-11-12"}
        ),
        gold_baseline_spark._baseline_sort_pair(
            {"route_code": "02", "vehicle_id": 7, "direction": "go", "device_epoch_s": 1794445320.0, "s_bus_m": 850.0, "dt": "2026-11-12"}
        ),
    ]
    raw_pairs.sort(key=lambda pair: pair[0])
    engines = []
    out = list(
        gold_baseline_spark._project_sorted_baseline_partition(
            raw_pairs, shape_len_map, stations_map, "2026-11-12", "2026-11-12", engines.append
        )
    )
    routes_emitted = {row[0] for row in out}
    assert routes_emitted == {"01", "02"}
    route01_tiers = {row[12] for row in out if row[0] == "01"}
    assert route01_tiers == {3}
    assert len(engines) >= 1


def test_spark_adapter_forwards_disjoint_train_end_and_validation_end():
    args = Namespace(
        routes=["02"],
        all_routes=False,
        silver_start="2026-11-04",
        fit_end_date="2026-11-17",
        from_day="2026-11-18",
        train_end="2026-12-05",
        validation_start="2026-12-11",
        validation_end="2026-12-12",
        test_start="2026-12-13",
        to_day="2026-12-19",
        no_valid=False,
        forecast_every=120.0,
        feature_routes=["02"],
    )
    spec = cli_spec(args, ("silver", "baseline", "features"))
    assert spec.train_end == "2026-12-05"
    assert spec.validation_end == "2026-12-12"
    assert spec.train_end_date == "2026-12-05"
    assert spec.includes_features("2026-12-05") is True
    assert spec.includes_features("2026-12-08") is False
    assert spec.includes_features("2026-12-11") is True
    assert spec.includes_features("2026-12-13") is True

    gargs = SparkAdapter(args).gold_args(spec, {"silver": {"snapshot_id": "a" * 64}})
    assert gargs.train_end == "2026-12-05"
    assert gargs.validation_start == "2026-12-11"
    assert gargs.validation_end == "2026-12-12"
    assert gargs.no_valid is False


def test_all_spark_jobs_import_without_pandas_or_pyarrow():
    probe = """
import json, sys
import modules.lakehouse.hdfs.silver_spark_job
import modules.lakehouse.hdfs.gold_baseline_spark
import modules.lakehouse.hdfs.gold_features_spark
import modules.lakehouse.hdfs.spark_adapter
print(json.dumps({"pandas": "pandas" in sys.modules, "pyarrow": "pyarrow" in sys.modules}))
"""
    res = subprocess.run([sys.executable, "-c", probe], check=True, capture_output=True, text=True)
    assert json.loads(res.stdout) == {"pandas": False, "pyarrow": False}
