"""Derive the live ETA sample funnel and the crossing-balanced error.

Reads the recorded live session (`progress.json`, `live-summary.json`,
`live-eval.csv`, `live-arrivals.csv`) and writes `live-funnel.json`. Offline; no
network. It makes explicit which forecasts back each reported MAE, and reports
a crossing-balanced MAE (each station crossing weighted equally) on the same
`actual >= 30 s` subset used for the headline number.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
SESSION = OUT / "live/session_20261129"
KEY = ["route", "direction", "station_order", "vehicle", "plate"]


def main():
    progress = json.loads((SESSION / "progress.json").read_text(encoding="utf-8"))
    summary = json.loads((SESSION / "live-summary.json").read_text(encoding="utf-8"))
    evals = pd.read_csv(SESSION / "live-eval.csv")
    evals["abs_err"] = (evals.predicted_sec - evals.actual_sec).abs()
    ge30 = evals[evals.actual_sec >= 30]
    per_crossing = ge30.groupby(KEY).abs_err.mean()
    funnel = {
        "session": summary["session"],
        "measured_at": "2026-11-29",
        "responses": int(progress["responses"]),
        "vehicle_predictions": int(progress["predictions"]),
        "forecasts_labelled_positive": int(len(evals)),
        "forecasts_actual_ge30": int(len(ge30)),
        "arrival_events": int(summary["arrival_events"]),
        "crossings_with_predictions": int(per_crossing.size),
        "per_forecast_mae_ge30_s": round(float(ge30.abs_err.mean()), 3),
        "crossing_balanced_mae_ge30_s": round(float(per_crossing.mean()), 3),
        "abs_error_gt_600": int((evals.abs_err > 600).sum()),
        "figure_clip_sec": 600,
        "formula": "per-forecast |pred-actual|; crossing-balanced = mean over crossings of mean |pred-actual|",
        "caveat": "same actual>=30s subset; forecasts on one vehicle/station are correlated; "
                  "the two MAE figures answer different questions",
    }
    (OUT / "live-funnel.json").write_text(
        json.dumps(funnel, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(funnel, ensure_ascii=False))


if __name__ == "__main__":
    main()