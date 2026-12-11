#!/usr/bin/env python3
"""CAPSARII: pipeline unica per sincronizzazione, QA e finestre Equivital/COSMED.
Uso: python src/pipeline.py (tutti i soggetti presenti in data/)
Gli offset NON vengono stimati/applicati automaticamente: revisione umana obbligatoria.
"""
import argparse, csv, math, re
from pathlib import Path
from datetime import datetime, time, timedelta
from collections import defaultdict
import numpy as np
import pandas as pd
from openpyxl import load_workbook
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

PROJECT_ROOT=Path(__file__).resolve().parent.parent
CONFIG_DIR=PROJECT_ROOT / "config"
DATA_DIR=PROJECT_ROOT / "data"
RESULTS_DIR=PROJECT_ROOT / "results"

def clock(value):
    """Orario come durata dall'inizio del giorno, senza date arbitrarie."""
    return pd.Timedelta(seconds=secs(value))

def display_clock(value):
    if value is None or pd.isna(value): return "non disponibile"
    seconds=value.total_seconds()
    sign="-" if seconds<0 else ""
    seconds=abs(seconds)
    hours=int(seconds//3600); minutes=int(seconds%3600//60)
    return f"{sign}{hours:02d}:{minutes:02d}:{seconds%60:06.3f}"

def resolve_data_file(value, code):
    """Accetta percorsi relativi al progetto o nomi dei file in data/SXX/."""
    value=str(value or "").strip()
    if not value: return None
    path=Path(value).expanduser()
    if path.is_absolute(): return path
    options=[PROJECT_ROOT/path, DATA_DIR/code/path, DATA_DIR/path]
    for candidate in options:
        if candidate.is_file(): return candidate
    return options[1]

def all_ids():
    """Scopre tutti i soggetti presenti in data/; non richiede righe nel CSV."""
    return sorted((p.name for p in DATA_DIR.iterdir()
                   if p.is_dir() and re.fullmatch(r"S\d+", p.name, re.I)),
                  key=lambda code: int(code[1:])) if DATA_DIR.is_dir() else []


def discover_files(code):
    """Individua Equivital (1) e COSMED (2), inclusi i segmenti a/b."""
    folder = DATA_DIR / code
    eq = sorted([p for p in folder.iterdir() if re.fullmatch(
        re.escape(code) + r"\(1\)\.(csv|xlsx|xlsm)", p.name, re.I)])
    cosmed = sorted([p for p in folder.iterdir() if re.fullmatch(
        re.escape(code) + r"(?:\(2\)|[a-z])\.(xlsx|xlsm)", p.name, re.I)])
    if len(eq) > 1:
        raise ValueError(f"{code}: più file Equivital (1), scelta ambigua: {[p.name for p in eq]}")
    return (eq[0] if eq else None), cosmed


def cosmed_segments(frame):
    """Rileva intervalli osservati e lacune, SENZA spostare o interpolare i tempi."""
    records = []
    for filename, g in frame.groupby('file', sort=False):
        g = g.sort_values('timestamp')
        stamps = g.timestamp.dropna().drop_duplicates()
        if stamps.empty:
            continue
        diffs = stamps.diff().dt.total_seconds().dropna()
        positive = diffs[diffs > 0]
        cadence = float(positive.median()) if len(positive) else float('nan')
        threshold = max(10., 5*cadence) if np.isfinite(cadence) else 10.
        records.append(dict(file=filename, kind='segment', start=stamps.iloc[0],
                            end=stamps.iloc[-1], duration_s=(stamps.iloc[-1]-stamps.iloc[0]).total_seconds(),
                            gap_s=np.nan, note='intervallo osservato nel file'))
        for idx, gap in diffs.items():
            if gap > threshold:
                j = stamps.index.get_loc(idx)
                records.append(dict(file=filename, kind='internal_gap', start=stamps.iloc[j-1],
                                    end=stamps.iloc[j], duration_s=gap, gap_s=gap,
                                    note='lacuna interna: verificare acquisizione'))
    segments = sorted((r for r in records if r['kind']=='segment'), key=lambda r:r['start'])
    for left, right in zip(segments, segments[1:]):
        gap = (right['start']-left['end']).total_seconds()
        records.append(dict(file=f"{left['file']} -> {right['file']}", kind='between_files_gap' if gap>0 else 'overlap_or_touch',
                            start=left['end'], end=right['start'], duration_s=gap, gap_s=gap,
                            note='discontinuità tra acquisizioni; non interpolare' if gap>0 else 'verificare sovrapposizione'))
    return pd.DataFrame(records, columns=['file','kind','start','end','duration_s','gap_s','note'])


def gap_overlaps_window(gaps, start, end):
    if gaps.empty:
        return False
    return any((r.start < end and r.end > start) for r in gaps.itertuples()
               if r.kind in ('between_files_gap','internal_gap'))


def save_csv(frame,path):
    """Esporta orari HH:MM:SS.sss, senza data né prefisso 0 days."""
    frame=frame.copy()
    for col in frame.columns:
        if pd.api.types.is_timedelta64_dtype(frame[col]):
            frame[col]=frame[col].map(lambda v: display_clock(v) if pd.notna(v) else "")
    frame.to_csv(path,index=False)

def config_row(code):
    """I metadati del CSV sono opzionali; i file sono scoperti in data/SXX/."""
    path=CONFIG_DIR/'partecipanti.csv'
    rows=[]
    if path.is_file():
        with path.open(encoding='utf-8-sig',newline='') as f:
            rows=[r for r in csv.DictReader(f) if (r.get('id') or '').strip().upper()==code.upper()]
    if len(rows)>1: raise ValueError(f'{code}: duplicato in partecipanti.csv')
    cfg=dict(id=code,protocol='NON_SPECIFICATO',offset_seconds='0',offset_reviewed='no',
             exercise_start_override='',exercise_end_override='',equivital_status='da_verificare',
             cosmed_status='da_verificare',notes='')
    if rows: cfg.update({k:(v or '') for k,v in rows[0].items()})
    return cfg


def events_for(code):
    path=CONFIG_DIR/'eventi.csv'
    if not path.is_file(): return []
    with path.open(encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.DictReader(f) if (r.get('id') or '').strip().upper()==code.upper()]


def secs(x):
    if isinstance(x,timedelta):return x.total_seconds()
    if isinstance(x,datetime):return x.hour*3600+x.minute*60+x.second+x.microsecond/1e6
    if isinstance(x,time):return x.hour*3600+x.minute*60+x.second+x.microsecond/1e6
    if isinstance(x,(int,float)):
        if 0<=x<1:return x*86400
        return float(x)
    if isinstance(x,str):
        p=x.strip().split(":")
        if len(p)==3:
            try:return int(p[0])*3600+int(p[1])*60+float(p[2])
            except ValueError:pass
    return np.nan

def read_cosmed_one(path):
    w=load_workbook(path,read_only=True,data_only=True)
    if "Data" not in w.sheetnames:raise ValueError(f"{path}: foglio Data assente")
    sh=w["Data"];it=iter(sh.values)
    header=next(it)
    ix={str(v).strip().lower():i for i,v in enumerate(header) if v is not None}
    for k in ("t","phase"):
        if k not in ix:raise ValueError(f"{path}: colonna {k} assente")
    meta={}
    for row in list(__import__("itertools").islice(sh.values,4)):
        for i,v in enumerate(row[:-1]):
            if isinstance(v,str) and v.strip().lower() in ("test date","test time"):
                meta[v.strip().lower()]=row[i+1]
    t=meta.get("test time")
    if isinstance(t,datetime):t=t.time()
    elif isinstance(t,str):
        parsed=pd.to_datetime(t,errors="coerce")
        t=parsed.time() if pd.notna(parsed) else None
    if not isinstance(t,time):raise ValueError(f"{path}: Test Time non trovato")
    base=clock(t)
    data=[]
    for row in it:
        v=secs(row[ix["t"]])
        if not np.isfinite(v):continue
        phase=row[ix["phase"]]
        speed=row[ix["speed"]] if "speed" in ix else None
        data.append((v,str(phase).strip().upper() if phase is not None else None,
                     pd.to_numeric(speed,errors="coerce")))
    w.close()
    df=pd.DataFrame(data,columns=["t_s","phase","speed"])
    if df.empty:raise ValueError(f"{path}: nessun campione COSMED")
    df["phase"]=df.phase.replace({"":None,"NONE":None}).ffill()
    df["timestamp"]=base+pd.to_timedelta(df.t_s,unit="s")
    df["file"]=Path(path).name
    return df,base

def read_cosmed(paths):
    frames=[];bases=[]
    for path in paths:
        d,b=read_cosmed_one(path);frames.append(d);bases.append(b)
    all_=pd.concat(frames,ignore_index=True).sort_values("timestamp")
    # In caso di acquisizioni multiple, NON assumere continuità dei t relativi.
    phases=all_.loc[(all_.phase.ne(all_.phase.shift()) | all_.file.ne(all_.file.shift())).fillna(True),
                    ["timestamp","t_s","phase","file"]].copy().reset_index(drop=True)
    return all_,phases,bases

def equivital_rows(path):
    """Itera righe normalizzate di XLSX o TSV/CSV senza caricare tutto in RAM."""
    path=Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        w=load_workbook(path,read_only=True,data_only=True)
        try:
            for sh in w:
                header=None
                for row in sh.values:
                    if header is None:
                        if row and isinstance(row[0],str) and row[0].startswith("Date ("):
                            header={str(v).strip().lower():i for i,v in enumerate(row) if v is not None}
                        continue
                    ts=row[0]
                    if not isinstance(ts,datetime):continue
                    yield sh.title,ts,header,row
        finally:w.close()
    elif path.suffix.lower()==".csv":
        # Il CSV Equivital fornito da S02 e' delimitato da TAB; rileva anche CSV a virgola/semicolon.
        with path.open('r',encoding='utf-8-sig',newline='') as f:
            sample=f.readline()
            delimiter='\t' if '\t' in sample else (';' if sample.count(';')>sample.count(',') else ',')
            f.seek(0)
            reader=csv.reader(f,delimiter=delimiter)
            raw_header=next(reader)
            header={str(v).strip().lower():i for i,v in enumerate(raw_header)}
            if 'date (dd/mm/yyyy)' not in header or 'time (hh:mm:ss.000)' not in header:
                raise ValueError('CSV: intestazioni Date/Time non riconosciute')
            di=header['date (dd/mm/yyyy)'];ti=header['time (hh:mm:ss.000)']
            for line,row in enumerate(reader,start=2):
                if len(row)<=max(di,ti):continue
                try:ts=datetime.strptime(row[di].strip()+' '+row[ti].strip(),'%d/%m/%Y %H:%M:%S.%f')
                except ValueError:
                    try:ts=datetime.strptime(row[di].strip()+' '+row[ti].strip(),'%d/%m/%Y %H:%M:%S')
                    except ValueError:continue
                yield 'CSV',ts,header,row
    else:raise ValueError(f'Formato Equivital non supportato: {path.suffix}')

def read_equivital(path,lower,upper):
    """Streaming per XLSX e CSV; aggrega accelerazione a 1 s e parametri lenti."""
    accel=defaultdict(lambda:[0.,0.,0.]);summaries=[];coverage={}
    previous_clock=None; day_shift=0
    for sheet,ts,header,row in equivital_rows(path):
        # Data Equivital ignorata: preserva solo l'orario e gestisce passaggi di mezzanotte.
        clock_seconds=secs(ts)
        if previous_clock is not None and clock_seconds < previous_clock-12*3600:
            day_shift+=1
        previous_clock=clock_seconds
        ts=clock(ts)+pd.Timedelta(days=day_shift)
        cov=coverage.setdefault(sheet,{'sheet':sheet,'start':ts,'end':ts,'rows':0})
        cov['end']=ts;cov['rows']+=1
        if ts<lower or ts>upper:continue
        def get(name):
            j=header.get(name)
            if j is None or j>=len(row):return None
            v=row[j]
            return None if v is None or str(v).strip()=='' else v
        def number(name):
            try:return float(str(get(name)).replace(',','.'))
            except (TypeError,ValueError):return np.nan
        h=number('hr (bpm)');b=number('br (rpm)')
        if np.isfinite(h) or np.isfinite(b):
            conf=get('hr confidence')
            if conf is None:conf=get('hr confidence (%)')
            summaries.append((ts,h,b,conf,get('low hr confidence'),get('ecg saturation')))
        xyz=[number(k) for k in ('lateral acc','longitudinal acc','vertical acc')]
        if all(np.isfinite(v) for v in xyz):
            mag=math.sqrt(sum(v*v for v in xyz))
            a=accel[ts.floor("s")]
            a[0]+=1;a[1]+=mag;a[2]+=mag*mag
    for cov in coverage.values():print('Letto',cov['sheet'],'campioni:',cov['rows'],flush=True)
    a=pd.DataFrame([(k,int(v[0]),v[1]/v[0],math.sqrt(max(0,v[2]/v[0]-(v[1]/v[0])**2)))
                    for k,v in sorted(accel.items())],columns=['timestamp','n_acc','acc_mean','acc_std'])
    s=pd.DataFrame(summaries,columns=['timestamp','hr','br','hr_confidence','low_hr_confidence','ecg_saturation'])
    if not s.empty:s=s.drop_duplicates('timestamp').sort_values('timestamp')
    return a,s,pd.DataFrame(coverage.values())

def time_override(value):
    if not value or not str(value).strip():return None
    value=str(value).strip()
    # Compatibilità con vecchi override che includevano una data: la data è ignorata.
    part=value.rsplit(" ",1)[-1]
    seconds=secs(part)
    if not np.isfinite(seconds):raise ValueError(f"Override temporale non valido: {value}")
    return pd.Timedelta(seconds=seconds)

def estimate_transitions(acc, phases, search_s=35, baseline_s=8, min_samples=5):
    """Stima diagnostica: change point su acc_std 1 s, senza filtraggio centrato.

    Non misura direttamente lo scarto degli orologi: il ritardo motorio e'
    indistinguibile dall'offset senza un evento comune strumentale.
    """
    cols=['phase','cosmed_time','equivital_event_time','delta_s','before_median',
          'after_median','change','contrast','coverage','usable','reason']
    if acc.empty or 'acc_std' not in acc:
        return pd.DataFrame(columns=cols), {'estimate_s':None,'mad_s':None,'range_s':None,'status':'NON_STIMABILE'}
    a=acc[['timestamp','acc_std','n_acc']].copy().dropna(subset=['acc_std'])
    a['timestamp']=pd.to_timedelta(a.timestamp)
    a=a.sort_values('timestamp').drop_duplicates('timestamp')
    a=a.set_index('timestamp').resample('1s').agg({'acc_std':'mean','n_acc':'sum'})
    records=[]
    for _,event in phases.iterrows():
        phase=str(event.phase).upper()
        if phase not in ('WARMUP','EXERCISE','RECOVERY'):continue
        t=pd.Timedelta(event.timestamp)
        local=a.loc[t-pd.Timedelta(seconds=search_s+baseline_s):t+pd.Timedelta(seconds=search_s+baseline_s)]
        best=None
        for delta in range(-search_s,search_s+1):
            candidate=t+pd.Timedelta(seconds=delta)
            before=local.loc[candidate-pd.Timedelta(seconds=baseline_s):candidate-pd.Timedelta(seconds=1),'acc_std'].dropna()
            after=local.loc[candidate:candidate+pd.Timedelta(seconds=baseline_s-1),'acc_std'].dropna()
            if len(before)<min_samples or len(after)<min_samples:continue
            b=float(before.median());f=float(after.median())
            change=f-b
            # Warmup ed Exercise dovrebbero aumentare il movimento; Recovery diminuire.
            directed=change if phase!='RECOVERY' else -change
            if directed<=0:continue
            # Contrast locale robusto, normalizzato: evita soglie assolute del dispositivo.
            scale=max(10., abs(b),abs(f))
            contrast=directed/scale
            score=contrast - 0.001*abs(delta)  # tie-break molto debole
            if best is None or score>best[0]:best=(score,delta,b,f,change,contrast)
        coverage=float(local.acc_std.notna().mean()) if len(local) else 0.
        if best is None:
            records.append(dict(phase=phase,cosmed_time=t,equivital_event_time=pd.NaT,
                delta_s=np.nan,before_median=np.nan,after_median=np.nan,change=np.nan,
                contrast=np.nan,coverage=coverage,usable=False,reason='transizione_non_rilevata'))
            continue
        _,delta,b,f,change,contrast=best
        usable=contrast>=0.25 and coverage>=0.8 and abs(delta)<search_s-2
        reason='candidata' if usable else ('picco_al_bordo' if abs(delta)>=search_s-2 else 'contrasto_o_copertura_insufficienti')
        records.append(dict(phase=phase,cosmed_time=t,equivital_event_time=t+pd.Timedelta(seconds=delta),
            delta_s=delta,before_median=b,after_median=f,change=change,
            contrast=contrast,coverage=coverage,usable=usable,reason=reason))
    result=pd.DataFrame(records,columns=cols)
    good=result.loc[result.usable,'delta_s'].astype(float) if not result.empty else pd.Series(dtype=float)
    if len(good)<2:
        summary={'estimate_s':None,'mad_s':None,'range_s':None,'status':'INSUFFICIENTE','n_usable':len(good)}
    else:
        median=float(good.median());mad=float((good-median).abs().median());spread=float(good.max()-good.min())
        # Le soglie sono euristiche diagnostiche, NON garanzie di accuratezza.
        status='COERENTE_DA_REVISIONARE' if len(good)>=3 and spread<=6 else 'INCERTO_DA_REVISIONARE'
        summary={'estimate_s':median,'mad_s':mad,'range_s':spread,'status':status,'n_usable':len(good)}
    return result,summary

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--id",help="Elabora solo un partecipante; senza --id elabora tutti i soggetti in data/")
    ap.add_argument("--skip-v6-diagnostics",action="store_true",help="Compatibilità: non eseguire diagnostica v6")
    ap.add_argument("--v6-diagnostics",action="store_true",help="Esegue diagnostica v6 completa (opzionale)")
    ap.add_argument("--detailed-outputs",action="store_true",help="Esporta file intermedi e diagnostici aggiuntivi")
    ap.add_argument("--sensitivity-range-s",type=int,default=10,help="Offset ipotetici ±N secondi per analisi sensibilità")
    ap.add_argument("--equivital",help="File Equivital; altrimenti usa equivital_file in CSV")
    ap.add_argument("--cosmed",nargs="+",help="Uno o più COSMED; altrimenti usa cosmed_files separati da ;")
    ap.add_argument("--out",default=str(RESULTS_DIR))
    ap.add_argument("--skip-equivital",action="store_true",help="Solo fasi COSMED e finestre nominali")
    ap.add_argument('--reviewed-offset',type=float,default=None,
                    help='Offset Equivital-COSMED approvato manualmente, in secondi; sovrascrive il CSV')
    ap.add_argument('--transition-search-s',type=int,default=35,
                    help='Ampiezza della ricerca delle transizioni in secondi (default 35)')
    args=ap.parse_args()
    if not 10<=args.transition_search_s<=120:raise ValueError('transition-search-s deve essere tra 10 e 120')
    if args.id is None:
        if args.equivital or args.cosmed or args.reviewed_offset is not None:
            ap.error("--equivital, --cosmed e --reviewed-offset richiedono --id")
        ids=all_ids()
        if not ids: raise ValueError("Nessuna cartella SXX trovata in data/")
        print(f"Elaborazione batch di {len(ids)} soggetti: {', '.join(ids)}",flush=True)
        failures=[]
        for subject in ids:
            print(f"\n{'='*22} {subject} {'='*22}",flush=True)
            try:
                run_subject(args,subject)
            except Exception as exc:
                failures.append((subject,str(exc)))
                print(f"ERRORE {subject}: {exc}",flush=True)
        print(f"\nCompletati: {len(ids)-len(failures)}/{len(ids)}")
        if failures:
            for subject,reason in failures: print(f" - {subject}: {reason}")
            raise SystemExit(1)
        return
    run_subject(args,args.id.upper())

def run_subject(args,subject):
    cfg=config_row(subject);evs=events_for(subject)
    if args.id is None and (args.equivital or args.cosmed or args.reviewed_offset is not None):
        raise ValueError("--equivital, --cosmed e --reviewed-offset richiedono --id")
    discovered_eq, discovered_cps = discover_files(subject)
    eq=resolve_data_file(args.equivital,subject) if args.equivital else discovered_eq
    cps=[resolve_data_file(x,subject) for x in args.cosmed] if args.cosmed else discovered_cps
    print(f"File Equivital: {eq.name if eq else 'MANCANTE'}; COSMED: {[p.name for p in cps]}",flush=True)
    out=Path(args.out)/subject;out.mkdir(parents=True,exist_ok=True)
    if not cps:
        (out/"DA_REVISIONARE.txt").write_text("COSMED non disponibile: impossibile determinare automaticamente l'inizio dell'esercizio. Inserire override manuali validati.\n")
        print("COSMED mancante: necessaria revisione manuale.");return
    missing=[str(x) for x in cps if not x.is_file()]
    if missing: raise FileNotFoundError("COSMED non trovato: "+", ".join(missing))
    c,phases,bases=read_cosmed(cps)
    save_csv(c,out/"cosmed_temporale.csv")
    segments=cosmed_segments(c)
    if args.detailed_outputs: save_csv(segments,out/"segmenti_cosmed.csv")
    if subject in ('S17','S20') and len(cps)<2:
        print(f'ATTENZIONE {subject}: attesi segmenti COSMED a/b',flush=True)
    for r in segments.itertuples():
        if r.kind=='between_files_gap':
            print(f'ATTENZIONE {subject}: intervallo COSMED tra file {r.gap_s:.1f} s, NON colmato',flush=True)
            if subject=='S20' and not 75<=r.gap_s<=105:
                print('ATTENZIONE S20: discontinuità osservata diversa dai circa 90 s dichiarati; verificare i file.',flush=True)
    ex=phases.loc[phases.phase.str.contains("EXERCISE",na=False)]
    start_nom=None if ex.empty else ex.iloc[0].timestamp
    end_nom=None
    if start_nom is not None:
        later=phases.loc[phases.timestamp>start_nom]
        recovery=later.loc[later.phase.str.contains("RECOVERY",na=False)]
        end_nom=recovery.iloc[0].timestamp if not recovery.empty else None
    # Stop anticipati: evento di controllo; non inventare fine se manca nel COSMED.
    if end_nom is None:
        print("ATTENZIONE: RECOVERY assente; controllare interruzione e fine manuale")
    off=float(cfg["offset_seconds"] or 0)
    if args.reviewed_offset is not None:off=args.reviewed_offset
    reviewed=(cfg["offset_reviewed"].strip().lower() in ("yes","si","sì","true","1")
              or args.reviewed_offset is not None)
    if off!=0 and not reviewed:
        raise ValueError("Offset diverso da zero ma offset_reviewed=no: revisione obbligatoria")
    start_override=time_override(cfg["exercise_start_override"])
    end_override=time_override(cfg["exercise_end_override"])
    if start_nom is None and (start_override is None or end_override is None):
        raise ValueError("EXERCISE assente: necessari entrambi gli override")
    start=start_override if start_override is not None else start_nom+pd.Timedelta(seconds=off)
    end=end_override if end_override is not None else (end_nom+pd.Timedelta(seconds=off) if end_nom is not None else None)
    status="VERIFICATO_MANUALMENTE" if reviewed else "PROVVISORIO_NON_VALIDATO"
    phases["equivital_nominal"]=phases.timestamp+pd.Timedelta(seconds=off)
    save_csv(phases,out/"transizioni_fasi.csv")
    if end is not None and end<=start:raise ValueError("Fine esercizio precedente all'inizio")
    # Eventi: tempi t relativi all'inizio dell'esercizio, non ai timestamp del file.
    annotated=[]
    for e in evs:
        minute=pd.to_numeric(e["minute_from_exercise_start"],errors="coerce")
        annotated.append({**e,"timestamp_equivital_stimato":
                          start+pd.Timedelta(minutes=float(minute)) if pd.notna(minute) else pd.NaT})
    if args.detailed_outputs:
        save_csv(pd.DataFrame(annotated,columns=list(evs[0])+["timestamp_equivital_stimato"] if evs else ["timestamp_equivital_stimato"]),out/"eventi_allineati.csv")
    if end is not None:
        duration=(end-start).total_seconds()
        # Tolleranza di 2 s SOLO se durata vicina a multiplo di 180; non inventa campioni.
        n=int((duration+2)//180)
        windows=[]
        for i in range(n):
            a=start+pd.Timedelta(seconds=i*180)
            b=min(a+pd.Timedelta(seconds=180),end)
            if (b-a).total_seconds()<178:continue
            overlaps=[]
            for e in annotated:
                t=e["timestamp_equivital_stimato"]
                if pd.notna(t) and a<=t<b:overlaps.append(e["event"])
            windows.append(dict(id=subject,protocol=cfg["protocol"],window=i+1,
                cosmed_gap_overlap=gap_overlaps_window(segments,a-pd.Timedelta(seconds=off),b-pd.Timedelta(seconds=off)),
                start=a,end=b,duration_s=(b-a).total_seconds(),
                events=";".join(sorted(set(overlaps))),sync_status=status))
        win=pd.DataFrame(windows)
    else:
        win=pd.DataFrame(columns=["id","protocol","window","start","end","duration_s","events","sync_status","cosmed_gap_overlap"])
    # Per acquisizioni incomplete con estremi ricostruiti, distinguere disponibilita e qualita.
    if not win.empty and (start_override is not None or end_override is not None):
        for i, r in win.iterrows():
            left = r.start - pd.Timedelta(seconds=off)
            right = r.end - pd.Timedelta(seconds=off)
            observed = c.loc[(c.timestamp >= left) & (c.timestamp < right)]
            outside = left < c.timestamp.min() or right > c.timestamp.max()
            gap = gap_overlaps_window(segments, left, right)
            win.loc[i, 'cosmed_n_samples'] = len(observed)
            win.loc[i, 'cosmed_availability'] = ('ASSENTE' if observed.empty else
                'PARZIALE' if outside or gap else 'PRESENTE')
            win.loc[i, 'cosmed_gap_overlap'] = bool(outside or gap)
            win.loc[i, 'exercise_start_source'] = 'OVERRIDE' if start_override is not None else 'COSMED'
            win.loc[i, 'exercise_end_source'] = 'OVERRIDE' if end_override is not None else 'COSMED'
    if off != 0 and not win.empty:
        win['cosmed_offset_seconds']=off
    sync_summary={'status':'NON_CALCOLATO','estimate_s':None,'mad_s':None,'range_s':None,'n_usable':0}
    a=pd.DataFrame()
    s=pd.DataFrame()
    if not args.skip_equivital and eq:
        if not eq.is_file(): raise FileNotFoundError(f"Equivital non trovato: {eq}")
        lower=start-pd.Timedelta(minutes=8)
        upper=(end or start+pd.Timedelta(minutes=35))+pd.Timedelta(minutes=8)
        a,s,coverage=read_equivital(eq,lower,upper)
        if coverage.empty:
            raise ValueError('Nessuna riga Equivital letta: controllare file e formato')
        overlap=(not a.empty) or (not s.empty)
        if not overlap:
            raise ValueError('Nessun campione Equivital nella fascia oraria COSMED (+/- 8 minuti). Controllare gli orari e i file; nessuna sincronizzazione validata.')
        if args.detailed_outputs: save_csv(coverage,out/"copertura_equivital.csv")
        save_csv(a,out/"accelerazione_1s.csv")
        candidates,sync_summary=estimate_transitions(a,phases,args.transition_search_s)
        if args.detailed_outputs: save_csv(candidates,out/'stima_transizioni.csv')
        if args.detailed_outputs: (out/'stima_offset.txt').write_text(
            'DIAGNOSTICA: differenze tra transizioni motorie e fasi COSMED, NON offset validato\n'
            + '\n'.join(f'{k}: {v}' for k,v in sync_summary.items())+'\n'
            + 'Per applicare un offset serve revisione umana e --reviewed-offset N.\n',
            encoding='utf-8')
        save_csv(s,out/"hr_br_grezzi_5s.csv")
        if not s.empty and not win.empty:
            # Nessuna interpolazione di HR: valori sospetti segnalati, non corretti.
            s["hr_low_flag"]=s.low_hr_confidence.astype(str).str.upper().eq("Y")
            s["ecg_sat_flag"]=s.ecg_saturation.astype(str).str.upper().eq("Y")
            s["hr_usable"]=s.hr.notna() & ~s.hr_low_flag & ~s.ecg_sat_flag & s.hr.between(35,220)
            s["br_usable"]=s.br.notna() & s.br.between(4,70)
            for i,r in win.iterrows():
                q=s[(s.timestamp>=r.start)&(s.timestamp<r.end)]
                win.loc[i,"hr_mean_valid"]=q.loc[q.hr_usable,"hr"].mean()
                win.loc[i,"br_mean_screened"]=q.loc[q.br_usable,"br"].mean()
                win.loc[i,"hr_valid_fraction"]=q.hr_usable.mean() if len(q) else np.nan
                win.loc[i,"br_screened_fraction"]=q.br_usable.mean() if len(q) else np.nan
                win.loc[i,"n_summary"]=len(q)
                win.loc[i,"hr_raw_mean_DIAGNOSTIC_ONLY"]=q.hr.mean()
                win.loc[i,"equivital_summary_coverage_approx"]=min(1.,len(q)/(r.duration_s/5.))
        if not win.empty:
            for i,r in win.iterrows():
                acc_window=a[(a.timestamp>=r.start)&(a.timestamp<r.end)] if not a.empty else a
                win.loc[i,'acc_1s_coverage']=min(1.,len(acc_window)/r.duration_s)
                win.loc[i,'acc_std_mean']=acc_window.acc_std.mean() if not acc_window.empty else np.nan
                win.loc[i,'acc_std_median']=acc_window.acc_std.median() if not acc_window.empty else np.nan
            # Non sostituire i dati mancanti: segnalare esplicitamente la copertura.
            win['equivital_partial_window']=(win['acc_1s_coverage'].fillna(0)<0.8) | (win.get('equivital_summary_coverage_approx',pd.Series(0.,index=win.index)).fillna(0)<0.8)
        if not a.empty:
            a["activity_30s"]=a.acc_std.rolling(30,center=True,min_periods=15).median()
            fig,ax=plt.subplots(figsize=(15,5))
            ax.plot(a.timestamp.dt.total_seconds()/3600,a.activity_30s,lw=1,label="Variabilità accelerazione (30 s)")
            for _,r in phases.iterrows():
                if r.phase in ("REST","WARMUP","EXERCISE","RECOVERY"):
                    t=r.equivital_nominal
                    ax.axvline(t.total_seconds()/3600,ls="--",alpha=.6,color="black")
                    ax.text(t.total_seconds()/3600,ax.get_ylim()[1],r.phase,rotation=90,va="top",fontsize=8)
            for e in annotated:
                if pd.notna(e["timestamp_equivital_stimato"]):
                    ax.axvline(e["timestamp_equivital_stimato"].total_seconds()/3600,ls=":",color="tab:orange",alpha=.65)
            if 'candidates' in locals():
                for _,cand in candidates.iterrows():
                    if pd.notna(cand.equivital_event_time):
                        ax.axvline(cand.equivital_event_time.total_seconds()/3600,ls=':',color='tab:green',alpha=.8)
            for label,t in [('Inizio override',start_override),('Fine override',end_override)]:
                if t is not None:
                    ax.axvline(t.total_seconds()/3600,ls='--',color='tab:purple',label=label)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos: display_clock(pd.Timedelta(seconds=round(x*3600)))))
            ax.legend();ax.set_ylabel("Variabilità accelerazione (unità dispositivo)")
            ax.set_xlabel("Orario Equivital (HH:MM:SS); nero=COSMED nominale, arancione=eventi")
            fig.tight_layout()
            fig.savefig(out/"diagnostica_accelerometro.png",dpi=160);plt.close(fig)
    if not args.skip_equivital and eq is None:
        print("ATTENZIONE: nessun file Equivital configurato; diagnostica non eseguita",flush=True)
    if 'equivital_partial_window' not in win.columns:
        win['equivital_partial_window']=True
    if not win.empty:
        win['window_quality_note']=np.select(
            [win.cosmed_gap_overlap.fillna(False),win.equivital_partial_window.fillna(True)],
            ['COSMED_DISCONTINUO','EQUIVITAL_PARZIALE'],default='COPERTURA_DA_VALIDARE')
    save_csv(win,out/"finestre_3min.csv")
    if args.v6_diagnostics and not args.skip_v6_diagnostics and not args.skip_equivital and eq is not None and not a.empty and not s.empty:
        from sync_diagnostics_v6 import run as run_v6_diagnostics
        run_v6_diagnostics(out/"accelerazione_1s.csv",out/"hr_br_grezzi_5s.csv",
                           out/"transizioni_fasi.csv",out/f"diagnostica_v6_{subject}",
                           search_s=args.transition_search_s,max_offset_s=args.sensitivity_range_s)
    report=[
        f"Partecipante: {subject} ({cfg['protocol']})",
        f"Equivital: {cfg['equivital_status']} | COSMED: {cfg['cosmed_status']}",
        f"Note originali: {cfg['notes']}",
        "MODALITA ORARIO: solo HH:MM:SS e durate; nessuna data fittizia.",
        "ATTENZIONE: la corrispondenza di orario non dimostra che i file siano della stessa sessione.",
        f"Inizio COSMED nominale: {display_clock(start_nom)}",
        f"Fine COSMED nominale: {display_clock(end_nom)}",
        f"Offset configurato: {off:+.0f} s; revisionato: {reviewed}",
        f"Inizio Equivital adottato: {display_clock(start)}",
        f"Fine Equivital adottata: {display_clock(end)}",
        f"Stato sincronizzazione: {status}",
        f"Stima transizioni (NON offset validato): {sync_summary}",
        'ATTENZIONE: ritardi di movimento e disallineamento orologi non sono separabili dalle sole transizioni.',
        'Nessuna stima viene applicata automaticamente. Per approvare: --reviewed-offset SECONDI.', 
        f"Finestre da 3 min: {len(win)}",
        f"File COSMED: {', '.join(p.name for p in cps)}",
        f"Intervalli COSMED rilevati: {len(segments.loc[segments.kind.isin(['between_files_gap','internal_gap'])])}",
        f"Finestre con gap COSMED: {int(win.cosmed_gap_overlap.fillna(False).sum()) if 'cosmed_gap_overlap' in win else 0}",
        f"Finestre Equivital parziali (soglia esplorativa 80%): {int(win.equivital_partial_window.fillna(False).sum()) if 'equivital_partial_window' in win else 'non valutate'}",
        "ATTENZIONE: il Test Time COSMED potrebbe non coincidere con t=0.",
        "Le fasi e gli eventi sono candidati temporali da validare con il grafico.",
        "I valori HR/BR screened sono diagnostici: soglie iniziali, NON validazione clinica.",
        "La gestione di ECG/IBI/HRV e l'allineamento Borg richiedono fasi successive.",
        "Nel Pilot le pause Stroop sono solo etichettate; verificare gli orari reali."
    ]
    if start_override is not None or end_override is not None:
        report.append("Estremi override: ricostruzione manuale distinta dalle etichette COSMED originali.")
        if not win.empty:
            report.append("Disponibilita COSMED: " + str(win.cosmed_availability.value_counts().to_dict()))
    (out/"report.txt").write_text("\n".join(report)+"\n",encoding="utf-8")
    print("\n".join(report))
if __name__=="__main__":main()
