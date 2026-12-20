"""PySpark Silver -> Gold Baseline Matrix (Broadcast -> Secondary Sort -> Partitioned Reduce -> Write).

Distributed dataflow (IT4931 Lambda Batch Layer):
  1. Broadcast Dimension Tables: ship static `(shape_len_map, stations_map)` once per executor.
  2. Filter + Map + Secondary Sort (`repartitionAndSortWithinPartitions`): filter Silver telemetry
     to `fit_end_date`, key by `(route_code, vehicle_id, direction, device_epoch_s, s_bus_m)`,
     partition deterministically by `route_code`, and external-sort within each partition —
     eliminating `groupByKey()`'s un-spilled in-memory grouping anti-pattern.
  3. Partitioned Stateful Reduce (`mapPartitions`): stream one pre-sorted route at a time via
     `itertools.groupby` into the C++17 native kernel (with Python SSOT fallback) to compute the
     4-tier hierarchical segment travel-time matrix.
  4. Write Parquet & Bounded Tier Aggregate: write immutable Gold build, verify tier totals in
     one scan (`<=4` rows collected to driver), and atomically switch `manifest.json`.
"""
from __future__ import annotations

from itertools import groupby
import zlib

from modules.lakehouse.hdfs.spark_adapter import SparkAdapter, cli_spec
from modules.lakehouse.pipeline.baseline import (
    aggregate_route_baseline,  # noqa: F401  (re-export cho tests/lakehouse)
    build_reference_lookup,
    compute_route_baseline,
    extract_partition_samples,  # noqa: F401  (re-export cho tests/lakehouse)
)
from modules.lakehouse.pipeline.spec import run_pipeline, stage_manifest, validate_counts

build_route_baseline_spark = compute_route_baseline


def _baseline_route_partition(key) -> int:
    """Deterministic CRC32 partitioner co-locating all pings of one route_code."""
    return zlib.crc32(str(key[0]).encode("utf-8")) & 0x7FFFFFFF


def _baseline_sort_pair(row):
    """Map one Silver row to a Secondary Sort ((route_code, vid, dir, epoch, s), payload) pair."""
    route_code = str(row["route_code"])
    vehicle_id = int(row["vehicle_id"])
    direction = str(row["direction"])
    epoch_s = float(row["device_epoch_s"])
    s_bus_m = float(row["s_bus_m"])
    dt_str = str(row["dt"])
    return (
        (route_code, vehicle_id, direction, epoch_s, s_bus_m),
        (vehicle_id, direction, epoch_s, s_bus_m, dt_str),
    )


def _baseline_empty_marker(route_code: str):
    """Sentinel sort pair ensuring routes with 0 fit-window pings still emit Tier-3 fallback rows."""
    return ((str(route_code), -1, "", -1.0, -1.0), None)


def _project_sorted_baseline_partition(
    sorted_pairs,
    shape_len_map,
    stations_map,
    fit_end_date: str,
    train_end_date: str | None,
    record_engine=None,
):
    """Stream pre-sorted `(sort_key, row_or_None)` pairs route-by-route into C++17/Python baseline."""
    for route_code, group in groupby(sorted_pairs, key=lambda pair: pair[0][0]):
        rows = (payload for _, payload in group if payload is not None)
        yield from build_route_baseline_spark(
            route_code,
            rows,
            shape_len_map,
            stations_map,
            fit_end_date,
            record_engine,
            train_end_date=train_end_date,
        )


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, help="Published 64-hex Silver snapshot ID")
    parser.add_argument("--fit-end-date", required=True)
    parser.add_argument("--train-end", default=None)
    parser.add_argument("--routes", nargs="+", help="Optional subset of route_code values")
    parser.add_argument("--partitions", type=int, default=16)
    parser.add_argument("--all-routes", action="store_true")
    args = parser.parse_args()
    stages = ("baseline",)
    return run_pipeline(cli_spec(args, stages), SparkAdapter(args))


def execute(spec, args, source):
    """PySpark entrypoint: HDFS Silver Parquet -> HDFS Gold Baseline Matrix."""
    from datetime import date, datetime, timezone
    import json
    from pathlib import Path
    import sys
    import time
    from uuid import uuid4

    from pyspark.sql import SparkSession, functions as F
    from modules.lakehouse.hdfs.spark_schema import spark_schema
    from modules.lakehouse.pipeline.schema import BASELINE

    root = Path(__file__).resolve().parents[3]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from config.system_config import HDFS_DEFAULT_ROOT
    from modules.lakehouse.hdfs.gold_publication import publish_gold
    from modules.lakehouse.hdfs.hf_bronze import digest, encoded

    hdfs_root = HDFS_DEFAULT_ROOT
    gold_root_prefix = hdfs_root + "/gold/agg_segment_travel_times"

    if len(args.snapshot) != 64 or any(c not in "0123456789abcdef" for c in args.snapshot):
        raise ValueError("invalid snapshot ID")
    date.fromisoformat(args.fit_end_date)
    if args.partitions < 1:
        raise ValueError("partitions must be positive")

    started = time.monotonic()
    spark = (
        SparkSession.builder.appName("bus-eta-gold-baseline")
        .config("spark.sql.session.timeZone", "Asia/Ho_Chi_Minh")
        .config("spark.sql.sources.partitionColumnTypeInference.enabled", "false")
        .getOrCreate()
    )
    sc = spark.sparkContext
    sc.setLogLevel("WARN")
    spark.conf.set("spark.sql.shuffle.partitions", str(args.partitions))

    def read_bytes(path: str) -> bytes:
        return bytes(spark.read.format("binaryFile").load(path).first().content)

    bc_shapes = None
    bc_stations = None
    try:
        # ── STAGE 1: Load & Broadcast Static Corridor Dimension Tables ─────────
        ref_raw = read_bytes(source["reference_path"])
        if digest(ref_raw) != source["reference_sha256"]:
            raise ValueError("reference content hash mismatch")
        reference = json.loads(ref_raw)
        shape_len_map, stations_map = build_reference_lookup(reference)

        silver_df = spark.read.parquet(source["silver_path"])
        if spec.routes is not None:
            silver_df = silver_df.filter(F.col("route_code").isin(list(spec.routes)))

        # Bounded distinct collect: <=176 route codes.
        active_routes = sorted(
            r.route_code
            for r in silver_df.select("route_code").distinct().collect()
            if r.route_code is not None
        )
        if not active_routes:
            raise ValueError("no active routes in Silver selection")

        fit_df = silver_df.filter(spec.includes_fit(F.col("dt"))).select(
            "route_code",
            "direction",
            "vehicle_id",
            "device_epoch_s",
            "s_bus_m",
            "derived_speed_kmh",
            "dt",
        )

        engines = {name: sc.accumulator(0) for name in ("cpp_native", "python")}
        bc_shapes = sc.broadcast(shape_len_map)
        bc_stations = sc.broadcast(stations_map)
        fit_end = args.fit_end_date
        train_end = spec.train_end_date
        num_parts = min(len(active_routes), args.partitions)

        # ── STAGE 2: Map + Secondary Sort (Shuffle & External Sort by Route) ───
        # Partition by route_code and sort within each partition by (vid, dir, epoch, s).
        # Spark spills to disk automatically during shuffle/sort — no groupByKey() RAM blowup.
        mapped_pings = fit_df.rdd.map(_baseline_sort_pair)
        route_markers = sc.parallelize(active_routes, num_parts).map(_baseline_empty_marker)
        sorted_by_route = mapped_pings.union(route_markers).repartitionAndSortWithinPartitions(
            num_parts, _baseline_route_partition
        )

        # ── STAGE 3: Partitioned Reduce (Streaming Route -> C++17/Python) ──────
        matrix_rdd = sorted_by_route.mapPartitions(
            lambda part: _project_sorted_baseline_partition(
                part,
                bc_shapes.value,
                bc_stations.value,
                fit_end,
                train_end,
                lambda name: engines[name].add(1),
            )
        )

        # ── STAGE 4: Write Immutable Parquet & Bounded Tier Aggregate ──────────
        gold_schema = spark_schema(BASELINE)
        gold_root = f"{gold_root_prefix}/snapshot={args.snapshot}"
        build_id = uuid4().hex
        gold_data_path = f"{gold_root}/builds/{build_id}/data"

        gold_df = spark.createDataFrame(matrix_rdd, gold_schema)
        gold_df.coalesce(min(4, args.partitions)).write.mode("errorifexists").parquet(gold_data_path)

        # Single Parquet scan yields both 4-tier breakdown (<=4 rows collected) and total row_count.
        tier_rows = spark.read.parquet(gold_data_path).groupBy("quality_tier").count().collect()
        tier_counts = {int(r["quality_tier"]): int(r["count"]) for r in tier_rows}
        row_count = sum(tier_counts.values())
        validate_counts(tier_counts, row_count, range(4))

        manifest = {
            "schema_version": "gold-baseline.v1",
            "snapshot_id": args.snapshot,
            "build_id": build_id,
            "reference_sha256": source["reference_sha256"],
            "fit_end_date": args.fit_end_date,
            "train_end_date": spec.train_end_date,
            "test_start_date": spec.test_start,
            "routes": active_routes,
            "row_count": row_count,
            "tier_counts": tier_counts,
            "gold_data_path": gold_data_path,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
        manifest = stage_manifest(
            "baseline", spec, [k for k, counter in engines.items() if counter.value], **manifest
        )
        publish_gold(spark, gold_root, build_id, encoded(manifest))
        print("GOLD_RESULT=" + json.dumps(manifest), flush=True)
        return manifest
    finally:
        for bc in (bc_shapes, bc_stations):
            if bc is not None:
                try:
                    bc.unpersist()
                except Exception:
                    pass
        spark.stop()


if __name__ == "__main__":
    main()
