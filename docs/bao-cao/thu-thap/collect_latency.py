"""Measure the real serving latency of `get_station_eta` over many calls.

Fills the report gap left by the earlier 3-call sample: writes a per-call CSV and
a p50/p95/p99 summary so the ETA endpoint latency can be stated as a distribution.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
sys.path.insert(0, str(ROOT))

ROUTES = ["32", "17", "27", "19"]
FRACTIONS = [0.2, 0.4, 0.6, 0.8]
ROUNDS = 3


def percentile(values, q):
    values = sorted(values)
    idx = (len(values) - 1) * q
    lo, hi = int(idx), min(int(idx) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (idx - lo), 4)


def main():
    from modules.eta.serving.serving_service import BusMapServingService
    service = BusMapServingService(load_model=True)

    targets = []
    for route in ROUTES:
        for direction in (0, 1):
            stations = service.get_route_stations(route, direction)
            if not stations:
                continue
            orders = [s.station_order for s in stations.stations]
            for f in FRACTIONS:
                targets.append((route, direction, orders[min(len(orders) - 1, int(round(f * (len(orders) - 1))))]))

    rows = []
    for rnd in range(ROUNDS):
        for route, direction, order in targets:
            t0 = time.perf_counter()
            try:
                resp = service.get_station_eta(route, direction, order)
                lat = time.perf_counter() - t0
                rows.append(dict(round=rnd, route=route, direction=direction, station_order=order,
                                 latency_sec=round(lat, 4), approaching_count=resp.approaching_count,
                                 upstream_status=resp.upstream_status, ok=True))
            except Exception as exc:
                rows.append(dict(round=rnd, route=route, direction=direction, station_order=order,
                                 latency_sec=round(time.perf_counter() - t0, 4), approaching_count=None,
                                 upstream_status=None, ok=False))

    df = pd.DataFrame(rows)
    df.to_csv(OUT / "online-latency.csv", index=False)
    lat = df[df.ok].latency_sec.tolist()
    summary = dict(
        calls=len(df), ok_calls=len(lat),
        p50_sec=percentile(lat, 0.5), p90_sec=percentile(lat, 0.9),
        p95_sec=percentile(lat, 0.95), p99_sec=percentile(lat, 0.99),
        mean_sec=round(sum(lat) / len(lat), 4), max_sec=round(max(lat), 4),
        by_route={r: dict(calls=int(len(g)), p50_sec=percentile(g.latency_sec.tolist(), 0.5))
                  for r, g in df[df.ok].groupby("route")},
    )
    (OUT / "online-latency-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps({k: summary[k] for k in ("calls", "ok_calls", "p50_sec", "p95_sec", "p99_sec", "max_sec")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
