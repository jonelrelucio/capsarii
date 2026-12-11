# Diario di Lavoro — Progetto CAPSARII

## 11 dicembre 2026 · 17:00 – 22:05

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
