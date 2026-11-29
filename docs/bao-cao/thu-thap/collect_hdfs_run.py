"""Run the bounded real-GPS HDFS/Silver Spark job and record its snapshot.

Scope: every bus + incident batch of **2026-11-19** (197 batches, HF revision
`9f6e4d52...`) imported into the HDFS Bronze ledger, then Silver recomputed by
Spark on the cluster. This is the *fresh* (29/11/2026) full-cluster run; it does
**not** reuse any pre-29/11 HDFS measurement.

Steps (all reproduced here):
1. Export the immutable canonical reference from `data/serving_bus_system.db`
   and upload it to HDFS (idempotent, content-addressed).
2. Submit the Spark Silver job inside `spark-master` for the 197 batch IDs in
   `data/staging/hf_full_history/batch_ids_20261119.json`.

Outputs: `hdfs-run-20261129.json` (curated summary) and `hdfs-run-20261129.log`
(raw driver stdout). Requires the Docker HDFS+Spark cluster to be up.
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
PLAN = ROOT / "data/staging/hf_full_history/batch_ids_20261119.json"
REFERENCE_LOCAL = ROOT / "data/staging/hf_full_history/reference.json"
COMPOSE = ROOT / "docker-compose.hdfs.yml"
EXECUTOR_CORES = 2
EXECUTOR_MEMORY_MIB = 512
MAX_CORES = 4
PARTITIONS = 8


def export_reference():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/export_hdfs_history_reference.py"),
         str(ROOT / "data/serving_bus_system.db"), str(REFERENCE_LOCAL)],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True)
    return proc.stdout.strip().splitlines()[-1].strip()


def run_silver(reference_uri, batch_ids):
    inner = " ".join([
        "cd /workspace && PYTHONPATH=/workspace /opt/spark/bin/spark-submit",
        "--master spark://spark-master:7077",
        "--conf spark.executorEnv.PYTHONPATH=/workspace",
        "--conf spark.driver.memory=512m",
        "--conf spark.executor.memory=%dm" % EXECUTOR_MEMORY_MIB,
        "--conf spark.executor.cores=%d" % EXECUTOR_CORES,
        "--conf spark.cores.max=%d" % MAX_CORES,
        "/workspace/scripts/hdfs_build_history_snapshot.py",
        f"--reference {reference_uri}",
        "--batch-id " + " ".join(batch_ids),
        "--partitions %d" % PARTITIONS,
    ])
    proc = subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE), "exec", "-T", "spark-master", "bash", "-lc", inner],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    return inner, proc.stdout + proc.stderr


def parse_log(text):
    found = {}
    for line in text.splitlines():
        for tag in ("HISTORY_INPUT", "HISTORY_NORMALIZED", "U3_RESULT", "HISTORY_COMPLETE"):
            prefix = tag + "="
            if line.startswith(prefix):
                found[tag] = json.loads(line[len(prefix):])
    return found


def main():
    OUT.mkdir(exist_ok=True)
    plan = json.loads(PLAN.read_text(encoding="utf-8-sig"))
    batch_ids = plan["batch_ids"]
    reference_uri = export_reference()
    inner, log = run_silver(reference_uri, batch_ids)
    (OUT / "hdfs-run-20261129.log").write_text(log, encoding="utf-8")
    parsed = parse_log(log)
    if "U3_RESULT" not in parsed:
        raise SystemExit("U3_RESULT not found; see hdfs-run-20261129.log")
    r = parsed["U3_RESULT"]
    n = parsed.get("HISTORY_NORMALIZED", {})
    exec_ = r["execution"]
    # A re-run against an already-published snapshot prints U3_RESULT(noop) and
    # skips the normalize stage, so HISTORY_NORMALIZED may be absent. Recover the
    # per-category reject counts from the report's own accounting.
    bus_reject = n.get("bus_reject", r["raw_bus_rows"] - r["unique_bus_events"] - r["duplicate_bus_observations"])
    incident_reject = n.get("incidents_reject", r["raw_incident_rows"] - r["incident_observations"])
    # `published_at` is when the snapshot was actually built. `verified_at` is this
    # collection. On the noop branch the executor settings below are only what *this*
    # invocation requested, not what the original build used, so they stay separate.
    summary = {
        "measured_at": r["published_at"][:10],
        "snapshot_built_at_utc": r["published_at"],
        "verified_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reused_publication": bool(r.get("noop")),
        "scope": "raw_data/2026-11-19 (bus + incidents)",
        "dataset": plan["dataset"],
        "revision": plan["revision"],
        "reference_uri": reference_uri,
        "snapshot_id": r["snapshot_id"],
        "command": 'docker compose -f docker-compose.hdfs.yml exec -T spark-master bash -lc "' + inner + '"',
        "input_batches": len(batch_ids),
        "input_bytes": sum(m["bytes"] for m in r["source_manifests"]),
        "bus_batches": sum(m["category"] == "bus" for m in r["source_manifests"]),
        "incident_batches": sum(m["category"] == "incidents" for m in r["source_manifests"]),
        "raw_bus_rows": r["raw_bus_rows"],
        "rejected_at_input": bus_reject,
        "duplicate_bus_observations": r["duplicate_bus_observations"],
        "unique_bus_events": r["unique_bus_events"],
        "rejected_during_processing": r["rejected_rows"] - bus_reject,
        "rejected_bus_rows": r["rejected_rows"],
        "accepted_bus_rows": r["accepted_bus_rows"],
        "raw_incident_rows": r["raw_incident_rows"],
        "incident_observations": r["incident_observations"],
        "duplicate_incident_observations": r["duplicate_incident_observations"],
        "rejected_incidents": r["rejected_incidents"],
        "incidents_reject_input": incident_reject,
        "vehicle_sessions": exec_["vehicle_sessions"],
        "largest_session_events": exec_["largest_session_events"],
        "peak_worker_rss_kib": exec_["peak_worker_rss_kib"],
        "executor_hosts": exec_["executor_hosts"],
        "executor_host_count": len(exec_["executor_hosts"]),
        "spark_partitions": exec_["partitions"],
        "requested_config": {
            "driver_memory_mib": 512,
            "executor_cores": EXECUTOR_CORES,
            "executor_memory_mib": EXECUTOR_MEMORY_MIB,
            "max_cores": MAX_CORES,
            "partitions": PARTITIONS,
        },
        "verified_batches": exec_["verified_batches"],
        "verified_raw_bytes": exec_["verified_raw_bytes"],
        "elapsed_seconds": exec_["elapsed_seconds"],
        "silver_routes": r["silver_routes"],
        "engines": r["engines"],
    }
    (OUT / "hdfs-run-20261129.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in (
        "input_batches", "input_bytes", "raw_bus_rows", "accepted_bus_rows",
        "duplicate_bus_observations", "rejected_bus_rows", "incident_observations",
        "vehicle_sessions", "executor_host_count", "spark_partitions", "elapsed_seconds")},
        ensure_ascii=False))


if __name__ == "__main__":
    main()
