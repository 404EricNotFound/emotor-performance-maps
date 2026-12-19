"""Main performance pipeline (Python equivalent of ``ElectricMachinePerformance``)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from .config import Configuration, DutyCycleConfiguration
from .dutycycle import DutyCycleResults, calculate_drive_cycle_performance
from .interpolation import MapInterpolators
from .maps import (
    CURRENT_COORDINATES,
    load_ac_loss_map,
    load_core_loss_map,
    load_flux_map,
    load_torque_map,
)
from .model import ac_loss_scaling_factor, efficiency_from_power, voltage_peak
from .optimization import OptimizationStats, solve_operating_points

FINAL_RESULT_COLUMNS = [
    "SpeedRPM",
    "Torque",
    "IfRef",
    "IdRef",
    "IqRef",
    "TotalLoss",
    "Efficiency",
    "VoltagePeak",
    "JouleDCLoss",
    "CopperACLoss",
    "IronLoss",
]

_REQUIRED_CACHED_COLUMNS = {
    "SpeedRPM",
    "Torque",
    "IfRef",
    "IdRef",
    "IqRef",
    "TotalLoss",
    "VoltagePeak",
}


@dataclass
class PerformanceResult:
    torque_speed_curve: pd.DataFrame
    results: pd.DataFrame
    continuous_peak_torque_curves: Optional[dict[str, pd.DataFrame]] = None
    duty_cycle_results: Optional[DutyCycleResults] = None
    optimization_stats: Optional[OptimizationStats] = None


def merge_map_data(
    torque_df: pd.DataFrame, flux_df: pd.DataFrame, core_df: pd.DataFrame
) -> pd.DataFrame:
    """Inner join torque, flux and core-loss maps and drop non-finite rows."""
    map_df = torque_df.merge(flux_df, on=CURRENT_COORDINATES, how="inner").merge(
        core_df, on=CURRENT_COORDINATES, how="inner"
    )
    value_columns = [
        "AvgTorque",
        "PsiD",
        "PsiQ",
        "EddyCurrentLoss",
        "ExcessLoss",
        "HysteresisLoss",
    ]
    finite = np.isfinite(map_df[CURRENT_COORDINATES + value_columns].to_numpy(dtype=float))
    map_df = map_df.loc[np.all(finite, axis=1)].reset_index(drop=True)
    if map_df.empty:
        raise ValueError("No valid map samples remain after merging torque, flux and core-loss maps.")
    return map_df


def load_model_data(
    config: Configuration,
) -> tuple[pd.DataFrame, MapInterpolators]:
    """Load all input maps and build the interpolator collection."""
    flux_df = load_flux_map(config.flux_map_file)
    torque_df = load_torque_map(config.torque_map_file)
    core_df = load_core_loss_map(
        config.core_loss_map_file, config.core_loss_time_min, config.core_loss_time_max
    )
    ac_loss_df = load_ac_loss_map(config.ac_loss_map_file)
    map_df = merge_map_data(torque_df, flux_df, core_df)
    interpolators = MapInterpolators(map_df, ac_loss_df)
    return map_df, interpolators


def recalculate_results(
    results: pd.DataFrame, config: Configuration, interpolators: MapInterpolators
) -> pd.DataFrame:
    """Recalculate loss components, efficiency and voltage at the configured temperature."""
    res = results.copy()
    speed = res["SpeedRPM"].to_numpy(dtype=float)
    if_ref = res["IfRef"].to_numpy(dtype=float)
    id_ref = res["IdRef"].to_numpy(dtype=float)
    iq_ref = res["IqRef"].to_numpy(dtype=float)

    ac_loss_scale = ac_loss_scaling_factor(
        speed,
        config.winding_temperature_c,
        config.pole_pairs,
        config.use_hf_dowell,
    )
    copper_ac_loss = (
        np.maximum(0.0, interpolators.ac_loss_at(if_ref, id_ref, iq_ref)) * ac_loss_scale
    )
    speed_ratio = speed / config.reference_speed_rpm
    joule_dc_loss = (
        1.5 * config.rs_operating * (id_ref**2 + iq_ref**2)
        + config.rf_operating * if_ref**2
    )
    iron_loss = (
        interpolators.hyst(if_ref, id_ref, iq_ref) * speed_ratio
        + interpolators.excess(if_ref, id_ref, iq_ref) * speed_ratio**1.5
        + interpolators.eddy(if_ref, id_ref, iq_ref) * speed_ratio**2
    )
    total_loss = joule_dc_loss + copper_ac_loss + iron_loss
    efficiency = efficiency_from_power(
        speed, res["Torque"].to_numpy(dtype=float), total_loss, config.include_generator
    )
    omega_electrical = config.pole_pairs * (2 * np.pi * speed / 60.0)
    v_peak = voltage_peak(
        if_ref, id_ref, iq_ref, omega_electrical, config.rs_operating, interpolators
    )

    res["JouleDCLoss"] = joule_dc_loss
    res["CopperACLoss"] = copper_ac_loss
    res["IronLoss"] = iron_loss
    res["TotalLoss"] = total_loss
    res["Efficiency"] = efficiency
    res["VoltagePeak"] = v_peak
    return res[FINAL_RESULT_COLUMNS]


def build_torque_speed_curve(results: pd.DataFrame, include_generator: bool) -> pd.DataFrame:
    """Maximum (and optionally minimum) torque for each speed."""
    sorted_desc = results.sort_values("Torque", ascending=False, kind="stable")
    maximum_rows = sorted_desc.drop_duplicates("SpeedRPM", keep="first").sort_values("SpeedRPM")
    frames = [
        pd.DataFrame(
            {
                "SpeedRPM": maximum_rows["SpeedRPM"].to_numpy(),
                "TorqueNm": maximum_rows["Torque"].to_numpy(),
                "Curve": "Maximum motor torque",
            }
        )
    ]
    if include_generator:
        sorted_asc = results.sort_values("Torque", ascending=True, kind="stable")
        minimum_rows = sorted_asc.drop_duplicates("SpeedRPM", keep="first").sort_values(
            "SpeedRPM"
        )
        frames.append(
            pd.DataFrame(
                {
                    "SpeedRPM": minimum_rows["SpeedRPM"].to_numpy(),
                    "TorqueNm": minimum_rows["Torque"].to_numpy(),
                    "Curve": "Maximum generator torque",
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def _save_outputs(
    results: pd.DataFrame,
    torque_speed_curve: pd.DataFrame,
    config: Configuration,
    i_peak_limit: float,
    if_limit: float,
    duty_cycle_results: Optional[DutyCycleResults],
    drive_cycle_config: Optional[DutyCycleConfiguration],
) -> None:
    output_dir = Path(config.output_directory)
    output_dir.mkdir(parents=True, exist_ok=True)
    results.to_csv(output_dir / "MTPLT_Surface.csv", index=False)
    curve_name = f"TorqueSpeed_IPeak_{i_peak_limit:g}A_If_{if_limit:g}A.csv"
    torque_speed_curve.to_csv(output_dir / curve_name, index=False)
    if duty_cycle_results is not None and drive_cycle_config is not None:
        cycle_name = f"DutyCycle_{Path(drive_cycle_config.drive_cycle_file).stem}.csv"
        output_file = output_dir / cycle_name
        duty_cycle_results.points.to_csv(output_file, index=False)
        duty_cycle_results.output_file = str(output_file)


def compute_performance(
    i_peak_limit: float = 190.0,
    if_limit: float = 6.4,
    generate_plots: bool = False,
    include_efficiency: bool = True,
    save_results: bool = True,
    configuration: Optional[Configuration] = None,
    duty_cycle_configuration: Optional[DutyCycleConfiguration] = None,
) -> PerformanceResult:
    """Run the full electric machine performance analysis."""
    config = configuration if configuration is not None else Configuration()
    if i_peak_limit <= 0:
        raise ValueError("i_peak_limit must be positive")
    if if_limit < 0:
        raise ValueError("if_limit must be nonnegative")

    map_df, interpolators = load_model_data(config)

    stats: Optional[OptimizationStats] = None
    cached = config.cached_results
    if cached is not None and not cached.empty:
        missing = _REQUIRED_CACHED_COLUMNS.difference(cached.columns)
        if missing:
            raise ValueError(
                f"Cached results are missing required columns: {sorted(missing)}"
            )
        results = cached.copy()
    else:
        results, stats = solve_operating_points(
            config, i_peak_limit, if_limit, interpolators, map_df
        )
        if results.empty:
            raise RuntimeError(
                "No operating points converged; no result table or plots were generated."
            )

    results = recalculate_results(results, config, interpolators)
    torque_speed_curve = build_torque_speed_curve(results, config.include_generator)

    duty_cycle_results: Optional[DutyCycleResults] = None
    if duty_cycle_configuration is not None:
        duty_cycle_results = calculate_drive_cycle_performance(
            results, duty_cycle_configuration
        )

    if save_results:
        _save_outputs(
            results,
            torque_speed_curve,
            config,
            i_peak_limit,
            if_limit,
            duty_cycle_results,
            duty_cycle_configuration,
        )

    continuous_peak_curves: Optional[dict[str, pd.DataFrame]] = None
    if generate_plots and config.plot_torque_envelopes:
        if config.continuous_peak_torque_curves is not None:
            continuous_peak_curves = config.continuous_peak_torque_curves
        else:
            envelope_config = config.model_copy(
                update={
                    "include_generator": False,
                    "cached_results": None,
                    "continuous_peak_torque_curves": None,
                    "plot_maximum_torque": False,
                    "plot_torque_speed": False,
                    "plot_operating_points": False,
                    "plot_efficiency": False,
                    "plot_torque_envelopes": False,
                }
            )
            continuous_curve = compute_performance(
                i_peak_limit, if_limit, False, False, False, envelope_config
            ).torque_speed_curve
            peak_curve = compute_performance(
                config.peak_current_limit,
                config.peak_field_current_limit,
                False,
                False,
                False,
                envelope_config,
            ).torque_speed_curve
            continuous_peak_curves = {"Continuous": continuous_curve, "Peak": peak_curve}

    if generate_plots:
        from . import plotting

        plotting.generate_plots(
            results=results,
            torque_speed_curve=torque_speed_curve,
            config=config,
            interpolators=interpolators,
            i_peak_limit=i_peak_limit,
            if_limit=if_limit,
            include_efficiency=include_efficiency,
            continuous_peak_curves=continuous_peak_curves,
        )

    return PerformanceResult(
        torque_speed_curve=torque_speed_curve,
        results=results,
        continuous_peak_torque_curves=continuous_peak_curves,
        duty_cycle_results=duty_cycle_results,
        optimization_stats=stats,
    )
