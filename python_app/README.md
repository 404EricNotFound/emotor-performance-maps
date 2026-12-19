# Electric Machine Performance Maps — Python port

Python port of the MATLAB **Electric Machine Performance Maps** application
(`../src/*.m`, version 2.3). It loads Maxwell/Motor-CAD map CSV files, solves
loss-minimized operating points over speed and torque, computes losses and
efficiency, exports torque-speed envelopes and evaluates WLTP drive cycles.

## Installation

```bash
cd python_app
python3 -m pip install -e .          # core library + CLI
python3 -m pip install -e .[app]     # + Streamlit dashboard
python3 -m pip install -e .[dev]     # + pytest
```

Dependencies are declared in `pyproject.toml`: NumPy, SciPy, pandas, pydantic,
matplotlib; optional Streamlit (dashboard) and pytest (tests).

## Usage

### CLI

```bash
# Small motor-only analysis with plots and CSV output
PYTHONPATH=src python3 -m emotor.cli \
  --speed-max 500 --speed-step 250 --torque-step 100 \
  --plots --output-dir outputs

# Motor/generator map + WLTP Class 3 duty cycle
PYTHONPATH=src python3 -m emotor.cli \
  --include-generator --duty-cycle ../data/drivecycle/WLTP_Class3_drive_cycle.csv
```

After installation the `emotor` console script is also available.

### Streamlit dashboard

```bash
streamlit run src/emotor/app.py
```

The dashboard reproduces the four MATLAB App Designer tabs: Electromagnetic,
Duty cycle, Output data and Input files.

### Python API

```python
from emotor import Configuration, DutyCycleConfiguration, compute_performance

config = Configuration(speed_max=5000, torque_step=5, include_generator=True)
result = compute_performance(
    i_peak_limit=190.0,
    if_limit=6.4,
    configuration=config,
    duty_cycle_configuration=DutyCycleConfiguration(
        drive_cycle_file="../data/drivecycle/WLTP_Class3_drive_cycle.csv",
        torque_scale=1.0,
    ),
)
print(result.results)
print(result.duty_cycle_results.motoring_efficiency)
```

To reuse cached operating points, pass `Configuration(cached_results=results_df)`;
the loss/efficiency recalculation is still performed.

## MATLAB → Python mapping

| MATLAB source | Python module |
|---|---|
| `ElectricMachinePerformance.m` (main pipeline) | `emotor.performance.compute_performance` |
| Operating-point loop + `fmincon`/`optimoptions` | `emotor.optimization.solve_operating_points` (SciPy SLSQP, multi-start) |
| `ConstraintMTPLT.m` | `emotor.model.constraint_mtplt` |
| Loss model, voltage, efficiency | `emotor.model` |
| `calculateACLossScalingFactor`, `dowellProximityFunction` | `emotor.model.ac_loss_scaling_factor`, `dowell_proximity_function` |
| `readtable`, `normalizeCurrentCoordinates`, `groupsummary`, `innerjoin` | `emotor.maps` + pandas |
| `griddedInterpolant` / `scatteredInterpolant` | `emotor.interpolation` (RegularGridInterpolator / LinearNDInterpolator + nearest extrapolation) |
| `calculateDriveCyclePerformance` | `emotor.dutycycle.calculate_drive_cycle_performance` |
| `writetable` outputs | `emotor.performance._save_outputs` (pandas `to_csv`) |
| Plots / App Designer GUI | `emotor.plotting` + `emotor.app` (Streamlit) + `emotor.cli` |

Configuration fields use `snake_case`: `Vdc → vdc`, `Rs → rs`, `Rf → rf`,
`PolePairs → pole_pairs`, `ReferenceSpeedRPM → reference_speed_rpm`,
`SpeedMin/Max/Step → speed_min/speed_max/speed_step`, `TorqueStep → torque_step`,
`IncludeGenerator → include_generator`, `UseHFDowell → use_hf_dowell`,
`WindingTemperatureC → winding_temperature_c`,
`RotorWindingTemperatureC → rotor_winding_temperature_c`,
`CoreLossTimeMin/Max → core_loss_time_min/core_loss_time_max`,
`FluxMapFile/TorqueMapFile/CoreLossMapFile/ACLossMapFile → *_map_file`,
`OutputDirectory → output_directory`, `CachedResults → cached_results`,
plot flags keep the same names in snake case. Unknown fields are rejected
(`extra="forbid"`), as in MATLAB.

## Project structure

```text
python_app/
├── pyproject.toml
├── src/emotor/
│   ├── config.py         # pydantic Configuration / DutyCycleConfiguration
│   ├── constants.py      # physical constants
│   ├── maps.py           # CSV loading, coordinate normalization, aggregation
│   ├── interpolation.py  # grid/scattered interpolators
│   ├── model.py          # losses, MTPLT constraints, Dowell, efficiency
│   ├── optimization.py   # SLSQP operating points + torque feasibility envelope
│   ├── performance.py    # main pipeline, loss recalculation, CSV export
│   ├── dutycycle.py      # drive-cycle energy/loss analysis
│   ├── plotting.py       # matplotlib figures
│   ├── cli.py            # command-line interface
│   └── app.py            # Streamlit dashboard
├── tests/                # pytest suite + Octave reference CSVs
└── tools/                # Octave reference generator
```

## Numerical validation

Run the tests:

```bash
python3 -m pytest
```

The suite contains 23 tests. Reference data in `tests/reference/` were generated
with GNU Octave 11 using `tools/generate_reference.m` (run:
`octave --eval "run('python_app/tools/generate_reference.m')"` from the repository
root). MATLAB itself was not available in the conversion environment, and Octave
does not provide `fmincon`, `scatteredInterpolant` or `groupsummary`; therefore:

- Elementary formulas (Dowell function, AC-loss scaling, polar coordinate
  conversion, efficiency) are compared against Octave at `1e-12` tolerance.
- The complete `6 × 25 × 25` torque/flux/core-loss grid is compared against an
  independent Octave trilinear interpolator; values match to machine precision,
  including the MATLAB column-major `reshape` ordering.
- MTPLT constraints and loss evaluations (without AC-loss term) match the Octave
  reference at `1e-9` tolerance.
- Optimization uses SciPy **SLSQP**, the closest equivalent to MATLAB `fmincon`
  SQP for this small constrained problem. The multi-start strategy is preserved.
  A per-speed torque-envelope optimization skips torque requests that are
  physically unreachable, avoiding long non-converged SLSQP runs; such points are
  still reported as non-converged and omitted from results, as in MATLAB.
- Duty cycle has an additional synthetic test with constant loss/efficiency maps
  and an out-of-domain sample, verifying interpolation, masking and trapezoidal
  energy integration.

### Known numerical differences

- **Scattered AC-loss interpolation**: the Motor-CAD AC map is irregular, so both
  Octave and SciPy build a Delaunay triangulation. For co-spherical point sets the
  triangulation is not unique: most query points match to machine precision, but
  points inside ambiguous cells can differ by a few percent (observed maximum
  ≈ 8% versus Octave). This is inherent to scattered linear interpolation; the
  complete torque/flux/core grid is unaffected.
- **Optimizer**: SLSQP and `fmincon` may choose slightly different points within
  the constraint tolerance (`1e-6`); results are not bit-identical, but constraints
  and loss values are consistent.
- **Plots**: matplotlib figures are simplified compared with the MATLAB figures;
  the Gaussian smoothing of the efficiency-map visualization is not reproduced
  (exported efficiency values are unaffected). Figures are saved as PNG files
  instead of interactive MATLAB figure windows.
- **Duty-cycle CSV name**: uses the drive-cycle file stem
  (`DutyCycle_<stem>.csv`) instead of the hard-coded MATLAB name
  `DutyCycle_WLTP_Class3.csv`.

## Parts not converted / notes

- The App Designer GUI is replaced by Streamlit + CLI; no Qt/PySide dependency is
  introduced.
- The MATLAB app's automatic cache invalidation based on file size/mtime is not
  implemented; cached results are passed explicitly through the Python API.
- No `.mat` or `.fig` files are present in the repository, and the MATLAB code
  only reads CSV inputs, so `scipy.io.loadmat`/`h5py` support was not needed.
- Continuous/peak torque-envelope curves are computed only when plots are
  requested with `plot_torque_envelopes=True`, mirroring the MATLAB recursion.
