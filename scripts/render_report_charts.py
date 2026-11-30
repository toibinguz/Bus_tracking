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


def main():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    eval_ = data["evaluation"]
    OUT.mkdir(parents=True, exist_ok=True)

    f1 = OUT / "fig_eta_horizon_incident.png"
    f2 = OUT / "fig_eta_per_route_48.png"
    fig_horizon_incident(eval_, f1)
    n_dec = fig_per_route(eval_, f2)

    print("MANIFEST:", MANIFEST)
    print("by_horizon:", {k: (round(eval_["by_horizon"][k]["baseline"]["mae"], 1),
                              round(eval_["by_horizon"][k]["model"]["mae"], 1)) for k in ("1", "2-5", "6-15", "16+")})
    print("by_incident:", {k: (round(eval_["by_incident"][k]["baseline"]["mae"], 1),
                               round(eval_["by_incident"][k]["model"]["mae"], 1)) for k in ("no_incident", "has_incident")})
    print("routes:", len(eval_["per_route"]), "| model<baseline:", n_dec)
    for p in (f1, f2):
        print(f"WROTE {p} ({p.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()