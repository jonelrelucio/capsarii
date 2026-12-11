# Diario di Lavoro — Progetto CAPSARII

## 11 dicembre 2026 · 17:00 – 20:05

### Cosa è stato fatto oggi
1. **Rapporto del progetto in PDF (`documenti/CAPSARII_Rapporto_Ricerca.pdf`):** documento a due colonne (5 pagine) che riassume cosa si sta facendo, obiettivi, risultati finora e cosa manca.
2. **Grafici grezzi per paziente (`python/results/plot_ecg_hr/`):** 24 immagini (una per soggetto) con `ECG1`, `ECG2` e `HR` originale divisi per finestre da 3 minuti, con la copertura HR stimata nel titolo.
3. **Nuovo script di ricostruzione del battito cardiaco (`python/src/ricostruisci_hr_da_ecg.py`):** progettato fin dall'inizio con filtro spettrale rigoroso (`Low/Mid ≤ 2`) ed eseguito su tutti i 24 soggetti.
4. **Grafici di validazione (`python/results/plot_validazione_hr/`) e grafici con ECG filtrati (`python/results/plot_ecg_hr_filtri/`):** 24 immagini di validazione + 2 riepiloghi globali + 24 immagini con `ECG1` ed `ECG2` filtrati (`0,5–40 Hz`) e `HR` ricostruito.

---

### Come funziona `ricostruisci_hr_da_ecg.py`
In pratica prende il segnale elettrico grezzo del cuore della fascia **Equivital** (`ECG1` e `ECG2` a 256 Hz) e cerca di **ricalcolare il battito cardiaco (HR) e gli intervalli tra battiti (IBI)** dove l'algoritmo interno della fascia si era arreso:

1. **Taglia ogni finestra da 3 minuti in pezzetti da 10 secondi** (18 pezzetti per finestra), usando esattamente le finestre già create dalla pipeline (`finestre_3min.csv`).
2. **Controlla se il segnale è sano oppure "rotto"** su entrambi i canali (`ECG1` e `ECG2`):
   - Se mancano campioni, ci sono buchi, il segnale è piatto (*flatline*) o schiacciato sui limiti massimi (*rail* `±5,62`), lo scarta.
   - Guarda lo spettro di frequenza: se prevale il rumore lento da movimento (`Low/Mid > 2`), lo scarta fin da subito per evitare falsi battiti. Se vede un picco stretto a 50 Hz, attiva il filtro notch solo su quel pezzetto.
3. **Sceglie automaticamente il canale migliore** per ogni 10 secondi: se vanno bene entrambi, prende quello più pulito (`Low/Mid` più basso); se entrambi sono rotti, segna il segmento come **non recuperabile** (non inventa mai battiti).
4. **Pulisce il segnale e trova i battiti (picchi R):**
   - Applica un filtro passa-banda per togliere movimento e rumore muscolare.
   - Usa un algoritmo tipo *Pan-Tompkins* per trovare ogni singolo battito del cuore.
   - Calcola la distanza tra un battito e l'altro (**IBI** in ms) e il battito in bpm (`60.000 / IBI`).
   - Scarta i battiti assurdi (`< 45` o `> 220 bpm`), i salti improvvisi (`> ±25%`) e i segmenti troppo caotici.
5. **Valida il risultato confrontandolo con la fascia Polar H10** (presa dal file COSMED, applicando l'offset corretto per `S18` e `S51`), calcolando l'errore medio (`MAE`), `RMSE` e correlazione `r` — **solo per controllo**, senza mai sostituire Equivital.
6. **Salva tutto automaticamente:**
   - I CSV con tutti i battiti (`ibi_ricostruiti.csv`), il battito ogni 5 s (`hr_ricostruito_5s.csv`), il riepilogo per finestra con l'`RMSSD` (`finestre_hr_ricostruito.csv`) e il `report_ricostruzione_hr.txt` dentro `python/results/Sxx/ecg_hr_reconstruction/`.
   - I grafici di validazione a 3 pannelli in `python/results/plot_validazione_hr/` + il CSV riassuntivo `python/results/ecg_hr_reconstruction_summary.csv`.

---

### Risultati principali (24 soggetti, 237 finestre)
- **Finestre buone (copertura HR ≥ 80%):** salite da **122/237** (51,5%) a **126/237** (53,2%), mantenendo solo recuperi puliti.
- **Errore medio mediano rispetto alla fascia Polar H10:** **3,11 bpm**.
- **Soggetti puliti (verifica che l'algoritmo funziona bene):** `S03` (MAE **1,06 bpm**, `r = 0,991`), `S06` (1,25 bpm), `S17` (1,25 bpm), `S05` (1,41 bpm), `S21` (1,43 bpm), `S20` (1,52 bpm).
- **Recuperi reali e affidabili:**
  - `S19`: da `65,6%` (5/10 finestre) a **`80,0%` (7/10 finestre)**, MAE **2,65 bpm**.
  - `S08`: da `3,9%` (0/10 finestre) a **`33,9%` (2/10 finestre: F7 e F10)**, MAE **2,52 bpm**.
  - `S12`: da `56,1%` (5/10 finestre) a **`66,7%` (6/10 finestre)**, MAE **4,08 bpm**.
  - `S18`: da `29,2%` a **`38,9%`**, con errore ridotto a **2,93 bpm** (`r = 0,953`).
  - `S50`: da `3,6%` a **`6,4%`**, con MAE **4,41 bpm** (`r = 0,946`).
- **Casi non recuperabili / da scartare (confermati dal confronto Polar H10):**
  - `S01` e `S04` restano giustamente a `0%` (segnali saturati/corrotti, nessun battito inventato).
  - `S02`, `S07`, `S09`, `S10` restano sotto soglia (`0/10` finestre ≥ 80%) e mostrano comunque errori elevati nei pochi segmenti residui → da non usare.

---

### Come rieseguire lo script
```powershell
python python\src\ricostruisci_hr_da_ecg.py --id S19
python python\src\ricostruisci_hr_da_ecg.py --all
```

---

## 11 dicembre 2026 · 20:30 – 22:22

### Cosa è stato fatto
1. **Verifica dei voti Borg (`materiale/Dati/Borg.xlsx`) sui casi critici:**
   - **Pause Stroop nel gruppo *Pilot* (`t = 9` e `t = 21`):** verificato che durante le due pause da 75 s il voto Borg **non scende** (resta stabile o sale), mentre battito e movimento da fermo calano → tenerle dentro la media falserebbe i dati del modello.
   - **Stop anticipato di `S55`:** verificato al secondo su accelerometro e transizioni COSMED che smette di pedalare alle **`17:37:25–17:37:30`** (esattamente **24 minuti di tempo attivo**, escludendo le due pause Stroop da 75 s). Confermato anche dai voti Borg: picco `6` al minuto 24, poi `5` (`t=27`) e `4` (`t=30`) di recupero.
   - **Scoperta chiave sul protocollo *Pilot*:** controllati tutti gli 8 soggetti (`S50`–`S57`) in `transizioni_fasi.csv`; i 3 blocchi attivi durano sempre `540 s + 720 s + 540 s = 1800 s` (30 minuti attivi esatti, 10 finestre pulite da 3 minuti con le pause Stroop messe in pausa dal cronometro).
   - **Esclusione di `S54`:** ha risposto `0` fisso su tutti e 14 i punti Borg → escluso di default dal dataset finale (includibile all'occorrenza con `--include-s54`).
2. **Aggiornato `python/config/partecipanti.csv`:** aggiunto `exercise_end_override = 17:37:30` per `S55`.
3. **Creato il nuovo script `python/src/costruisci_dataset_borg.py`** ed eseguito sui 23 soggetti inclusi (`S54` escluso).

---

### Come funziona `costruisci_dataset_borg.py`
Prende gli output già pronti della pipeline, del QC e della ricostruzione ECG — senza modificare i file precedenti — e costruisce la tabella finale pronta per il Machine Learning:

1. **Costruisce le finestre attive da 3 minuti:**
   - Per i *Warfighter* usa le finestre standard di `finestre_3min.csv`.
   - Per i *Pilot* taglia i blocchi `EXERCISE` sul **tempo attivo**, saltando al secondo le due pause Stroop (`REST`, 75 s) e rispettando gli stop anticipati (`S50` e `S55`).
2. **Abbina i voti Borg CR10** da `materiale/Dati/Borg.xlsx` al minuto nominale corrispondente (`3, 6, ..., 30`), senza mai inventare valori mancanti.
3. **Estrae feature solo indossabili (Equivital, zero dipendenza da COSMED):**
   - `HR` migliore (`ORIG` se valido ≥ 80%, altrimenti `REC_ECG` dove la ricostruzione è affidabile): media, mediana, std, pendenza (bpm/min) e copertura.
   - `RMSSD` (HRV) dagli intervalli `IBI` ricostruiti (solo su battiti consecutivi < 1,5 s).
   - `BR` (frequenza respiratoria): media, mediana, std, pendenza e copertura.
   - `ACC` (accelerometria 1 s): media, `acc_std` medio/mediano/IQR e copertura.
4. **Salva** il dataset finale in `python/results/dataset_borg_wearable.csv` e il riepilogo in `python/results/dataset_borg_wearable_report.txt`.

---

### Risultati del dataset finale (`dataset_borg_wearable.csv`)
- **23 soggetti inclusi (`S54` escluso) · 224 finestre attive totali** (`224/224` con voto Borg CR10 abbinato).
- **Finestre pronte per ML complete (`HR + BR + ACC + Borg`):** **110 / 224 (49,1%)** — di cui **10 recuperate grazie alla ricostruzione da ECG grezzo**.
- **Finestre pronte senza HR (`BR + ACC + Borg`):** **206 / 224 (92,0%)**.
- **Matrice finale:** salvata in `python/results/qc_audit/matrici/matrice_dataset_finale_borg.png` (stesso stile delle matrici QC, con il valore Borg CR10 in ogni cella).
- **Verifica su `S55`:** 8 finestre attive pulite (`t = 3..24`, F10 di recupero esclusa), con progressione coerente `Borg 0 → 1 → 2 → 2 → 3 → 4 → 5 → 6` e `HR 101 → 141 bpm`.

### Come rieseguire lo script
```powershell
python python\src\costruisci_dataset_borg.py
```

---

## 11 dicembre 2026 · 22:55 (12 dicembre)

### Primo modello ML (`M0`): Support Vector Machine (`python/modelli/support_vector_machine.py`)
Creata la cartella `python/modelli/` con il primo modello predittivo (**`M0` — SVM in versione regressione con kernel RBF, chiamata `SVR`** *Support Vector Regression*, perché prevede un numero continuo da 0 a 10 invece di una classe):
- **Dataset:** 110 finestre complete (`HR + BR + ACC`) su **16 soggetti** (10 Warfighter, 6 Pilot), zero colonne COSMED.
- **Feature `M0` (8):** `hr_best_mean_bpm`, `hr_best_slope_bpm_min`, `rmssd_ms`, `br_mean_rpm`, `br_slope_rpm_min`, `acc_std_mean`, `minute_nominal`, `protocol_num`.
- **Cos'è la Baseline Dummy:** è un modello "di controllo" che **ignora completamente i sensori** e prevede sempre la media dei voti Borg del training; serve come soglia minima per verificare se l'SVR sta imparando davvero qualcosa di utile.
- **Validazione rigorosa:** **Leave-One-Subject-Out (LOSO)** — ogni soggetto viene testato sempre da zero senza mai comparire nel training né nello scaling.

### Risultati `M0` (LOSO)
- **Baseline Dummy (media):** `MAE = 1,31` · `RMSE = 1,76` · `R² = -0,10`
- **`M0` — SVR RBF Base (8 feat):** **`MAE = 1,16`** · **`RMSE = 1,49`** · **`R² = +0,22`** · **`Spearman = +0,54`**
  - Su **Pilot:** `MAE = 1,04` (`R² = +0,28`, `Spearman = +0,58`) · Su **Warfighter:** `MAE = 1,24` (`Spearman = +0,32`)
- **Fattibilità Embedded:** un SVR RBF con 8 feature occupa solo **~2–3 KB di Flash**, si esporta in poche righe di C puro e gira in **< 1 ms** su microcontrollore.

---

## 12 dicembre 2026 · Extra feature wearable e confronto `M0` / `M1` / `M2`

### Cosa è stato fatto
1. **Audit sui dati prima di estrarre le nuove feature:**
   - Rilevato e corretto in memoria (senza alterare l'Excel originale) uno scambio peso/altezza su **`S18`** in `Participants.xlsx` (`182 kg / 79 cm` → `79 kg / 182 cm`).
   - Verificata la temperatura cutanea su tutti i 24 file Equivital: applicato filtro di sicurezza `28–42 °C` per escludere i campioni a temperatura ambiente prima dell'indossamento.
   - Evitato `delta_hr` da `W1` (che mancherebbe sui soggetti con `W1` sporca), usando invece `%HRmax` (`HR / (220 − età)`) e medie cumulative causali (solo finestre `≤ W`).
2. **Aggiornato `python/src/costruisci_dataset_borg.py`** e rigenerato `dataset_borg_wearable.csv` (le 110 finestre verdi restano identiche).
3. **Aggiornato `python/modelli/support_vector_machine.py`** per confrontare in LOSO **`M0`**, **`M1`** e **`M2`** sulle stesse 110 righe / 16 soggetti.

### Differenza tra i 3 modelli e feature utilizzate
Tutti e tre usano la stessa SVM di regressione (`SVR`) sugli stessi 16 soggetti (110 finestre); cambia **solo quali feature ricevono in ingresso**:
- **`M0` — Base (8 feature):** guarda solo i segnali isolati della singola finestra da 3 minuti (senza memoria dello sforzo precedente né dati della persona):
  `hr_best_mean_bpm`, `hr_best_slope_bpm_min`, `rmssd_ms`, `br_mean_rpm`, `br_slope_rpm_min`, `acc_std_mean`, `minute_nominal`, `protocol_num`.
- **`M1` — Extra Selezionate (8 feature — il migliore):** mantiene lo stesso numero di feature (`8`), ma toglie le 5 più rumorose/deboli (`rmssd_ms`, le `slope` su 3 min, `hr` grezzo, `protocol_num`) e le sostituisce con **normalizzazione sulla persona** (`%HRmax`, sesso) e **memoria dello sforzo accumulato** (battito cumulativo, aumento respiro da `W1`, carico cuore × respiro):
  `hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`.
- **`M2` — Tutte le Extra (18 feature — test di ablazione):** mette insieme tutte le 8 feature di `M0` + tutte le 10 nuove colonne (inclusi `bmi` e temperatura cutanea), per verificare se aggiungere tutte le colonne possibili aiuta oppure crea overfitting su 110 righe:
  tutte le 8 di `M0` + `sex_num`, `bmi`, `hr_pct_max`, `hr_cum_mean_bpm`, `br_cum_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_cum_mean`, `skin_temp_mean_c`, `delta_skin_temp_c`.

### Risultati del confronto `M0` / `M1` / `M2` (LOSO)
- **Baseline Dummy (media):** `MAE = 1,31` · `RMSE = 1,76` · `R² = -0,10`
- **`M0` — SVR RBF Base (8 feat):** `MAE = 1,16` · `RMSE = 1,49` · `R² = +0,22` · `Spearman = +0,54`
- **`M1` — SVR RBF Extra Selezionate (8 feat, migliore):** **`MAE = 1,09`** · **`RMSE = 1,41`** · **`R² = +0,30`** · **`Spearman = +0,66`**
  - Su **Pilot (6 sogg.):** `MAE = 1,03` · `R² = +0,30` · `Spearman = +0,65`
  - Su **Warfighter (10 sogg.):** `MAE = 1,13` · `R² = +0,13` · `Spearman = +0,54`
- **`M2` — SVR RBF Tutte le Extra (18 feat):** `MAE = 1,24` · `RMSE = 1,56` · `R² = +0,14` · `Spearman = +0,49` *(troppe colonne ridondanti su 110 righe e temperatura cutanea molto variabile tra soggetti peggiorano il modello)*.
- **Feature più correlate alla Borg CR10:** `delta_br_from_w1` (`r = +0,61`) e `hr_cum_mean_bpm` (`r = +0,59`).
- **Limite residuo:** il modello segue bene la fascia Borg `1–4`, ma sottostima ancora i voti alti (`6–8`, es. `S12` e `S20`) perché l'83% delle righe è tra `0` e `4`.

### Output prodotti & come eseguirlo
- `python/modelli/support_vector_machine.py`
- `python/results/modelli/svm_m0/` (`report_svm_m0.txt`, `validazione_svm_m0.png`, CSV)
- `python/results/modelli/svm_m1/` (`report_svm_m1.txt`, `validazione_svm_m1.png`, CSV)
- `python/results/modelli/svm_m2/` (`report_svm_m2.txt`, `validazione_svm_m2.png`, CSV)

```powershell
python python\modelli\support_vector_machine.py
```

---

## 12 dicembre 2026 · 00:10 · Nuovi modelli `M3` (Extra Pesato) e `M4` (Classificazione 3 Fasce)

### Problema osservato nei plot di `M0` / `M1` / `M2`
Guardando gli scatter plot, le predizioni di `M1` restavano compresse in una banda stretta (`[1,5 ; 4,4]`) vicino alla media (`3,1`), perché nell'83% delle finestre la fatica reale è tra `0` e `4` e l'SVR standard (`C = 1`, `epsilon = 0,5`, senza pesi) "gioca sul sicuro" appiattendo i voti alti (`6–8`).

### Cosa è stato aggiunto in `python/modelli/support_vector_machine.py`
Sulle stesse **8 feature selezionate** (`hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`) e stesse **110 finestre / 16 soggetti** in validazione **LOSO**, sono stati aggiunti due nuovi modelli:

- **`M3` — SVR RBF Extra Pesato (regressione continua, il migliore):**
  - Configurazione: `SVR(kernel='rbf', C=5.0, epsilon=0.25)` + pesi sui campioni di training `1 + 0,35 × Borg_reale` per dare più importanza ai casi di fatica alta (senza mai usare i voti del soggetto di test).
  - Confrontato anche con altri algoritmi (`Ridge`, `Gradient Boosting`, `Random Forest`) e con modelli solo `BR+ACC` (206 righe): **`M3` resta il modello migliore in assoluto**.
- **`M4` — SVC RBF 3 Fasce di Fatica (classificazione):**
  - Configurazione: `SVC(kernel='rbf', C=1.0, class_weight='balanced')`, divide la scala Borg in **3 fasce operative**: **Bassa (`0–2`, `n=40`)**, **Media (`3–5`, `n=58`)**, **Alta (`6–10`, `n=12`)**.

### Risultati (LOSO)
- **Baseline Dummy (media / classe più frequente):**
  - Regressione: `MAE = 1,31` · `RMSE = 1,76` · `R² = -0,10`
  - Classificazione: `Accuracy = 52,7%` · `Macro-F1 = 0,23`
- **`M3` — SVR RBF Extra Pesato (8 feat):**
  - **`MAE = 1,00`** · **`RMSE = 1,22`** · **`R² = +0,48`** · **`Spearman = +0,67`** · **`Pearson = +0,70`**
  - **Range predizioni:** **`[1,1 ; 6,2]`** (sbloccata la compressione sulla media; es. su `S20` l'errore scende da `2,94` a `0,56`, su `S12` da `3,59` a `1,41`).
  - Per protocollo: **Pilot `MAE = 0,97`** (`Pearson = +0,70`) · **Warfighter `MAE = 1,03`** (`Pearson = +0,66`).
- **`M4` — SVC RBF 3 Fasce (8 feat, `balanced`):**
  - **`Accuracy = 70,9%`** · **`Macro-F1 = 0,67`** (Warfighter `67,2%`, Pilot `76,7%`).
  - **Matrice di confusione:** Bassa `28/40` (`70%`), Media `45/58` (`78%`), Alta `5/12` (`42%`), con **0 errori estremi** (mai scambiata *Bassa* con *Alta* o viceversa).

### Output prodotti
- `python/results/modelli/svm_m3/` (`report_svm_m3.txt`, `validazione_svm_m3.png`, `predizioni_loso_svm_m3.csv`, `metriche_soggetti_svm_m3.csv`)
- `python/results/modelli/svm_m4/` (`report_svm_m4.txt`, `validazione_svm_m4.png`, `predizioni_loso_svm_m4.csv`, `metriche_soggetti_svm_m4.csv`)

---

## 12 dicembre 2026 · 00:18 · Nuovo modello `M5` (Extra Pesato a U su entrambe le code)

### Motivazione
Nel modello `M3` i pesi aumentavano solo verso i voti Borg alti (`6–8`), lasciando un po' schiacciati verso l'alto i voti molto bassi (`Borg 0–1`, solo 17 finestre su 110, mentre `Borg 3` da solo ne conta 37).

### Cosa è stato fatto
Aggiunto **`M5`** in `python/modelli/support_vector_machine.py` sulle stesse **8 feature selezionate** (`hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`) e stessi **16 soggetti / 110 finestre**:
- **Configurazione:** `SVR(kernel='rbf', C=5.0, epsilon=0.25)` + **peso a U simmetrico** calcolato sul solo training di ogni fold: `sample_weight = 1 + 0,25 × (Borg_train − mediana_train)²` (dà più peso sia alla coda bassa `0–1` sia alla coda alta `6–8`).

### Risultati `M5` (LOSO — nuovo miglior modello)
- **Globale (16 sogg., 110 finestre):** **`MAE = 0,97`** · **`RMSE = 1,20`** · **`R² = +0,49`** · **`Spearman = +0,70`** · **`Pearson = +0,71`** · range predizioni **`[0,7 ; 6,2]`**
- **Pilot (6 sogg.):** **`MAE = 0,92`** · `RMSE = 1,18` · `R² = +0,44` · **`Spearman = +0,74`** (es. `S52` scende da `1,11` di `M3` a **`0,88`**)
- **Warfighter (10 sogg.):** **`MAE = 1,01`** · `RMSE = 1,21` · `R² = +0,41` · `Spearman = +0,61`
- **Confronto diretto con `M3`:** l'errore sulla fascia bassa (`Borg 0–1`) cala da `1,52` a **`1,31`** mantenendo invariata la qualità su `2–5` (`0,83`) e `6–8` (`1,49`).
- **Nota metodologica:** validazione interna **LOSO** sui 16 soggetti (non esiste un test set esterno separato; avendo confrontato `M0–M5` sullo stesso LOSO, le metriche di `M5` vanno considerate di validazione interna in attesa di eventuali nuovi soggetti o Nested LOSO).

### Output prodotti
- `python/results/modelli/svm_m5/` (`report_svm_m5.txt`, `validazione_svm_m5.png`, `predizioni_loso.csv`, `risultati_per_soggetto.csv`)
