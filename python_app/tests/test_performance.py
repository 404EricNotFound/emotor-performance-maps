from __future__ import annotations

import numpy as np

from emotor.config import Configuration
from emotor.performance import FINAL_RESULT_COLUMNS, compute_performance


def test_results_structure(small_performance):
    result, _ = small_performance
    assert list(result.results.columns) == FINAL_RESULT_COLUMNS
    assert not result.results.empty
    finite_efficiency = result.results["Efficiency"].dropna()
    assert np.all((finite_efficiency >= 0) & (finite_efficiency <= 1))
    assert result.optimization_stats is not None
    assert result.optimization_stats.converged == len(result.results)


def test_torque_speed_curve_envelope(small_performance):
    result, config = small_performance
    curve = result.torque_speed_curve
    motor_curve = curve[curve["Curve"] == "Maximum motor torque"]
    expected_max = result.results.groupby("SpeedRPM")["Torque"].max().sort_index()
    np.testing.assert_allclose(
        motor_curve.sort_values("SpeedRPM")["TorqueNm"].to_numpy(),
        expected_max.to_numpy(),
        rtol=1e-12,
        atol=1e-12,
    )
    if config.include_generator:
        generator_curve = curve[curve["Curve"] == "Maximum generator torque"]
        expected_min = result.results.groupby("SpeedRPM")["Torque"].min().sort_index()
        np.testing.assert_allclose(
            generator_curve.sort_values("SpeedRPM")["TorqueNm"].to_numpy(),
            expected_min.to_numpy(),
            rtol=1e-12,
            atol=1e-12,
        )


def test_cached_results_and_save(small_performance, tmp_path):
    result, config = small_performance
    cached_config = config.model_copy(
        update={"cached_results": result.results, "output_directory": tmp_path}
    )
    cached_result = compute_performance(
        i_peak_limit=190.0,
        if_limit=6.4,
        generate_plots=False,
        save_results=True,
        configuration=cached_config,
    )
    assert cached_result.optimization_stats is None
    np.testing.assert_allclose(
        cached_result.results["TotalLoss"].to_numpy(),
        result.results["TotalLoss"].to_numpy(),
        rtol=1e-12,
        atol=1e-12,
    )
    assert (tmp_path / "MTPLT_Surface.csv").is_file()
    assert (tmp_path / "TorqueSpeed_IPeak_190A_If_6.4A.csv").is_file()
