"""Summarize the served ETA baseline (`agg_segment_travel_times`) for the report.

Derives implied segment speed from length and p50 travel time, and writes a
quality-tier census, an hour-of-day profile, a per-route census and the slowest
segments. Read-only; no network.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
DB = ROOT / "data/serving_bus_system.db"


def main():
    import sqlite3
    conn = sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True)
    try:
        df = pd.read_sql_query(
            "SELECT route_code,direction,from_station_order,to_station_order,from_station_name,"
            "to_station_name,segment_length_m,day_type,hour_slot,sample_count,quality_tier,"
            "tt_p10_sec,tt_p50_sec,tt_p90_sec,tt_mean_sec FROM agg_segment_travel_times", conn)
    finally:
        conn.close()

    df = df[df.tt_p50_sec > 0].copy()
    df["speed_kmh"] = df.segment_length_m / df.tt_p50_sec * 3.6

    q = df.groupby("quality_tier").agg(
        cells=("route_code", "size"), mean_samples=("sample_count", "mean"),
        mean_p50_sec=("tt_p50_sec", "mean"), mean_speed_kmh=("speed_kmh", "mean")).reset_index()
    q.to_csv(OUT / "baseline-quality.csv", index=False)

    prof = df.groupby(["day_type", "hour_slot"]).agg(
        cells=("route_code", "size"), mean_p50_sec=("tt_p50_sec", "mean"),
        p50_speed_kmh=("speed_kmh", "median"), mean_samples=("sample_count", "mean")).reset_index()
    prof.to_csv(OUT / "baseline-profile.csv", index=False)

    rs = df.groupby("route_code").agg(
        cells=("direction", "size"), directions=("direction", "nunique"),
        segments=("from_station_order", "nunique"),
        mean_p50_sec=("tt_p50_sec", "mean"), p50_speed_kmh=("speed_kmh", "median")).reset_index()
    rs.to_csv(OUT / "baseline-route-stats.csv", index=False)

    df.nlargest(30, "tt_p50_sec")[
        ["route_code", "direction", "from_station_order", "to_station_order", "from_station_name",
         "to_station_name", "segment_length_m", "day_type", "hour_slot", "tt_p50_sec", "speed_kmh"]
    ].to_csv(OUT / "baseline-slowest.csv", index=False)

    summary = dict(
        queried_at=datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        db_built_at="2026-11-27",
        cells=len(df), routes=int(df.route_code.nunique()),
        day_types=sorted(df.day_type.unique().tolist()),
        hour_slots=[int(df.hour_slot.min()), int(df.hour_slot.max())],
        quality_tiers={int(r.quality_tier): int(r.cells) for r in q.itertuples()},
        overall_p50_speed_kmh=round(float(df.speed_kmh.median()), 2),
        overall_mean_speed_kmh=round(float(df.speed_kmh.mean()), 2),
        overall_mean_p50_sec=round(float(df.tt_p50_sec.mean()), 2),
        overall_median_p50_sec=round(float(df.tt_p50_sec.median()), 2),
        manifest_dates="fit<=2026-11-12, train<=2026-11-12, test 2026-11-13",
    )
    (OUT / "baseline-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
