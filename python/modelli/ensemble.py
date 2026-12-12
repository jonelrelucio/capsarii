#!/usr/bin/env python3
"""CAPSARII: Ensemble SVR (svm_m6) + GPR (gpr_m0) + filtro EMA causale
su dataset wearable (HR + BR + ACC, 110 righe, 16 soggetti), validato con Leave-One-Subject-Out (LOSO).

Modello:
  - ensemble_m0: 0.75 * SVR(Lin8+RBF4, C=2.0, eps=0.15)
               + 0.25 * GPR(DotProduct + RBF ARD(1.2..50), alpha=0.30)
               + filtro temporale EMA causale (beta=0.75) sulle finestre del soggetto di test,
               + incertezza predittiva (+/-1 sigma) dalla componente GPR.
  - Output -> python/results/modelli/ensemble_m0/

Uso:
  python python/modelli/ensemble.py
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
from sklearn.svm import SVR

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore", category=ConvergenceWarning)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = PROJECT_ROOT / "results" / "dataset_borg_wearable.csv"
OUT_DIR = PROJECT_ROOT / "results" / "modelli" / "ensemble_m0"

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
CORE_IDX = [0, 1, 2, 7]  # hr_pct_max, hr_cum_mean_bpm, br_mean_rpm, sex_num

W_SVM = 0.75
W_GPR = 0.25
EMA_BETA = 0.75
GPR_ALPHA = 0.30
GPR_LS_BOUNDS = (1.2, 50.0)


def make_lin8_rbf4_kernel(w_lin=0.05, gamma=0.2):
    def kernel(A, B):
        lin = w_lin * (A @ B.T + 1.0)
        Ac = A[:, CORE_IDX]
        Bc = B[:, CORE_IDX]
        sq = np.sum(Ac ** 2, axis=1)[:, None] + np.sum(Bc ** 2, axis=1)[None, :] - 2.0 * (Ac @ Bc.T)
        return lin + np.exp(-gamma * np.maximum(sq, 0.0))
    return kernel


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
    minutes = np.array([float(r["minute_nominal"]) for r in rows], dtype=np.float64)
    return rows, X, y, groups, protocols, minutes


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


def apply_causal_ema_subject(preds_subj, minutes_subj, beta):
    """Applica filtro EMA strettamente causale (solo passato e presente) in ordine temporale."""
    order = np.argsort(minutes_subj)
    out = np.empty_like(preds_subj)
    prev = None
    for idx in order:
        prev = float(preds_subj[idx]) if prev is None else beta * float(preds_subj[idx]) + (1.0 - beta) * prev
        out[idx] = prev
    return out


def run_loso_ensemble(X, y, groups, minutes):
    logo = LeaveOneGroupOut()
    p_dum = np.empty_like(y)
    p_svm = np.empty_like(y)
    p_gpr = np.empty_like(y)
    sd_gpr = np.empty_like(y)
    p_blend = np.empty_like(y)
    p_ens = np.empty_like(y)

    svm_kern = make_lin8_rbf4_kernel(w_lin=0.05, gamma=0.2)

    for tr, te in logo.split(X, y, groups):
        # Dummy
        dum = DummyRegressor(strategy="mean")
        dum.fit(X[tr], y[tr])
        p_dum[te] = dum.predict(X[te])

        # Preprocessing rigorosamente dentro al fold di training
        imp = SimpleImputer(strategy="median")
        sc = StandardScaler()
        Xtr = sc.fit_transform(imp.fit_transform(X[tr]))
        Xte = sc.transform(imp.transform(X[te]))

        # 1) SVR Composito Lin8+RBF4 (svm_m6)
        svr = SVR(kernel=svm_kern, C=2.0, epsilon=0.15)
        svr.fit(Xtr, y[tr])
        mu_svm = np.clip(svr.predict(Xte), 0.0, 10.0)

        # 2) GPR DotProduct + RBF ARD (gpr_m0)
        gpr_kernel = (
            C(0.5, (1e-3, 1e3)) * DotProduct(sigma_0=1.0, sigma_0_bounds=(1e-3, 1e3))
            + C(1.0, (1e-3, 1e3)) * RBF(length_scale=np.full(Xtr.shape[1], 2.0), length_scale_bounds=GPR_LS_BOUNDS)
        )
        gpr = GaussianProcessRegressor(
            kernel=gpr_kernel,
            alpha=GPR_ALPHA,
            normalize_y=True,
            n_restarts_optimizer=3,
            random_state=42,
        )
        gpr.fit(Xtr, y[tr])
        mu_gpr, sd_latent = gpr.predict(Xte, return_std=True)
        mu_gpr = np.clip(mu_gpr, 0.0, 10.0)
        sd_obs = np.sqrt(sd_latent ** 2 + GPR_ALPHA * (float(np.std(y[tr])) ** 2))

        # 3) Blending 75/25 + EMA causale (beta=0.75)
        blend = np.clip(W_SVM * mu_svm + W_GPR * mu_gpr, 0.0, 10.0)
        ens = np.clip(apply_causal_ema_subject(blend, minutes[te], EMA_BETA), 0.0, 10.0)

        p_svm[te] = mu_svm
        p_gpr[te] = mu_gpr
        sd_gpr[te] = sd_obs
        p_blend[te] = blend
        p_ens[te] = ens

    return p_dum, p_svm, p_gpr, sd_gpr, p_blend, p_ens


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows, X, y, groups, protocols, minutes = load_data(DATASET_CSV)

    p_dum, p_svm, p_gpr, sd_gpr, p_blend, p_ens = run_loso_ensemble(X, y, groups, minutes)

    m_dum = metrics_dict(y, p_dum)
    m_gpr = metrics_dict(y, p_gpr)
    m_svm = metrics_dict(y, p_svm)
    m_blend = metrics_dict(y, p_blend)
    m_ens = metrics_dict(y, p_ens)

    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    m_wf = metrics_dict(y[wf_mask], p_ens[wf_mask])
    m_pl = metrics_dict(y[pl_mask], p_ens[pl_mask])

    mae_low = float(mean_absolute_error(y[y <= 1], p_ens[y <= 1]))
    mae_mid = float(mean_absolute_error(y[(y >= 2) & (y <= 5)], p_ens[(y >= 2) & (y <= 5)]))
    mae_hi = float(mean_absolute_error(y[y >= 6], p_ens[y >= 6]))
    cov_1s = 100.0 * float(np.mean(np.abs(y - p_ens) <= sd_gpr))
    cov_2s = 100.0 * float(np.mean(np.abs(y - p_ens) <= 2.0 * sd_gpr))
    corr_sg = float(np.corrcoef(p_svm, p_gpr)[0, 1])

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
            "mae_svm_m6": round(float(mean_absolute_error(y[m], p_svm[m])), 3),
            "mae_gpr_m0": round(float(mean_absolute_error(y[m], p_gpr[m])), 3),
            "mae_ensemble": round(float(mean_absolute_error(y[m], p_ens[m])), 3),
        })
    write_csv(OUT_DIR / "risultati_per_soggetto.csv", subj_rows)

    pred_rows = []
    for i, r in enumerate(rows):
        err = abs(float(y[i]) - float(p_ens[i]))
        pred_rows.append({
            "subject": r["subject"],
            "protocol": r["protocol"],
            "window_active": r["window_active"],
            "minute_nominal": r["minute_nominal"],
            "borg_reale": round(float(y[i]), 2),
            "borg_pred_dummy": round(float(p_dum[i]), 3),
            "borg_pred_svm_m6": round(float(p_svm[i]), 3),
            "borg_pred_gpr_m0": round(float(p_gpr[i]), 3),
            "borg_pred_blend_raw": round(float(p_blend[i]), 3),
            "borg_pred_ensemble": round(float(p_ens[i]), 3),
            "std_pred_gpr": round(float(sd_gpr[i]), 3),
            "errore_abs_ensemble": round(err, 3),
            "entro_1sigma": bool(err <= float(sd_gpr[i])),
        })
    write_csv(OUT_DIR / "predizioni_loso.csv", pred_rows)

    rep_lines = [
        f"CAPSARII | ENSEMBLE — ensemble_m0 (0.75*svm_m6 + 0.25*gpr_m0 + EMA causale 0.75, {len(FEATURES)} FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_list)} (Warfighter: {int(np.sum(wf_mask))}, Pilot: {int(np.sum(pl_mask))})",
        f"Feature ({len(FEATURES)}): {', '.join(FEATURES)}",
        f"Componenti: {W_SVM:.2f} * SVR(Lin8+RBF4, C=2.0, eps=0.15) + {W_GPR:.2f} * GPR(DotProduct+RBF ARD(1.2..50), alpha=0.30)",
        f"Filtro temporale: EMA strettamente causale (beta={EMA_BETA:.2f}) in ordine cronologico per soggetto di test.",
        f"Correlazione tra predizioni svm_m6 e gpr_m0: r = {corr_sg:.3f}",
        f"Range predizioni LOSO: [{p_ens.min():.2f}, {p_ens.max():.2f}] (Reale: [{y.min():.1f}, {y.max():.1f}])",
        f"Incertezza predittiva (da GPR): entro +/-1 sigma = {cov_1s:.1f}% | entro +/-2 sigma = {cov_2s:.1f}%",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m("gpr_m0 — GPR Dot+RBF ARD", m_gpr),
        fmt_m("svm_m6 — SVR Lin8+RBF4", m_svm),
        fmt_m("Blend 75/25 grezzo (senza EMA)", m_blend),
        fmt_m("ensemble_m0 (75/25 + EMA causale)", m_ens),
        "",
        "--- Dettaglio per Protocollo (ensemble_m0) ---",
        fmt_m(f"Warfighter ({len(set(groups[wf_mask]))} sogg.)", m_wf),
        fmt_m(f"Pilot ({len(set(groups[pl_mask]))} sogg.)", m_pl),
        "",
        "--- Errore MAE per Fascia di Fatica (ensemble_m0) ---",
        f"  Bassa (0-1, n={int(np.sum(y <= 1)):2d})  : MAE = {mae_low:.3f}",
        f"  Media (2-5, n={int(np.sum((y >= 2) & (y <= 5))):2d})  : MAE = {mae_mid:.3f}",
        f"  Alta  (6-8, n={int(np.sum(y >= 6)):2d})  : MAE = {mae_hi:.3f}",
        "",
        "--- MAE per singolo soggetto ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'BorgM':>5s} {'Dummy':>6s} {'SVM6':>6s} {'GPR0':>6s} {'ENS0':>6s}",
    ] + [
        f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['borg_mean']:5.2f} "
        f"{sr['mae_dummy']:6.2f} {sr['mae_svm_m6']:6.2f} {sr['mae_gpr_m0']:6.2f} {sr['mae_ensemble']:6.2f}"
        for sr in subj_rows
    ]
    (OUT_DIR / "report_ensemble_m0.txt").write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    # Grafico 2 pannelli (coerente con svm_m6 e gpr_m0 + barre +/-1 sigma da GPR)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.05, 1.25]})

    grid_x = np.linspace(0, 9, 100)
    ax1.fill_between(grid_x, np.clip(grid_x - 1, 0, 10), np.clip(grid_x + 1, 0, 10),
                     color="#4F46E5", alpha=0.09, label="Banda ±1 punto Borg")
    ax1.plot(grid_x, grid_x, "--", color="#1B365D", lw=1.2, label="Ideale (y = x)")

    ax1.errorbar(y[wf_mask], p_ens[wf_mask], yerr=sd_gpr[wf_mask], fmt="none",
                 ecolor="#1B365D", elinewidth=0.7, alpha=0.20, zorder=2)
    ax1.errorbar(y[pl_mask], p_ens[pl_mask], yerr=sd_gpr[pl_mask], fmt="none",
                 ecolor="#D4882A", elinewidth=0.7, alpha=0.25, zorder=2)

    ax1.scatter(y[wf_mask], p_ens[wf_mask], s=44, color="#1B365D", alpha=0.88,
                edgecolors="white", lw=0.5, label="Warfighter (±1σ GPR)", zorder=3)
    ax1.scatter(y[pl_mask], p_ens[pl_mask], s=44, color="#D4882A", marker="s", alpha=0.90,
                edgecolors="white", lw=0.5, label="Pilot (±1σ GPR)", zorder=3)

    ax1.set_xlim(-0.4, 8.9)
    ax1.set_ylim(-0.4, 8.9)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold")
    ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"ensemble_m0 — 75% svm_m6 + 25% gpr_m0 + EMA(0.75)\n"
        f"MAE={m_ens['mae']:.2f} | RMSE={m_ens['rmse']:.2f} | R²={m_ens['r2']:.2f} | ρ={m_ens['spearman']:.2f} | r={m_ens['pearson']:.2f}",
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
    ax2.bar(xs + bw / 2, [r["mae_ensemble"] for r in subj_rows], bw, color="#4338CA",
            label=f"ensemble_m0 (MAE={m_ens['mae']:.2f})")
    ax2.axhline(m_ens["mae"], color="#4338CA", ls="--", lw=0.9, alpha=0.75)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([r["subject"] for r in subj_rows], fontweight="bold", rotation=35)
    ax2.set_ylabel("MAE (punti Borg CR10)", fontweight="bold")
    ax2.set_title("ensemble_m0 — MAE per soggetto (LOSO)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5)
    ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle("CAPSARII — Ensemble SVR + GPR · ensemble_m0 (75% svm_m6 + 25% gpr_m0 + EMA causale)",
                 fontsize=12.0, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "validazione_ensemble_m0.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    print("CAPSARII | ENSEMBLE SVR + GPR (LOSO — 110 righe, 16 soggetti)")
    print(fmt_m("Baseline Dummy (media)", m_dum))
    print(fmt_m("gpr_m0 — GPR Dot+RBF ARD", m_gpr))
    print(fmt_m("svm_m6 — SVR Lin8+RBF4", m_svm))
    print(fmt_m("Blend 75/25 grezzo (senza EMA)", m_blend))
    print(fmt_m("ensemble_m0 (75/25 + EMA causale)", m_ens) + f" | range=[{p_ens.min():.1f},{p_ens.max():.1f}]")
    print(f"  Warfighter MAE={m_wf['mae']:.3f} (R2={m_wf['r2']:+.3f}) | Pilot MAE={m_pl['mae']:.3f} (R2={m_pl['r2']:+.3f})")
    print(f"  Incertezza (da GPR): 1-sigma={cov_1s:.1f}% | 2-sigma={cov_2s:.1f}%")
    print(f"  -> {OUT_DIR}")


if __name__ == "__main__":
    main()
