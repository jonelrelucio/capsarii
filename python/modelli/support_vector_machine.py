#!/usr/bin/env python3
"""CAPSARII: Support Vector Regression (SVR) su dataset wearable (HR + BR + ACC, 110 righe, 16 soggetti),
validato con Leave-One-Subject-Out (LOSO).

Modelli e cartelle separate:
  - M0 (Feature Base, 8)        -> python/results/modelli/svm_m0/
  - M1 (Extra Selezionate, 8)   -> python/results/modelli/svm_m1/
  - M2 (Tutte le Extra, 18)     -> python/results/modelli/svm_m2/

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
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = PROJECT_ROOT / "results" / "dataset_borg_wearable.csv"
MODELS_OUT_ROOT = PROJECT_ROOT / "results" / "modelli"

# M0 — Feature Base (8)
M0_FEATURES = [
    "hr_best_mean_bpm",
    "hr_best_slope_bpm_min",
    "rmssd_ms",
    "br_mean_rpm",
    "br_slope_rpm_min",
    "acc_std_mean",
    "minute_nominal",
    "protocol_num",
]

# M1 — Extra Selezionate (8, leggere per embedded + miglior LOSO)
M1_FEATURES = [
    "hr_pct_max",
    "hr_cum_mean_bpm",
    "br_mean_rpm",
    "delta_br_from_w1",
    "cardio_resp_load",
    "acc_std_mean",
    "minute_nominal",
    "sex_num",
]

# M2 — Tutte le Extra (18, ablazione)
M2_FEATURES = M0_FEATURES + [
    "sex_num",
    "bmi",
    "hr_pct_max",
    "hr_cum_mean_bpm",
    "br_cum_mean_rpm",
    "delta_br_from_w1",
    "cardio_resp_load",
    "acc_cum_mean",
    "skin_temp_mean_c",
    "delta_skin_temp_c",
]


def load_rows(csv_path):
    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("ml_ready_hr_br_acc") != "True":
                continue
            r["protocol_num"] = "1.0" if (r.get("protocol") or "").strip().lower() == "pilot" else "0.0"
            rows.append(r)
    y = np.array([float(r["borg_cr10"]) for r in rows], dtype=np.float64)
    groups = np.array([r["subject"] for r in rows])
    protocols = np.array([r["protocol"] for r in rows])
    return rows, y, groups, protocols


def build_X(rows, feat_list):
    X = np.full((len(rows), len(feat_list)), np.nan, dtype=np.float64)
    for i, r in enumerate(rows):
        for j, fn in enumerate(feat_list):
            v = r.get(fn, "")
            if v not in ("", None):
                X[i, j] = float(v)
    return X


def metrics_dict(y_true, y_pred):
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))
    sp = float(spearmanr(y_true, y_pred).statistic) if (np.std(y_pred) > 1e-9 and np.std(y_true) > 1e-9) else math.nan
    pr = float(np.corrcoef(y_true, y_pred)[0, 1]) if (np.std(y_pred) > 1e-9 and np.std(y_true) > 1e-9) else math.nan
    return {"mae": mae, "rmse": rmse, "r2": r2, "spearman": sp, "pearson": pr}


def run_loso(X, y, groups, estimator):
    logo = LeaveOneGroupOut()
    preds = np.empty_like(y)
    for tr, te in logo.split(X, y, groups):
        pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", estimator),
        ])
        pipe.fit(X[tr], y[tr])
        preds[te] = np.clip(pipe.predict(X[te]), 0.0, 10.0)
    return preds


def fmt_m(label, m):
    sp = f"{m['spearman']:+.3f}" if math.isfinite(m["spearman"]) else "  ND  "
    pr = f"{m['pearson']:+.3f}" if math.isfinite(m["pearson"]) else "  ND  "
    return f"  {label:28s} | MAE={m['mae']:.3f} | RMSE={m['rmse']:.3f} | R2={m['r2']:+.3f} | Spearman={sp} | Pearson={pr}"


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def save_model_bundle(tag, subtitle, feat_list, rows, y, groups, protocols, p_dum, p_rbf, bar_color):
    out_dir = MODELS_OUT_ROOT / f"svm_{tag.lower()}"
    out_dir.mkdir(parents=True, exist_ok=True)

    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    subj_list = sorted(set(groups), key=lambda s: int(s[1:]))

    m_dum = metrics_dict(y, p_dum)
    m_rbf = metrics_dict(y, p_rbf)

    subj_rows = []
    for s in subj_list:
        m = groups == s
        subj_rows.append({
            "subject": s, "protocol": protocols[m][0], "n_windows": int(np.sum(m)),
            "borg_mean": round(float(np.mean(y[m])), 2),
            "mae_dummy": round(float(mean_absolute_error(y[m], p_dum[m])), 3),
            "mae_svr_rbf": round(float(mean_absolute_error(y[m], p_rbf[m])), 3),
        })
    write_csv(out_dir / "risultati_per_soggetto.csv", subj_rows)
    write_csv(out_dir / "predizioni_loso.csv", [
        {
            "subject": r["subject"], "protocol": r["protocol"], "window_active": r["window_active"],
            "minute_nominal": r["minute_nominal"], "borg_reale": round(float(y[i]), 2),
            "borg_pred_dummy": round(float(p_dum[i]), 3),
            "borg_pred_svr_rbf": round(float(p_rbf[i]), 3),
            "abs_err_svr_rbf": round(abs(float(y[i] - p_rbf[i])), 3),
        } for i, r in enumerate(rows)
    ])

    rep = "\n".join([
        f"CAPSARII | SVR — {tag} ({subtitle}, {len(feat_list)} FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_list)} (Warfighter: {int(np.sum(wf_mask))}, Pilot: {int(np.sum(pl_mask))})",
        f"Feature ({len(feat_list)}): {', '.join(feat_list)}",
        "Validazione: Leave-One-Subject-Out (LOSO).",
        "Baseline Dummy: modello di riferimento che ignora i sensori e prevede sempre la media dei voti Borg del training.",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m(f"{tag} — SVR RBF ({len(feat_list)} feat)", m_rbf),
        "",
        f"--- Dettaglio per Protocollo ({tag} — SVR RBF) ---",
        fmt_m("Warfighter (10 sogg.)", metrics_dict(y[wf_mask], p_rbf[wf_mask])),
        fmt_m("Pilot (6 sogg.)", metrics_dict(y[pl_mask], p_rbf[pl_mask])),
        "",
        "--- MAE per singolo soggetto ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'BorgM':>5s} {'Dummy':>6s} {'SVR':>6s}",
    ] + [
        f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['borg_mean']:5.2f} "
        f"{sr['mae_dummy']:6.2f} {sr['mae_svr_rbf']:6.2f}"
        for sr in subj_rows
    ]) + "\n"
    (out_dir / f"report_svm_{tag.lower()}.txt").write_text(rep, encoding="utf-8")

    # Plot individuale pulito per il modello
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.0, 1.25]})
    xl = np.linspace(0, 9, 100)
    ax1.fill_between(xl, np.clip(xl - 1, 0, 10), np.clip(xl + 1, 0, 10), color="#E6F4F1", alpha=0.8, label="Banda ±1 punto Borg")
    ax1.plot(xl, xl, color="#334155", ls="--", lw=1.1, label="Ideale (y = x)")
    ax1.scatter(y[wf_mask], p_rbf[wf_mask], s=42, color="#1B365D", alpha=0.84, edgecolors="white", lw=0.4, label="Warfighter")
    ax1.scatter(y[pl_mask], p_rbf[pl_mask], s=42, color="#D4882A", alpha=0.86, edgecolors="white", lw=0.4, marker="s", label="Pilot")
    ax1.set_xlim(-0.4, 8.8); ax1.set_ylim(-0.4, 8.8)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold"); ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"{tag} — SVR RBF ({subtitle}, {len(feat_list)} feat)\n"
        f"MAE={m_rbf['mae']:.2f} | RMSE={m_rbf['rmse']:.2f} | R²={m_rbf['r2']:.2f} | ρ={m_rbf['spearman']:.2f}",
        fontweight="bold", color="#1B365D"
    )
    ax1.grid(ls="--", lw=0.4, alpha=0.5); ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.5)
    ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False)

    xs = np.arange(len(subj_rows)); bw = 0.36
    ax2.bar(xs - bw / 2, [r["mae_dummy"] for r in subj_rows], bw, color="#CBD5E1", label=f"Dummy (MAE={m_dum['mae']:.2f})")
    ax2.bar(xs + bw / 2, [r["mae_svr_rbf"] for r in subj_rows], bw, color=bar_color, label=f"{tag} SVR RBF (MAE={m_rbf['mae']:.2f})")
    ax2.axhline(m_rbf["mae"], color=bar_color, ls="--", lw=0.9, alpha=0.7)
    ax2.set_xticks(xs); ax2.set_xticklabels([r["subject"] for r in subj_rows], fontweight="bold", rotation=35)
    ax2.set_ylabel("MAE (punti Borg CR10)", fontweight="bold")
    ax2.set_title(f"{tag} — MAE per soggetto (LOSO)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5); ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)

    fig.suptitle(f"CAPSARII — Support Vector Machine (SVR) · {tag} ({subtitle})", fontsize=12.2, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(out_dir / f"validazione_svm_{tag.lower()}.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_dir, m_rbf


def main():
    rows, y, groups, protocols = load_rows(DATASET_CSV)
    X_m0 = build_X(rows, M0_FEATURES)
    p_dum = run_loso(X_m0, y, groups, DummyRegressor(strategy="mean"))

    specs = [
        ("M0", "Feature Base", M0_FEATURES, "#D4882A"),
        ("M1", "Extra Selezionate", M1_FEATURES, "#1F7A6E"),
        ("M2", "Tutte le Extra", M2_FEATURES, "#7C5295"),
    ]

    print("CAPSARII | RIEPILOGO SVR RBF (LOSO — 110 righe, 16 soggetti)")
    print(fmt_m("Baseline Dummy (media)", metrics_dict(y, p_dum)))
    for tag, sub, flist, col in specs:
        Xm = build_X(rows, flist)
        p_rbf = run_loso(Xm, y, groups, SVR(kernel="rbf", C=1.0, epsilon=0.5, gamma="scale"))
        out_dir, m_rbf = save_model_bundle(tag, sub, flist, rows, y, groups, protocols, p_dum, p_rbf, col)
        print(fmt_m(f"{tag} — SVR RBF ({len(flist)} feat)", m_rbf))
        print(f"    -> salvato in {out_dir}")


if __name__ == "__main__":
    main()
