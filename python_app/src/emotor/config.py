"""Configuration model for the electric machine performance analysis.

Mirrors the MATLAB ``Configuration`` struct accepted by
``ElectricMachinePerformance``. Field names use Python ``snake_case``;
the mapping to the original MATLAB names is documented in the README.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .constants import COPPER_REFERENCE_TEMPERATURE_C, COPPER_TEMPERATURE_COEFFICIENT


def _find_repo_root() -> Path:
    """Locate the repository root containing the ``data/`` directory."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "data" / "maxwell").is_dir():
            return parent
    return Path.cwd()


_REPO_ROOT = _find_repo_root()
_PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def _default_map_path(name: str) -> Path:
    return _REPO_ROOT / "data" / "maxwell" / name


class Configuration(BaseModel):
    """Validation and default values for the performance calculation.

    Defaults are identical to ``DefaultConfiguration`` in
    ``ElectricMachinePerformance.m``.
    """

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    # Machine parameters
    vdc: float = Field(750.0, gt=0, description="DC bus voltage [V]")
    rs: float = Field(40.9e-3, gt=0, description="Stator resistance at 20 C [Ohm]")
    rf: float = Field(11.48, gt=0, description="Rotor resistance at 20 C [Ohm]")
    pole_pairs: int = Field(4, gt=0, description="Number of pole pairs")
    reference_speed_rpm: float = Field(2500.0, gt=0, description="Reference speed [rpm]")
    winding_temperature_c: float = Field(
        20.0, description="Stator winding temperature [C]"
    )
    rotor_winding_temperature_c: float = Field(
        20.0, description="Rotor winding temperature [C]"
    )

    # Simulation grid
    speed_min: float = Field(0.0, ge=0, description="Minimum speed [rpm]")
    speed_max: float = Field(5000.0, ge=0, description="Maximum speed [rpm]")
    speed_step: float = Field(250.0, gt=0, description="Speed step [rpm]")
    torque_step: float = Field(5.0, gt=0, description="Torque step [Nm]")
    include_generator: bool = Field(
        False, description="Include generator (negative torque) operating points"
    )
    core_loss_time_min: float = Field(5.0, description="Core loss averaging start [ms]")
    core_loss_time_max: float = Field(6.0, description="Core loss averaging end [ms]")

    # Loss scaling
    use_hf_dowell: bool = Field(
        True, description="Use Dowell high-frequency AC loss scaling"
    )
    efficiency_smoothing_fraction: float = Field(
        0.5, gt=0, description="Efficiency map smoothing fraction"
    )

    # Peak envelope limits
    peak_current_limit: float = Field(500.0, gt=0, description="Peak envelope current [A]")
    peak_field_current_limit: float = Field(
        10.0, ge=0, description="Peak envelope field current [A]"
    )

    # Input map files
    flux_map_file: Path = Field(default_factory=lambda: _default_map_path("FluxMap.csv"))
    torque_map_file: Path = Field(
        default_factory=lambda: _default_map_path("TorqueMap.csv")
    )
    core_loss_map_file: Path = Field(
        default_factory=lambda: _default_map_path("CoreLossMap.csv")
    )
    ac_loss_map_file: Path = Field(
        default_factory=lambda: _REPO_ROOT / "data" / "motor-cad" / "ACLossMap.csv"
    )

    # Output
    output_directory: Path = Field(
        default_factory=lambda: _PACKAGE_ROOT / "outputs"
    )

    # Plot selection
    plot_maximum_torque: bool = True
    plot_torque_speed: bool = True
    plot_operating_points: bool = True
    plot_efficiency: bool = True
    plot_torque_envelopes: bool = False

    # Optional cached inputs (MATLAB Configuration.CachedResults /
    # Configuration.ContinuousPeakTorqueCurves)
    cached_results: Optional[pd.DataFrame] = None
    continuous_peak_torque_curves: Optional[Any] = None

    @model_validator(mode="after")
    def _validate_ranges(self) -> "Configuration":
        if self.speed_max < self.speed_min:
            raise ValueError("speed_max must be greater than or equal to speed_min")
        if self.core_loss_time_max < self.core_loss_time_min:
            raise ValueError(
                "core_loss_time_max must be greater than or equal to core_loss_time_min"
            )
        winding_factor = 1.0 + COPPER_TEMPERATURE_COEFFICIENT * (
            self.winding_temperature_c - COPPER_REFERENCE_TEMPERATURE_C
        )
        rotor_factor = 1.0 + COPPER_TEMPERATURE_COEFFICIENT * (
            self.rotor_winding_temperature_c - COPPER_REFERENCE_TEMPERATURE_C
        )
        if winding_factor <= 0 or rotor_factor <= 0:
            raise ValueError(
                "Winding temperatures result in a nonpositive copper resistivity"
            )
        return self

    @property
    def winding_temperature_factor(self) -> float:
        return 1.0 + COPPER_TEMPERATURE_COEFFICIENT * (
            self.winding_temperature_c - COPPER_REFERENCE_TEMPERATURE_C
        )

    @property
    def rotor_winding_temperature_factor(self) -> float:
        return 1.0 + COPPER_TEMPERATURE_COEFFICIENT * (
            self.rotor_winding_temperature_c - COPPER_REFERENCE_TEMPERATURE_C
        )

    @property
    def rs_operating(self) -> float:
        """Stator resistance corrected to the operating temperature."""
        return self.rs * self.winding_temperature_factor

    @property
    def rf_operating(self) -> float:
        """Rotor resistance corrected to the operating temperature."""
        return self.rf * self.rotor_winding_temperature_factor


class DutyCycleConfiguration(BaseModel):
    """Configuration for the drive-cycle analysis."""

    model_config = ConfigDict(extra="forbid")

    drive_cycle_file: Path
    torque_scale: float = Field(ge=0)
    plot_efficiency_over_time: bool = False
