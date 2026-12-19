"""Physical constants used by the electric machine performance model.

Values mirror ``ElectricMachinePerformance.m`` (MATLAB).
"""

from __future__ import annotations

import numpy as np

# AC loss reference operating point
AC_LOSS_REFERENCE_SPEED_RPM = 2500.0
COPPER_REFERENCE_TEMPERATURE_C = 20.0
AC_LOSS_REFERENCE_TEMPERATURE_C = COPPER_REFERENCE_TEMPERATURE_C

# Copper material properties
COPPER_TEMPERATURE_COEFFICIENT = 0.00393  # 1/K
COPPER_RESISTIVITY_REFERENCE = 1.724e-8  # Ohm*m at 20 C
COPPER_BUNDLE_HEIGHT = 2.38212126696912e-3  # m

# Permeability of free space (H/m)
MU_0 = 4e-7 * np.pi

# Constraint tolerance used by the MATLAB optimizer options
CONSTRAINT_TOLERANCE = 1e-6
