"""Physical model: losses, MTPLT constraints, voltage and efficiency.

All formulas mirror ``ElectricMachinePerformance.m`` and
``ConstraintMTPLT.m`` from the MATLAB source.
"""

from __future__ import annotations

import numpy as np

from .constants import (
    AC_LOSS_REFERENCE_SPEED_RPM,
    AC_LOSS_REFERENCE_TEMPERATURE_C,
    CONSTRAINT_TOLERANCE,
    COPPER_BUNDLE_HEIGHT,
    COPPER_REFERENCE_TEMPERATURE_C,
    COPPER_RESISTIVITY_REFERENCE,
    COPPER_TEMPERATURE_COEFFICIENT,
    MU_0,
)
from .interpolation import MapInterpolators


def dowell_proximity_function(x: np.ndarray) -> np.ndarray:
    """Dowell proximity function ``Psi(x)``."""
    x = np.asarray(x, dtype=float)
    return x * (np.sinh(x) - np.sin(x)) / (np.cosh(x) + np.cos(x))


def ac_loss_scaling_factor(
    speed_rpm,
    winding_temperature_c: float,
    pole_pairs: int,
    use_hf_dowell: bool,
    reference_speed_rpm: float = AC_LOSS_REFERENCE_SPEED_RPM,
    reference_temperature_c: float = AC_LOSS_REFERENCE_TEMPERATURE_C,
) -> np.ndarray:
    """AC copper-loss scaling factor (MATLAB ``calculateACLossScalingFactor``)."""
    speed = np.asarray(speed_rpm, dtype=float)
    temperature_factor = 1.0 + COPPER_TEMPERATURE_COEFFICIENT * (
        winding_temperature_c - reference_temperature_c
    )
    if not use_hf_dowell:
        return (speed / reference_speed_rpm) ** 2 / temperature_factor

    reference_frequency = (reference_speed_rpm / 60.0) * pole_pairs
    resistivity = COPPER_RESISTIVITY_REFERENCE * temperature_factor
    reference_skin_depth = np.sqrt(
        COPPER_RESISTIVITY_REFERENCE / (np.pi * MU_0 * reference_frequency)
    )
    reference_xi = COPPER_BUNDLE_HEIGHT / reference_skin_depth
    reference_psi = dowell_proximity_function(reference_xi)

    scaling = np.zeros_like(speed)
    nonzero = speed != 0
    if np.any(nonzero):
        frequency = (speed[nonzero] / 60.0) * pole_pairs
        skin_depth = np.sqrt(resistivity / (np.pi * MU_0 * frequency))
        xi = COPPER_BUNDLE_HEIGHT / skin_depth
        scaling[nonzero] = dowell_proximity_function(xi) / reference_psi
    return scaling


def operating_point_loss(
    x,
    speed_ratio: float,
    ac_loss_scale: float,
    rs_operating: float,
    rf_operating: float,
    interpolators: MapInterpolators,
) -> float:
    """Total loss to minimize for one operating point."""
    if_ref, id_ref, iq_ref = (float(v) for v in x)
    dc_copper = 1.5 * rs_operating * (id_ref**2 + iq_ref**2) + rf_operating * if_ref**2
    iron = (
        float(interpolators.hyst(if_ref, id_ref, iq_ref)) * speed_ratio
        + float(interpolators.excess(if_ref, id_ref, iq_ref)) * speed_ratio**1.5
        + float(interpolators.eddy(if_ref, id_ref, iq_ref)) * speed_ratio**2
    )
    ac_copper = (
        max(0.0, float(interpolators.ac_loss_at(if_ref, id_ref, iq_ref))) * ac_loss_scale
    )
    return dc_copper + iron + ac_copper


def constraint_mtplt(
    x,
    torque_request: float,
    omega_electrical: float,
    voltage_limit: float,
    interpolators: MapInterpolators,
    rs_operating: float,
    i_peak_limit: float,
) -> tuple[np.ndarray, float]:
    """Inequality and equality constraints of ``ConstraintMTPLT.m``.

    Returns ``(c, ceq)`` where ``c <= 0`` and ``ceq == 0`` at feasibility.
    """
    if_ref, id_ref, iq_ref = (float(v) for v in x)
    torque = float(interpolators.torque(if_ref, id_ref, iq_ref))
    psi_d = float(interpolators.psi_d(if_ref, id_ref, iq_ref))
    psi_q = float(interpolators.psi_q(if_ref, id_ref, iq_ref))

    if not np.all(np.isfinite([torque, psi_d, psi_q])):
        return np.array([1.0, 1.0]), 1.0

    vd = rs_operating * id_ref - omega_electrical * psi_q
    vq = rs_operating * iq_ref + omega_electrical * psi_d
    voltage_peak = float(np.hypot(vd, vq))
    i_peak = float(np.hypot(id_ref, iq_ref))

    c = np.array([voltage_peak - voltage_limit, i_peak - i_peak_limit])
    ceq = torque - torque_request
    return c, ceq


def voltage_peak(
    if_ref,
    id_ref,
    iq_ref,
    omega_electrical,
    rs_operating: float,
    interpolators: MapInterpolators,
) -> np.ndarray:
    """Peak stator voltage magnitude at the given current operating points."""
    psi_d = interpolators.psi_d(if_ref, id_ref, iq_ref)
    psi_q = interpolators.psi_q(if_ref, id_ref, iq_ref)
    vd = rs_operating * np.asarray(id_ref, dtype=float) - omega_electrical * psi_q
    vq = rs_operating * np.asarray(iq_ref, dtype=float) + omega_electrical * psi_d
    return np.hypot(vd, vq)


def efficiency_from_power(
    speed_rpm: np.ndarray,
    torque: np.ndarray,
    total_loss: np.ndarray,
    include_generator: bool,
    torque_zero_tolerance: float = 10 * CONSTRAINT_TOLERANCE,
) -> np.ndarray:
    """Efficiency (0..1) with NaN for invalid operating rows.

    Reproduces the motoring/generator logic of
    ``ElectricMachinePerformance.m``.
    """
    speed = np.asarray(speed_rpm, dtype=float)
    torque = np.asarray(torque, dtype=float)
    loss = np.asarray(total_loss, dtype=float)
    mechanical_power = torque * (2 * np.pi * speed / 60.0)
    generator_input_power = -mechanical_power

    valid = (
        np.isfinite(mechanical_power)
        & np.isfinite(speed)
        & np.isfinite(torque)
        & np.isfinite(loss)
        & (speed >= 0)
        & (
            (speed == 0)
            | (np.abs(torque) <= torque_zero_tolerance)
            | ((mechanical_power > 0) & (torque > torque_zero_tolerance))
            | (
                include_generator
                & (mechanical_power < 0)
                & (torque < -torque_zero_tolerance)
                & (generator_input_power > loss)
            )
        )
        & (loss >= 0)
    )

    efficiency = np.full(speed.shape, np.nan)
    efficiency[valid] = 0.0
    positive = valid & (mechanical_power > 0) & (torque > torque_zero_tolerance)
    generating = valid & (mechanical_power < 0) & (torque < -torque_zero_tolerance)
    efficiency[positive] = mechanical_power[positive] / (
        mechanical_power[positive] + loss[positive]
    )
    efficiency[generating] = (
        generator_input_power[generating] - loss[generating]
    ) / generator_input_power[generating]
    return efficiency
