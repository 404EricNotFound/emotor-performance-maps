from __future__ import annotations

import numpy as np
import pandas as pd


def test_complete_grid_detected(model_data):
    map_df, interpolators = model_data
    assert interpolators.uses_complete_grid
    assert interpolators.grid_size == (6, 25, 25)
    assert len(map_df) == 3750


def test_interpolation_matches_octave_reference(model_data, reference_dir):
    _, interpolators = model_data
    reference = pd.read_csv(reference_dir / "interpolation_reference.csv")
    if_value = reference["If"].to_numpy(dtype=float)
    id_value = reference["Id"].to_numpy(dtype=float)
    iq_value = reference["Iq"].to_numpy(dtype=float)

    python_values = {
        "Torque": interpolators.torque(if_value, id_value, iq_value),
        "PsiD": interpolators.psi_d(if_value, id_value, iq_value),
        "PsiQ": interpolators.psi_q(if_value, id_value, iq_value),
        "EddyCurrentLoss": interpolators.eddy(if_value, id_value, iq_value),
        "ExcessLoss": interpolators.excess(if_value, id_value, iq_value),
        "HysteresisLoss": interpolators.hyst(if_value, id_value, iq_value),
    }
    for column, values in python_values.items():
        expected = reference[column].to_numpy(dtype=float)
        values = np.asarray(values, dtype=float)
        nan_mask = np.isnan(expected)
        assert np.array_equal(np.isnan(values), nan_mask), column
        if np.any(~nan_mask):
            np.testing.assert_allclose(
                values[~nan_mask], expected[~nan_mask], rtol=1e-9, atol=1e-9, err_msg=column
            )


def test_interpolator_is_exact_at_map_nodes(model_data):
    map_df, interpolators = model_data
    sample = map_df.sample(n=50, random_state=0)
    if_value = sample["If"].to_numpy(dtype=float)
    id_value = sample["Id"].to_numpy(dtype=float)
    iq_value = sample["Iq"].to_numpy(dtype=float)
    np.testing.assert_allclose(
        interpolators.torque(if_value, id_value, iq_value),
        sample["AvgTorque"].to_numpy(dtype=float),
        rtol=1e-12,
        atol=1e-12,
    )
    np.testing.assert_allclose(
        interpolators.psi_d(if_value, id_value, iq_value),
        sample["PsiD"].to_numpy(dtype=float),
        rtol=1e-12,
        atol=1e-12,
    )


def test_ac_loss_matches_octave_reference(model_data, reference_dir):
    """Compare scattered AC-loss interpolation with the Octave reference.

    The AC map is irregular, so both Octave and SciPy build a Delaunay
    triangulation. For co-spherical point sets the triangulation is not unique;
    most query points match to machine precision, while points inside ambiguous
    cells can differ by a few percent. This is a known numerical difference
    with respect to any scattered-interpolant implementation.
    """
    _, interpolators = model_data
    reference = pd.read_csv(reference_dir / "ac_loss_reference.csv")
    values = interpolators.ac_loss_at(
        reference["If"].to_numpy(dtype=float),
        reference["Id"].to_numpy(dtype=float),
        reference["Iq"].to_numpy(dtype=float),
    )
    expected = reference["ACTotalLosses"].to_numpy(dtype=float)
    relative = np.abs(values - expected) / np.maximum(np.abs(expected), 1e-12)
    assert np.median(relative) < 1e-9
    assert np.max(relative) < 0.1


def test_ac_loss_exact_at_map_nodes(model_data, data_dir):
    _, interpolators = model_data
    from emotor.maps import load_ac_loss_map

    ac_map = load_ac_loss_map(data_dir / "motor-cad" / "ACLossMap.csv")
    values = interpolators.ac_loss_at(
        ac_map["If"].to_numpy(dtype=float),
        ac_map["Id"].to_numpy(dtype=float),
        ac_map["Iq"].to_numpy(dtype=float),
    )
    np.testing.assert_allclose(
        values, ac_map["ACTotalLosses"].to_numpy(dtype=float), rtol=1e-12, atol=1e-12
    )
