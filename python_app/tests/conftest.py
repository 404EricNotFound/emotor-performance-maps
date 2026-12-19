from __future__ import annotations

from pathlib import Path

import pytest

from emotor.config import Configuration
from emotor.performance import compute_performance, load_model_data

PYTHON_APP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PYTHON_APP_DIR.parent
REFERENCE_DIR = Path(__file__).resolve().parent / "reference"
DATA_DIR = REPO_ROOT / "data"


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def reference_dir() -> Path:
    return REFERENCE_DIR


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return DATA_DIR


@pytest.fixture(scope="session")
def config() -> Configuration:
    return Configuration()


@pytest.fixture(scope="session")
def model_data(config: Configuration):
    return load_model_data(config)


@pytest.fixture(scope="session")
def small_performance(tmp_path_factory):
    output_dir = tmp_path_factory.mktemp("performance_outputs")
    config = Configuration(
        speed_min=0,
        speed_max=500,
        speed_step=250,
        torque_step=100,
        include_generator=True,
        output_directory=output_dir,
    )
    result = compute_performance(
        i_peak_limit=190.0,
        if_limit=6.4,
        generate_plots=False,
        save_results=False,
        configuration=config,
    )
    return result, config
