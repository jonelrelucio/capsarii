#!/usr/bin/env python3
"""Diagnostica CAPSARII v6 su orari senza date (Timedelta HH:MM:SS)."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

EVENTS=('WARMUP','EXERCISE','RECOVERY')

def load_csv(path):
    if not Path(path).exists(): raise FileNotFoundError(path)
    return pd.read_csv(path)

def parse_times(df, columns=('timestamp',)):
    df=df.copy()
    for col in columns:
        if col in df: df[col]=pd.to_timedelta(df[col],errors='coerce')
    return df

def detect_edges(acc, phases, search_s=35, baseline_s=8, min_samples=5):
    from pipeline import estimate_transitions
    return estimate_transitions(acc,phases,search_s,baseline_s,min_samples)

def plot_zoom(acc, phases, candidates, out, radius=55):
    a=parse_times(acc).sort_values('timestamp')
    for _,event in phases.iterrows():
        phase=str(event['phase']).upper()
        if phase not in EVENTS: continue
        t=pd.Timedelta(event['timestamp'])
        seg=a[(a.timestamp>=t-pd.Timedelta(seconds=radius)) & (a.timestamp<=t+pd.Timedelta(seconds=radius))]
        if seg.empty: continue
        fig,ax=plt.subplots(figsize=(11,4.5))
        ax.plot((seg.timestamp-t).dt.total_seconds(),seg.acc_std,color='tab:blue',lw=1.3,label='Variabilità accelerazione (1 s)')
        ax.axvline(0,color='black',ls='--',lw=1.4,label='COSMED nominale')
        matched=candidates[(candidates.phase==phase)&(candidates.cosmed_time==t)]
        if not matched.empty and pd.notna(matched.iloc[0].delta_s):
            r=matched.iloc[0];delta=float(r.delta_s)
            ax.axvline(delta,color='tab:green',ls=':',lw=1.7,label=f'Rilevamento motorio: {delta:+g} s')
            ax.set_title(f'{phase} — {str(t)} — {"utilizzabile" if bool(r.usable) else "NON utilizzabile"} ({r.reason})')
        else: ax.set_title(f'{phase} — {str(t)} — nessun rilevamento')
        ax.set_xlabel('Secondi rispetto alla transizione COSMED')
        ax.set_ylabel('Deviazione standard accelerazione (unità dispositivo)')
        ax.grid(alpha=.2);ax.legend(loc='best');fig.tight_layout()
        fig.savefig(out/f'zoom_{phase.lower()}_{int(t.total_seconds()):06d}.png',dpi=150)
        plt.close(fig)

def add_flags(s):
    s=parse_times(s)
    s['hr_usable']=pd.to_numeric(s.hr,errors='coerce').between(35,220)&~s.low_hr_confidence.astype(str).str.upper().eq('Y')&~s.ecg_saturation.astype(str).str.upper().eq('Y')
    s['br_usable']=pd.to_numeric(s.br,errors='coerce').between(4,70)
    return s

def summarize_windows(acc,s,start,end,offset,window_s=180):
    rows=[];shift=pd.Timedelta(seconds=float(offset));st=start+shift;en=end+shift
    n=int(((en-st).total_seconds()+2)//window_s)
    for i in range(n):
        lo=st+pd.Timedelta(seconds=i*window_s)
        hi=min(lo+pd.Timedelta(seconds=window_s),en)
        if (hi-lo).total_seconds()<178: continue
        q=s[(s.timestamp>=lo)&(s.timestamp<hi)]
        z=acc[(acc.timestamp>=lo)&(acc.timestamp<hi)]
        hr=q.loc[q.hr_usable,'hr'];br=q.loc[q.br_usable,'br']
        rows.append(dict(window=i+1,offset_s=float(offset),start=lo,end=hi,
            hr_mean=float(hr.mean()) if len(hr) else np.nan,
            br_mean=float(br.mean()) if len(br) else np.nan,
            activity_mean=float(z.acc_std.mean()) if len(z) else np.nan,
            hr_valid_fraction=float(q.hr_usable.mean()) if len(q) else np.nan,
            br_valid_fraction=float(q.br_usable.mean()) if len(q) else np.nan,
            n_hr_valid=len(hr),n_br_valid=len(br),n_activity=len(z),
            activity_coverage=float(len(z)/(hi-lo).total_seconds()) if len(z) else 0.))
    return pd.DataFrame(rows)

def sensitivity(acc,s,phases,offsets,out,relative_limit=5.):
    phases=parse_times(phases)
    ex=phases[phases.phase.astype(str).str.contains('EXERCISE',na=False)]
    if ex.empty: return None
    start=ex.iloc[0].timestamp
    recovery=phases[(phases.timestamp>start)&phases.phase.astype(str).str.contains('RECOVERY',na=False)]
    if recovery.empty: return None
    end=recovery.iloc[0].timestamp
    a=parse_times(acc);s=add_flags(s)
    baseline=summarize_windows(a,s,start,end,0)
    if baseline.empty: return None
    all_windows=[]
    for off in offsets:
        w=summarize_windows(a,s,start,end,off)
        if not w.empty: all_windows.append(w)
    if not all_windows: return None
    full=pd.concat(all_windows,ignore_index=True)
    from pipeline import save_csv
    save_csv(full,out/'sensibilita_finestre_dettaglio.csv')
    metrics=['hr_mean','br_mean','activity_mean'];comparisons=[]
    for off,group in full.groupby('offset_s'):
        m=group.merge(baseline[['window']+metrics],on='window',how='inner',suffixes=('','_base'))
        for metric in metrics:
            x=pd.to_numeric(m[metric],errors='coerce');b=pd.to_numeric(m[metric+'_base'],errors='coerce')
            valid=x.notna()&b.notna();absolute=(x[valid]-b[valid]).abs()
            rel=100*absolute/b[valid].abs().replace(0,np.nan)
            comparisons.append(dict(offset_s=off,feature=metric,n_comparable=int(valid.sum()),
                max_abs_delta=float(absolute.max()) if len(absolute) else np.nan,
                max_relative_pct=float(rel.max()) if rel.notna().any() else np.nan,
                mean_abs_delta=float(absolute.mean()) if len(absolute) else np.nan,
                max_relative_threshold_pct=relative_limit))
    comp=pd.DataFrame(comparisons)
    comp.to_csv(out/'sensibilita_offset.csv',index=False)
    fig,axes=plt.subplots(3,1,figsize=(10,9),sharex=True)
    for ax,metric in zip(axes,metrics):
        r=comp[comp.feature==metric]
        ax.plot(r.offset_s,r.max_relative_pct,marker='o',markersize=3)
        ax.axhline(relative_limit,color='tab:red',ls='--',alpha=.65,label=f'Soglia esplorativa {relative_limit:g}%')
        ax.set_ylabel(f'{metric}\nmax variazione (%)');ax.grid(alpha=.2);ax.legend(loc='best',fontsize=8)
    axes[-1].set_xlabel('Offset ipotizzato Equivital − COSMED (secondi)')
    fig.suptitle('Sensibilità delle feature medie a uno spostamento temporale\nSolo finestre confrontabili; nessuna validazione degli orologi')
    fig.tight_layout();fig.savefig(out/'sensibilita_offset.png',dpi=150);plt.close(fig)
    return comp

def run(acc_path,summary_path,phase_path,out,search_s=35,max_offset_s=10,step_s=1,limit_pct=5):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    a=load_csv(acc_path);s=load_csv(summary_path);p=load_csv(phase_path)
    for col in ('timestamp','acc_std','n_acc'):
        if col not in a: raise ValueError(f'Accelerazione: colonna mancante {col}')
    for col in ('timestamp','hr','br','low_hr_confidence','ecg_saturation'):
        if col not in s: raise ValueError(f'HR/BR: colonna mancante {col}')
    for col in ('timestamp','phase'):
        if col not in p: raise ValueError(f'Fasi: colonna mancante {col}')
    p=parse_times(p);a=parse_times(a)
    cand,stats=detect_edges(a,p,search_s=search_s)
    from pipeline import save_csv
    save_csv(cand,out/'stima_transizioni_v6.csv')
    plot_zoom(a,p,cand,out)
    offsets=np.arange(-max_offset_s,max_offset_s+step_s,step_s,dtype=float)
    comp=sensitivity(a,s,p,offsets,out,relative_limit=limit_pct)
    lines=['CAPSARII v6 — DIAGNOSTICA DI SINCRONIZZAZIONE',
           'Differenze di movimento NON equivalgono necessariamente a offset degli orologi.',
           'Stato: NON_VALIDATO; nessuna correzione applicata automaticamente.',
           f'Stima mediana transizioni: {stats.get("estimate_s")}',
           f'MAD: {stats.get("mad_s")}',f'Eventi utilizzabili: {stats.get("n_usable",0)}',
           f'Esito transizioni: {stats.get("status")}',
           f'Sensibilità calcolata per offset da {-max_offset_s} a {max_offset_s} s, passo {step_s} s.',
           f'Soglia {limit_pct}%: criterio esplorativo, NON criterio clinico né prova di sincronizzazione.']
    if comp is None:
        lines.append('Sensibilità NON DISPONIBILE: manca inizio/fine esercizio o finestre utilizzabili.')
    else:
        subset=comp[comp.offset_s!=0]
        for metric in ('hr_mean','br_mean','activity_mean'):
            r=subset[subset.feature==metric];r=r[r.n_comparable>0]
            if r.empty: lines.append(f'{metric}: NON VALUTABILE (nessuna finestra confrontabile)')
            else:
                lines.append(f'{metric}: max variazione relativa {r.max_relative_pct.max():.3f}%; '
                             f'max variazione assoluta {r.max_abs_delta.max():.3f}; '
                             f'finestre confrontabili min {int(r.n_comparable.min())}')
    lines += ['IMPORTANTE: il confronto di medie non valida l\'associazione con Borg, le pause Stroop o feature sensibili ai bordi.',
              'Per approvare un offset serve evidenza esterna/strumentale o revisione documentata.',
              'Se manca HR affidabile, non concludere che la sincronizzazione sia robusta per HR.']
    (out/'diagnostica_v6.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return lines

def main():
    ap=argparse.ArgumentParser(description='Diagnostica v6 su CSV esportati dalla pipeline')
    ap.add_argument('--acceleration',required=True);ap.add_argument('--summary',required=True)
    ap.add_argument('--phases',required=True);ap.add_argument('--out',required=True)
    ap.add_argument('--search-s',type=int,default=35);ap.add_argument('--max-offset-s',type=int,default=10)
    ap.add_argument('--step-s',type=int,default=1);ap.add_argument('--relative-limit-pct',type=float,default=5)
    args=ap.parse_args()
    if args.search_s<10 or args.max_offset_s<0 or args.step_s<1: ap.error('Parametri temporali non validi')
    print('\n'.join(run(args.acceleration,args.summary,args.phases,args.out,args.search_s,args.max_offset_s,args.step_s,args.relative_limit_pct)))

def reconstruct(acc):
    # Fixed exploratory criteria, Warfighter only; no COSMED labels used.
    a=acc.set_index('timestamp').acc_std.sort_index().resample('1s').median()
    smooth=a.rolling(30,center=True,min_periods=24).median()
    baseline=float(smooth.quantile(.15)); high=float(smooth.quantile(.85))
    if not np.isfinite(high) or high<=max(3*baseline,10): raise ValueError('Contrasto insufficiente')
    low=baseline+.15*(high-baseline); upper=baseline+.55*(high-baseline)
    def runs(mask):
        groups=mask.ne(mask.shift()).cumsum()
        return [(g.index[0],g.index[-1]+pd.Timedelta(seconds=1)) for _,g in mask.groupby(groups) if g.iloc[0]]
    candidates=[(s,e) for s,e in runs(smooth.ge(upper)) if (e-s).total_seconds()>=600]
    if not candidates: raise ValueError('Nessun esercizio sostenuto >=600 s')
    start,end=max(candidates,key=lambda x:x[1]-x[0])
    warm=[(s,e) for s,e in runs(smooth.ge(low)) if s<=start<e]
    if not warm: raise ValueError('Warmup non identificabile')
    w,r=warm[0]
    return smooth,dict(WARMUP=w,EXERCISE=start,RECOVERY=end,REST_FINAL=r),baseline,high,low,upper


def reconstruct_run(subject,out,results):
    from pipeline import discover_files, read_equivital, read_cosmed_one, secs, save_csv, display_clock
    from quality_control_v3 import read_equivital_qc, apply_qc
    from openpyxl import load_workbook
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    eq,paths=discover_files(subject)
    if not eq or len(paths)!=1: raise ValueError('Richiesto un file per dispositivo')
    slow,a=read_equivital_qc(eq)
    for key,kwargs in [('hr',dict(lower=60,upper=220)),('br',dict(upper_suspect=50))]:
        slow=apply_qc(slow,key,**kwargs)
    smooth,edges,base,high,low,upper=reconstruct(a)
    save_csv(pd.DataFrame([dict(phase=k,timestamp=v) for k,v in edges.items()]),out/'ricostruzione_fasi.csv')
    fig,ax=plt.subplots(figsize=(14,5));ax.plot(smooth.index.total_seconds()/3600,smooth,label='Mediana mobile 30 s')
    for v in (low,upper):ax.axhline(v,ls=':',color='gray')
    for k,v in edges.items():ax.axvline(v.total_seconds()/3600,ls='--',label=k+' '+display_clock(v))
    ax.legend();ax.set_xlabel('Ora Equivital (ore decimali)');ax.set_ylabel('ACC std');fig.tight_layout();fig.savefig(out/'ricostruzione_fasi.png',dpi=150);plt.close(fig)
    c,_=read_cosmed_one(paths[0]); w=load_workbook(paths[0],read_only=True,data_only=True)
    try:
        rows=iter(w['Data'].values);h={str(v).strip().lower():i for i,v in enumerate(next(rows))};vals=[]
        for row in rows:
            if np.isfinite(secs(row[h['t']])):vals.append([row[h['hr']],row[h['rf']]])
    finally:w.close()
    assert len(vals)==len(c)
    c[['hr','br']]=pd.DataFrame(vals,index=c.index).apply(pd.to_numeric,errors='coerce')
    def bins(d,key):
        # Griglia comune ancorata alla mezzanotte, non al primo campione.
        return d.groupby(d.timestamp.dt.floor('10s'))[key].median().dropna()
    rows=[];pairs={}
    for key in ('hr','br'):
        e=bins(slow[slow[key+'_qc'].eq('VALID')],key)
        for off in range(3300,3901,10):
            shifted=c.copy();shifted.timestamp+=pd.Timedelta(seconds=off)
            z=pd.concat([e.rename('eq'),bins(shifted,key).rename('cos')],axis=1).dropna()
            for label,lo,hi in [('all',edges['WARMUP'],edges['REST_FINAL']+pd.Timedelta(minutes=5)),('first',edges['EXERCISE'],edges['EXERCISE']+pd.Timedelta(minutes=15)),('second',edges['EXERCISE']+pd.Timedelta(minutes=15),edges['RECOVERY'])]:
                q=z.loc[(z.index>=lo)&(z.index<hi)];n=len(q)
                rows.append(dict(signal=key,interval=label,offset_s=off,n_pairs=n,r=q['eq'].corr(q['cos']) if n>=30 else np.nan,mae=(q['eq']-q['cos']).abs().mean()))
            pairs[key,off]=z
    scores=pd.DataFrame(rows);scores.to_csv(out/'stima_offset.csv',index=False)
    fig,axs=plt.subplots(2,1,figsize=(10,7),sharex=True)
    for ax,key in zip(axs,('hr','br')):
        for label,g in scores[scores.signal.eq(key)].groupby('interval'):ax.plot(g.offset_s,g.r,label=label)
        ax.set_ylabel(key+' Pearson r');ax.legend()
    axs[-1].set_xlabel('Offset COSMED -> Equivital (s)');fig.tight_layout();fig.savefig(out/'correlazione_offset.png',dpi=150);plt.close(fig)
    best=scores.dropna(subset=['r']).sort_values('r',ascending=False).groupby(['signal','interval']).head(1)
    fig,axs=plt.subplots(2,2,figsize=(14,7))
    for i,key in enumerate(('hr','br')):
        candidate=best[(best.signal==key)&(best.interval=='all')]
        chosen=int(candidate.iloc[0].offset_s) if not candidate.empty else 3560
        for j,off in enumerate((0,chosen)):
            ax=axs[i,j];ax.plot(slow.timestamp.dt.total_seconds()/3600,slow[key].where(slow[key+'_qc'].eq('VALID')),'.',ms=2,label='Equivital QC');ax.plot((c.timestamp.dt.total_seconds()+off)/3600,c[key],'.',ms=2,label='COSMED');ax.set_title(f'{key} offset {off}s (ipotesi)');ax.legend()
    fig.tight_layout();fig.savefig(out/'confronto_segnali_allineati.png',dpi=150);plt.close(fig)
    validation=[]
    from pipeline import config_row
    for folder in sorted(Path(results).glob('S*')):
        if folder.name==subject or config_row(folder.name)['protocol'].lower()!='warfighter':continue
        cfg=config_row(folder.name)
        if cfg['exercise_start_override'] or cfg['exercise_end_override']:continue
        try:
            p=parse_times(load_csv(folder/'transizioni_fasi.csv')); aa=parse_times(load_csv(folder/'accelerazione_1s.csv')); _,ee,*_=reconstruct(aa)
            for phase in EVENTS:
                ref=p.loc[p.phase.eq(phase),'timestamp']
                if len(ref):validation.append(dict(subject=folder.name,phase=phase,estimated=ee[phase],reference=ref.iloc[0],error_s=(ee[phase]-ref.iloc[0]).total_seconds(),status='CANDIDATE'))
        except (ValueError,FileNotFoundError) as exc:validation.append(dict(subject=folder.name,status=str(exc)))
    save_csv(pd.DataFrame(validation),out/'validazione_fasi.csv')
    if best.empty:
        print('ATTENZIONE: nessuna correlazione stimabile; controllare n_pairs in stima_offset.csv')
    text='DIAGNOSTICA ESPLORATIVA — nessun offset applicato ai risultati ufficiali\n'+f'Soglie euristiche: q15={base:.3f}, q85={high:.3f}, low={low:.3f}, upper={upper:.3f}; durata minima 600 s.\n'+str(edges)+'\n'+best.to_string(index=False)+'\nValidazione retrospettiva su Warfighter senza override; etichette COSMED non ground truth strumentale. Soglie non validate indipendentemente.\n'
    (out/'report_ricostruzione.txt').write_text(text,encoding='utf-8');print(text)

def search_offset(subject,out,minimum,maximum,step):
    from pipeline import discover_files, read_cosmed, secs, save_csv
    from quality_control_v3 import read_equivital_qc, apply_qc
    from openpyxl import load_workbook
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    eq,paths=discover_files(subject)
    if not eq or len(paths)!=1: raise ValueError('Richiesto un file per dispositivo')
    c,phases,_=read_cosmed(paths)
    w=load_workbook(paths[0],read_only=True,data_only=True)
    try:
        rows=iter(w['Data'].values);h={str(v).strip().lower():i for i,v in enumerate(next(rows))};vals=[]
        for row in rows:
            if np.isfinite(secs(row[h['t']])): vals.append((secs(row[h['t']]),row[h['hr']],row[h['rf']]))
    finally: w.close()
    v=pd.DataFrame(vals,columns=['t_s','hr','br'])
    if len(v)!=len(c) or not np.allclose(v.t_s,c.sort_index().t_s): raise ValueError('Campioni COSMED non corrispondenti')
    c=c.sort_index();c[['hr','br']]=v[['hr','br']].apply(pd.to_numeric,errors='coerce').values
    slow,a=read_equivital_qc(eq)
    for key,kwargs in [('hr',dict(lower=60,upper=220)),('br',dict(upper_suspect=50))]:
        slow=apply_qc(slow,key,**kwargs)
    ex=phases[phases.phase.eq('EXERCISE')].timestamp
    if ex.empty: raise ValueError('EXERCISE assente')
    start=ex.iloc[0];rec=phases[(phases.timestamp>start)&phases.phase.eq('RECOVERY')].timestamp
    if rec.empty: raise ValueError('RECOVERY assente')
    end=rec.iloc[0];mid=start+(end-start)/2
    save_csv(phases,out/'fasi_cosmed_originali.csv')
    rows=[]; series={}
    for key in ('hr','br'):
        e=slow[slow[key+'_qc'].eq('VALID')].groupby(slow.timestamp.dt.floor('10s'))[key].median().dropna()
        cc=c[c[key].gt(0)].groupby(c.timestamp.dt.floor('10s'))[key].median().dropna()
        series[key]=(e,cc)
        for off in range(minimum,maximum+1,step):
            shift=pd.Timedelta(seconds=off); shifted=cc.copy();shifted.index+=shift
            z=pd.concat([e.rename('eq'),shifted.rename('cos')],axis=1).dropna()
            for label,lo,hi in [('all',c.timestamp.min(),c.timestamp.max()+pd.Timedelta(seconds=10)),('first',start,mid),('second',mid,end)]:
                q=z.loc[(z.index>=lo+shift)&(z.index<hi+shift)];n=len(q)
                rows.append(dict(signal=key,interval=label,offset_s=off,n_pairs=n,r=q['eq'].corr(q['cos']) if n>=30 else np.nan,mae=(q['eq']-q['cos']).abs().mean()))
    scores=pd.DataFrame(rows);scores.to_csv(out/'stima_offset.csv',index=False)
    best=scores.dropna(subset=['r']).sort_values('r',ascending=False).groupby(['signal','interval']).head(1)
    fig,axs=plt.subplots(2,1,figsize=(11,7),sharex=True)
    for ax,key in zip(axs,('hr','br')):
        for label,g in scores[scores.signal.eq(key)].groupby('interval'): ax.plot(g.offset_s,g.r,label=label)
        ax.set_ylabel(key+' Pearson r');ax.legend();ax.grid(alpha=.2)
    axs[-1].set_xlabel('Offset COSMED -> Equivital (s)');fig.tight_layout();fig.savefig(out/'correlazione_offset.png',dpi=150);plt.close(fig)
    joint=scores[scores.interval.eq('all')].pivot(index='offset_s',columns='signal',values='r').dropna()
    if joint.empty: raise ValueError('Nessun offset con entrambe le correlazioni stimabili; consultare CSV')
    joint['mean_r']=joint[['hr','br']].mean(axis=1);joint.to_csv(out/'correlazione_congiunta.csv')
    chosen=int(joint.mean_r.idxmax());shift=pd.Timedelta(seconds=chosen)
    fig,axs=plt.subplots(3,1,figsize=(15,10),sharex=True)
    for ax,key in zip(axs,('hr','br')):
        e,cc=series[key];ax.plot(e.index.total_seconds()/3600,e,'.',ms=3,label='Equivital VALID');ax.plot((cc.index+shift).total_seconds()/3600,cc,'.',ms=3,label='COSMED');ax.set_ylabel(key);ax.legend()
    axs[2].plot(a.timestamp.dt.total_seconds()/3600,a.acc_std,alpha=.4,label='ACC std 1s');axs[2].set_ylabel('ACC std');axs[2].legend()
    for ax in axs:
        for _,p in phases.iterrows(): ax.axvline((p.timestamp+shift).total_seconds()/3600,color='gray',ls='--',alpha=.6)
        ax.grid(alpha=.2)
    for _,p in phases.iterrows(): axs[2].text((p.timestamp+shift).total_seconds()/3600,.98,str(p.phase),rotation=90,va='top',transform=axs[2].get_xaxis_transform(),fontsize=8)
    axs[-1].set_xlabel('Ora Equivital (ore decimali)');fig.suptitle(f'{subject}: ipotesi comune +{chosen} s; fasi COSMED traslate');fig.tight_layout();fig.savefig(out/'confronto_segnali_allineati.png',dpi=150);plt.close(fig)
    text='DIAGNOSTICA ESPLORATIVA — nessuna correzione applicata\n'+phases.to_string(index=False)+'\nMassimi individuali:\n'+best.to_string(index=False)+f'\nIpotesi congiunta (pesi uguali): {chosen} s\n'+scores[(scores.offset_s==chosen)&scores.interval.eq('all')].to_string(index=False)+'\nNumero coppie variabile; correlazione non certifica orologi. Verificare pause e transizioni.\n'
    (out/'report_offset.txt').write_text(text,encoding='utf-8');print(text)

if __name__=='__main__':
    import sys
    if '--search-offset' in sys.argv:
        ap=argparse.ArgumentParser();ap.add_argument('--search-offset',required=True);ap.add_argument('--out',required=True);ap.add_argument('--offset-min',type=int,required=True);ap.add_argument('--offset-max',type=int,required=True);ap.add_argument('--offset-step',type=int,default=10);args=ap.parse_args()
        if args.offset_step<=0 or args.offset_step%10 or args.offset_min%10 or args.offset_max<args.offset_min: ap.error('Usare offset multipli di 10 s e intervallo valido')
        search_offset(args.search_offset,args.out,args.offset_min,args.offset_max,args.offset_step)
    elif '--reconstruct' in sys.argv:
        ap=argparse.ArgumentParser();ap.add_argument('--reconstruct',required=True);ap.add_argument('--out',required=True);ap.add_argument('--results',default='results');args=ap.parse_args();reconstruct_run(args.reconstruct,args.out,args.results)
    else: main()

