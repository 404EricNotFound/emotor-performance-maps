"""Drive-cycle energy and loss analysis.

Reproduces ``calculateDriveCyclePerformance`` from
``ElectricMachinePerformance.m`` using SciPy interpolation and integration.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.spatial import Delaunay

from .config import DutyCycleConfiguration
from .interpolation import ScatteredLinearNearestInterpolator
from .maps import load_drive_cycle


@dataclass
class DutyCycleResults:
    motoring_efficiency: float
    regeneration_efficiency: float
    motoring_mechanical_energy_j: float
    motoring_electrical_energy_j: float
    regeneration_mechanical_input_energy_j: float
    regeneration_electrical_output_energy_j: float
    motoring_loss_energy_j: float
    regeneration_loss_energy_j: float
    loss_energy_j: float
    loss_energy_kwh: float
    outside_map_count: int
    sample_count: int
    output_file: str = ""
    points: pd.DataFrame = field(default_factory=pd.DataFrame)


def _unique_rows_mean(coordinates: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Equivalent of MATLAB ``unique(..., 'rows')`` + ``accumarray(...@mean)``."""
    frame = pd.DataFrame(
        {"x": coordinates[:, 0], "y": coordinates[:, 1], "value": values}
    )
    grouped = frame.groupby(["x", "y"], as_index=False)["value"].mean()
    return grouped[["x", "y"]].to_numpy(dtype=float), grouped["value"].to_numpy(dtype=float)


def _check_interpolation_domain(coordinates: np.ndarray, label: str) -> None:
    if len(coordinates) < 3:
        raise ValueError(
            f"At least three non-collinear operating points are required for the {label} map."
        )
    centered = coordinates - np.mean(coordinates, axis=0)
    if np.linalg.matrix_rank(centered) < 2:
        raise ValueError(
            f"At least three non-collinear operating points are required for the {label} map."
        )


def _inside_convex_hull(coordinates: np.ndarray, query: np.ndarray) -> np.ndarray:
    """True for query points inside the convex hull of ``coordinates``."""
    triangulation = Delaunay(coordinates)
    return triangulation.find_simplex(query) >= 0


def calculate_drive_cycle_performance(
    results: pd.DataFrame, drive_cycle_config: DutyCycleConfiguration
) -> DutyCycleResults:
    """Evaluate a drive cycle over precomputed operating-point results."""
    drive_cycle = load_drive_cycle(
        drive_cycle_config.drive_cycle_file, drive_cycle_config.torque_scale
    )
    time = drive_cycle["Time"].to_numpy(dtype=float)
    speed_rpm = drive_cycle["Speed"].to_numpy(dtype=float)
    torque_nm = drive_cycle["TorqueNm"].to_numpy(dtype=float)

    mechanical_power = speed_rpm * torque_nm * (2 * np.pi / 60.0)
    nonzero_power = mechanical_power != 0

    # Loss map interpolation
    valid_loss = (
        np.isfinite(results["SpeedRPM"])
        & np.isfinite(results["Torque"])
        & np.isfinite(results["TotalLoss"])
        & (results["TotalLoss"] >= 0)
    )
    loss_coordinates = np.column_stack(
        [results.loc[valid_loss, "SpeedRPM"], results.loc[valid_loss, "Torque"]]
    ).astype(float)
    loss_values = results.loc[valid_loss, "TotalLoss"].to_numpy(dtype=float)
    loss_coordinates, loss_values = _unique_rows_mean(loss_coordinates, loss_values)
    _check_interpolation_domain(loss_coordinates, "loss")

    loss_interpolant = ScatteredLinearNearestInterpolator(loss_coordinates, loss_values)
    query_points = np.column_stack([speed_rpm, torque_nm])
    interpolated_loss_power = np.asarray(
        loss_interpolant(speed_rpm, torque_nm), dtype=float
    )
    if not np.all(np.isfinite(interpolated_loss_power)):
        raise ValueError("The loss map returned a non-finite value for a drive-cycle point.")
    interpolated_loss_power = np.maximum(interpolated_loss_power, 0.0)
    in_loss_domain = _inside_convex_hull(loss_coordinates, query_points)

    # Efficiency map interpolation
    valid_efficiency = (
        np.isfinite(results["SpeedRPM"])
        & np.isfinite(results["Torque"])
        & np.isfinite(results["Efficiency"])
        & (results["Efficiency"] >= 0)
        & (results["Efficiency"] <= 1)
    )
    efficiency_coordinates = np.column_stack(
        [results.loc[valid_efficiency, "SpeedRPM"], results.loc[valid_efficiency, "Torque"]]
    ).astype(float)
    efficiency_values = results.loc[valid_efficiency, "Efficiency"].to_numpy(dtype=float)

    if np.any(nonzero_power):
        efficiency_coordinates, efficiency_values = _unique_rows_mean(
            efficiency_coordinates, efficiency_values
        )
        _check_interpolation_domain(efficiency_coordinates, "efficiency")
        efficiency_interpolant = ScatteredLinearNearestInterpolator(
            efficiency_coordinates, efficiency_values
        )
        interpolated_efficiency = np.zeros_like(mechanical_power)
        interpolated_efficiency[nonzero_power] = efficiency_interpolant(
            speed_rpm[nonzero_power], torque_nm[nonzero_power]
        )
        if not np.all(np.isfinite(interpolated_efficiency[nonzero_power])) or np.any(
            interpolated_efficiency[nonzero_power] <= 0
        ):
            raise ValueError(
                "A non-zero-power drive-cycle point has no valid efficiency."
            )
        interpolated_efficiency[nonzero_power] = np.clip(
            interpolated_efficiency[nonzero_power], np.finfo(float).eps, 1.0
        )
        in_efficiency_domain = _inside_convex_hull(
            efficiency_coordinates, query_points
        )
    else:
        interpolated_efficiency = np.zeros_like(mechanical_power)
        in_efficiency_domain = np.ones_like(nonzero_power)

    outside_map = ~in_loss_domain | (nonzero_power & ~in_efficiency_domain)

    # Electrical power per sample
    motoring_rows = torque_nm > 0
    generating_rows = torque_nm < 0
    electrical_power = np.zeros_like(mechanical_power)
    motoring_nonzero = motoring_rows & nonzero_power
    electrical_power[motoring_nonzero] = (
        mechanical_power[motoring_nonzero] / interpolated_efficiency[motoring_nonzero]
    )
    electrical_power[generating_rows] = (
        mechanical_power[generating_rows] * interpolated_efficiency[generating_rows]
    )
    # Zero-mechanical-power rows use the interpolated loss directly, as in MATLAB.
    electrical_power[~nonzero_power] = interpolated_loss_power[~nonzero_power]

    motoring_mechanical_power = np.zeros_like(mechanical_power)
    motoring_mechanical_power[motoring_rows] = np.maximum(
        mechanical_power[motoring_rows], 0.0
    )
    generating_mechanical_power = np.zeros_like(mechanical_power)
    generating_mechanical_power[generating_rows] = np.maximum(
        -mechanical_power[generating_rows], 0.0
    )
    motoring_electrical_power = np.zeros_like(electrical_power)
    motoring_electrical_power[motoring_rows] = electrical_power[motoring_rows]
    generating_electrical_power = np.zeros_like(electrical_power)
    generating_electrical_power[generating_rows & nonzero_power] = -electrical_power[
        generating_rows & nonzero_power
    ]

    motoring_loss_power = np.zeros_like(interpolated_loss_power)
    motoring_loss_power[torque_nm > 0] = interpolated_loss_power[torque_nm > 0]
    regeneration_loss_power = np.zeros_like(interpolated_loss_power)
    regeneration_loss_power[torque_nm < 0] = interpolated_loss_power[torque_nm < 0]

    integrate = lambda y: float(np.trapezoid(y, time))
    motoring_mechanical_energy = integrate(motoring_mechanical_power)
    motoring_electrical_energy = integrate(motoring_electrical_power)
    generating_mechanical_input_energy = integrate(generating_mechanical_power)
    generating_electrical_output_energy = integrate(generating_electrical_power)
    motoring_loss_energy = integrate(motoring_loss_power)
    regeneration_loss_energy = integrate(regeneration_loss_power)
    loss_energy = integrate(interpolated_loss_power)

    motoring_efficiency = (
        motoring_mechanical_energy / motoring_electrical_energy
        if motoring_electrical_energy > 0
        else np.nan
    )
    regeneration_efficiency = (
        generating_electrical_output_energy / generating_mechanical_input_energy
        if generating_mechanical_input_energy > 0
        else np.nan
    )

    points = pd.DataFrame(
        {
            "Time": time,
            "SpeedRPM": speed_rpm,
            "TorqueNm": torque_nm,
            "MechanicalPowerW": mechanical_power,
            "ElectricalPowerW": electrical_power,
            "Efficiency": interpolated_efficiency,
            "TotalLossW": interpolated_loss_power,
            "MotoringLossW": motoring_loss_power,
            "RegenerationLossW": regeneration_loss_power,
            "OutsideMap": outside_map,
        }
    )

    return DutyCycleResults(
        motoring_efficiency=motoring_efficiency,
        regeneration_efficiency=regeneration_efficiency,
        motoring_mechanical_energy_j=motoring_mechanical_energy,
        motoring_electrical_energy_j=motoring_electrical_energy,
        regeneration_mechanical_input_energy_j=generating_mechanical_input_energy,
        regeneration_electrical_output_energy_j=generating_electrical_output_energy,
        motoring_loss_energy_j=motoring_loss_energy,
        regeneration_loss_energy_j=regeneration_loss_energy,
        loss_energy_j=loss_energy,
        loss_energy_kwh=loss_energy / 3.6e6,
        outside_map_count=int(np.count_nonzero(outside_map)),
        sample_count=len(time),
        points=points,
    )
