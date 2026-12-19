"""Loading, normalization and aggregation of Maxwell / Motor-CAD map CSV files.

Reproduces the table handling of ``ElectricMachinePerformance.m``:
``readtable`` -> ``normalizeCurrentCoordinates`` -> ``groupsummary`` (mean).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

CURRENT_COORDINATES = ["If", "Id", "Iq"]
_POLAR_COORDINATES = ["If", "Is", "PhaseAdvance"]


class MapFormatError(ValueError):
    """Raised when an input map does not have the expected structure."""


def normalize_current_coordinates(df: pd.DataFrame, map_name: str) -> pd.DataFrame:
    """Return a copy with numeric ``If``, ``Id`` and ``Iq`` columns.

    Accepts either explicit Cartesian coordinates (``If, Id, Iq``) or
    polar-style coordinates (``If, Is, PhaseAdvance``) and converts the
    latter using the same formulas as the MATLAB function.
    """
    columns = list(df.columns)
    has_id_iq = all(c in columns for c in CURRENT_COORDINATES)
    has_polar = all(c in columns for c in _POLAR_COORDINATES)
    if "If" not in columns or not (has_id_iq or has_polar):
        raise MapFormatError(
            f"{map_name} must contain either If, Id, Iq or If, Is, and PhaseAdvance columns."
        )

    current_columns = CURRENT_COORDINATES if has_id_iq else _POLAR_COORDINATES
    for col in current_columns:
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise MapFormatError(f"{map_name} current coordinate columns must be numeric.")

    df = df.copy()
    if has_polar and not has_id_iq:
        phase_advance_rad = np.deg2rad(df["PhaseAdvance"].to_numpy(dtype=float))
        is_value = df["Is"].to_numpy(dtype=float)
        id_value = -is_value * np.sin(phase_advance_rad)
        iq_value = is_value * np.cos(phase_advance_rad)
        # MATLAB: CoordinateZeroTolerance = 32*eps(max(abs(Is),1))
        eps = np.finfo(float).eps
        tolerance = 32 * eps * np.maximum(np.abs(is_value), 1.0)
        id_value[np.abs(id_value) <= tolerance] = 0.0
        iq_value[np.abs(iq_value) <= tolerance] = 0.0
        df["Id"] = id_value
        df["Iq"] = iq_value

    valid = np.isfinite(df["If"]) & np.isfinite(df["Id"]) & np.isfinite(df["Iq"])
    df = df.loc[valid].copy()
    if df.empty:
        raise MapFormatError(f"{map_name} must contain at least one finite current coordinate.")
    return df


def _group_mean(df: pd.DataFrame, value_columns: list[str]) -> pd.DataFrame:
    return (
        df.groupby(CURRENT_COORDINATES, as_index=False)[value_columns]
        .mean()
        .sort_values(CURRENT_COORDINATES, ignore_index=True)
    )


def load_flux_map(path: str | Path) -> pd.DataFrame:
    """Load flux map and average ``PsiD``/``PsiQ`` over time per current coordinate."""
    df = pd.read_csv(path)
    df = normalize_current_coordinates(df, "FluxMap")
    return _group_mean(df, ["PsiD", "PsiQ"])


def load_torque_map(path: str | Path) -> pd.DataFrame:
    """Load torque map and average ``AvgTorque`` per current coordinate."""
    df = pd.read_csv(path)
    df = normalize_current_coordinates(df, "TorqueMap")
    return _group_mean(df, ["AvgTorque"])


def load_core_loss_map(path: str | Path, time_min: float, time_max: float) -> pd.DataFrame:
    """Load core-loss map, filter the averaging time window and average per coordinate."""
    df = pd.read_csv(path)
    df = normalize_current_coordinates(df, "CoreLossMap")
    if "Time" not in df.columns:
        raise MapFormatError("CoreLossMap must contain a Time column.")
    mask = (df["Time"] >= time_min) & (df["Time"] <= time_max)
    df = df.loc[mask]
    return _group_mean(df, ["EddyCurrentLoss", "ExcessLoss", "HysteresisLoss"])


def load_ac_loss_map(path: str | Path) -> pd.DataFrame:
    """Load Motor-CAD AC loss map and average per current coordinate."""
    df = pd.read_csv(path)
    columns = list(df.columns)
    if "ACTotalLosses" in columns:
        loss_column = "ACTotalLosses"
    elif "AC_Loss_Total" in columns:
        loss_column = "AC_Loss_Total"
    else:
        raise MapFormatError(
            "ACLossMap must contain an ACTotalLosses or AC_Loss_Total column."
        )

    df = normalize_current_coordinates(df, "ACLossMap")
    if loss_column not in df.columns or not pd.api.types.is_numeric_dtype(df[loss_column]):
        raise MapFormatError("ACLossMap must contain a numeric AC loss column.")
    df["ACTotalLosses"] = df[loss_column]

    valid = (
        np.isfinite(df["If"])
        & np.isfinite(df["Id"])
        & np.isfinite(df["Iq"])
        & np.isfinite(df["ACTotalLosses"])
    )
    result = _group_mean(df.loc[valid], ["ACTotalLosses"])
    if len(result) < 4:
        raise MapFormatError(
            "ACLossMap must contain at least four unique finite operating points."
        )
    return result


def load_drive_cycle(path: str | Path, torque_scale: float) -> pd.DataFrame:
    """Load a drive-cycle CSV with ``Time``, ``Speed`` and ``Torque`` columns."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Drive-cycle file '{path}' does not exist.")
    df = pd.read_csv(path)
    required = ["Time", "Speed", "Torque"]
    if not all(c in df.columns for c in required):
        raise MapFormatError("The drive-cycle CSV must contain Time, Speed, and Torque columns.")
    for col in required:
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise MapFormatError("Drive-cycle time, speed, and torque values must be numeric.")

    df = df.copy()
    df["TorqueNm"] = df["Torque"] * torque_scale
    time = df["Time"].to_numpy(dtype=float)
    speed = df["Speed"].to_numpy(dtype=float)
    torque = df["TorqueNm"].to_numpy(dtype=float)
    if (
        len(time) < 2
        or not np.all(np.isfinite(time))
        or not np.all(np.isfinite(speed))
        or not np.all(np.isfinite(torque))
        or np.any(np.diff(time) <= 0)
        or np.any(speed < 0)
    ):
        raise MapFormatError(
            "Drive-cycle time must be finite and strictly increasing; speed must be "
            "finite and nonnegative; speed and torque must contain only finite values."
        )
    return df
