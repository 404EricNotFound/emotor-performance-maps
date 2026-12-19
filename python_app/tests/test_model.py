from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from emotor.config import Configuration
from emotor.model import (
    ac_loss_scaling_factor,
    constraint_mtplt,
    dowell_proximity_function,
    efficiency_from_power,
    operating_point_loss,
)


def test_dowell_matches_octave_reference(reference_dir):
    reference = pd.read_csv(reference_dir / "dowell_reference.csv")
    values = dowell_proximity_function(reference["x"].to_numpy(dtype=float))
    np.testing.assert_allclose(
        values, reference["psi"].to_numpy(dtype=float), rtol=1e-12, atol=1e-12
    )


def test_ac_scaling_matches_octave_reference(reference_dir):
    reference = pd.read_csv(reference_dir / "ac_scaling_reference.csv")
    for row in reference.itertuples(index=False):
        value = ac_loss_scaling_factor(
            np.array([row.speed_rpm]),
            row.temperature_c,
            pole_pairs=4,
            use_hf_dowell=bool(row.use_hf_dowell),
        )[0]
        assert value == pytest.approx(row.scaling_factor, rel=1e-12, abs=1e-12)


def test_efficiency_matches_octave_reference(reference_dir):
    reference = pd.read_csv(reference_dir / "efficiency_reference.csv")
    for include_generator in (False, True):
        subset = reference[reference["include_generator"] == include_generator]
        values = efficiency_from_power(
            subset["speed_rpm"].to_numpy(dtype=float),
            subset["torque"].to_numpy(dtype=float),
            subset["total_loss"].to_numpy(dtype=float),
            include_generator=include_generator,
        )
        expected = subset["efficiency"].to_numpy(dtype=float)
        assert np.array_equal(np.isnan(values), np.isnan(expected))
        mask = ~np.isnan(expected)
        np.testing.assert_allclose(values[mask], expected[mask], rtol=1e-12, atol=1e-12)


def test_constraints_match_octave_reference(model_data, config: Configuration, reference_dir):
    _, interpolators = model_data
    reference = pd.read_csv(reference_dir / "constraint_reference.csv")
    voltage_limit = config.vdc / np.sqrt(3.0)
    for row in reference.itertuples(index=False):
        omega_electrical = config.pole_pairs * (2 * np.pi * row.speed_rpm / 60.0)
        c, ceq = constraint_mtplt(
            [row.If, row.Id, row.Iq],
            row.torque_request,
            omega_electrical,
            voltage_limit,
            interpolators,
            config.rs_operating,
            i_peak_limit=190.0,
        )
        np.testing.assert_allclose(
            c, [row.c_voltage, row.c_current], rtol=1e-9, atol=1e-9
        )
        assert ceq == pytest.approx(row.ceq_torque, rel=1e-9, abs=1e-9)


def test_loss_matches_octave_reference(model_data, config: Configuration, reference_dir):
    _, interpolators = model_data
    reference = pd.read_csv(reference_dir / "loss_reference.csv")
    for row in reference.itertuples(index=False):
        speed_ratio = row.speed_rpm / config.reference_speed_rpm
        loss = operating_point_loss(
            [row.If, row.Id, row.Iq],
            speed_ratio,
            ac_loss_scale=0.0,
            rs_operating=config.rs_operating,
            rf_operating=config.rf_operating,
            interpolators=interpolators,
        )
        assert loss == pytest.approx(row.total_loss_no_ac, rel=1e-9, abs=1e-9)
