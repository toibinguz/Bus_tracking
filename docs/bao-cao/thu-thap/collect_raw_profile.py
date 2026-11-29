"""Profile one full day of raw JSONL (API -> batch stage) for the report.

Streams `data/raw/<day>/bus/*.jsonl` and `.../incidents/*.jsonl` once (no network)
and writes: per-hour record counts, unique vehicle/plate/route counts, field
missing rates, device->crawl latency distribution, quality-status census and a
duplicate (plate, device_update_time) count.
"""
import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
TZ = timezone(timedelta(hours=7))

BUS_FIELDS = ["vehicle_id", "plate", "route_id", "lat", "lon", "speed", "direction",
              "heading_deg", "current_station_id", "next_station_id",
              "device_update_time", "crawled_at", "quality_status"]


def percentile(values, q):
    values = sorted(values)
    if not values:
        return None
    idx = (len(values) - 1) * q
    lo, hi = int(idx), min(int(idx) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (idx - lo), 3)


def parse_epoch(text):
    if not text:
        return None
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def profile_bus(day_dir):
    hours = Counter()
    quality = Counter()
    missing = Counter()
    plates, routes, vehicles = set(), set(), set()
    latencies = []
    dup_keys = set()
    dup_count = 0
    total = 0
    for path in sorted((day_dir / "bus").glob("*.jsonl")):
        with path.open(encoding="utf8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                total += 1
                for field in BUS_FIELDS:
                    if rec.get(field) in (None, ""):
                        missing[field] += 1
                hour = parse_epoch(rec.get("device_update_time"))
                if hour is not None:
                    hours[datetime.fromtimestamp(hour, TZ).hour] += 1
                quality[rec.get("quality_status") or "MISSING"] += 1
                plates.add(rec.get("plate"))
                routes.add(rec.get("route_id"))
                vehicles.add(rec.get("vehicle_id"))
                dev, crawl = parse_epoch(rec.get("device_update_time")), parse_epoch(rec.get("crawled_at"))
                if dev is not None and crawl is not None:
                    latencies.append(crawl - dev)
                key = (rec.get("plate"), rec.get("device_update_time"))
                if key in dup_keys:
                    dup_count += 1
                else:
                    dup_keys.add(key)
    return dict(total=total, plates=len(plates - {None}), routes=len(routes - {None}),
                vehicles=len(vehicles - {None}), hours=dict(sorted(hours.items())),
                quality=dict(quality.most_common()),
                missing={f: missing[f] for f in BUS_FIELDS},
                latency_p50_s=percentile(latencies, 0.5), latency_p95_s=percentile(latencies, 0.95),
                latency_p99_s=percentile(latencies, 0.99), latency_max_s=round(max(latencies), 3) if latencies else None,
                duplicate_plate_time=dup_count)


def profile_incidents(day_dir):
    total = 0
    routes = set()
    for path in sorted((day_dir / "incidents").glob("*.jsonl")):
        with path.open(encoding="utf8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                total += 1
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("route_id") is not None:
                    routes.add(rec.get("route_id"))
    return dict(total=total, routes=len(routes))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default="2026-11-19")
    args = ap.parse_args()
    day_dir = ROOT / "data/raw" / args.day
    if not day_dir.exists():
        raise SystemExit(f"missing {day_dir}")

    bus = profile_bus(day_dir)
    inc = profile_incidents(day_dir)
    summary = dict(day=args.day, bus=bus, incidents=inc)

    rows = [dict(day=args.day, field=f, missing=n, missing_pct=round(100 * n / bus["total"], 4))
            for f, n in bus["missing"].items()]
    pd.DataFrame(rows).to_csv(OUT / "raw-field-missing.csv", index=False)
    pd.DataFrame([dict(day=args.day, hour=h, records=n) for h, n in bus["hours"].items()]).to_csv(
        OUT / "raw-hour-profile.csv", index=False)
    (OUT / "raw-profile-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(dict(day=args.day, bus_records=bus["total"], plates=bus["plates"],
                          routes=bus["routes"], vehicles=bus["vehicles"], dup=bus["duplicate_plate_time"],
                          latency_p50=bus["latency_p50_s"], incidents=inc["total"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
