"""PySpark Bronze -> Observed Silver Snapshot (Map -> Shuffle/Reduce -> Secondary Sort -> Stateful MapPartitions -> Write).

Distributed dataflow (IT4931 Lambda Batch Layer):
  1. Broadcast + Map (`mapPartitions`): broadcast canonical `reference.json` once per executor,
     verify SHA-256 of each received HDFS Bronze batch, and normalize JSONL lines.
  2. Shuffle & ReduceByKey (Deduplication): merge duplicate `event_id` observations across
     overlapping Bronze batches into one idempotent canonical record + full `batch_ids` lineage.
  3. Secondary Sort (`repartitionAndSortWithinPartitions`): co-locate every `(route_id, vehicle_id)`
     on one executor sorted strictly by `(observed_ms, event_id)` without driver `collect()`.
  4. Partitioned Stateful Map (`mapPartitions`): stream continuous vehicle sessions through
     `CyclicCompressedHMM` (C++17 native kernel with Python fallback).
  5. Partitioned Write & Bounded Reduce: write Parquet partitioned by `(route_code, dt)`,
     aggregate execution telemetry via O(1) distributed `reduce` (no O(N) driver `collect()`),
     verify exact row-accounting conservation, and atomically publish the snapshot manifest.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.system_config import HDFS_DEFAULT_ROOT
from modules.lakehouse.hdfs.hf_bronze import digest, encoded
from modules.lakehouse.hdfs.history_execution import read_batches
from modules.lakehouse.hdfs.spark_adapter import SparkAdapter, cli_spec
from modules.lakehouse.pipeline.silver import (
    event_pair,
    merge_bus,
    ordered_event,
    project_vehicles,
)
from modules.lakehouse.pipeline.spec import (
    FORECAST_SECONDS,
    MAX_SESSION_EVENTS,
    logic_version,
    run_pipeline,
    stage_manifest,
)

HDFS = HDFS_DEFAULT_ROOT
PUBLICATIONS = HDFS + "/_published/history_snapshots"

SILVER_POLICY_KEYS = (
    "MAX_CORRIDOR_CROSS_TRACK_M",
    "MAX_GPS_BACKWARD_JITTER_M",
    "FRENET_MIN_FORWARD_WINDOW_M",
    "FRENET_MAX_SPEED_MPS",
    "GPS_DRIFT_MAX_SPEED_KMPH",
    "STALE_DELTA_T_MAX_SEC",
    "TERMINAL_RESET_ZONE_M",
    "HMM_HUB_LAYOVER_MAX_SEC",
    "HMM_TIEBREAK_DELTA",
    "METERS_PER_DEG_LON_EQUATOR",
    "METERS_PER_DEG_LAT",
)


def _vehicle_partition(key) -> int:
    """Deterministic hash partitioner co-locating each (route_id, vehicle_id) for Secondary Sort."""
    return int(key[0]) * 1000003 + int(key[1])


def _session_stats(row) -> dict:
    """Map one projected vehicle session to an O(1) monoid element for distributed reduce."""
    rss = row.get("worker_peak_rss_kib")
    return {
        "vehicle_sessions": 1,
        "largest_session_events": int(row["input_events"]),
        "peak_worker_rss_kib": int(rss) if rss is not None else 0,
        "executor_hosts": frozenset((str(row["executor_host"]),)),
        "engines": frozenset((str(row["engine"]),)),
    }


def _merge_projection_stats(left: dict, right: dict) -> dict:
    """Associative/commutative monoid combine for executor-side stats aggregation (O(1) driver collect)."""
    return {
        "vehicle_sessions": left["vehicle_sessions"] + right["vehicle_sessions"],
        "largest_session_events": max(left["largest_session_events"], right["largest_session_events"]),
        "peak_worker_rss_kib": max(left["peak_worker_rss_kib"], right["peak_worker_rss_kib"]),
        "executor_hosts": left["executor_hosts"] | right["executor_hosts"],
        "engines": left["engines"] | right["engines"],
    }


_EMPTY_PROJECTION_STATS = {
    "vehicle_sessions": 0,
    "largest_session_events": 0,
    "peak_worker_rss_kib": 0,
    "executor_hosts": frozenset(),
    "engines": frozenset(),
}


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--batch-id", nargs="+", help="explicit bounded set of received HF batches")
    selection.add_argument("--all-received", action="store_true", help="explicitly process the entire received ledger")
    parser.add_argument("--partitions", type=int, default=32)
    parser.add_argument(
        "--max-session-events",
        "--max-vehicle-events",
        dest="max_session_events",
        type=int,
        default=MAX_SESSION_EVENTS,
    )
    parser.add_argument("--max-batch-bytes", type=int, default=16 * 1024 * 1024)
    parser.add_argument("--fail-before-publish", action="store_true")
    parser.add_argument("--routes", nargs="+")
    parser.add_argument("--build-gold", action="store_true")
    parser.add_argument("--export-features", action="store_true")
    parser.add_argument("--silver-start", required=True)
    parser.add_argument("--from-day", default=None)
    parser.add_argument("--to-day", default=None)
    parser.add_argument("--fit-end-date", default=None)
    parser.add_argument("--train-end", default=None)
    parser.add_argument("--test-start", default=None)
    parser.add_argument("--validation-start", default=None)
    parser.add_argument("--validation-end", default=None)
    parser.add_argument("--forecast-every", type=float, default=FORECAST_SECONDS)
    parser.add_argument("--feature-routes", nargs="+")
    parser.add_argument("--all-routes", action="store_true")
    args = parser.parse_args()
    stages = (
        ("silver", "baseline", "features")
        if args.export_features
        else (("silver", "baseline") if args.build_gold else ("silver",))
    )
    return run_pipeline(cli_spec(args, stages), SparkAdapter(args))


def execute(spec, args):
    from pyspark import StorageLevel
    from pyspark.sql import SparkSession, functions as F
    from config import system_config as policy
    from modules.lakehouse.hdfs.spark_schema import spark_schema
    from modules.lakehouse.pipeline.schema import SILVER

    if min(args.partitions, args.max_session_events, args.max_batch_bytes) < 1:
        raise ValueError("execution limits must be positive")
    if not args.reference.startswith(HDFS + "/reference/history/"):
        raise ValueError("expected immutable full history reference on HDFS")

    started = time.monotonic()
    spark = (
        SparkSession.builder.appName("bus-eta-history-snapshot")
        .config("spark.sql.session.timeZone", "Asia/Ho_Chi_Minh")
        .config("spark.sql.sources.partitionColumnTypeInference.enabled", "false")
        .getOrCreate()
    )
    sc = spark.sparkContext
    sc.setLogLevel("WARN")
    spark.conf.set("spark.sql.shuffle.partitions", str(args.partitions))

    fs = spark._jvm.org.apache.hadoop.fs.FileSystem.get(spark._jsc.hadoopConfiguration())
    jpath = spark._jvm.org.apache.hadoop.fs.Path

    def read_bytes(path: str) -> bytes:
        return bytes(spark.read.format("binaryFile").load(path).first().content)

    def write_once(path: str, content: bytes) -> None:
        fs.mkdirs(jpath(path.rsplit("/", 1)[0]))
        temp = path + ".tmp-" + str(uuid4())
        stream = fs.create(jpath(temp), False)
        try:
            stream.write(bytearray(content))
        finally:
            stream.close()
        if fs.exists(jpath(path)) or not fs.rename(jpath(temp), jpath(path)):
            raise RuntimeError("publication collision; existing output retained")

    bc_reference = None
    normalized = None
    unique = None
    projected = None

    try:
        # ── STAGE 0: Load Immutable Reference & Received Bronze Ledger ─────────
        ref_raw = read_bytes(args.reference)
        if "/sha256=" + digest(ref_raw) + "/" not in args.reference:
            raise ValueError("reference content hash mismatch")
        reference = json.loads(ref_raw)

        # Bounded metadata collect: 1 small JSON manifest per Bronze batch (never raw pings).
        manifests = [
            json.loads(bytes(row.content))
            for row in spark.read.format("binaryFile")
            .load(HDFS + "/_received/hf_batch/*/manifest.json")
            .collect()
        ]
        if args.batch_id:
            requested = set(args.batch_id)
            manifests = [m for m in manifests if m["batch_id"] in requested]
            if {m["batch_id"] for m in manifests} != requested:
                raise ValueError("requested received batch missing")
        manifests.sort(key=lambda row: row["batch_id"])
        print(
            "HISTORY_INPUT="
            + json.dumps(dict(batches=len(manifests), bytes=sum(row["bytes"] for row in manifests))),
            flush=True,
        )
        if len({row["batch_id"] for row in manifests}) != len(manifests):
            raise ValueError("duplicate batch manifest")

        policy_values = {key: getattr(policy, key) for key in SILVER_POLICY_KEYS}
        source_files = [
            Path(__file__),
            ROOT / "modules/lakehouse/hdfs/history_execution.py",
            ROOT / "modules/lakehouse/hdfs/artifact_transport.py",
            ROOT / "modules/lakehouse/pipeline/silver.py",
            ROOT / "modules/lakehouse/hdfs/contract.py",
            ROOT / "modules/lakehouse/hdfs/hf_bronze.py",
            ROOT / "modules/ingestion/projection/projection_boundary.py",
            ROOT / "modules/ingestion/projection/route_matcher.py",
        ]
        code_hash = digest(
            encoded({str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in source_files})
        )
        identity = dict(
            schema_version="history-snapshot.v1",
            batches=[(m["batch_id"], m["content_sha256"]) for m in manifests],
            reference_sha256=digest(ref_raw),
            code_sha256=code_hash,
            policy=policy_values,
            logic_version=logic_version(),
            silver_routes=spec.routes,
            silver_start=spec.silver_start,
        )
        key = digest(encoded(identity))
        publication = PUBLICATIONS + "/" + key + ".json"
        if fs.exists(jpath(publication)):
            completed = json.loads(read_bytes(publication))
            if spark.read.parquet(completed["silver_path"]).count() != completed["accepted_bus_rows"]:
                raise ValueError("published snapshot output invalid")
            print("U3_RESULT=" + json.dumps(dict(completed, noop=True)), flush=True)
            return completed

        if not any(m["category"] == "bus" for m in manifests):
            raise ValueError("no received bus batches")

        attempt = HDFS + "/silver/history/_runs/snapshot=" + key + "/attempt=" + str(uuid4())
        max_batch_bytes, max_session_events = args.max_batch_bytes, args.max_session_events

        # ── STAGE 1: Broadcast Reference & Distributed Map (Read + Normalize) ──
        # Ship the static route/station/shape catalog once per executor instead of per-task closure.
        bc_reference = sc.broadcast(reference)
        normalized = (
            sc.parallelize(manifests, args.partitions)
            .mapPartitions(lambda rows: read_batches(rows, bc_reference.value, max_batch_bytes))
            .persist(StorageLevel.DISK_ONLY)
        )
        # Bounded O(1) collect: <=5 category counters aggregated via executor-side reduceByKey.
        counts = dict(normalized.map(lambda pair: (pair[0], 1)).reduceByKey(lambda a, b: a + b).collect())
        print("HISTORY_NORMALIZED=" + json.dumps(counts), flush=True)
        if counts.get("batch", 0) != len(manifests):
            raise ValueError("not every input batch was verified")

        # ── STAGE 2: Shuffle & ReduceByKey (Idempotent Event Deduplication) ────
        # Co-locate duplicate observations by canonical event_id and merge batch lineage.
        valid_bus = normalized.filter(lambda pair: pair[0] == "bus_event").map(lambda pair: pair[1])
        unique = (
            valid_bus.map(event_pair)
            .reduceByKey(merge_bus, args.partitions)
            .values()
            .persist(StorageLevel.DISK_ONLY)
        )

        # ── STAGE 3: Secondary Sort (Shuffle + External Sort Within Partitions) ─
        # Key = (route_id, vehicle_id, observed_ms, event_id); partition by (route_id, vehicle_id)
        # so every vehicle's pings arrive on one executor in strict causal timestamp order.
        ordered = unique.map(ordered_event).repartitionAndSortWithinPartitions(
            args.partitions, _vehicle_partition
        )

        # ── STAGE 4: Partitioned Stateful Projection (CyclicCompressedHMM) ─────
        projected = ordered.mapPartitions(
            lambda rows: project_vehicles(rows, bc_reference.value, max_session_events, spec)
        ).persist(StorageLevel.DISK_ONLY)

        # ── STAGE 5: Partitioned HDFS Writes & O(1) Distributed Reductions ─────
        bus_schema = spark_schema(SILVER + (("dt", "string", True),))
        silver_path = attempt + "/route_projected_telemetry"
        silver_df = spark.createDataFrame(projected.flatMap(lambda result: result["rows"]), bus_schema)
        # Keep a readable Parquet schema even when every event is rejected.
        if silver_df.limit(1).count():
            (
                silver_df.repartition(args.partitions, "route_code", "dt")
                .write.mode("errorifexists")
                .partitionBy("route_code", "dt")
                .parquet(silver_path)
            )
        else:
            silver_df.write.mode("errorifexists").parquet(silver_path)

        # Preserve full unique event lineage, including events later rejected by projection.
        lineage_schema = (
            "event_id string, route_id long, route_code string, vehicle_id long, "
            "observed_ms long, captured_ms long, lat double, lon double, "
            "batch_id string, raw_json string, batch_ids array<string>"
        )
        (
            spark.read.schema(lineage_schema)
            .json(unique.map(lambda row: encoded(row).decode()))
            .write.mode("errorifexists")
            .parquet(attempt + "/event_lineage")
        )

        rejected = (
            normalized.filter(lambda pair: pair[0] == "bus_reject")
            .map(lambda pair: pair[1])
            .union(projected.flatMap(lambda result: result["rejected"]))
        )
        rejected.map(lambda row: encoded(row).decode()).saveAsTextFile(attempt + "/rejects")

        diag_fields = (
            "route_id",
            "vehicle_id",
            "session_start_ms",
            "session_end_ms",
            "input_events",
            "executor_host",
            "worker_peak_rss_kib",
            "diagnostics",
        )
        projected.map(
            lambda row: encoded({k: row[k] for k in diag_fields}).decode()
        ).saveAsTextFile(attempt + "/projection_diagnostics")

        incident_rows, rejected_incidents = 0, 0
        if any(m["category"] == "incidents" for m in manifests):
            # Canonical content identity preserves successive captures and null values.
            incident_rejects = normalized.filter(
                lambda pair: pair[0] == "incidents_reject"
            ).map(lambda pair: encoded(pair[1]).decode())
            incident_rejects.saveAsTextFile(attempt + "/incident_rejects")
            rejected_incidents = incident_rejects.count()

            canonical_incidents = normalized.filter(
                lambda pair: pair[0] == "incidents_event"
            ).map(lambda pair: (pair[1]["raw_json"], {pair[1]["batch_id"]}))
            observations = canonical_incidents.reduceByKey(
                lambda a, b: a | b, args.partitions
            ).map(
                lambda pair: dict(
                    observation_id=digest(pair[0].encode()),
                    raw_json=pair[0],
                    batch_ids=sorted(pair[1]),
                )
            )
            incident_schema = "observation_id string, raw_json string, batch_ids array<string>"
            incident_frame = spark.createDataFrame(observations, incident_schema).withColumn(
                "dt",
                F.to_date(F.to_timestamp(F.get_json_object("raw_json", "$.timestamp"))).cast("string"),
            )
            inc_out = attempt + "/incident_observations"
            incident_frame.repartition("dt").write.mode("errorifexists").partitionBy("dt").parquet(inc_out)
            incident_rows = spark.read.parquet(inc_out).count()

        # Single Parquet scan yields both partition summary and exact accepted total.
        silver_partitions = [
            dict(route_code=row.route_code, dt=str(row.dt), rows=int(row["count"]))
            for row in spark.read.parquet(silver_path).groupBy("route_code", "dt").count().collect()
        ]
        accepted = sum(part["rows"] for part in silver_partitions)
        unique_count = unique.count()
        rejected_count = rejected.count()

        # Single O(1) distributed reduce across sessions (never collect per-session lists to driver).
        proj_stats = projected.map(_session_stats).fold(
            _EMPTY_PROJECTION_STATS, _merge_projection_stats
        )

        report = dict(
            identity,
            snapshot_id=key,
            silver_path=silver_path,
            snapshot_path=attempt,
            reference_path=args.reference,
            source_manifests=manifests,
            accepted_bus_rows=accepted,
            raw_bus_rows=counts.get("bus_event", 0) + counts.get("bus_reject", 0),
            unique_bus_events=unique_count,
            duplicate_bus_observations=counts.get("bus_event", 0) - unique_count,
            rejected_rows=rejected_count,
            incident_observations=incident_rows,
            rejected_incidents=rejected_incidents,
            published_at=datetime.now(timezone.utc).isoformat(),
        )
        report["bronze_only_traffic_batches"] = sum(m["category"] == "traffic" for m in manifests)
        if report["raw_bus_rows"] != accepted + report["rejected_rows"] + report["duplicate_bus_observations"]:
            raise ValueError("bus row accounting mismatch; snapshot not published")
        report["raw_incident_rows"] = counts.get("incidents_event", 0) + counts.get("incidents_reject", 0)
        report["duplicate_incident_observations"] = counts.get("incidents_event", 0) - incident_rows
        report["silver_partitions"] = silver_partitions
        report["execution"] = dict(
            partitions=args.partitions,
            max_session_events=max_session_events,
            max_batch_bytes=max_batch_bytes,
            vehicle_sessions=proj_stats["vehicle_sessions"],
            largest_session_events=proj_stats["largest_session_events"],
            peak_worker_rss_kib=proj_stats["peak_worker_rss_kib"],
            executor_hosts=sorted(proj_stats["executor_hosts"]),
            verified_batches=counts.get("batch", 0),
            verified_raw_bytes=sum(m["bytes"] for m in manifests),
            elapsed_seconds=round(time.monotonic() - started, 3),
        )
        report = stage_manifest("silver", spec, sorted(proj_stats["engines"]), build_id=key, **report)

        write_once(attempt + "/reference.json", ref_raw)
        write_once(attempt + "/snapshot.json", encoded(report))
        if args.fail_before_publish:
            print("U3_UNPUBLISHED=" + json.dumps(report), flush=True)
            raise RuntimeError("injected failure before publication")
        write_once(publication, encoded(report))
        print("U3_RESULT=" + json.dumps(report), flush=True)
        return report
    finally:
        for obj in (projected, unique, normalized, bc_reference):
            if obj is not None:
                try:
                    obj.unpersist()
                except Exception:
                    pass
        spark.stop()


if __name__ == "__main__":
    main()
