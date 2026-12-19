"""Interpolation utilities reproducing the MATLAB ``griddedInterpolant`` and
``scatteredInterpolant`` behavior used by the performance model.

- Complete Cartesian grids use linear interpolation with NaN outside the
  grid (MATLAB ``'linear', 'none'``).
- Irregular point sets use linear interpolation on the Delaunay
  triangulation with NaN outside the convex hull.
- The AC loss map uses linear interpolation inside the hull and nearest
  neighbor extrapolation outside it (MATLAB ``'linear', 'nearest'``).
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator, RegularGridInterpolator

from .maps import CURRENT_COORDINATES


def _broadcast_points(*coordinates: np.ndarray) -> np.ndarray:
    """Broadcast coordinates and stack them along a new last axis."""
    arrays = np.broadcast_arrays(*[np.asarray(c, dtype=float) for c in coordinates])
    return np.stack(arrays, axis=-1)


class MapGrid:
    """Holds the current-coordinate grid and builds interpolators for its values."""

    def __init__(self, map_df: pd.DataFrame):
        self.map_df = map_df.reset_index(drop=True)
        self.axes = [
            np.unique(self.map_df[col].to_numpy(dtype=float)) for col in CURRENT_COORDINATES
        ]
        self.grid_size = tuple(len(axis) for axis in self.axes)

        indices = []
        valid = True
        for col, axis in zip(CURRENT_COORDINATES, self.axes):
            values = self.map_df[col].to_numpy(dtype=float)
            idx = np.searchsorted(axis, values)
            idx_clipped = np.clip(idx, 0, len(axis) - 1)
            if not np.all(axis[idx_clipped] == values):
                valid = False
            indices.append(idx_clipped)
        self._indices = indices
        self._valid_coordinates = valid

        self.is_complete_grid = False
        if valid and all(size >= 2 for size in self.grid_size):
            linear = np.ravel_multi_index(
                tuple(indices), self.grid_size, order="F"
            )
            self.is_complete_grid = len(linear) == int(np.prod(self.grid_size)) and np.array_equal(
                np.sort(linear), np.arange(int(np.prod(self.grid_size)))
            )
            self._linear_indices = linear
        else:
            self._linear_indices = None

    @property
    def points(self) -> np.ndarray:
        return self.map_df[CURRENT_COORDINATES].to_numpy(dtype=float)

    def build_interpolator(self, values: np.ndarray) -> "MapInterpolator":
        return MapInterpolator(self, np.asarray(values, dtype=float))


class MapInterpolator:
    """Linear interpolator over the ``(If, Id, Iq)`` map domain."""

    def __init__(self, grid: MapGrid, values: np.ndarray):
        self.grid = grid
        self.values = values
        if grid.is_complete_grid:
            order = np.argsort(grid._linear_indices, kind="stable")
            sorted_values = values[order]
            # MATLAB reshape uses column-major order: reproduce with order='F'.
            grid_values = sorted_values.reshape(grid.grid_size, order="F")
            self._rgi = RegularGridInterpolator(
                tuple(grid.axes),
                grid_values,
                method="linear",
                bounds_error=False,
                fill_value=np.nan,
            )
            self._nd = None
        else:
            self._rgi = None
            self._nd = LinearNDInterpolator(grid.points, values, fill_value=np.nan)

    def __call__(self, If, Id, Iq) -> np.ndarray:
        scalar_input = all(np.asarray(c).ndim == 0 for c in (If, Id, Iq))
        points = _broadcast_points(If, Id, Iq)
        if points.ndim == 1:
            points = points.reshape(1, -1)
        if self._rgi is not None:
            result = self._rgi(points)
        else:
            result = self._nd(points)
        if scalar_input:
            return np.asarray(result).reshape(-1)[0]
        return result


class ScatteredLinearNearestInterpolator:
    """Linear interpolation inside the convex hull, nearest outside it.

    Equivalent to MATLAB ``scatteredInterpolant(..., 'linear', 'nearest')``.
    Works in any number of dimensions (2 for duty-cycle maps, 3 for AC losses).
    """

    def __init__(self, points: np.ndarray, values: np.ndarray):
        points = np.asarray(points, dtype=float)
        values = np.asarray(values, dtype=float)
        self._linear = LinearNDInterpolator(points, values, fill_value=np.nan)
        self._nearest = NearestNDInterpolator(points, values)

    def __call__(self, *coordinates) -> np.ndarray:
        scalar_input = all(np.asarray(c).ndim == 0 for c in coordinates)
        points = _broadcast_points(*coordinates)
        if points.ndim == 1:
            points = points.reshape(1, -1)
        result = np.asarray(self._linear(points), dtype=float)
        mask = ~np.isfinite(result)
        if np.any(mask):
            flat_points = points.reshape(-1, points.shape[-1])
            flat_result = result.reshape(-1)
            flat_mask = mask.reshape(-1)
            flat_result[flat_mask] = self._nearest(flat_points[flat_mask])
            result = flat_result.reshape(result.shape)
        if scalar_input:
            return result.reshape(-1)[0]
        return result


class MapInterpolators:
    """Collection of interpolators sharing the same current-coordinate grid."""

    def __init__(self, map_df: pd.DataFrame, ac_loss_df: Optional[pd.DataFrame] = None):
        self.grid = MapGrid(map_df)
        self.torque = self.grid.build_interpolator(map_df["AvgTorque"].to_numpy(dtype=float))
        self.psi_d = self.grid.build_interpolator(map_df["PsiD"].to_numpy(dtype=float))
        self.psi_q = self.grid.build_interpolator(map_df["PsiQ"].to_numpy(dtype=float))
        self.eddy = self.grid.build_interpolator(
            map_df["EddyCurrentLoss"].to_numpy(dtype=float)
        )
        self.excess = self.grid.build_interpolator(
            map_df["ExcessLoss"].to_numpy(dtype=float)
        )
        self.hyst = self.grid.build_interpolator(
            map_df["HysteresisLoss"].to_numpy(dtype=float)
        )
        self.ac_loss: Optional[ScatteredLinearNearestInterpolator] = None
        if ac_loss_df is not None:
            points = ac_loss_df[CURRENT_COORDINATES].to_numpy(dtype=float)
            values = ac_loss_df["ACTotalLosses"].to_numpy(dtype=float)
            self.ac_loss = ScatteredLinearNearestInterpolator(points, values)

    @property
    def uses_complete_grid(self) -> bool:
        return self.grid.is_complete_grid

    @property
    def grid_size(self) -> tuple[int, int, int]:
        return self.grid.grid_size

    def ac_loss_at(self, If, Id, Iq) -> np.ndarray:
        if self.ac_loss is None:
            raise ValueError("No AC loss map was provided.")
        return self.ac_loss(If, Id, Iq)
