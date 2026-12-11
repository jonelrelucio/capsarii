#!/usr/bin/env python3
"""CAPSARII: modello Support Vector Regression (SVR) — Scenario A (HR + BR + ACC),
solo feature base (senza extra feature), validato con Leave-One-Subject-Out (LOSO).

Caratteristiche metodologiche:
  - Legge python/results/dataset_borg_wearable.csv e seleziona le righe ml_ready_hr_br_acc=True.
  - Usa esclusivamente le 8 feature base wearable (zero colonne COSMED, zero extra feature).
  - Validazione esterna Leave-One-Subject-Out (LOSO): il soggetto di test non compare
    mai nel training, nello scaling o nella selezione degli iperparametri.
  - Tuning interno (nested GroupKFold) per C, epsilon, gamma e kernel (rbf/linear),
    confrontato con SVR fisso e baseline Dummy (media).

Uso:
  python modelli/support_vector_machine.py
"""
import csv
import math
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, GridSearchCV, LeaveOneGroupOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = PROJECT_ROOT / "results" / "dataset_borg_wearable.csv"
OUT_DIR = PROJECT_ROOT / "results" / "modelli" / "svm_scenario_a"

# Le 8 feature base dello Scenario A (senza extra feature)
BASE_FEATURES = [
    "hr_best_mean_bpm",
    "hr_best_slope_bpm_min",
    "rmssd_ms",
    "br_mean_rpm",
    "br_slope_rpm_min",
    "acc_std_mean",
    "minute_nominal",
    "protocol_num",  # 0 = Warfighter, 1 = Pilot
]


def load_scenario_a(csv_path):
    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("ml_ready_hr_br_acc") != "True":
                continue
            r["protocol_num"] = 1.0 if (r.get("protocol") or "").strip().lower() == "pilot" else 0.0
            rows.append(r)

    X = np.full((len(rows), len(BASE_FEATURES)), np.nan, dtype=np.float64)
    y = np.empty(len(rows), dtype=np.float64)
    groups = []
    protocols = []
    for i, r in enumerate(rows):
        y[i] = float(r["borg_cr10"])
        groups.append(r["subject"])
        protocols.append(r["protocol"])
        for j, feat in enumerate(BASE_FEATURES):
            val = r.get(feat, "")
            if val not in ("", None):
                X[i, j] = float(val)
    return rows, X, y, np.array(groups), np.array(protocols)


def metrics_dict(y_true, y_pred):
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))
    sp = float(spearmanr(y_true, y_pred).statistic) if (np.std(y_pred) > 1e-9 and np.std(y_true) > 1e-9) else math.nan
    pr = float(np.corrcoef(y_true, y_pred)[0, 1]) if (np.std(y_pred) > 1e-9 and np.std(y_true) > 1e-9) else math.nan
    return {"mae": mae, "rmse": rmse, "r2": r2, "spearman": sp, "pearson": pr}


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows, X, y, groups, protocols = load_scenario_a(DATASET_CSV)

    logo = LeaveOneGroupOut()
    pred_dummy = np.empty_like(y)
    pred_svr_fixed = np.empty_like(y)
    pred_svr_tuned = np.empty_like(y)

    param_grid = [
        {
            "svr__kernel": ["rbf"],
            "svr__C": [0.25, 0.5, 1.0, 2.0, 5.0, 10.0],
            "svr__epsilon": [0.1, 0.25, 0.5, 1.0],
            "svr__gamma": ["scale", 0.05, 0.1, 0.2],
        },
        {
            "svr__kernel": ["linear"],
            "svr__C": [0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0],
            "svr__epsilon": [0.1, 0.25, 0.5, 1.0],
        },
    ]

    subj_results = []

    for train_idx, test_idx in logo.split(X, y, groups):
        subj = groups[test_idx[0]]
        prot = protocols[test_idx[0]]
        X_tr, y_tr, g_tr = X[train_idx], y[train_idx], groups[train_idx]
        X_te, y_te = X[test_idx], y[test_idx]

        # 1) Baseline Dummy (media del training fold)
        dummy = DummyRegressor(strategy="mean")
        dummy.fit(X_tr, y_tr)
        p_dum = dummy.predict(X_te)
        pred_dummy[test_idx] = p_dum

        # 2) SVR RBF fisso di riferimento (C=1.0, epsilon=0.5)
        pipe_fixed = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("svr", SVR(kernel="rbf", C=1.0, epsilon=0.5, gamma="scale")),
        ])
        pipe_fixed.fit(X_tr, y_tr)
        p_fix = np.clip(pipe_fixed.predict(X_te), 0.0, 10.0)
        pred_svr_fixed[test_idx] = p_fix

        # 3) SVR con Nested CV (GroupKFold interno su training fold -> zero leakage)
        pipe_base = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("svr", SVR()),
        ])
        n_inner = min(5, len(np.unique(g_tr)))
        inner_cv = GroupKFold(n_splits=n_inner)
        grid = GridSearchCV(
            pipe_base,
            param_grid=param_grid,
            cv=inner_cv.split(X_tr, y_tr, g_tr),
            scoring="neg_mean_absolute_error",
            n_jobs=1,
        )
        grid.fit(X_tr, y_tr)
        p_tun = np.clip(grid.predict(X_te), 0.0, 10.0)
        pred_svr_tuned[test_idx] = p_tun

        subj_results.append({
            "subject": subj,
            "protocol": prot,
            "n_windows": len(test_idx),
            "borg_mean": round(float(np.mean(y_te)), 2),
            "mae_dummy": round(float(mean_absolute_error(y_te, p_dum)), 3),
            "mae_svr_fixed": round(float(mean_absolute_error(y_te, p_fix)), 3),
            "mae_svr_tuned": round(float(mean_absolute_error(y_te, p_tun)), 3),
            "best_params": str(grid.best_params_),
        })

    # Metriche globali LOSO
    m_dum = metrics_dict(y, pred_dummy)
    m_fix = metrics_dict(y, pred_svr_fixed)
    m_tun = metrics_dict(y, pred_svr_tuned)

    # Metriche per protocollo
    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    m_tun_wf = metrics_dict(y[wf_mask], pred_svr_tuned[wf_mask])
    m_tun_pl = metrics_dict(y[pl_mask], pred_svr_tuned[pl_mask])
    m_fix_wf = metrics_dict(y[wf_mask], pred_svr_fixed[wf_mask])
    m_fix_pl = metrics_dict(y[pl_mask], pred_svr_fixed[pl_mask])

    # Salvataggio predizioni riga per riga
    pred_rows = []
    for i, r in enumerate(rows):
        pred_rows.append({
            "subject": r["subject"],
            "protocol": r["protocol"],
            "window_active": r["window_active"],
            "minute_nominal": r["minute_nominal"],
            "borg_reale": round(float(y[i]), 2),
            "borg_pred_dummy": round(float(pred_dummy[i]), 3),
            "borg_pred_svr_fixed": round(float(pred_svr_fixed[i]), 3),
            "borg_pred_svr_tuned": round(float(pred_svr_tuned[i]), 3),
            "abs_err_svr_fixed": round(abs(float(y[i] - pred_svr_fixed[i])), 3),
            "abs_err_svr_tuned": round(abs(float(y[i] - pred_svr_tuned[i])), 3),
        })

    with (OUT_DIR / "predizioni_loso.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(pred_rows[0].keys()))
        w.writeheader()
        w.writerows(pred_rows)

    subj_results.sort(key=lambda r: int(r["subject"][1:]))
    with (OUT_DIR / "risultati_per_soggetto.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(subj_results[0].keys()))
        w.writeheader()
        w.writerows(subj_results)

    # Report testuale
    def fmt_m(label, m):
        sp = f"{m['spearman']:+.3f}" if math.isfinite(m["spearman"]) else "  ND  "
        pr = f"{m['pearson']:+.3f}" if math.isfinite(m["pearson"]) else "  ND  "
        return f"  {label:24s} | MAE={m['mae']:.3f} | RMSE={m['rmse']:.3f} | R2={m['r2']:+.3f} | Spearman={sp} | Pearson={pr}"

    lines = [
        "CAPSARII | SUPPORT VECTOR MACHINE (SVR) — SCENARIO A (SENZA EXTRA FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_results)} (Warfighter: {int(np.sum(wf_mask))}, Pilot: {int(np.sum(pl_mask))})",
        f"Feature ({len(BASE_FEATURES)}): {', '.join(BASE_FEATURES)}",
        "Validazione: Leave-One-Subject-Out (LOSO) con scaling/imputazione e GridSearch interni al training fold.",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m("SVR RBF fisso (C=1)", m_fix),
        fmt_m("SVR Nested-CV (tuned)", m_tun),
        "",
        "--- Dettaglio per Protocollo ---",
        fmt_m("SVR fisso — Warfighter", m_fix_wf),
        fmt_m("SVR fisso — Pilot", m_fix_pl),
        fmt_m("SVR tuned — Warfighter", m_tun_wf),
        fmt_m("SVR tuned — Pilot", m_tun_pl),
        "",
        "--- Errore MAE per singolo soggetto (LOSO) ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'BorgM':>5s} {'Dummy':>6s} {'SVR_fix':>7s} {'SVR_tun':>7s}",
    ]
    for sr in subj_results:
        lines.append(
            f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['borg_mean']:5.2f} "
            f"{sr['mae_dummy']:6.2f} {sr['mae_svr_fixed']:7.2f} {sr['mae_svr_tuned']:7.2f}"
        )

    rep_text = "\n".join(lines) + "\n"
    (OUT_DIR / "report_svm_scenario_a.txt").write_text(rep_text, encoding="utf-8")
    print(rep_text)

    # Grafico diagnostico a 2 pannelli
    best_pred = pred_svr_tuned if m_tun["mae"] <= m_fix["mae"] else pred_svr_fixed
    best_name = "SVR Nested-CV (tuned)" if m_tun["mae"] <= m_fix["mae"] else "SVR RBF fisso (C=1)"
    best_m = m_tun if m_tun["mae"] <= m_fix["mae"] else m_fix

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.0, 1.25]})

    # Pannello 1: Reale vs Predetto
    x_line = np.linspace(0, 9, 100)
    ax1.fill_between(x_line, np.clip(x_line - 1, 0, 10), np.clip(x_line + 1, 0, 10),
                     color="#E6F4F1", alpha=0.8, label="Banda ±1 punto Borg")
    ax1.plot(x_line, x_line, color="#334155", ls="--", lw=1.1, label="Ideale (y = x)")
    ax1.scatter(y[wf_mask], best_pred[wf_mask], s=42, color="#1B365D", alpha=0.82, edgecolors="white", lw=0.4, label="Warfighter")
    ax1.scatter(y[pl_mask], best_pred[pl_mask], s=42, color="#D4882A", alpha=0.85, edgecolors="white", lw=0.4, marker="s", label="Pilot")
    ax1.set_xlim(-0.4, 8.8)
    ax1.set_ylim(-0.4, 8.8)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold")
    ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"{best_name}\nMAE={best_m['mae']:.2f} | RMSE={best_m['rmse']:.2f} | R²={best_m['r2']:.2f} | ρ={best_m['spearman']:.2f}",
        fontweight="bold", color="#1B365D"
    )
    ax1.grid(ls="--", lw=0.4, alpha=0.5)
    ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Pannello 2: MAE per soggetto (Dummy vs SVR)
    xs = np.arange(len(subj_results))
    bw = 0.36
    dum_vals = [r["mae_dummy"] for r in subj_results]
    svr_vals = [r["mae_svr_tuned"] if m_tun["mae"] <= m_fix["mae"] else r["mae_svr_fixed"] for r in subj_results]
    ax2.bar(xs - bw / 2, dum_vals, bw, color="#CBD5E1", label=f"Baseline Dummy (MAE={m_dum['mae']:.2f})")
    ax2.bar(xs + bw / 2, svr_vals, bw, color="#1F7A6E", label=f"{best_name} (MAE={best_m['mae']:.2f})")
    ax2.axhline(best_m["mae"], color="#1F7A6E", ls="--", lw=0.9, alpha=0.7)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([r["subject"] for r in subj_results], fontweight="bold", rotation=35)
    ax2.set_ylabel("MAE (punti Borg CR10)", fontweight="bold")
    ax2.set_title("Errore MAE per soggetto (Leave-One-Subject-Out)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5)
    ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle(
        "CAPSARII — Support Vector Machine (SVR) · Scenario A (HR + BR + ACC, solo feature base)",
        fontsize=12.2, fontweight="bold", color="#1B365D", y=1.01
    )
    fig.tight_layout()
    fig.savefig(OUT_DIR / "validazione_svm_scenario_a.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Output salvati in: {OUT_DIR}")


if __name__ == "__main__":
    main()
