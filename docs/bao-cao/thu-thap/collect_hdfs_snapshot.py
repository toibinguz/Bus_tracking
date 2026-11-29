"""Pull the cluster-wide HDFS→Silver run into a report-ready, dated summary.

The original evidence lives in `so-lieu/archive/docs/evidence/hdfs_full_silver/`
(a historical snapshot, not citable as a current number). This script copies only
the fields the report cites, together with their provenance, into a standalone
artifact so the claim registry can carry it with an explicit date and scope.

Run from any directory:
    python docs/bao-cao/thu-thap/collect_hdfs_snapshot.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SO = ROOT / "docs/bao-cao/so-lieu"
SRC = SO / "archive/docs/evidence/hdfs_full_silver/summary.json"

FIELDS = {
    "raw_bus_rows": "raw_bus_rows",
    "accepted_bus_rows": "accepted_bus_rows",
    "unique_bus_events": "unique_bus_events",
    "duplicate_bus_observations": "duplicate_bus_observations",
    "rejected_rows": "rejected_rows",
    "raw_incident_rows": "raw_incident_rows",
}


def main():
    raw = json.loads(SRC.read_text(encoding="utf8"))
    execution = raw["execution"]
    payload = {
        "source_snapshot": "archive/docs/evidence/hdfs_full_silver/summary.json",
        "snapshot_id": raw["snapshot_id"][:12],
        "published_at": raw["published_at"][:19],
        "date_from": raw["date_from"],
        "date_to": raw["date_to"],
        "routes": raw["routes"],
        "batches": raw["batch_count"],
        "verified_raw_bytes": execution["verified_raw_bytes"],
        "elapsed_seconds": round(execution["elapsed_seconds"], 3),
        "executor_hosts": len(execution["executor_hosts"]),
        "spark_partitions": execution["partitions"],
        "vehicle_sessions": execution["vehicle_sessions"],
        "largest_session_events": execution["largest_session_events"],
    }
    for key, src in FIELDS.items():
        payload[key] = raw[src]
    (SO / "hdfs-snapshot-summary.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(json.dumps(payload, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()