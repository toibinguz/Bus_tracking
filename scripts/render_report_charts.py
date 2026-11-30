"""Render 2 core evaluation charts for the Lambda report.

Nguồn số liệu duy nhất: data/models/causal_eta_v3/manifest.json (mục evaluation).
Chạy: python scripts/render_report_charts.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/models/causal_eta_v3/manifest.json"
OUT = ROOT / "docs" / "bao-cao" / "hinh"

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

C_BASE = "#c8863a"
C_MODEL = "#2b6cb0"


def pct(base, model):
    return (base - model) / base * 100.0


def bar_panel(ax, labels, base, model, title):
    x = list(range(len(labels)))
    w = 0.36
    ax.bar([i - w / 2 for i in x], base, w, label="Gold Baseline", color=C_BASE)
    ax.bar([i + w / 2 for i in x], model, w, label="causal_eta_v3", color=C_MODEL)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("MAE (giây)")
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.grid(axis="y", alpha=0.3, zorder=0)
    ax.set_axisbelow(True)
    top = max(max(base), max(model))
    ax.set_ylim(0, top * 1.26)
    for i in x:
        ax.text(i - w / 2, base[i] * 0.97, f"{base[i]:.0f}", ha="center", va="top",
                fontsize=8, color="white", fontweight="bold")
        ax.text(i + w / 2, model[i] * 0.97, f"{model[i]:.0f}", ha="center", va="top",
                fontsize=8, color="white", fontweight="bold")
        ax.text(i, max(base[i], model[i]) * 1.05, f"-{pct(base[i], model[i]):.1f}%",
                ha="center", va="bottom", fontsize=9, color="#b03a2e", fontweight="bold")
    ax.legend(loc="upper left", fontsize=9)


def fig_horizon_incident(eval_, out_path):
    fig, (axA, axB) = plt.subplots(1, 2, figsize=(13.2, 5.6))

    order = ["1", "2-5", "6-15", "16+"]
    hz = eval_["by_horizon"]
    labelsA = [f"{k}" for k in order]
    baseA = [hz[k]["baseline"]["mae"] for k in order]
    modelA = [hz[k]["model"]["mae"] for k in order]
    bar_panel(axA, labelsA, baseA, modelA, "A. MAE theo số trạm phía trước")

    inc = eval_["by_incident"]
    labelsB = ["Không có\nsự cố", "Có\nsự cố"]
    baseB = [inc["no_incident"]["baseline"]["mae"], inc["has_incident"]["baseline"]["mae"]]
    modelB = [inc["no_incident"]["model"]["mae"], inc["has_incident"]["model"]["mae"]]
    bar_panel(axB, labelsB, baseB, modelB, "B. MAE theo trạng thái sự cố (TomTom Incidents)")

    fig.suptitle("So sánh MAE: Gold Baseline vs causal_eta_v3", fontsize=14, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_per_route(eval_, out_path):
    per = eval_["per_route"]
    rows = []
    for route, v in per.items():
        b = v["baseline"]["mae"]
        m = v["model"]["mae"]
        rows.append((route, b, m, pct(b, m)))
    rows.sort(key=lambda r: r[3], reverse=True)

    routes = [r[0] for r in rows]
    base = [r[1] for r in rows]
    model = [r[2] for r in rows]
    n_dec = sum(1 for r in rows if r[2] < r[1])

    fig, ax = plt.subplots(figsize=(9.5, 12))
    y = list(range(len(routes)))
    for i, (b, m) in enumerate(zip(base, model)):
        ax.plot([b, m], [i, i], color="#c9c9c9", lw=1.6, zorder=1)
    ax.scatter(base, y, color=C_BASE, s=26, label="Gold Baseline", zorder=2)
    ax.scatter(model, y, color=C_MODEL, s=26, label="causal_eta_v3", zorder=3)
    ax.set_yticks(y)
    ax.set_yticklabels(routes, fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlabel("MAE (giây)")
    ax.set_ylabel("Tuyến buýt")
    ax.grid(axis="x", alpha=0.3)
    ax.set_axisbelow(True)
    ax.set_title(
        f"MAE theo từng tuyến: Gold Baseline → causal_eta_v3\n"
        f"{n_dec}/48 tuyến đều giảm sai số (sắp xếp theo tỷ lệ giảm %)",
        fontsize=13, fontweight="bold",
    )
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return n_dec


def fig_eta_convergence(out_path):
    """Chạy inference thật trên tập test, dựng phổ hội tụ ETA (Panel A) và 2 quỹ đạo thật (Panel B)."""
    import sys

    import numpy as np
    import pandas as pd
    import pyarrow.parquet as pq

    sys.path.insert(0, str(ROOT))
    from modules.eta.training.causal_eta_training import (
        CATEGORICAL,
        FEATURES,
        ResidualETA,
    )

    model = ResidualETA.load(ROOT / "data" / "models" / "causal_eta_v3")
    domains = model.domains
    best = int(model.best_iteration) if model.best_iteration is not None else None
    feat_cols = list(FEATURES)
    files = sorted((ROOT / "data" / "lakehouse" / "gold" / "causal_features" / "features").glob("*.parquet"))
    cols = feat_cols + ["split", "eta_seconds", "route", "vehicle", "journey"]

    NB = 40
    bin_model = [[] for _ in range(NB)]
    bin_base = [[] for _ in range(NB)]
    bin_actual = [[] for _ in range(NB)]
    top_normals = []
    top_incidents = []
    total_a = 0

    for fp in files:
        df = pq.read_table(fp, columns=cols).to_pandas()
        df = df[df["split"] == "test"]
        df = df[(df["eta_seconds"] >= 0) & (df["eta_seconds"] <= 1300)]
        if df.empty:
            continue
        X = df[feat_cols].astype(float)
        known = domains["route_id_idx"]
        rid = X["route_id_idx"].to_numpy()
        unknown = ~np.isin(rid, np.asarray(known))
        for c in CATEGORICAL:
            X[c] = pd.Categorical(X[c], categories=domains[c])
        if unknown.any():
            X.loc[unknown, "route_id_idx"] = known[0]
        resid = model.model.predict(X, iteration_range=(0, best + 1)) if best is not None else model.model.predict(X)
        base = X["baseline_eta_p50_sec"].to_numpy(dtype=np.float64)
        actual = df["eta_seconds"].to_numpy(dtype=np.float64)
        meta = np.maximum(5.0, base + np.asarray(resid, dtype=np.float64))
        if unknown.any():
            meta[unknown] = np.maximum(5.0, base[unknown])

        mask_a = actual <= 1200.0
        if mask_a.any():
            b_idx = np.minimum((actual[mask_a] // 30).astype(int), NB - 1)
            mv, bv, av = meta[mask_a], base[mask_a], actual[mask_a]
            for b in np.unique(b_idx):
                sel = b_idx == b
                bin_model[b].append(mv[sel].astype(np.float32))
                bin_base[b].append(bv[sel].astype(np.float32))
                bin_actual[b].append(av[sel].astype(np.float32))
            total_a += int(mask_a.sum())

        # Panel B: ứng viên quỹ đạo liên tục ~900–1200s về gần 0s
        small = pd.DataFrame({
            "vehicle": df["vehicle"].to_numpy(),
            "journey": df["journey"].to_numpy(),
            "route": df["route"].to_numpy(),
            "actual": actual, "base": base, "model": meta,
            "inc": df["inc_ahead_total_delay_sec"].to_numpy(dtype=np.float64),
        })
        for (veh, jou), g in small.groupby(["vehicle", "journey"], sort=False):
            a = g["actual"].to_numpy()
            if a.size < 8 or a.max() < 900.0 or a.min() > 90.0:
                continue
            trip = {
                "route": str(g["route"].iloc[0]), "vehicle": str(veh), "journey": int(jou),
                "actual": a, "base": g["base"].to_numpy(), "model": g["model"].to_numpy(),
                "span": float(a.max() - a.min()), "has_inc": bool((g["inc"] > 0).any()),
            }
            bucket = top_incidents if trip["has_inc"] else top_normals
            bucket.append(trip)
            bucket.sort(key=lambda t: t["span"], reverse=True)
            del bucket[3:]

    # Thống kê từng bin 30s
    stats = []
    for b in range(NB):
        if not bin_model[b]:
            continue
        mv = np.concatenate(bin_model[b])
        bv = np.concatenate(bin_base[b])
        av = np.concatenate(bin_actual[b])
        if mv.size < 20:
            continue
        stats.append(dict(
            center=b * 30 + 15, n=int(mv.size),
            med_base=float(np.median(bv)), med_model=float(np.median(mv)),
            p10=float(np.percentile(mv, 10)), p25=float(np.percentile(mv, 25)),
            p75=float(np.percentile(mv, 75)), p90=float(np.percentile(mv, 90)),
            mae_base=float(np.median(np.abs(bv - av))), mae_model=float(np.median(np.abs(mv - av))),
        ))
    centers = np.array([s["center"] for s in stats], dtype=float)
    med_b = np.array([s["med_base"] for s in stats], dtype=float)
    med_m = np.array([s["med_model"] for s in stats], dtype=float)
    p10 = np.array([s["p10"] for s in stats], dtype=float)
    p25 = np.array([s["p25"] for s in stats], dtype=float)
    p75 = np.array([s["p75"] for s in stats], dtype=float)
    p90 = np.array([s["p90"] for s in stats], dtype=float)

    trip_a = top_normals[0] if top_normals else None
    trip_b = top_incidents[0] if top_incidents else (top_normals[1] if len(top_normals) > 1 else None)

    fig, (axA, axB) = plt.subplots(1, 2, figsize=(15.5, 6.4))
    axA.plot(centers, centers, "k--", lw=1.8, label="Thực tế (y = x)")
    axA.fill_between(centers, p10, p90, color=C_MODEL, alpha=0.15, label="causal_eta_v3 P10–P90")
    axA.fill_between(centers, p25, p75, color=C_MODEL, alpha=0.35, label="causal_eta_v3 P25–P75")
    axA.plot(centers, med_b, color=C_BASE, lw=2.2, label="Gold Baseline (P50)")
    axA.plot(centers, med_m, color=C_MODEL, lw=2.2, label="causal_eta_v3 (P50)")
    axA.set_xlim(1200, 0)
    axA.set_ylim(0, 1250)
    axA.set_xlabel("Thời gian thực còn lại tới trạm (giây) — đảo ngược")
    axA.set_ylabel("ETA dự báo (giây)")
    axA.set_title("A. Phổ hội tụ ETA trên toàn tập test (bin 30 giây)", fontsize=12, fontweight="bold")
    axA.grid(alpha=0.3)
    axA.legend(fontsize=8.5, loc="upper left")

    def trip_curve(tr, width=60.0):
        a = tr["actual"]
        bi = np.minimum((a // width).astype(int), int(1300 // width))
        cx, cbv, cmv = [], [], []
        for k in np.unique(bi):
            sel = bi == k
            if int(sel.sum()) < 3:
                continue
            cx.append(float(np.median(a[sel])))
            cbv.append(float(np.median(tr["base"][sel])))
            cmv.append(float(np.median(tr["model"][sel])))
        cx, cbv, cmv = np.array(cx), np.array(cbv), np.array(cmv)
        order = np.argsort(-cx)
        return cx[order], cbv[order], cmv[order]

    axB.plot([0, 1300], [0, 1300], "k--", lw=1.6, label="Thực tế (y = x)")
    specs = [
        ("Chuyến 1", trip_a, C_BASE, C_MODEL),
        ("Chuyến 2", trip_b, "#7a9e3a", "#1f8a70"),
    ]
    for name, tr, cb, cm in specs:
        if tr is None:
            continue
        cx, cbv, cmv = trip_curve(tr)
        axB.plot(cx, cbv, color=cb, lw=1.3, alpha=0.9, marker="o", ms=3.5, linestyle="--",
                 label=f"{name} (tuyến {tr['route']}) — Baseline")
        axB.plot(cx, cmv, color=cm, lw=2.2, marker="o", ms=3.5, linestyle="-",
                 label=f"{name} (tuyến {tr['route']}) — causal_eta_v3")
    axB.set_xlim(1300, 0)
    axB.set_ylim(0, 1320)
    axB.set_xlabel("Thời gian thực còn lại tới trạm (giây) — đảo ngược")
    axB.set_ylabel("ETA dự báo (giây)")
    axB.set_title("B. Quỹ đạo hội tụ thực tế của 2 chuyến trên tập test", fontsize=12, fontweight="bold")
    axB.grid(alpha=0.3)
    axB.legend(fontsize=7.5, loc="upper right")

    fig.suptitle("Kiểm chứng hội tụ ETA trên tập test (2026-11-13 → 2026-11-19)",
                 fontsize=14, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)

    # In chỉ số thật tại 3 mốc
    def at_mark(t):
        idx = min(range(len(stats)), key=lambda i: abs(stats[i]["center"] - t))
        return stats[idx]

    print(f"[CONVERGENCE] test samples (0<=eta<=1200) = {total_a} | bins = {len(stats)}")
    for t in (600, 300, 60):
        s = at_mark(t)
        print(f"[MARK {t}s] bin_center={s['center']} n={s['n']} "
              f"P10-P90 width={s['p90']-s['p10']:.1f}s | "
              f"median|err| causal_eta_v3={s['mae_model']:.1f}s vs baseline={s['mae_base']:.1f}s")
    desc = sorted(stats, key=lambda s: -s["center"])
    steps = list(zip(desc, desc[1:]))
    mono = sum(1 for a, b in steps if b["med_model"] < a["med_model"])
    print(f"[MONOTONIC] {mono}/{len(steps)} bước chuyển bin liên tiếp giảm (khi tiến về 0s)")
    for tag, tr in (("1", trip_a), ("2", trip_b)):
        if tr is not None:
            print(f"[TRIP {tag}] route={tr['route']} vehicle={tr['vehicle']} journey={tr['journey']} "
                  f"span={tr['span']:.0f}s points={tr['actual'].size} has_incident={tr['has_inc']}")
    print(f"WROTE {out_path} ({out_path.stat().st_size/1024:.1f} KB)")
    return dict(total=total_a, stats=stats, mono=mono, steps=len(steps), trip_a=trip_a, trip_b=trip_b)


def main():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    eval_ = data["evaluation"]
    OUT.mkdir(parents=True, exist_ok=True)

    f1 = OUT / "fig_eta_horizon_incident.png"
    f2 = OUT / "fig_eta_per_route_48.png"
    fig_horizon_incident(eval_, f1)
    n_dec = fig_per_route(eval_, f2)
    f3 = OUT / "fig_eta_convergence_test.png"
    fig_eta_convergence(f3)

    print("MANIFEST:", MANIFEST)
    print("by_horizon:", {k: (round(eval_["by_horizon"][k]["baseline"]["mae"], 1),
                              round(eval_["by_horizon"][k]["model"]["mae"], 1)) for k in ("1", "2-5", "6-15", "16+")})
    print("by_incident:", {k: (round(eval_["by_incident"][k]["baseline"]["mae"], 1),
                               round(eval_["by_incident"][k]["model"]["mae"], 1)) for k in ("no_incident", "has_incident")})
    print("routes:", len(eval_["per_route"]), "| model<baseline:", n_dec)
    for p in (f1, f2, f3):
        print(f"WROTE {p} ({p.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()