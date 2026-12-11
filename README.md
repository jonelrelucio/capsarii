# CAPSARII — Pipeline Python, documenti e risultati

Obiettivo: preparare i segnali Equivital e COSMED per lo studio della fatica percepita (Borg CR10). 

## 0. Struttura 

```text
CAPSARII/
├──documenti/
│   ├── doc.md
│   ├── presentazione1.12.pdf
│   ├── soggetti problematici.pdf
│   ├── soggetti_anomali.numbers 
├──materiale/
│   ├── dati/
│   ├── descrizione dataset.pdf
│   ├── participants.xlsx
├──python/
│   ├── config/
│   │   ├── eventi.csv
│   │   └── partecipanti.csv
│   ├── src/
│   │   ├── pipeline.py
│   │   ├── sync_diagnostics_v6.py
│   │   ├── quality_control_v3.py
│   │   ├── audit_quality_control.py
│   │   ├── plot_acquisizioni_complete_v3.py
│   │   ├── estrai_equivital_plot.py
│   ├── results/
│   │   ├── Sxx/quality_control/
│   │   └── qc_audit/matrici/
│   ├── diagnostics/
│   │   ├── S17/
│   │   ├── S18/ricostruzione/
│   │   ├── S20/
│   │   ├── S50/
│   │   └── S51/{ricerca_offset,verifica_offset_26610}/
│   └── test_anomalie/
│   │   ├── S51/quality_control/
│   │   └── qc_audit/matrici/
│   └── data/
```

## 1. Documenti e  Materiale

La cartella **Materiale** contiene i dati originali messi a disposizione dai prof. In particolare:
- **descrizione dataset**: è un file pdf in cui sono spiegati i protocolli sperimentali e i segnali raccolti dai sensori
- **participants.xlsx**: è una tabella con i dettagli dei soggetti e la registrazione delle anomalie di protocollo o acquisizione
- **dati**: è la cartella originale con i dati dei sensori. i dati utili alla pipeline sono stati spostati e organizzati nella cartella `python/`

La cartella **Documenti** contiene i file prodotti da noi che spiegano il lavoro fatto:
- **doc.md**: descrizione dettagliata di tutto il lavoro
- **soggetti_anomali.numbers**: è una tabella con i dettagli dei soggetti anomali e la spiegazione di come sono stati trattati (se il formato non va bene scrivimi)
- **presentazione1.12**: pdf che spiega l'analisi di qualità e del ECG
- **soggetti problematici**: pdf che spiega nel dettaglio il file numbers 

## 2. Configurazione

- `config/partecipanti.csv`: configurazione per soggetto, percorsi delle acquisizioni, note e parametri individuali di allineamento.
- `config/eventi.csv`: eventi temporali del protocollo; verificare la corrispondenza con le annotazioni originali.

## 3. Script Python

| Script | Funzione |
|---|---|
| `src/pipeline.py` | Importa Equivital e COSMED, ricostruisce gli orari, aggrega accelerazione a 1 s e HR/BR a 5 s, individua le transizioni e costruisce finestre da 3 minuti. Non applica automaticamente offset stimati. |
| `src/sync_diagnostics_v6.py` | Diagnostica temporale su orari senza data; ricerca offset, confronto tra segnali, sensibilità delle finestre e ricostruzione delle fasi nei casi anomali. Una correlazione non certifica la sincronizzazione. |
| `src/quality_control_v3.py` | Classifica campioni HR/BR e COSMED, valuta disponibilità ACC e calcola indicatori sulle finestre già create dalla pipeline. Non interpola né elimina dati. |
| `src/audit_quality_control.py` | Aggrega i QC individuali, confronta finestre QC e pipeline, produce tabelle e matrici di copertura e candidabilità esplorativa. |
| `src/plot_acquisizioni_complete_v3.py` | Produce grafici e PDF diagnostici delle acquisizioni complete, fasi, lacune e confronti in tempo relativo, senza sincronizzazione implicita. |
| `src/estrai_equivital_plot.py` | Legge Equivital in streaming ed estrae accelerazione e HR/BR per la diagnostica anche quando COSMED non è allineabile. |


## 4. Risultati individuali: `results/Sxx/`

| File | Significato |
|---|---|
| `accelerazione_1s.csv` | Serie accelerometrica aggregata a un secondo, utile per identificare variazioni di attività. |
| `hr_br_grezzi_5s.csv` | Serie HR e BR Equivital a cadenza nominale di cinque secondi, prima della selezione QC. |
| `cosmed_temporale.csv` | Dati COSMED con riferimento temporale ricostruito. |
| `transizioni_fasi.csv` | Transizioni del protocollo, ad esempio warmup, exercise e recovery. |
| `finestre_3min.csv` | Intervalli temporali candidati per le analisi successive; non costituiscono labeling Borg validato. |
| `diagnostica_accelerometro.png` | Grafico dell'attività accelerometrica e dei riferimenti temporali disponibili. |
| `report.txt` | Resoconto dell'elaborazione individuale, tempi, decisioni e avvisi. |
| `copertura_equivital.csv` | Controllo della disponibilità temporale Equivital. |
| `eventi_allineati.csv` | Eventi riportati nel riferimento temporale adottato. |
| `segmenti_cosmed.csv` | Segmenti di acquisizione COSMED e informazioni sulle discontinuità. |
| `stima_offset.txt` | Risultato diagnostico relativo all'offset. |
| `stima_transizioni.csv` | Stime delle transizioni, da interpretare come diagnostica. |

Non tutti i soggetti possiedono tutti gli output: dipende dal caso e dalle opzioni utilizzate.

## 5. Quality control individuale

In `results/Sxx/quality_control/`:

| File | Significato |
|---|---|
| `qc_summary.csv` | Riepilogo dei campioni osservati, validi, sospetti e invalidi per segnale. |
| `qc_finestre_3min.csv` | Indicatori QC e coperture per ciascuna finestra della pipeline. |
| `qc_hr_br_da_verificare.csv` | Campioni HR/BR con criticità da esaminare. |
| `qc_report.txt` | Criteri, avvisi e risultati QC del soggetto. |

Output opzionali previsti dal codice: `equivital_hr_br_qc.csv` (classificazione dettagliata HR/BR), `equivital_acc_1s_qc.csv` (ACC), `cosmed_qc.csv` (campioni COSMED), `cosmed_segments_qc.csv` (segmenti e lacune COSMED), `qc_diagnostics.png` (grafico QC).

HR: mancante o non positivo = INVALID; positivo fuori 60–220 bpm, Low HR Confidence o ECG Saturation = SUSPECT; altrimenti VALID. BR: mancante o non positivo = INVALID; superiore a 50 rpm o Low BR Confidence = SUSPECT; altrimenti VALID. Le soglie sui salti sono opzionali. COSMED: valori mancanti/non positivi invalidi, picchi isolati sospetti secondo euristica. ACC: disponibilità di assi finiti, non validazione della saturazione. Le coperture attese sono stimate dalla cadenza osservata.

## 6. Audit aggregato: `results/qc_audit/`

| File | Significato |
|---|---|
| `audit_soggetti.csv` | Riepilogo per soggetto. |
| `audit_finestre.csv` | Esito esplorativo per finestra. |
| `audit_segnali.csv` | Indicatori aggregati per segnale. |
| `audit_motivazioni_finestre.csv` | Motivazioni delle criticità per finestra. |
| `audit_report.txt` | Risultati complessivi, soglie e limitazioni. |
| `audit_avvisi.txt` | Avvisi di coerenza e disponibilità. |

`audit_motivazioni_hr_br.csv` è previsto con `--include-reasons` ma non presente nello snapshot principale.

### `matrici/`

- `copertura_HR.png`, `copertura_BR.png`, `copertura_ACC.png`: coperture per soggetto e finestra dei segnali Equivital.
- `copertura_VO2.png`, `copertura_VCO2.png`, `copertura_VE.png`: coperture delle variabili COSMED.
- `copertura_soggetti.csv` e `copertura_soggetti.png`: riepilogo delle coperture per soggetto.
- `motivazioni_HR_BR.png`: frequenza delle motivazioni QC, non mutuamente esclusive.
- `qualita_HR.png`: distribuzione delle classificazioni di qualità HR.

Il report principale incluso nello ZIP indica 24 soggetti, 237 finestre, 110 candidati HR+BR+ACC e 107 candidati BR+ACC senza HR. Nessuna finestra approvata per Borg: l'audit non valuta tale approvazione. Soglie esplorative: copertura valida e ACC almeno 80%, almeno cinque osservazioni. I grafici possono appartenere a elaborazioni precedenti: non assumere automaticamente che rappresentino tutti i 24 soggetti del report aggiornato.

## 7. Diagnostica dei casi anomali: `diagnostics/`

Cartelle individuali S17, S18, S20, S50 e S51. I file con prefisso del soggetto hanno i seguenti significati:

- `*_panoramica.png`: visione complessiva delle acquisizioni.
- `*_fasi.png`: andamento e fasi del protocollo.
- `*_cosmed_lacune.png`: interruzioni COSMED.
- `*_tempo_relativo_non_sincronizzato.png`: confronto rispetto al tempo relativo, non prova di allineamento.
- `*_acquisizioni_complete_v3.pdf`: raccolta dei grafici diagnostici.
- `*_diagnostica_v3.txt`: resoconto della diagnostica.

### Ricerca offset e verifica (S51)

- `stima_offset.csv`: stima diagnostica dello scarto temporale.
- `correlazione_congiunta.csv`: punteggi di confronto per offset ipotetici.
- `correlazione_offset.png`: andamento dei punteggi in funzione dell'offset.
- `confronto_segnali_allineati.png`: confronto dopo lo spostamento temporale ipotizzato.
- `fasi_cosmed_originali.csv`: riferimenti originali delle fasi COSMED.
- `report_offset.txt`: resoconto e limitazioni della ricerca.

`verifica_offset_26610/` è una verifica specifica, non una certificazione dell'offset.

### Ricostruzione (S18)

- `ricostruzione_fasi.csv`: proposta di ricostruzione temporale delle fasi.
- `ricostruzione_fasi.png`: rappresentazione grafica della proposta.
- `validazione_fasi.csv`: controlli diagnostici sulla ricostruzione, non approvazione clinica.
- `report_ricostruzione.txt`: motivazioni e limiti della procedura.
- `stima_offset.csv`, `correlazione_offset.png`, `confronto_segnali_allineati.png`: diagnostica dell'allineamento ipotizzato.

## 8. `test_anomalie/`

Ambiente separato di prova per S51, con gli stessi tipi di output della pipeline e del QC, e un audit autonomo. Il report incluso contiene un soggetto, dieci finestre e quattro candidati HR+BR+ACC. Non sommare questi risultati a quelli di `results/`: si tratta di una prova separata.

## 9. Analisi ECG successive

## Script

| Script | Funzione e dipendenze |
|---|---|
| `pipeline.py` | Importa Equivital/COSMED, ricostruisce i tempi e prepara le finestre. Espone anche `discover_files`, `equivital_rows`, `secs`, utilizzate dalla morphology. |
| `inspect_signals.py` | Ispeziona segnali grezzi, frequenze osservate, gap, estremi e flag; produce `inspection/`. |
| `ecg_quality.py` | Parte II: legge ECG e finestre originali, valuta separatamente i lead in segmenti nominali di 10 s; produce `ecg_quality/`. |
| `ecg_spectral_analysis.py` | Parte III: riutilizza segmenti quality, calcola FFT, PSD e potenze in banda; produce `ecg_spectral/`. |
| `run_batch.py` | Esegue in sequenza inspection, quality e spectral. |
| `cohort_summary.py` | Aggrega quality e spectral, controlla ID, chiavi e durate; segnala cartelle incomplete; produce `cohort/`. |
| `ecg_diagnostics.py` | Parte IV: unisce quality e spectral, calcola Low/Mid e candidati 50 Hz, seleziona esempi; produce diagnostica per soggetto e coorte. |
| `ecg_morphology_review.py` | Legge diagnostica, quality, finestre e dati originali; deduplica intervalli, recupera entrambi i lead e genera schede morfologiche. |

Solo il sorgente morphology è stato ispezionato direttamente; gli altri sono descritti tramite documentazione e output. Non sono disponibili tutti gli script della pipeline, sincronizzazione, audit e filtraggio.

## `results/Sxx/` — Preparazione e QC

File documentati nelle fasi precedenti, non inclusi negli ZIP ECG esaminati:

| File | Significato |
|---|---|
| `accelerazione_1s.csv` | Accelerazione aggregata a un secondo |
| `hr_br_grezzi_5s.csv` | HR e BR del dispositivo, cadenza nominale 5 s |
| `transizioni_fasi.csv` | Transizioni del protocollo |
| `finestre_3min.csv` | Intervalli temporali riutilizzati senza modificarli dagli script ECG |
| `quality_control/` | Controlli preliminari dei segnali |
| `qc_summary.csv` | Riepilogo QC del soggetto |
| `qc_finestre_3min.csv` | Indicatori QC per finestra |

HR INVALID se mancante/non numerica o non positiva; SUSPECT se positiva ma fuori 60–220 bpm, Low HR Confidence o ECG Saturation. BR INVALID se mancante/non numerica o non positiva; SUSPECT se >50 atti/min o Low BR Confidence. Altrimenti VALID. L'80% è una soglia esplorativa di copertura valida per finestra, non di confidence.

## `inspection/` — Ispezione preliminare

| File | Significato |
|---|---|
| `signal_summary.csv` | Per segnale e ambito: presenza colonna, campioni finiti, durata, frequenza nominale/osservata, intervallo mediano, duplicati, inversioni, gap, percentili, estremi e ripetizioni |
| `flag_summary.csv` | Presenza colonne flag e conteggio attivazioni |
| `report.txt` | Sorgente, righe lette, estremi temporali, duplicati, inversioni e limiti |
| `before_exercise.png` | Segnali prima dell'esercizio |
| `exercise_start.png` | Inizio esercizio |
| `exercise_middle.png` | Parte centrale |
| `exercise_end.png` | Fine esercizio |
| `after_exercise.png` | Dopo esercizio |

Nessun filtraggio; gap esplorativo superiore a tre periodi nominali. Estremi e ripetizioni non provano da soli la saturazione.

## `ecg_quality/` — Parte II

FS 256 Hz, segmenti nominali di 10 s (2560 campioni per lead). Parametri esplorativi: copertura minima 95%, rail empirici −5,63 e +5,62, soglia rail 1%, durata costante 0,25 s, gap massimo 0,05 s.

| File | Significato |
|---|---|
| `segment_quality.csv` | Una riga per intervallo: ID, finestra, segmento, tempi, durata, sync; per ogni lead campioni osservati/attesi, copertura, gap massimo, rail, clipping, flatline, sequenza costante più lunga, std, RMS, picco-picco, ampiezza robusta, esito e motivazioni |
| `window_quality.csv` | Una riga per finestra: durate entrambi PASS, solo ECG1, solo ECG2, nessuno; copertura candidata e metriche dei lead |
| `report.txt` | Sorgente, finestre, parametri e limiti |
| `plots/quality_map.png` | Mappa temporale degli esiti |

Copertura candidata = 100 × (both_s + lead1_only_s + lead2_only_s) / duration_s. Non coincide con la disponibilità dei campioni. PASS non certifica validità fisiologica.

Risultati: 19 soggetti, 190 finestre, 3420 intervalli, 6840 segmenti-canale. Entrambi PASS 2231; solo ECG1 50; solo ECG2 203; nessuno 936. Copertura candidata 72,64%; 125 finestre ≥80%, 91 al 100%, 30 a zero. Rail 2103, clipping 976, flatline 58, coverage e gap 0 (flag sovrapponibili).

## `ecg_spectral/` — Parte III

FFT Hann con rimozione media e correzione del guadagno coerente; PSD Welch Hann 1024 campioni, overlap 512, detrend costante, passo 0,25 Hz. Segmenti irregolari/incompleti non interpolati. PSD di finestra: media delle PSD dei segmenti pesata per durata.

| Banda | Hz |
|---|---|
| Very Low | 0–0,5 |
| Low | 0,5–5 |
| QRS-related | 5–15 |
| Mid | 15–40 |
| High | 40–100 |
| Very High | 100–128 |
| Powerline | 49–51 (sovrapposta a High) |

| File | Significato |
|---|---|
| `segment_fft.csv.gz` | Ampiezza FFT per finestra, segmento, lead e frequenza |
| `segment_psd.csv.gz` | PSD per segmento, lead e frequenza, con tempi, screening, rail e sync |
| `segment_bandpower.csv` | Potenza totale, potenze assolute e relative per segmento-canale, flag spectral_valid |
| `window_psd.csv` | PSD aggregata per finestra, lead e gruppo all/pass/flagged, numero segmenti e durata analizzata |
| `window_bandpower.csv` | Potenze assolute e relative per finestra, lead e gruppo |
| `report.txt` | Metodo, parametri, sorgente e conteggio spettralmente analizzabili |
| `plots/ecg1_screening_psd.png` | Confronto PSD PASS/FLAGGED ECG1 |
| `plots/ecg2_screening_psd.png` | Confronto PSD PASS/FLAGGED ECG2 |
| `plots/ecg1_window_psd.png` | PSD delle finestre ECG1 |
| `plots/ecg2_window_psd.png` | PSD delle finestre ECG2 |

I CSV compressi si leggono direttamente con pandas.read_csv. PSD in unità grezze²/Hz, potenza in unità grezze². Il detrending influenza le componenti lentissime. Tutti i 6840 segmenti-canale sono spettralmente analizzabili, non necessariamente fisiologicamente validi.

| Soggetto | Copertura candidata % | Low % | Mid % |
|---|---:|---:|---:|
| S01 | 0 | 45,44 | 12,28 |
| S03 | 100 | 2,72 | 64,44 |
| S07 | 95,56 | 43,97 | 14,44 |
| S09 | 85 | 46,04 | 9,50 |

Mediane spettrali sulle righe finestra-lead del gruppo all, non pesate per durata. S07 e S09 mostrano perché lo screening temporale non basta.

## `cohort/` — Aggregazione

| File | Significato |
|---|---|
| `subject_summary.csv` | Conteggi, durate, copertura candidata, disponibilità campioni, rail medio e mediane spettrali per soggetto |
| `window_summary.csv` | Riepilogo quality di tutte le finestre |
| `quality_reasons.csv` | Conteggio per soggetto, lead e motivo flag, denominatore n_segments |
| `spectral_summary.csv` | Potenze in banda di tutte le finestre, lead e gruppi |
| `powerline_windows.csv` | Percentuale potenza 49–51 Hz per finestra e lead; non conteggio candidati stretti |
| `report.txt` | Soggetti inclusi, cartelle incomplete, conteggi, durate e risultati |
| `plots/candidate_coverage.png` | Copertura candidata delle finestre |
| `plots/quality_by_subject.png` | Confronto qualità per soggetto |
| `plots/quality_reasons.png` | Distribuzione motivazioni FLAGGED |
| `plots/powerline_analysis.png` | Analisi potenza nella banda powerline |
| `plots/spectral_scatter.png` | Relazione tra copertura e distribuzione spettrale |
| `plots/rail_occupancy.png` | Distribuzione rail occupancy |
| `plots/spectral_distribution.png` | Distribuzione potenze relative |

## `ecg_diagnostics/` — Parte IV

Low/Mid = potenza 0,5–5 Hz / potenza 15–40 Hz; non è un SNR. Candidato 50 Hz: picco entro ±0,5 Hz da 50, prominenza ≥10 dB rispetto al fondo mediano 45–48 e 52–55 Hz, larghezza discreta a metà eccesso ≤1 Hz. Non prova l'origine elettrica.

| File | Significato |
|---|---|
| `segment_diagnostics.csv` | Quality e potenze per segmento-canale, più peak_hz, peak_excess_db, peak_width_bins_hz, low_to_mid_ratio, narrow_50hz_candidate |
| `screening_group_medians.csv` | Mediane indicatori per lead e screen_pass |
| `review_segments.csv` | Esempi mirati per revisione, con motivo selection; non lista di esclusione |
| `timeline.png` | Andamento temporale degli indicatori |
| `powerline_zoom.png` | Zoom spettrale dei picchi prossimi a 50 Hz |

### `diagnostics_cohort/`

- `summary.csv`: per soggetto e lead, conteggi totali e validi spettralmente, candidati 50 Hz, mediana Low/Mid, rail e High, massima prominenza.
- `report.txt`: criteri e limitazioni.

Risultati: 15/16 soggetti confrontabili hanno mediana Low/Mid maggiore nei FLAGGED (S04 eccezione; nessun test di significatività). Candidati 50 Hz 93/6840 (1,36%), 66 PASS e 27 FLAGGED; S56 36 e S19 34. Non emerge necessità generalizzata di notch.

## `ecg_morphology_review/` — Parte IV

La selezione a monte privilegia due esempi per indicatore e lead (rail, Very Low, Low/Mid, High, prominenza 50 Hz) e due PASS con Low/Mid minimo. Il sorgente morphology raggruppa per finestra e segmento, unisce motivazioni, controlla ID, chiavi, tempi, sovrapposizioni e numero campioni. Legge ECG1, ECG2 e accelerazione sui tre assi dai dati originali; gestisce la mezzanotte e interrompe in caso di timestamp duplicati o regressivi. Non filtra né interpola.

| File | Significato |
|---|---|
| `review_index.csv` | Due righe per intervallo, una per lead: tempi, selezione, campioni, validità spettrale, screening, rail, Low/Mid, prominenza, candidato 50 Hz; review_label e review_notes inizialmente vuoti |
| `report.txt` | Sorgente, numero intervalli unici e limiti |
| `plots/W<n>_S<m>.png` | Scheda finestra n, segmento m: ECG1/2 completi, zoom centrale fisso 2 s, PSD 0–128 Hz, zoom 40–60 Hz, accelerazione e indicatori |

316 intervalli, 632 segmenti-canale (317 PASS, 315 FLAGGED). Selezione non casuale, non adatta a stimare prevalenza. Sei esempi discussi, non tutti i 316 validati.

| Caso | Osservazione |
|---|---|
| S03 W3 S15 | QRS riconoscibili, riferimento da preservare |
| S01 W10 S16 | Saturazione simultanea, plateau circa 316 ms |
| S07 W1 S16 | Entrambi PASS ma oscillazioni irregolari, Low/Mid 10,9 e 14,8 |
| S09 W1 S2 | ECG2 rail 34,49%; ECG1 PASS ma QRS poco riconoscibili |
| S19 W4 S9 | QRS riconoscibili e candidati 50 Hz su entrambi i lead |
| S56 W4 S15 | Saturazione e possibile interferenza concomitanti |

## Grafici QC precedenti

| File | Significato |
|---|---|
| `copertura_ACC.png` | Copertura accelerazione per soggetto/finestra |
| `copertura_HR.png`, `copertura_BR.png` | Copertura valida HR e BR per soggetto/finestra |
| `copertura_VO2.png`, `copertura_VCO2.png`, `copertura_VE.png` | Copertura segnali metabolici COSMED |
| `copertura_soggetti.csv`, `copertura_soggetti.png` | Riepilogo coperture per soggetto |
| `motivazioni_HR_BR.png` | Conteggi motivazioni flag HR/BR |
| `qualita_HR.png` | Distribuzione classi qualità HR |



