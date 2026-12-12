#!/usr/bin/env python3
"""CAPSARII: Random Forest Regressor — rf_m0
su dataset wearable (HR + BR + ACC, 110 righe, 16 soggetti), validato con Leave-One-Subject-Out (LOSO).

Modello:
  - rf_m0: RandomForestRegressor(n_estimators=300, max_depth=5, min_samples_leaf=2,
           max_features='sqrt', random_state=42), regolarizzato per 110 righe / 16 soggetti.
  - Output -> python/results/modelli/rf_m0/

Uso:
  python python/modelli/random_forest.py
"""
import csv
import math
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import LeaveOneGroupOut

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = PROJECT_ROOT / "results" / "dataset_borg_wearable.csv"
OUT_DIR = PROJECT_ROOT / "results" / "modelli" / "rf_m0"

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
    p_rf = np.empty_like(y)
    tr_maes = []
    imps_all = []

    for tr, te in logo.split(X, y, groups):
        dum = DummyRegressor(strategy="mean")
        dum.fit(X[tr], y[tr])
        p_dum[te] = dum.predict(X[te])

        imp = SimpleImputer(strategy="median")
        Xtr = imp.fit_transform(X[tr])
        Xte = imp.transform(X[te])

        rf = RandomForestRegressor(
            n_estimators=300,
            criterion="squared_error",
            max_depth=5,
            min_samples_leaf=2,
            max_features="sqrt",
            random_state=42,
            n_jobs=1,
        )
        rf.fit(Xtr, y[tr])
        tr_maes.append(mean_absolute_error(y[tr], rf.predict(Xtr)))
        p_rf[te] = np.clip(rf.predict(Xte), 0.0, 10.0)
        imps_all.append(rf.feature_importances_)

    mean_imp = np.mean(np.vstack(imps_all), axis=0)

    m_dum = metrics_dict(y, p_dum)
    m_rf = metrics_dict(y, p_rf)
    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    m_wf = metrics_dict(y[wf_mask], p_rf[wf_mask])
    m_pl = metrics_dict(y[pl_mask], p_rf[pl_mask])

    mae_low = float(mean_absolute_error(y[y <= 1], p_rf[y <= 1]))
    mae_mid = float(mean_absolute_error(y[(y >= 2) & (y <= 5)], p_rf[(y >= 2) & (y <= 5)]))
    mae_hi = float(mean_absolute_error(y[y >= 6], p_rf[y >= 6]))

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
            "mae_rf_m0": round(float(mean_absolute_error(y[m], p_rf[m])), 3),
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
            "borg_pred_rf_m0": round(float(p_rf[i]), 3),
            "errore_abs_rf_m0": round(abs(float(y[i] - p_rf[i])), 3),
        }
        for i, r in enumerate(rows)
    ])

    rep_lines = [
        f"CAPSARII | RANDOM FOREST — rf_m0 ({len(FEATURES)} FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_list)} (Warfighter: {int(np.sum(wf_mask))}, Pilot: {int(np.sum(pl_mask))})",
        f"Feature ({len(FEATURES)}): {', '.join(FEATURES)}",
        "Configurazione: RandomForestRegressor(n_estimators=300, max_depth=5, min_samples_leaf=2, max_features='sqrt', random_state=42)",
        f"Train MAE medio: {float(np.mean(tr_maes)):.3f} | Range predizioni LOSO: [{p_rf.min():.2f}, {p_rf.max():.2f}] (Reale: [{y.min():.1f}, {y.max():.1f}])",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m("rf_m0 — Random Forest (300 alberi)", m_rf),
        "",
        "--- Dettaglio per Protocollo (rf_m0) ---",
        fmt_m(f"Warfighter ({len(set(groups[wf_mask]))} sogg.)", m_wf),
        fmt_m(f"Pilot ({len(set(groups[pl_mask]))} sogg.)", m_pl),
        "",
        "--- Errore MAE per Fascia di Fatica (rf_m0) ---",
        f"  Bassa (0-1, n={int(np.sum(y <= 1)):2d})  : MAE = {mae_low:.3f}",
        f"  Media (2-5, n={int(np.sum((y >= 2) & (y <= 5))):2d})  : MAE = {mae_mid:.3f}",
        f"  Alta  (6-8, n={int(np.sum(y >= 6)):2d})  : MAE = {mae_hi:.3f}",
        "",
        "--- Importanza delle Feature (media sui 16 fold) ---",
    ] + [
        f"  {fn:20s}: {100.0 * val:5.1f}%" for fn, val in sorted(zip(FEATURES, mean_imp), key=lambda t: t[1], reverse=True)
    ] + [
        "",
        "--- MAE per singolo soggetto ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'BorgM':>5s} {'Dummy':>6s} {'RF0':>6s}",
    ] + [
        f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['borg_mean']:5.2f} "
        f"{sr['mae_dummy']:6.2f} {sr['mae_rf_m0']:6.2f}"
        for sr in subj_rows
    ]
    (OUT_DIR / "report_rf_m0.txt").write_text("\n".join(rep_lines) + "\n", encoding="utf-8")

    # Plot 2 pannelli
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.0, 1.25]})
    xl = np.linspace(0, 9, 100)
    ax1.fill_between(xl, np.clip(xl - 1, 0, 10), np.clip(xl + 1, 0, 10), color="#DCFCE7", alpha=0.75, label="Banda ±1 punto Borg")
    ax1.plot(xl, xl, color="#334155", ls="--", lw=1.1, label="Ideale (y = x)")
    ax1.scatter(y[wf_mask], p_rf[wf_mask], s=42, color="#1B365D", alpha=0.85, edgecolors="white", lw=0.4, label="Warfighter")
    ax1.scatter(y[pl_mask], p_rf[pl_mask], s=42, color="#D4882A", alpha=0.88, edgecolors="white", lw=0.4, marker="s", label="Pilot")
    ax1.set_xlim(-0.4, 8.8); ax1.set_ylim(-0.4, 8.8)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold"); ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"rf_m0 — Random Forest (300 alberi, depth=5, 8 feat)\n"
        f"MAE={m_rf['mae']:.2f} | RMSE={m_rf['rmse']:.2f} | R²={m_rf['r2']:.2f} | ρ={m_rf['spearman']:.2f} | r={m_rf['pearson']:.2f}",
        fontweight="bold", color="#1B365D",
    )
    ax1.grid(ls="--", lw=0.4, alpha=0.5); ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.5)
    ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False)

    xs = np.arange(len(subj_rows)); bw = 0.36
    ax2.bar(xs - bw / 2, [r["mae_dummy"] for r in subj_rows], bw, color="#CBD5E1", label=f"Dummy (MAE={m_dum['mae']:.2f})")
    ax2.bar(xs + bw / 2, [r["mae_rf_m0"] for r in subj_rows], bw, color="#15803D", label=f"rf_m0 (MAE={m_rf['mae']:.2f})")
    ax2.axhline(m_rf["mae"], color="#15803D", ls="--", lw=0.9, alpha=0.75)
    ax2.set_xticks(xs); ax2.set_xticklabels([r["subject"] for r in subj_rows], fontweight="bold", rotation=35)
    ax2.set_ylabel("MAE (punti Borg CR10)", fontweight="bold")
    ax2.set_title("rf_m0 — MAE per soggetto (LOSO)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5); ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)

    fig.suptitle("CAPSARII — Random Forest · rf_m0 (300 alberi regolarizzati)", fontsize=12.2, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "validazione_rf_m0.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    print("CAPSARII | RANDOM FOREST (LOSO — 110 righe, 16 soggetti)")
    print(fmt_m("Baseline Dummy (media)", m_dum))
    print(fmt_m("rf_m0 — Random Forest (300 alberi)", m_rf) + f" | range=[{p_rf.min():.1f},{p_rf.max():.1f}]")
    print(f"  Warfighter MAE={m_wf['mae']:.3f} | Pilot MAE={m_pl['mae']:.3f} -> {OUT_DIR}")


if __name__ == "__main__":
    main()
