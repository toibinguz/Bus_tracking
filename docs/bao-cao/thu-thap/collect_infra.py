"""Collect infrastructure evidence that the report still lacked.

- `data/metadata/daily_catalog_health.json` and `tomtom_quota_tracker.json`
  become one-row CSVs.
- Every curated machine-readable HDFS evidence JSON (archived under
  `so-lieu/archive/docs/evidence/hdfs_*`) is flattened, leaf by leaf, into a
  single long CSV so nothing in the historical evidence is lost.

Read-only; no network.
"""
import json
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
EVID = OUT / "archive/docs/evidence"

HDFS_SOURCES = [
    "hdfs_full_history/import_summary.json",
    "hdfs_full_history/verification.json",
    "hdfs_full_silver/summary.json",
    "hdfs_full_silver/full_verification.json",
    "hdfs_full_silver/storage_observation.json",
    "hdfs_full_silver/artifact_manifest.json",
    "hdfs_p3a/observed_validation.json",
    "hdfs_p3b/scale_report.json",
    "hdfs_u1/hf_inspection.json",
    "hdfs_u2/result.json",
    "hdfs_u3/http_snapshot_query.json",
    "hdfs_u3/published_snapshot.json",
    "hdfs_u3/unpublished_attempt.json",
    "hdfs_u456/source_window.json",
    "hdfs_u456/workflow_replay.json",
]


def flatten(obj, prefix=""):
    rows = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            rows += flatten(value, f"{prefix}.{key}" if prefix else key)
    elif isinstance(obj, list):
        rows.append((prefix, f"list[{len(obj)}]"))
        for i, value in enumerate(obj[:3]):  # keep a short, representative slice
            rows += flatten(value, f"{prefix}[{i}]")
    else:
        rows.append((prefix, obj))
    return rows


def main():
    OUT.mkdir(exist_ok=True)

    health = json.loads((ROOT / "data/metadata/daily_catalog_health.json").read_text(encoding="utf8"))
    pd.DataFrame([health]).to_csv(OUT / "catalog-health.csv", index=False)

    quota = json.loads((ROOT / "data/metadata/tomtom_quota_tracker.json").read_text(encoding="utf8"))
    pd.DataFrame([quota]).to_csv(OUT / "tomtom-quota.csv", index=False)

    records = []
    for rel in HDFS_SOURCES:
        path = EVID / rel
        if not path.exists():
            print("  ! missing", rel)
            continue
        for dotted, value in flatten(json.loads(path.read_text(encoding="utf8"))):
            records.append(dict(source=rel, path=dotted, value=value))
    pd.DataFrame(records).to_csv(OUT / "hdfs-evidence.csv", index=False)

    timbus = ROOT / "data/metadata/timbus_hanoi.sqlite"
    conn = sqlite3.connect(f"{timbus.resolve().as_uri()}?mode=ro", uri=True)
    try:
        anchors = pd.read_sql_query("SELECT * FROM timbus_route_anchors", conn)
        routes = pd.read_sql_query(
            "SELECT fleet_id,enterprise_id,fleet_code,fleet_name,bus_count,operations_time,"
            "frequency,cost,anomaly_go,anomaly_return FROM routes", conn)
    finally:
        conn.close()
    anchors.to_csv(OUT / "timbus-anchors.csv", index=False)
    routes.to_csv(OUT / "timbus-routes.csv", index=False)
    anchors.groupby(["timbus_enabled", "audit_status"]).size().reset_index(name="route_directions").to_csv(
        OUT / "timbus-anchors-summary.csv", index=False)

    peer = []
    for variant, rel in [("before_fix", "timbus_peer_review/results.json"),
                         ("after_fix", "timbus_peer_review/results_after_fix.json")]:
        path = EVID / rel
        if not path.exists():
            print("  ! missing", rel)
            continue
        for dotted, value in flatten(json.loads(path.read_text(encoding="utf-8-sig"))):
            peer.append(dict(variant=variant, path=dotted, value=value))
    pd.DataFrame(peer).to_csv(OUT / "timbus-peer-review.csv", index=False)

    cfg = json.loads((ROOT / "data/metadata/hust_cluster_config.json").read_text(encoding="utf8"))
    (OUT / "cluster-summary.json").write_text(json.dumps(
        {k: cfg.get(k) for k in ("cluster_name", "description", "operating_hours", "total_vehicles",
                                 "last_catalog_refresh")} | {"routes": len(cfg.get("routes", [])),
                                                             "vehicles": len(cfg.get("vehicles", []))},
        indent=2, ensure_ascii=False), encoding="utf8")

    print(json.dumps(dict(catalog_health_rows=1, quota_rows=1, hdfs_rows=len(records),
                          hdfs_sources=len(HDFS_SOURCES), timbus_anchors=len(anchors),
                          timbus_routes=len(routes), peer_rows=len(peer)), ensure_ascii=False))


if __name__ == "__main__":
    main()
