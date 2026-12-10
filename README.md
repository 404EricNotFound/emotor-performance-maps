# Mappe di performance delle macchine elettriche

Script MATLAB per elaborare le mappe esportate da Ansys Maxwell e calcolare i
punti operativi a coppia massima e le mappe di performance della macchina
elettrica.

## Struttura del repository

```text
data/
  maxwell/           Mappe CSV esportate da Ansys Maxwell
maps-generated/      Mappe e risultati generati dallo script
src/                 Codice MATLAB
```

## Requisiti

- MATLAB
- Optimization Toolbox (lo script utilizza `fmincon`)

## Esecuzione

Dalla cartella principale del repository, eseguire:

```matlab
addpath('src')
ElectricMachinePerformanceApp
```

L'applicazione consente di configurare i parametri della macchina e della
simulazione, selezionare i tre CSV di ingresso, scegliere i grafici tramite
preset o selezione manuale e visualizzare i punti operativi calcolati. Per
eseguire direttamente la funzione MATLAB senza interfaccia:

```matlab
addpath('src')
ElectricMachinePerformance
```

La funzione carica automaticamente gli input da `data/maxwell/` e salva la
tabella dei punti operativi in `maps-generated/MTPLT_Surface.csv`. Genera
inoltre le figure MATLAB dei punti di funzionamento, dei limiti di coppia e
delle mappe di efficienza. La cartella `maps-generated/` viene creata
automaticamente se non esiste.
La curva coppia-velocità della figura 2 viene esportata in un CSV separato per
ogni valore di `IPeakLimit`, ad esempio
`maps-generated/TorqueSpeed_IPeak_500A.csv`. Il file contiene velocità (`SpeedRPM`),
coppia (`TorqueNm`) e tipo di curva (`Curve`); include la curva generatore solo
se `IncludeGenerator` è abilitato.

## Dati di ingresso

Inserire in `data/maxwell/` i seguenti file CSV esportati da Maxwell:

- `FluxMap.csv`: flussi `PsiD` e `PsiQ` in funzione delle correnti.
- `TorqueMap.csv`: coppia media in funzione delle correnti.
- `CoreLossMap.csv`: perdite nel ferro (correnti parassite, excess e
  isteresi) in funzione delle correnti e del tempo.

I CSV devono contenere le colonne utilizzate dallo script, incluse `If`, `Id`
e `Iq`. Le intestazioni e le unità dei dati esportati
devono essere compatibili con quelle attese dal codice.

Quando i punti coprono una griglia cartesiana completa, lo script usa
interpolanti tridimensionali lineari su griglia. Se la griglia è incompleta o
irregolare, mantiene l'interpolazione sparsa naturale.

## Configurazione

Nell'app è possibile modificare i parametri macchina e simulazione, i limiti di
corrente, l'intervallo temporale usato per aggregare le perdite nel ferro,
nonché i percorsi dei CSV e della cartella di output. I grafici possono essere
selezionati singolarmente o tramite preset. In alternativa,
`ElectricMachinePerformance` accetta un sesto argomento `Configuration`
(struct) per configurare questi valori da codice; i primi cinque argomenti e i
relativi valori predefiniti restano compatibili con le chiamate esistenti.

L'app conserva in memoria i punti operativi calcolati. Se si modificano solo i
grafici, il preset, lo smoothing o la cartella di output, usa i risultati
memorizzati per rigenerare i grafici senza ripetere l'ottimizzazione. Una
modifica ai parametri di calcolo o ai CSV di ingresso invalida la cache e
richiede un nuovo calcolo. La cache resta disponibile finche l'applicazione
rimane aperta.

Il preset dei grafici include anche **Continuous and Peak Torque Envelopes**,
che confronta coppia e potenza per i limiti continui specificati nei parametri
macchina e per i limiti di picco configurabili. I parametri di picco sono
modificabili solo quando il grafico è selezionato. Le due curve vengono
calcolate al primo utilizzo e riutilizzate finché i relativi input non cambiano.
