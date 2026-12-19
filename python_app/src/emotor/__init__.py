"""Python port of the MATLAB Electric Machine Performance Maps application."""

from .config import Configuration, DutyCycleConfiguration
from .performance import PerformanceResult, compute_performance

__version__ = "2.3.0"

__all__ = [
    "Configuration",
    "DutyCycleConfiguration",
    "PerformanceResult",
    "compute_performance",
    "__version__",
]
