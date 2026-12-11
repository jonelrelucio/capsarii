# CAPSARII — Documentazione tecnica e scientifica

**Stato dell’arte al 30 novembre 2026** · Gruppo standard e tutti e cinque i soggetti anomali elaborati

Questo documento è il riferimento di lavoro per la preparazione dei dati fisiologici Equivital/COSMED, la segmentazione, il controllo qualità e la futura stima della fatica respiratoria. Distingue le procedure implementate, le osservazioni numeriche e le attività da completare. Le soglie sono criteri di screening, non diagnosi cliniche.

## Stato del progetto

| Attività | Stato |
|---|---|
| Importazione, organizzazione e alleggerimento output | Completata per il gruppo standard |
| Allineamento temporale standard | Concluso operativamente: offset 0 s, decisione concordata con i supervisori |
| Segmentazione | 237 finestre, 24 soggetti |
| Integrità | 227 finestre precedenti invariate; 10 finestre S51 verificate |
| QC aggiornato e matrici | Completati sui 24 soggetti elaborati |
| Recupero S17 | Completato per segmentazione e QC preliminare |
| Recupero S20 | Completato per segmentazione e QC preliminare |
| Recupero S50 | Completato per segmentazione e QC preliminare |
| Recupero S18 | Completato per segmentazione e QC preliminare |
| Recupero S51 | Completato per segmentazione e QC preliminare |
| Recupero ECG, feature definitive, Borg e ML | Non ancora completati |

**Provenienza:** documentazione del dataset riportata nelle sezioni teoriche, configurazioni condivise, sorgenti adattati per S17, CSV di audit standard, S17, S20 e S50, log terminale dell’audit complessivo e indicazioni di Valeria. I dati grezzi completi e il documento originario del dataset non sono stati rielaborati per questa revisione.

## Indice

- [Stato del progetto](#stato-del-progetto)
- [1. Obiettivo del progetto](#1-obiettivo-del-progetto)
- [2. Sistemi di acquisizione e misure](#2-sistemi-di-acquisizione-e-misure)
- [3. Dataset e protocolli sperimentali](#3-dataset-e-protocolli-sperimentali)
- [4. Scala Borg CR10 e test Stroop](#4-scala-borg-cr10-e-test-stroop)
- [5. Segnali, dati grezzi e dati elaborati](#5-segnali-dati-grezzi-e-dati-elaborati)
- [6. Parametri fisiologici e feature di interesse](#6-parametri-fisiologici-e-feature-di-interesse)
- [7. Frequenze di campionamento](#7-frequenze-di-campionamento)
- [8. Qualità del segnale, artefatti e dati mancanti](#8-qualità-del-segnale-artefatti-e-dati-mancanti)
- [9. Allineamento temporale: decisione conclusiva](#9-allineamento-temporale-decisione-conclusiva)
- [10. Segmentazione temporale implementata](#10-segmentazione-temporale-implementata)
- [11. Estrazione delle feature](#11-estrazione-delle-feature)
- [12. Costruzione del dataset per la modellazione](#12-costruzione-del-dataset-per-la-modellazione)
- [13. Cautele metodologiche](#13-cautele-metodologiche)
- [14. Glossario](#14-glossario)
- [15. Riferimenti](#15-riferimenti)
- [16. Architettura del progetto e input](#16-architettura-del-progetto-e-input)
- [17. Pipeline principale: funzionamento e output](#17-pipeline-principale-funzionamento-e-output)
- [18. Quality Control: metodologia implementata](#18-quality-control-metodologia-implementata)
- [19. Audit generale e matrici](#19-audit-generale-e-matrici)
- [20. Risultati numerici aggiornati](#20-risultati-numerici-aggiornati)
- [21. Registro delle anomalie e piano di recupero](#21-registro-delle-anomalie-e-piano-di-recupero)
- [22. Riproducibilità, comandi e test](#22-riproducibilità-comandi-e-test)
- [23. Decisioni, limiti e roadmap](#23-decisioni-limiti-e-roadmap)

---

## 1. Obiettivo del progetto

Il progetto **CAPSARII** (*Cyber-secure weArable, ultra-low-Power networked SensoRs for soldIer health monItoring*) riguarda il monitoraggio dello stato fisiologico mediante **sensori indossabili**, con particolare interesse per condizioni di attività fisica impegnativa.

La domanda di ricerca che guida questa analisi è:

> **È possibile stimare la fatica respiratoria percepita durante uno sforzo a partire dai segnali fisiologici acquisiti da un sistema indossabile?**

L'analisi mette in relazione tre dimensioni:

1. **Attività svolta:** riposo, camminata, pedalata, variazioni del carico di lavoro e recupero.
2. **Risposta fisiologica:** frequenza cardiaca, respirazione, variabilità del ritmo cardiaco, movimento e temperatura cutanea, insieme ad altre informazioni disponibili.
3. **Fatica respiratoria percepita:** valutazione soggettiva espressa dal partecipante tramite la scala **Borg CR10**, da 0 a 10.

L'obiettivo metodologico è ottenere osservazioni temporali affidabili, in cui le misure fisiologiche siano correttamente collocate rispetto alle fasi dell'esperimento e alle valutazioni Borg. La costruzione di un eventuale modello predittivo richiede prima la verifica della qualità dei segnali e della loro sincronizzazione.

## 2. Sistemi di acquisizione e misure

### 2.1 COSMED Quark CPET: sistema di riferimento

Il **COSMED Quark CPET** è un sistema da laboratorio per la valutazione cardiopolmonare durante l'esercizio (*cardiopulmonary exercise testing*). Il partecipante indossa una maschera attraverso la quale vengono analizzati gli scambi respiratori e metabolici, respiro per respiro (*breath-by-breath*).

Tra le variabili esportate figurano:

| Variabile | Significato | Unità indicativa |
|---|---|---|
| `Rf` | Frequenza respiratoria | respiri/min |
| `VO2` | Consumo di ossigeno | mL/min |
| `VCO2` | Produzione di anidride carbonica | mL/min |
| `VE` | Ventilazione al minuto | L/min |
| `VT` | Volume corrente, ossia volume d'aria per atto respiratorio | L |
| `HR` | Frequenza cardiaca | bpm |
| `Speed` | Velocità associata al protocollo | secondo l'esportazione |
| `Grade` | Pendenza del tapis roulant | % |
| `Phase` | Fase sperimentale | etichetta |
| `t` | Tempo trascorso dall'inizio del test | s |
| `Marker` | Indicatore di eventi del protocollo | etichetta/contatore |

**Precisazione:** nel dataset CAPSARII la frequenza cardiaca presente nel file COSMED proviene dalla **fascia toracica Polar H10**, collegata al sistema; non è ricavata dalla misura dei gas respiratori.

Il COSMED viene utilizzato in due modi complementari:

- **Riferimento fisiologico:** permette di osservare le risposte cardiopolmonari e metaboliche durante il test e di confrontarle, quando appropriato, con le stime del dispositivo indossabile.
- **Riferimento per il protocollo:** le variabili temporali, le fasi e gli eventuali marker aiutano a ricostruire la sequenza sperimentale e i suoi cambiamenti.

L'uso del COSMED come riferimento temporale **non garantisce automaticamente** che il suo orologio sia sincronizzato con quello di Equivital: l'allineamento deve essere verificato.

> **Attenzione alla sigla `BR`:** nel file Equivital indica la *breathing rate* (frequenza respiratoria), mentre nella documentazione COSMED `BR` indica la *breathing reserve* (riserva respiratoria). Per la frequenza respiratoria COSMED si utilizza `Rf`. Queste grandezze non devono essere confuse.

### 2.2 Equivital EQ02+ LifeMonitor: sistema indossabile

L'**Equivital EQ02+ LifeMonitor** è un sistema indossabile costituito da una fascia toracica elastica con elettrodi e sensori integrati, associata a un modulo elettronico denominato **SEM** (*Sensor Electronics Module*).

Le principali informazioni disponibili comprendono:

| Segnale o misura | Descrizione |
|---|---|
| ECG, derivazioni 1 e 2 | Attività elettrica cardiaca registrata come segnale grezzo |
| `HR` | Frequenza cardiaca stimata dal dispositivo |
| `BR` | Frequenza respiratoria stimata dal dispositivo |
| Onda respiratoria | Tracciato grezzo della respirazione |
| `ECG BR` | Frequenza respiratoria derivata dall'ECG |
| `IBI` | Intervalli temporali tra battiti cardiaci consecutivi rilevati |
| Accelerazione triassiale | Movimento lungo gli assi laterale, longitudinale e verticale |
| Temperatura cutanea | Temperatura rilevata dal sensore indossabile |
| Postura e stato di movimento | Classificazioni elaborate dal dispositivo |
| Indicatori di qualità | Confidence, allarmi e segnalazioni di possibili problemi di acquisizione |

La **temperatura cutanea** non deve essere interpretata automaticamente come temperatura corporea interna: sono misure differenti.

Equivital è il sistema di interesse per l'analisi basata su sensori indossabili. Il COSMED, invece, contribuisce soprattutto alla contestualizzazione, al confronto fisiologico e alla ricostruzione del protocollo.

## 3. Dataset e protocolli sperimentali

La documentazione descrive **27 codici partecipante**, distribuiti in due dataset:

| Dataset | Partecipanti | Attività principale |
|---|---:|---|
| **Warfighter** | 19 | Camminata su tapis roulant con carico aggiuntivo |
| **Pilot** | 8 | Pedalata su cicloergometro con compito di guida simulata |

La presenza di un codice partecipante non implica necessariamente la disponibilità completa di tutti i segnali: nel Warfighter sono documentate anche acquisizioni assenti o parziali.

### 3.1 Protocollo Warfighter

I partecipanti camminano su un tapis roulant indossando un **giubbotto zavorrato da 15 kg**. Il protocollo è progettato per produrre uno sforzo fisico controllato e osservare la risposta fisiologica.

| Fase | Durata nominale | Attività |
|---|---:|---|
| **REST** | 30 s | Mantenimento di una postura statica |
| **WARMUP** | 3 min | Camminata a 3 km/h, pendenza indicativamente 5–10% |
| **EXERCISE** | 30 min | Camminata a 5,5 km/h, pendenza indicativamente 5–10%, giubbotto da 15 kg |
| **Recupero attivo** | 1 min | Camminata a 3 km/h, pendenza 0% |
| **Recupero da fermo** | 5 min | Partecipante fermo |

Sono inoltre previste attività di preparazione e valutazioni prima e dopo il compito. I parametri di carico possono essere modificati in funzione della risposta del partecipante: **la sequenza nominale non sostituisce gli eventi effettivamente registrati**.

### 3.2 Protocollo Pilot

I partecipanti pedalano su un **cicloergometro** mentre svolgono un compito di guida simulata proiettato su uno schermo, con coinvolgimento degli arti superiori. Il protocollo combina quindi **carico fisico e carico cognitivo**.

| Fase | Durata nominale | Attività |
|---|---:|---|
| **REST** | 30 s | Postura statica |
| **WARMUP** | 3 min | Pedalata a 40 W |
| **EXERCISE** | 30 min | Pedalata con incremento nominale di 10 W ogni 3 minuti e compito di guida |
| **Pause Stroop** | 75 s ciascuna | Ai minuti 9 e 21 del compito; il partecipante **non pedala e non guida** |
| **Recupero attivo** | 1 min | Pedalata a 40 W |
| **Recupero** | 5 min | Riposo |

Il carico può essere ridotto dall'operatore qualora la frequenza cardiaca o la fatica rendano necessario un aggiustamento. Le due pause Stroop costituiscono eventi sperimentali da trattare esplicitamente nell'analisi temporale.

## 4. Scala Borg CR10 e test Stroop

### 4.1 Borg CR10: fatica respiratoria percepita

La **scala Borg CR10** è uno strumento di autovalutazione dell'intensità dello sforzo o del disagio percepito. In questo studio viene utilizzata per valutare la **fatica respiratoria soggettiva** su una scala da **0** (nessuna fatica) a **10** (fatica massima percepita).

Nei due protocolli sono previsti **14 punti nominali di rilevazione** della Borg respiratoria:

- circa 3 minuti prima dell'inizio dell'esercizio;
- all'inizio dell'esercizio;
- ogni 3 minuti durante i 30 minuti del compito principale (10 rilevazioni);
- a 3 minuti dall'inizio del recupero;
- alla fine del recupero.

La Borg rappresenta una **valutazione soggettiva**, non una misura strumentale. Nell'eventuale modello supervisionato può costituire la **variabile obiettivo (*target*)**.

### 4.2 Test Stroop: componente cognitiva

Lo **Stroop Colour and Word Test** è un test cognitivo impiegato per studiare aspetti della prestazione attentiva e del controllo dell'interferenza.

- **Warfighter:** somministrazione prima e dopo il compito fisico.
- **Pilot:** somministrazione prima, durante (minuti 9 e 21) e dopo il compito.

Nel Pilot le somministrazioni durante l'esercizio introducono pause operative di 75 secondi. Tali pause non devono essere interpretate come semplici variazioni spontanee dell'intensità fisica.

## 5. Segnali, dati grezzi e dati elaborati

Una **serie temporale** è una sequenza di misurazioni associate a istanti temporali. I file dei dispositivi contengono più serie temporali, con frequenze di acquisizione differenti.

È importante distinguere:

- **Dati grezzi (*raw data*):** campioni del segnale acquisito, come il tracciato ECG, l'onda respiratoria e i valori dell'accelerometro. Possono essere espressi in unità del dispositivo o unità arbitrarie.
- **Dati elaborati:** grandezze ottenute mediante algoritmi a partire dai segnali, come la frequenza cardiaca `HR` o la frequenza respiratoria `BR` fornite da Equivital.
- **Feature:** statistiche o descrittori ulteriormente calcolati sui segnali all'interno di un intervallo temporale, ad esempio HR media, variabilità dell'accelerazione o RMSSD.

Questa distinzione è rilevante per la qualità: una stima elaborata può essere errata anche quando parte del segnale grezzo è recuperabile. Viceversa, la disponibilità del tracciato grezzo non garantisce che sia sufficientemente pulito per estrarre informazioni affidabili.

### 5.1 ECG, picchi R e intervalli interbattito

L'**elettrocardiogramma (ECG)** registra l'attività elettrica del cuore. Il riconoscimento dei **picchi R** permette di individuare i battiti e di calcolare la distanza temporale tra battiti consecutivi, chiamata **intervallo interbattito** (*Inter-Beat Interval*, `IBI`), generalmente espressa in millisecondi.

La frequenza cardiaca istantanea può essere ricavata da un intervallo valido secondo la relazione:

`HR (bpm) = 60.000 / IBI (ms)`

Il rilevamento dei picchi richiede controlli sugli artefatti: falsi picchi o battiti non riconosciuti alterano sia gli IBI sia le statistiche derivate.

### 5.2 HRV: variabilità del ritmo cardiaco

La **Heart Rate Variability (HRV)** descrive la variabilità degli intervalli tra battiti cardiaci consecutivi. Non coincide con la frequenza cardiaca media.

Tra gli indici comunemente utilizzati figura **RMSSD**, che riassume la variabilità delle differenze tra intervalli consecutivi. Per un calcolo affidabile sono necessari intervalli cardiaci corretti, continui e opportunamente verificati; durante l'esercizio intenso l'interpretazione dell'HRV richiede particolare cautela.

## 6. Parametri fisiologici e feature di interesse

La selezione iniziale dei parametri su cui concentrarsi comprende:

| Parametro | Sigla | Interesse nell'analisi |
|---|---|---|
| Frequenza respiratoria | `RR` / `BR` Equivital | Descrive il ritmo respiratorio durante lo sforzo |
| Frequenza cardiaca | `HR` | Descrive la risposta cardiovascolare |
| Variabilità della frequenza cardiaca | `HRV` | Descrive la variabilità degli intervalli tra battiti |
| Intervalli interbattito | `IBI` | Base per l'analisi del ritmo cardiaco e dell'HRV |
| Livello di attività | — | Descrive il movimento e aiuta a interpretare le fasi del protocollo |
| Temperatura | — | Variabile aggiuntiva: nel dispositivo è principalmente **temperatura cutanea** |

La sigla **RR** può indicare la frequenza respiratoria in alcuni contesti, ma in cardiologia può anche riferirsi agli intervalli **R–R** dell'ECG. Per evitare ambiguità, in questo documento si utilizzano preferibilmente **frequenza respiratoria**, `BR` per Equivital, `Rf` per COSMED e `IBI` per gli intervalli tra battiti.

La scelta definitiva delle feature dipenderà da disponibilità, affidabilità, significato fisiologico e compatibilità con lo scenario di utilizzo del modello.

## 7. Frequenze di campionamento

La **frequenza di campionamento** indica il numero di campioni acquisiti nell'unità di tempo. I segnali Equivital non vengono tutti registrati con la stessa frequenza.

| Segnale Equivital | Frequenza/intervallo nominale |
|---|---|
| ECG | Circa **256 Hz** (256 campioni/s) |
| Accelerazione triassiale | Circa **256 Hz** |
| Onda respiratoria | Circa **25,6 Hz** |
| HR e BR elaborate | Circa **1 valore ogni 5 s** |
| IBI | **Basato sugli eventi:** valore quando viene rilevato un intervallo |

Ne consegue che l'assenza di HR o BR in una riga contenente campioni ECG o accelerometrici **non indica necessariamente un dato perso**: i canali hanno cadenze di aggiornamento differenti.

I dati COSMED, invece, sono prevalentemente organizzati **respiro per respiro**, quindi non secondo una frequenza di campionamento fissa identica a quella Equivital.

## 8. Qualità del segnale, artefatti e dati mancanti

### 8.1 Artefatti e valori anomali

Un **artefatto** è un'alterazione della misura che non rappresenta correttamente il fenomeno fisiologico osservato. Durante l'esercizio, il movimento della fascia toracica o un contatto imperfetto degli elettrodi possono disturbare l'ECG.

Possibili problemi includono:

- perdita di contatto degli elettrodi o della fascia;
- saturazione o rumore nel segnale ECG;
- disturbi dovuti al movimento;
- sensore respiratorio mal posizionato;
- campioni mancanti e interruzioni della registrazione;
- errori negli algoritmi che stimano HR, BR o altri parametri;
- timestamp duplicati, non monotoni o non coerenti.

È essenziale distinguere **valori fisiologicamente insoliti ma reali** da **misure non affidabili**. Un valore elevato durante uno sforzo non deve essere scartato soltanto perché distante dalla media; allo stesso modo, un valore plausibile non è necessariamente corretto.

### 8.2 Controlli di qualità

La valutazione dovrebbe combinare più verifiche:

1. **Disponibilità e copertura:** quantità di campioni presenti rispetto a quelli attesi.
2. **Plausibilità fisiologica:** identificazione di valori impossibili o fortemente sospetti, senza eliminare automaticamente risposte reali allo sforzo.
3. **Indicatori del dispositivo:** confidence, allarmi, segnalazioni di bassa qualità e problemi di contatto.
4. **Ispezione del segnale grezzo:** riconoscibilità dei picchi ECG, continuità dell'onda respiratoria, comportamento dell'accelerometro.
5. **Confronto con le misure di riferimento:** coerenza con COSMED/Polar H10 quando le grandezze sono confrontabili e correttamente sincronizzate.

### 8.3 Gestione dei valori mancanti

**Non esiste una strategia di imputazione universalmente valida.** Il trattamento dipende dal segnale, dalla causa della mancanza e dalla durata del tratto compromesso.

Per lacune brevi si può valutare un'interpolazione, **solo se giustificata** dalla dinamica della variabile e dalla finalità dell'analisi. Per lacune prolungate o segmenti con artefatti estesi può essere più corretto escludere il tratto, la feature o la finestra interessata.

L'interpolazione di una serie di HR non rende automaticamente validi gli IBI necessari per l'HRV; analogamente, non si devono inventare battiti o valutazioni Borg mancanti. Ogni intervento deve essere **tracciabile**, accompagnato da indicatori di copertura e, ove possibile, verificato con analisi di sensibilità.

## 9. Allineamento temporale: decisione conclusiva

La pipeline usa l'orario della giornata, ignorando la data esportata e gestendo il passaggio della mezzanotte. Per COSMED il riferimento è `Test Time + t`; per Equivital l'orario dei campioni. È necessario che i file appartengano alla stessa sessione.

La campagna diagnostica v6 ha confrontato le transizioni motorie con le fasi COSMED. Uno scarto osservato è `t_motorio - t_fase`, non necessariamente un errore di clock: può includere ritardi di attivazione manuale, movimento e rilevamento. La convenzione operativa applica l'offset ai riferimenti COSMED per collocarli nel tempo Equivital.

**Decisione concordata:** per i 19 soggetti standard si mantiene offset 0 s. I supervisori hanno ritenuto accettabili piccoli scarti legati all'attivazione manuale dei dispositivi. La sincronizzazione standard è terminata; non occorre ripetere la diagnostica o rigenerare i risultati per questo motivo. Non equivale a una certificazione strumentale al secondo.

Il campo storico `PROVVISORIO_NON_VALIDATO` è una stringa del codice legata a `offset_reviewed`, non una nuova decisione metodologica. Non modificarlo silenziosamente né interpretarlo come richiesta di riaprire la sincronizzazione. Gli offset operativi di S51 (+26610 s) e S18 (+3570 s) sono eccezioni individuali, non una revisione del gruppo standard.

## 10. Segmentazione temporale implementata

La pipeline trova il primo `EXERCISE` e il primo `RECOVERY` successivo; eventuali override configurati sostituiscono gli estremi. Se manca RECOVERY, senza override non produce finestre. La versione corrente richiede COSMED; in assenza di EXERCISE accetta entrambi gli override espliciti, come per S18.

Con durata D in secondi, `n = floor((D + 2)/180)`. Per i=0,...,n−1:

```text
a = start + 180*i
b = min(a + 180, end)
intervallo = [a,b)
```

Si mantiene solo un intervallo di almeno 178 s (tolleranza di 2 s presso il multiplo di 180). Non vengono inventati campioni. Le pause Pilot sono attualmente incluse nel tempo cronologico, con eventi annotati; non si sottraggono 75 s per pausa. La futura associazione Borg dovrà considerare gli istanti reali e la distinzione fra tempo attivo e trascorso.

Gli eventi con minuto disponibile sono collocati a `start + minute*60`; l'evento viene assegnato alla finestra semiaperta contenente quell'istante, non a tutte quelle interessate dalla sua durata. Eventi senza minuto restano annotazioni senza timestamp. Le lacune COSMED sono segnalate se intersecano la finestra, ma non eliminano automaticamente Equivital.

Il QC legge esclusivamente `finestre_3min.csv`: non crea finestre alternative. L'audit confronta identificativo, start, end e duration_s, rifiuta duplicati e differenze. Le 190 finestre standard sono state verificate senza differenze; le dieci finestre S17 sono state aggiunte dopo verifica individuale e controllo di integrità dell’audit complessivo. Le dieci finestre S20 sono state integrate con verifica esatta delle 200 precedenti. Le sette finestre S50 sono state integrate con verifica esatta delle 210 precedenti. S18 e S51 sono stati integrati con verifica esatta rispettivamente delle 217 e 227 finestre precedenti. Il numero dieci è un risultato del gruppo standard, di S17 e S20, non un vincolo da imporre ai casi anomali.

**S55:** l'annotazione di stop anticipato al minuto 24 coesiste con dieci finestre cronologiche; il COSMED registra pause 17:19:55–17:21:10 e 17:33:10–17:34:25, EXERCISE iniziale 17:10:55 e RECOVERY 17:42:28. La finestra 9 contiene l'evento nominale early_stop; nella 10 diminuiscono HR, BR e attività. Non è ancora dimostrato l'istante reale dello stop. Conservare le finestre attuali e risolvere l'interpretazione prima del labeling.


## 11. Estrazione delle feature

Una **feature** è una caratteristica numerica o categoriale che riassume un aspetto del segnale o del contesto sperimentale. In questo progetto le feature sono principalmente calcolate **all'interno di ciascuna finestra temporale**.

### 11.1 Statistiche descrittive

Per una variabile continua sufficientemente affidabile si possono considerare:

- **Media:** livello medio della variabile.
- **Mediana:** valore centrale, meno sensibile agli estremi rispetto alla media.
- **Deviazione standard:** dispersione dei valori attorno alla media.
- **Minimo e massimo:** estremi osservati dopo i controlli di qualità.
- **Variazione nel tempo:** differenza tra inizio e fine della finestra o pendenza stimata.
- **Copertura valida:** quota di campioni disponibili e ritenuti utilizzabili.

La media descrive il livello complessivo, mentre la deviazione standard permette di distinguere segnali con la stessa media ma differente variabilità. Le due statistiche forniscono quindi informazioni complementari.

### 11.2 Feature per famiglia di segnali

| Famiglia | Possibili feature | Precauzioni |
|---|---|---|
| Frequenza cardiaca | Media, mediana, deviazione standard, andamento | Escludere stime non affidabili |
| Frequenza respiratoria | Media, mediana, variabilità, andamento | Verificare confidence e qualità del segnale |
| IBI/HRV | IBI medi, RMSSD e altri indici appropriati | Richiedono intervalli cardiaci validati |
| Accelerazione | Intensità e variabilità del movimento, cambi di attività | Considerare postura, gravità, unità e filtraggio |
| Temperatura cutanea | Media e andamento | Non equivale alla temperatura interna |
| Contesto sperimentale | Fase, protocollo, carico, presenza di pause | Non confondere eventi nominali e osservati |
| Qualità | Percentuale di dati validi, numero di artefatti | Conservare la tracciabilità dei filtri |

Non è necessario includere tutte le feature possibili: la selezione va motivata in base alla disponibilità dei dati, alla qualità, alla rilevanza fisiologica e alla complessità del modello.

### 11.3 Evitare dipendenze da misure non disponibili

Se il modello finale deve funzionare **utilizzando soltanto Equivital**, le feature richieste in fase di inferenza devono essere ricavabili da Equivital o da altre informazioni realmente disponibili in quello scenario.

Le misure COSMED, come `VO2`, possono essere utilizzate per **validazione, confronto e analisi fisiologica**, ma non devono diventare ingressi indispensabili di un modello che si intende utilizzare senza COSMED. È possibile sviluppare separatamente un modello di confronto che impieghi anche le misure di laboratorio, purché l'obiettivo sia dichiarato.

## 12. Costruzione del dataset per la modellazione

Il risultato atteso della preparazione dei dati è una tabella in cui **ogni riga rappresenta una finestra temporale di un partecipante** e contiene:

- identificativo anonimo del partecipante;
- protocollo e intervallo temporale relativo;
- feature fisiologiche e di movimento;
- indicatori di qualità e copertura;
- eventuali eventi o pause presenti nella finestra;
- valore Borg associato, quando disponibile e temporalmente coerente.

La stima della Borg può essere affrontata come un problema di **regressione** su una scala numerica 0–10 o con altre formulazioni da valutare. La scelta del modello e delle metriche viene dopo la costruzione di un dataset affidabile.

Nella valutazione predittiva sarà importante **separare i partecipanti tra training e test**, evitando che finestre dello stesso soggetto siano distribuite in modo improprio tra i due insiemi. Occorre inoltre considerare le differenze tra Warfighter e Pilot.

## 13. Cautele metodologiche

Disponibilità, qualità, validità temporale e idoneità al modello sono proprietà distinte. Le decisioni operative e le attività ancora aperte sono raccolte nelle sezioni 18–23.

## 14. Glossario

| Termine | Definizione |
|---|---|
| **Artefatto** | Alterazione del segnale che non rappresenta fedelmente il fenomeno misurato |
| **Borg CR10** | Scala soggettiva 0–10 della fatica percepita; qui utilizzata per la fatica respiratoria |
| **BR (Equivital)** | *Breathing rate*, frequenza respiratoria |
| **BR (COSMED)** | *Breathing reserve*, riserva respiratoria; non equivale alla frequenza respiratoria |
| **ECG** | Elettrocardiogramma, registrazione dell'attività elettrica cardiaca |
| **Feature** | Caratteristica ricavata dai dati e utilizzabile in un'analisi o in un modello |
| **HR** | *Heart rate*, frequenza cardiaca |
| **HRV** | *Heart rate variability*, variabilità degli intervalli tra battiti |
| **IBI** | *Inter-beat interval*, intervallo temporale tra battiti consecutivi |
| **Offset** | Scarto tra riferimenti temporali di dispositivi diversi |
| **Raw data** | Dati grezzi acquisiti dai sensori |
| **Rf (COSMED)** | Frequenza respiratoria misurata nel sistema COSMED |
| **RMSSD** | Indice temporale della variabilità degli intervalli cardiaci |
| **SEM** | *Sensor Electronics Module*, modulo elettronico Equivital |
| **Sincronizzazione** | Allineamento temporale delle registrazioni provenienti da sistemi diversi |
| **Stroop** | Test cognitivo che valuta aspetti dell'attenzione e del controllo dell'interferenza |
| **Target** | Variabile che un modello supervisionato cerca di prevedere |
| **Timestamp** | Riferimento temporale associato a una misura |
| **Finestra temporale** | Intervallo definito in cui si raggruppano e analizzano i campioni |

## 15. Riferimenti

**Fonte principale:** *Equivital dataset description — CAPSARII project*, documento fornito con il dataset, 14 pagine. Le descrizioni dei dispositivi e delle variabili sono riportate nelle sezioni 2.1–2.4; i protocolli e le tempistiche nelle sezioni 3 e 4.

- Sito del progetto: <https://capsarii.deib.polimi.it/>
- **Warfighter:** protocollo nella Tabella 4 (p. 8), punti Borg nella Tabella 5 (p. 9), disponibilità acquisizioni nella Tabella 7 (p. 10).
- **Pilot:** protocollo nella Tabella 8 (p. 12), punti Borg nella Tabella 9 (p. 12), disponibilità acquisizioni nella Tabella 11 (p. 13).
- **Equivital:** elenco dei segnali e frequenze nominali nella Tabella 1 (pp. 3–4).
- **COSMED:** variabili e significato delle colonne nella Tabella 2 (pp. 4–6).

Le procedure implementate e i risultati di elaborazione sono descritti nelle sezioni 9–10 e 16–22; feature definitive e modellazione restano attività da completare. Questi risultati non provengono dal documento originario del dataset.


---

## 16. Architettura del progetto e input

```text
progetto/
├── config/
│   ├── partecipanti.csv
│   └── eventi.csv
├── data/SXX/                  # acquisizioni originali
├── diagnostics/              # S17, S18, S20, S50, S51
├── docs/doc.md
├── results/SXX/              # 24 soggetti: 19 standard + S17 + S20 + S50 + S18 + S51
│   └── quality_control/
├── results/qc_audit/matrici/
└── src/
    ├── pipeline.py
    ├── quality_control_v3.py
    ├── audit_quality_control.py
    ├── estrai_equivital_plot.py
    ├── plot_acquisizioni_complete_v3.py
    └── sync_diagnostics_v6.py
```

Backup completo `../progetto_BACKUP`; storico e risultati precedenti in `../progetto_ARCHIVIO`. Non utilizzare gli archivi come input operativo senza scelta esplicita.

`partecipanti.csv` contiene id, protocollo, stato Equivital/COSMED, note, nomi file, offset_seconds, offset_reviewed e override di inizio/fine. `eventi.csv` contiene id, minute_from_exercise_start, event, value, source. La pipeline corrente scopre i file nelle directory SXX mediante convenzioni di nome (`SXX(1).csv/xlsx`, `SXX(2).xlsx` o segmenti `SXXa/b.xlsx`); i nomi configurati nel CSV non pilotano direttamente la scoperta, nonostante l'help CLI. I file possono essere specificati da CLI per un singolo partecipante.

27 codici nella configurazione, 24 partecipanti con cartella dati secondo l'inventario precedente, 24 elaborati. S13, S15, S16 sono indicati con COSMED assente e non fanno parte dei 24 locali. Non corrisponde a una esclusione scientifica definitiva.

### 16.1 Inventario e annotazioni originali



| ID | Protocollo | Equivital | COSMED | Note originali |
|---|---|---|---|---|
| S01 | Warfighter | Yes | Yes | At t = 25 min respiratory Borg scale 10, so from t = 25 minutes to t = 30 min steepness was set at 3% with 3 km/h speed |
| S02 | Warfighter | Yes | Yes | Steepness 10% |
| S03 | Warfighter | Yes | Yes | Steepness 10% |
| S04 | Warfighter | Yes | Yes | Steepness 7% |
| S05 | Warfighter | Yes | Yes | Change of steepness from 7% to 10% at t = 18 minutes |
| S06 | Warfighter | Yes | Yes | Steepness 10% |
| S07 | Warfighter | Yes | Yes | Steepness 10% |
| S08 | Warfighter | Yes | Yes | Steepness 10% |
| S09 | Warfighter | Yes | Yes | At t = 16 min steepness was set from 10% to 5%. Stroop Test t0 not available |
| S10 | Warfighter | Yes | Yes | At t= 3 min steepness was set from 10% to 5%, at t = 15 min it was further decreased to 4% |
| S12 | Warfighter | Yes | Yes | Steepness 10% |
| S13 | Warfighter | Yes | No | Steepness 10% |
| S15 | Warfighter | Yes | No | At t = 15 min steepness was set from 10% to 7% |
| S16 | Warfighter | Yes | No | Steepness 10% |
| S17 | Warfighter | Yes | Partial | Steepness 10%. Two files for Quark CPET as there was a disconnection mid-acquisition |
| S18 | Warfighter | Partial | Yes | At t = 15 min steepness was set from 10% to 7%. Equivital starts recording later |
| S19 | Warfighter | Yes | Yes | Steepness 10% |
| S20 | Warfighter | Yes | Partial | At t = 21 min steepness was set from 10% to 7%. At t = 6.30 min the Quark CPET stopped, started again at t = 8 min, then stopped at t = 17 min (for this reasons you will find two files for Quark CPET) |
| S21 | Warfighter | Yes | Yes | Steepness 10% |
| S50 | Pilot | Yes | Yes | Test interrupted at t = 21 min due to excessive fatigue |
| S51 | Pilot | Yes | Yes |  |
| S52 | Pilot | Yes | Yes |  |
| S53 | Pilot | Yes | Yes |  |
| S54 | Pilot | Yes | Yes |  |
| S55 | Pilot | Yes | Yes | Test interrupted at t = 24 min due to excessive fatigue |
| S56 | Pilot | Yes | Yes |  |
| S57 | Pilot | Yes | Yes |  |

La configurazione operativa S17 contiene inoltre la nota sulla prosecuzione del protocollo e gli override sopra descritti; la tabella conserva le annotazioni originali.

## 17. Pipeline principale: funzionamento e output

### 17.1 Flusso

```mermaid
flowchart TD
 A[File originali e configurazioni] --> B[Importazione COSMED e fasi]
 A --> C[Importazione Equivital]
 B --> D[Estremi e finestre]
 C --> E[ACC 1 s e HR BR nominali 5 s]
 D --> F[Output pipeline]
 E --> F
 F --> G[Quality Control sulle finestre originali]
 A --> G
 G --> H[Audit e matrici]
 H --> I[Revisione anomalie e recupero segnali]
 I --> J[Feature e Borg: futuro]
```

- `read_cosmed_one`: legge foglio Data e metadati Test Time, interpreta t, phase e speed quando disponibile; propaga l'etichetta di fase nelle righe successive. `read_cosmed` concatena e ordina segmenti, rileva passaggi di fase o file.
- `cosmed_segments`: usa la mediana delle differenze positive per stimare la cadenza; lacune interne oltre max(10 s, 5 volte la cadenza) e separazioni tra file sono annotate. Nessuna interpolazione. La mancanza terminale è gestita separatamente dalla disponibilità COSMED nelle finestre con override.
- `equivital_rows`: lettura in streaming XLSX o CSV con separatore riconosciuto; `read_equivital` seleziona la fascia da 8 min prima dell'inizio a 8 min dopo la fine (fallback 35 min dall'inizio più 8 min se manca la fine).
- Accelerazione: per ogni campione con tre assi finiti, modulo `sqrt(ax²+ay²+az²)`; per ogni secondo media e deviazione standard di popolazione. `acc_std` descrive variabilità, non velocità. Il grafico globale usa mediana mobile centrata su 30 aggregati, minimo 15.
- HR/BR: conserva record se almeno una misura è finita, deduplica timestamp; il nome `hr_br_grezzi_5s.csv` si riferisce alla cadenza nominale, non a una nuova griglia interpolata di 5 s.
- `estimate_transitions`: diagnostica dei cambiamenti motori, non applica automaticamente la stima.
- `run_subject`: orchestrazione, override, eventi, segmentazione, statistiche preliminari e report.

Le medie preliminari pipeline utilizzano HR 35–220 bpm senza flag Y di bassa confidence o saturazione ECG, BR 4–70 rpm. Sono criteri preliminari distinti da quelli del QC (60–220 / >50). Non utilizzare queste medie come feature definitive senza revisione. Copertura preliminare HR/BR = min(1, n/(durata/5)); ACC = min(1, secondi osservati/durata); flag parziale se almeno una inferiore a 80%. Non è la copertura valida del QC.

### 17.2 Estremi ricostruiti e disponibilità COSMED

Gli override `exercise_start_override` e `exercise_end_override` sono orari nel riferimento Equivital. Per S17 entrambi sono impostati (15:26:05 e 15:56:10), offset 0 s; le etichette COSMED originali restano inalterate. Per S20 solo la fine è ricostruita (12:09:30), con inizio COSMED 11:38:45 e offset 0 s. Per S50 solo la fine è ricostruita (16:57:24), con inizio COSMED 16:36:24 e offset 0 s. Quando almeno un override è presente, la pipeline valuta ciascuna finestra nel riferimento COSMED (sottraendo l’offset configurato) e aggiunge:

| Campo | Significato |
|---|---|
| `cosmed_n_samples` | Numero di record COSMED nella finestra semiaperta |
| `cosmed_availability` | ASSENTE se nessun record; PARZIALE se esistono record ma la finestra supera gli estremi acquisiti o interseca una lacuna; PRESENTE altrimenti |
| `cosmed_gap_overlap` | Intersezione con lacune o superamento degli estremi acquisiti |
| `exercise_start_source`, `exercise_end_source` | OVERRIDE oppure COSMED, separatamente per i due estremi |

La classificazione PRESENTE non certifica la qualità dei campioni. Non si comprimono i tempi e non si interpolano le lacune. Senza override resta la logica standard. Per S18 senza EXERCISE sono richiesti entrambi gli override espliciti.

### 17.3 Output ordinari

| File | Contenuto |
|---|---|
| `transizioni_fasi.csv` | Fasi COSMED e riferimenti nominali Equivital |
| `finestre_3min.csv` | Identificativo, estremi, durata, eventi, gap, statistiche preliminari |
| `accelerazione_1s.csv` | Aggregati accelerometrici |
| `hr_br_grezzi_5s.csv` | Record HR/BR e flag |
| `cosmed_temporale.csv` | Cronologia COSMED |
| `report.txt` | Resoconto elaborazione |
| `diagnostica_accelerometro.png` | Attività e transizioni |

`--detailed-outputs` aggiunge `segmenti_cosmed.csv`, `copertura_equivital.csv`, `stima_transizioni.csv`, `stima_offset.txt`, `eventi_allineati.csv` quando pertinenti. `--v6-diagnostics` abilita diagnostica completa opzionale; `--skip-v6-diagnostics` è compatibilità. La riduzione delle esportazioni non rimuove i calcoli necessari.

## 18. Quality Control: metodologia implementata

Il QC rilegge le acquisizioni originali, non solo i CSV preliminari filtrati; calcola riepiloghi sull'intera acquisizione e metriche sulle finestre della pipeline. Non corregge, interpola o elimina dati originali. HR/BR condividono la serie di record in cui almeno una misura è finita; il conteggio osservato non equivale alla disponibilità individuale del canale.

| Segnale | INVALID | SUSPECT | Limiti |
|---|---|---|---|
| HR | mancante/non numerico, ≤0 | 0<HR<60, HR>220 bpm, low HR confidence, ECG saturation | nessuna conferma ECG ancora |
| BR | mancante/non numerico, ≤0 | BR>50 rpm, low BR confidence | 12–16 a riposo e 30–40 durante sforzo sono riferimenti discussi, non filtri attivi |
| VO2, VCO2, VE | mancante/non numerico, ≤0 | picco isolato | unità originali da verificare; nessun QC COSMED HR/Rf in questa versione |
| ACC | assenza campioni nell'aggregato | nessun controllo fisico avanzato attivo | assi finiti e disponibilità a 1 s, non saturazione o qualità biomeccanica |

VALID significa assenza dei flag implementati, non verità fisiologica. INVALID prevale su SUSPECT. Confidence numerica conservata, ma non sogliata numericamente; flag testuali riconosciuti dal codice. I limiti HR 60/220 sono inclusivi; BR=50 non è sospetto per la sola soglia. I controlli sui salti HR/BR sono opzionali e disabilitati per default. Il QC COSMED segnala un picco se il residuo rispetto alla media dei due vicini supera sia 25% del centro sia `6*(differenza assoluta dei vicini + 0.05*centro)`, con distanze positive ≤10 s e valori positivi. Non modifica i campioni.

### 18.1 Conteggi e coperture

Sia N il numero di righe osservate, V/S/I i conteggi VALID/SUSPECT/INVALID, A il numero di valori numerici finiti del canale. V+S+I=N; n_missing=N−A. Le ragioni possono sovrapporsi. Le righe completamente assenti non sono comprese in N.

La cadenza dt è la mediana delle differenze positive tra timestamp distinti della sorgente, limitate a 30 s per HR/BR e 10 s per COSMED. Per ogni intervallo di durata D:

```text
E = round(D/dt)                         # campioni attesi approssimativi
valid_pct_observed = 100*V/N
observed_coverage = 100*min(1, timestamp distinti osservati/E)
available_coverage = 100*min(1, timestamp distinti con valore finito/E)
valid_coverage = 100*min(1, timestamp distinti VALID/E)
missing_slots = max(0, E - timestamp distinti osservati)
ACC_coverage = 100*min(1, secondi osservati/D)
```

Denominatori non disponibili producono NaN, non zero. Il conteggio di timestamp distinti impedisce ai duplicati di aumentare la copertura oltre il dovuto. Con 180 s e dt=5 s, E=36; se 36 record sono presenti ma tutti sospetti, copertura osservata 100% e valida 0%. COSMED è breath-by-breath: la stima E non è un numero hardware fisso; basse coperture possono riflettere la variabilità respiratoria, non solo perdite. L'implementazione attuale distingue disponibilità finita ma `apply_qc` non marca esplicitamente tutti gli infiniti come invalidi: caso limite da considerare prima delle feature definitive.

### 18.2 Output QC

`qc_summary.csv` riassume l'intera acquisizione per segnale; `qc_finestre_3min.csv` contiene 127 colonne per il gruppo standard; per i casi con disponibilità COSMED esplicita sono aggiunti campi temporali. Per ciascuno dei cinque segnali HR, BR, VO2, VCO2, VE comprende 14 campi di disponibilità e motivazione: n_available, n_missing, available_coverage_pct_approx, n_missing_slots_approx e dieci conteggi `n_reason_*` (above_reference, below_reference, above_exercise_reference, low_hr_confidence, low_br_confidence, ecg_saturation, missing_or_non_numeric, non_positive, abrupt_change_review, isolated_spike_review).

`qc_hr_br_da_verificare.csv` contiene i record problematici dentro le finestre, con timestamp, numero finestra, misure, stati e ragioni; sarà la base per recuperare il tracciato ECG nella fase successiva. `qc_report.txt` descrive soglie e limitazioni. Con `--detailed-outputs` vengono salvati i CSV completi per ACC, HR/BR, COSMED e segmenti; `--plots` produce il grafico QC. Se mancano finestre pipeline, il QC rimuove il precedente file di finestre per evitare riuso obsoleto.

### 18.3 Acquisizioni COSMED incomplete

Il QC conserva `pipeline_cosmed_gap_overlap` e, quando la pipeline fornisce `cosmed_availability`, conserva anche il gap rilevato autonomamente in `cosmed_gap_overlap_internal`. Il campo finale `cosmed_gap_overlap` combina il gap interno con disponibilità diversa da PRESENTE. Le coperture stimate e i conteggi dei campioni non sono modificati. I risultati Equivital restano indipendenti dalle lacune COSMED. I CSV standard già prodotti restano utilizzabili senza rigenerazione.

## 19. Audit generale e matrici

L'audit usa i risultati QC, verifica l'identità delle finestre e produce un profilo per ogni finestra. Un segnale HR/BR/COSMED è CANDIDATE con almeno cinque record osservati e copertura valida ≥80%; altrimenti NO_DATA o REVIEW secondo disponibilità. ACC usa la copertura ≥80%. Sono soglie esplorative modificabili da CLI, non approvazione finale.

Per VO2, VCO2 e VE, quando la disponibilità è esplicita, l’audit applica inoltre:

| Disponibilità | Screening |
|---|---|
| PRESENTE | Criteri QC ordinari |
| PARZIALE | REVIEW_PARTIAL_ACQUISITION se lo screening ordinario non è NO_DATA; altrimenti NO_DATA |
| ASSENTE | NO_DATA; se lo screening ordinario indica dati, REVIEW_AVAILABILITY_CONFLICT e avviso |

Il campo `temporal_review` aggiunge `COSMED_GAP_OVERLAP` alle finestre interessate. Nessuna di queste categorie modifica lo screening HR/BR/ACC. Le matrici di copertura mostrano percentuali, non necessariamente la classificazione finale COSMED: una finestra parziale può avere copertura stimata elevata.

| Output | Significato |
|---|---|
| `audit_finestre.csv` | 237 righe: QC e classificazioni, inclusi campi specifici delle acquisizioni incomplete |
| `audit_soggetti.csv` | Totali per partecipante |
| `audit_segnali.csv` | Riepiloghi di acquisizione intera |
| `audit_motivazioni_finestre.csv` | Conteggi ragioni HR/BR per finestra |
| `audit_report.txt`, `audit_avvisi.txt` | Resoconto e avvisi |
| `matrici/copertura_soggetti.csv` | Medie delle coperture per soggetto |
| `matrici/copertura_*.png` | Coperture per segnale e soggetto |
| `matrici/qualita_HR.png` | Composizione degli stati HR |
| `matrici/motivazioni_HR_BR.png` | Motivi di sospetto/invalidità |

`--include-reasons` è un'opzione distinta: legge i CSV dettagliati HR/BR per audit sull'intera acquisizione. Il messaggio `Audit motivazioni HR/BR richiesto: False` non significa che manchino i conteggi per finestra, già prodotti di default.

## 20. Risultati numerici aggiornati

Fonte: audit standard, CSV individuali S17, S20, S50 e S18, log QC S51 e log dell’audit complessivo. 24 soggetti, 237 finestre, 0 esplorative, 0 avvisi; nessuna finestra approvata per Borg perché il labeling non è valutato. Tutte le 237 finestre superano lo screening ACC; ciò non implica qualità completa del segnale.



| Segnale | Candidate | Copertura valida insufficiente | Acquisizione parziale | Dati assenti | % candidate |
|---|---:|---:|---:|---:|---:|
| HR | 122 | 115 | 0 | 0 | 51,48% |
| BR | 217 | 20 | 0 | 0 | 91,56% |
| ACC | 237 | 0 | 0 | 0 | 100,00% |
| VO2 | 172 | 45 | 12 | 8 | 72,57% |
| VCO2 | 172 | 45 | 12 | 8 | 72,57% |
| VE | 172 | 45 | 12 | 8 | 72,57% |

| Profilo esclusivo | Finestre | Percentuale |
|---|---:|---:|
| HR_BR_ACC_CANDIDATE | 110 | 46,41% |
| BR_ACC_ONLY_CANDIDATE | 107 | 45,15% |
| ACC_ONLY_CANDIDATE | 8 | 3,38% |
| HR_ACC_ONLY_CANDIDATE | 12 | 5,06% |

### 20.1 Copertura media per soggetto (%)

**Nota:** la tabella conserva i 23 soggetti precedenti; i valori dettagliati S51 non disponibili nel log condiviso non sono stimati. Consultare i CSV e le matrici ufficiali aggiornati per la riga S51.

Media delle coperture delle finestre ponderata per durata (escludendo valori mancanti), non percentuale di campioni dell’intera registrazione. ACC indica disponibilità, gli altri segnali copertura valida.

|     |    HR |    BR |   ACC |   VO2 |   VCO2 |   VE |
|:----|------:|------:|------:|------:|-------:|-----:|
| S01 |   0   |  99.7 |   100 |  99.6 |   99.6 | 99.6 |
| S02 |   0   | 100   |   100 |  98.6 |   98.6 | 98.6 |
| S03 |  99.2 | 100   |   100 |  98.7 |   98.8 | 98.8 |
| S04 |   0   |  99.7 |   100 |  70.8 |   70.7 | 70.5 |
| S05 | 100   | 100   |   100 |  96.3 |   96.3 | 96.3 |
| S06 |  96.9 | 100   |   100 |  99.6 |   99.6 | 99.2 |
| S07 |   0   |  70.3 |   100 |  74.5 |   74.4 | 74.1 |
| S08 |   3.9 | 100   |   100 |  99.4 |   99.4 | 99.4 |
| S09 |   0   |  91.7 |   100 |  71.4 |   71.4 | 71.4 |
| S10 |   0   |  95   |   100 |  82.1 |   82.1 | 82.2 |
| S12 |  56.1 | 100   |   100 |  91.8 |   91.8 | 91.8 |
| S17 | 100 | 100 | 100 | 58.2 | 58.2 | 58.2 |
| S18 | 29.2 | 92.3 | 100.0 | 98.3 | 98.2 | 98.2 |
| S19 |  65.5 |  99.7 |   100 |  98.9 |   98.9 | 98.9 |
| S20 | 75.3 | 100 | 100 | 43.8 | 43.8 | 43.8 |
| S21 |  88   |  52.5 |   100 |  65.5 |   65.5 | 65.5 |
| S50 | 3.6 | 100 | 100 | 96.2 | 96.2 | 96.3 |
| S52 | 100   | 100   |   100 |  99.8 |   99.9 | 99.8 |
| S53 |  99.7 | 100   |   100 |  84.8 |   84.9 | 84.9 |
| S54 |  99.7 | 100   |   100 |  93.4 |   93.4 | 93.4 |
| S55 |  98.3 |  97.5 |   100 |  99.8 |   99.8 | 99.8 |
| S56 |  12.2 |  98.3 |   100 |  93.4 |   93.2 | 93.3 |
| S57 |  67.2 | 100   |   100 |  92.6 |   92.4 | 92.6 |

### 20.2 Conteggio finestre candidate per soggetto

| subject   |   n_windows |   n_hr_candidate |   n_br_candidate |   n_hr_br_acc_candidate |   n_br_acc_only_candidate |
|:----------|------------:|-----------------:|-----------------:|------------------------:|--------------------------:|
| S01       |          10 |                0 |               10 |                       0 |                        10 |
| S02       |          10 |                0 |               10 |                       0 |                        10 |
| S03       |          10 |               10 |               10 |                      10 |                         0 |
| S04       |          10 |                0 |               10 |                       0 |                        10 |
| S05       |          10 |               10 |               10 |                      10 |                         0 |
| S06       |          10 |               10 |               10 |                      10 |                         0 |
| S07       |          10 |                0 |                6 |                       0 |                         6 |
| S08       |          10 |                0 |               10 |                       0 |                        10 |
| S09       |          10 |                0 |                8 |                       0 |                         8 |
| S10       |          10 |                0 |               10 |                       0 |                        10 |
| S12       |          10 |                5 |               10 |                       5 |                         5 |
| S17 | 10 | 10 | 10 | 10 | 0 |
| S18 | 10 | 1 | 8 | 1 | 7 |
| S19       |          10 |                5 |               10 |                       5 |                         5 |
| S20 | 10 | 7 | 10 | 7 | 3 |
| S21       |          10 |                8 |                5 |                       3 |                         2 |
| S50 | 7 | 0 | 7 | 0 | 7 |
| S51 | 10 | 10 | 4 | 4 | 0 |
| S52       |          10 |               10 |               10 |                      10 |                         0 |
| S53       |          10 |               10 |               10 |                      10 |                         0 |
| S54       |          10 |               10 |               10 |                      10 |                         0 |
| S55       |          10 |               10 |                9 |                       9 |                         0 |
| S56       |          10 |                0 |               10 |                       0 |                        10 |
| S57       |          10 |                6 |               10 |                       6 |                         4 |

### 20.3 Matrice HR per finestra (%)

**Nota:** la tabella conserva i 23 soggetti precedenti; i valori dettagliati S51 non disponibili nel log condiviso non sono stimati. Consultare i CSV e le matrici ufficiali aggiornati per la riga S51.

| subject   |     1 |     2 |     3 |     4 |     5 |     6 |     7 |     8 |   9 |    10 |
|:----------|------:|------:|------:|------:|------:|------:|------:|------:|----:|------:|
| S01       |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0 |   0   |
| S02       |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0 |   0   |
| S03       | 100   | 100   | 100   |  94.4 |  97.2 | 100   | 100   | 100   | 100 | 100   |
| S04       |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0 |   0   |
| S05       | 100   | 100   | 100   | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S06       | 100   | 100   | 100   |  86.1 |  83.3 | 100   | 100   | 100   | 100 | 100   |
| S07       |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0 |   0   |
| S08       |   0   |   0   |   0   |   0   |   0   |   0   |   5.6 |   0   |   0 |  33.3 |
| S09       |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0 |   0   |
| S10       |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0   |   0 |   0   |
| S12       |   0   |   0   |   0   |   0   | 100   |  77.8 | 100   |  83.3 | 100 | 100   |
| S17 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| S18 | 100 | 75 | 75 | 30.56 | 8.33 | 0 | 0 | 0 | 0 | 2.78 |
| S19       |   0   |  33.3 |  22.2 |  50   |  88.9 |  88.9 |  75   | 100   | 100 |  97.2 |
| S20 | 0 | 0 | 52.8 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| S21       |   8.3 |  75   | 100   |  97.2 | 100   | 100   | 100   | 100   | 100 | 100   |
| S50 | 0 | 0 | 0 | 25 | 0 | 0 | 0 | — | — | — |
| S52       | 100   | 100   | 100   | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S53       | 100   | 100   | 100   |  97.2 | 100   | 100   | 100   | 100   | 100 | 100   |
| S54       | 100   | 100   | 100   |  97.2 | 100   | 100   | 100   | 100   | 100 | 100   |
| S55       | 100   | 100   | 100   | 100   | 100   | 100   | 100   |  83.3 | 100 | 100   |
| S56       |   0   |   0   |   0   |  16.7 |  36.1 |  38.9 |   0   |  30.6 |   0 |   0   |
| S57       |   0   |  38.9 |  22.2 |  19.4 | 100   | 100   | 100   |  97.2 | 100 |  94.4 |

### 20.4 Matrice BR per finestra (%)

**Nota:** la tabella conserva i 23 soggetti precedenti; i valori dettagliati S51 non disponibili nel log condiviso non sono stimati. Consultare i CSV e le matrici ufficiali aggiornati per la riga S51.

| subject   |   1 |     2 |   3 |     4 |     5 |     6 |     7 |     8 |   9 |    10 |
|:----------|----:|------:|----:|------:|------:|------:|------:|------:|----:|------:|
| S01       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 |  97.2 |
| S02       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S03       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S04       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 |  97.2 |
| S05       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S06       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S07       | 100 | 100   | 100 | 100   | 100   | 100   |  66.7 |  36.1 |   0 |   0   |
| S08       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S09       | 100 | 100   | 100 | 100   | 100   | 100   | 100   |  41.7 |  75 | 100   |
| S10       | 100 | 100   | 100 | 100   |  86.1 |  97.2 | 100   |  83.3 | 100 |  83.3 |
| S12       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S17 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| S18 | 100 | 100 | 100 | 88.89 | 77.78 | 100 | 100 | 100 | 100 | 55.56 |
| S19       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 |  97.2 |
| S20 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| S21       | 100 |  91.7 | 100 | 100   | 100   |  11.1 |   0   |   0   |   0 |  22.2 |
| S50 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | — | — | — |
| S52       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S53       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S54       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |
| S55       | 100 | 100   | 100 | 100   | 100   | 100   | 100   |  75   | 100 | 100   |
| S56       | 100 | 100   | 100 |  97.2 |  86.1 | 100   | 100   | 100   | 100 | 100   |
| S57       | 100 | 100   | 100 | 100   | 100   | 100   | 100   | 100   | 100 | 100   |

### 20.5 Ragioni HR/BR nelle finestre

**Nota:** la tabella conserva i 23 soggetti precedenti; i valori dettagliati S51 non disponibili nel log condiviso non sono stimati. Consultare i CSV e le matrici ufficiali aggiornati per la riga S51.

Conteggi non esclusivi. Le colonne riportano le ragioni effettivamente osservate nell’archivio.

| subject   |   hr above_reference |   hr below_reference |   hr low_hr_confidence |   hr ecg_saturation |   hr non_positive |   br above_exercise_reference |   br low_br_confidence |
|:----------|---------------------:|---------------------:|-----------------------:|--------------------:|------------------:|------------------------------:|-----------------------:|
| S01       |                   96 |                    0 |                    359 |                 359 |                 0 |                             0 |                      0 |
| S02       |                   49 |                   11 |                    360 |                 360 |                 0 |                             0 |                      0 |
| S03       |                    0 |                    0 |                      3 |                   0 |                 0 |                             0 |                      0 |
| S04       |                   10 |                    2 |                    359 |                 337 |                 0 |                             0 |                      0 |
| S05       |                    0 |                    0 |                      0 |                   0 |                 0 |                             0 |                      0 |
| S06       |                    0 |                    0 |                      3 |                   8 |                 0 |                             0 |                      0 |
| S07       |                    6 |                    1 |                    360 |                 228 |                 0 |                           107 |                      0 |
| S08       |                    0 |                    6 |                    120 |                 103 |               207 |                             0 |                      0 |
| S09       |                   10 |                   26 |                    291 |                 238 |               106 |                            30 |                      0 |
| S10       |                   25 |                    2 |                    360 |                 360 |                 0 |                            18 |                      0 |
| S12       |                    1 |                    1 |                     27 |                  13 |               126 |                             0 |                      0 |
| S17 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| S18 | 0 | 7 | 255 | 0 | 0 | 16 | 12 |
| S19       |                    3 |                    2 |                    102 |                  40 |                18 |                             0 |                      0 |
| S20 | 4 | 2 | 89 | 80 | 0 | 0 | 0 |
| S21       |                    8 |                    1 |                      3 |                  21 |                18 |                             0 |                    171 |
| S50 | 26 | 3 | 240 | 212 | 0 | 0 | 0 |
| S52       |                    0 |                    0 |                      0 |                   0 |                 0 |                             0 |                      0 |
| S53       |                    0 |                    1 |                      0 |                   0 |                 0 |                             0 |                      0 |
| S54       |                    0 |                    0 |                      0 |                   1 |                 0 |                             0 |                      0 |
| S55       |                    2 |                    0 |                      6 |                   0 |                 0 |                             9 |                      0 |
| S56       |                   17 |                    1 |                    202 |                  70 |               110 |                             0 |                      6 |
| S57       |                   20 |                    0 |                     42 |                  28 |                77 |                             0 |                      0 |

S01 e S02 hanno tutti i record HR con low confidence e saturazione ECG; S04, S07 e S10 mostrano anch'essi low confidence su tutti i record HR delle finestre. Non sono acquisizioni HR assenti. S08, S09, S12, S19, S21, S56 e S57 presentano anche valori non positivi HR. S07 e S09 mostrano BR oltre 50, S21 soprattutto flag low BR confidence. La revisione ECG dovrà distinguere saturazione reale, artefatti e stime algoritmiche sbagliate. Non sostituire HR con COSMED nel modello wearable senza dichiarare la differenza di scenario.

### 20.6 Grafici generati automaticamente

I link sono relativi a `docs/doc.md` nel progetto, non copie incorporate nel Markdown.

![Copertura per soggetto](../results/qc_audit/matrici/copertura_soggetti.png)

![Matrice HR](../results/qc_audit/matrici/copertura_HR.png)

![Matrice BR](../results/qc_audit/matrici/copertura_BR.png)

![Matrice ACC](../results/qc_audit/matrici/copertura_ACC.png)

![Matrice VO2](../results/qc_audit/matrici/copertura_VO2.png)

![Matrice VCO2](../results/qc_audit/matrici/copertura_VCO2.png)

![Matrice VE](../results/qc_audit/matrici/copertura_VE.png)

![Qualità HR](../results/qc_audit/matrici/qualita_HR.png)

![Motivazioni HR/BR](../results/qc_audit/matrici/motivazioni_HR_BR.png)

## 21. Registro delle anomalie e piano di recupero

Le anomalie seguenti sono distinte dal QC standard. S17, S20, S50, S18 e S51 sono integrati. Le indicazioni di Valeria sono riportate dallo scambio email condiviso; gli orari approssimativi sono letture grafiche già discusse, non nuovi estremi validati.

| Soggetto | Anomalia | Indicazione supervisore | Stato e strategia |
|---|---|---|---|
| S17 | Due file COSMED, perdita finale | Ulteriore disconnessione indipendente dalla prima | Recuperato: estremi Equivital, 10 finestre, COSMED classificato per disponibilità |
| S18 | Phase inutilizzabile, registrazione Equivital tardiva e disallineamento apparente | Ricostruire fasi altrimenti e mostrare metodo | Recuperato: fasi da ACC, offset +3570 s, 10 finestre |
| S20 | Lacune COSMED e perdita della parte finale | Recuperare segmenti utili; per fatica usare Equivital | Recuperato: 10 finestre wearable, 6 COSMED parziali e 4 assenti |
| S50 | Stop a minuto 21 per fatica; RECOVERY assente | Non trattato nella risposta email | Recuperato: 7 finestre, tutte COSMED presenti; HR da revisionare |
| S51 | Orari discordanti di circa 7 ore | Cercare corrispondenza delle valli | Recuperato: offset operativo +26610 s, 10 finestre |

### 21.1 S17 — recupero completato

Warfighter, pendenza 10%. COSMED a 15:22:29–15:25:05, b 15:26:41–15:43:32; distanza fra file 96 s. La seconda disconnessione ha comportato la perdita della parte finale dell’esercizio e del recovery. Il protocollo è proseguito durante la prima disconnessione; REST iniziale di S17b non rappresenta un riposo reale, secondo le informazioni sperimentali condivise. Per questo caso Equivital è il riferimento adottato per gli estremi, ricostruiti dall’andamento accelerometrico con supporto HR/BR. Non è stato applicato un offset.

| Parametro | Valore |
|---|---|
| Inizio nominale COSMED | 15:26:53 |
| Fine nominale COSMED | Non disponibile |
| Inizio adottato Equivital | 15:26:05 |
| Fine adottata Equivital | 15:56:10 |
| Durata | 1805 s |
| Finestre | 10 × 180 s, ultima fine 15:56:05 |
| HR e BR validi nelle finestre | 360/360 ciascuno |
| ACC disponibile | 1800/1800 s |
| COSMED | 581 record nelle finestre |

| Finestra | Inizio | Fine | Record COSMED | Disponibilità | Screening COSMED (tutti e tre i segnali) |
|---|---|---|---:|---|---|
| 1 | 15:26:05 | 15:29:05 | 75 | PARZIALE | REVIEW_PARTIAL_ACQUISITION |
| 2 | 15:29:05 | 15:32:05 | 99 | PRESENTE | CANDIDATE |
| 3 | 15:32:05 | 15:35:05 | 101 | PRESENTE | CANDIDATE |
| 4 | 15:35:05 | 15:38:05 | 104 | PRESENTE | CANDIDATE |
| 5 | 15:38:05 | 15:41:05 | 108 | PRESENTE | CANDIDATE |
| 6 | 15:41:05 | 15:44:05 | 94 | PARZIALE | REVIEW_PARTIAL_ACQUISITION |
| 7 | 15:44:05 | 15:47:05 | 0 | ASSENTE | NO_DATA |
| 8 | 15:47:05 | 15:50:05 | 0 | ASSENTE | NO_DATA |
| 9 | 15:50:05 | 15:53:05 | 0 | ASSENTE | NO_DATA |
| 10 | 15:53:05 | 15:56:05 | 0 | ASSENTE | NO_DATA |

Tutte le finestre hanno profilo HR_BR_ACC_CANDIDATE. VO2 e VCO2 hanno 578/581 campioni validi ciascuno; VE 579/581. F6 è parziale anche se la stima di copertura è elevata: il campionamento breath-by-breath non misura direttamente la continuità temporale. Nessuna imputazione o modifica dei dati originali. S17 è presente in `results/S17/` e nell’audit ufficiale; l’idoneità per Borg/ML resta da valutare.

### 21.2 S20 — recupero completato

Warfighter, pendenza 10%, ridotta al 7% al minuto 21 secondo le note originali. COSMED a 11:35:13–11:43:54, b 11:48:40–11:57:24. Distanze fra campioni ai bordi delle lacune: 65 s (11:39:25–11:40:30), 286 s (11:43:54–11:48:40), 102 s (11:52:56–11:54:38). L'attività Equivital prosegue fino alla transizione adottata alle 12:09:30 secondo la revisione grafica. Non colmare le lacune e non confondere distanza fra campioni con esatta durata di mancata acquisizione.

Le distanze osservate non coincidono con i circa 90 s della disconnessione annotata. Le etichette REST/WARMUP al riavvio sono interpretate come possibili effetti del riavvio, non come pause confermate. Nessuna modifica delle etichette originali. L'inizio COSMED 11:38:45 è coerente con la transizione motoria; fine nominale COSMED assente. Fine Equivital ricostruita manualmente 12:09:30. Durata 1845 s, dieci finestre da 180 s, residuo 45 s non incluso. Offset 0 s; stima diagnostica −1,5 s (MAD 1,5 s, range 3 s, due transizioni) non applicata né validata.

| Finestra | Inizio | Fine | Record COSMED | Disponibilità | HR validi / 36 | Screening COSMED |
|---|---|---|---:|---|---:|---|
| 1 | 11:38:45 | 11:41:45 | 57 | PARZIALE | 0 | REVIEW_PARTIAL_ACQUISITION |
| 2 | 11:41:45 | 11:44:45 | 70 | PARZIALE | 0 | REVIEW_PARTIAL_ACQUISITION |
| 3 | 11:44:45 | 11:47:45 | 0 | ASSENTE | 19 | NO_DATA |
| 4 | 11:47:45 | 11:50:45 | 77 | PARZIALE | 36 | REVIEW_PARTIAL_ACQUISITION |
| 5 | 11:50:45 | 11:53:45 | 83 | PARZIALE | 36 | REVIEW_PARTIAL_ACQUISITION |
| 6 | 11:53:45 | 11:56:45 | 80 | PARZIALE | 36 | REVIEW_PARTIAL_ACQUISITION |
| 7 | 11:56:45 | 11:59:45 | 27 | PARZIALE | 36 | REVIEW_PARTIAL_ACQUISITION |
| 8 | 11:59:45 | 12:02:45 | 0 | ASSENTE | 36 | NO_DATA |
| 9 | 12:02:45 | 12:05:45 | 0 | ASSENTE | 36 | NO_DATA |
| 10 | 12:05:45 | 12:08:45 | 0 | ASSENTE | 36 | NO_DATA |

BR: 360/360 validi; ACC: 1800/1800 secondi disponibili. HR: 271/360 validi, 89 sospetti, nessun invalido nelle finestre. F1–F3 richiedono revisione HR; F4–F10 sono candidate HR+BR+ACC. Tutti gli 89 sospetti presentano low HR confidence, 80 anche ECG saturation, 4 HR >220 e 2 HR positivo <60; ragioni sovrapposte. La recuperabilità ECG non è ancora dimostrata. Tutti i 394 record COSMED nelle finestre sono validi per VO2, VCO2 e VE, ma nessuna finestra è temporalmente completa; F4–F6 superano l'80% di copertura stimata senza diventare candidate COSMED.

| Segnale (intera acquisizione) | Osservati | Validi | Sospetti | Invalidi |
|---|---:|---:|---:|---:|
| HR | 944 | 391 | 333 | 220 |
| BR | 944 | 897 | 9 | 38 |
| VO2 | 467 | 465 | 2 | 0 |
| VCO2 | 467 | 467 | 0 | 0 |
| VE | 467 | 467 | 0 | 0 |
| ACC (1 s) | 4726 | 4726 | 0 | 0 |

S20 è integrato in `results/S20/` e nell'audit ufficiale senza modifiche ulteriori agli script. Nessuna imputazione. Le 200 finestre precedenti sono rimaste identiche nelle colonne confrontate. Nessuna approvazione Borg/ML.

### 21.3 S50 — recupero completato

Protocollo Pilot interrotto per eccessiva fatica a t=21 min. COSMED termina alle 16:57:29 ancora in EXERCISE, senza RECOVERY. L’inizio COSMED è 16:36:24; la riduzione sostenuta della variabilità accelerometrica intorno alle 16:57:20–30 e le note sperimentali supportano la fine ricostruita alle 16:57:24 (21 minuti cronologici). La prima pausa Stroop è 16:45:25–16:46:39 (74 s); durata attiva nominale 1186 s. Il risultato Stroop t21 conferma l’esecuzione, non l’orario esatto rispetto al recupero.

Configurazione: `exercise_end_override=16:57:24`, offset 0 s, `offset_reviewed=no`; inizio COSMED, fine OVERRIDE. Nessuna modifica agli script o alle etichette originali. Stato sincronizzazione PROVVISORIO_NON_VALIDATO; stima diagnostica −6 s, range 18 s, non applicata.

| Finestra | Inizio | Fine | Campioni COSMED | Disponibilità |
|---|---|---|---:|---|
| 1 | 16:36:24.000 | 16:39:24.000 | 80 | PRESENTE |
| 2 | 16:39:24.000 | 16:42:24.000 | 85 | PRESENTE |
| 3 | 16:42:24.000 | 16:45:24.000 | 87 | PRESENTE |
| 4 | 16:45:24.000 | 16:48:24.000 | 85 | PRESENTE |
| 5 | 16:48:24.000 | 16:51:24.000 | 101 | PRESENTE |
| 6 | 16:51:24.000 | 16:54:24.000 | 110 | PRESENTE |
| 7 | 16:54:24.000 | 16:57:24.000 | 111 | PRESENTE |

Sette finestre da 180 s, nessun gap COSMED rilevato, nessuna finestra Equivital parziale. F4 contiene la prima pausa; t21 coincide nominalmente con l’estremo destro escluso dell’ultima finestra. F8–F10 non esistono.

| Segnale | Osservati nelle finestre | Validi | Sospetti | Invalidi |
|---|---:|---:|---:|---:|
| HR | 252 | 9 | 243 | 0 |
| BR | 252 | 252 | 0 | 0 |
| VO2 | 659 | 655 | 4 | 0 |
| VCO2 | 659 | 655 | 4 | 0 |
| VE | 659 | 657 | 2 | 0 |
| ACC (1 s) | 1260 | 1260 | 0 | 0 |

HR: 9/252 validi (3,57%); 240 low confidence, 212 saturazione ECG, 26 sopra riferimento, 3 sotto riferimento positivo (ragioni sovrapponibili). Tutte le finestre HR richiedono revisione; BR, ACC e i tre segnali COSMED sono candidati in tutte e sette. ACC indica copertura, non qualità fisica. Profilo BR_ACC_ONLY_CANDIDATE per tutte le finestre. Nessuna imputazione; recuperabilità HR da ECG da valutare.

S50 integrato in `results/S50/`; audit ufficiale 22 soggetti, 217 finestre. Verifica esatta delle 210 precedenti riuscita. Nessuna approvazione Borg/ML.

### 21.4 S18 — fasi ricostruite e offset operativo

COSMED 15:44:55–16:24:39, 1443 campioni, etichette Phase assenti. Equivital registrato parzialmente. L'algoritmo in `sync_diagnostics_v6.py --reconstruct S18` usa la deviazione standard della norma accelerometrica su 1 s e mediana mobile 30 s. Soglie adattive: q15=7,044, q85=511,607; low=q15+0,15(q85−q15)=82,729; upper=q15+0,55(q85−q15)=284,554. Si ricerca il tratto sostenuto sopra upper di almeno 600 s, senza imporre 30 minuti. Estremi: warm-up 16:44:34, esercizio 16:47:41–17:17:39 (1798 s), fine recupero attivo 17:19:08. La verifica retrospettiva su 13 Warfighter senza override confronta le transizioni con le etichette COSMED, non ground truth indipendente. MAE warm-up 7,15 s, inizio esercizio 3,54 s, fine 25,54 s; S01 presenta uno scarto di 301 s, limite del criterio del tratto continuo più lungo.

Ricerca offset COSMED→Equivital: +3300…+3900 s, passo 10 s; mediane su griglia comune 10 s, Equivital con QC VALID, HR e Rf COSMED. Pearson r calcolato con almeno 30 coppie; MAE = media delle differenze assolute. ALL comprende warm-up fino a 5 min dopo REST_FINAL; FIRST e SECOND riguardano le due metà dell'esercizio. Risultati dei massimi:

| Segnale | Intervallo | Offset (s) | Coppie | Pearson | MAE |
|---|---|---:|---:|---:|---:|
| HR | ALL | 3550 | 97 | 0,953477 | 2,231959 |
| BR | ALL | 3590 | 221 | 0,942024 | 2,881516 |
| HR | FIRST | 3310 | 55 | 0,875159 | 11,963636 |
| BR | FIRST | 3570 | 84 | 0,828843 | 2,377143 |
| BR | SECOND | 3770 | 81 | 0,581925 | 3,897469 |

Adottato +3570 s, punto medio dei massimi complessivi, scelta euristica accettata dal gruppo, non ottimo congiunto né certificazione del clock. Differenza 40 s tra massimi, incertezza residua da considerare nelle transizioni. La pipeline accetta entrambi gli override senza Phase e il QC applica una sola volta l'offset letto dalle finestre (`cosmed_offset_seconds`). Originali invariati. Evidenze in `diagnostics/S18/ricostruzione/`. Dieci finestre (9×180 s + 178 s), evento riduzione pendenza a t15 nominale.

| Finestra | HR copertura % | BR copertura % | Campioni COSMED | Disponibilità |
|---|---:|---:|---:|---|
| 1 | 100 | 100 | 75 | PARZIALE |
| 2 | 75 | 100 | 94 | PRESENTE |
| 3 | 75 | 100 | 95 | PARZIALE |
| 4 | 30.56 | 88.89 | 97 | PARZIALE |
| 5 | 8.33 | 77.78 | 113 | PRESENTE |
| 6 | 0 | 100 | 122 | PRESENTE |
| 7 | 0 | 100 | 135 | PRESENTE |
| 8 | 0 | 100 | 134 | PARZIALE |
| 9 | 0 | 100 | 133 | PRESENTE |
| 10 | 2.78 | 55.56 | 150 | PRESENTE |

HR 105/360 validi, BR 332/360 validi; ACC 100% di copertura in tutte le finestre. COSMED 1148 campioni in esercizio, VO2 1148 validi, VCO2 e VE 1147 validi ciascuno. Sei finestre COSMED candidate, quattro parziali (F1, F3, F4, F8). Cadenza mediana 2 s, soglia max(10,5×2)=10 s. Dal CSV temporale originale risultano intervalli 15:49:37–15:49:49 (12 s), 15:54:37–15:54:49 (12 s), 15:59:38–15:59:49 (11 s), 16:09:38–16:09:49 (11 s). Somma 46 s (2,56% della durata esercizio), distanza tra campioni e non durata certa di dati persi. Verifica locale riproducibile con differenze successive dei timestamp; nessuna modifica alle soglie. Il grafico `diagnostics/S18/S18_02_cosmed_lacune.png` usa orari originali e non rende necessariamente visibili intervalli così brevi. Conservare finestre e flag per valutazione feature.

S18 integrato: 23 soggetti, 227 finestre, 217 precedenti identiche, zero avvisi. Nessuna approvazione Borg/ML.

### 21.5 S51 — recupero completato

Pilot. Equivital 19:29:28–20:40:59, COSMED 12:27:05–13:09:04 (1865 record). La ricerca diagnostica dell’offset ha esplorato 24000–28000 s con passo 10 s (401 configurazioni), confrontando HR e BR/Rf mediante Pearson, MAE e coppie disponibili. L’ottimo della correlazione media complessiva (+25390 s) non garantiva una corrispondenza soddisfacente delle transizioni. È stato adottato +26610 s (7 h 23 min 30 s): Pearson HR complessivo 0,8422; seconda metà 0,9438, MAE 3,25 bpm; massimo HR seconda metà a +26590 s. La corrispondenza della seconda pausa Stroop, della ripresa e del recupero con l’attività accelerometrica supporta la scelta. Restano discrepanze HR nella prima parte e BR; l’offset è operativo, non certificazione del clock. Le metriche diagnostiche sono quelle riportate nella precedente discussione, non ricalcolate in questa revisione.

| Parametro | Valore |
|---|---|
| Inizio/fine COSMED nominali | 12:30:31 / 13:02:59 |
| Offset configurato e revisionato | +26610 s |
| Inizio/fine adottati | 19:54:01 / 20:26:29 |
| Durata cronologica | 1948 s |
| Finestre | 10 × 180 s; ultima fine 20:24:01 |
| Residuo non segmentato | 148 s |
| Override | Nessuno |
| Gap COSMED rilevati / finestre Equivital parziali | 0 / 0 |

Le pause restano incluse nel tempo cronologico; eventi nominali nelle finestre 4 e 8. Sottraendo le due durate nominali di 75 s si ottengono 1798 s, non una misura indipendente del tempo attivo. Il QC conferma esplicitamente l’offset operativo letto dalla pipeline (+26610 s).

| Finestra | HR | BR | ACC | VO2/VCO2/VE | VO2 osservati | VO2 validi | Copertura valida VO2 % |
|---|---|---|---|---|---:|---:|---:|
| 1 | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | 104 | 104 | 57.78 |
| 2 | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | 121 | 121 | 67.22 |
| 3 | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | 134 | 133 | 73.89 |
| 4 | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | 115 | 115 | 63.89 |
| 5 | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | 140 | 140 | 77.78 |
| 6 | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | CANDIDATE | CANDIDATE | 148 | 148 | 82.22 |
| 7 | CANDIDATE | CANDIDATE | CANDIDATE | CANDIDATE | 168 | 168 | 92.78 |
| 8 | CANDIDATE | CANDIDATE | CANDIDATE | REVIEW_LOW_VALID_COVERAGE | 138 | 137 | 75.56 |
| 9 | CANDIDATE | CANDIDATE | CANDIDATE | CANDIDATE | 155 | 155 | 86.11 |
| 10 | CANDIDATE | CANDIDATE | CANDIDATE | CANDIDATE | 162 | 162 | 88.33 |

| Segnale (intera acquisizione) | Osservati | Validi | Sospetti | Invalidi |
|---|---:|---:|---:|---:|
| HR | 857 | 785 | 52 | 20 |
| BR | 857 | 667 | 174 | 16 |
| VO2 | 1865 | 1852 | 13 | 0 |
| VCO2 | 1865 | 1845 | 20 | 0 |
| VE | 1865 | 1856 | 9 | 0 |
| ACC 1s | 4292 | 4292 | 0 | 0 |

Sei finestre COSMED hanno copertura stimata insufficiente, pur senza gap rilevati: la cadenza mediana di 1 s produce 180 campioni attesi per finestra, ma l’acquisizione breath-by-breath è irregolare. F1 ha 104/104 validi e copertura 57,78%; ciò non dimostra 76 campioni persi. La metrica usa timestamp distinti, non semplicemente il numero di record. Conservare i flag senza esclusione automatica; valutare una metrica temporale adatta prima delle feature definitive. HR candidato in tutte le finestre, BR in quattro; profili HR+BR+ACC 4, HR+ACC 6. Il QC interno non dimostra concordanza fra dispositivi.

S51 integrato: 24 soggetti, 237 finestre, tutte le 227 precedenti identiche, zero avvisi. Nessuna approvazione Borg/ML.

**Regola di integrazione:** prima identificare gli estremi e documentare evidenze, poi elaborare il solo soggetto recuperato, applicare QC con gli stessi criteri, aggiornare audit e matrici. Per offset non zero il QC legge l’offset esplicito dalle finestre pipeline e trasla COSMED una sola volta; verificare la coerenza per ogni caso eccezionale. Le lacune finali sono ora gestite per le finestre con override, come verificato su S17 e S20. Il recupero dei cinque casi è concluso operativamente.

Valeria richiede inoltre un file delle anomalie aggiornato sulla base di quello originale condiviso dal gruppo: il presente registro è utile come base, ma non sostituisce quel file originale, non disponibile in questa revisione.

## 22. Riproducibilità, comandi e test

Dalla radice `progetto/` su macOS:

```bash
python3 -m venv .venv  # solo se non esiste già
source .venv/bin/activate
python3 -m pip install numpy pandas matplotlib openpyxl
python3 -m py_compile src/*.py
```

Dipendenze principali, non un lockfile delle versioni esatte. Per riproducibilità futura conservare `python3 -m pip freeze` e versione Python; la versione effettiva dell’interprete va verificata con `python3 --version`. I warning openpyxl su default style per S04/S05 non hanno interrotto l'elaborazione.

**Comandi di riproduzione del gruppo standard:** non rilanciare ora i soggetti già elaborati senza necessità.

```bash
IDS="S01 S02 S03 S04 S05 S06 S07 S08 S09 S10 S12 S19 S21 S52 S53 S54 S55 S56 S57"
# Pipeline (già conclusa)
for id in ${=IDS}; do
  python3 src/pipeline.py --id "$id" --out results || break
done
# QC (già concluso)
for id in ${=IDS}; do
  python3 src/quality_control_v3.py --id "$id" --results results --out results || break
done
python3 src/audit_quality_control.py --results results --out results/qc_audit
```

La sintassi `${=IDS}` è per zsh (shell predefinita macOS); per bash usare `$IDS` senza virgolette oppure elencare direttamente i codici. Evitare esecuzioni senza `--id` che includerebbero i casi anomali. Per test isolati usare `--results results --out test_qc`, copiando il file finestre originale sotto `test_qc/SXX/` prima dell'audit.

Per l’ambiente già utilizzato su macOS, dalla radice `~/Desktop/progetto_embedded/python`, è possibile usare direttamente l’interprete esistente (percorso locale, da adattare su altri computer):

```bash
PY=~/Desktop/progetto_embedded/materiale/Dati/.venv/bin/python3
"$PY" src/pipeline.py --id S17 --out test_anomalie
"$PY" src/quality_control_v3.py --id S17 --results test_anomalie --out test_anomalie
"$PY" src/audit_quality_control.py --results test_anomalie --out test_anomalie/qc_audit
```

Comandi di riproduzione isolata, non necessari per S17 già integrato. Per aggiornare l’audit ufficiale dopo un nuovo recupero: `"$PY" src/audit_quality_control.py --results results --out results/qc_audit` dopo backup dell’audit e verifica del soggetto.

### 22.1 Evidenze di integrità della versione corrente

| Test | Esito riportato |
|---|---|
| Equivalenza degli output pipeline del gruppo standard | 133/133 CSV identici |
| Confronto finestre pipeline / QC | 190/190, 19 soggetti, nessuna differenza |
| Equivalenza delle metriche QC del gruppo standard | 190 finestre, tutte le 57 colonne precedenti identiche, nessun soggetto con errori |
| Compatibilità audit adattato | 190/190 finestre standard, tutte le colonne identiche, nessuna nuova colonna nel test standard |
| Integrazione S17 | 10 finestre aggiunte; tutte le colonne standard invariate dopo integrazione |
| Integrazione S20 | 10 finestre aggiunte; tutte le colonne delle 200 finestre precedenti invariate |
| Integrazione S50 | 7 finestre aggiunte; tutte le colonne delle 210 finestre precedenti invariate |
| Integrazione S18 | 10 finestre aggiunte; tutte le colonne delle 217 precedenti invariate |
| Integrazione S51 | 10 finestre aggiunte; tutte le colonne delle 227 precedenti invariate |
| Audit ufficiale | 237 finestre, 110 HR+BR+ACC, 107 BR+ACC senza HR |

La verifica `assert_frame_equal(old, new[old.columns], check_dtype=False, check_exact=True)` confronta valori di tutte le colonne originali, non l'identità binaria dell'intero nuovo CSV. Lo stesso controllo è stato eseguito contro `../progetto_ARCHIVIO/qc_pre_aggiornamento/soggetti`. I nuovi campi non sono coperti dal confronto delle vecchie colonne; i conteggi sono stati analizzati tramite l'audit aggiornato.

### 22.2 Controllo ripetibile senza modificare file

```python
from pathlib import Path
import pandas as pd
for folder in sorted(Path('results').glob('S[0-9]*')):
    cols = ['window', 'start', 'end', 'duration_s']
    a = pd.read_csv(folder/'finestre_3min.csv')[cols]
    b = pd.read_csv(folder/'quality_control/qc_finestre_3min.csv')[cols]
    for col in ['start', 'end']:
        a[col] = pd.to_timedelta(a[col])
        b[col] = pd.to_timedelta(b[col])
    pd.testing.assert_frame_equal(a.sort_values('window').reset_index(drop=True),
                                  b.sort_values('window').reset_index(drop=True),
                                  check_dtype=False, check_exact=True)
    print(folder.name, 'OK', len(a))
```

## 23. Decisioni, limiti e roadmap

| Decisione | Motivazione |
|---|---|
| Offset standard 0 s, fase conclusa | Accordo supervisori; non correggere scarti motori come clock |
| Finestre esclusivamente pipeline | Unica fonte temporale, integrità verificata |
| QC separato dalla pipeline | Non confondere segmentazione con affidabilità dei valori |
| Soglie QC invariate | Continuità con screening già testato |
| Nessuna imputazione automatica | Preservare dati e tracciabilità |
| Disponibilità COSMED separata dalla qualità | Acquisizioni parziali e assenti non penalizzano automaticamente Equivital |
| COSMED non obbligatorio per modello wearable | Recuperare dati Equivital anche in presenza di gap di riferimento |
| Borg e ML rinviati | Prima recupero partecipanti, qualità e feature |

- [x] Organizzazione repository e archivi.
- [x] Allineamento standard e finestre da 180 s.
- [x] QC, audit, matrici e verifica di regressione.
- [x] Recuperare S17 e integrare i risultati ufficiali.
- [x] Recuperare S20 e integrare i risultati ufficiali.
- [x] Recuperare S50 e integrare i risultati ufficiali.
- [x] Ricostruire S18 e integrare i risultati ufficiali.
- [x] Verificare S51 e integrare i risultati ufficiali.
- [ ] Aggiornare il registro condiviso delle anomalie (testo predisposto; caricamento non verificato).
- [ ] Esaminare record HR/BR problematici e recuperabilità ECG/onda respiratoria, IBI e HRV; verificare temperatura e altri canali.
- [ ] Definire strategie di preprocessing e feature, unità e copertura minima effettiva; non inventare dati.
- [ ] Verificare eventi effettivi, pause e stop, associare Borg alle finestre; preservare temporalità e assenza di leakage.
- [ ] Costruire dataset finale, selezione feature e validazione per partecipante e protocollo.

**Conclusione:** la base standard è stabile e riproducibile secondo i test riportati. Il progetto non ha ancora un dataset predittivo approvato; il recupero dei cinque casi anomali è concluso operativamente. Il prossimo obiettivo è l’analisi dei segnali grezzi, senza riaprire la sincronizzazione standard.
