from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from emotor.maps import (
    MapFormatError,
    load_ac_loss_map,
    load_core_loss_map,
    load_flux_map,
    load_torque_map,
    normalize_current_coordinates,
)


def test_load_default_maps(data_dir):
    flux = load_flux_map(data_dir / "maxwell" / "FluxMap.csv")
    torque = load_torque_map(data_dir / "maxwell" / "TorqueMap.csv")
    core = load_core_loss_map(data_dir / "maxwell" / "CoreLossMap.csv", 5.0, 6.0)
    ac_loss = load_ac_loss_map(data_dir / "motor-cad" / "ACLossMap.csv")

    assert len(flux) == 3750
    assert len(torque) == 3750
    assert len(core) == 3750
    assert list(flux.columns) == ["If", "Id", "Iq", "PsiD", "PsiQ"]
    assert list(torque.columns) == ["If", "Id", "Iq", "AvgTorque"]
    assert list(core.columns) == [
        "If",
        "Id",
        "Iq",
        "EddyCurrentLoss",
        "ExcessLoss",
        "HysteresisLoss",
    ]
    assert len(ac_loss) >= 4
    assert "ACTotalLosses" in ac_loss.columns


def test_load_alternate_polar_maps(data_dir):
    # The _a.csv exports use If/Is/PhaseAdvance coordinates.
    flux = load_flux_map(data_dir / "maxwell" / "FluxMap_a.csv")
    torque = load_torque_map(data_dir / "maxwell" / "TorqueMap_a.csv")
    core = load_core_loss_map(data_dir / "maxwell" / "CoreLossMap_a.csv", 5.0, 6.0)
    assert len(flux) > 0
    assert len(torque) > 0
    assert len(core) > 0
    for frame in (flux, torque, core):
        assert np.all(np.isfinite(frame[["If", "Id", "Iq"]].to_numpy(dtype=float)))


def test_normalize_polar_matches_octave_reference(reference_dir):
    reference = pd.read_csv(reference_dir / "polar_reference.csv")
    frame = pd.DataFrame(
        {
            "If": np.zeros(len(reference)),
            "Is": reference["Is"],
            "PhaseAdvance": reference["PhaseAdvance_deg"],
        }
    )
    normalized = normalize_current_coordinates(frame, "test")
    np.testing.assert_allclose(
        normalized["Id"].to_numpy(), reference["Id"].to_numpy(), rtol=0, atol=1e-12
    )
    np.testing.assert_allclose(
        normalized["Iq"].to_numpy(), reference["Iq"].to_numpy(), rtol=0, atol=1e-12
    )


def test_group_mean_and_core_time_filter(tmp_path):
    torque_csv = tmp_path / "torque.csv"
    torque_csv.write_text(
        "If,Id,Iq,AvgTorque\n"
        "0,0,0,10\n"
        "0,0,0,20\n"
        "0,1,0,30\n"
    )
    torque = load_torque_map(torque_csv)
    assert len(torque) == 2
    first = torque[(torque["If"] == 0) & (torque["Id"] == 0) & (torque["Iq"] == 0)]
    assert first["AvgTorque"].iloc[0] == pytest.approx(15.0)

    core_csv = tmp_path / "core.csv"
    core_csv.write_text(
        "If,Id,Iq,Time,EddyCurrentLoss,ExcessLoss,HysteresisLoss\n"
        "0,0,0,4,100,100,100\n"
        "0,0,0,5,10,20,30\n"
        "0,0,0,6,30,40,50\n"
        "0,0,0,7,200,200,200\n"
    )
    core = load_core_loss_map(core_csv, 5.0, 6.0)
    assert len(core) == 1
    row = core.iloc[0]
    assert row["EddyCurrentLoss"] == pytest.approx(20.0)
    assert row["ExcessLoss"] == pytest.approx(30.0)
    assert row["HysteresisLoss"] == pytest.approx(40.0)


def test_invalid_map_raises(tmp_path):
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("If,Id,AvgTorque\n0,0,10\n")
    with pytest.raises(MapFormatError):
        load_torque_map(bad_csv)
