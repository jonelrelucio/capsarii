#!/usr/bin/env python3
"""CAPSARII: Gaussian Process Regression (GPR) su dataset wearable (HR + BR + ACC, 110 righe, 16 soggetti),
validato con Leave-One-Subject-Out (LOSO).

Modello:
  - gpr_m0: GPR con kernel composito DotProduct (trend lineare globale) + RBF ARD vincolato
            (residui non lineari con selezione automatica della rilevanza delle feature),
            alpha = 0.30 (rumore inter-soggetto su scala Borg), normalize_y = True.
  - Output -> python/results/modelli/gpr_m0/

Uso:
  python python/modelli/gaussian_process_regression.py
"""
import csv
import math
import warnings
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel as C, DotProduct, RBF
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.preprocessing import StandardScaler

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore", category=ConvergenceWarning)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = PROJECT_ROOT / "results" / "dataset_borg_wearable.csv"
OUT_DIR = PROJECT_ROOT / "results" / "modelli" / "gpr_m0"

# Stesse 8 feature wearable selezionate (confronto diretto 1-a-1 con SVM M1 / M3 / M5)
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

ALPHA_NOISE = 0.30
LS_BOUNDS = (1.2, 50.0)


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
    return f"  {label:32s} | MAE={m['mae']:.3f} | RMSE={m['rmse']:.3f} | R2={m['r2']:+.3f} | Spearman={sp} | Pearson={pr}"


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def run_loso_dummy(X, y, groups):
    logo = LeaveOneGroupOut()
    preds = np.empty_like(y)
    for tr, te in logo.split(X, y, groups):
        dum = DummyRegressor(strategy="mean")
        dum.fit(X[tr], y[tr])
        preds[te] = dum.predict(X[te])
    return preds


def run_loso_gpr(X, y, groups):
    logo = LeaveOneGroupOut()
    preds = np.empty_like(y)
    stds_tot = np.empty_like(y)
    ls_folds = []

    for tr, te in logo.split(X, y, groups):
        imp = SimpleImputer(strategy="median")
        sc = StandardScaler()
        Xtr = sc.fit_transform(imp.fit_transform(X[tr]))
        Xte = sc.transform(imp.transform(X[te]))

        kernel = (
            C(0.5, (1e-3, 1e3)) * DotProduct(sigma_0=1.0, sigma_0_bounds=(1e-3, 1e3))
            + C(1.0, (1e-3, 1e3)) * RBF(length_scale=np.full(Xtr.shape[1], 2.0), length_scale_bounds=LS_BOUNDS)
        )
        gpr = GaussianProcessRegressor(
            kernel=kernel,
            alpha=ALPHA_NOISE,
            normalize_y=True,
            n_restarts_optimizer=3,
            random_state=42,
        )
        gpr.fit(Xtr, y[tr])
        mu, sd_latent = gpr.predict(Xte, return_std=True)
        # Deviazione standard predittiva totale (incertezza epistemica + rumore osservativo)
        sd_obs = np.sqrt(sd_latent ** 2 + ALPHA_NOISE * (float(np.std(y[tr])) ** 2))
        preds[te] = np.clip(mu, 0.0, 10.0)
        stds_tot[te] = sd_obs

        params = gpr.kernel_.get_params()
        for k, v in params.items():
            if k.endswith("length_scale") and isinstance(v, np.ndarray):
                ls_folds.append(v)

    med_ls = np.median(np.vstack(ls_folds), axis=0)
    return preds, stds_tot, med_ls


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows, X, y, groups, protocols = load_data(DATASET_CSV)

    p_dum = run_loso_dummy(X, y, groups)
    p_gpr, sd_gpr, med_ls = run_loso_gpr(X, y, groups)

    m_dum = metrics_dict(y, p_dum)
    m_gpr = metrics_dict(y, p_gpr)
    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    m_wf = metrics_dict(y[wf_mask], p_gpr[wf_mask])
    m_pl = metrics_dict(y[pl_mask], p_gpr[pl_mask])

    mae_low = float(mean_absolute_error(y[y <= 1], p_gpr[y <= 1]))
    mae_mid = float(mean_absolute_error(y[(y >= 2) & (y <= 5)], p_gpr[(y >= 2) & (y <= 5)]))
    mae_hi = float(mean_absolute_error(y[y >= 6], p_gpr[y >= 6]))
    cov_1s = 100.0 * float(np.mean(np.abs(y - p_gpr) <= sd_gpr))
    cov_2s = 100.0 * float(np.mean(np.abs(y - p_gpr) <= 2.0 * sd_gpr))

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
            "mae_gpr": round(float(mean_absolute_error(y[m], p_gpr[m])), 3),
            "std_mean_gpr": round(float(np.mean(sd_gpr[m])), 3),
        })
    write_csv(OUT_DIR / "risultati_per_soggetto.csv", subj_rows)

    pred_rows = []
    for i, r in enumerate(rows):
        err = abs(float(y[i]) - float(p_gpr[i]))
        pred_rows.append({
            "subject": r["subject"],
            "protocol": r["protocol"],
            "window_active": r["window_active"],
            "minute_nominal": r["minute_nominal"],
            "borg_reale": round(float(y[i]), 2),
            "borg_pred_dummy": round(float(p_dum[i]), 3),
            "borg_pred_gpr": round(float(p_gpr[i]), 3),
            "std_pred_gpr": round(float(sd_gpr[i]), 3),
            "errore_abs_gpr": round(err, 3),
            "entro_1sigma": bool(err <= float(sd_gpr[i])),
        })
    write_csv(OUT_DIR / "predizioni_loso.csv", pred_rows)

    rep_lines = [
        f"CAPSARII | GAUSSIAN PROCESS REGRESSION — gpr_m0 ({len(FEATURES)} FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_list)} (Warfighter: {int(np.sum(wf_mask))}, Pilot: {int(np.sum(pl_mask))})",
        f"Feature ({len(FEATURES)}): {', '.join(FEATURES)}",
        f"Kernel: Constant * DotProduct + Constant * RBF(ARD, length_scale_bounds={LS_BOUNDS}) | alpha={ALPHA_NOISE} | normalize_y=True",
        f"Range predizioni LOSO: [{p_gpr.min():.2f}, {p_gpr.max():.2f}] (Reale: [{y.min():.1f}, {y.max():.1f}])",
        f"Calibrazione incertezza predittiva: entro +/-1 sigma = {cov_1s:.1f}% | entro +/-2 sigma = {cov_2s:.1f}% (media sigma = {sd_gpr.mean():.2f})",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m("gpr_m0 — GPR Dot+RBF ARD (8 feat)", m_gpr),
        "",
        "--- Dettaglio per Protocollo (gpr_m0) ---",
        fmt_m(f"Warfighter ({len(set(groups[wf_mask]))} sogg.)", m_wf),
        fmt_m(f"Pilot ({len(set(groups[pl_mask]))} sogg.)", m_pl),
        "",
        "--- Errore MAE per Fascia di Fatica ---",
        f"  Bassa (0-1, n={int(np.sum(y <= 1)):2d})  : MAE = {mae_low:.3f}",
        f"  Media (2-5, n={int(np.sum((y >= 2) & (y <= 5))):2d})  : MAE = {mae_mid:.3f}",
        f"  Alta  (6-8, n={int(np.sum(y >= 6)):2d})  : MAE = {mae_hi:.3f}",
        "",
        "--- Rilevanza ARD (length_scale mediana sui 16 fold; piu' bassa = piu' non-lineare) ---",
    ] + [
        f"  {fn:20s}: length_scale = {val:5.2f}" for fn, val in sorted(zip(FEATURES, med_ls), key=lambda t: t[1])
    ] + [
        "",
        "--- MAE per singolo soggetto ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'BorgM':>5s} {'Dummy':>6s} {'GPR':>6s} {'StdM':>6s}",
    ] + [
        f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['borg_mean']:5.2f} "
        f"{sr['mae_dummy']:6.2f} {sr['mae_gpr']:6.2f} {sr['std_mean_gpr']:6.2f}"
        for sr in subj_rows
    ]
    (OUT_DIR / "report_gpr_m0.txt").write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    # Grafico 2 pannelli (coerente con svm_m0..m5 + barre incertezza +/-1 sigma)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.05, 1.25]})

    grid_x = np.linspace(0, 9, 100)
    ax1.fill_between(grid_x, np.clip(grid_x - 1, 0, 10), np.clip(grid_x + 1, 0, 10),
                     color="#0F766E", alpha=0.10, label="Banda ±1 punto Borg")
    ax1.plot(grid_x, grid_x, "--", color="#1B365D", lw=1.2, label="Ideale (y = x)")

    # Barre verticali +/-1 sigma leggere dietro ai punti
    ax1.errorbar(y[wf_mask], p_gpr[wf_mask], yerr=sd_gpr[wf_mask], fmt="none",
                 ecolor="#1B365D", elinewidth=0.7, alpha=0.22, zorder=2)
    ax1.errorbar(y[pl_mask], p_gpr[pl_mask], yerr=sd_gpr[pl_mask], fmt="none",
                 ecolor="#D4882A", elinewidth=0.7, alpha=0.28, zorder=2)

    ax1.scatter(y[wf_mask], p_gpr[wf_mask], s=44, color="#1B365D", alpha=0.88,
                edgecolors="white", lw=0.5, label="Warfighter (±1σ)", zorder=3)
    ax1.scatter(y[pl_mask], p_gpr[pl_mask], s=44, color="#D4882A", marker="s", alpha=0.90,
                edgecolors="white", lw=0.5, label="Pilot (±1σ)", zorder=3)

    ax1.set_xlim(-0.4, 8.9)
    ax1.set_ylim(-0.4, 8.9)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold")
    ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"gpr_m0 — GPR DotProduct + RBF ARD (8 feat)\n"
        f"MAE={m_gpr['mae']:.2f} | RMSE={m_gpr['rmse']:.2f} | R²={m_gpr['r2']:.2f} | ρ={m_gpr['spearman']:.2f} | r={m_gpr['pearson']:.2f}",
        fontweight="bold", color="#1B365D",
    )
    ax1.grid(True, ls="--", lw=0.4, alpha=0.5)
    ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    xs = np.arange(len(subj_rows))
    bw = 0.36
    ax2.bar(xs - bw / 2, [r["mae_dummy"] for r in subj_rows], bw, color="#CBD5E1",
            label=f"Dummy (MAE={m_dum['mae']:.2f})")
    ax2.bar(xs + bw / 2, [r["mae_gpr"] for r in subj_rows], bw, color="#0F766E",
            label=f"gpr_m0 GPR (MAE={m_gpr['mae']:.2f})")
    ax2.axhline(m_gpr["mae"], color="#0F766E", ls="--", lw=0.9, alpha=0.75)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([r["subject"] for r in subj_rows], fontweight="bold", rotation=35)
    ax2.set_ylabel("MAE (punti Borg CR10)", fontweight="bold")
    ax2.set_title("gpr_m0 — MAE per soggetto (LOSO)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5)
    ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle("CAPSARII — Gaussian Process Regression · gpr_m0 (DotProduct + RBF ARD)",
                 fontsize=12.2, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "validazione_gpr_m0.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    print("CAPSARII | GAUSSIAN PROCESS REGRESSION (LOSO — 110 righe, 16 soggetti)")
    print(fmt_m("Baseline Dummy (media)", m_dum))
    print(fmt_m("gpr_m0 — Dot+RBF ARD (8 feat)", m_gpr) + f" | range=[{p_gpr.min():.1f},{p_gpr.max():.1f}]")
    print(f"  Warfighter MAE={m_wf['mae']:.3f} (R2={m_wf['r2']:+.3f}) | Pilot MAE={m_pl['mae']:.3f} (R2={m_pl['r2']:+.3f})")
    print(f"  Copertura incertezza: 1-sigma={cov_1s:.1f}% | 2-sigma={cov_2s:.1f}%")
    print(f"  -> {OUT_DIR}")


if __name__ == "__main__":
    main()
