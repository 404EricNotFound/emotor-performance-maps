from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from emotor.config import DutyCycleConfiguration
from emotor.dutycycle import calculate_drive_cycle_performance


def test_duty_cycle_synthetic_constant_maps(tmp_path):
    # Constant loss/efficiency maps make the expected interpolation exact.
    results = pd.DataFrame(
        {
            "SpeedRPM": [0.0, 1000.0, 0.0, 1000.0],
            "Torque": [-100.0, -100.0, 100.0, 100.0],
            "TotalLoss": [100.0, 100.0, 100.0, 100.0],
            "Efficiency": [0.9, 0.9, 0.9, 0.9],
        }
    )
    drive_cycle_csv = tmp_path / "cycle.csv"
    drive_cycle_csv.write_text(
        "Time,Speed,Torque\n"
        "0,0,0\n"
        "1,100,10\n"
        "2,200,0\n"
        "3,100,-10\n"
        "4,2000,10\n"
    )
    cycle = calculate_drive_cycle_performance(
        results,
        DutyCycleConfiguration(drive_cycle_file=drive_cycle_csv, torque_scale=1.0),
    )

    points = cycle.points
    np.testing.assert_allclose(points["TotalLossW"], 100.0)
    np.testing.assert_allclose(points["Efficiency"].iloc[[1, 3, 4]], 0.9)
    np.testing.assert_allclose(points["Efficiency"].iloc[[0, 2]], 0.0)
    np.testing.assert_array_equal(points["OutsideMap"].to_numpy(), [False, False, False, False, True])

    mechanical_power = points["MechanicalPowerW"].to_numpy()
    expected_electrical = np.array(
        [100.0, mechanical_power[1] / 0.9, 100.0, mechanical_power[3] * 0.9, mechanical_power[4] / 0.9]
    )
    np.testing.assert_allclose(points["ElectricalPowerW"], expected_electrical)

    time = points["Time"].to_numpy()
    motoring_mechanical = np.where(points["TorqueNm"] > 0, np.maximum(mechanical_power, 0), 0.0)
    generating_mechanical = np.where(points["TorqueNm"] < 0, np.maximum(-mechanical_power, 0), 0.0)
    motoring_electrical = np.where(points["TorqueNm"] > 0, expected_electrical, 0.0)
    generating_electrical = np.where(
        (points["TorqueNm"] < 0) & (mechanical_power != 0), -expected_electrical, 0.0
    )
    assert cycle.motoring_mechanical_energy_j == pytest.approx(
        np.trapezoid(motoring_mechanical, time)
    )
    assert cycle.regeneration_mechanical_input_energy_j == pytest.approx(
        np.trapezoid(generating_mechanical, time)
    )
    assert cycle.motoring_electrical_energy_j == pytest.approx(
        np.trapezoid(motoring_electrical, time)
    )
    assert cycle.regeneration_electrical_output_energy_j == pytest.approx(
        np.trapezoid(generating_electrical, time)
    )
    assert cycle.outside_map_count == 1


def test_wltp_duty_cycle(small_performance, data_dir):
    result, _ = small_performance
    cycle_config = DutyCycleConfiguration(
        drive_cycle_file=data_dir / "drivecycle" / "WLTP_Class3_drive_cycle.csv",
        torque_scale=1.0,
    )
    cycle = calculate_drive_cycle_performance(result.results, cycle_config)

    assert cycle.sample_count == 1798
    assert len(cycle.points) == cycle.sample_count
    assert cycle.loss_energy_j > 0
    assert cycle.loss_energy_kwh == pytest.approx(cycle.loss_energy_j / 3.6e6)
    assert 0.0 <= cycle.outside_map_count <= cycle.sample_count
    if np.isfinite(cycle.motoring_efficiency):
        assert 0.0 <= cycle.motoring_efficiency <= 1.0
    if np.isfinite(cycle.regeneration_efficiency):
        assert 0.0 <= cycle.regeneration_efficiency <= 1.0
    assert {
        "Time",
        "SpeedRPM",
        "TorqueNm",
        "MechanicalPowerW",
        "ElectricalPowerW",
        "Efficiency",
        "TotalLossW",
        "MotoringLossW",
        "RegenerationLossW",
        "OutsideMap",
    } == set(cycle.points.columns)
