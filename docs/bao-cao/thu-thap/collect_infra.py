"""Collect infrastructure evidence from local metadata sources.

- `data/metadata/daily_catalog_health.json` and `tomtom_quota_tracker.json`
  become one-row CSVs.
- TimBus anchors and fleet routes come from `timbus_hanoi.sqlite`.
- The HUST cluster config becomes a one-row JSON summary.

Read-only; no network, no repository history.
"""
import json
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"


def main():
    OUT.mkdir(exist_ok=True)

    health = json.loads((ROOT / "data/metadata/daily_catalog_health.json").read_text(encoding="utf8"))
    pd.DataFrame([health]).to_csv(OUT / "catalog-health.csv", index=False)

    quota = json.loads((ROOT / "data/metadata/tomtom_quota_tracker.json").read_text(encoding="utf8"))
    pd.DataFrame([quota]).to_csv(OUT / "tomtom-quota.csv", index=False)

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

    cfg = json.loads((ROOT / "data/metadata/hust_cluster_config.json").read_text(encoding="utf8"))
    (OUT / "cluster-summary.json").write_text(json.dumps(
        {k: cfg.get(k) for k in ("cluster_name", "description", "operating_hours", "total_vehicles",
                                 "last_catalog_refresh")} | {"routes": len(cfg.get("routes", [])),
                                                             "vehicles": len(cfg.get("vehicles", []))},
        indent=2, ensure_ascii=False), encoding="utf8")

    print(json.dumps(dict(catalog_health_rows=1, quota_rows=1, timbus_anchors=len(anchors),
                          timbus_routes=len(routes)), ensure_ascii=False))


if __name__ == "__main__":
    main()
