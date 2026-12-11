#!/usr/bin/env python3
"""CAPSARII: ricostruzione del battito cardiaco (HR) e degli intervalli IBI
a partire dal tracciato ECG grezzo a 256 Hz (Equivital EQ02+ ECG1/ECG2).

Fasi implementate:
  1. Screening per segmenti da 10 s (copertura, gap, rail ±5,62, clipping/flatline,
     analisi spettrale Welch Low/Mid e picchi stretti a 50 Hz).
  2. Selezione automatica della derivazione migliore (ECG1 vs ECG2) per segmento.
  3. Filtraggio a fase zero (passa-banda + notch 50 Hz mirato solo dove rilevato).
  4. Rilevamento picchi R (Pan-Tompkins adattivo), calcolo IBI/HR e controllo
     anti-artefatti (soglie fisiologiche + salti anomali + regolarità).
  5. Validazione esterna contro la fascia Polar H10 (file COSMED, solo per verifica
     di accuratezza, MAI in sostituzione del segnale indossabile Equivital).

Uso:
  python src/ricostruisci_hr_da_ecg.py --id S19
  python src/ricostruisci_hr_da_ecg.py --id S03 S19 S01
  python src/ricostruisci_hr_da_ecg.py --all
"""
import argparse
import csv
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from scipy.signal import butter, iirnotch, sosfiltfilt, filtfilt, welch, find_peaks
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"

# Parametri operativi (allineati alle Parti II-IV del progetto)
FS = 256.0
SEG_LEN_S = 10.0
RAIL_LOW = -5.63
RAIL_HIGH = 5.62
RAIL_MAX_FRAC = 0.01       # 1% campioni ai rail -> segmento non affidabile
FLATLINE_RUN_S = 0.25      # 0.25 s costante (64 campioni) -> flatline/clipping
MIN_SEG_COV = 0.95         # copertura minima 95%
MAX_GAP_S = 0.05           # gap massimo 50 ms
NOTCH_PROM_DB = 10.0       # soglia prominenza 50 Hz (dB)
MAX_LOW_MID_RATIO = 2.0    # scarta segmenti dominati da oscillazioni lente senza QRS
MIN_IBI_MS = 272.0         # ~220 bpm
MAX_IBI_MS = 1333.0        # ~45 bpm
MAX_IBI_JUMP_FRAC = 0.25   # salto massimo ±25% rispetto alla mediana locale
MAX_SEG_IQR_RATIO = 0.35   # controllo di regolarità su 10 s (scarta rumore caotico)


def parse_hms_fast(s):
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


def load_windows_and_offset(subj, results_dir):
    f_pipe = results_dir / subj / "finestre_3min.csv"
    f_qc = results_dir / subj / "quality_control" / "qc_finestre_3min.csv"
    if not f_pipe.is_file():
        raise FileNotFoundError(f"Manca {f_pipe}")

    qc_map = {}
    if f_qc.is_file():
        with f_qc.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                w = int(float(r["window"]))
                cov_s = r.get("hr_valid_coverage_pct_approx", "")
                qc_map[w] = float(cov_s) if cov_s not in ("", "nan", "NaN", None) else math.nan

    windows = []
    cosmed_offset = 0.0
    with f_pipe.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            w = int(float(r["window"]))
            t0 = parse_hms_fast(r["start"])
            t1 = parse_hms_fast(r["end"])
            dur = float(r["duration_s"])
            off_s = r.get("cosmed_offset_seconds", "0")
            try:
                cosmed_offset = float(off_s) if off_s not in ("", None) else 0.0
            except ValueError:
                cosmed_offset = 0.0
            windows.append({
                "window": w,
                "start_s": t0,
                "end_s": t1,
                "duration_s": dur,
                "hr_orig_cov_pct": qc_map.get(w, math.nan),
            })
    windows.sort(key=lambda x: x["window"])
    for i in range(1, len(windows)):
        if windows[i]["start_s"] < windows[i - 1]["start_s"] - 43200.0:
            windows[i]["start_s"] += 86400.0
        if windows[i]["end_s"] < windows[i]["start_s"] - 43200.0:
            windows[i]["end_s"] += 86400.0
    if windows and windows[0]["end_s"] < windows[0]["start_s"] - 43200.0:
        windows[0]["end_s"] += 86400.0
    return windows, cosmed_offset


def load_orig_hr(subj, results_dir, t_min, t_max):
    p = results_dir / subj / "hr_br_grezzi_5s.csv"
    if not p.is_file():
        return np.array([]), np.array([])
    ts, vals = [], []
    prev = None
    shift = 0.0
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            clk = parse_hms_fast(r.get("timestamp", ""))
            if not math.isfinite(clk):
                continue
            if prev is not None and clk < prev - 43200.0:
                shift += 86400.0
            prev = clk
            t = clk + shift
            if t < t_min or t > t_max:
                continue
            raw = (r.get("hr") or "").strip()
            try:
                v = float(raw.replace(",", ".")) if raw else math.nan
            except ValueError:
                v = math.nan
            low_c = str(r.get("low_hr_confidence") or "").strip().lower() in ("y", "yes", "true", "1", "1.0")
            sat = str(r.get("ecg_saturation") or "").strip().lower() in ("y", "yes", "true", "1", "1.0")
            if math.isfinite(v) and 60.0 <= v <= 220.0 and not low_c and not sat:
                ts.append(t)
                vals.append(v)
    return np.array(ts, dtype=np.float64), np.array(vals, dtype=np.float64)


def read_ecg_csv(path, t_min, t_max):
    t_arr, e1_arr, e2_arr = [], [], []
    prev_clk = None
    day_shift = 0.0
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.readline()
        delim = "\t" if "\t" in sample else (";" if sample.count(";") > sample.count(",") else ",")
        f.seek(0)
        reader = csv.reader(f, delimiter=delim)
        raw_hdr = next(reader)
        hdr = {str(v).strip().lower(): i for i, v in enumerate(raw_hdr)}
        ti = hdr["time (hh:mm:ss.000)"]
        i1 = hdr["ecg lead 1"]
        i2 = hdr["ecg lead 2"]
        max_i = max(ti, i1, i2)
        for row in reader:
            if len(row) <= max_i:
                continue
            clk = parse_hms_fast(row[ti])
            if not math.isfinite(clk):
                continue
            if prev_clk is not None and clk < prev_clk - 43200.0:
                day_shift += 86400.0
            prev_clk = clk
            t = clk + day_shift
            if t < t_min:
                continue
            if t > t_max + 30.0:
                break
            if t > t_max:
                continue
            s1, s2 = row[i1].strip(), row[i2].strip()
            try:
                v1 = float(s1.replace(",", ".")) if s1 else math.nan
            except ValueError:
                v1 = math.nan
            try:
                v2 = float(s2.replace(",", ".")) if s2 else math.nan
            except ValueError:
                v2 = math.nan
            t_arr.append(t)
            e1_arr.append(v1)
            e2_arr.append(v2)
    return np.array(t_arr, dtype=np.float64), np.array(e1_arr, dtype=np.float64), np.array(e2_arr, dtype=np.float64)


def read_ecg_xlsx(path, t_min, t_max):
    NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    t_arr, e1_arr, e2_arr = [], [], []
    prev_clk = None
    day_shift = 0.0
    with zipfile.ZipFile(path) as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                for _, el in ET.iterparse(f, events=("end",)):
                    if el.tag == NS + "si":
                        ss.append("".join(el.itertext()))
                        el.clear()
        sheets = sorted(
            (n for n in z.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")),
            key=lambda s: int("".join(ch for ch in s if ch.isdigit()) or "0")
        )
        for sname in sheets:
            col_t = col_e1 = col_e2 = None
            with z.open(sname) as f:
                for _, el in ET.iterparse(f, events=("end",)):
                    if el.tag != NS + "row":
                        continue
                    if col_t is None:
                        row_map = {}
                        for c in el:
                            ref = c.attrib.get("r", "")
                            col = "".join(ch for ch in ref if ch.isalpha())
                            ct = c.attrib.get("t", "")
                            v = c.find(NS + "v")
                            if v is not None and v.text is not None:
                                txt = ss[int(v.text)] if ct == "s" else v.text
                                row_map[txt.strip().lower()] = col
                        if "ecg lead 1" in row_map and "time (hh:mm:ss.000)" in row_map:
                            col_t = row_map["time (hh:mm:ss.000)"]
                            col_e1 = row_map["ecg lead 1"]
                            col_e2 = row_map["ecg lead 2"]
                        el.clear()
                        continue

                    vt = ve1 = ve2 = None
                    for c in el:
                        ref = c.attrib.get("r", "")
                        col = "".join(ch for ch in ref if ch.isalpha())
                        if col != col_t and col != col_e1 and col != col_e2:
                            continue
                        v = c.find(NS + "v")
                        if v is None or v.text is None:
                            continue
                        if col == col_t:
                            ct = c.attrib.get("t", "")
                            vt = ss[int(v.text)] if ct == "s" else v.text
                        elif col == col_e1:
                            ve1 = v.text
                        elif col == col_e2:
                            ve2 = v.text
                    el.clear()
                    if vt is None:
                        continue
                    try:
                        clk = (float(vt) % 1.0) * 86400.0
                    except ValueError:
                        clk = parse_hms_fast(str(vt))
                    if not math.isfinite(clk):
                        continue
                    if prev_clk is not None and clk < prev_clk - 43200.0:
                        day_shift += 86400.0
                    prev_clk = clk
                    t = clk + day_shift
                    if t < t_min or t > t_max:
                        continue
                    try:
                        e1 = float(ve1) if ve1 is not None else math.nan
                    except ValueError:
                        e1 = math.nan
                    try:
                        e2 = float(ve2) if ve2 is not None else math.nan
                    except ValueError:
                        e2 = math.nan
                    t_arr.append(t)
                    e1_arr.append(e1)
                    e2_arr.append(e2)
    return np.array(t_arr, dtype=np.float64), np.array(e1_arr, dtype=np.float64), np.array(e2_arr, dtype=np.float64)


def find_xlsx_sheet_by_name(z, target_name="Data"):
    """Trova il percorso XML interno di un foglio specifico in un file .xlsx."""
    if "xl/workbook.xml" not in z.namelist() or "xl/_rels/workbook.xml.rels" not in z.namelist():
        return "xl/worksheets/sheet1.xml"
    rels = {}
    with z.open("xl/_rels/workbook.xml.rels") as f:
        root = ET.parse(f).getroot()
        for el in root:
            rid = el.attrib.get("Id")
            tgt = el.attrib.get("Target", "")
            if rid and tgt:
                rels[rid] = tgt.lstrip("/")
    with z.open("xl/workbook.xml") as f:
        root = ET.parse(f).getroot()
        for el in root.iter():
            if el.tag.endswith("}sheet") or el.tag == "sheet":
                name = el.attrib.get("name", "")
                if name.strip().lower() == target_name.lower():
                    for k, v in el.attrib.items():
                        if k.endswith("}id") or k == "r:id":
                            tgt = rels.get(v, "")
                            if tgt:
                                return tgt if tgt.startswith("xl/") else f"xl/{tgt}"
    return "xl/worksheets/sheet1.xml"


def read_polar_hr_cosmed(subj, cosmed_offset, t_min, t_max):
    """Legge l'HR Polar H10 dai file COSMED (.xlsx) SOLO per validazione esterna."""
    NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    sdir = DATA_DIR / subj
    cosmed_files = sorted(
        p for p in sdir.iterdir()
        if re.fullmatch(re.escape(subj) + r"(?:\(2\)|[a-z])\.(xlsx|xlsm)", p.name, re.I)
    )
    ts_all, hr_all = [], []
    for path in cosmed_files:
        with zipfile.ZipFile(path) as z:
            ss = []
            if "xl/sharedStrings.xml" in z.namelist():
                with z.open("xl/sharedStrings.xml") as f:
                    for _, el in ET.iterparse(f, events=("end",)):
                        if el.tag == NS + "si":
                            ss.append("".join(el.itertext()))
                            el.clear()
            sheet_name = find_xlsx_sheet_by_name(z, "Data")
            if sheet_name not in z.namelist():
                continue
            col_t = col_hr = None
            test_time_s = math.nan
            r_idx = 0
            with z.open(sheet_name) as f:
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
                            low = str(txt).strip().lower()
                            if low == "t":
                                col_t = col
                            elif low == "hr":
                                col_hr = col
                    if r_idx < 5:
                        cols_ord = sorted(vals.keys(), key=lambda x: (len(x), x))
                        for ci, col in enumerate(cols_ord[:-1]):
                            if str(vals[col]).strip().lower() == "test time":
                                nxt = vals[cols_ord[ci + 1]]
                                try:
                                    test_time_s = (float(nxt) % 1.0) * 86400.0
                                except ValueError:
                                    test_time_s = parse_hms_fast(nxt)
                    if r_idx >= 3 and col_t and col_hr and math.isfinite(test_time_s):
                        vt = vals.get(col_t)
                        vh = vals.get(col_hr)
                        if vt is not None and vh is not None:
                            try:
                                fv = float(vt)
                                t_rel = fv * 86400.0 if 0 <= fv < 1.0 else fv
                                hr_v = float(vh)
                                if math.isfinite(hr_v) and 30.0 <= hr_v <= 240.0:
                                    t_eq = test_time_s + t_rel + cosmed_offset
                                    if t_min - 5.0 <= t_eq <= t_max + 5.0:
                                        ts_all.append(t_eq)
                                        hr_all.append(hr_v)
                            except ValueError:
                                pass
                    r_idx += 1
    if not ts_all:
        return np.array([]), np.array([])
    order = np.argsort(ts_all)
    return np.array(ts_all, dtype=np.float64)[order], np.array(hr_all, dtype=np.float64)[order]


def longest_constant_run(arr):
    if len(arr) < 2:
        return len(arr)
    diffs = np.diff(arr)
    is_same = (diffs == 0)
    if not np.any(is_same):
        return 1
    padded = np.concatenate(([False], is_same, [False]))
    starts = np.where(~padded[:-1] & padded[1:])[0]
    ends = np.where(padded[:-1] & ~padded[1:])[0]
    return int((ends - starts).max()) + 1


def evaluate_lead_segment(t_seg, y_seg):
    """Screening fisico e spettrale di un segmento ECG da 10 s."""
    finite = np.isfinite(y_seg)
    n_obs = int(np.sum(finite))
    expected = SEG_LEN_S * FS
    cov = n_obs / expected
    if cov < MIN_SEG_COV or n_obs < 1024:
        return {"pass": False, "reason": "low_coverage", "low_mid": math.inf, "notch_50hz": False}

    t_f = t_seg[finite]
    y_f = y_seg[finite]
    max_gap = float(np.max(np.diff(t_f))) if len(t_f) > 1 else math.inf
    if max_gap > MAX_GAP_S:
        return {"pass": False, "reason": "gap", "low_mid": math.inf, "notch_50hz": False}

    rail_frac = float(np.mean((y_f <= RAIL_LOW) | (y_f >= RAIL_HIGH)))
    if rail_frac >= RAIL_MAX_FRAC:
        return {"pass": False, "reason": "rail", "low_mid": math.inf, "notch_50hz": False}

    max_const = longest_constant_run(y_f)
    if max_const >= int(FLATLINE_RUN_S * FS):
        return {"pass": False, "reason": "flatline_or_clip", "low_mid": math.inf, "notch_50hz": False}

    if float(np.std(y_f)) < 1e-4:
        return {"pass": False, "reason": "zero_std", "low_mid": math.inf, "notch_50hz": False}

    # Analisi spettrale Welch (Hann 1024, overlap 512)
    freqs, psd = welch(y_f, fs=FS, window="hann", nperseg=1024, noverlap=512, detrend="constant")
    low_p = float(np.trapezoid(psd[(freqs >= 0.5) & (freqs <= 5.0)], freqs[(freqs >= 0.5) & (freqs <= 5.0)]))
    mid_p = float(np.trapezoid(psd[(freqs >= 15.0) & (freqs <= 40.0)], freqs[(freqs >= 15.0) & (freqs <= 40.0)]))
    low_mid = low_p / max(mid_p, 1e-12)

    # Verifica picco stretto 50 Hz (49.5-50.5 vs fondo 45-48 & 52-55 Hz)
    m_peak = (freqs >= 49.5) & (freqs <= 50.5)
    m_bg = ((freqs >= 45.0) & (freqs <= 48.0)) | ((freqs >= 52.0) & (freqs <= 55.0))
    p_50 = float(np.max(psd[m_peak])) if np.any(m_peak) else 0.0
    p_bg = float(np.median(psd[m_bg])) if np.any(m_bg) else 1e-12
    prom_50_db = 10.0 * math.log10(max(p_50, 1e-15) / max(p_bg, 1e-15))
    notch_50 = prom_50_db >= NOTCH_PROM_DB

    if low_mid > MAX_LOW_MID_RATIO:
        return {"pass": False, "reason": "high_low_mid", "low_mid": low_mid, "notch_50hz": notch_50}

    return {"pass": True, "reason": "ok", "low_mid": low_mid, "notch_50hz": notch_50}


def detect_r_peaks_segment(t_pad, y_pad, t_seg_start, t_seg_end, apply_notch=False):
    """Filtraggio a fase zero + Pan-Tompkins adattivo + raffinamento locale picchi R."""
    # Interpolazione solo di eventuali NaN isolati interni (già filtrati da cov >= 95%)
    n = len(y_pad)
    if n < 512:
        return np.array([])
    y = y_pad.copy()
    bad = ~np.isfinite(y)
    if np.any(bad):
        if np.all(bad):
            return np.array([])
        idx = np.arange(n)
        y[bad] = np.interp(idx[bad], idx[~bad], y[~bad])

    if apply_notch:
        b_n, a_n = iirnotch(50.0, Q=30.0, fs=FS)
        y = filtfilt(b_n, a_n, y)

    # 1) Segnale ECG pulito per raffinamento picco (0.5 - 40 Hz)
    sos_clean = butter(4, [0.5, 40.0], btype="bandpass", fs=FS, output="sos")
    y_clean = sosfiltfilt(sos_clean, y)

    # 2) Banda QRS stretta (5 - 25 Hz) per energia Pan-Tompkins
    sos_qrs = butter(4, [5.0, 25.0], btype="bandpass", fs=FS, output="sos")
    y_qrs = sosfiltfilt(sos_qrs, y)

    # Derivata + quadrato + integrazione a finestra mobile (120 ms)
    dy = np.diff(y_qrs, prepend=y_qrs[0])
    sq = dy * dy
    win_n = max(5, int(round(0.12 * FS)))
    kernel = np.ones(win_n, dtype=np.float64) / win_n
    mwi = np.convolve(sq, kernel, mode="same")

    # Soglia adattiva robusta sulla parte centrale (il segmento vero)
    in_seg = (t_pad >= t_seg_start) & (t_pad < t_seg_end)
    if np.sum(in_seg) < 256:
        return np.array([])
    mwi_seg = mwi[in_seg]
    p95 = float(np.percentile(mwi_seg, 95))
    p25 = float(np.percentile(mwi_seg, 25))
    if p95 <= 1e-10:
        return np.array([])
    thr_height = p25 + 0.28 * (p95 - p25)
    min_dist = int(round(0.26 * FS))  # periodo refrattario ~260 ms (max ~230 bpm)

    peaks_mwi, _ = find_peaks(mwi, height=thr_height, distance=min_dist, prominence=0.18 * (p95 - p25))
    if len(peaks_mwi) == 0:
        return np.array([])

    # Raffinamento sul massimo assoluto di y_clean entro ±60 ms
    rad = int(round(0.06 * FS))
    refined_t = []
    for p in peaks_mwi:
        a = max(0, p - rad)
        b = min(n, p + rad + 1)
        loc = a + int(np.argmax(np.abs(y_clean[a:b])))
        tp = t_pad[loc]
        if t_seg_start <= tp < t_seg_end:
            if not refined_t or (tp - refined_t[-1]) >= 0.25:
                refined_t.append(tp)
    return np.array(refined_t, dtype=np.float64)


def clean_ibis_segment(t_peaks):
    """Calcola IBI (ms) e scarta battiti fisiologicamente impossibili o salti anomali."""
    if len(t_peaks) < 6:
        return np.array([]), np.array([])
    ibis = np.diff(t_peaks) * 1000.0
    t_mid = t_peaks[1:]

    # 1) Range fisiologico
    ok = (ibis >= MIN_IBI_MS) & (ibis <= MAX_IBI_MS)
    ibis = ibis[ok]
    t_mid = t_mid[ok]
    if len(ibis) < 5:
        return np.array([]), np.array([])

    # 2) Filtro salti rispetto alla mediana locale (5 battiti)
    keep = np.ones(len(ibis), dtype=bool)
    for i in range(len(ibis)):
        a = max(0, i - 2)
        b = min(len(ibis), i + 3)
        med = float(np.median(ibis[a:b]))
        if abs(ibis[i] - med) / max(med, 1.0) > MAX_IBI_JUMP_FRAC:
            keep[i] = False
    ibis = ibis[keep]
    t_mid = t_mid[keep]
    if len(ibis) < 5:
        return np.array([]), np.array([])

    # 3) Controllo di regolarità (evita di promuovere rumore caotico)
    q75, q25 = np.percentile(ibis, [75, 25])
    med_all = float(np.median(ibis))
    if (q75 - q25) / max(med_all, 1.0) > MAX_SEG_IQR_RATIO:
        return np.array([]), np.array([])

    return t_mid, ibis


def reconstruct_subject(subj, results_dir=RESULTS_DIR, make_plots=True):
    windows, cosmed_offset = load_windows_and_offset(subj, results_dir)
    t_min = windows[0]["start_s"]
    t_max = windows[-1]["end_s"]

    # Trova file Equivital
    sdir = DATA_DIR / subj
    eq_file = None
    for ext in (".csv", ".xlsx", ".xlsm"):
        cand = sdir / f"{subj}(1){ext}"
        if cand.is_file():
            eq_file = cand
            break
    if eq_file is None:
        raise FileNotFoundError(f"{subj}: file Equivital non trovato in {sdir}")

    # Leggi ECG con margine di 2 s ai bordi per filtraggio pulito
    if eq_file.suffix.lower() == ".csv":
        t_ecg, e1, e2 = read_ecg_csv(eq_file, t_min - 2.0, t_max + 2.0)
    else:
        t_ecg, e1, e2 = read_ecg_xlsx(eq_file, t_min - 2.0, t_max + 2.0)

    t_orig_hr, orig_hr = load_orig_hr(subj, results_dir, t_min, t_max)
    t_polar, polar_hr = read_polar_hr_cosmed(subj, cosmed_offset, t_min, t_max)

    out_dir = results_dir / subj / "ecg_hr_reconstruction"
    out_dir.mkdir(parents=True, exist_ok=True)

    all_ibi_rows = []
    all_5s_rows = []
    win_rows = []
    seg_log = []  # (ss, se, status: 'ECG1'|'ECG2'|'UNREC', notch)

    for w in windows:
        w_num = w["window"]
        ws, we = w["start_s"], w["end_s"]
        n_segs = max(1, int(round((we - ws) / SEG_LEN_S)))

        w_ibis = []
        w_hrs = []
        w_t_beats = []
        n_rec = n_l1 = n_l2 = n_unrec = n_notch = 0

        for s_idx in range(n_segs):
            ss = ws + s_idx * SEG_LEN_S
            se = min(ss + SEG_LEN_S, we)
            if se - ss < 8.0:
                continue

            # Estrazione veloce tramite searchsorted
            i0 = int(np.searchsorted(t_ecg, ss, side="left"))
            i1 = int(np.searchsorted(t_ecg, se, side="left"))
            t_seg = t_ecg[i0:i1]
            q1 = evaluate_lead_segment(t_seg, e1[i0:i1])
            q2 = evaluate_lead_segment(t_seg, e2[i0:i1])

            chosen = None
            apply_notch = False
            if q1["pass"] and q2["pass"]:
                if q1["low_mid"] <= q2["low_mid"]:
                    chosen, apply_notch = "ECG1", q1["notch_50hz"]
                else:
                    chosen, apply_notch = "ECG2", q2["notch_50hz"]
            elif q1["pass"]:
                chosen, apply_notch = "ECG1", q1["notch_50hz"]
            elif q2["pass"]:
                chosen, apply_notch = "ECG2", q2["notch_50hz"]

            if chosen is None:
                n_unrec += 1
                seg_log.append((ss, se, "UNREC", False))
                continue

            # Padding ±1.5 s per filtraggio senza effetti di bordo
            p0 = int(np.searchsorted(t_ecg, ss - 1.5, side="left"))
            p1 = int(np.searchsorted(t_ecg, se + 1.5, side="right"))
            y_pad = e1[p0:p1] if chosen == "ECG1" else e2[p0:p1]
            t_peaks = detect_r_peaks_segment(t_ecg[p0:p1], y_pad, ss, se, apply_notch=apply_notch)
            t_b, ibis = clean_ibis_segment(t_peaks)

            if len(ibis) < 5:
                n_unrec += 1
                seg_log.append((ss, se, "UNREC", False))
                continue

            seg_log.append((ss, se, chosen, apply_notch))

            n_rec += 1
            if chosen == "ECG1":
                n_l1 += 1
            else:
                n_l2 += 1
            if apply_notch:
                n_notch += 1

            hrs = 60000.0 / ibis
            w_t_beats.extend(t_b.tolist())
            w_ibis.extend(ibis.tolist())
            w_hrs.extend(hrs.tolist())

            for tb, ib, hr_v in zip(t_b, ibis, hrs):
                all_ibi_rows.append({
                    "window": w_num,
                    "timestamp": fmt_hms(tb),
                    "t_s": round(tb, 3),
                    "ibi_ms": round(ib, 2),
                    "hr_bpm": round(hr_v, 2),
                    "lead_used": chosen,
                    "notch_50hz": apply_notch,
                })

            # Aggregazione in bin da 5 s (2 bin per segmento da 10 s)
            for b_off in (0.0, 5.0):
                bs, be = ss + b_off, min(ss + b_off + 5.0, se)
                m = (t_b >= bs) & (t_b < be)
                if np.sum(m) >= 2:
                    all_5s_rows.append({
                        "window": w_num,
                        "timestamp": fmt_hms(0.5 * (bs + be)),
                        "t_s": round(0.5 * (bs + be), 3),
                        "hr_rec_bpm": round(float(np.median(hrs[m])), 2),
                        "n_beats": int(np.sum(m)),
                        "lead_used": chosen,
                    })

        rec_cov_pct = 100.0 * n_rec / max(n_segs, 1)
        hr_mean = float(np.mean(w_hrs)) if w_hrs else math.nan
        hr_med = float(np.median(w_hrs)) if w_hrs else math.nan
        hr_std = float(np.std(w_hrs)) if w_hrs else math.nan

        # RMSSD solo su coppie di IBI realmente consecutive (< 1.5 s di distanza)
        rmssd = math.nan
        if len(w_ibis) >= 10:
            tb_arr = np.array(w_t_beats)
            ib_arr = np.array(w_ibis)
            consec = np.diff(tb_arr) < 1.5
            diffs_ibi = np.diff(ib_arr)[consec]
            if len(diffs_ibi) >= 8:
                rmssd = float(np.sqrt(np.mean(diffs_ibi ** 2)))

        # Validazione su finestra contro Polar H10 (COSMED)
        polar_mean = math.nan
        mae_polar = math.nan
        if len(t_polar) > 0:
            mp = (t_polar >= ws) & (t_polar < we)
            if np.any(mp):
                polar_mean = float(np.mean(polar_hr[mp]))
                if math.isfinite(hr_mean):
                    mae_polar = abs(hr_mean - polar_mean)

        win_rows.append({
            "window": w_num,
            "start": fmt_hms(ws),
            "end": fmt_hms(we),
            "hr_orig_cov_pct": round(w["hr_orig_cov_pct"], 2) if math.isfinite(w["hr_orig_cov_pct"]) else "",
            "hr_rec_cov_pct": round(rec_cov_pct, 2),
            "n_seg_total": n_segs,
            "n_seg_recovered": n_rec,
            "n_seg_ecg1": n_l1,
            "n_seg_ecg2": n_l2,
            "n_seg_unrecoverable": n_unrec,
            "n_seg_notch_50hz": n_notch,
            "hr_rec_mean_bpm": round(hr_mean, 2) if math.isfinite(hr_mean) else "",
            "hr_rec_median_bpm": round(hr_med, 2) if math.isfinite(hr_med) else "",
            "hr_rec_std_bpm": round(hr_std, 2) if math.isfinite(hr_std) else "",
            "rmssd_ms": round(rmssd, 2) if math.isfinite(rmssd) else "",
            "polar_hr_mean_bpm": round(polar_mean, 2) if math.isfinite(polar_mean) else "",
            "abs_diff_vs_polar_bpm": round(mae_polar, 2) if math.isfinite(mae_polar) else "",
        })

    # Salvataggio CSV
    def write_dict_csv(path, fieldnames, rows):
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    write_dict_csv(
        out_dir / "ibi_ricostruiti.csv",
        ["window", "timestamp", "t_s", "ibi_ms", "hr_bpm", "lead_used", "notch_50hz"],
        all_ibi_rows,
    )
    write_dict_csv(
        out_dir / "hr_ricostruito_5s.csv",
        ["window", "timestamp", "t_s", "hr_rec_bpm", "n_beats", "lead_used"],
        all_5s_rows,
    )
    write_dict_csv(
        out_dir / "finestre_hr_ricostruito.csv",
        list(win_rows[0].keys()),
        win_rows,
    )

    # Validazione globale 5 s vs Polar H10
    mae_5s = rmse_5s = corr_5s = math.nan
    n_pairs = 0
    err_t_list, err_val_list = [], []
    if all_5s_rows and len(t_polar) > 0:
        rec_t = np.array([r["t_s"] for r in all_5s_rows], dtype=np.float64)
        rec_h = np.array([r["hr_rec_bpm"] for r in all_5s_rows], dtype=np.float64)
        p_match, r_match = [], []
        for tr, hr_r in zip(rec_t, rec_h):
            m = np.abs(t_polar - tr) <= 3.0
            if np.any(m):
                pm = float(np.median(polar_hr[m]))
                p_match.append(pm)
                r_match.append(hr_r)
                err_t_list.append(tr)
                err_val_list.append(hr_r - pm)
        n_pairs = len(p_match)
        if n_pairs >= 5:
            diff = np.array(r_match) - np.array(p_match)
            mae_5s = float(np.mean(np.abs(diff)))
            rmse_5s = float(np.sqrt(np.mean(diff ** 2)))
            if np.std(r_match) > 0 and np.std(p_match) > 0:
                corr_5s = float(np.corrcoef(r_match, p_match)[0, 1])

    orig_cov_mean = float(np.nanmean([w["hr_orig_cov_pct"] for w in windows]))
    rec_cov_mean = float(np.mean([r["hr_rec_cov_pct"] for r in win_rows]))
    n_cand_orig = sum(1 for w in windows if math.isfinite(w["hr_orig_cov_pct"]) and w["hr_orig_cov_pct"] >= 80.0)
    n_cand_rec = sum(1 for r in win_rows if r["hr_rec_cov_pct"] >= 80.0)

    # Report testuale
    report_lines = [
        f"CAPSARII | RICOSTRUZIONE HR DA ECG GREZZO — {subj}",
        f"File Equivital: {eq_file.name} | Offset COSMED applicato (solo validazione): {cosmed_offset:+.1f} s",
        f"Finestre elaborate: {len(windows)}",
        f"Copertura HR media Equivital originale: {orig_cov_mean:.1f}% ({n_cand_orig}/{len(windows)} finestre >=80%)",
        f"Copertura HR media Ricostruita da ECG:  {rec_cov_mean:.1f}% ({n_cand_rec}/{len(windows)} finestre >=80%)",
        f"Battiti (IBI) validati totali: {len(all_ibi_rows)}",
        f"Segmenti 10 s: ECG1={sum(r['n_seg_ecg1'] for r in win_rows)}, "
        f"ECG2={sum(r['n_seg_ecg2'] for r in win_rows)}, "
        f"Non recuperabili={sum(r['n_seg_unrecoverable'] for r in win_rows)}, "
        f"Notch 50 Hz mirato={sum(r['n_seg_notch_50hz'] for r in win_rows)}",
        "--- Validazione esterna contro Polar H10 (COSMED) ---",
        f"Coppie 5 s confrontate: {n_pairs}",
        f"MAE vs Polar H10:  {mae_5s:.2f} bpm" if math.isfinite(mae_5s) else "MAE vs Polar H10:  ND",
        f"RMSE vs Polar H10: {rmse_5s:.2f} bpm" if math.isfinite(rmse_5s) else "RMSE vs Polar H10: ND",
        f"Pearson r:         {corr_5s:.4f}" if math.isfinite(corr_5s) else "Pearson r:         ND",
        "Nota: Polar H10 e' usato esclusivamente per validare l'algoritmo, mai come input wearable.",
    ]
    (out_dir / "report_ricostruzione_hr.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    # Grafico di validazione a 3 pannelli orizzontali
    if make_plots:
        val_dir = results_dir / "plot_validazione_hr"
        val_dir.mkdir(parents=True, exist_ok=True)
        dur_min = (t_max - t_min) / 60.0

        fig, (ax1, ax2, ax3) = plt.subplots(
            3, 1, figsize=(18.0, 9.0), sharex=True,
            gridspec_kw={"height_ratios": [1.65, 0.95, 0.55], "hspace": 0.16}
        )

        # Pannello 1: HR Ricostruito vs Equivital Originale vs Polar H10
        if len(t_polar) > 0:
            ax1.plot((t_polar - t_min) / 60.0, polar_hr, color="#475569", lw=1.4, alpha=0.85,
                     label="Polar H10 (COSMED — solo validazione)", zorder=2)
        if len(t_orig_hr) > 0:
            ax1.scatter((t_orig_hr - t_min) / 60.0, orig_hr, s=16, color="#D4882A", alpha=0.75,
                        label=f"HR Equivital originale VALID ({orig_cov_mean:.1f}%)", zorder=3)
        if all_5s_rows:
            rt = (np.array([r["t_s"] for r in all_5s_rows]) - t_min) / 60.0
            rh = np.array([r["hr_rec_bpm"] for r in all_5s_rows])
            ax1.scatter(rt, rh, s=18, color="#1F7A6E", zorder=4,
                        label=f"HR Ricostruito da ECG ({rec_cov_mean:.1f}%)")
        ax1.set_ylabel("Battito — HR\n(bpm)", fontweight="bold", color="#1B365D")
        ax1.set_ylim(50, 220)
        ax1.grid(axis="y", ls="--", lw=0.4, alpha=0.45)
        handles1, _ = ax1.get_legend_handles_labels()
        if handles1:
            ax1.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.3)

        # Pannello 2: Errore istantaneo vs Polar H10 (bpm)
        ax2.axhspan(-5, 5, color="#E6F4F1", alpha=0.65, zorder=0, label="Banda ±5 bpm")
        ax2.axhline(0, color="#334155", lw=0.9, ls="-", zorder=1)
        if err_t_list:
            et = (np.array(err_t_list) - t_min) / 60.0
            ev = np.array(err_val_list)
            ev_clip = np.clip(ev, -30, 30)
            ax2.scatter(et, ev_clip, s=14, color="#1B365D", alpha=0.8, zorder=3, label="Errore (Ricostr. − Polar)")
        else:
            ax2.text(0.5, 0.5, "Nessuna coppia 5 s confrontabile con Polar H10",
                     transform=ax2.transAxes, ha="center", va="center", color="#64748B", fontsize=9.5)
        ax2.set_ylabel("Errore vs Polar\n(bpm)", fontweight="bold", color="#1E293B")
        ax2.set_ylim(-32, 32)
        ax2.grid(axis="y", ls="--", lw=0.4, alpha=0.45)
        ax2.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.0, ncol=2)

        # Pannello 3: Derivazione selezionata per segmento da 10 s
        col_map = {"ECG1": "#1B365D", "ECG2": "#2B6CB0", "UNREC": "#E2E8F0"}
        for ss, se, st, notch in seg_log:
            x0s = (ss - t_min) / 60.0
            ws_m = (se - ss) / 60.0
            ax3.barh(0, ws_m, left=x0s, height=0.62, color=col_map[st], edgecolor="white", lw=0.25)
            if notch and st != "UNREC":
                ax3.plot(x0s + ws_m / 2.0, 0, marker="v", markersize=4.5, color="#D4882A")
        ax3.set_yticks([0])
        ax3.set_yticklabels(["Lead\n10 s"], fontweight="bold")
        ax3.set_ylim(-0.6, 0.6)
        ax3.set_xlabel(f"Tempo dall'inizio esercizio (minuti) — Intervallo: {fmt_hms(t_min)[:8]} → {fmt_hms(t_max)[:8]}", fontweight="bold")
        from matplotlib.patches import Patch
        from matplotlib.lines import Line2D
        leg3 = [
            Patch(facecolor="#1B365D", label=f"ECG1 ({sum(r['n_seg_ecg1'] for r in win_rows)})"),
            Patch(facecolor="#2B6CB0", label=f"ECG2 ({sum(r['n_seg_ecg2'] for r in win_rows)})"),
            Patch(facecolor="#E2E8F0", edgecolor="#94A3B8", label=f"Non recup. ({sum(r['n_seg_unrecoverable'] for r in win_rows)})"),
            Line2D([0], [0], marker="v", color="w", markerfacecolor="#D4882A", markersize=6, label="Notch 50 Hz"),
        ]
        ax3.legend(handles=leg3, loc="upper right", ncol=4, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=7.8)

        # Linee verticali finestre su tutti e 3 i pannelli + badge copertura Orig -> Ricostruito
        for idx_w, (w, rw) in enumerate(zip(windows, win_rows)):
            x0 = (w["start_s"] - t_min) / 60.0
            x1 = (w["end_s"] - t_min) / 60.0
            xm = 0.5 * (x0 + x1)
            ok = rw["hr_rec_cov_pct"] >= 80.0
            orig_c = f"{w['hr_orig_cov_pct']:.0f}%" if math.isfinite(w["hr_orig_cov_pct"]) else "ND"
            rec_c = f"{rw['hr_rec_cov_pct']:.0f}%"
            for ax in (ax1, ax2, ax3):
                if idx_w > 0:
                    ax.axvline(x0, color="#334155", ls="--", lw=0.9, alpha=0.75, zorder=5)
                if not ok and ax is ax1:
                    ax.axvspan(x0, x1, color="#FEE2E2", alpha=0.18, zorder=0)
            ax1.text(
                xm, 1.03, f"F{w['window']}: {orig_c}→{rec_c}",
                transform=ax1.get_xaxis_transform(), ha="center", va="bottom",
                fontsize=7.9, fontweight="bold",
                color="#115E59" if ok else "#991B1B",
                bbox=dict(boxstyle="round,pad=0.20",
                          facecolor="#E6F4F1" if ok else "#FDE8E8",
                          edgecolor="#1F7A6E" if ok else "#C04A3E", lw=0.7)
            )

        ticks = [round((w["start_s"] - t_min) / 60.0, 2) for w in windows] + [round(dur_min, 2)]
        ax3.set_xticks(ticks)
        ax3.set_xticklabels([f"{t:.0f}" for t in ticks])
        ax1.set_xlim(0, dur_min)
        for ax in (ax1, ax2, ax3):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)

        val_str = f"MAE vs Polar H10: {mae_5s:.2f} bpm (RMSE {rmse_5s:.2f}, r={corr_5s:.3f}, n={n_pairs})" if math.isfinite(mae_5s) else "Validazione Polar H10: ND"
        fig.suptitle(
            f"{subj} — Validazione Ricostruzione HR da ECG  |  Copertura HR: {orig_cov_mean:.1f}% → {rec_cov_mean:.1f}% ({n_cand_rec}/{len(windows)} fin. ≥80%)  |  {val_str}",
            fontsize=11.8, fontweight="bold", color="#1B365D", y=0.975
        )
        fig.savefig(out_dir / "confronto_hr_ricostruito.png", dpi=150, bbox_inches="tight", facecolor="white")
        fig.savefig(val_dir / f"{subj}.png", dpi=150, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    return {
        "subject": subj,
        "n_windows": len(windows),
        "orig_cov_pct": orig_cov_mean,
        "rec_cov_pct": rec_cov_mean,
        "cand_orig": n_cand_orig,
        "cand_rec": n_cand_rec,
        "mae_polar": mae_5s,
        "corr_polar": corr_5s,
        "n_pairs": n_pairs,
    }


def main():
    parser = argparse.ArgumentParser(description="Ricostruzione HR e IBI da ECG grezzo Equivital (256 Hz).")
    parser.add_argument("--id", nargs="+", help="Uno o piu' codici soggetto (es. --id S03 S19)")
    parser.add_argument("--all", action="store_true", help="Elabora tutti i soggetti presenti in data/")
    parser.add_argument("--out", default=str(RESULTS_DIR), help="Cartella risultati (default: results/)")
    parser.add_argument("--no-plots", action="store_true", help="Non generare i grafici PNG")
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 2), help="Numero di worker paralleli")
    args = parser.parse_args()

    results_dir = Path(args.out)
    if args.all:
        subjects = sorted(
            (p.name for p in DATA_DIR.iterdir() if p.is_dir() and re.fullmatch(r"S\d+", p.name, re.I)),
            key=lambda s: int(s[1:])
        )
    elif args.id:
        subjects = [s.upper() for s in args.id]
    else:
        parser.error("Specificare --id <SXX> oppure --all")

    summaries = []
    if len(subjects) == 1 or args.workers <= 1:
        for s in subjects:
            res = reconstruct_subject(s, results_dir=results_dir, make_plots=not args.no_plots)
            summaries.append(res)
            mae_txt = f"{res['mae_polar']:.2f} bpm (r={res['corr_polar']:.3f})" if math.isfinite(res["mae_polar"]) else "ND"
            print(f"{s}: Orig {res['orig_cov_pct']:5.1f}% ({res['cand_orig']:2d}/{res['n_windows']}) -> "
                  f"Ricostr {res['rec_cov_pct']:5.1f}% ({res['cand_rec']:2d}/{res['n_windows']}) | Polar MAE: {mae_txt}")
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(reconstruct_subject, s, results_dir, not args.no_plots): s for s in subjects}
            for fut in as_completed(futs):
                s = futs[fut]
                try:
                    res = fut.result()
                    summaries.append(res)
                    mae_txt = f"{res['mae_polar']:.2f} bpm (r={res['corr_polar']:.3f})" if math.isfinite(res["mae_polar"]) else "ND"
                    print(f"{s}: Orig {res['orig_cov_pct']:5.1f}% ({res['cand_orig']:2d}/{res['n_windows']}) -> "
                          f"Ricostr {res['rec_cov_pct']:5.1f}% ({res['cand_rec']:2d}/{res['n_windows']}) | Polar MAE: {mae_txt}", flush=True)
                except Exception as e:
                    print(f"{s}: ERRORE -> {e}", flush=True)

    if len(summaries) > 1:
        summaries.sort(key=lambda r: int(r["subject"][1:]))
        summary_path = results_dir / "ecg_hr_reconstruction_summary.csv"
        with summary_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(summaries[0].keys()))
            w.writeheader()
            w.writerows(summaries)
        print(f"\nRiepilogo salvato in: {summary_path}")

        if not args.no_plots:
            val_dir = results_dir / "plot_validazione_hr"
            val_dir.mkdir(parents=True, exist_ok=True)
            subs = [r["subject"] for r in summaries]
            orig_c = [r["orig_cov_pct"] for r in summaries]
            rec_c = [r["rec_cov_pct"] for r in summaries]
            tot_w = sum(r["n_windows"] for r in summaries)
            tot_orig = sum(r["cand_orig"] for r in summaries)
            tot_rec = sum(r["cand_rec"] for r in summaries)

            # Grafico riepilogativo 1: Copertura HR Originale vs Ricostruita
            fig, ax = plt.subplots(figsize=(15.0, 5.2))
            x = np.arange(len(subs))
            bw = 0.38
            ax.bar(x - bw / 2, orig_c, bw, color="#D4882A", label=f"Equivital originale ({tot_orig}/{tot_w} fin. ≥80%)")
            ax.bar(x + bw / 2, rec_c, bw, color="#1F7A6E", label=f"Ricostruito da ECG ({tot_rec}/{tot_w} fin. ≥80%)")
            ax.axhline(80, color="#C04A3E", ls="--", lw=1.0, alpha=0.8, label="Soglia 80%")
            ax.set_xticks(x)
            ax.set_xticklabels(subs, fontweight="bold")
            ax.set_ylabel("Copertura HR valida media (%)")
            ax.set_ylim(0, 112)
            ax.set_title(
                f"Confronto Copertura HR su {len(subs)} Soggetti: Equivital Originale vs Ricostruito da ECG Grezzo",
                fontsize=12.0, fontweight="bold", color="#1B365D"
            )
            ax.grid(axis="y", ls="--", lw=0.4, alpha=0.5)
            ax.legend(loc="upper right", frameon=True, facecolor="white")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            fig.savefig(val_dir / "_00_riepilogo_copertura_orig_vs_ricostruito.png", dpi=150, bbox_inches="tight", facecolor="white")
            plt.close(fig)

            # Grafico riepilogativo 2: MAE vs Polar H10
            val_rows = [r for r in summaries if math.isfinite(r["mae_polar"])]
            if val_rows:
                fig, ax = plt.subplots(figsize=(14.0, 4.6))
                xs = np.arange(len(val_rows))
                maes = [r["mae_polar"] for r in val_rows]
                cols_m = ["#1F7A6E" if m <= 3.0 else ("#D4882A" if m <= 6.0 else "#C04A3E") for m in maes]
                ax.bar(xs, maes, color=cols_m, width=0.58)
                for xi, r in enumerate(val_rows):
                    ax.text(xi, r["mae_polar"] + 0.2, f"{r['mae_polar']:.1f}", ha="center", va="bottom", fontsize=7.8, fontweight="bold")
                ax.axhline(3.0, color="#1F7A6E", ls="--", lw=0.9, alpha=0.7, label="3 bpm")
                ax.axhline(5.0, color="#D4882A", ls="--", lw=0.9, alpha=0.7, label="5 bpm")
                ax.set_xticks(xs)
                ax.set_xticklabels([r["subject"] for r in val_rows], fontweight="bold")
                ax.set_ylabel("MAE vs Polar H10 (bpm)")
                ax.set_title(
                    f"Validazione Ricostruzione HR contro Polar H10 (COSMED) — Mediana MAE: {np.median(maes):.2f} bpm",
                    fontsize=12.0, fontweight="bold", color="#1B365D"
                )
                ax.grid(axis="y", ls="--", lw=0.4, alpha=0.5)
                ax.legend(loc="upper right", frameon=True, facecolor="white")
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
                fig.savefig(val_dir / "_00_validazione_mae_polar.png", dpi=150, bbox_inches="tight", facecolor="white")
                plt.close(fig)


if __name__ == "__main__":
    main()
