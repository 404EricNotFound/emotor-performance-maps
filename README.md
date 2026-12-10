# Mappe di performance del motore elettrico

Script MATLAB per elaborare le mappe esportate da Ansys Maxwell e calcolare i
punti operativi a coppia massima e le mappe di performance del motore.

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
run('src/HybridMap.m')
```

Lo script carica automaticamente gli input da `data/maxwell/` e salva la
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

I parametri della macchina e della simulazione, inclusi intervalli di velocità,
limiti di corrente, passo di coppia e opzioni per generatore ed efficienza,
sono definiti all'inizio di `src/HybridMap.m`.
