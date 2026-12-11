#!/usr/bin/env python3
"""CAPSARII: grafici diagnostici completi, senza sincronizzazione implicita.
Esempio: python3 src/plot_acquisizioni_complete_v3.py --subject S20 --results results/S20 --cosmed data/S20/S20a.xlsx data/S20/S20b.xlsx --out plots/S20_v3
"""
import argparse, re
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.dates import DateFormatter

ANCHOR='2000-01-01 '
METRICS=[('VO2','VO₂ (mL/min)'),('VCO2','VCO₂ (mL/min)'),('VE','VE (L/min)')]

def clock(values):
    s=pd.Series(values).astype(str).str.extract(r'(\d{1,2}:\d{2}:\d{2}(?:\.\d+)?)')[0]
    return pd.to_datetime(ANCHOR+s.fillna(''),errors='coerce')
def col(df,name):
    for c in df.columns:
        if re.sub(r'[^a-z0-9]','',str(c).lower())==re.sub(r'[^a-z0-9]','',name.lower()):return c
    return None
def read_csv(p):return pd.read_csv(p) if p.exists() else pd.DataFrame()
def read_cosmed(p):
    raw=pd.read_excel(p,sheet_name='Data',header=None,nrows=100)
    header=None
    for i in range(len(raw)):
        vals=[str(v).strip() for v in raw.iloc[i] if pd.notna(v)]
        if 't' in vals and 'VO2' in vals and 'VE' in vals:header=i;break
    if header is None:raise ValueError(f'{p}: intestazione dati non trovata')
    test_time=None
    for i in range(min(header+3,len(raw))):
        for j in range(raw.shape[1]-1):
            if str(raw.iat[i,j]).strip().lower()=='test time':
                m=re.search(r'\d{1,2}:\d{2}:\d{2}',str(raw.iat[i,j+1]))
                if m:test_time=m.group()
    df=pd.read_excel(p,sheet_name='Data',header=header)
    seconds=pd.to_timedelta(df['t'].astype(str),errors='coerce').dt.total_seconds()
    df=df.loc[seconds.notna()].reset_index(drop=True)
    seconds=seconds.loc[seconds.notna()].reset_index(drop=True)
    if not test_time:raise ValueError(f'{p}: Test Time assente; non costruisco orari fittizi')
    x=pd.Timestamp(ANCHOR+test_time)+pd.to_timedelta(seconds,unit='s')
    return {'path':p,'df':df,'x':pd.Series(x).reset_index(drop=True),'seconds':seconds,'test_time':test_time,'header':header}
def gaps(x,threshold=15):
    d=x.diff().dt.total_seconds()
    return [(x.iloc[i-1],x.iloc[i],float(d.iloc[i])) for i in range(1,len(x)) if pd.notna(d.iloc[i]) and d.iloc[i]>threshold]
def plot_broken(ax,x,y,threshold=15,**kwargs):
    x=pd.Series(x).reset_index(drop=True)
    y=pd.to_numeric(pd.Series(y).reset_index(drop=True),errors='coerce')
    d=x.diff().dt.total_seconds()
    cuts=np.where((d>threshold)|(d<0))[0]
    starts=np.r_[0,cuts];ends=np.r_[cuts,len(x)]
    for k,(a,b) in enumerate(zip(starts,ends)):
        ax.plot(x.iloc[a:b],y.iloc[a:b],label=kwargs.get('label') if k==0 else None,**{q:v for q,v in kwargs.items() if q!='label'})
def decorate(ax):ax.grid(alpha=.2);ax.tick_params(labelsize=8)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--subject',required=True);ap.add_argument('--results',type=Path,required=True)
    ap.add_argument('--cosmed',nargs='+',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--gap-seconds',type=float,default=15)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    hr=read_csv(args.results/'hr_br_grezzi_5s.csv');acc=read_csv(args.results/'accelerazione_1s.csv')
    if hr.empty and acc.empty:raise SystemExit('Mancano HR/BR e accelerazione in results')
    for d in [hr,acc]:
        if not d.empty:d['_x']=clock(d['timestamp'])
    series=[read_cosmed(p) for p in args.cosmed]
    temporal=read_csv(args.results/'cosmed_temporale.csv')
    notes=[f'SOGGETTO {args.subject}', 'Orari COSMED ricostruiti come Test Time + t; non equivalgono a sincronizzazione validata.', 'Nessun offset applicato. Nessuna interpolazione delle lacune.', 'Lacune elencate come distanza tra due campioni consecutivi (non durata esatta dei campioni persi).','']
    for s in series:
        x=s['x'];p=s['path'];df=s['df'];g=gaps(x,args.gap_seconds)
        notes += [f'{p.name}: Test Time={s["test_time"]}; campioni={len(df)}; primo={x.iloc[0].time()}; ultimo={x.iloc[-1].time()}; fase finale={str(df["Phase"].dropna().iloc[-1]) if "Phase" in df and df["Phase"].notna().any() else "non disponibile"}']
        for a,b,v in g:notes.append(f'  LACUNA INTERNA: {a.time()} -> {b.time()} = {v:.0f} s')
        if not temporal.empty and {'file','timestamp'}.issubset(temporal.columns):
            t=temporal[temporal['file'].astype(str).str.lower()==p.name.lower()].reset_index(drop=True)
            if len(t)==len(x):
                delta=(x-clock(t['timestamp'])).dt.total_seconds().abs()
                notes.append(f'  Confronto con cosmed_temporale.csv: scarto massimo {delta.max():.1f} s')
            else:notes.append(f'  Confronto CSV non eseguibile: {len(t)} righe CSV vs {len(x)} righe Excel')
    for a,b in zip(series,series[1:]):
        sec=(b['x'].iloc[0]-a['x'].iloc[-1]).total_seconds()
        notes.append(f'GAP TRA FILE {a["path"].name} -> {b["path"].name}: {sec:.0f} s')
    notes.append('ATTENZIONE: etichette di fase non ricostruite da accelerazione; sono riportate solo quelle disponibili in COSMED.')
    if args.subject.upper()=='S51':notes.append('S51: orari Equivital e COSMED discordanti; la vista a tempo relativo NON dimostra allineamento.')
    figs=[]
    fig,axs=plt.subplots(4,1,figsize=(15,10),sharex=True,constrained_layout=True)
    fig.suptitle(f'{args.subject} | Equivital e copertura COSMED — orari non riallineati',fontsize=15)
    if not hr.empty:
        for ax,c,label in [(axs[0],'hr','HR (bpm)'),(axs[1],'br','BR (rpm)')]:
            y=pd.to_numeric(hr[c],errors='coerce').mask(lambda v:v<=0)
            plot_broken(ax,hr['_x'],y,15,color='#246a9b',linewidth=.75)
            ax.set_ylabel(label)
    if not acc.empty:
        plot_broken(axs[2],acc['_x'],acc['acc_mean'],3,color='#288875',linewidth=.6)
        axs[2].set_ylabel('Accelerazione\n(unità originali)')
    for i,s in enumerate(series):
        x=s['x'];axs[3].plot([x.min(),x.max()],[i,i],linewidth=9,solid_capstyle='butt',label=s['path'].name)
    axs[3].set_yticks(range(len(series)),[s['path'].name for s in series]);axs[3].set_ylabel('COSMED')
    for ax in axs:decorate(ax)
    axs[-1].xaxis.set_major_formatter(DateFormatter('%H:%M'))
    axs[-1].set_xlabel('Ora riportata / ricostruita (nessun offset applicato)')
    figs.append(('01_panoramica',fig))
    fig,axs=plt.subplots(3,1,figsize=(15,10),sharex=True,constrained_layout=True)
    fig.suptitle(f'{args.subject} | COSMED — segnali originali e lacune',fontsize=15)
    colors=plt.rcParams['axes.prop_cycle'].by_key()['color']
    for i,s in enumerate(series):
        x=s['x'];df=s['df'];color=colors[i%len(colors)]
        for ax,(metric,label) in zip(axs,METRICS):
            c=col(df,metric)
            if c:plot_broken(ax,x,df[c],args.gap_seconds,color=color,linewidth=.8,label=s['path'].name)
            ax.set_ylabel(label)
    all_gaps=[]
    for s in series:all_gaps += gaps(s['x'],args.gap_seconds)
    for a,b in zip(series,series[1:]):
        if b['x'].iloc[0]>a['x'].iloc[-1]:all_gaps.append((a['x'].iloc[-1],b['x'].iloc[0],(b['x'].iloc[0]-a['x'].iloc[-1]).total_seconds()))
    for j,(start,end,duration) in enumerate(sorted(all_gaps,key=lambda t:t[0])):
        for ax in axs:ax.axvspan(start,end,color='#d59a38',alpha=.15,zorder=0)
        axs[0].annotate(f'{duration:.0f} s',xy=(start+(end-start)/2,1),xycoords=('data','axes fraction'),xytext=(0,-3-(j%2)*15),textcoords='offset points',ha='center',va='top',fontsize=8,color='#8c5516')
    for ax in axs:
        decorate(ax)
        if ax.lines:ax.legend(loc='upper right',fontsize=8)
    axs[-1].xaxis.set_major_formatter(DateFormatter('%H:%M'))
    axs[-1].set_xlabel('Orario COSMED ricostruito da Test Time + t (da verificare)')
    figs.append(('02_cosmed_lacune',fig))
    # Phase annotations: source labels only, no inferred phases.
    fig,ax=plt.subplots(figsize=(15,4),constrained_layout=True)
    fig.suptitle(f'{args.subject} | Fasi riportate nei file COSMED (non inferite)',fontsize=14)
    for i,s in enumerate(series):
        df=s['df'];x=s['x'];c=col(df,'Phase')
        if not c:continue
        phases=df[c].fillna('NON ETICHETTATA').astype(str).str.strip()
        boundaries=np.r_[0,np.where(phases.ne(phases.shift()).to_numpy())[0][1:],len(df)]
        for a,b in zip(boundaries[:-1],boundaries[1:]):
            if b-a==0:continue
            ax.plot([x.iloc[a],x.iloc[b-1]],[i,i],linewidth=10,solid_capstyle='butt')
            if b-a>2:ax.text(x.iloc[a]+(x.iloc[b-1]-x.iloc[a])/2,i+.14,phases.iloc[a],ha='center',fontsize=8)
    ax.set_yticks(range(len(series)),[s['path'].name for s in series]);ax.grid(alpha=.2);ax.xaxis.set_major_formatter(DateFormatter('%H:%M'))
    ax.set_xlabel('Orario COSMED ricostruito');figs.append(('03_fasi',fig))
    if args.subject.upper()=='S51':
        fig,axs=plt.subplots(3,1,figsize=(15,9),sharex=True,constrained_layout=True)
        fig.suptitle('S51 | Confronto esplorativo a tempo trascorso — NON sincronizzato',fontsize=14)
        if not hr.empty:
            hx=(hr['_x']-hr['_x'].dropna().iloc[0]).dt.total_seconds()/60
            for ax,c,label in [(axs[0],'hr','Equivital HR (bpm)'),(axs[1],'br','Equivital BR (rpm)')]:
                ax.plot(hx,pd.to_numeric(hr[c],errors='coerce').mask(lambda v:v<=0),linewidth=.7,label=label)
                ax.legend(fontsize=8)
        for s in series:
            mins=(s['seconds']-s['seconds'].iloc[0])/60
            for metric,label in [('VO2','COSMED VO₂ (mL/min)'),('VE','COSMED VE (L/min)')]:
                c=col(s['df'],metric)
                if c:axs[2].plot(mins,pd.to_numeric(s['df'][c],errors='coerce'),linewidth=.7,label=label)
        axs[2].legend(fontsize=8)
        for ax in axs:decorate(ax)
        axs[-1].set_xlabel('Minuti dall’inizio di ciascuna registrazione (inizi NON necessariamente coincidenti)')
        figs.append(('04_tempo_relativo_non_sincronizzato',fig))
    pdf=args.out/f'{args.subject}_acquisizioni_complete_v3.pdf'
    with PdfPages(pdf) as out:
        for name,fig in figs:
            fig.savefig(args.out/f'{args.subject}_{name}.png',dpi=170)
            out.savefig(fig);plt.close(fig)
    report=args.out/f'{args.subject}_diagnostica_v3.txt';report.write_text('\n'.join(notes)+'\n',encoding='utf-8')
    print(f'PDF: {pdf}\nREPORT: {report}')
    print('\n'.join(notes))
if __name__=='__main__':main()
