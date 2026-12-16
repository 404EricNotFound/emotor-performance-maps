# Electric Machine Performance Maps

<div align="center">

<img src="docs/emotor-performance-maps-logo-readme.png" alt="E-Motor Performance Simulation" width="240">

**MATLAB electric-machine mapping, optimization, and duty-cycle analysis**

![Version](https://img.shields.io/badge/version-2.3-15588a)
![MATLAB](https://img.shields.io/badge/MATLAB-App-blue)
![Toolbox](https://img.shields.io/badge/Optimization%20Toolbox-required-7957a8)
![Data](https://img.shields.io/badge/format-CSV-2e7d32)

</div>

Electric Machine Performance Maps processes Maxwell and Motor-CAD exports to
calculate loss-minimized operating points across speed and torque. It provides
a polished MATLAB app, scriptable analysis functions, torque/speed and efficiency
plots, continuous and peak torque envelopes, and WLTP duty-cycle energy analysis.

> **Release 2.3** — enhanced operating-point visualization, cache-aware
> recalculation, current/temperature handling, output-table consistency, and
> motor/generator duty-cycle reporting.

---

## Documentation map

| Section | Purpose |
|---|---|
| [Quick start](#quick-start) | Run the app or function |
| [Application workspace](#application-workspace) | Learn the four app tabs |
| [Analysis workflow](#analysis-workflow) | Understand the calculation pipeline |
| [Repository structure](#repository-structure) | Locate source, inputs, and outputs |
| [Input data](#input-data) | Prepare compatible CSV files |
| [Configuration](#configuration) | Tune electrical and simulation parameters |
| [Outputs](#outputs) | Use generated tables and plots |
| [Script API](#script-api) | Run analyses without the UI |
| [Troubleshooting](#troubleshooting) | Resolve common validation errors |

---

## Application overview

<p align="center">
  <img src="docs/app-workspace.svg" alt="Electric Machine Performance app workspace" width="900">
</p>

The app opens as a 1360 × 860 desktop workspace with a project header and four
tabs:

| Tab | Responsibility |
|---|---|
| **Electromagnetic** | Machine parameters, simulation settings, chart presets, and analysis |
| **Duty cycle** | WLTP Class 3 simulation, torque scaling, and energy/loss results |
| **Output data** | Sortable table of every calculated operating point |
| **Input files** | CSV input paths and the generated-output directory |

### Electromagnetic workspace

- Configure the DC bus, pole pairs, reference speed, stator/rotor resistance,
  winding temperature, and current limits.
- Select **Hybrid**, **EESM**, or **PMSM** topology. Temperature fields are active
  only for EESM; other topologies restore and lock the 20 °C defaults.
- Set speed range, speed step, torque step, and the core-loss averaging interval.
- Choose motor-only or motor/generator operation.
- Select **Quadratic** or **Dowell high frequency** AC-loss scaling.
- Choose the **Overview**, **All plots**, **Limits and operating points**, or
  **Custom** plot preset.

### Duty-cycle workspace

The duty-cycle tab calculates or reuses the motor/generator operating-point map,
then evaluates the WLTP Class 3 drive cycle. It reports:

- Motoring efficiency
- Regeneration efficiency
- Motoring loss energy
- Regeneration loss energy
- Total loss energy
- Out-of-map sample count

The torque multiplier can scale cycle torque before interpolation. The optional
efficiency-over-time chart adds a separate MATLAB figure.

---

## Quick start

### Requirements

- MATLAB with **Optimization Toolbox** (`fmincon`)
- Read access to Maxwell and Motor-CAD CSV exports
- Write access to `maps-generated/` or a selected output directory

### Launch the app

From the repository root:

```matlab
addpath('src')
ElectricMachinePerformanceApp
```

Then open the **Electromagnetic** tab, verify configuration and input paths, select
the desired plots, and run the analysis. Use **Duty cycle** for the WLTP Class 3
evaluation.

### Run the script

The script ships with repository-relative defaults:

```matlab
addpath('src')
ElectricMachinePerformance
```

The default call calculates 190 A peak current and 6.4 A field current, generates
plots, includes efficiency, and saves output files.

---

## Analysis workflow

<p align="center">
  <img src="docs/analysis-workflow.svg" alt="Electric machine analysis workflow" width="900">
</p>

1. **Load and normalize maps**
   - Read Maxwell flux, torque, core-loss, and Motor-CAD AC-loss tables.
   - Convert `If/Is/PhaseAdvance` coordinates to `If/Id/Iq` when needed.
   - Average duplicate coordinates.
2. **Build interpolants**
   - Use linear gridded interpolation for complete Cartesian grids.
   - Use linear scattered interpolation for incomplete or irregular grids.
3. **Solve operating points**
   - Run `fmincon` across the configured speed and torque vectors.
   - Minimize DC copper, AC copper, and iron losses.
   - Enforce torque equality, peak current, and voltage limits.
4. **Calculate derived results**
   - Add Joule DC loss, AC copper loss, iron loss, and total loss.
   - Compute efficiency for motoring and generator operating regions.
   - Add peak voltage and prepare table/plot outputs.
5. **Evaluate duty cycle**
   - Interpolate total loss and efficiency over time.
   - Integrate motoring/regeneration mechanical and electrical energy.
   - Report nearest-map saturation when samples fall outside map hulls.

---

## Repository structure

```text
emotor-performance-maps/
├── README.md
├── docs/
│   ├── app-workspace.svg
│   └── analysis-workflow.svg
├── src/
│   ├── ElectricMachinePerformanceApp.m
│   ├── ElectricMachinePerformance.m
│   └── ConstraintMTPLT.m
├── data/
│   ├── maxwell/
│   │   ├── FluxMap.csv
│   │   ├── TorqueMap.csv
│   │   ├── CoreLossMap.csv
│   │   ├── FluxMap_a.csv
│   │   ├── TorqueMap_a.csv
│   │   └── CoreLossMap_a.csv
│   ├── motor-cad/
│   │   └── ACLossMap.csv
│   └── drivecycle/
│       ├── WLTP_Class3_drive_cycle.csv
│       └── IEC61800-9.csv
└── maps-generated/
    ├── MTPLT_Surface.csv
    ├── DutyCycle_WLTP_Class3.csv
    ├── TorqueSpeed_IPeak_190A_If_6.4A.csv
    └── TorqueSpeed_IPeak_500A_If_10A.csv
```

| Path | Purpose |
|---|---|
| `src/ElectricMachinePerformanceApp.m` | Interactive desktop UI and cache coordination |
| `src/ElectricMachinePerformance.m` | Core map loading, optimization, plotting, and export engine |
| `src/ConstraintMTPLT.m` | Voltage/current constraints and torque equality constraint |
| `data/maxwell/` | Maxwell flux, torque, and core-loss exports |
| `data/motor-cad/` | Motor-CAD AC copper-loss map |
| `data/drivecycle/` | Standard and IEC-style cycle test inputs |
| `maps-generated/` | Generated operating-point, torque-envelope, and cycle tables |

---

## Input data

### Maxwell maps

Place the default files in `data/maxwell/`:

| File | Required columns / meaning |
|---|---|
| `FluxMap.csv` | `If`, `Id`, `Iq`, `PsiD`, `PsiQ`; flux in Wb |
| `TorqueMap.csv` | `If`, `Id`, `Iq`, `AvgTorque`; torque in Nm |
| `CoreLossMap.csv` | `If`, `Id`, `Iq`, `Time`, `EddyCurrentLoss`, `ExcessLoss`, `HysteresisLoss`; loss in W and time in ms |
| `ACLossMap.csv` | `If`, `Id`, `Iq`, and `ACTotalLosses` or `AC_Loss_Total`; loss in W |

The `_a.csv` files are alternate source exports and are not automatically selected
by the default configuration.

### Current-coordinate formats

Maps may use explicit Cartesian coordinates:

```text
If, Id, Iq
```

or polar-style coordinates:

```text
If, Is, PhaseAdvance
```

The converter follows:

```matlab
Id = -Is .* sin(PhaseAdvance);
Iq =  Is .* cos(PhaseAdvance);
```

`PhaseAdvance` is in electrical degrees and is measured from `+Iq` toward `-Id`.
Repeated coordinates are averaged. For example, all zero-`Is` phase advances
represent the same operating point.

### Drive-cycle format

`data/drivecycle/WLTP_Class3_drive_cycle.csv` must contain:

```text
Time,Speed,Torque
```

- `Time`: seconds, strictly increasing
- `Speed`: rpm, nonnegative
- `Torque`: Nm

---

## Configuration

### Machine parameters

| Setting | Default | Description |
|---|---:|---|
| DC bus voltage | 750 V | Used to establish the voltage limit |
| Stator resistance at 20 °C | 40.9 mΩ | Scaled to the operating winding temperature |
| Rotor resistance at 20 °C | 11.48 Ω | Scaled to the operating rotor temperature |
| Pole pairs | 4 | Converts mechanical to electrical speed |
| Reference speed | 2500 rpm | Reference for map and loss scaling |
| Peak current limit | 190 Apeak | Main optimization current limit |
| Field current limit | 6.4 A | Maximum excitation field current |
| Peak envelope current limit | 500 Apeak | Peak torque-envelope limit |
| Peak envelope field limit | 10 A | Peak torque-envelope field limit |

### Simulation parameters

| Setting | Default | Description |
|---|---:|---|
| Minimum speed | 0 rpm | First speed in the operating grid |
| Maximum speed | 5000 rpm | Last speed in the operating grid |
| Speed step | 250 rpm | Speed-grid increment |
| Torque step | 5 Nm | Torque-grid increment |
| Core-loss time range | 5–6 ms | Rows averaged for core-loss input |
| Plot smoothing | Enabled | Uses a 0.7 efficiency smoothing factor |

Plot smoothing is disabled at a 0.2 factor. This setting affects only the
efficiency-map visualization, not exported operating-point efficiency values.

### Temperature and loss scaling

Stator and rotor copper resistance are corrected from 20 °C using a copper
temperature coefficient of 0.00393/K. Iron losses keep their existing speed
scaling. AC copper loss uses:

- **Dowell high frequency** scaling when selected
- **Quadratic** speed scaling as the app default

For a script call, set `Configuration.UseHFDowell = false` for quadratic scaling;
the default is `true`.

### Cache behavior

The app caches operating points while open. It reuses results when calculation
parameters and input file identities are unchanged. Changes to plots, presets,
smoothing, or the output folder regenerate plots without rerunning optimization.
Changes to calculation inputs or CSV file size/modification time invalidate the
cache.

---

## Outputs

### `MTPLT_Surface.csv`

Saved to `maps-generated/MTPLT_Surface.csv` by default. The table contains:

| Column | Units |
|---|---|
| `SpeedRPM` | rpm |
| `Torque` | Nm |
| `IfRef`, `IdRef`, `IqRef` | A |
| `TotalLoss` | W |
| `Efficiency` | Fraction from 0 to 1 |
| `VoltagePeak` | V |
| `JouleDCLoss` | W |
| `CopperACLoss` | W |
| `IronLoss` | W |

### Torque-speed CSV

Torque-speed curves are exported as:

```text
TorqueSpeed_IPeak_<limit>A_If_<field>A.csv
```

Columns are `SpeedRPM`, `TorqueNm`, and `Curve`. Generator rows are included only
when motor/generator operation is enabled.

### Duty-cycle CSV

`DutyCycle_WLTP_Class3.csv` includes per-sample mechanical/electrical power,
efficiency, total loss, motor/regeneration loss, and an `OutsideMap` flag.
Losses are integrated over time in joules; the UI converts loss energy to Wh.

### MATLAB figures

Chart presets can generate:

- Maximum torque versus speed
- Torque contours in the Id-Iq plane
- Optimized operating points in the Id-Iq plane
- Motor/generator efficiency map
- Continuous and peak torque/power envelopes
- Duty-cycle efficiency versus time

---

## Script API

### `ElectricMachinePerformance`

```matlab
[TorqueSpeedCurve, Results, ContinuousPeakTorqueCurves, DutyCycleResults] = ...
    ElectricMachinePerformance( ...
        IPeakLimit, IfLimit, GeneratePlots, IncludeEfficiency, SaveResults, ...
        Configuration, DutyCycleConfiguration);
```

The first five arguments default to:

```text
190, 6.4, true, true, true
```

### Configuration struct

Pass a scalar struct as the sixth argument. Supported fields include:

```matlab
Configuration.Vdc = 750;
Configuration.Rs = 40.9e-3;
Configuration.Rf = 11.48;
Configuration.PolePairs = 4;
Configuration.ReferenceSpeedRPM = 2500;
Configuration.SpeedMin = 0;
Configuration.SpeedMax = 5000;
Configuration.SpeedStep = 250;
Configuration.TorqueStep = 5;
Configuration.IncludeGenerator = true;
Configuration.WindingTemperatureC = 80;
Configuration.RotorWindingTemperatureC = 80;
Configuration.UseHFDowell = true;
Configuration.OutputDirectory = 'C:\maps';
Configuration.FluxMapFile = 'C:\maps\FluxMap.csv';
```

Unknown fields are rejected. Existing calls using only the first five arguments
remain compatible.

### Run a duty cycle from the script

```matlab
DutyCycleConfiguration = struct( ...
    'DriveCycleFile', 'data\drivecycle\WLTP_Class3_drive_cycle.csv', ...
    'TorqueScale', 1.0, ...
    'PlotEfficiencyOverTime', true);

[TorqueSpeedCurve, Results, Envelopes, DutyCycleResults] = ...
    ElectricMachinePerformance( ...
        190, 6.4, true, true, true, struct(), DutyCycleConfiguration);
```

`DutyCycleConfiguration` requires `DriveCycleFile` and `TorqueScale`. It can also
include `PlotEfficiencyOverTime`.

### Outputs

| Output | Content |
|---|---|
| `TorqueSpeedCurve` | Speed, torque, and curve-type table |
| `Results` | All calculated operating points and loss components |
| `ContinuousPeakTorqueCurves` | Continuous and peak torque/power envelope tables |
| `DutyCycleResults` | Cycle efficiencies, energies, losses, per-sample table, and CSV path |

---

## Troubleshooting

| Symptom | Likely action |
|---|---|
| Missing map file | Verify the path in the **Input files** tab or configuration struct |
| No converged operating points | Relax current/voltage limits, expand map coverage, or inspect map validity |
| No valid initial guess | Ensure the map has samples satisfying the field and peak-current bounds |
| `InsufficientLossMap` | Provide at least three non-collinear operating points with finite, nonnegative losses |
| `InsufficientEfficiencyMap` | Provide a valid efficiency surface with at least three non-collinear points |
| Out-of-map drive-cycle status | Increase the map speed/torque domain or accept nearest-point saturation |
| AC-loss column error | Use `ACTotalLosses` or `AC_Loss_Total` |
| Unknown configuration field | Remove unsupported fields; configuration keys are validated |

MATLAB errors include named error IDs and preserve basic constraint details for
diagnosis. The app displays calculation failures in a modal alert and updates
the tab status.

---

<div align="center">

**Electric Machine Performance Maps · Version 2.3**

</div>
