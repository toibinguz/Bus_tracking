"""Score the four exact horizons on current test Parquet; run from any directory."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from modules.eta.training.causal_eta_training import ResidualETA, BASE
from modules.eta.features.causal_eta import CATEGORICAL

OUT = ROOT / "docs/bao-cao/so-lieu"
DETAIL = ROOT / "data/evaluation/report_v3_exact_hops"
HOPS = [1, 2, 5, 10]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    OUT.mkdir(exist_ok=True)
    DETAIL.mkdir(parents=True, exist_ok=True)
    model_dir = ROOT / "data/models/causal_eta_v3"
    meta = json.loads((model_dir / "manifest.json").read_text())
    assert digest(model_dir / "model.json") == meta["hashes"]["model"]
    expected = {key.replace("\\", "/").split("/")[-1]: val for key, val in meta["feature_files"].items()}
    runner = ResidualETA.load(model_dir)
    runner.model.set_params(n_jobs=5)
    paths = sorted((ROOT / "data/lakehouse/gold/causal_features/features").glob("*.parquet"))
    assert {p.name for p in paths} == set(expected)
    identity = ["route","vehicle","journey","target","as_of","crossing_epoch","eta_seconds","bracket_before","bracket_after"]
    hashes = []
    for p in paths:
        sha = digest(p)
        hashes.append(dict(file=p.name, sha256=sha, training_sha256=expected[p.name], identical=sha==expected[p.name]))
        dataset = ds.dataset(p)
        mask = (ds.field("split") == "test") & ds.field("n_stations_ahead").isin(HOPS)
        chunks = []
        for batch in dataset.to_batches(columns=list(runner.features)+identity,filter=mask,batch_size=65536):
            if not batch.num_rows:
                continue
            frame = batch.to_pandas()
            X = frame.loc[:,list(runner.features)].astype(float)
            for col in CATEGORICAL:
                X[col] = pd.Categorical(X[col], categories=runner.domains[col])
            assert not X["route_id_idx"].isna().any()
            base = X[BASE].to_numpy()
            pred = np.maximum(5.0, runner._predict_raw(X) + base)
            if not chunks:
                np.testing.assert_allclose(pred[:3],runner.predict(frame.iloc[:3].to_dict("records")),rtol=1e-5)
            rows = frame[identity+["direction_id","remaining_distance_m","n_stations_ahead"]].copy()
            rows["baseline"] = base
            rows["model"] = pred
            chunks.append(rows)
        if chunks:
            pd.concat(chunks,ignore_index=True).to_parquet(DETAIL/p.name,index=False,compression="zstd")
        else:
            (DETAIL/p.name).unlink(missing_ok=True)
    pd.DataFrame(hashes).to_csv(OUT/"test-input-hashes.csv",index=False)
    ds_results = ds.dataset([str(DETAIL/p.name) for p in paths if (DETAIL/p.name).exists()])
    stats, hist, curve = [], [], []
    for hop in HOPS:
        cols = ["eta_seconds","baseline","model","route","direction_id","journey","target","vehicle","crossing_epoch"]
        f = ds_results.to_table(columns=cols,filter=ds.field("n_stations_ahead")==hop).to_pandas()
        true = f.eta_seconds.to_numpy()
        assert np.all(true>0)
        for method in ["baseline","model"]:
            err = f[method].to_numpy()-true
            eligible = true>=30
            pct = 100*err[eligible]/true[eligible]
            stats.append(dict(hops=hop,method=method,n=len(f),events=len(f.drop_duplicates(["route","direction_id","vehicle","journey","target","crossing_epoch"])),n_pct=eligible.sum(),mae_s=np.abs(err).mean(),median_ae_s=np.median(abs(err)),p90_ae_s=np.quantile(abs(err),.9),bias_s=err.mean(),wape_pct=100*abs(err).sum()/true.sum(),mape_ge30_pct=abs(pct).mean(),within60_pct=100*(abs(err)<=60).mean()))
            for unit,values,step,width in [("seconds",err,30,900),("pct_ge30",pct,5,150)]:
                edges=np.r_[-np.inf,np.arange(-width,width+step,step),np.inf]
                counts,_=np.histogram(values,bins=edges)
                for left,right,n in zip(edges[:-1],edges[1:],counts):
                    hist.append(dict(hops=hop,method=method,unit=unit,left=left,right=right,n=n,pct_cohort=100*n/len(values)))
    pd.DataFrame(stats).to_csv(OUT/"test-exact-hops.csv",index=False)
    pd.DataFrame(hist).to_csv(OUT/"test-error-histogram.csv",index=False)
    # Choose well-observed crossings without selecting for good or bad model performance.
    route = pd.read_parquet(DETAIL/"02.parquet")
    keys = ["vehicle","journey","target","crossing_epoch"]
    cases = route.groupby(keys).size().sort_values(ascending=False).head(3)
    for i,key in enumerate(cases.index,1):
        frame = route.set_index(keys).loc[[key]].reset_index().sort_values("as_of")
        frame["case_id"] = i
        curve.append(frame.drop(columns="vehicle"))
    pd.concat(curve).to_csv(OUT/"test-distance-curves.csv",index=False)


if __name__ == "__main__":
    main()
