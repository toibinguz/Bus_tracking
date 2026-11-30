"""Render evaluation charts for the Lambda report from pre-aggregated records only.

Nguồn: data/models/causal_eta_v3/manifest.json (mục evaluation) và các bin
MedAE đã ghi trong docs/bao-cao/kiem-chung/evidence/ETA-03.original-run-log.json.
Không đọc raw telemetry hay chạy inference.
"""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/models/causal_eta_v3/manifest.json"
OUT = ROOT / "docs" / "bao-cao" / "hinh"
EVIDENCE = ROOT / "docs" / "bao-cao" / "kiem-chung" / "revisions" / "R03" / "evidence"

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

C_BASE = "#e07b39"
C_MODEL = "#2f6db3"
C_H_BASE = "#c8863a"
C_H_MODEL = "#2b6cb0"


def pct(base, model):
    return (base - model) / base * 100.0


def bar_panel(ax, labels, base, model, title):
    x = list(range(len(labels)))
    w = 0.36
    ax.bar([i - w / 2 for i in x], base, w, label="Gold Baseline", color=C_H_BASE)
    ax.bar([i + w / 2 for i in x], model, w, label="causal_eta_v3", color=C_H_MODEL)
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
    bar_panel(axA, order, [hz[k]["baseline"]["mae"] for k in order],
              [hz[k]["model"]["mae"] for k in order], "A. MAE theo số trạm phía trước")
    inc = eval_["by_incident"]
    labelsB = ["Không có\nsự cố", "Có\nsự cố"]
    bar_panel(axB, labelsB,
              [inc["no_incident"]["baseline"]["mae"], inc["has_incident"]["baseline"]["mae"]],
              [inc["no_incident"]["model"]["mae"], inc["has_incident"]["model"]["mae"]],
              "B. MAE theo trạng thái sự cố (TomTom Incidents)")
    fig.suptitle("So sánh MAE: Gold Baseline vs causal_eta_v3", fontsize=14, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_per_route(eval_, out_path, csv_path):
    """Horizontal reduction-% bars, 48 routes in two 24-route panels."""
    rows = []
    for route, v in eval_["per_route"].items():
        b, m = float(v["baseline"]["mae"]), float(v["model"]["mae"])
        rows.append({"route": route, "n": int(v["baseline"]["rows"]),
                     "baseline_mae_s": b, "model_mae_s": m, "delta_s": m - b,
                     "reduction_pct": (b - m) / b * 100.0 if b else 0.0})
    rows.sort(key=lambda r: r["reduction_pct"], reverse=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    xmax = float(np.ceil(max(r["reduction_pct"] for r in rows) / 5) * 5)
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 8.6), sharex=True)
    for ax, part, title in zip(axes, (rows[:24], rows[24:]), ("24 tuyến đầu", "24 tuyến còn lại")):
        vals = [r["reduction_pct"] for r in part][::-1]
        y = np.arange(len(part))
        ax.barh(y, vals, color=C_MODEL, height=0.72)
        ax.set_yticks(y, [r["route"] for r in part][::-1])
        ax.set_xlim(0, xmax)
        ax.set_title(title, fontsize=11)
        ax.set_xlabel("Mức giảm MAE so với baseline (%)")
        ax.grid(axis="x", color="#dddddd", linewidth=0.6)
        ax.set_axisbelow(True)
        for yi, v in zip(y, vals):
            ax.text(v + xmax * 0.012, yi, f"{v:.1f}%", va="center", fontsize=8)
    fig.suptitle("Mức giảm MAE theo từng tuyến (48 tuyến, tập đánh giá đã lưu)", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return rows


# MedAE tại ba bin, ghi trong docs/bao-cao/kiem-chung/evidence/ETA-03.original-run-log.json.
BINS = [
    {"minutes_approx": 1, "bin_start_s": 30, "bin_end_s": 60, "bin_center_s": 45,
     "n": 123053, "baseline_medae_s": 47.3, "model_medae_s": 15.6},
    {"minutes_approx": 5, "bin_start_s": 270, "bin_end_s": 300, "bin_center_s": 285,
     "n": 117358, "baseline_medae_s": 53.1, "model_medae_s": 39.1},
    {"minutes_approx": 10, "bin_start_s": 570, "bin_end_s": 600, "bin_center_s": 585,
     "n": 108252, "baseline_medae_s": 67.3, "model_medae_s": 57.4},
]


def fig_eta_convergence(out_path, bins_path):
    """Grouped bars of recorded MedAE at three bins; export the plotted aggregates."""
    bins_path.parent.mkdir(parents=True, exist_ok=True)
    bins_path.write_text(json.dumps({
        "source": "docs/bao-cao/kiem-chung/evidence/ETA-03.original-run-log.json",
        "metric": "median_absolute_error_seconds", "bin_width_s": 30, "bins": BINS,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    x = np.arange(len(BINS))
    fig, ax = plt.subplots(figsize=(9.2, 5.6))
    w = 0.36
    ax.bar(x - w / 2, [b["baseline_medae_s"] for b in BINS], w,
           label="Gold Baseline", color=C_BASE)
    ax.bar(x + w / 2, [b["model_medae_s"] for b in BINS], w,
           label="causal_eta_v3", color=C_MODEL)
    labels = [f"~{b['minutes_approx']} phút\n{b['bin_start_s']}–{b['bin_end_s']} s\n"
              f"(n={b['n']:,})".replace(",", ".") for b in BINS]
    ax.set_xticks(x, labels)
    ax.set_ylabel("Sai số tuyệt đối trung vị (giây)")
    ax.set_ylim(0, 80)
    ax.grid(axis="y", color="#dddddd", linewidth=0.6)
    ax.set_axisbelow(True)
    for i, b in enumerate(BINS):
        ax.text(i - w / 2, b["baseline_medae_s"] + 1.2, f"{b['baseline_medae_s']:.1f}",
                ha="center", fontsize=9)
        ax.text(i + w / 2, b["model_medae_s"] + 1.2, f"{b['model_medae_s']:.1f}",
                ha="center", fontsize=9)
    ax.set_title("Sai số trung vị tại ba mốc thời gian còn lại", fontsize=13)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return BINS


def main():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    eval_ = data["evaluation"]
    OUT.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)

    f1 = OUT / "fig_eta_horizon_incident.png"
    f2 = OUT / "fig_eta_per_route_48.png"
    f3 = OUT / "fig_eta_convergence_test.png"
    fig_horizon_incident(eval_, f1)
    rows = fig_per_route(eval_, f2, EVIDENCE / "per_route.csv")
    bins = fig_eta_convergence(f3, EVIDENCE / "eta03_bins.json")

    print("MANIFEST:", MANIFEST)
    print("routes:", len(rows), "| model<baseline:", sum(1 for r in rows if r["delta_s"] < 0))
    print("bins:", [(b["bin_center_s"], b["model_medae_s"], b["baseline_medae_s"]) for b in bins])
    for p in (f1, f2, f3, EVIDENCE / "per_route.csv", EVIDENCE / "eta03_bins.json"):
        print(f"WROTE {p} ({p.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()