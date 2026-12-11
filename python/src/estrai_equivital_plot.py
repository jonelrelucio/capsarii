#!/usr/bin/env python3
"""Estrae serie diagnostiche Equivital in streaming, senza sincronizzare COSMED.
Uso: python3 src/estrai_equivital_plot.py --input 'data/S18/S18(1).csv' --out results/S18
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

COLUMNS = ['Time (HH:mm:ss.000)', 'HR (bpm)', 'BR (rpm)', 'HR Confidence',
           'Low HR Confidence', 'ECG Saturation', 'Lateral Acc',
           'Longitudinal Acc', 'Vertical Acc']

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--chunksize',type=int,default=100000)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    acc_stats={}
    hr_stats={}
    total=0
    for chunk in pd.read_csv(a.input,usecols=COLUMNS,chunksize=a.chunksize,low_memory=False):
        total+=len(chunk)
        ts=pd.to_timedelta(chunk['Time (HH:mm:ss.000)'].astype(str),errors='coerce').dt.total_seconds()
        acc=chunk[['Lateral Acc','Longitudinal Acc','Vertical Acc']].apply(pd.to_numeric,errors='coerce')
        valid=ts.notna() & acc.notna().all(axis=1)
        if valid.any():
            mag=np.sqrt((acc.loc[valid]**2).sum(axis=1))
            sec=np.floor(ts.loc[valid]).astype('int64')
            grouped=pd.DataFrame({'sec':sec.to_numpy(),'mag':mag.to_numpy()}).groupby('sec')['mag'].agg(['count','sum',lambda x: (x*x).sum()])
            for second,row in grouped.iterrows():
                n,s,ss=acc_stats.get(int(second),(0,0.,0.))
                acc_stats[int(second)]=(n+int(row['count']),s+float(row['sum']),ss+float(row['<lambda_0>']))
        # HR/BR: take actual recorded measurements, no forward-fill and no invented samples.
        hr=pd.to_numeric(chunk['HR (bpm)'],errors='coerce')
        br=pd.to_numeric(chunk['BR (rpm)'],errors='coerce')
        valid=ts.notna() & (hr.notna() | br.notna())
        if valid.any():
            sub=chunk.loc[valid].copy()
            sub['_seconds']=ts.loc[valid].to_numpy()
            sub['_hr']=hr.loc[valid].to_numpy()
            sub['_br']=br.loc[valid].to_numpy()
            sub['_bucket']=np.floor(sub['_seconds']/5).astype('int64')
            for bucket,grp in sub.groupby('_bucket',sort=False):
                for _,r in grp.iterrows():
                    t=float(r['_seconds'])
                    old=hr_stats.get(int(bucket))
                    if old is None or t>=old[0]:
                        hr_stats[int(bucket)]=(t,r['_hr'],r['_br'],r['HR Confidence'],r['Low HR Confidence'],r['ECG Saturation'])
        print(f'Letti {total:,} campioni',end='\r',flush=True)
    def clock(s):
        h=int(s//3600)%24; m=int(s%3600//60); sec=s%60
        return f'{h:02d}:{m:02d}:{sec:06.3f}'
    ar=[]
    for second,(n,s,ss) in sorted(acc_stats.items()):
        mean=s/n
        ar.append((clock(second),n,mean,np.sqrt(max(0,ss/n-mean*mean))))
    pd.DataFrame(ar,columns=['timestamp','n_acc','acc_mean','acc_std']).to_csv(a.out/'accelerazione_1s.csv',index=False)
    rows=[]
    for _,(t,hr,br,conf,low,sat) in sorted(hr_stats.items()):
        rows.append((clock(t),hr if pd.notna(hr) and hr>0 else np.nan,br if pd.notna(br) and br>0 else np.nan,conf,low,sat))
    pd.DataFrame(rows,columns=['timestamp','hr','br','hr_confidence','low_hr_confidence','ecg_saturation']).to_csv(a.out/'hr_br_grezzi_5s.csv',index=False)
    print(f'\nCompletato: {len(ar)} secondi accelerazione, {len(rows)} finestre HR/BR. Output: {a.out}')
    print('Nota: accelerazione = norma dei tre assi; controllare unità e convenzioni rispetto alla pipeline.')
if __name__=='__main__': main()
