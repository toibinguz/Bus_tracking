"""Compare the two saved ETA model versions (v1 and v3) from their manifests.

Produces a long-format metrics CSV, a provenance CSV and a horizon breakdown so
the report can state both the version delta and what changed between runs. No
model re-scoring; no network.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
MODELS = [("causal_eta_v1", "v1"), ("causal_eta_v3", "v3")]


def main():
    metrics, prov, horizon = [], [], []
    for path_name, version in MODELS:
        m = json.loads((ROOT / f"data/models/{path_name}/manifest.json").read_text(encoding="utf-8"))
        ov = m["evaluation"]["overall"]
        for method in ("baseline", "model"):
            d = ov[method]
            metrics.append(dict(version=version, method=method,
                                rows=d.get("rows"), mae_s=round(d.get("mae"), 3),
                                median_ae_s=round(d.get("median_ae"), 3), p90_ae_s=round(d.get("p90_ae"), 3),
                                bias_s=round(d.get("bias"), 3), crossings=d.get("crossings"),
                                crossing_balanced_mae_s=round(d.get("crossing_balanced_mae"), 3)))
        p = m.get("provenance", {})
        prov.append(dict(version=version, schema=m.get("schema"), best_iteration=m.get("best_iteration"),
                         trained_rounds=m.get("trained_rounds"), input_mode=p.get("input_mode"),
                         from_day=p.get("from_day"), to_day=p.get("to_day"),
                         baseline_fit_end_date=p.get("baseline_fit_end_date"), test_start=p.get("test_start"),
                         no_valid=p.get("no_valid"), forecast_every_s=p.get("forecast_every"),
                         routes=len(p.get("routes", [])), model_bytes=(ROOT / f"data/models/{path_name}/model.json").stat().st_size))
        for hk, hv in m["evaluation"].get("by_horizon", {}).items():
            for method in ("baseline", "model"):
                if method in hv:
                    horizon.append(dict(version=version, horizon=hk, method=method,
                                        n=hv[method].get("n", hv[method].get("rows")),
                                        mae_s=round(hv[method].get("mae"), 3),
                                        median_ae_s=round(hv[method].get("median_ae"), 3),
                                        p90_ae_s=round(hv[method].get("p90_ae"), 3)))

    pd.DataFrame(metrics).to_csv(OUT / "model-versions.csv", index=False)
    pd.DataFrame(prov).to_csv(OUT / "model-versions-provenance.csv", index=False)
    if horizon:
        pd.DataFrame(horizon).to_csv(OUT / "model-versions-by-horizon.csv", index=False)
    print(pd.DataFrame(metrics).to_string(index=False))


if __name__ == "__main__":
    main()
