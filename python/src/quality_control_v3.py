#!/usr/bin/env python3
"""CAPSARII | Quality control conservativo; finestre SOLO dalla pipeline.

Uso dalla root del progetto:
    python3 src/quality_control_v3.py --id S01
    python3 src/quality_control_v3.py                 # tutti i soggetti in data/

Richiede: numpy, pandas, openpyxl, matplotlib e src/pipeline.py.
Non modifica gli originali, usa solo offset espliciti della pipeline, non interpola dati e non elimina campioni.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from pipeline import all_ids, discover_files, equivital_rows, secs, read_cosmed_one, cosmed_segments

FIELDS = ['hr','br','vo2','vco2','ve']

def as_number(x):
    if x is None or str(x).strip() == '': return np.nan
    try: return float(str(x).strip().replace(',', '.'))
    except (ValueError, TypeError): return np.nan

def flag_true(x):
    return str(x).strip().upper() in {'Y','YES','TRUE','1','SI','SÌ'}

def format_time(x):
    if pd.isna(x): return ''
    seconds = pd.Timedelta(x).total_seconds()
    sign = '-' if seconds < 0 else ''
    seconds = abs(seconds)
    return f'{sign}{int(seconds//3600):02d}:{int(seconds%3600//60):02d}:{seconds%60:06.3f}'

def parse_time_col(series):
    # HH:MM:SS.sss e valori timedelta (senza inventare date)
    return pd.to_timedelta(series, errors='coerce')

def read_equivital_qc(path):
    """Usa il parser originale della pipeline, senza applicare il ritaglio COSMED +/-8min.
    Aggrega accelerazione a 1 s; HR/BR sono campioni effettivamente osservati.
    """
    slow=[]
    acc=defaultdict(lambda: [0, 0., 0., 0., 0., 0., 0., 0., 0., 0.])
    prev=None; day_shift=0
    for sheet, dt, header, row in equivital_rows(path):
        sec=secs(dt)
        if prev is not None and sec < prev-43200: day_shift += 1
        prev=sec
        ts=pd.Timedelta(seconds=sec + day_shift*86400)
        def get(k):
            j=header.get(k)
            return row[j] if j is not None and j<len(row) else None
        hr=as_number(get('hr (bpm)')); br=as_number(get('br (rpm)'))
        if np.isfinite(hr) or np.isfinite(br):
            slow.append((ts,hr,br,get('hr confidence'),get('low hr confidence'),
                         get('br confidence'),get('low br confidence'),get('ecg saturation')))
        xyz=[as_number(get(k)) for k in ('lateral acc','longitudinal acc','vertical acc')]
        if all(np.isfinite(v) for v in xyz):
            x,y,z=xyz; mag=float(np.sqrt(x*x+y*y+z*z)); v=acc[ts.floor('s')]
            v[0]+=1; v[1]+=mag; v[2]+=mag*mag
            for i,axis in enumerate(xyz):
                v[3+i]+=axis; v[6+i]+=axis*axis
            v[9]=max(v[9],abs(x),abs(y),abs(z))
    s=pd.DataFrame(slow,columns=['timestamp','hr','br','hr_confidence','low_hr_confidence',
                                  'br_confidence','low_br_confidence','ecg_saturation'])
    if not s.empty: s=s.sort_values('timestamp').reset_index(drop=True)
    rows=[]
    for ts,v in sorted(acc.items()):
        n=v[0]; avg=v[1]/n
        rows.append((ts,n,avg,np.sqrt(max(0.,v[2]/n-avg**2)),
                     *[v[3+i]/n for i in range(3)],
                     *[np.sqrt(max(0.,v[6+i]/n-(v[3+i]/n)**2)) for i in range(3)],v[9]))
    a=pd.DataFrame(rows,columns=['timestamp','n_acc','acc_mean','acc_std','x_mean','y_mean','z_mean',
                                 'x_std','y_std','z_std','max_abs_axis'])
    return s,a

def apply_qc(frame, name, lower=None, upper=None, upper_suspect=None):
    """Tre stati; i flag di confidenza sono segnali di sospetto, non esclusione automatica."""
    if frame.empty: return frame
    d=frame.copy(); values=pd.to_numeric(d[name],errors='coerce')
    status=np.full(len(d),'VALID',dtype=object)
    reasons=[[] for _ in range(len(d))]
    def mark(mask, state, reason):
        idx=np.flatnonzero(np.asarray(mask, dtype=bool))
        for i in idx:
            if state=='INVALID' or status[i]!='INVALID': status[i]=state
            reasons[i].append(reason)
    mark(values.isna(),'INVALID','missing_or_non_numeric')
    mark(values.notna() & (values<=0),'INVALID','non_positive')
    if lower is not None: mark(values.notna() & (values>0) & (values<lower),'SUSPECT','below_reference')
    if upper is not None: mark(values.notna() & (values>upper),'SUSPECT','above_reference')
    if upper_suspect is not None: mark(values.notna() & (values>upper_suspect),'SUSPECT','above_exercise_reference')
    if name=='hr':
        mark(d.low_hr_confidence.map(flag_true),'SUSPECT','low_hr_confidence')
        mark(d.ecg_saturation.map(flag_true),'SUSPECT','ecg_saturation')
    if name=='br': mark(d.low_br_confidence.map(flag_true),'SUSPECT','low_br_confidence')
    d[name+'_qc']=status;d[name+'_qc_reason']=[';'.join(r) for r in reasons]
    return d

def check_spikes(df,name,rate_limit=None):
    if df.empty or rate_limit is None:return df
    # Solo salti tra campioni vicini: non attraversa lacune temporali.
    t=df.timestamp.dt.total_seconds();v=pd.to_numeric(df[name],errors='coerce')
    dt=t.diff(); slope=(v.diff()/dt).abs()
    mask=dt.gt(0)&dt.le(15)&slope.gt(rate_limit)
    for i in np.flatnonzero(mask.to_numpy()):
        if df.at[i,name+'_qc']!='INVALID':df.at[i,name+'_qc']='SUSPECT'
        old=df.at[i,name+'_qc_reason']
        df.at[i,name+'_qc_reason']=(old+';' if old else '')+'abrupt_change_review'
    return df

def read_cosmed_values(paths):
    """Legge valori dal foglio Data, preservando i Test Time specifici di ogni file."""
    from openpyxl import load_workbook
    frames=[]
    for path in paths:
        # Riusa esattamente la ricostruzione degli orari della pipeline.
        time_df,_=read_cosmed_one(path)
        w=load_workbook(path,read_only=True,data_only=True)
        try:
            sh=w['Data']; rows=iter(sh.values);header=next(rows)
            ix={str(v).strip().lower():i for i,v in enumerate(header) if v is not None}
            def col(names):
                for name in names:
                    if name in ix:return ix[name]
                return None
            indices={'vo2':col(['vo2','vo₂']), 'vco2':col(['vco2','vco₂']), 've':col(['ve'])}
            # Allinea sulle righe con t interpretabile, come read_cosmed_one.
            vals=[]
            for row in rows:
                j=ix['t']; tt=secs(row[j]) if j<len(row) else np.nan
                if not np.isfinite(tt):continue
                vals.append({k:as_number(row[i]) if i is not None and i<len(row) else np.nan for k,i in indices.items()})
            if len(vals)!=len(time_df):
                raise ValueError(f'{path}: conteggio righe COSMED incoerente ({len(vals)} vs {len(time_df)})')
            d=time_df[['timestamp','file','phase','t_s']].copy().reset_index(drop=True)
            for k in indices:d[k]=[v[k] for v in vals]
            frames.append(d)
        finally:w.close()
    return pd.concat(frames,ignore_index=True).sort_values('timestamp').reset_index(drop=True)

def export(df,path):
    d=df.copy()
    if 'timestamp' in d:d['timestamp']=d.timestamp.map(format_time)
    d.to_csv(path,index=False)

def report_signal(df,name,device):
    if df.empty or name+'_qc' not in df:return dict(device=device,signal=name,n_observed=0,n_valid=0,n_suspect=0,n_invalid=0,valid_pct_of_observed=np.nan)
    counts=df[name+'_qc'].value_counts()
    n=len(df)
    return dict(device=device,signal=name,n_observed=n,n_valid=int(counts.get('VALID',0)),
                n_suspect=int(counts.get('SUSPECT',0)),n_invalid=int(counts.get('INVALID',0)),
                valid_pct_of_observed=round(100*counts.get('VALID',0)/n,2))

def read_windows(path):
    if not path.is_file():return pd.DataFrame()
    d=pd.read_csv(path)
    if 'start' not in d or 'end' not in d:return pd.DataFrame()
    d['start']=parse_time_col(d['start']);d['end']=parse_time_col(d['end'])
    if d[['start','end']].isna().any().any() or d['window'].duplicated().any():
        raise ValueError(f'{path}: finestre mancanti, non interpretabili o duplicate')
    if (d['end']<=d['start']).any():
        raise ValueError(f'{path}: intervalli con end <= start: controllare la pipeline')
    if (d['end']-d['start']).dt.total_seconds().gt(182).any():
        raise ValueError(f'{path}: finestre oltre 182 s: controllare la pipeline')
    if d.sort_values('start')['start'].iloc[1:].reset_index(drop=True).lt(d.sort_values('start')['end'].iloc[:-1].reset_index(drop=True)).any():
        raise ValueError(f'{path}: finestre sovrapposte: controllare la pipeline')
    d['window_source']='PIPELINE_ONLY'
    return d

def infer_cadence(df, max_gap=30):
    if df.empty or len(df)<3: return np.nan
    d=df.timestamp.sort_values().drop_duplicates().diff().dt.total_seconds().dropna()
    d=d[(d>0)&(d<=max_gap)]
    return float(d.median()) if len(d) else np.nan

def detect_local_spikes(df, signal, max_gap_s, threshold=6.0):
    """Robust isolated spikes: compare to the two immediate neighbours within continuous data.
    Flags candidates for review only. No smoothing or correction.
    """
    if df.empty or len(df)<5:return df
    d=df.sort_values(['file','timestamp'] if 'file' in df else ['timestamp']).copy()
    for _,g in (d.groupby('file',sort=False) if 'file' in d else [('all',d)]):
        x=pd.to_numeric(g[signal],errors='coerce')
        dt1=g.timestamp.diff().dt.total_seconds()
        dt2=g.timestamp.shift(-1).sub(g.timestamp).dt.total_seconds()
        # Large local residual compared to local noise, with a relative threshold.
        center=(x.shift(1)+x.shift(-1))/2
        residual=(x-center).abs()
        local=(x.shift(1)-x.shift(-1)).abs()
        mask=(dt1>0)&(dt1<=max_gap_s)&(dt2>0)&(dt2<=max_gap_s)&(x>0)&(center>0)&(residual>threshold*(local+0.05*center))&(residual>0.25*center)
        for idx in g.index[mask.fillna(False)]:
            if d.at[idx,signal+'_qc']!='INVALID': d.at[idx,signal+'_qc']='SUSPECT'
            old=d.at[idx,signal+'_qc_reason']
            d.at[idx,signal+'_qc_reason']=(old+';' if old else '')+'isolated_spike_review'
    return d.sort_index()

def continuous_plot(ax,df,key,max_gap_s=15):
    if df.empty or key not in df:return
    groups=df.groupby('file',sort=False) if 'file' in df else [('all',df)]
    for _,g in groups:
        g=g.sort_values('timestamp')
        x=g.timestamp.dt.total_seconds()/3600
        y=pd.to_numeric(g[key],errors='coerce').copy()
        y[g.timestamp.diff().dt.total_seconds().gt(max_gap_s)]=np.nan
        ax.plot(x,y,lw=.8,alpha=.85,color='tab:blue')

def plot_diagnostics(slow,acc,cos,subject,path,segments=None,offset=0):
    fig,axs=plt.subplots(6,1,figsize=(16,16),sharex=True)
    specs=[(slow,'hr','HR (bpm)',15),(slow,'br','BR (rpm)',15),
           (acc,'acc_std','ACC std norma (unità dispositivo)',3),
           (cos,'vo2','VO2 (unità originali)',10),(cos,'vco2','VCO2 (unità originali)',10),
           (cos,'ve','VE (unità originali)',10)]
    for ax,(df,key,label,gap) in zip(axs,specs):
        ax.set_ylabel(label,fontsize=9);ax.grid(alpha=.2)
        if df.empty or key not in df:continue
        continuous_plot(ax,df,key,gap)
        x=df.timestamp.dt.total_seconds()/3600
        qc_col='acc_qc' if key=='acc_std' else key+'_qc'
        if qc_col in df:
            bad=df[qc_col].eq('INVALID');sus=df[qc_col].eq('SUSPECT')
            if sus.any():ax.scatter(x[sus],df.loc[sus,key],s=9,color='darkorange',label='Sospetto',zorder=3)
            if bad.any():ax.scatter(x[bad],df.loc[bad,key],s=9,color='crimson',label='Non valido',zorder=3)
            if sus.any() or bad.any():ax.legend(fontsize=7,loc='upper right')
        if key in ('vo2','vco2','ve') and segments is not None and not segments.empty:
            for r in segments.itertuples():
                if r.kind in ('internal_gap','between_files_gap') and r.gap_s>0:
                    ax.axvspan(r.start.total_seconds()/3600,r.end.total_seconds()/3600,color='gray',alpha=.12)
    axs[-1].set_xlabel(f'Ora Equivital (ore decimali; COSMED {offset:+g} s)' if offset else 'Ora del giorno (ore decimali; nessun offset applicato)')
    fig.suptitle(f'{subject} - Quality control v2 | arancione=sospetto, rosso=non valido; grigio=lacune COSMED')
    fig.tight_layout(rect=(0,0,1,.98));fig.savefig(path,dpi=145);plt.close(fig)

def window_metrics(windows,slow,acc,cos,segments):
    rows=[]
    cadence={'hr':infer_cadence(slow),'br':infer_cadence(slow),
             'vo2':infer_cadence(cos,10),'vco2':infer_cadence(cos,10),'ve':infer_cadence(cos,10)}
    for w in windows.itertuples(index=False):
        start=w.start;end=w.end
        if pd.isna(start) or pd.isna(end) or end<=start:continue
        duration=(end-start).total_seconds()
        record={'window':getattr(w,'window',None),'start':format_time(start),'end':format_time(end),'duration_s':duration,
                'window_source':getattr(w,'window_source','pipeline'), 'qc_decision':'NOT_ASSIGNED_PENDING_VALIDATION'}
        for source,signals in ((slow,['hr','br']),(cos,['vo2','vco2','ve'])):
            q=source[(source.timestamp>=start)&(source.timestamp<end)] if not source.empty else source
            for signal in signals:
                n=len(q);nv=int((q[signal+'_qc']=='VALID').sum()) if n else 0
                record[f'{signal}_n_observed']=n;record[f'{signal}_n_valid']=nv
                record[f'{signal}_n_suspect']=int((q[signal+'_qc']=='SUSPECT').sum()) if n else 0
                record[f'{signal}_n_invalid']=int((q[signal+'_qc']=='INVALID').sum()) if n else 0
                record[f'{signal}_valid_pct_observed']=round(100*nv/n,2) if n else np.nan
                available = np.isfinite(pd.to_numeric(q[signal], errors='coerce')) if n else pd.Series(dtype=bool)
                record[f'{signal}_n_available']=int(available.sum())
                record[f'{signal}_n_missing']=n-int(available.sum())
                reasons=q[signal+'_qc_reason'].fillna('').str.split(';') if n else pd.Series(dtype=object)
                for reason in ('above_reference','below_reference','above_exercise_reference','low_hr_confidence','low_br_confidence','ecg_saturation','missing_or_non_numeric','non_positive','abrupt_change_review','isolated_spike_review'):
                    record[f'{signal}_n_reason_{reason}']=int(reasons.map(lambda x: reason in x).sum()) if n else 0
                dt=cadence[signal]
                expected=int(round(duration/dt)) if np.isfinite(dt) and dt>0 else None
                record[f'{signal}_cadence_est_s']=dt
                record[f'{signal}_n_expected_approx']=expected
                available_unique=q.loc[available,'timestamp'].nunique() if n else 0
                record[f'{signal}_available_coverage_pct_approx']=round(100*min(1,available_unique/expected),2) if expected else np.nan
                # Unique timestamps: do not count duplicates as extra coverage.
                observed_unique=q.timestamp.nunique() if n else 0
                record[f'{signal}_observed_coverage_pct_approx']=round(100*min(1,observed_unique/expected),2) if expected else np.nan
                record[f'{signal}_n_missing_slots_approx']=max(0,expected-observed_unique) if expected else np.nan
                valid_unique=q.loc[q[signal+'_qc']=='VALID','timestamp'].nunique() if n else 0
                record[f'{signal}_valid_coverage_pct_approx']=round(100*min(1,valid_unique/expected),2) if expected else np.nan
        q=acc[(acc.timestamp>=start)&(acc.timestamp<end)] if not acc.empty else acc
        record['acc_seconds_observed']=q.timestamp.nunique() if not q.empty else 0
        record['acc_1s_coverage_pct']=round(100*min(1,record['acc_seconds_observed']/duration),2)
        record['acc_seconds_suspect']=int((q.acc_qc=='SUSPECT').sum()) if len(q) else 0
        record['cosmed_gap_overlap']=False
        if segments is not None and not segments.empty:
            record['cosmed_gap_overlap']=any(r.start<end and r.end>start for r in segments.itertuples() if r.kind in ('internal_gap','between_files_gap') and r.gap_s>0)
        rows.append(record)
    return pd.DataFrame(rows)

def process(subject,args):
    eq,paths=discover_files(subject)
    out=Path(args.out)/subject/'quality_control';out.mkdir(parents=True,exist_ok=True)
    print(f'[{subject}] Equivital={eq.name if eq else "assente"}; COSMED={[p.name for p in paths]}',flush=True)
    slow=pd.DataFrame();acc=pd.DataFrame();cos=pd.DataFrame();segments=pd.DataFrame();issues=[]
    if eq:
        slow,acc=read_equivital_qc(eq)
        if not slow.empty:
            slow=apply_qc(slow,'hr',lower=args.hr_min,upper=args.hr_max)
            slow=apply_qc(slow,'br',upper_suspect=args.br_review)
            slow=check_spikes(slow,'hr',args.hr_jump_bpm_s)
            slow=check_spikes(slow,'br',args.br_jump_rpm_s)
            if args.detailed_outputs: export(slow,out/'equivital_hr_br_qc.csv')
        if not acc.empty:
            acc['acc_qc']='VALID';acc['acc_qc_reason']=''
            # Non assumere frequenza accelerometro nominale né soglia fisica in unità sconosciute.
            acc.loc[acc.n_acc<=0,'acc_qc']='INVALID'
            acc.loc[acc.n_acc<=0,'acc_qc_reason']='no_samples'
            if args.detailed_outputs: export(acc,out/'equivital_acc_1s_qc.csv')
    else:issues.append('Equivital mancante')
    windows=read_windows(Path(args.results)/subject/'finestre_3min.csv')
    offset=0.0
    if 'cosmed_offset_seconds' in windows.columns:
        values=pd.to_numeric(windows['cosmed_offset_seconds'],errors='raise')
        if values.isna().any() or not np.isfinite(values).all() or values.nunique()!=1:
            raise ValueError('Offset pipeline mancante o incoerente')
        offset=float(values.iloc[0])
    if paths:
        cos=read_cosmed_values(paths)
        if offset:
            cos['timestamp_original']=cos.timestamp
            cos['timestamp']=cos.timestamp+pd.Timedelta(seconds=offset)
            issues.append(f'Offset COSMED operativo da finestre pipeline: {offset:+g} s; nessuna stima automatica.')
        for name in ('vo2','vco2','ve'):
            cos=apply_qc(cos,name)
        for name in ('vo2','vco2','ve'):
            cos=detect_local_spikes(cos,name,10.,args.cosmed_spike_factor)
        if args.detailed_outputs: export(cos,out/'cosmed_qc.csv')
        segments=cosmed_segments(cos)
        if args.detailed_outputs: segments.assign(start=segments.start.map(format_time),end=segments.end.map(format_time)).to_csv(out/'cosmed_segments_qc.csv',index=False)
    else:issues.append('COSMED mancante')
    rows=[report_signal(slow,k,'Equivital') for k in ('hr','br')]
    rows += [report_signal(cos,k,'COSMED') for k in ('vo2','vco2','ve')]
    if not acc.empty:
        rows.append(dict(device='Equivital',signal='acc_1s',n_observed=len(acc),n_valid=int((acc.acc_qc=='VALID').sum()),n_suspect=int((acc.acc_qc=='SUSPECT').sum()),n_invalid=int((acc.acc_qc=='INVALID').sum()),valid_pct_of_observed=round(100*(acc.acc_qc=='VALID').mean(),2)))
    pd.DataFrame(rows).to_csv(out/'qc_summary.csv',index=False)
    # Unica fonte ammessa per le finestre: output della pipeline.
    # Rimuovi il precedente file QC, anche quando non sono disponibili finestre,
    # per impedire che l'audit riutilizzi risultati esplorativi obsoleti.
    qc_windows_path=out/'qc_finestre_3min.csv'
    if qc_windows_path.exists():
        qc_windows_path.unlink()
    pipeline_windows_path=Path(args.results)/subject/'finestre_3min.csv'
    windows=read_windows(pipeline_windows_path)
    review_path=out/'qc_hr_br_da_verificare.csv'
    if review_path.exists(): review_path.unlink()
    if windows.empty:
        issues.append('NESSUNA FINESTRA PIPELINE: nessun QC per finestre generato. Verificare EXERCISE/RECOVERY, override e sincronizzazione.')
    else:
        # Le metriche si riferiscono agli orari della pipeline, NON ne certificano la validita.
        wm=window_metrics(windows,slow,acc,cos,segments)
        if 'sync_status' in windows.columns:
            wm['pipeline_sync_status']=windows['sync_status'].to_numpy()
        if 'cosmed_gap_overlap' in windows.columns:
            wm['pipeline_cosmed_gap_overlap']=windows['cosmed_gap_overlap'].to_numpy()
        if 'cosmed_availability' in windows.columns:
            availability=windows['cosmed_availability'].astype(str).str.strip().str.upper()
            if not availability.isin(['PRESENTE','PARZIALE','ASSENTE']).all():
                raise ValueError('Disponibilita COSMED pipeline non riconosciuta')
            wm['cosmed_gap_overlap_internal']=wm['cosmed_gap_overlap']
            wm['cosmed_availability']=availability.to_numpy()
            wm['cosmed_gap_overlap']=wm['cosmed_gap_overlap'] | wm['cosmed_availability'].ne('PRESENTE')
            for col in ('cosmed_n_samples','exercise_start_source','exercise_end_source'):
                if col in windows.columns:
                    wm['pipeline_'+col]=windows[col].to_numpy()
            issues.append('Disponibilita temporale COSMED dalla pipeline: '+str(availability.value_counts().to_dict()))
        wm.to_csv(qc_windows_path,index=False)
        # Solo record HR/BR problematici nelle finestre originali, per verifica futura.
        details=[]
        for w in windows.itertuples(index=False):
            if slow.empty: continue
            q=slow.loc[(slow.timestamp>=w.start)&(slow.timestamp<w.end)].copy()
            q=q.loc[(q.hr_qc!='VALID')|(q.br_qc!='VALID')]
            q.insert(0,'window',w.window)
            details.append(q)
        columns=['window','timestamp','hr','br','hr_qc','br_qc','hr_qc_reason','br_qc_reason']
        export(pd.concat(details,ignore_index=True) if details else pd.DataFrame(columns=columns),out/'qc_hr_br_da_verificare.csv')
    if args.plots:plot_diagnostics(slow,acc,cos,subject,out/'qc_diagnostics.png',segments,offset)
    text=[f'CAPSARII - QUALITY CONTROL - {subject}',
          'SCREENING ESPLORATIVO: non costituisce validazione clinica.',
          'Nessuna interpolazione, correzione dei dati o offset automatico.',
          f'HR: 0/mancante INVALID; <{args.hr_min:g} o >{args.hr_max:g} bpm SUSPECT.',
          f'BR: 0/mancante INVALID; >{args.br_review:g} rpm SUSPECT.',
          'Confidenza bassa/ECG saturation: SUSPECT; soglie di salto configurabili.',
          'COSMED: non positivo/mancante INVALID; unita originali non verificate.',
          'ACC: assi finiti aggregati a 1s; non ancora QC di saturazione (unità/limiti ignoti).',
          'Percentuali: frazione dei campioni osservati, NON copertura rispetto ai campioni attesi.',
          'Campioni assenti non vengono inventati; lacune COSMED calcolate anche senza esportazione dettagliata.',
          f'Output dettagliati: {args.detailed_outputs}; grafici: {args.plots}',
          f'Lacune COSMED rilevate: {int(segments.kind.isin(["internal_gap","between_files_gap"]).sum()) if not segments.empty else 0}',
          'Finestre: SOLO dal file finestre_3min.csv della pipeline (--results); mai create dal QC.',
          'Se mancano finestre pipeline, il precedente QC per finestre viene eliminato.',
          'Finestre pipeline mantenute; associazione Borg non valutata.',
          'Finestre: metriche diagnostiche; nessuna decisione automatica di esclusione.',
          'Coperture attese approssimate: cadenza mediana osservata, non specifica hardware.',
          'Picchi COSMED isolati: euristica conservativa, solo SUSPECT, senza correzione.',
          'NOTA: soglie di riferimento a riposo/esercizio non sono criteri di invalidità.',
          '', 'RISULTATI:']
    for r in rows:text.append(f"{r['device']} {r['signal']}: osservati={r['n_observed']} validi={r['n_valid']} sospetti={r['n_suspect']} invalidi={r['n_invalid']}")
    if issues:text.extend(['','AVVISI:']+issues)
    (out/'qc_report.txt').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print('  ->',out,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--id',help='Soggetto SXX; omesso: tutti')
    p.add_argument('--out',default=str(ROOT/'results'))
    p.add_argument('--results',default=str(ROOT/'results'))
    p.add_argument('--hr-min',type=float,default=60.)
    p.add_argument('--hr-max',type=float,default=220.)
    p.add_argument('--br-review',type=float,default=50.)
    p.add_argument('--hr-jump-bpm-s',type=float,default=None,help='Opzionale: soglia salto HR bpm/s')
    p.add_argument('--br-jump-rpm-s',type=float,default=None,help='Opzionale: soglia salto BR rpm/s')
    p.add_argument('--cosmed-spike-factor',type=float,default=6.,help='Sensibilità spike isolati COSMED (default 6)')
    p.add_argument('--detailed-outputs',action='store_true',help='Esporta CSV QC dettagliati')
    p.add_argument('--plots',dest='plots',action='store_true',help='Esporta grafico diagnostico')
    p.add_argument('--no-plots',dest='plots',action='store_false')
    p.set_defaults(plots=False)
    args=p.parse_args()
    ids=[args.id.upper()] if args.id else all_ids()
    if not ids:p.error('Nessun soggetto trovato')
    errors=[]
    for subject in ids:
        try:process(subject,args)
        except Exception as exc:
            print(f'ERRORE {subject}: {exc}',file=sys.stderr,flush=True);errors.append(subject)
    if errors:raise SystemExit('QC fallito per: '+', '.join(errors))
if __name__=='__main__':main()
