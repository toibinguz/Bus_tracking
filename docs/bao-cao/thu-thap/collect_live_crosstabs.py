"""Cross-tabs of the live session that the report needs but the summary lacks.

Reads `live/session_20261129/{live-eval.csv,live-arrivals.csv,live-summary.json}`
and writes `live/session_20261129/live-eval-crosstabs.json` with:

  * by_prediction_source : n / MAE / median hops / median actual (so the
    cold-start group's different difficulty is visible, not guessed);
  * by_hop_all_positive and by_hop_ge30 : the same hop table under both filters
    (the report's hop figure uses every actual > 0, the headline MAE uses >= 30 s);
  * arrivals : how the crossing instants were obtained (directly observed vs
    extrapolated from the distance trend);
  * convergence : the exact (route, station, vehicle) drawn by Hình 17 plus the
    distance still remaining at its last observation.

Run from any directory:
    python docs/bao-cao/thu-thap/collect_live_crosstabs.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
SESSION = OUT / "live/session_20261129"
HOPS = [1, 2, 3, 5, 10]


def hop_table(frame):
    out = {}
    for hop in HOPS:
        grp = frame[frame.hops == hop]
        if grp.empty:
            continue
        out[f"hop_{hop}"] = {
            "n": int(len(grp)),
            "mae_s": round(float(grp.abs_error_s.mean()), 2),
            "median_abs_error_s": round(float(grp.abs_error_s.median()), 2),
        }
    return out


def main():
    summary = json.loads((SESSION / "live-summary.json").read_text(encoding="utf8"))
    ev = pd.read_csv(SESSION / "live-eval.csv")
    ev["abs_error_s"] = (ev.predicted_sec - ev.actual_sec).abs()
    ge30 = ev[ev.actual_sec >= 30]

    by_source = {}
    for source, grp in ge30.groupby("prediction_source"):
        by_source[source] = {
            "n": int(len(grp)),
            "mae_s": round(float(grp.abs_error_s.mean()), 2),
            "median_hops": float(grp.hops.median()),
            "median_actual_s": round(float(grp.actual_sec.median()), 2),
        }
    reasons = {}
    for reason, grp in ge30[ge30.prediction_source == "baseline_fallback"].groupby("fallback_reason"):
        reasons[str(reason)] = int(len(grp))

    arr = pd.read_csv(SESSION / "live-arrivals.csv")
    conf = {str(k): int(v) for k, v in arr.confidence.value_counts().items()}

    pick = ev.groupby(["route", "station_order", "plate"]).size().sort_values(ascending=False)
    route, station, plate = pick.index[0]
    group = ev[(ev.route == route) & (ev.station_order == station) & (ev.plate == plate)]
    cross = arr[(arr.route == route) & (arr.station_order == station) & (arr.plate == plate)]

    payload = {
        "session": summary["session"],
        "scope_ge30": "mọi số trong khối này lọc ETA thực >= 30 s trừ khi ghi rõ",
        "by_prediction_source": by_source,
        "fallback_reason_counts": reasons,
        "by_hop_all_positive": hop_table(ev),
        "by_hop_ge30": hop_table(ge30),
        "arrivals": {
            "total": int(len(arr)),
            "observed_zero": int((arr.method == "observed_zero").sum()),
            "fit": int((arr.method == "fit").sum()),
            "last_dist_p50_m": round(float(arr.last_dist_m.median()), 1),
            "last_dist_p90_m": round(float(arr.last_dist_m.quantile(0.9)), 1),
            "last_dist_max_m": round(float(arr.last_dist_m.max()), 1),
            "by_confidence": conf,
        },
        "convergence": {
            "route": int(route),
            "station_order": int(station),
            "plate": str(plate),
            "n_predictions": int(len(group)),
            "last_observation_dist_m": round(float(group.distance_m.min()), 1),
            "cross_method": str(cross.method.iloc[0]) if len(cross) else None,
            "cross_confidence": str(cross.confidence.iloc[0]) if len(cross) else None,
        },
    }
    (SESSION / "live-eval-crosstabs.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(json.dumps(payload, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()