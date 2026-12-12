#!/usr/bin/env python3
"""CAPSARII: Kernel Ridge Regression — krr_m0 (Composito Lin8 + RBF4)
su dataset wearable (HR + BR + ACC, 110 righe, 16 soggetti), validato con Leave-One-Subject-Out (LOSO).

Modello:
  - krr_m0: KernelRidge(alpha=0.10) con kernel composito
            0.05 * (X@Y.T + 1) + exp(-0.20 * ||X_core - Y_core||^2), soluzione analitica chiusa.
  - Output -> python/results/modelli/krr_m0/

Uso:
  python python/modelli/kernel_ridge.py
"""
import csv
import math
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.impute import SimpleImputer
from sklearn.kernel_ridge import KernelRidge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.preprocessing import StandardScaler

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = PROJECT_ROOT / "results" / "dataset_borg_wearable.csv"
OUT_DIR = PROJECT_ROOT / "results" / "modelli" / "krr_m0"

FEATURES = [
    "hr_pct_max",
    "hr_cum_mean_bpm",
    "br_mean_rpm",
    "delta_br_from_w1",
    "cardio_resp_load",
    "acc_std_mean",
    "minute_nominal",
    "sex_num",
]
CORE_IDX = [0, 1, 2, 7]

W_LIN = 0.05
GAMMA = 0.20
ALPHA = 0.10


def lin8_rbf4_kernel(A, B):
    lin = W_LIN * (A @ B.T + 1.0)
    Ac = A[:, CORE_IDX]
    Bc = B[:, CORE_IDX]
    sq = np.sum(Ac ** 2, axis=1)[:, None] + np.sum(Bc ** 2, axis=1)[None, :] - 2.0 * (Ac @ Bc.T)
    return lin + np.exp(-GAMMA * np.maximum(sq, 0.0))


def load_data(csv_path):
    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("ml_ready_hr_br_acc") != "True":
                continue
            rows.append(r)

    X = np.full((len(rows), len(FEATURES)), np.nan, dtype=np.float64)
    for i, r in enumerate(rows):
        for j, fn in enumerate(FEATURES):
            v = (r.get(fn) or "").strip()
            if v != "":
                X[i, j] = float(v)

    y = np.array([float(r["borg_cr10"]) for r in rows], dtype=np.float64)
    groups = np.array([r["subject"] for r in rows])
    protocols = np.array([r["protocol"] for r in rows])
    return rows, X, y, groups, protocols


def metrics_dict(y_true, y_pred):
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))
    sp = float(spearmanr(y_true, y_pred).statistic) if (np.std(y_pred) > 1e-9 and np.std(y_true) > 1e-9) else math.nan
    pr = float(np.corrcoef(y_true, y_pred)[0, 1]) if (np.std(y_pred) > 1e-9 and np.std(y_true) > 1e-9) else math.nan
    return {"mae": mae, "rmse": rmse, "r2": r2, "spearman": sp, "pearson": pr}


def fmt_m(label, m):
    sp = f"{m['spearman']:+.3f}" if math.isfinite(m["spearman"]) else "  ND  "
    pr = f"{m['pearson']:+.3f}" if math.isfinite(m["pearson"]) else "  ND  "
    return f"  {label:36s} | MAE={m['mae']:.3f} | RMSE={m['rmse']:.3f} | R2={m['r2']:+.3f} | Spearman={sp} | Pearson={pr}"


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows, X, y, groups, protocols = load_data(DATASET_CSV)

    logo = LeaveOneGroupOut()
    p_dum = np.empty_like(y)
    p_krr = np.empty_like(y)
    tr_maes = []

    for tr, te in logo.split(X, y, groups):
        dum = DummyRegressor(strategy="mean")
        dum.fit(X[tr], y[tr])
        p_dum[te] = dum.predict(X[te])

        imp = SimpleImputer(strategy="median")
        sc = StandardScaler()
        Xtr = sc.fit_transform(imp.fit_transform(X[tr]))
        Xte = sc.transform(imp.transform(X[te]))

        K_tr = lin8_rbf4_kernel(Xtr, Xtr)
        K_te = lin8_rbf4_kernel(Xte, Xtr)
        krr = KernelRidge(alpha=ALPHA, kernel="precomputed")
        krr.fit(K_tr, y[tr])

        tr_maes.append(mean_absolute_error(y[tr], np.clip(krr.predict(K_tr), 0.0, 10.0)))
        p_krr[te] = np.clip(krr.predict(K_te), 0.0, 10.0)

    m_dum = metrics_dict(y, p_dum)
    m_krr = metrics_dict(y, p_krr)
    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    m_wf = metrics_dict(y[wf_mask], p_krr[wf_mask])
    m_pl = metrics_dict(y[pl_mask], p_krr[pl_mask])

    mae_low = float(mean_absolute_error(y[y <= 1], p_krr[y <= 1]))
    mae_mid = float(mean_absolute_error(y[(y >= 2) & (y <= 5)], p_krr[(y >= 2) & (y <= 5)]))
    mae_hi = float(mean_absolute_error(y[y >= 6], p_krr[y >= 6]))

    subj_list = sorted(set(groups), key=lambda s: int(s[1:]))
    subj_rows = []
    for s in subj_list:
        m = groups == s
        subj_rows.append({
            "subject": s,
            "protocol": protocols[m][0],
            "n_windows": int(np.sum(m)),
            "borg_mean": round(float(np.mean(y[m])), 2),
            "mae_dummy": round(float(mean_absolute_error(y[m], p_dum[m])), 3),
            "mae_krr_m0": round(float(mean_absolute_error(y[m], p_krr[m])), 3),
        })
    write_csv(OUT_DIR / "risultati_per_soggetto.csv", subj_rows)

    write_csv(OUT_DIR / "predizioni_loso.csv", [
        {
            "subject": r["subject"],
            "protocol": r["protocol"],
            "window_active": r["window_active"],
            "minute_nominal": r["minute_nominal"],
            "borg_reale": round(float(y[i]), 2),
            "borg_pred_dummy": round(float(p_dum[i]), 3),
            "borg_pred_krr_m0": round(float(p_krr[i]), 3),
            "errore_abs_krr_m0": round(abs(float(y[i] - p_krr[i])), 3),
        }
        for i, r in enumerate(rows)
    ])

    rep_lines = [
        f"CAPSARII | KERNEL RIDGE REGRESSION — krr_m0 (Composito Lin8+RBF4, {len(FEATURES)} FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_list)} (Warfighter: {int(np.sum(wf_mask))}, Pilot: {int(np.sum(pl_mask))})",
        f"Feature ({len(FEATURES)}): {', '.join(FEATURES)}",
        f"Configurazione: KernelRidge(alpha={ALPHA}) con kernel {W_LIN}*(X@Y.T+1) + exp(-{GAMMA}*||X_core-Y_core||^2)",
        f"Train MAE medio: {float(np.mean(tr_maes)):.3f} | Range predizioni LOSO: [{p_krr.min():.2f}, {p_krr.max():.2f}] (Reale: [{y.min():.1f}, {y.max():.1f}])",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m("krr_m0 — Kernel Ridge Lin8+RBF4", m_krr),
        "",
        "--- Dettaglio per Protocollo (krr_m0) ---",
        fmt_m(f"Warfighter ({len(set(groups[wf_mask]))} sogg.)", m_wf),
        fmt_m(f"Pilot ({len(set(groups[pl_mask]))} sogg.)", m_pl),
        "",
        "--- Errore MAE per Fascia di Fatica (krr_m0) ---",
        f"  Bassa (0-1, n={int(np.sum(y <= 1)):2d})  : MAE = {mae_low:.3f}",
        f"  Media (2-5, n={int(np.sum((y >= 2) & (y <= 5))):2d})  : MAE = {mae_mid:.3f}",
        f"  Alta  (6-8, n={int(np.sum(y >= 6)):2d})  : MAE = {mae_hi:.3f}",
        "",
        "--- MAE per singolo soggetto ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'BorgM':>5s} {'Dummy':>6s} {'KRR0':>6s}",
    ] + [
        f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['borg_mean']:5.2f} "
        f"{sr['mae_dummy']:6.2f} {sr['mae_krr_m0']:6.2f}"
        for sr in subj_rows
    ]
    (OUT_DIR / "report_krr_m0.txt").write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    # Plot 2 pannelli
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.0, 1.25]})
    xl = np.linspace(0, 9, 100)
    ax1.fill_between(xl, np.clip(xl - 1, 0, 10), np.clip(xl + 1, 0, 10), color="#E0F2FE", alpha=0.8, label="Banda ±1 punto Borg")
    ax1.plot(xl, xl, color="#334155", ls="--", lw=1.1, label="Ideale (y = x)")
    ax1.scatter(y[wf_mask], p_krr[wf_mask], s=42, color="#1B365D", alpha=0.85, edgecolors="white", lw=0.4, label="Warfighter")
    ax1.scatter(y[pl_mask], p_krr[pl_mask], s=42, color="#D4882A", alpha=0.88, edgecolors="white", lw=0.4, marker="s", label="Pilot")
    ax1.set_xlim(-0.4, 8.8); ax1.set_ylim(-0.4, 8.8)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold"); ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"krr_m0 — Kernel Ridge Composito Lin8+RBF4 (8 feat)\n"
        f"MAE={m_krr['mae']:.2f} | RMSE={m_krr['rmse']:.2f} | R²={m_krr['r2']:.2f} | ρ={m_krr['spearman']:.2f} | r={m_krr['pearson']:.2f}",
        fontweight="bold", color="#1B365D",
    )
    ax1.grid(ls="--", lw=0.4, alpha=0.5); ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.5)
    ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False)

    xs = np.arange(len(subj_rows)); bw = 0.36
    ax2.bar(xs - bw / 2, [r["mae_dummy"] for r in subj_rows], bw, color="#CBD5E1", label=f"Dummy (MAE={m_dum['mae']:.2f})")
    ax2.bar(xs + bw / 2, [r["mae_krr_m0"] for r in subj_rows], bw, color="#0369A1", label=f"krr_m0 (MAE={m_krr['mae']:.2f})")
    ax2.axhline(m_krr["mae"], color="#0369A1", ls="--", lw=0.9, alpha=0.75)
    ax2.set_xticks(xs); ax2.set_xticklabels([r["subject"] for r in subj_rows], fontweight="bold", rotation=35)
    ax2.set_ylabel("MAE (punti Borg CR10)", fontweight="bold")
    ax2.set_title("krr_m0 — MAE per soggetto (LOSO)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5); ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)

    fig.suptitle("CAPSARII — Kernel Ridge Regression · krr_m0 (Composito Lin8+RBF4)", fontsize=12.2, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "validazione_krr_m0.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    print("CAPSARII | KERNEL RIDGE REGRESSION (LOSO — 110 righe, 16 soggetti)")
    print(fmt_m("Baseline Dummy (media)", m_dum))
    print(fmt_m("krr_m0 — Kernel Ridge Lin8+RBF4", m_krr) + f" | range=[{p_krr.min():.1f},{p_krr.max():.1f}]")
    print(f"  Warfighter MAE={m_wf['mae']:.3f} | Pilot MAE={m_pl['mae']:.3f} -> {OUT_DIR}")


if __name__ == "__main__":
    main()
