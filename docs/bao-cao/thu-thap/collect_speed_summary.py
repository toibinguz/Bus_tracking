"""Summarize the per-route Speed Layer coverage into one small artifact.

Reads `speed-coverage.csv` (written by `collect_realtime.py`) and records the
range, quartiles and the routes at each extreme, plus how many routes fell back
to BusMap only. This keeps the report's per-route range claims traceable instead
of recomputing them in prose.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"


def main():
    sc = pd.read_csv(OUT / "speed-coverage.csv")
    age = sc.ping_age_p50_s
    sp50 = sc.speed_p50_kmh
    spmean = sc.speed_mean_kmh
    summary = {
        "measured_at": "2026-11-29",
        "routes": int(len(sc)),
        "ping_age_p50_min_s": round(float(age.min()), 1),
        "ping_age_p50_p25_s": round(float(age.quantile(0.25)), 1),
        "ping_age_p50_p75_s": round(float(age.quantile(0.75)), 1),
        "ping_age_p50_max_s": round(float(age.max()), 1),
        "ping_age_p50_max_route": int(sc.loc[age.idxmax(), "route_id"]),
        "speed_p50_min_kmh": round(float(sp50.min()), 1),
        "speed_p50_p25_kmh": round(float(sp50.quantile(0.25)), 1),
        "speed_p50_p75_kmh": round(float(sp50.quantile(0.75)), 1),
        "speed_p50_max_kmh": round(float(sp50.max()), 1),
        "speed_p50_max_route": int(sc.loc[sp50.idxmax(), "route_id"]),
        "speed_mean_min_kmh": round(float(spmean.min()), 2),
        "speed_mean_max_kmh": round(float(spmean.max()), 2),
        "routes_without_timbus": int((sc.timbus_hits == 0).sum()),
        "source": "speed-coverage.csv (phiên warm 29/11)",
        "caveat": "vehicles_observed đếm xe đã quan sát, không phải tỷ lệ bao phủ trên đội xe đang hoạt động",
    }
    (OUT / "speed-coverage-summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()