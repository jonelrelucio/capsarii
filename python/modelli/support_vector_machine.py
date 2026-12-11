#!/usr/bin/env python3
"""CAPSARII: Support Vector Machine (SVR / SVC) su dataset wearable (HR + BR + ACC, 110 righe, 16 soggetti),
validato con Leave-One-Subject-Out (LOSO).

Modelli e cartelle separate:
  - M0: SVR Base (8 feature, C=1)                       -> python/results/modelli/svm_m0/
  - M1: SVR Extra Selezionate (8 feature, C=1)          -> python/results/modelli/svm_m1/
  - M2: SVR Tutte le Extra (18 feature, C=1)            -> python/results/modelli/svm_m2/
  - M3: SVR Extra Pesato (8 feature, C=5 + pesi Borg alti)  -> python/results/modelli/svm_m3/
  - M4: SVC 3 Fasce (Bassa 0-2, Media 3-5, Alta 6-10)       -> python/results/modelli/svm_m4/
  - M5: SVR Extra Pesato a U (8 feature, C=5 + pesi code)   -> python/results/modelli/svm_m5/
  - M6: SVR Composito Lin8+RBF4 (8 feat, C=2, eps=0.15)     -> python/results/modelli/svm_m6/

Uso:
  python modelli/support_vector_machine.py
"""
import csv
import math
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor, DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC, SVR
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

# M1 / M3 / M4 / M5 / M6 — Extra Selezionate (8, leggere per embedded + miglior LOSO)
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

CLASS_NAMES = ["Bassa (0–2)", "Media (3–5)", "Alta (6–10)"]


def borg_to_class(v):
    if v <= 2.0:
        return 0
    if v <= 5.0:
        return 1
    return 2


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


def run_loso_reg(X, y, groups, estimator_fn, weight_fn=None):
    logo = LeaveOneGroupOut()
    preds = np.empty_like(y)
    for tr, te in logo.split(X, y, groups):
        pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", estimator_fn()),
        ])
        if weight_fn is not None:
            w = weight_fn(y[tr])
            pipe.fit(X[tr], y[tr], model__sample_weight=w)
        else:
            pipe.fit(X[tr], y[tr])
        preds[te] = np.clip(pipe.predict(X[te]), 0.0, 10.0)
    return preds


def run_loso_cls(X, y_cls, groups, estimator_fn):
    logo = LeaveOneGroupOut()
    preds = np.empty_like(y_cls)
    for tr, te in logo.split(X, y_cls, groups):
        pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", estimator_fn()),
        ])
        pipe.fit(X[tr], y_cls[tr])
        preds[te] = pipe.predict(X[te])
    return preds


def fmt_m(label, m):
    sp = f"{m['spearman']:+.3f}" if math.isfinite(m["spearman"]) else "  ND  "
    pr = f"{m['pearson']:+.3f}" if math.isfinite(m["pearson"]) else "  ND  "
    return f"  {label:30s} | MAE={m['mae']:.3f} | RMSE={m['rmse']:.3f} | R2={m['r2']:+.3f} | Spearman={sp} | Pearson={pr}"


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def save_reg_bundle(tag, subtitle, extra_note, feat_list, rows, y, groups, protocols, p_dum, p_rbf, bar_color, kernel_label="SVR RBF"):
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
        f"Configurazione: {extra_note}",
        f"Range predizioni LOSO: [{float(p_rbf.min()):.2f}, {float(p_rbf.max()):.2f}] (Reale: [{float(y.min()):.1f}, {float(y.max()):.1f}])",
        "Baseline Dummy: modello di riferimento che ignora i sensori e prevede sempre la media dei voti Borg del training.",
        "",
        "--- Confronto Globale (LOSO) ---",
        fmt_m("Baseline Dummy (media)", m_dum),
        fmt_m(f"{tag} — {kernel_label} ({len(feat_list)} feat)", m_rbf),
        "",
        f"--- Dettaglio per Protocollo ({tag} — {kernel_label}) ---",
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

    # Plot individuale pulito per il modello di regressione
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.0, 1.25]})
    xl = np.linspace(0, 9, 100)
    ax1.fill_between(xl, np.clip(xl - 1, 0, 10), np.clip(xl + 1, 0, 10), color="#E6F4F1", alpha=0.8, label="Banda ±1 punto Borg")
    ax1.plot(xl, xl, color="#334155", ls="--", lw=1.1, label="Ideale (y = x)")
    ax1.scatter(y[wf_mask], p_rbf[wf_mask], s=42, color="#1B365D", alpha=0.84, edgecolors="white", lw=0.4, label="Warfighter")
    ax1.scatter(y[pl_mask], p_rbf[pl_mask], s=42, color="#D4882A", alpha=0.86, edgecolors="white", lw=0.4, marker="s", label="Pilot")
    ax1.set_xlim(-0.4, 8.8); ax1.set_ylim(-0.4, 8.8)
    ax1.set_xlabel("Borg CR10 Reale", fontweight="bold"); ax1.set_ylabel("Borg CR10 Predetto (LOSO)", fontweight="bold")
    ax1.set_title(
        f"{tag} — {kernel_label} ({subtitle}, {len(feat_list)} feat)\n"
        f"MAE={m_rbf['mae']:.2f} | RMSE={m_rbf['rmse']:.2f} | R²={m_rbf['r2']:.2f} | ρ={m_rbf['spearman']:.2f}",
        fontweight="bold", color="#1B365D"
    )
    ax1.grid(ls="--", lw=0.4, alpha=0.5); ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.5)
    ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False)

    xs = np.arange(len(subj_rows)); bw = 0.36
    ax2.bar(xs - bw / 2, [r["mae_dummy"] for r in subj_rows], bw, color="#CBD5E1", label=f"Dummy (MAE={m_dum['mae']:.2f})")
    ax2.bar(xs + bw / 2, [r["mae_svr_rbf"] for r in subj_rows], bw, color=bar_color, label=f"{tag} {kernel_label} (MAE={m_rbf['mae']:.2f})")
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


def save_m4_classifier(feat_list, rows, y, groups, protocols):
    out_dir = MODELS_OUT_ROOT / "svm_m4"
    out_dir.mkdir(parents=True, exist_ok=True)

    X = build_X(rows, feat_list)
    y_cls = np.array([borg_to_class(v) for v in y], dtype=int)
    p_dum = run_loso_cls(X, y_cls, groups, lambda: DummyClassifier(strategy="most_frequent"))
    p_svc = run_loso_cls(X, y_cls, groups, lambda: SVC(kernel="rbf", C=1.0, gamma="scale", class_weight="balanced"))

    acc_dum = float(accuracy_score(y_cls, p_dum))
    f1_dum = float(f1_score(y_cls, p_dum, average="macro"))
    acc_svc = float(accuracy_score(y_cls, p_svc))
    f1_svc = float(f1_score(y_cls, p_svc, average="macro"))
    cm = confusion_matrix(y_cls, p_svc, labels=[0, 1, 2])

    wf_mask = protocols == "Warfighter"
    pl_mask = protocols == "Pilot"
    subj_list = sorted(set(groups), key=lambda s: int(s[1:]))

    subj_rows = []
    for s in subj_list:
        m = groups == s
        subj_rows.append({
            "subject": s, "protocol": protocols[m][0], "n_windows": int(np.sum(m)),
            "acc_dummy_pct": round(100.0 * float(accuracy_score(y_cls[m], p_dum[m])), 1),
            "acc_svc_pct": round(100.0 * float(accuracy_score(y_cls[m], p_svc[m])), 1),
        })
    write_csv(out_dir / "risultati_per_soggetto.csv", subj_rows)
    write_csv(out_dir / "predizioni_loso.csv", [
        {
            "subject": r["subject"], "protocol": r["protocol"], "window_active": r["window_active"],
            "minute_nominal": r["minute_nominal"], "borg_reale": round(float(y[i]), 2),
            "classe_reale": CLASS_NAMES[y_cls[i]],
            "classe_pred_svc": CLASS_NAMES[p_svc[i]],
            "corretto": bool(y_cls[i] == p_svc[i]),
        } for i, r in enumerate(rows)
    ])

    rep = "\n".join([
        f"CAPSARII | SVC — M4 (CLASSIFICAZIONE 3 FASCE DI FATICA, {len(feat_list)} FEATURE)",
        f"Dataset: {DATASET_CSV.name} | Righe: {len(y)} | Soggetti: {len(subj_list)}",
        f"Classi: 0 = {CLASS_NAMES[0]} (n={int(np.sum(y_cls==0))}), 1 = {CLASS_NAMES[1]} (n={int(np.sum(y_cls==1))}), 2 = {CLASS_NAMES[2]} (n={int(np.sum(y_cls==2))})",
        f"Feature ({len(feat_list)}): {', '.join(feat_list)}",
        "Configurazione: SVC(kernel='rbf', C=1.0, class_weight='balanced'), validazione LOSO.",
        "",
        "--- Confronto Globale (LOSO) ---",
        f"  Baseline Dummy (classe piu' frequente) | Acc={100*acc_dum:5.1f}% | Macro-F1={f1_dum:.3f}",
        f"  M4 — SVC 3 Fasce (balanced)            | Acc={100*acc_svc:5.1f}% | Macro-F1={f1_svc:.3f}",
        f"  M4 — Warfighter (10 sogg.)             | Acc={100*accuracy_score(y_cls[wf_mask], p_svc[wf_mask]):5.1f}% | Macro-F1={f1_score(y_cls[wf_mask], p_svc[wf_mask], average='macro'):.3f}",
        f"  M4 — Pilot (6 sogg.)                   | Acc={100*accuracy_score(y_cls[pl_mask], p_svc[pl_mask]):5.1f}% | Macro-F1={f1_score(y_cls[pl_mask], p_svc[pl_mask], average='macro'):.3f}",
        "",
        "--- Matrice di confusione (righe = Reale, colonne = Predetto) ---",
        f"  {'':14s} {'Bassa':>8s} {'Media':>8s} {'Alta':>8s}",
        f"  {'Bassa (0-2)':14s} {cm[0,0]:8d} {cm[0,1]:8d} {cm[0,2]:8d}",
        f"  {'Media (3-5)':14s} {cm[1,0]:8d} {cm[1,1]:8d} {cm[1,2]:8d}",
        f"  {'Alta  (6-10)':14s} {cm[2,0]:8d} {cm[2,1]:8d} {cm[2,2]:8d}",
        "",
        "--- Accuratezza per soggetto ---",
        f"  {'ID':4s} {'Prot':10s} {'N':>3s} {'Dummy%':>7s} {'SVC%':>7s}",
    ] + [
        f"  {sr['subject']:4s} {sr['protocol']:10s} {sr['n_windows']:3d} {sr['acc_dummy_pct']:7.1f} {sr['acc_svc_pct']:7.1f}"
        for sr in subj_rows
    ]) + "\n"
    (out_dir / "report_svm_m4.txt").write_text(rep, encoding="utf-8")

    # Plot M4: Matrice di confusione (sx) + Accuratezza per soggetto (dx)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1.0, 1.3]})
    cm_pct = cm / np.maximum(cm.sum(axis=1, keepdims=True), 1) * 100.0
    ax1.imshow(cm_pct, cmap="YlGnBu", vmin=0, vmax=100)
    ax1.set_xticks([0, 1, 2], labels=CLASS_NAMES, fontweight="bold")
    ax1.set_yticks([0, 1, 2], labels=CLASS_NAMES, fontweight="bold")
    ax1.set_xlabel("Fascia Predetta (LOSO)", fontweight="bold")
    ax1.set_ylabel("Fascia Reale", fontweight="bold")
    for i in range(3):
        for j in range(3):
            col_t = "white" if cm_pct[i, j] > 55 else "#1E293B"
            ax1.text(j, i, f"{cm[i,j]}\n({cm_pct[i,j]:.0f}%)", ha="center", va="center",
                     fontsize=10.5, fontweight="bold", color=col_t)
    ax1.set_title(f"M4 — Matrice di Confusione (LOSO)\nAccuracy={100*acc_svc:.1f}% | Macro-F1={f1_svc:.2f}", fontweight="bold", color="#1B365D")

    xs = np.arange(len(subj_rows)); bw = 0.36
    ax2.bar(xs - bw / 2, [r["acc_dummy_pct"] for r in subj_rows], bw, color="#CBD5E1", label=f"Dummy ({100*acc_dum:.1f}%)")
    ax2.bar(xs + bw / 2, [r["acc_svc_pct"] for r in subj_rows], bw, color="#1B365D", label=f"M4 SVC 3 Fasce ({100*acc_svc:.1f}%)")
    ax2.axhline(100 * acc_svc, color="#1B365D", ls="--", lw=0.9, alpha=0.7)
    ax2.set_xticks(xs); ax2.set_xticklabels([r["subject"] for r in subj_rows], fontweight="bold", rotation=35)
    ax2.set_ylabel("Accuratezza (%)", fontweight="bold"); ax2.set_ylim(0, 112)
    ax2.set_title("M4 — Accuratezza per soggetto (LOSO)", fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.5); ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)

    fig.suptitle("CAPSARII — Support Vector Machine (SVC) · M4 (Classificazione 3 Fasce di Fatica)", fontsize=12.2, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(out_dir / "validazione_svm_m4.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_dir, acc_svc, f1_svc


# Indici delle 4 feature core non-lineari in M1_FEATURES: hr_pct_max, hr_cum_mean_bpm, br_mean_rpm, sex_num
M6_CORE_IDX = [0, 1, 2, 7]


def make_lin8_rbf4_kernel(w_lin=0.05, gamma=0.2):
    """Kernel composito: trend lineare globale su tutte le 8 feature + RBF non lineare sulle 4 core."""
    def kernel(A, B):
        lin = w_lin * (A @ B.T + 1.0)
        Ac = A[:, M6_CORE_IDX]
        Bc = B[:, M6_CORE_IDX]
        sq = np.sum(Ac ** 2, axis=1)[:, None] + np.sum(Bc ** 2, axis=1)[None, :] - 2.0 * (Ac @ Bc.T)
        return lin + np.exp(-gamma * np.maximum(sq, 0.0))
    return kernel


def main():
    rows, y, groups, protocols = load_rows(DATASET_CSV)
    X_m0 = build_X(rows, M0_FEATURES)
    p_dum = run_loso_reg(X_m0, y, groups, lambda: DummyRegressor(strategy="mean"))

    reg_specs = [
        ("M0", "Feature Base", "SVR(kernel='rbf', C=1.0, epsilon=0.5)", M0_FEATURES, lambda: SVR(kernel="rbf", C=1.0, epsilon=0.5, gamma="scale"), None, "#D4882A", "SVR RBF"),
        ("M1", "Extra Selezionate", "SVR(kernel='rbf', C=1.0, epsilon=0.5)", M1_FEATURES, lambda: SVR(kernel="rbf", C=1.0, epsilon=0.5, gamma="scale"), None, "#2B6CB0", "SVR RBF"),
        ("M2", "Tutte le Extra", "SVR(kernel='rbf', C=1.0, epsilon=0.5)", M2_FEATURES, lambda: SVR(kernel="rbf", C=1.0, epsilon=0.5, gamma="scale"), None, "#7C5295", "SVR RBF"),
        ("M3", "Extra Pesato", "SVR(kernel='rbf', C=5.0, epsilon=0.25) + sample_weight = 1 + 0.35*Borg_train", M1_FEATURES, lambda: SVR(kernel="rbf", C=5.0, epsilon=0.25, gamma="scale"), lambda yt: 1.0 + 0.35 * yt, "#1F7A6E", "SVR RBF"),
        ("M5", "Extra Pesato a U", "SVR(kernel='rbf', C=5.0, epsilon=0.25) + sample_weight = 1 + 0.25*(Borg_train - med_train)^2", M1_FEATURES, lambda: SVR(kernel="rbf", C=5.0, epsilon=0.25, gamma="scale"), lambda yt: 1.0 + 0.25 * (yt - float(np.median(yt))) ** 2, "#C0392B", "SVR RBF"),
        ("M6", "Composito Lin8+RBF4", "SVR(kernel=0.05*(X@Y.T+1) + exp(-0.2*||X_core-Y_core||^2), C=2.0, epsilon=0.15); core=[hr_pct_max, hr_cum_mean_bpm, br_mean_rpm, sex_num]", M1_FEATURES, lambda: SVR(kernel=make_lin8_rbf4_kernel(0.05, 0.2), C=2.0, epsilon=0.15), None, "#0F766E", "SVR Lin+RBF"),
    ]

    print("CAPSARII | RIEPILOGO MODELLI SVM (LOSO — 110 righe, 16 soggetti)")
    print(fmt_m("Baseline Dummy (media)", metrics_dict(y, p_dum)))
    for tag, sub, note, flist, est_fn, w_fn, col, k_lbl in reg_specs:
        Xm = build_X(rows, flist)
        p_rbf = run_loso_reg(Xm, y, groups, est_fn, weight_fn=w_fn)
        out_dir, m_rbf = save_reg_bundle(tag, sub, note, flist, rows, y, groups, protocols, p_dum, p_rbf, col, kernel_label=k_lbl)
        print(fmt_m(f"{tag} — {sub} ({len(flist)} feat)", m_rbf) + f" | range=[{p_rbf.min():.1f},{p_rbf.max():.1f}]")
        print(f"    -> {out_dir}")

    out_m4, acc4, f14 = save_m4_classifier(M1_FEATURES, rows, y, groups, protocols)
    print(f"  {'M4 — SVC 3 Fasce (8 feat)':30s} | Acc={100*acc4:.1f}% | Macro-F1={f14:.3f}")
    print(f"    -> {out_m4}")


if __name__ == "__main__":
    main()
