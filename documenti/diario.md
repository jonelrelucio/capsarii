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

---

## 12 dicembre 2026 · 00:40 · Nuovo modello `gpr_m0` (Gaussian Process Regression)

### Cosa è stato fatto
Esplorati diversi kernel di *Gaussian Process Regression* (`RBF`, `Matérn 1.5/2.5`, `RationalQuadratic`, `DotProduct`, ARD libero vs vincolato, rumore uniforme vs eteroscedastico) sulle stesse **8 feature wearable** (`hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`) e stessi **16 soggetti / 110 finestre** in validazione **LOSO**, creando il nuovo script `python/modelli/gaussian_process_regression.py` (`gpr_m0`):
- **Configurazione scelta (`gpr_m0`):** kernel composito `Constant * DotProduct` (trend lineare globale, che evita lo schiacciamento verso la media) + `Constant * RBF(ARD, length_scale_bounds=(1.2, 50.0))` (residui non lineari con selezione automatica delle feature rilevanti), `alpha = 0,30`, `normalize_y = True` — **senza pesi artificiali sulle code** e **100% identico su tutti i seed** (`0, 7, 42, 99`).
- **Rilevanza ARD appresa automaticamente:** la componente non lineare si concentra su 4 driver (`hr_cum_mean_bpm = 1,20`, `sex_num = 1,20`, `br_mean_rpm = 1,50`, `hr_pct_max = 2,03`), mentre appiattisce automaticamente le altre 4 (`length_scale = 50,0`).

### Risultati `gpr_m0` (LOSO)
- **Globale (16 sogg., 110 finestre):** **`MAE = 0,77`** · **`RMSE = 0,96`** · **`R² = +0,68`** · **`Spearman = +0,79`** · **`Pearson = +0,83`** · range predizioni **`[0,6 ; 7,1]`** *(netto salto rispetto a Dummy `MAE = 1,31` e miglior SVM `M5` `MAE = 0,97`, `R² = +0,49`)*.
- **Per protocollo:** **Warfighter (10 sogg.)** `MAE = 0,81` (`R² = +0,63`, `Pearson = +0,81`) · **Pilot (6 sogg.)** **`MAE = 0,72`** (`R² = +0,63`, **`Spearman = +0,86`**).
- **Per fascia di fatica:** Bassa `0–1` `MAE = 0,61` · Media `2–5` `MAE = 0,72` · Alta `6–8` `MAE = 1,32` (**13/16 soggetti con `MAE < 1,00`**; es. `S12` scende da `3,59` Dummy a `1,07`, `S20` a `0,87`, `S53` a `0,47`).
- **Incertezza predittiva (`±1σ`):** il **`76,4%`** dei voti reali rientra entro `±1σ` e il **`98,2%`** entro `±2σ` (`σ` media `1,18`).

### Verifiche di overfitting e generalizzazione (onestà metodologica)
- **Train vs Test (LOSO):** `Train MAE = 0,42` vs `Test MAE = 0,77` (gap moderato di `0,35`; plateau stabile `0,77–0,81` su un'ampia fascia di parametri).
- **Campanello d'allarme su `sex_num`:** togliendo `sex_num` (7 feature solo sensori), il LOSO sale a **`MAE = 1,08` (`R² = +0,32`)**. Nei 16 soggetti ci sono solo **4 donne** (`S20`, `S51`, `S53`, `S56`) contro 12 uomini: l'effetto può riflettere reali differenze fisiologiche uomo/donna, ma su 4 soggetti comporta un rischio concreto di ottimismo sul campione piccolo (in più la configurazione è stata scelta guardando il LOSO senza test set esterno; su soggetti completamente nuovi è prudente attendersi `MAE ≈ 0,90–1,10`).
- **Trasferimento tra protocolli:** addestrato solo sui 10 *Warfighter* e testato sui 6 *Pilot* mai visti regge bene (**`MAE = 0,91`**, `R² = +0,32`); al contrario (6 *Pilot* → 10 *Warfighter*) crolla (`MAE = 2,25`) perché nei *Pilot* mancano i carichi estremi del tapis roulant.

### Fattibilità Embedded
- **Solo predizione media `μ`:** **~4 KB di Flash**, **< 1 KB di RAM**, ~25 righe di C puro (solo `expf()`), tempo di inferenza **< 0,2 ms** su Cortex-M4 / nRF52 / ESP32 (eseguito ogni 3 minuti); tutte le 8 feature sono **100% causali**.
- **Con incertezza `±1σ` a bordo:** +24 KB di Flash (matrice triangolare di Cholesky `L`), **~1 ms**.

### Output prodotti & come eseguirlo
- `python/modelli/gaussian_process_regression.py`
- `python/results/modelli/gpr_m0/` (`report_gpr_m0.txt`, `validazione_gpr_m0.png`, `predizioni_loso.csv`, `risultati_per_soggetto.csv`)

```powershell
python python\modelli\gaussian_process_regression.py
```

---

## 12 dicembre 2026 · 00:50 · Nuovo miglior modello SVM: `M6` (`svm_m6`, Composito `Lin8 + RBF4`)

### Cosa è stato fatto
Esplorati in modo sistematico kernel SVR standard (`RBF`, `Poly`, `NuSVR`), kernel compositi (`Lineare + RBF`) e sottoinsiemi di feature sulle stesse **8 feature wearable** (`hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`) e stessi **16 soggetti / 110 finestre** in **LOSO**, aggiungendo **`M6`** (`svm_m6`) in `python/modelli/support_vector_machine.py`:
- **Cos'è `Lin8 + RBF4`:** un kernel composito che somma due pezzi:
  - **`Lin8`** (`0,05 × (X·Yᵀ + 1)`): contributo lineare su tutte e **8** le feature, che cattura la salita globale della fatica senza schiacciare le code verso la media (eliminando il bisogno di `sample_weight` artificiali).
  - **`RBF4`** (`exp(−0,2 × ||X_core − Y_core||²)`): curva non lineare RBF calcolata **solo sulle 4 feature fisiologiche principali** (`hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `sex_num`), così le distanze restano compatte su 110 righe invece di disperdersi in 8 dimensioni.
- **Iperparametri:** `C = 2,0`, `epsilon = 0,15`, nessun peso artificiale sui campioni, soluzione convessa 100% deterministica.

### Risultati `M6` (`svm_m6`, LOSO — nuovo miglior modello assoluto)
- **Globale (16 sogg., 110 finestre):** **`MAE = 0,72`** · **`RMSE = 0,89`** · **`R² = +0,72`** · **`Spearman = +0,83`** · **`Pearson = +0,85`** · range predizioni **`[0,7 ; 6,7]`** *(batte sia `M5` `MAE = 0,97` / `R² = +0,49` sia `gpr_m0` `MAE = 0,77` / `R² = +0,68`)*.
- **Equilibrio perfetto tra i due protocolli:**
  - **Warfighter (10 sogg.):** `MAE = 0,72` · `RMSE = 0,89` · `R² = +0,68` · `Pearson = +0,83`
  - **Pilot (6 sogg.):** `MAE = 0,71` · `RMSE = 0,90` · `R² = +0,68` · **`Spearman = +0,86`**
- **Per fascia di fatica:** Bassa `0–1` `MAE = 0,64` · Media `2–5` `MAE = 0,65` · Alta `6–8` `MAE = 1,28` (**14/16 soggetti con `MAE < 1,00`**; solo `S12 = 1,19` e `S21 = 1,46` sopra `1`).

### Controlli di robustezza e fattibilità Embedded
- **Train vs Test (LOSO):** `Train MAE = 0,42` vs `Test MAE = 0,72`.
- **Senza `sex_num` (`Lin7 + RBF3`):** resta a **`MAE = 0,85` (`R² = +0,54`)** — molto più robusto di `gpr_m0`, che senza `sex_num` scendeva a `MAE = 1,08` (`R² = +0,32`).
- **Trasferimento tra protocolli (`Warfighter → Pilot`):** addestrato solo sui 10 *Warfighter* e testato sui 6 *Pilot* mai visti ottiene **`MAE = 0,73` (`R² = +0,61`)** (contro `0,91` di `gpr_m0`).
- **Nota metodologica:** resta una validazione interna LOSO senza test set esterno separato, con le 4 feature core dell'RBF guidate da quanto osservato sull'ARD di questi stessi 16 soggetti.
- **Embedded:** ~85 support vector → **~3,1 KB di Flash**, **< 0,15 ms** in ~20 righe di C puro (tutte le 8 feature 100% causali).

### Output prodotti
- `python/results/modelli/svm_m6/` (`report_svm_m6.txt`, `validazione_svm_m6.png`, `predizioni_loso.csv`, `risultati_per_soggetto.csv`)

---

## 12 dicembre 2026 · 01:05 · Nuovo modello `ensemble_m0` (`svm_m6` + `gpr_m0` + EMA causale)

### Cosa è stato fatto
Creato il nuovo script `python/modelli/ensemble.py` che combina dentro ogni fold LOSO i due migliori modelli trovati finora sulle stesse **8 feature wearable** (`hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`) e stessi **16 soggetti / 110 finestre**:
- **Formula `ensemble_m0`:** **`75% svm_m6`** (`SVR Lin8+RBF4`, `C=2,0`, `eps=0,15`) + **`25% gpr_m0`** (`GPR DotProduct + RBF ARD`, `alpha=0,30`) + **filtro EMA causale** (`beta = 0,75`, usa solo passato e presente per smorzare piccoli picchi isolati da rumore in tempo reale) + **stima di incertezza `±1σ`** ereditata dalla GPR.

### Risultati `ensemble_m0` (LOSO)
- **Globale (16 sogg., 110 finestre):** **`MAE = 0,712`** · **`RMSE = 0,890`** · **`R² = +0,721`** · **`Spearman = +0,827`** · **`Pearson = +0,850`** · range predizioni **`[0,7 ; 6,8]`** *(vs Dummy `1,31`, `gpr_m0` `0,771`, `svm_m6` `0,715`, blend `75/25` senza EMA `0,724`)*.
- **Per protocollo:** **Warfighter (10 sogg.)** `MAE = 0,73` (`R² = +0,68`) · **Pilot (6 sogg.)** **`MAE = 0,69`** (`R² = +0,69`, **`Spearman = +0,86`**).
- **Per fascia di fatica:** Bassa `0–1` **`MAE = 0,60`** · Media `2–5` **`MAE = 0,65`** · Alta `6–8` `MAE = 1,32` (**14/16 soggetti con `MAE < 1,00`**).
- **Incertezza predittiva (`±1σ` da GPR):** **`80,9%`** entro `±1σ` e **`98,2%`** entro `±2σ`.
- **Nota:** `svm_m6` e `gpr_m0` sono molto correlati tra loro (`r = 0,985`); il contributo principale del miglioramento viene dal filtro EMA causale, mentre la GPR aggiunge le bande `±1σ` (costo totale embedded ~7 KB per le medie, o ~3,1 KB scegliendo solo `svm_m6` + EMA).

### Output prodotti & come eseguirlo
- `python/modelli/ensemble.py`
- `python/results/modelli/ensemble_m0/` (`report_ensemble_m0.txt`, `validazione_ensemble_m0.png`, `predizioni_loso.csv`, `risultati_per_soggetto.csv`)

```powershell
python python\modelli\ensemble.py
```

---

## 12 dicembre 2026 · 01:25 · Confronto completo di altre 3 famiglie: `linear_m0`, `krr_m0`, `rf_m0`

### Cosa è stato fatto
Per avere un benchmark completo tra tutte le principali famiglie di modelli (sempre sulle stesse **8 feature wearable**: `hr_pct_max`, `hr_cum_mean_bpm`, `br_mean_rpm`, `delta_br_from_w1`, `cardio_resp_load`, `acc_std_mean`, `minute_nominal`, `sex_num`, e stessi **16 soggetti / 110 finestre** in **LOSO**), sono stati creati tre nuovi script autonomi con i rispettivi migliori modelli:

1. **`linear_m0` (`python/modelli/linear_model.py` → `python/results/modelli/linear_m0/`):**
   - `PolynomialFeatures(degree=2, interaction_only=True)` + `Lasso(alpha=0,04)` (solo **13 termini non nulli** su 36!).
   - **`MAE = 0,728`** · `RMSE = 1,017` · `R² = +0,636` · **`Spearman = +0,842`** *(record assoluto di Spearman)* · `Pearson = +0,804` · Warfighter `0,79`, Pilot **`0,64`** (vs lineare puro `Huber` senza interazioni `MAE = 1,081`).
   - **Embedded:** **< 0,2 KB di Flash** (una singola equazione algebrica di 13 termini, senza `expf()`). Unico limite: sottostima `S12` (`MAE = 2,14`).
2. **`krr_m0` (`python/modelli/kernel_ridge.py` → `python/results/modelli/krr_m0/`):**
   - `KernelRidge(alpha=0,10)` con kernel composito `Lin8 + RBF4` (`0,05*(X@Y.T + 1) + exp(-0,20*||X_core − Y_core||²)`), soluzione analitica chiusa.
   - **`MAE = 0,721`** · **`RMSE = 0,899`** · **`R² = +0,716`** · `Spearman = +0,824` · **`Pearson = +0,851`** · Warfighter `0,79`, **Pilot `0,62`** *(record assoluto sui Pilot; 14/16 soggetti `< 1,00`)*.
3. **`rf_m0` (`python/modelli/random_forest.py` → `python/results/modelli/rf_m0/`):**
   - `RandomForestRegressor(n_estimators=300, max_depth=5, min_samples_leaf=2, max_features='sqrt')`.
   - `MAE = 1,131` · `RMSE = 1,392` · `R² = +0,319` · `Spearman = +0,605` · range `[0,9 ; 5,2]`. Conferma che gli alberi decisionali su soli 16 soggetti non riescono a estrapolare sui voti alti (`S12 = 2,35`, `S21 = 2,28`) e restano nettamente dietro ai modelli continui/kernel.

### Classifica riassuntiva di tutte le famiglie (LOSO — 16 sogg., 110 finestre)
| Pos. | Modello | Famiglia | MAE | RMSE | R² | Spearman | Pearson | Warfighter | Pilot | Flash MCU |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | **`ensemble_m0`** | SVR + GPR + EMA | **`0,712`** | **`0,890`** | **`+0,721`** | `+0,827` | `+0,850` | `0,73` | `0,69` | ~7 KB |
| 2 | **`svm_m6`** | SVR (`Lin8+RBF4`) | `0,715` | `0,892` | `+0,720` | `+0,828` | `+0,849` | **`0,72`** | `0,71` | ~3,1 KB |
| 3 | **`krr_m0`** | Kernel Ridge (`Lin8+RBF4`) | `0,721` | `0,899` | `+0,716` | `+0,824` | **`+0,851`** | `0,79` | **`0,62`** | ~4 KB |
| 4 | **`linear_m0`** | Lineare Lasso (13 termini) | `0,728` | `1,017` | `+0,636` | **`+0,842`** | `+0,804` | `0,79` | `0,64` | **< 0,2 KB** |
| 5 | **`gpr_m0`** | Gaussian Process ARD | `0,771` | `0,959` | `+0,677` | `+0,791` | `+0,825` | `0,81` | `0,72` | ~4 KB |
| 6 | **`rf_m0`** | Random Forest (300 alberi) | `1,131` | `1,392` | `+0,319` | `+0,605` | `+0,564` | `1,15` | `1,11` | ~80 KB |
| — | *Dummy* | Media (baseline) | `1,307` | `1,764` | `-0,095` | `-0,704` | `-0,787` | — | — | — |

### Output prodotti & come eseguirli
```powershell
python python\modelli\linear_model.py
python python\modelli\kernel_ridge.py
python python\modelli\random_forest.py
```
