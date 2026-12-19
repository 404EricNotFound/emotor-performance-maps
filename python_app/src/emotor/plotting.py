"""Matplotlib visualizations for the performance analysis.

The numerical pipeline is independent of plotting; these functions reproduce
the main MATLAB figures with a simplified layout and save them as PNG files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib import pyplot as plt
from scipy.interpolate import LinearNDInterpolator

from .config import Configuration
from .interpolation import MapInterpolators
from .maps import CURRENT_COORDINATES


def plot_torque_speed(results: pd.DataFrame, curve: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots()
    for label, group in curve.groupby("Curve"):
        ax.plot(group["SpeedRPM"], group["TorqueNm"], "-o", label=label)
    scatter = ax.scatter(
        results["SpeedRPM"], results["Torque"], c=results["IfRef"], s=20, cmap="viridis"
    )
    fig.colorbar(scatter, ax=ax, label="If [A]")
    ax.set_xlabel("Speed [rpm]")
    ax.set_ylabel("Torque [Nm]")
    ax.set_title("Torque versus Speed")
    ax.grid(True)
    ax.legend()
    return fig


def _id_iq_contours(
    ax,
    config: Configuration,
    interpolators: MapInterpolators,
    i_peak_limit: float,
    if_limit: float,
):
    grid = interpolators.grid
    id_axis, iq_axis = grid.axes[1], grid.axes[2]
    if_max = min(float(np.max(grid.axes[0])), if_limit)
    id_contour = np.linspace(id_axis[0], id_axis[-1], 150)
    iq_contour = np.linspace(iq_axis[0], iq_axis[-1], 150)
    id_grid, iq_grid = np.meshgrid(id_contour, iq_contour)

    torque_contour = interpolators.torque(
        np.full_like(id_grid, if_max), id_grid, iq_grid
    )
    torque_contour[np.hypot(id_grid, iq_grid) > i_peak_limit] = np.nan
    finite = torque_contour[np.isfinite(torque_contour)]
    if finite.size:
        levels = np.arange(0, 50 * np.floor(np.max(finite) / 50) + 1, 50)
        if len(levels) > 1:
            ax.contour(id_grid, iq_grid, torque_contour, levels=levels, colors="k", linewidths=0.5)

    omega_max = config.pole_pairs * (2 * np.pi * config.speed_max / 60.0)
    psi_d = interpolators.psi_d(np.full_like(id_grid, if_max), id_grid, iq_grid)
    psi_q = interpolators.psi_q(np.full_like(id_grid, if_max), id_grid, iq_grid)
    vd = config.rs_operating * id_grid - omega_max * psi_q
    vq = config.rs_operating * iq_grid + omega_max * psi_d
    voltage_contour = np.hypot(vd, vq)
    voltage_contour[np.hypot(id_grid, iq_grid) > i_peak_limit] = np.nan
    voltage_limit = config.vdc / np.sqrt(3.0)
    ax.contour(
        id_grid,
        iq_grid,
        voltage_contour,
        levels=[voltage_limit],
        colors="r",
        linestyles="--",
        linewidths=1.5,
    )

    theta = np.linspace(0, 2 * np.pi, 500)
    ax.plot(i_peak_limit * np.cos(theta), i_peak_limit * np.sin(theta), "k--", linewidth=1)
    ax.set_xlabel("Id [A]")
    ax.set_ylabel("Iq [A]")
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True)


def plot_id_iq_operating_points(
    results: pd.DataFrame,
    config: Configuration,
    interpolators: MapInterpolators,
    i_peak_limit: float,
    if_limit: float,
    maximum_only: bool,
) -> Figure:
    fig, ax = plt.subplots()
    _id_iq_contours(ax, config, interpolators, i_peak_limit, if_limit)
    data = results
    if maximum_only:
        data = (
            results.sort_values("Torque", ascending=False, kind="stable")
            .drop_duplicates("SpeedRPM", keep="first")
        )
        color_values = data["IfRef"]
        color_label = "If [A]"
        title = f"Maximum Torque Points and Torque Isolines (If = {if_limit:.1f} A)"
    else:
        color_values = data["SpeedRPM"]
        color_label = "Speed [rpm]"
        title = f"All Operating Points and Torque Isolines (If = {if_limit:.1f} A)"
    scatter = ax.scatter(
        data["IdRef"], data["IqRef"], c=color_values, s=30, cmap="viridis"
    )
    fig.colorbar(scatter, ax=ax, label=color_label)
    ax.set_title(title)
    return fig


def plot_efficiency_map(results: pd.DataFrame, config: Configuration) -> Figure:
    valid = np.isfinite(results["Efficiency"])
    points = results.loc[valid, ["SpeedRPM", "Torque"]].drop_duplicates()
    values = results.loc[valid, "Efficiency"].to_numpy(dtype=float)
    coords = points.to_numpy(dtype=float)

    speed_grid = np.linspace(results["SpeedRPM"].min(), results["SpeedRPM"].max(), 400)
    torque_grid = np.linspace(0, results["Torque"].max(), 300)
    speed_mesh, torque_mesh = np.meshgrid(speed_grid, torque_grid)
    interpolant = LinearNDInterpolator(coords, values, fill_value=np.nan)
    efficiency_mesh = interpolant(speed_mesh, torque_mesh)

    max_curve = (
        results.sort_values("Torque", ascending=False, kind="stable")
        .drop_duplicates("SpeedRPM", keep="first")
        .sort_values("SpeedRPM")
    )
    max_torque_mesh = np.interp(
        speed_mesh, max_curve["SpeedRPM"], max_curve["Torque"], left=np.nan, right=np.nan
    )
    efficiency_mesh[torque_mesh > max_torque_mesh] = np.nan
    efficiency_mesh = np.clip(efficiency_mesh, 0.0, 1.0)

    fig, ax = plt.subplots()
    contourf = ax.contourf(speed_mesh, torque_mesh, efficiency_mesh, levels=np.linspace(0, 1, 101))
    ax.plot(max_curve["SpeedRPM"], max_curve["Torque"], "k-", linewidth=1.5)
    ax.set_xlabel("Speed [rpm]")
    ax.set_ylabel("Torque [Nm]")
    ax.set_title("Motor Efficiency Map" if not config.include_generator else "Motor and Generator Efficiency Map")
    ax.grid(True)
    fig.colorbar(contourf, ax=ax, label="Efficiency [frac]")
    return fig


def plot_torque_envelopes(curves: dict[str, pd.DataFrame]) -> Figure:
    fig, (ax_torque, ax_power) = plt.subplots(1, 2, figsize=(11, 4.5))
    for name, style in (("Continuous", "-"), ("Peak", "--")):
        curve = curves[name]
        ax_torque.plot(curve["SpeedRPM"], curve["TorqueNm"], style, label=name)
        power_kw = curve["TorqueNm"] * curve["SpeedRPM"] * (2 * np.pi / 60.0) / 1000.0
        ax_power.plot(curve["SpeedRPM"], power_kw, style, label=name)
    ax_torque.set_xlabel("Speed [rpm]")
    ax_torque.set_ylabel("Torque [Nm]")
    ax_torque.set_title("Continuous and Peak Torque Envelopes")
    ax_torque.grid(True)
    ax_torque.legend()
    ax_power.set_xlabel("Speed [rpm]")
    ax_power.set_ylabel("Power [kW]")
    ax_power.set_title("Continuous and Peak Power Envelopes")
    ax_power.grid(True)
    ax_power.legend()
    return fig


def generate_plots(
    results: pd.DataFrame,
    torque_speed_curve: pd.DataFrame,
    config: Configuration,
    interpolators: MapInterpolators,
    i_peak_limit: float,
    if_limit: float,
    include_efficiency: bool,
    continuous_peak_curves: Optional[dict[str, pd.DataFrame]],
) -> list[Path]:
    """Generate the selected figures and save them under ``output_directory/plots``."""
    output_dir = Path(config.output_directory) / "plots"
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def save(fig: Figure, name: str) -> None:
        path = output_dir / name
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        written.append(path)

    if config.plot_torque_speed:
        save(plot_torque_speed(results, torque_speed_curve), "torque_speed.png")
    if config.plot_maximum_torque:
        save(
            plot_id_iq_operating_points(
                results, config, interpolators, i_peak_limit, if_limit, maximum_only=True
            ),
            "maximum_torque_id_iq.png",
        )
    if config.plot_operating_points:
        save(
            plot_id_iq_operating_points(
                results, config, interpolators, i_peak_limit, if_limit, maximum_only=False
            ),
            "operating_points_id_iq.png",
        )
    if include_efficiency and config.plot_efficiency:
        save(plot_efficiency_map(results, config), "efficiency_map.png")
    if continuous_peak_curves is not None:
        save(plot_torque_envelopes(continuous_peak_curves), "torque_envelopes.png")
    return written
