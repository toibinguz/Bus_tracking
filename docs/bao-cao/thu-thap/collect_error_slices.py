"""Slice the served test error by route/direction, hour, distance and label bracket.

Reads the per-prediction detail already written by `collect_test.py`
(`data/evaluation/report_v3_exact_hops/`), so no model re-scoring or network is
needed. Produces report-ready CSVs + a summary JSON.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
DETAIL = ROOT / "data/evaluation/report_v3_exact_hops"

COLS = ["eta_seconds", "baseline", "model", "route", "direction_id",
        "n_stations_ahead", "remaining_distance_m", "bracket_before", "bracket_after", "as_of",
        "vehicle", "journey", "target", "crossing_epoch"]

DIST_BINS = [0, 200, 500, 1000, 2000, 5000, np.inf]
DIST_LABELS = ["<200", "200-500", "500-1k", "1k-2k", "2k-5k", ">5k"]
BRACKET_BINS = [0, 30, 60, 90, 120, np.inf]
BRACKET_LABELS = ["<=30", "30-60", "60-90", "90-120", ">120"]


def metrics(group, true_col="eta_seconds"):
    true = group[true_col].to_numpy()
    out = {"n": len(group)}
    for method in ("baseline", "model"):
        err = group[method].to_numpy() - true
        out[f"{method}_mae_s"] = round(float(np.abs(err).mean()), 3)
        out[f"{method}_median_ae_s"] = round(float(np.median(np.abs(err))), 3)
        out[f"{method}_p90_ae_s"] = round(float(np.quantile(np.abs(err), 0.9)), 3)
        out[f"{method}_bias_s"] = round(float(err.mean()), 3)
        out[f"{method}_wape_pct"] = round(float(100 * np.abs(err).sum() / true.sum()), 3)
        out[f"{method}_within60_pct"] = round(float(100 * (np.abs(err) <= 60).mean()), 3)
    return out


def main():
    files = sorted(DETAIL.glob("*.parquet"))
    table = ds.dataset([str(p) for p in files]).to_table(columns=COLS).to_pandas()
    table = table[table.eta_seconds > 0].copy()
    table["hour"] = pd.to_datetime(table.as_of, unit="s", utc=True).dt.tz_convert("Asia/Ho_Chi_Minh").dt.hour
    table["bracket_s"] = table.bracket_after - table.bracket_before
    table["dist_bin"] = pd.cut(table.remaining_distance_m, DIST_BINS, labels=DIST_LABELS)
    table["bracket_bin"] = pd.cut(table.bracket_s, BRACKET_BINS, labels=BRACKET_LABELS)

    def by(keys, name, dropna=True):
        keys = [keys] if isinstance(keys, str) else keys
        rows = []
        for key, grp in table.groupby(keys, observed=True, dropna=dropna):
            key = key if isinstance(key, tuple) else (key,)
            row = dict(zip(keys, key))
            row.update(metrics(grp))
            rows.append(row)
        rows = pd.DataFrame(rows)
        rows.to_csv(OUT / name, index=False)
        return len(rows)

    n_route = by(["route", "direction_id"], "test-error-by-route.csv", dropna=False)
    n_hop = by("n_stations_ahead", "test-error-by-hop.csv")
    n_hour = by("hour", "test-error-by-hour.csv")
    n_dist = by("dist_bin", "test-error-by-distance.csv", dropna=False)
    n_bracket = by("bracket_bin", "test-error-by-bracket.csv", dropna=False)

    overall = metrics(table)
    cross_keys = ["route", "direction_id", "vehicle", "journey", "target", "crossing_epoch"]
    cross_abs = pd.DataFrame({c: table[c] for c in cross_keys})
    cross_abs["baseline"] = (table.baseline - table.eta_seconds).abs()
    cross_abs["model"] = (table.model - table.eta_seconds).abs()
    by_cross = cross_abs.groupby(cross_keys, observed=True)[["baseline", "model"]].mean()
    overall["crossings"] = int(len(by_cross))
    for method in ("baseline", "model"):
        overall[f"{method}_crossing_balanced_mae_s"] = round(float(by_cross[method].mean()), 3)

    summary = dict(
        rows=int(len(table)),
        routes=int(table.route.nunique()),
        day_span=[str(pd.to_datetime(table.as_of.min(), unit="s", utc=True).tz_convert("Asia/Ho_Chi_Minh").date()),
                  str(pd.to_datetime(table.as_of.max(), unit="s", utc=True).tz_convert("Asia/Ho_Chi_Minh").date())],
        overall=overall,
        route_direction_slices=n_route, hop_slices=n_hop, hour_slices=n_hour,
        distance_slices=n_dist, bracket_slices=n_bracket,
    )
    (OUT / "test-error-slices-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps({k: summary[k] for k in ("rows", "routes", "day_span", "overall")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
