#!/usr/bin/env python3
"""CAPSARII: audit QC v2 per tutti i soggetti, senza modificare dati o approvare finestre.

Dalla root progetto:
  python3 src/audit_quality_control.py
  python3 src/audit_quality_control.py --results results --out results/qc_audit

Richiede pandas e numpy. Legge results/SXX/quality_control/{qc_summary.csv,
qc_finestre_3min.csv,equivital_hr_br_qc.csv (opzionale)}.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap

def make_matrices(d,out,threshold,acc_threshold):
    if d.empty: return
    folder=out/'matrici';folder.mkdir(exist_ok=True)
    signals=['hr','br','acc','vo2','vco2','ve']
    cols={s:f'{s}_valid_coverage_pct_approx' for s in signals}
    cols['acc']='acc_1s_coverage_pct'
    def heat(table,name,title,limit):
        fig,ax=plt.subplots(figsize=(max(8,len(table.columns)*.85),max(4,len(table)*.42+2)))
        cmap=ListedColormap(['#bd5252','#27845f']);cmap.set_bad('#dddddd')
        norm=BoundaryNorm([-0.01,limit,101],cmap.N) if limit>0 else None
        arr=table.to_numpy(dtype=float)
        ax.imshow(arr,cmap=cmap,norm=norm,aspect='auto',vmin=None if norm else 0,vmax=None if norm else 100)
        ax.set_xticks(range(len(table.columns)),labels=table.columns)
        ax.set_yticks(range(len(table)),labels=table.index)
        for i in range(len(table)):
            for j in range(len(table.columns)):
                v=arr[i,j];ax.text(j,i,f'{v:.1f}' if np.isfinite(v) else 'ND',ha='center',va='center',fontsize=8,color='white' if np.isfinite(v) else 'black')
        ax.set_title(title);fig.tight_layout();fig.savefig(folder/name,dpi=150);plt.close(fig)
    for s,c in cols.items():
        table=d.pivot(index='subject',columns='window',values=c)
        heat(table,f'copertura_{s.upper()}.png',f'{s.upper()} | copertura {"temporale" if s=="acc" else "valida stimata"} (%)' + ("\nNon equivale a continuita temporale" if s in ("vo2","vco2","ve") else ""),acc_threshold if s=='acc' else threshold)
    # Media descrittiva pesata per durata; ND esclusi, non trasformati in zero.
    agg={}
    for subject,g in d.groupby('subject'):
        agg[subject]={s.upper():np.average(g.loc[g[c].notna(),c],weights=g.loc[g[c].notna(),'duration_s']) if g[c].notna().any() else np.nan for s,c in cols.items()}
    table=pd.DataFrame.from_dict(agg,orient='index');table.to_csv(folder/'copertura_soggetti.csv')
    # Soglie potenzialmente diverse: figura per soggetto neutra, valori numerici.
    fig,ax=plt.subplots(figsize=(9,max(4,len(table)*.42+2)))
    im=ax.imshow(table.to_numpy(),vmin=0,vmax=100,cmap='viridis',aspect='auto')
    ax.set_xticks(range(len(table.columns)),labels=table.columns);ax.set_yticks(range(len(table)),labels=table.index)
    for i,row in enumerate(table.to_numpy()):
        for j,v in enumerate(row):ax.text(j,i,f'{v:.1f}' if np.isfinite(v) else 'ND',ha='center',va='center',color='white' if not np.isfinite(v) or v<55 else 'black',fontsize=8)
    fig.colorbar(im,ax=ax,label='%');ax.set_title('Copertura media per soggetto (ACC: temporale)');fig.tight_layout();fig.savefig(folder/'copertura_soggetti.png',dpi=150);plt.close(fig)
    reason_cols=[c for c in d if '_n_reason_' in c and c.startswith(('hr_','br_'))]
    if reason_cols:
        d[['subject','window','start','end']+reason_cols].to_csv(out/'audit_motivazioni_finestre.csv',index=False)
        r=d.groupby('subject')[reason_cols].sum();r=r.loc[:,r.sum()>0]
        if not r.empty:
            fig,ax=plt.subplots(figsize=(max(9,len(r.columns)*1.2),max(5,len(r)*.42+2)))
            im=ax.imshow(r.to_numpy(),aspect='auto',cmap='Oranges');ax.set_yticks(range(len(r)),labels=r.index);ax.set_xticks(range(len(r.columns)),labels=[c.replace('_n_reason_',' ') for c in r],rotation=45,ha='right')
            for i,row in enumerate(r.to_numpy()):
                for j,v in enumerate(row):ax.text(j,i,str(int(v)),ha='center',va='center',fontsize=8)
            fig.colorbar(im,ax=ax);ax.set_title('Motivazioni HR/BR nelle finestre (flag sovrapponibili)');fig.tight_layout();fig.savefig(folder/'motivazioni_HR_BR.png',dpi=150);plt.close(fig)
    q=d.groupby('subject')[[f'hr_n_{s}' for s in ('valid','suspect','invalid')]].sum()
    fig,ax=plt.subplots(figsize=(9,8));q.plot.barh(stacked=True,ax=ax,color=['#27845f','#dda64e','#bd5252']);ax.set_xlabel('Record HR nelle finestre');fig.tight_layout();fig.savefig(folder/'qualita_HR.png',dpi=150);plt.close(fig)


SIGNALS = ('hr', 'br', 'vo2', 'vco2', 've')

def num(x):
    return pd.to_numeric(x, errors='coerce')

def pct(x):
    v = num(x)
    return float(v) if pd.notna(v) else np.nan

def signal_status(row, signal, threshold, minimum):
    """Screening esplorativo: copertura stimata dei soli campioni VALID."""
    n = pct(row.get(f'{signal}_n_available', row.get(f'{signal}_n_observed', np.nan)))
    valid = pct(row.get(f'{signal}_valid_coverage_pct_approx', np.nan))
    if pd.isna(n) or n == 0:
        return 'NO_DATA'
    if n < minimum or pd.isna(valid):
        return 'REVIEW_INSUFFICIENT_EVIDENCE'
    if valid >= threshold:
        return 'CANDIDATE'
    return 'REVIEW_LOW_VALID_COVERAGE'

def reasons_audit(frame, subject):
    """Conta flag non esclusivi, e loro frequenza su tutti i record osservati."""
    output=[]
    if frame is None or frame.empty:
        return output
    for sig in ('hr','br'):
        status_col=f'{sig}_qc'; reason_col=f'{sig}_qc_reason'
        if status_col not in frame: continue
        n=len(frame)
        counts=frame[status_col].astype(str).value_counts()
        output.extend(dict(subject=subject,signal=sig,metric='status_'+state,
                           count=int(counts.get(state,0)),denominator=n,
                           pct_observed=round(100*counts.get(state,0)/n,2))
                      for state in ('VALID','SUSPECT','INVALID'))
        if reason_col in frame:
            r=frame[reason_col].fillna('').astype(str)
            tokens=sorted({token for cell in r for token in cell.split(';') if token})
            for token in tokens:
                count=int(r.map(lambda cell: token in cell.split(';')).sum())
                output.append(dict(subject=subject,signal=sig,metric='reason_'+token,
                                   count=count,denominator=n,pct_observed=round(100*count/n,2)))
        if f'{sig}_confidence' in frame:
            vals=num(frame[f'{sig}_confidence'])
            output.append(dict(subject=subject,signal=sig,metric='confidence_median',
                               count=round(float(vals.median()),3) if vals.notna().any() else np.nan,
                               denominator=int(vals.notna().sum()),pct_observed=np.nan))
    return output

def run(results, out, threshold, minimum, acc_threshold, include_reasons=False):
    out.mkdir(parents=True,exist_ok=True)
    subjects=sorted((p for p in results.glob('S[0-9]*') if p.is_dir()),key=lambda p:int(p.name[1:]) if p.name[1:].isdigit() else 99999)
    windows=[]; summaries=[]; reason_rows=[]; warnings=[]; subject_rows=[]
    for folder in subjects:
        subject=folder.name; qc=folder/'quality_control'
        sf=qc/'qc_summary.csv'; wf=qc/'qc_finestre_3min.csv'; hf=qc/'equivital_hr_br_qc.csv'
        if not sf.exists() and not wf.exists():continue
        if sf.exists():
            try:
                s=pd.read_csv(sf);s.insert(0,'subject',subject);summaries.append(s)
            except Exception as e:warnings.append(f'{subject}: impossibile leggere qc_summary: {e}')
        if include_reasons and hf.exists():
            try:reason_rows.extend(reasons_audit(pd.read_csv(hf),subject))
            except Exception as e:warnings.append(f'{subject}: impossibile leggere dettagli HR/BR: {e}')
        elif include_reasons:
            warnings.append(f'{subject}: audit motivazioni non disponibile (equivital_hr_br_qc.csv assente)')
        if not wf.exists():
            subject_rows.append(dict(subject=subject,n_windows=0,n_exploratory=0,n_hr_candidate=0,n_br_candidate=0,n_hr_br_acc_candidate=0,n_br_acc_only_candidate=0,n_temporally_review=0))
            warnings.append(f'{subject}: qc_finestre_3min.csv assente')
            continue
        try: d=pd.read_csv(wf)
        except Exception as e:
            warnings.append(f'{subject}: impossibile leggere finestre: {e}');continue
        # Controllo di integrità: nessuna finestra alternativa ammessa.
        cols=['window','start','end','duration_s']
        original=pd.read_csv(folder/'finestre_3min.csv')[cols].copy()
        current=d[cols].copy()
        for col in ('start','end'):
            original[col]=pd.to_timedelta(original[col]);current[col]=pd.to_timedelta(current[col])
        if original.window.duplicated().any() or current.window.duplicated().any():
            raise ValueError(f'{subject}: finestre duplicate')
        pd.testing.assert_frame_equal(original.sort_values('window').reset_index(drop=True),current.sort_values('window').reset_index(drop=True),check_dtype=False,check_exact=True)
        counts=dict(n_windows=0,n_exploratory=0,n_hr_candidate=0,n_br_candidate=0,n_hr_br_acc_candidate=0,n_br_acc_only_candidate=0,n_temporally_review=0)
        for _,r in d.iterrows():
            row=r.to_dict();src=str(row.get('window_source','unknown'))
            exploratory='EXPLORATORY' in src.upper()
            gap=str(row.get('cosmed_gap_overlap',False)).lower() in ('true','1','yes')
            hr=signal_status(row,'hr',threshold,minimum)
            br=signal_status(row,'br',threshold,minimum)
            acc_cov=pct(row.get('acc_1s_coverage_pct',np.nan))
            acc='CANDIDATE' if pd.notna(acc_cov) and acc_cov>=acc_threshold else ('NO_DATA' if pd.isna(acc_cov) or acc_cov==0 else 'REVIEW_LOW_COVERAGE')
            cos={sig:signal_status(row,sig,threshold,minimum) for sig in ('vo2','vco2','ve')}
            availability=str(row.get('cosmed_availability','')).strip().upper()
            if availability in ('PARZIALE','ASSENTE'):
                gap=True
                for sig in cos:
                    if cos[sig]!='NO_DATA':
                        cos[sig]='REVIEW_PARTIAL_ACQUISITION' if availability=='PARZIALE' else 'REVIEW_AVAILABILITY_CONFLICT'
                        if availability=='ASSENTE':
                            warnings.append(f'{subject} F{row.get("window")}: {sig} presente nel QC ma COSMED assente nella pipeline')
            # La presenza di una finestra pipeline non certifica l'offset o la Borg.
            temporal='EXPLORATORY_NOT_VALIDATED' if exploratory else 'PIPELINE_WINDOW_MATCHED'
            if gap:temporal+=';COSMED_GAP_OVERLAP'
            if hr=='CANDIDATE' and br=='CANDIDATE' and acc=='CANDIDATE':profile='HR_BR_ACC_CANDIDATE'
            elif br=='CANDIDATE' and acc=='CANDIDATE':profile='BR_ACC_ONLY_CANDIDATE'
            elif hr=='CANDIDATE' and acc=='CANDIDATE':profile='HR_ACC_ONLY_CANDIDATE'
            elif acc=='CANDIDATE':profile='ACC_ONLY_CANDIDATE'
            else:profile='REVIEW_OR_INSUFFICIENT'
            row.update(subject=subject,hr_screening=hr,br_screening=br,acc_screening=acc,
                       **{f'{sig}_screening':cos[sig] for sig in cos},
                       candidate_profile=profile,temporal_review=temporal,
                       final_dataset_eligibility='NOT_DETERMINED',
                       threshold_valid_coverage_pct=threshold,
                       threshold_acc_coverage_pct=acc_threshold,
                       min_observed_per_signal=minimum)
            windows.append(row)
            counts['n_windows']+=1
            counts['n_exploratory']+=int(exploratory)
            counts['n_hr_candidate']+=int(hr=='CANDIDATE')
            counts['n_br_candidate']+=int(br=='CANDIDATE')
            counts['n_hr_br_acc_candidate']+=int(profile=='HR_BR_ACC_CANDIDATE')
            counts['n_br_acc_only_candidate']+=int(profile=='BR_ACC_ONLY_CANDIDATE')
            counts['n_temporally_review']+=int(exploratory or gap)
        subject_rows.append(dict(subject=subject,**counts))
    if not subject_rows:raise SystemExit(f'Nessun risultato QC trovato in {results}')
    make_matrices(pd.DataFrame(windows),out,threshold,acc_threshold)
    sw=pd.DataFrame(subject_rows);sw.to_csv(out/'audit_soggetti.csv',index=False)
    pd.DataFrame(windows).to_csv(out/'audit_finestre.csv',index=False)
    if summaries:pd.concat(summaries,ignore_index=True).to_csv(out/'audit_segnali.csv',index=False)
    reasons_path=out/'audit_motivazioni_hr_br.csv'
    if reason_rows:pd.DataFrame(reason_rows).to_csv(reasons_path,index=False)
    elif reasons_path.exists(): reasons_path.unlink()
    (out/'audit_avvisi.txt').write_text('\n'.join(warnings)+'\n',encoding='utf-8')
    lines=['CAPSARII | AUDIT QC ESPLORATIVO',
           'NON certifica la sincronizzazione e NON approva finestre per Borg/ML.',
           'Le coperture valide sono stime derivate dal QC e dalla cadenza osservata.',
           'CANDIDATE significa soltanto che il segnale supera le soglie esplorative scelte.',
           'Le finestre esplorative NON hanno una fine esercizio validata.',
           'Finestre QC confrontate con quelle della pipeline; labeling Borg non valutato.',
           'Le lacune COSMED sono un vincolo per analisi COSMED, non automaticamente per Equivital.',
           'COSMED PARZIALE: revisione temporale anche se la copertura stimata supera la soglia; ASSENTE: NO_DATA salvo conflitti.',
           'Le ragioni QC possono sovrapporsi e non vanno sommate come categorie esclusive.',
           f'Soglie esplorative: valid coverage >= {threshold:g}%, acc >= {acc_threshold:g}%, minimo {minimum} campioni osservati.',
           '',f'Soggetti con QC: {len(sw)}',f'Finestre totali: {int(sw.n_windows.sum())}',
           f'Finestre esplorative: {int(sw.n_exploratory.sum())}',
           f'Candidati HR+BR+ACC (SOLO screening): {int(sw.n_hr_br_acc_candidate.sum())}',
           f'Candidati BR+ACC senza HR (SOLO screening): {int(sw.n_br_acc_only_candidate.sum())}',
           'Finestre approvate per Borg: 0 (non valutate da questo script)',
           f'Avvisi: {len(warnings)}',
           '', f'Audit motivazioni HR/BR richiesto: {include_reasons}.',
           'Per audit delle motivazioni usare --include-reasons solo dopo aver rigenerato i CSV QC dettagliati.',
           'Non modificare dati originali, non applicare offset e non interpretare CANDIDATE come approvazione.']
    (out/'audit_report.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines));print('\nOutput:',out)

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--results',type=Path,default=Path('results'))
    p.add_argument('--out',type=Path,default=Path('results/qc_audit'))
    p.add_argument('--valid-coverage-pct',type=float,default=80.,help='Soglia esplorativa, NON validata')
    p.add_argument('--acc-coverage-pct',type=float,default=80.,help='Soglia esplorativa, NON validata')
    p.add_argument('--min-observed',type=int,default=5)
    p.add_argument('--include-reasons',action='store_true',help='Legge i CSV HR/BR dettagliati; rigenerarli prima dell audit')
    a=p.parse_args()
    if not 0<=a.valid_coverage_pct<=100 or not 0<=a.acc_coverage_pct<=100 or a.min_observed<1:p.error('Soglie non valide')
    run(a.results,a.out,a.valid_coverage_pct,a.min_observed,a.acc_coverage_pct,a.include_reasons)
if __name__=='__main__':main()
