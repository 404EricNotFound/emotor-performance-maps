"""Operating-point optimization with :mod:`scipy.optimize`.

Replaces MATLAB ``fmincon`` (SQP) with ``scipy.optimize.minimize`` using the
SLSQP algorithm, which is the closest equivalent for this small constrained
non-linear problem. The multi-start strategy mirrors the MATLAB implementation.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .config import Configuration
from .constants import CONSTRAINT_TOLERANCE
from .interpolation import MapInterpolators
from .maps import CURRENT_COORDINATES
from .model import ac_loss_scaling_factor, constraint_mtplt, operating_point_loss, voltage_peak

RESULT_COLUMNS = [
    "SpeedRPM",
    "Torque",
    "IfRef",
    "IdRef",
    "IqRef",
    "TotalLoss",
    "VoltagePeak",
]


@dataclass
class OptimizationStats:
    converged: int = 0
    recovered: int = 0
    non_converged: int = 0


def matlab_colon(start: float, step: float, end: float) -> np.ndarray:
    """Reproduce MATLAB ``start:step:end`` (values not exceeding ``end``)."""
    if step <= 0:
        raise ValueError("step must be positive")
    count = int(np.floor((end - start) / step + 1e-9)) + 1
    if count <= 0:
        return np.array([], dtype=float)
    values = start + step * np.arange(count, dtype=float)
    return values[values <= end + 1e-9 * max(1.0, abs(end))]


def _unique_rows_stable(rows: list[np.ndarray]) -> np.ndarray:
    seen: set[tuple[float, ...]] = set()
    unique: list[np.ndarray] = []
    for row in rows:
        key = tuple(float(v) for v in row)
        if key not in seen:
            seen.add(key)
            unique.append(np.asarray(row, dtype=float))
    return np.array(unique, dtype=float)


def _torque_extreme_at_speed(
    config: Configuration,
    i_peak_limit: float,
    voltage_limit: float,
    omega_electrical: float,
    interpolators: MapInterpolators,
    map_df: pd.DataFrame,
    bounds: list[tuple[float, float]],
    feasible_samples: np.ndarray,
    maximize: bool,
) -> float:
    """Optimized maximum (or minimum) torque at one speed.

    Used only to skip torque requests that cannot be feasible; the value is
    initialized with the best feasible map sample and refined with SLSQP.
    """
    map_torque = map_df["AvgTorque"].to_numpy(dtype=float)
    if not np.any(feasible_samples):
        return -np.inf if maximize else np.inf
    feasible_torques = map_torque[feasible_samples]
    best = float(np.max(feasible_torques) if maximize else np.min(feasible_torques))

    indices = np.flatnonzero(feasible_samples)
    order = np.argsort(feasible_torques)
    if maximize:
        order = order[::-1]
    candidate_indices = indices[order[:3]]
    sign = -1.0 if maximize else 1.0

    def objective(x):
        return sign * float(interpolators.torque(x[0], x[1], x[2]))

    def inequality(x):
        c, _ = constraint_mtplt(
            x,
            0.0,
            omega_electrical,
            voltage_limit,
            interpolators,
            config.rs_operating,
            i_peak_limit,
        )
        return -c

    for index in candidate_indices:
        start = map_df.loc[index, CURRENT_COORDINATES].to_numpy(dtype=float)
        result = minimize(
            objective,
            start,
            method="SLSQP",
            bounds=bounds,
            constraints=[{"type": "ineq", "fun": inequality}],
            options={"maxiter": 200, "ftol": 1e-9},
        )
        candidate = np.asarray(result.x, dtype=float)
        if not np.all(np.isfinite(candidate)):
            continue
        c, _ = constraint_mtplt(
            candidate,
            0.0,
            omega_electrical,
            voltage_limit,
            interpolators,
            config.rs_operating,
            i_peak_limit,
        )
        if result.success and np.all(np.isfinite(c)) and np.all(c <= CONSTRAINT_TOLERANCE):
            value = float(interpolators.torque(candidate[0], candidate[1], candidate[2]))
            if maximize:
                best = max(best, value)
            else:
                best = min(best, value)
    return best


def solve_operating_points(
    config: Configuration,
    i_peak_limit: float,
    if_limit: float,
    interpolators: MapInterpolators,
    map_df: pd.DataFrame,
) -> tuple[pd.DataFrame, OptimizationStats]:
    """Solve all speed/torque operating points and return a result DataFrame."""
    if i_peak_limit <= 0:
        raise ValueError("i_peak_limit must be positive")
    if if_limit < 0:
        raise ValueError("if_limit must be nonnegative")

    voltage_limit = config.vdc / np.sqrt(3.0)
    map_if = map_df["If"].to_numpy(dtype=float)
    map_id = map_df["Id"].to_numpy(dtype=float)
    map_iq = map_df["Iq"].to_numpy(dtype=float)
    map_torque = map_df["AvgTorque"].to_numpy(dtype=float)

    if_min = float(np.min(map_if))
    if_max = min(float(np.max(map_if)), if_limit)
    lower_bounds = [if_min, float(np.min(map_id)), float(np.min(map_iq))]
    upper_bounds = [if_max, float(np.max(map_id)), float(np.max(map_iq))]
    bounds = list(zip(lower_bounds, upper_bounds))

    initial_guess_rows = (
        (map_if >= lower_bounds[0])
        & (map_if <= upper_bounds[0])
        & (np.hypot(map_id, map_iq) <= i_peak_limit)
    )
    if not np.any(initial_guess_rows):
        raise ValueError(
            "No map samples satisfy the current bounds for optimizer initialization."
        )
    initial_guess_indices = np.flatnonzero(initial_guess_rows)

    speed_vector = matlab_colon(config.speed_min, config.speed_step, config.speed_max)
    torque_min = float(np.min(map_torque)) if config.include_generator else 0.0
    torque_vector = matlab_colon(
        torque_min, config.torque_step, float(np.floor(np.max(map_torque)))
    )

    stats = OptimizationStats()
    records: list[list[float]] = []
    previous_speed_solutions = np.full((len(torque_vector), 3), np.nan)

    # Map samples satisfying the current/bounds constraints; voltage feasibility
    # is evaluated per speed below. This gives a fast lower/upper bound on the
    # achievable torque and avoids long optimizer runs on unreachable requests.
    psi_d_samples = interpolators.psi_d(map_if, map_id, map_iq)
    psi_q_samples = interpolators.psi_q(map_if, map_id, map_iq)

    for speed_index, speed_rpm in enumerate(speed_vector):
        speed_ratio = speed_rpm / config.reference_speed_rpm
        omega_electrical = config.pole_pairs * (2 * np.pi * speed_rpm / 60.0)
        vd_samples = config.rs_operating * map_id - omega_electrical * psi_q_samples
        vq_samples = config.rs_operating * map_iq + omega_electrical * psi_d_samples
        voltage_samples = np.hypot(vd_samples, vq_samples)
        feasible_samples = initial_guess_rows & (
            voltage_samples <= voltage_limit + CONSTRAINT_TOLERANCE
        )
        max_torque_limit = _torque_extreme_at_speed(
            config,
            i_peak_limit,
            voltage_limit,
            omega_electrical,
            interpolators,
            map_df,
            bounds,
            feasible_samples,
            maximize=True,
        )
        if config.include_generator:
            min_torque_limit = _torque_extreme_at_speed(
                config,
                i_peak_limit,
                voltage_limit,
                omega_electrical,
                interpolators,
                map_df,
                bounds,
                feasible_samples,
                maximize=False,
            )
        else:
            min_torque_limit = -np.inf
        ac_loss_scale = float(
            ac_loss_scaling_factor(
                np.array([speed_rpm]),
                config.winding_temperature_c,
                config.pole_pairs,
                config.use_hf_dowell,
            )[0]
        )
        current_speed_solutions = np.full((len(torque_vector), 3), np.nan)
        last_solution: np.ndarray | None = None

        for torque_index, torque_request in enumerate(torque_vector):
            # Skip requests outside the optimized achievable torque range.
            if torque_request > max_torque_limit + CONSTRAINT_TOLERANCE:
                stats.non_converged += 1
                continue
            if torque_request < min_torque_limit - CONSTRAINT_TOLERANCE:
                stats.non_converged += 1
                continue

            def loss_function(x, _ratio=speed_ratio, _scale=ac_loss_scale):
                return operating_point_loss(
                    x, _ratio, _scale, config.rs_operating, config.rf_operating, interpolators
                )

            def constraint_function(x, _request=torque_request, _omega=omega_electrical):
                return constraint_mtplt(
                    x,
                    _request,
                    _omega,
                    voltage_limit,
                    interpolators,
                    config.rs_operating,
                    i_peak_limit,
                )

            nearest_local = int(
                np.argmin(np.abs(map_torque[initial_guess_indices] - torque_request))
            )
            map_guess_index = initial_guess_indices[nearest_local]
            map_initial_guess = map_df.loc[
                map_guess_index, CURRENT_COORDINATES
            ].to_numpy(dtype=float)

            start_candidates: list[np.ndarray] = []
            if speed_index > 0 and np.all(
                np.isfinite(previous_speed_solutions[torque_index])
            ):
                start_candidates.append(previous_speed_solutions[torque_index])
            if last_solution is not None:
                start_candidates.append(last_solution)
            start_candidates.append(map_initial_guess)
            start_candidates_array = _unique_rows_stable(start_candidates)

            converged = False
            solution = None
            total_loss = np.nan
            for start_index, start in enumerate(start_candidates_array):
                result = minimize(
                    loss_function,
                    start,
                    method="SLSQP",
                    bounds=bounds,
                    constraints=[
                        {
                            "type": "ineq",
                            "fun": lambda x: -constraint_function(x)[0],
                        },
                        {"type": "eq", "fun": lambda x: constraint_function(x)[1]},
                    ],
                    options={"maxiter": 1000, "ftol": 1e-9},
                )
                candidate = np.asarray(result.x, dtype=float)
                candidate_loss = float(loss_function(candidate))
                if not (np.all(np.isfinite(candidate)) and np.isfinite(candidate_loss)):
                    continue
                c, ceq = constraint_function(candidate)
                feasible = (
                    np.all(np.isfinite(c))
                    and np.all(c <= CONSTRAINT_TOLERANCE)
                    and np.isfinite(ceq)
                    and abs(ceq) <= CONSTRAINT_TOLERANCE
                )
                if result.success and feasible:
                    solution = candidate
                    total_loss = candidate_loss
                    converged = True
                    if start_index > 0:
                        stats.recovered += 1
                    break

            if not converged or solution is None:
                stats.non_converged += 1
                continue

            if_ref, id_ref, iq_ref = (float(v) for v in solution)
            torque_ref = float(interpolators.torque(if_ref, id_ref, iq_ref))
            v_peak = float(
                voltage_peak(
                    if_ref,
                    id_ref,
                    iq_ref,
                    omega_electrical,
                    config.rs_operating,
                    interpolators,
                )
            )
            records.append(
                [speed_rpm, torque_ref, if_ref, id_ref, iq_ref, total_loss, v_peak]
            )
            stats.converged += 1
            current_speed_solutions[torque_index] = solution
            last_solution = solution

        previous_speed_solutions = current_speed_solutions

    results = pd.DataFrame(records, columns=RESULT_COLUMNS)
    return results, stats
