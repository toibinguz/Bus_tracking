"""Score the *full* test cohort (every horizon, not only hops 1/2/5/10).

Streams `split == test` from all 48 Gold feature files, predicts baseline and
model on every row, and writes only aggregates (no per-row detail is stored).

Produces `so-lieu/test-full-cohort-summary.json`:
  * overall metrics + crossing-balanced MAE (mean of per-crossing MAE),
  * the same metrics per horizon band 1 / 2-5 / 6-15 / 16+.

Run from any directory:
    python docs/bao-cao/thu-thap/collect_test_full_cohort.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from modules.eta.training.causal_eta_training import ResidualETA, BASE  # noqa: E402
from modules.eta.features.causal_eta import CATEGORICAL  # noqa: E402

OUT = ROOT / "docs/bao-cao/so-lieu"
FEATURES = ROOT / "data/lakehouse/gold/causal_features/features"
MODEL = ROOT / "data/models/causal_eta_v3"

IDENTITY = ["route", "direction_id", "vehicle", "journey", "target", "crossing_epoch"]
BANDS = [("1", 1, 1), ("2-5", 2, 5), ("6-15", 6, 15), ("16+", 16, np.inf)]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def band_of(hop: np.ndarray) -> np.ndarray:
    out = np.full(len(hop), "", dtype=object)
    for label, lo, hi in BANDS:
        out[(hop >= lo) & (hop <= hi)] = label
    return out


def new_acc():
    return {"base": [], "model": [], "hop": [], "true_sum": 0.0, "bias": {"baseline": 0.0, "model": 0.0}}


def add_chunk(acc_list, frame, base, pred, hop):
    err = np.column_stack([base - frame["eta_seconds"], pred - frame["eta_seconds"]])
    acc = new_acc()
    acc["base"] = np.abs(err[:, 0]).astype(np.float32)
    acc["model"] = np.abs(err[:, 1]).astype(np.float32)
    acc["hop"] = hop.astype(np.int32)
    acc["true_sum"] = float(frame["eta_seconds"].sum())
    acc["bias"]["baseline"] = float(err[:, 0].sum())
    acc["bias"]["model"] = float(err[:, 1].sum())
    acc_list.append(acc)


def metrics(acc_list):
    if not acc_list:
        return None
    base = np.concatenate([a["base"] for a in acc_list])
    model = np.concatenate([a["model"] for a in acc_list])
    true_sum = sum(a["true_sum"] for a in acc_list)
    out = {"n": int(len(base))}
    for name, arr in (("baseline", base), ("model", model)):
        signed = sum(a["bias"][name] for a in acc_list)
        out[f"{name}_mae_s"] = round(float(arr.mean()), 3)
        out[f"{name}_median_ae_s"] = round(float(np.median(arr)), 3)
        out[f"{name}_p90_ae_s"] = round(float(np.quantile(arr, 0.9)), 3)
        out[f"{name}_bias_s"] = round(signed / len(arr), 3)
        out[f"{name}_wape_pct"] = round(float(100 * arr.astype(np.float64).sum() / true_sum), 3)
        out[f"{name}_within60_pct"] = round(float(100 * (arr <= 60).mean()), 3)
    return out


def main():
    meta = json.loads((MODEL / "manifest.json").read_text())
    model_sha = digest(MODEL / "model.json")
    assert model_sha == meta["hashes"]["model"]
    runner = ResidualETA.load(MODEL)
    runner.model.set_params(n_jobs=5)

    paths = sorted(FEATURES.glob("*.parquet"))
    feats = list(runner.features)
    extra = [c for c in IDENTITY + ["eta_seconds", "n_stations_ahead", "as_of"] if c not in feats]
    columns = feats + extra

    overall_rows, band_rows = [], {label: [] for label, _, _ in BANDS}
    cross_parts, routes, as_of_min, as_of_max, hop_min, hop_max = [], set(), None, None, None, None

    for i, path in enumerate(paths, 1):
        dataset = ds.dataset(path)
        for batch in dataset.to_batches(
            columns=columns, filter=ds.field("split") == "test", batch_size=65536
        ):
            if not batch.num_rows:
                continue
            frame = batch.to_pandas()
            frame = frame[frame.eta_seconds > 0]
            if frame.empty:
                continue
            X = frame.loc[:, feats].astype(float)
            for col in CATEGORICAL:
                X[col] = pd.Categorical(X[col], categories=runner.domains[col])
            base = X[BASE].to_numpy()
            pred = np.maximum(5.0, runner._predict_raw(X) + base)
            hop = frame.n_stations_ahead.to_numpy()
            add_chunk(overall_rows, frame, base, pred, hop)
            labels = band_of(hop)
            for label, _, _ in BANDS:
                mask = labels == label
                if mask.any():
                    add_chunk(band_rows[label], frame[mask], base[mask], pred[mask], hop[mask])
            # per-crossing sum of absolute errors, merged later
            abs_err = pd.DataFrame({
                "baseline": np.abs(base - frame.eta_seconds.to_numpy()),
                "model": np.abs(pred - frame.eta_seconds.to_numpy()),
            })
            for col in IDENTITY:
                abs_err[col] = frame[col].to_numpy()
            cross_parts.append(abs_err.groupby(IDENTITY, observed=True)[["baseline", "model"]].sum()
                               .assign(n=abs_err.groupby(IDENTITY, observed=True).size()))
            routes.update(frame.route.unique().tolist())
            lo, hi = float(frame.as_of.min()), float(frame.as_of.max())
            as_of_min = lo if as_of_min is None else min(as_of_min, lo)
            as_of_max = hi if as_of_max is None else max(as_of_max, hi)
            hop_min = int(hop.min()) if hop_min is None else min(hop_min, int(hop.min()))
            hop_max = int(hop.max()) if hop_max is None else max(hop_max, int(hop.max()))
        print(f"[{i}/{len(paths)}] {path.name}", flush=True)

    overall = metrics(overall_rows)
    by_cross = pd.concat(cross_parts).groupby(level=list(range(len(IDENTITY))), observed=True).sum()
    by_cross["baseline"] /= by_cross["n"]
    by_cross["model"] /= by_cross["n"]
    overall["crossings"] = int(len(by_cross))
    for name in ("baseline", "model"):
        overall[f"{name}_crossing_balanced_mae_s"] = round(float(by_cross[name].mean()), 3)

    by_horizon = []
    for label, lo, hi in BANDS:
        row = metrics(band_rows[label])
        if row:
            row["band"] = label
            row["hop_min"] = int(lo)
            row["hop_max"] = None if np.isinf(hi) else int(hi)
            by_horizon.append(row)

    summary = {
        "source": "data/lakehouse/gold/causal_features/features/*.parquet, split=test, all horizons",
        "files": len(paths),
        "model": "data/models/causal_eta_v3",
        "model_sha256": model_sha,
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": int(overall["n"]),
        "routes": len(routes),
        "day_span": [
            str(pd.to_datetime(as_of_min, unit="s", utc=True).tz_convert("Asia/Ho_Chi_Minh").date()),
            str(pd.to_datetime(as_of_max, unit="s", utc=True).tz_convert("Asia/Ho_Chi_Minh").date()),
        ],
        "hop_range": [hop_min, hop_max],
        "overall": overall,
        "by_horizon": by_horizon,
    }
    (OUT / "test-full-cohort-summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(json.dumps({k: summary[k] for k in ("rows", "routes", "day_span", "hop_range", "overall")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()