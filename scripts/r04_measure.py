"""R04 local measurements: accuracy by actual remaining time, chronological examples, API latency.
Only aggregate outputs are printed; row-level data stays local.
"""
import argparse
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/bao-cao/kiem-chung/revisions/R04"
EVID = OUT / "evidence"
DERIVED = OUT / "derived"
FEATURES_DIR = ROOT / "data/lakehouse/gold/causal_features/features"
MODEL_DIR = ROOT / "data/models/causal_eta_v3"
GROUPS = [(0, 120, "0-120"), (120, 300, "120-300"), (300, 600, "300-600"), (600, 1200, "600-1200")]

sys.path.insert(0, str(ROOT))
from modules.eta.training.causal_eta_training import ResidualETA, FEATURES, CATEGORICAL  # noqa: E402


def ensure_dirs():
    EVID.mkdir(parents=True, exist_ok=True)
    DERIVED.mkdir(parents=True, exist_ok=True)


def load_manifest():
    return json.loads((MODEL_DIR / "manifest.json").read_text(encoding="utf-8"))


def metric_block(abs_err, signed_err):
    a = np.asarray(abs_err, dtype=np.float64)
    s = np.asarray(signed_err, dtype=np.float64)
    if a.size == 0:
        return {"n": 0}
    return {
        "n": int(a.size),
        "mae": float(a.mean()),
        "medae": float(np.median(a)),
        "p90_ae": float(np.quantile(a, 0.90)),
        "within_60": int((a <= 60).sum()),
        "within_120": int((a <= 120).sum()),
        "within_60_pct": float((a <= 60).mean() * 100.0),
        "within_120_pct": float((a <= 120).mean() * 100.0),
        "bias": float(s.mean()),
    }


def run_accuracy():
    ensure_dirs()
    man = load_manifest()
    res = ResidualETA.load(MODEL_DIR)
    res.model.set_params(n_jobs=4)
    manifest_overall = man["evaluation"]["overall"]
    files = sorted(FEATURES_DIR.glob("*.parquet"))
    cols = list(FEATURES) + ["route", "vehicle", "journey", "target", "split", "as_of",
                             "eta_seconds", "crossing_epoch"]
    acc = {k: {"base_abs": [], "model_abs": [], "base_signed": [], "model_signed": []} for _, _, k in GROUPS}
    acc["outside"] = {"base_abs": [], "model_abs": [], "base_signed": [], "model_signed": []}
    total = {"base_abs": [], "model_abs": [], "base_signed": [], "model_signed": []}
    stats = {}
    equivalence = None
    rows_total = 0
    for fi, path in enumerate(files):
        pf = pd.read_parquet(path, columns=cols)
        pf = pf[pf["split"] == "test"]
        if pf.empty:
            continue
        X = pf[list(FEATURES)].copy()
        eta_series = pf["eta_seconds"].to_numpy(dtype=np.float64)
        base_series = pf["baseline_eta_p50_sec"].to_numpy(dtype=np.float64)
        meta_cols = ["route", "vehicle", "journey", "target", "as_of", "crossing_epoch"]
        meta = pf[meta_cols].copy()
        inc = pf["inc_ahead_total_delay_sec"].fillna(0).to_numpy(dtype=np.float64) > 0
        for c in CATEGORICAL:
            X[c] = pd.Categorical(X[c], categories=res.domains[c])
        base_pred = np.maximum(5.0, base_series)
        model_pred = np.maximum(5.0, res._predict_raw(X) + base_series)
        if equivalence is None and len(X) >= 100:
            probe = res.predict([{c: (float(X[c].iloc[i]) if c not in CATEGORICAL else float(X[c].iloc[i])) for c in FEATURES} for i in range(min(200, len(X)))])
            equivalence = {"n": int(min(200, len(X))), "max_abs_diff": float(np.max(np.abs(probe - model_pred[:len(probe)])))}

        abs_b, abs_m = np.abs(base_pred - eta_series), np.abs(model_pred - eta_series)
        signed_b, signed_m = base_pred - eta_series, model_pred - eta_series
        total["base_abs"].append(abs_b.astype(np.float32)); total["model_abs"].append(abs_m.astype(np.float32))
        total["base_signed"].append(signed_b.astype(np.float32)); total["model_signed"].append(signed_m.astype(np.float32))
        for lo, hi, name in GROUPS:
            m = (eta_series >= lo) & (eta_series < hi)
            if m.any():
                acc[name]["base_abs"].append(abs_b[m].astype(np.float32))
                acc[name]["model_abs"].append(abs_m[m].astype(np.float32))
                acc[name]["base_signed"].append(signed_b[m].astype(np.float32))
                acc[name]["model_signed"].append(signed_m[m].astype(np.float32))
        mout = (eta_series < 0) | (eta_series >= 1200)
        if mout.any():
            acc["outside"]["base_abs"].append(abs_b[mout].astype(np.float32))
            acc["outside"]["model_abs"].append(abs_m[mout].astype(np.float32))
            acc["outside"]["base_signed"].append(signed_b[mout].astype(np.float32))
            acc["outside"]["model_signed"].append(signed_m[mout].astype(np.float32))

        # compact group stats for deterministic example selection
        r = meta["route"].to_numpy(); v = meta["vehicle"].to_numpy(); j = meta["journey"].to_numpy()
        t = meta["target"].to_numpy(); a = meta["as_of"].to_numpy(); ce = meta["crossing_epoch"].to_numpy()
        for i in range(len(r)):
            key = (r[i], v[i], int(j[i]), int(t[i]))
            g = stats.get(key)
            if g is None:
                stats[key] = [1, a[i], a[i], eta_series[i], eta_series[i], ce[i], 1 if inc[i] else 0,
                              1 if eta_series[i] <= 120 else 0, 1 if eta_series[i] >= 300 else 0, False]
            else:
                g[0] += 1
                if a[i] < g[1]: g[1] = a[i]
                if a[i] > g[2]: g[2] = a[i]
                if eta_series[i] > g[3]: g[3] = eta_series[i]
                if eta_series[i] < g[4]: g[4] = eta_series[i]
                if ce[i] != g[5]: g[9] = True
                if inc[i]: g[6] += 1
                if eta_series[i] <= 120: g[7] += 1
                if eta_series[i] >= 300: g[8] += 1
        rows_total += len(X)
        print(f"[accuracy] file {fi+1}/{len(files)} rows={len(X)} total={rows_total}", flush=True)

    def pack(group):
        return {
            "baseline": metric_block(np.concatenate(group["base_abs"]), np.concatenate(group["base_signed"])),
            "model": metric_block(np.concatenate(group["model_abs"]), np.concatenate(group["model_signed"])),
        }
    groups = {name: pack(acc[name]) for _, _, name in GROUPS}
    outside = pack(acc["outside"])
    overall = pack(total)
    result = {
        "split": "test", "rows_total": int(rows_total),
        "groups": groups, "outside": outside, "overall": overall,
        "manifest_overall": {"baseline_mae": manifest_overall["baseline"]["mae"], "model_mae": manifest_overall["model"]["mae"]},
        "parity": {"baseline_abs_diff": abs(overall["baseline"]["mae"] - manifest_overall["baseline"]["mae"]),
                   "model_abs_diff": abs(overall["model"]["mae"] - manifest_overall["model"]["mae"])},
        "equivalence_check": equivalence,
    }
    (EVID / "accuracy_by_time.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (EVID / "accuracy_by_time.csv").open("w", encoding="utf-8", newline="") as fh:
        fh.write("group,n,baseline_mae_s,model_mae_s,baseline_within60_pct,model_within60_pct,baseline_within120_pct,model_within120_pct\n")
        for _, _, name in GROUPS:
            g = groups[name]
            fh.write(f"{name},{g['baseline']['n']},{g['baseline']['mae']:.4f},{g['model']['mae']:.4f},"
                     f"{g['baseline']['within_60_pct']:.2f},{g['model']['within_60_pct']:.2f},"
                     f"{g['baseline']['within_120_pct']:.2f},{g['model']['within_120_pct']:.2f}\n")
    candidates = []
    for key, g in stats.items():
        n, amin, amax, emax, emin, ce, incn, low, high, multi = g
        span = amax - amin
        if n >= 30 and span >= 300 and emax >= 300 and emin <= 120 and not multi:
            candidates.append((key, n, span, incn, low, high))
    def pick(pred):
        xs = [c for c in candidates if pred(c)]
        xs.sort(key=lambda c: (-c[2], -c[1], c[0]))
        return xs[0] if xs else None
    chosen = []
    normal = pick(lambda c: c[3] == 0)
    incident = pick(lambda c: c[3] == c[1])
    if normal: chosen.append(normal)
    if incident and (not normal or incident[0] != normal[0]): chosen.append(incident)
    if len(chosen) < 2:
        xs = sorted(candidates, key=lambda c: (-c[2], -c[1], c[0]))
        for c in xs:
            if all(c[0] != x[0] for x in chosen):
                chosen.append(c)
            if len(chosen) == 2: break
    (EVID / "examples_selection.json").write_text(json.dumps({
        "candidate_groups": len(candidates), "selected": [
            {"route": k[0], "journey": k[2], "target": int(k[3]), "n": c[1], "span_s": c[2],
             "incident_rows": c[3], "low_rows": c[4], "high_rows": c[5]} for c in chosen],
        "rule": "n>=30, span>=300s, eta max>=300s, eta min<=120s, single crossing; sorted by span then n",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "progress.json").write_text(json.dumps({"B_accuracy": "done", "C_examples": "selection done", "A_api": "pending"}, indent=2), encoding="utf-8")
    print("[accuracy] overall", json.dumps(overall, ensure_ascii=False), flush=True)
    print("[accuracy] parity", result["parity"], "equivalence", equivalence, flush=True)
    return chosen, res


def build_examples(chosen, res):
    ensure_dirs()
    if not chosen:
        print("[examples] no candidates", flush=True)
        return
    series = []
    for entry in chosen:
        key = entry[0]
        route, vehicle, journey, target = key
        path = FEATURES_DIR / f"{route}.parquet"
        if not path.exists():
            hits = list(FEATURES_DIR.glob(f"*{route}*.parquet"))
            path = hits[0] if hits else None
        if path is None:
            continue
        df = pd.read_parquet(path, columns=list(FEATURES) + ["route", "vehicle", "journey", "target", "split", "as_of",
                                                             "eta_seconds", "crossing_epoch"])
        df = df[(df["split"] == "test") & (df["route"] == route) & (df["vehicle"] == vehicle)
                & (df["journey"] == journey) & (df["target"] == target)].copy()
        df = df.drop_duplicates(subset=["as_of"]).sort_values("as_of")
        if df.empty:
            continue
        X = df[list(FEATURES)].copy()
        for c in CATEGORICAL:
            X[c] = pd.Categorical(X[c], categories=res.domains[c])
        base = np.maximum(5.0, df["baseline_eta_p50_sec"].to_numpy(dtype=float))
        model = np.maximum(5.0, res._predict_raw(X) + df["baseline_eta_p50_sec"].to_numpy(dtype=float))
        start = float(df["as_of"].iloc[0])
        series.append({
            "route": route, "vehicle": vehicle, "journey": int(journey), "target": int(target),
            "station_order": int(df["target_station_order"].iloc[0]),
            "t_min": (df["as_of"].to_numpy(dtype=float) - start) / 60.0,
            "actual": df["eta_seconds"].to_numpy(dtype=float), "baseline": base, "model": model,
            "n": int(len(df)), "span_s": float(df["as_of"].iloc[-1] - df["as_of"].iloc[0]),
            "crossings": int(df["crossing_epoch"].nunique()),
        })
    export = []
    for s in series:
        export.append({**{k: s[k] for k in ("route", "vehicle", "journey", "target", "station_order", "n", "span_s", "crossings")},
                       "t_min": [float(x) for x in s["t_min"]],
                       "actual": [float(x) for x in s["actual"]],
                       "baseline": [float(x) for x in s["baseline"]],
                       "model": [float(x) for x in s["model"]]})
    (DERIVED / "examples.json").write_text(json.dumps(export, ensure_ascii=False), encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.unicode_minus": False})
    fig, axes = plt.subplots(len(series), 1, figsize=(10, 4.2 * max(1, len(series))), squeeze=False)
    colors = {"actual": "#222222", "baseline": "#e07b39", "model": "#2f6db3"}
    for ax, s, idx in zip(axes[:, 0], series, range(len(series))):
        ax.plot(s["t_min"], s["actual"], color=colors["actual"], lw=2.2, label="Thời gian thực còn lại")
        ax.plot(s["t_min"], s["baseline"], color=colors["baseline"], lw=1.6, ls="--", label="Gold Baseline")
        ax.plot(s["t_min"], s["model"], color=colors["model"], lw=1.8, label="causal_eta_v3")
        ax.set_xlabel("Thời gian quan sát (phút)")
        ax.set_ylabel("ETA (giây)")
        ax.set_title(f"Ví dụ {idx+1}: tuyến {s['route']}, trạm đích #{s['station_order']} · {s['n']} mốc", fontsize=10)
        ax.grid(alpha=0.25)
        ax.legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("ETA cho một đích cố định theo thời gian quan sát", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(ROOT / "docs/bao-cao/hinh/fig_eta_examples.png", dpi=180)
    plt.close(fig)
    print("[examples] built", len(series), flush=True)


def run_api():
    import math
    from contextlib import closing
    from datetime import datetime
    from fastapi.testclient import TestClient
    os.environ.setdefault("DISABLE_SPEED_POLLER", "1")
    os.environ["SPEED_LAYER_MODE"] = "disabled"
    from config.system_config import TZ_HANOI
    from modules.eta.serving import serving_service
    from modules.eta.serving.dto import BusVehicleDTO, RouteLiveResponse
    from modules.eta.serving.speed_view_store import SpeedViewStore
    from modules.eta.serving.timbus_client import TimBusClient
    from modules.eta.web_demo import app as web

    tmp_db = OUT / "derived" / "api_speed_view.db"
    tmp_db.parent.mkdir(parents=True, exist_ok=True)
    if tmp_db.exists(): tmp_db.unlink()
    for suf in ("-wal", "-shm"):
        p = Path(str(tmp_db) + suf)
        if p.exists(): p.unlink()

    t0 = time.perf_counter()
    service = serving_service.BusMapServingService(load_model=True)
    init_model = time.perf_counter() - t0
    route = service.resolve_route_id("02")
    shape = service._da.get_shape_points(route, "go")
    now = int(time.time())
    distances = [500, 725, 950, 1175, 1265, 1355, 1445, 1535]
    samples = []
    for i, distance in enumerate(distances):
        a, b = next((a, b) for a, b in zip(shape, shape[1:]) if a[3] <= distance < b[3])
        f = (distance - a[3]) / (b[3] - a[3])
        epoch = now - 315 + 45 * i
        v = BusVehicleDTO(id=701, plate="29B-777.77", route_id=route, direction=0,
                          lat=a[1] + f * (b[1] - a[1]), lng=a[2] + f * (b[2] - a[2]),
                          deg=math.degrees(math.atan2((b[2]-a[2])*math.cos(math.radians(a[1])), b[1]-a[1])) % 360,
                          speed_kmh=15, updated_at=datetime.fromtimestamp(epoch, TZ_HANOI).isoformat())
        samples.append((epoch, v))
    with closing(SpeedViewStore(tmp_db)) as writer:
        for epoch, v in samples:
            writer.append_busmap_batch("r04", route, 0, epoch, [v])
            service.ingest_speed_layer_vehicles(route, 0, [v], epoch)
    target = next(s.station_order for s in service.get_route_stations(route, 0).stations if s.cum_distance_m > distances[-1] + 500)

    def live(route_id, direction):
        vs = [samples[-1][1]] if direction == 0 else []
        return RouteLiveResponse(route_id=route_id, direction=direction, count=len(vs),
                                 timestamp=vs[0].updated_at if vs else "", vehicles=vs)
    serving_service.fetch_live_vehicles_for_route = live
    TimBusClient.query_central_vehicles_with_status = staticmethod(lambda **kwargs: ({}, 1, 0, None))
    web.service = service
    web._SPEED_LAYER_MODE = "disabled"
    web.speed_view_store = None
    web.speed_view_syncer = None

    params = dict(route_id=route, direction=0, station_order=target)
    t1 = time.perf_counter()
    with TestClient(web.app) as client:
        t_client = time.perf_counter() - t1
        first = time.perf_counter()
        r = client.get("/api/station-eta", params=params)
        first_dt = time.perf_counter() - first
        assert r.status_code == 200, r.status_code
        body = r.json()
        assert body.get("approaching_count", 0) >= 1
        bus0 = body["approaching_buses"][0] if "approaching_buses" in body else body.get("buses", [{}])[0]
        pred_key = "prediction_source" if "prediction_source" in bus0 else None
        model_used = int(bus0.get("prediction_source") == "ml_calibrated") if pred_key else -1
        for _ in range(20):
            client.get("/api/station-eta", params=params)
        times = []
        statuses = {}
        model_resp = 0
        nonempty = 0
        for _ in range(200):
            t = time.perf_counter()
            rr = client.get("/api/station-eta", params=params)
            times.append((time.perf_counter() - t) * 1000.0)
            statuses[str(rr.status_code)] = statuses.get(str(rr.status_code), 0) + 1
            if rr.status_code == 200:
                b = rr.json()
                if b.get("approaching_count", 0) > 0: nonempty += 1
                bs = b.get("approaching_buses") or b.get("buses") or []
                if bs and bs[0].get("prediction_source") == "ml_calibrated": model_resp += 1
    arr = np.asarray(times)
    result = {
        "endpoint": "/api/station-eta", "transport": "in-process ASGI TestClient, serial",
        "requests_measured": len(times), "warmups": 20, "errors": sum(v for k, v in statuses.items() if k != "200"),
        "statuses": statuses, "nonempty": nonempty, "model_responses": model_resp,
        "first_request_ms": first_dt * 1000.0, "service_model_init_s": init_model, "client_startup_s": t_client,
        "p50_ms": float(np.percentile(arr, 50)), "p95_ms": float(np.percentile(arr, 95)),
        "min_ms": float(arr.min()), "max_ms": float(arr.max()), "mean_ms": float(arr.mean()),
        "python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
        "scope": "local CPU, synthetic fixture + saved model, fixed route/station context; not production/network",
    }
    (EVID / "api_latency.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (DERIVED / "api_timings_ms.json").write_text(json.dumps(times), encoding="utf-8")
    print("[api]", json.dumps({k: result[k] for k in ("requests_measured", "p50_ms", "p95_ms", "model_responses", "nonempty", "statuses")}, ensure_ascii=False), flush=True)


def run_baseline_recalc():
    """Recompute baseline metrics from raw baseline p50 (no 5s floor), reusing stored model results."""
    ensure_dirs()
    files = sorted(FEATURES_DIR.glob("*.parquet"))
    acc = {k: {"abs": [], "signed": []} for _, _, k in GROUPS}
    acc["outside"] = {"abs": [], "signed": []}
    total = {"abs": [], "signed": []}
    for fi, path in enumerate(files):
        d = pd.read_parquet(path, columns=["split", "eta_seconds", "baseline_eta_p50_sec"])
        d = d[d["split"] == "test"]
        if d.empty:
            continue
        eta = d["eta_seconds"].to_numpy(dtype=np.float64)
        base = d["baseline_eta_p50_sec"].to_numpy(dtype=np.float64)
        ab, sg = np.abs(base - eta), base - eta
        total["abs"].append(ab.astype(np.float32)); total["signed"].append(sg.astype(np.float32))
        for lo, hi, name in GROUPS:
            m = (eta >= lo) & (eta < hi)
            if m.any():
                acc[name]["abs"].append(ab[m].astype(np.float32)); acc[name]["signed"].append(sg[m].astype(np.float32))
        mout = (eta < 0) | (eta >= 1200)
        if mout.any():
            acc["outside"]["abs"].append(ab[mout].astype(np.float32)); acc["outside"]["signed"].append(sg[mout].astype(np.float32))
        print(f"[baseline] file {fi+1}/{len(files)}", flush=True)
    packed = {name: metric_block(np.concatenate(v["abs"]), np.concatenate(v["signed"])) for name, v in acc.items()}
    overall = packed["outside"] and packed  # placeholder to keep linter quiet
    overall = metric_block(np.concatenate(total["abs"]), np.concatenate(total["signed"]))
    doc = json.loads((EVID / "accuracy_by_time.json").read_text(encoding="utf-8"))
    for name in [g[2] for g in GROUPS]:
        doc["groups"][name]["baseline"] = packed[name]
    doc["outside"]["baseline"] = packed["outside"]
    doc["overall"]["baseline"] = overall
    doc["parity"]["baseline_abs_diff"] = abs(overall["mae"] - doc["manifest_overall"]["baseline_mae"])
    doc["baseline_semantics"] = "raw baseline_eta_p50_sec, no 5s floor; model uses deployed max(5, baseline+residual)"
    doc["source_fingerprint"] = {"current_test_rows": doc["rows_total"], "manifest_test_rows": 8306167,
                                 "original_feature_paths_found": 0, "comparison": "supplementary rerun; not exact reproduction"}
    (EVID / "accuracy_by_time.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (EVID / "accuracy_by_time.csv").open("w", encoding="utf-8", newline="") as fh:
        fh.write("group,n,baseline_mae_s,model_mae_s,baseline_within60_pct,model_within60_pct,baseline_within120_pct,model_within120_pct\n")
        for _, _, name in GROUPS:
            g = doc["groups"][name]
            fh.write(f"{name},{g['baseline']['n']},{g['baseline']['mae']:.4f},{g['model']['mae']:.4f},"
                     f"{g['baseline']['within_60_pct']:.2f},{g['model']['within_60_pct']:.2f},"
                     f"{g['baseline']['within_120_pct']:.2f},{g['model']['within_120_pct']:.2f}\n")
    print("[baseline] overall", overall["mae"], "model", doc["overall"]["model"]["mae"], flush=True)


def run_example_selection():
    files = sorted(FEATURES_DIR.glob("*.parquet"))
    cols = ["route", "vehicle", "journey", "target", "split", "as_of", "eta_seconds",
            "crossing_epoch", "inc_ahead_total_delay_sec"]
    parts = []
    for p in files:
        d = pd.read_parquet(p, columns=cols)
        d = d[d["split"] == "test"]
        if d.empty: continue
        d["inc"] = (d["inc_ahead_total_delay_sec"].fillna(0) > 0).astype(np.int32)
        d["low"] = (d["eta_seconds"] <= 120).astype(np.int32)
        d["high"] = (d["eta_seconds"] >= 300).astype(np.int32)
        g = d.groupby(["route", "vehicle", "journey", "target"], sort=False).agg(
            n=("eta_seconds", "size"), amin=("as_of", "min"), amax=("as_of", "max"),
            emax=("eta_seconds", "max"), emin=("eta_seconds", "min"),
            cmin=("crossing_epoch", "min"), cmax=("crossing_epoch", "max"),
            inc=("inc", "sum"), low=("low", "sum"), high=("high", "sum")).reset_index()
        parts.append(g)
    allg = pd.concat(parts, ignore_index=True)
    allg["span"] = allg["amax"] - allg["amin"]
    ok = allg[(allg["n"] >= 30) & (allg["span"] >= 300) & (allg["emax"] >= 300)
              & (allg["emin"] <= 120) & (allg["cmin"] == allg["cmax"])]
    def pick(mask):
        xs = ok[mask].sort_values(["span", "n"], ascending=[False, False])
        if xs.empty: return None
        r = xs.iloc[0]
        return ((r["route"], r["vehicle"], int(r["journey"]), int(r["target"])), int(r["n"]),
                float(r["span"]), int(r["inc"]), int(r["low"]), int(r["high"]))
    chosen = []
    a = pick(ok["inc"] == 0)
    b = pick(ok["inc"] == ok["n"])
    if a: chosen.append(a)
    if b and (not a or b[0] != a[0]): chosen.append(b)
    if len(chosen) < 2:
        xs = ok.sort_values(["span", "n"], ascending=[False, False])
        for _, r in xs.iterrows():
            e = ((r["route"], r["vehicle"], int(r["journey"]), int(r["target"])), int(r["n"]),
                 float(r["span"]), int(r["inc"]), int(r["low"]), int(r["high"]))
            if all(e[0] != x[0] for x in chosen): chosen.append(e)
            if len(chosen) == 2: break
    (EVID / "examples_selection.json").write_text(json.dumps({
        "candidate_groups": int(len(ok)), "selected": [
            {"route": e[0][0], "journey": e[0][2], "target": e[0][3], "n": e[1],
             "span_s": e[2], "incident_rows": e[3], "low_rows": e[4], "high_rows": e[5]} for e in chosen],
        "rule": "n>=30, span>=300s, eta max>=300s, eta min<=120s, single crossing; sorted by span then n",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["accuracy", "baseline", "examples", "api", "all"], default="all")
    a = ap.parse_args()
    ensure_dirs()
    if a.stage == "baseline":
        run_baseline_recalc()
        return
    if a.stage == "examples":
        chosen = run_example_selection()
        build_examples(chosen, ResidualETA.load(MODEL_DIR))
        return
    if a.stage in ("accuracy", "all"):
        chosen, res = run_accuracy()
        build_examples(chosen, res)
    if a.stage in ("api", "all"):
        run_api()
        (OUT / "progress.json").write_text(json.dumps({"B_accuracy": "done", "C_examples": "done", "A_api": "done"}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()