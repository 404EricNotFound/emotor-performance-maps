from __future__ import annotations

import numpy as np

from emotor.config import Configuration
from emotor.optimization import matlab_colon, solve_operating_points
from emotor.performance import load_model_data


def test_matlab_colon():
    np.testing.assert_array_equal(
        matlab_colon(0.0, 250.0, 5000.0), np.arange(0.0, 5001.0, 250.0)
    )
    np.testing.assert_array_equal(matlab_colon(0.0, 100.0, 250.0), [0.0, 100.0, 200.0])
    assert matlab_colon(10.0, 5.0, 0.0).size == 0


def test_solve_small_grid_satisfies_constraints():
    config = Configuration(speed_min=0, speed_max=500, speed_step=250, torque_step=100)
    map_df, interpolators = load_model_data(config)
    results, stats = solve_operating_points(config, 190.0, 6.4, interpolators, map_df)

    assert not results.empty
    assert stats.converged == len(results)
    voltage_limit = config.vdc / np.sqrt(3.0)
    assert np.all(results["VoltagePeak"].to_numpy() <= voltage_limit + 1e-6)
    current_peak = np.hypot(results["IdRef"].to_numpy(), results["IqRef"].to_numpy())
    assert np.all(current_peak <= 190.0 + 1e-6)
    assert np.all(np.isfinite(results["TotalLoss"].to_numpy()))
    assert np.all(results["TotalLoss"].to_numpy() >= 0)
