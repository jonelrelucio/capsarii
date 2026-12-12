#!/usr/bin/env python3
"""CAPSARII: Griglia comparativa (2x3) dei plot Reale vs Predetto (LOSO)
del miglior modello di ciascuna delle 6 famiglie valutate sugli stessi 16 soggetti / 110 finestre.

Output:
  python/results/modelli/confronto/confronto_famiglie_modelli.png

Uso:
  python python/modelli/confronto_modelli.py
"""
import csv
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_ROOT = PROJECT_ROOT / "results" / "modelli"
OUT_DIR = MODELS_ROOT / "confronto"
OUT_PNG = OUT_DIR / "confronto_famiglie_modelli.png"

SPECS = [
    ("1. ensemble_m0", "SVR + GPR + EMA causale", "ensemble_m0", "borg_pred_ensemble", "std_pred_gpr", "#EDE9FE"),
    ("2. svm_m6", "SVR Composito Lin8+RBF4", "svm_m6", "borg_pred_svr_rbf", None, "#E6F4F1"),
    ("3. krr_m0", "Kernel Ridge Lin8+RBF4", "krr_m0", "borg_pred_krr_m0", None, "#E0F2FE"),
    ("4. linear_m0", "Lineare Lasso (13 termini)", "linear_m0", "borg_pred_linear_m0", None, "#FEF3C7"),
    ("5. gpr_m0", "GPR DotProduct + RBF ARD", "gpr_m0", "borg_pred_gpr", "std_pred_gpr", "#CCFBF1"),
    ("6. rf_m0", "Random Forest (300 alberi)", "rf_m0", "borg_pred_rf_m0", None, "#DCFCE7"),
]


def load_preds(folder, pred_col, std_col):
    path = MODELS_ROOT / folder / "predizioni_loso.csv"
    rows = list(csv.DictReader(path.open("r", encoding="utf-8", newline="")))
    y = np.array([float(r["borg_reale"]) for r in rows], dtype=np.float64)
    p = np.array([float(r[pred_col]) for r in rows], dtype=np.float64)
    sd = np.array([float(r[std_col]) for r in rows], dtype=np.float64) if std_col else None
    prot = np.array([r["protocol"] for r in rows])
    return y, p, sd, prot


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(2, 3, figsize=(16.2, 10.2), sharex=True, sharey=True)
    xl = np.linspace(0, 9, 100)

    for idx, (ax, (title, sub, folder, pcol, scol, band_col)) in enumerate(zip(axes.flat, SPECS)):
        y, p, sd, prot = load_preds(folder, pcol, scol)
        wf = prot == "Warfighter"
        pl = prot == "Pilot"

        mae = mean_absolute_error(y, p)
        rmse = root_mean_squared_error(y, p)
        r2 = r2_score(y, p)
        sp = float(spearmanr(y, p).statistic)
        pr = float(np.corrcoef(y, p)[0, 1])

        ax.fill_between(xl, np.clip(xl - 1, 0, 10), np.clip(xl + 1, 0, 10),
                        color=band_col, alpha=0.80, label="Banda ±1 punto Borg")
        ax.plot(xl, xl, color="#334155", ls="--", lw=1.15, label="Ideale (y = x)")

        if sd is not None:
            ax.errorbar(y[wf], p[wf], yerr=sd[wf], fmt="none", ecolor="#1B365D", elinewidth=0.65, alpha=0.18, zorder=2)
            ax.errorbar(y[pl], p[pl], yerr=sd[pl], fmt="none", ecolor="#D4882A", elinewidth=0.65, alpha=0.22, zorder=2)

        ax.scatter(y[wf], p[wf], s=40, color="#1B365D", alpha=0.86, edgecolors="white", lw=0.45,
                   label="Warfighter (10 sogg.)", zorder=3)
        ax.scatter(y[pl], p[pl], s=40, color="#D4882A", marker="s", alpha=0.88, edgecolors="white", lw=0.45,
                   label="Pilot (6 sogg.)", zorder=3)

        ax.set_xlim(-0.4, 8.8)
        ax.set_ylim(-0.4, 8.8)
        ax.set_xticks(range(0, 9, 2))
        ax.set_yticks(range(0, 9, 2))
        ax.grid(True, ls="--", lw=0.4, alpha=0.5)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        ax.set_title(
            f"{title} — {sub}\n"
            f"MAE={mae:.2f} | RMSE={rmse:.2f} | R²={r2:+.2f} | ρ={sp:.2f} | r={pr:.2f}",
            fontsize=10.2, fontweight="bold", color="#1B365D", pad=8,
        )

        if idx >= 3:
            ax.set_xlabel("Borg CR10 Reale", fontweight="bold", fontsize=10)
        if idx % 3 == 0:
            ax.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold", fontsize=10)

    # Legenda unica pulita in alto
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(
        handles, labels,
        loc="upper center", bbox_to_anchor=(0.5, 0.965),
        ncol=4, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.8,
    )
    fig.suptitle(
        "CAPSARII — Confronto Miglior Modello per Famiglia (LOSO · 16 soggetti, 110 finestre, 8 feature wearable)",
        fontsize=13.5, fontweight="bold", color="#1B365D", y=0.995,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(OUT_PNG, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Salvato -> {OUT_PNG}")


if __name__ == "__main__":
    main()
