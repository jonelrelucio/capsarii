#!/usr/bin/env python3
"""CAPSARII: costruzione del dataset finale wearable (solo Equivital) con target Borg CR10.

Caratteristiche principali:
  - Per i soggetti Warfighter usa l'intervallo di esercizio continuo (da finestre_3min.csv).
  - Per i soggetti Pilot costruisce le finestre da 3 minuti sul TEMPO ATTIVO di pedalata,
    escludendo esattamente le due pause cognitive Stroop (75 s, registrate come REST in
    transizioni_fasi.csv) e rispettando gli stop anticipati (S50 a t=21, S55 a t=24).
  - Abbina i voti Borg CR10 da materiale/Dati/Borg.xlsx senza mai imputare valori mancanti.
  - Calcola feature robuste (media, mediana, std, pendenza/trend, RMSSD, variabilita' ACC)
    usando ESCLUSIVAMENTE canali Equivital (HR originale QC, HR/IBI ricostruiti da ECG,
    BR, ACC), senza alcuna dipendenza da COSMED in inferenza.

Uso:
  python src/costruisci_dataset_borg.py
"""
import argparse
import csv
import math
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = PROJECT_ROOT.parent
CONFIG_DIR = PROJECT_ROOT / "config"
RESULTS_DIR = PROJECT_ROOT / "results"
BORG_XLSX = WORKSPACE_ROOT / "materiale" / "Dati" / "Borg.xlsx"

# Soggetti in cui la validazione Polar H10 ha mostrato artefatti lenti residui sull'ECG:
# per questi soggetti l'HR ricostruito non va promosso automaticamente come hr_best.
UNRELIABLE_ECG_REC = {"S02", "S07", "S09", "S10"}

# Soggetti esclusi dal dataset finale Borg:
# S54 ha risposto 0 costante su tutti i 14 punti Borg dall'inizio alla fine.
EXCLUDED_BORG_SUBJECTS = {"S54"}


def parse_hms(s):
    s = str(s or "").strip()
    if not s:
        return math.nan
    parts = s.split(":")
    if len(parts) != 3:
        return math.nan
    try:
        return int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2])
    except ValueError:
        return math.nan


def fmt_hms(sec):
    if not math.isfinite(sec):
        return ""
    sec = sec % 86400.0
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60.0
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def is_truthy(v):
    return str(v or "").strip().lower() in ("y", "yes", "true", "1", "1.0")


def load_partecipanti():
    cfg = {}
    with (CONFIG_DIR / "partecipanti.csv").open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            sid = (r.get("id") or "").strip().upper()
            if sid:
                cfg[sid] = r
    return cfg


def load_borg_xlsx(path):
    """Legge materiale/Dati/Borg.xlsx senza dipendere da openpyxl."""
    NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    borg = {}
    with zipfile.ZipFile(path) as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                for _, el in ET.iterparse(f, events=("end",)):
                    if el.tag == NS + "si":
                        ss.append("".join(el.itertext()))
                        el.clear()
        with z.open("xl/worksheets/sheet1.xml") as f:
            header_map = {}
            r_idx = 0
            for _, el in ET.iterparse(f, events=("end",)):
                if el.tag != NS + "row":
                    continue
                vals = {}
                for c in el:
                    ref = c.attrib.get("r", "")
                    col = "".join(ch for ch in ref if ch.isalpha())
                    ct = c.attrib.get("t", "")
                    v = c.find(NS + "v")
                    if v is not None and v.text is not None:
                        vals[col] = ss[int(v.text)] if ct == "s" else v.text
                el.clear()
                if r_idx == 0:
                    for col, txt in vals.items():
                        header_map[col] = str(txt).strip()
                else:
                    sid = str(vals.get("A", "")).strip().upper()
                    if sid.startswith("S"):
                        row_dict = {}
                        for col, val in vals.items():
                            hname = header_map.get(col, "")
                            if hname.isdigit():
                                try:
                                    row_dict[int(hname)] = float(str(val).replace(",", "."))
                                except ValueError:
                                    pass
                        borg[sid] = row_dict
                r_idx += 1
    return borg


def build_active_windows(subj, protocol, cfg_row):
    """Costruisce le finestre da 180 s di esercizio attivo.
    - Warfighter: riutilizza esattamente gli intervalli di finestre_3min.csv.
    - Pilot: estrae i blocchi EXERCISE da transizioni_fasi.csv (saltando le pause REST
      dello Stroop da 75 s) e applica l'eventuale exercise_end_override (S50, S55).
    """
    end_override_s = parse_hms(cfg_row.get("exercise_end_override", ""))

    if protocol.lower() != "pilot":
        f_win = RESULTS_DIR / subj / "finestre_3min.csv"
        windows = []
        with f_win.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                w = int(float(r["window"]))
                t0 = parse_hms(r["start"])
                t1 = parse_hms(r["end"])
                windows.append({
                    "window_active": w,
                    "minute_nominal": w * 3,
                    "start_s": t0,
                    "end_s": t1,
                    "duration_s": t1 - t0,
                    "stroop_excluded": False,
                })
        windows.sort(key=lambda x: x["window_active"])
        return windows

    # Pilot: leggi blocchi EXERCISE da transizioni_fasi.csv (orario Equivital nominale)
    f_tr = RESULTS_DIR / subj / "transizioni_fasi.csv"
    rows = []
    with f_tr.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            t_eq = parse_hms(r.get("equivital_nominal", ""))
            if math.isfinite(t_eq):
                rows.append((t_eq, (r.get("phase") or "").strip().upper()))

    # Gestione eventuale mezzanotte
    for i in range(1, len(rows)):
        if rows[i][0] < rows[i - 1][0] - 43200.0:
            rows[i] = (rows[i][0] + 86400.0, rows[i][1])

    # Estrai blocchi (start, end) in cui phase == EXERCISE
    ex_blocks = []
    in_ex = False
    b_start = None
    for t_eq, ph in rows:
        if ph == "EXERCISE" and not in_ex:
            b_start = t_eq
            in_ex = True
        elif ph != "EXERCISE" and in_ex:
            ex_blocks.append((b_start, t_eq))
            in_ex = False
            b_start = None
    if in_ex and b_start is not None:
        if math.isfinite(end_override_s):
            ex_blocks.append((b_start, end_override_s))

    # Applica exercise_end_override (es. S50 -> 16:57:24, S55 -> 17:37:30)
    if math.isfinite(end_override_s):
        clipped = []
        for a, b in ex_blocks:
            if a >= end_override_s:
                continue
            clipped.append((a, min(b, end_override_s)))
        ex_blocks = clipped

    # Taglia ciascun blocco attivo in finestre da 180 s (tolleranza 5 s sul bordo finale)
    windows = []
    w_idx = 0
    for b_idx, (a, b) in enumerate(ex_blocks):
        cur = a
        while cur + 175.0 <= b:
            nxt = min(cur + 180.0, b)
            w_idx += 1
            windows.append({
                "window_active": w_idx,
                "minute_nominal": w_idx * 3,
                "start_s": cur,
                "end_s": nxt,
                "duration_s": nxt - cur,
                "stroop_excluded": b_idx > 0,  # True dopo la prima pausa Stroop esclusa
            })
            cur += 180.0
        # Caso speciale S50: il 2° blocco dura 645 s (3*180 + 105 s) fino allo stop a 16:57:24
        # (non inventiamo una finestra corta < 175 s; restano le 6 finestre complete da 180 s).
    return windows


def load_hr_br_5s(subj):
    # Carica i timestamp marcati non VALID dal QC ufficiale (incluso low_br_confidence,
    # che non e' presente come colonna dentro hr_br_grezzi_5s.csv).
    bad_hr_ts = set()
    bad_br_ts = set()
    p_qc_bad = RESULTS_DIR / subj / "quality_control" / "qc_hr_br_da_verificare.csv"
    if p_qc_bad.is_file():
        with p_qc_bad.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                ts_k = (r.get("timestamp") or "").strip()
                if not ts_k:
                    continue
                if (r.get("hr_qc") or "").strip().upper() != "VALID":
                    bad_hr_ts.add(ts_k)
                if (r.get("br_qc") or "").strip().upper() != "VALID":
                    bad_br_ts.add(ts_k)

    p = RESULTS_DIR / subj / "hr_br_grezzi_5s.csv"
    t_arr, hr_v, hr_ok, br_v, br_ok = [], [], [], [], []
    prev = None
    shift = 0.0
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            ts_raw = (r.get("timestamp") or "").strip()
            clk = parse_hms(ts_raw)
            if not math.isfinite(clk):
                continue
            if prev is not None and clk < prev - 43200.0:
                shift += 86400.0
            prev = clk
            t = clk + shift

            def to_f(key):
                s = (r.get(key) or "").strip()
                try:
                    return float(s.replace(",", ".")) if s else math.nan
                except ValueError:
                    return math.nan

            hr = to_f("hr")
            br = to_f("br")
            low_hr = is_truthy(r.get("low_hr_confidence"))
            sat = is_truthy(r.get("ecg_saturation"))
            low_br = is_truthy(r.get("low_br_confidence"))

            t_arr.append(t)
            hr_v.append(hr)
            hr_ok.append(
                math.isfinite(hr) and 60.0 <= hr <= 220.0
                and not low_hr and not sat and (ts_raw not in bad_hr_ts)
            )
            br_v.append(br)
            br_ok.append(
                math.isfinite(br) and 0.0 < br <= 50.0
                and not low_br and (ts_raw not in bad_br_ts)
            )
    return (
        np.array(t_arr, dtype=np.float64),
        np.array(hr_v, dtype=np.float64),
        np.array(hr_ok, dtype=bool),
        np.array(br_v, dtype=np.float64),
        np.array(br_ok, dtype=bool),
    )


def load_hr_rec(subj):
    p5 = RESULTS_DIR / subj / "ecg_hr_reconstruction" / "hr_ricostruito_5s.csv"
    pi = RESULTS_DIR / subj / "ecg_hr_reconstruction" / "ibi_ricostruiti.csv"
    t5, h5 = [], []
    if p5.is_file():
        with p5.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                t5.append(float(r["t_s"]))
                h5.append(float(r["hr_rec_bpm"]))
    ti, ibi = [], []
    if pi.is_file():
        with pi.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                ti.append(float(r["t_s"]))
                ibi.append(float(r["ibi_ms"]))
    return (
        np.array(t5, dtype=np.float64),
        np.array(h5, dtype=np.float64),
        np.array(ti, dtype=np.float64),
        np.array(ibi, dtype=np.float64),
    )


def load_acc_1s(subj):
    p = RESULTS_DIR / subj / "accelerazione_1s.csv"
    t_arr, m_arr, s_arr = [], [], []
    prev = None
    shift = 0.0
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            clk = parse_hms(r.get("timestamp", ""))
            if not math.isfinite(clk):
                continue
            if prev is not None and clk < prev - 43200.0:
                shift += 86400.0
            prev = clk
            t_arr.append(clk + shift)
            m_arr.append(float(r["acc_mean"]))
            s_arr.append(float(r["acc_std"]))
    return np.array(t_arr, dtype=np.float64), np.array(m_arr, dtype=np.float64), np.array(s_arr, dtype=np.float64)


def series_stats(t_vals, y_vals, duration_s, expected_step_s=5.0):
    n = len(y_vals)
    exp = max(1.0, round(duration_s / expected_step_s))
    cov = min(100.0, 100.0 * n / exp)
    if n < 3:
        return math.nan, math.nan, math.nan, math.nan, cov
    mean_v = float(np.mean(y_vals))
    med_v = float(np.median(y_vals))
    std_v = float(np.std(y_vals))
    # Pendenza lineare (unita'/minuto)
    t_min = (t_vals - t_vals[0]) / 60.0
    if float(np.std(t_min)) > 1e-6:
        slope = float(np.polyfit(t_min, y_vals, 1)[0])
    else:
        slope = math.nan
    return mean_v, med_v, std_v, slope, cov


def r2(v):
    return round(v, 2) if (v is not None and math.isfinite(v)) else ""


def main():
    parser = argparse.ArgumentParser(description="Costruisce dataset_borg_wearable.csv (solo Equivital).")
    parser.add_argument("--out", default=str(RESULTS_DIR / "dataset_borg_wearable.csv"), help="Percorso CSV di uscita")
    parser.add_argument("--include-s54", action="store_true", help="Include anche S54 (escluso di default per Borg=0 costante)")
    args = parser.parse_args()

    cfg = load_partecipanti()
    borg_all = load_borg_xlsx(BORG_XLSX)

    subjects = sorted(
        (p.name for p in RESULTS_DIR.iterdir()
         if p.is_dir() and p.name.startswith("S") and (p / "finestre_3min.csv").is_file()
         and (args.include_s54 or p.name not in EXCLUDED_BORG_SUBJECTS)),
        key=lambda s: int(s[1:])
    )

    dataset_rows = []
    subj_stats = []

    for subj in subjects:
        crow = cfg.get(subj, {})
        protocol = (crow.get("protocol") or "Warfighter").strip()
        windows = build_active_windows(subj, protocol, crow)
        borg_s = borg_all.get(subj, {})

        t_hb, hr_v, hr_ok, br_v, br_ok = load_hr_br_5s(subj)
        t_r5, h_r5, t_ib, ibi_v = load_hr_rec(subj)
        t_ac, ac_m, ac_s = load_acc_1s(subj)

        n_ml_full = 0
        n_ml_br = 0
        n_with_borg = 0

        for w in windows:
            ws, we, dur = w["start_s"], w["end_s"], w["duration_s"]
            m_nom = w["minute_nominal"]
            borg_val = borg_s.get(m_nom, math.nan)
            has_borg = math.isfinite(borg_val)
            if has_borg:
                n_with_borg += 1

            # HR originale VALID
            mh = (t_hb >= ws) & (t_hb < we) & hr_ok
            ho_m, ho_med, ho_sd, ho_sl, ho_cov = series_stats(t_hb[mh], hr_v[mh], dur, 5.0)

            # HR ricostruito da ECG
            mr = (t_r5 >= ws) & (t_r5 < we)
            hr_m, hr_med, hr_sd, hr_sl, hr_cov = series_stats(t_r5[mr], h_r5[mr], dur, 5.0)

            # Scelta HR migliore (solo Equivital):
            # 1) ORIG se copertura >= 80%
            # 2) REC_ECG se copertura >= 80% e soggetto non nella lista ECG rumorosi
            # 3) altrimenti la fonte con copertura maggiore (marcata LOW_COV)
            can_trust_rec = subj not in UNRELIABLE_ECG_REC
            if ho_cov >= 80.0:
                hb_m, hb_med, hb_sd, hb_sl, hb_cov, hb_src = ho_m, ho_med, ho_sd, ho_sl, ho_cov, "ORIG"
            elif can_trust_rec and hr_cov >= 80.0:
                hb_m, hb_med, hb_sd, hb_sl, hb_cov, hb_src = hr_m, hr_med, hr_sd, hr_sl, hr_cov, "REC_ECG"
            else:
                if can_trust_rec and hr_cov > ho_cov:
                    hb_m, hb_med, hb_sd, hb_sl, hb_cov, hb_src = hr_m, hr_med, hr_sd, hr_sl, hr_cov, "LOW_COV_REC"
                else:
                    hb_m, hb_med, hb_sd, hb_sl, hb_cov, hb_src = ho_m, ho_med, ho_sd, ho_sl, ho_cov, "LOW_COV_ORIG"

            # RMSSD da IBI ricostruiti (solo se soggetto affidabile su ECG)
            rmssd = math.nan
            if can_trust_rec and len(t_ib) > 0:
                mi = (t_ib >= ws) & (t_ib < we)
                if np.sum(mi) >= 10:
                    ti_w = t_ib[mi]
                    ib_w = ibi_v[mi]
                    consec = np.diff(ti_w) < 1.5
                    diffs = np.diff(ib_w)[consec]
                    if len(diffs) >= 8:
                        rmssd = float(np.sqrt(np.mean(diffs ** 2)))

            # BR Equivital VALID
            mb = (t_hb >= ws) & (t_hb < we) & br_ok
            br_m, br_med, br_sd, br_sl, br_cov = series_stats(t_hb[mb], br_v[mb], dur, 5.0)

            # ACC 1 s
            ma = (t_ac >= ws) & (t_ac < we)
            n_acc = int(np.sum(ma))
            acc_cov = min(100.0, 100.0 * n_acc / max(1.0, dur))
            if n_acc >= 10:
                acc_m_avg = float(np.mean(ac_m[ma]))
                acc_s_mean = float(np.mean(ac_s[ma]))
                acc_s_med = float(np.median(ac_s[ma]))
                q75, q25 = np.percentile(ac_s[ma], [75, 25])
                acc_s_iqr = float(q75 - q25)
            else:
                acc_m_avg = acc_s_mean = acc_s_med = acc_s_iqr = math.nan

            ml_full = has_borg and (hb_cov >= 80.0) and (br_cov >= 80.0) and (acc_cov >= 80.0) and (hb_src in ("ORIG", "REC_ECG"))
            ml_br = has_borg and (br_cov >= 80.0) and (acc_cov >= 80.0)
            if ml_full:
                n_ml_full += 1
            if ml_br:
                n_ml_br += 1

            dataset_rows.append({
                "subject": subj,
                "protocol": protocol,
                "window_active": w["window_active"],
                "minute_nominal": m_nom,
                "start_eq": fmt_hms(ws),
                "end_eq": fmt_hms(we),
                "duration_s": round(dur, 1),
                "stroop_pause_excluded": w["stroop_excluded"],
                "flag_constant_zero_borg": (subj == "S54"),
                "borg_cr10": borg_val if has_borg else "",
                "hr_best_source": hb_src,
                "hr_best_cov_pct": r2(hb_cov),
                "hr_best_mean_bpm": r2(hb_m),
                "hr_best_median_bpm": r2(hb_med),
                "hr_best_std_bpm": r2(hb_sd),
                "hr_best_slope_bpm_min": r2(hb_sl),
                "hr_orig_cov_pct": r2(ho_cov),
                "hr_rec_cov_pct": r2(hr_cov),
                "rmssd_ms": r2(rmssd),
                "br_cov_pct": r2(br_cov),
                "br_mean_rpm": r2(br_m),
                "br_median_rpm": r2(br_med),
                "br_std_rpm": r2(br_sd),
                "br_slope_rpm_min": r2(br_sl),
                "acc_cov_pct": r2(acc_cov),
                "acc_mean_avg": r2(acc_m_avg),
                "acc_std_mean": r2(acc_s_mean),
                "acc_std_median": r2(acc_s_med),
                "acc_std_iqr": r2(acc_s_iqr),
                "ml_ready_hr_br_acc": ml_full,
                "ml_ready_br_acc": ml_br,
            })

        subj_stats.append((subj, protocol, len(windows), n_with_borg, n_ml_full, n_ml_br))

    out_csv = Path(args.out)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dataset_rows[0].keys()))
        w.writeheader()
        w.writerows(dataset_rows)

    # Report testuale leggibile
    tot_w = len(dataset_rows)
    tot_borg = sum(1 for r in dataset_rows if r["borg_cr10"] != "")
    tot_full = sum(1 for r in dataset_rows if r["ml_ready_hr_br_acc"])
    tot_br = sum(1 for r in dataset_rows if r["ml_ready_br_acc"])
    tot_rec_used = sum(1 for r in dataset_rows if r["ml_ready_hr_br_acc"] and r["hr_best_source"] == "REC_ECG")
    excl_note = "S54 escluso (Borg costante a 0 su tutti i 14 punti)." if not args.include_s54 else "S54 incluso (--include-s54)."

    lines = [
        "CAPSARII | DATASET FINALE WEARABLE CON TARGET BORG CR10",
        "Solo canali Equivital (HR originale + HR/IBI ricostruiti da ECG + BR + ACC).",
        "Pilot: finestre sul TEMPO ATTIVO (pause Stroop da 75 s escluse); S55 tagliato a 17:37:30 (t=24 min attivi).",
        f"Esclusioni target: {excl_note}",
        "",
        f"Soggetti inclusi:                {len(subjects)}",
        f"Finestre attive totali:          {tot_w}",
        f"Finestre con Borg CR10 presente: {tot_borg}/{tot_w}",
        f"ML-ready (HR + BR + ACC + Borg): {tot_full}/{tot_w} ({100.0*tot_full/tot_w:.1f}%) — di cui {tot_rec_used} recuperate grazie a ECG grezzo",
        f"ML-ready (BR + ACC + Borg):      {tot_br}/{tot_w} ({100.0*tot_br/tot_w:.1f}%)",
        "",
        "Riepilogo per soggetto:",
        f"{'ID':4s} {'Prot':10s} {'Fin':>3s} {'Borg':>4s} {'HR+BR+ACC':>9s} {'BR+ACC':>6s}",
    ]
    for s, pr, nw, nb, nf, nbr in subj_stats:
        lines.append(f"{s:4s} {pr:10s} {nw:3d} {nb:4d} {nf:9d} {nbr:6d}")

    rep_path = out_csv.with_name(out_csv.stem + "_report.txt")
    rep_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Genera la matrice visiva nello stesso stile di results/qc_audit/matrici/
    all_subjects = sorted(
        (p.name for p in RESULTS_DIR.iterdir()
         if p.is_dir() and p.name.startswith("S") and (p / "finestre_3min.csv").is_file()),
        key=lambda s: int(s[1:])
    )
    row_lookup = {(r["subject"], int(r["window_active"])): r for r in dataset_rows}
    n_rows = len(all_subjects)
    n_cols = 10
    status_grid = np.full((n_rows, n_cols), np.nan, dtype=float)  # 1 = presa, 0 = scartata, nan = ND
    label_grid = [["" for _ in range(n_cols)] for _ in range(n_rows)]

    for i, s in enumerate(all_subjects):
        borg_s = borg_all.get(s, {})
        for j in range(n_cols):
            w_num = j + 1
            r = row_lookup.get((s, w_num))
            if r is not None:
                bval = r["borg_cr10"]
                btxt = (f"{int(bval)}" if float(bval).is_integer() else f"{float(bval):g}") if bval != "" else "—"
                if r["ml_ready_hr_br_acc"]:
                    status_grid[i, j] = 1.0
                    label_grid[i][j] = f"{btxt}*" if r["hr_best_source"] == "REC_ECG" else btxt
                else:
                    status_grid[i, j] = 0.0
                    label_grid[i][j] = btxt
            elif s in EXCLUDED_BORG_SUBJECTS and not args.include_s54:
                # S54 escluso per Borg costante a 0: mostrato in rosso con il suo valore 0
                bval = borg_s.get(w_num * 3, math.nan)
                if math.isfinite(bval):
                    status_grid[i, j] = 0.0
                    label_grid[i][j] = f"{int(bval)}" if float(bval).is_integer() else f"{bval:g}"
                else:
                    label_grid[i][j] = "ND"
            else:
                label_grid[i][j] = "ND"

    fig, ax = plt.subplots(figsize=(max(8, n_cols * 0.85), max(4, n_rows * 0.42 + 2)))
    cmap = ListedColormap(["#bd5252", "#27845f"])
    cmap.set_bad("#dddddd")
    norm = BoundaryNorm([-0.5, 0.5, 1.5], cmap.N)
    ax.imshow(status_grid, cmap=cmap, norm=norm, aspect="auto")
    ax.set_xticks(range(n_cols), labels=list(range(1, n_cols + 1)))
    ax.set_yticks(range(n_rows), labels=all_subjects)
    for i in range(n_rows):
        for j in range(n_cols):
            is_valid = np.isfinite(status_grid[i, j])
            ax.text(
                j, i, label_grid[i][j],
                ha="center", va="center", fontsize=8.5,
                fontweight="bold" if is_valid else "normal",
                color="white" if is_valid else "black"
            )
    ax.set_xlabel("Finestra attiva da 3 minuti (1 = 3 min ... 10 = 30 min)")
    ax.set_title(
        f"Dataset Finale Wearable | Valore = Borg CR10 ({tot_full} prese in verde, {int(np.sum(status_grid == 0))} scartate in rosso)\n"
        "* = recuperata da ECG grezzo  |  ND = finestra assente (stop anticipato)  |  S54 escluso (Borg = 0 costante)",
        fontsize=9.5
    )
    fig.tight_layout()
    mat_dir = RESULTS_DIR / "qc_audit" / "matrici"
    mat_dir.mkdir(parents=True, exist_ok=True)
    mat_path = mat_dir / "matrice_dataset_finale_borg.png"
    fig.savefig(mat_path, dpi=150)
    plt.close(fig)

    print("\n".join(lines))
    print(f"\nDataset salvato in: {out_csv}")
    print(f"Report salvato in:  {rep_path}")
    print(f"Matrice salvata in: {mat_path}")


if __name__ == "__main__":
    main()
