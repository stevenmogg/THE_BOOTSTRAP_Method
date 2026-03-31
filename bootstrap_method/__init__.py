"""Bootstrap-method performance core (fixed-pitch, full throttle / idle)."""

from bootstrap_method.composites import composite_parameters, torque_reference_ft_lbf
from bootstrap_method.kias import kias_to_kcas
from bootstrap_method.models import (
    BootstrapDataPlate,
    Composites,
    OperatingPoint,
    SpeedPerformanceRow,
    VSpeedRow,
)
from bootstrap_method.tables import part_b_table, performance_vs_speed
from bootstrap_method.vspeeds import vspeed_row

__all__ = [
    "BootstrapDataPlate",
    "Composites",
    "OperatingPoint",
    "SpeedPerformanceRow",
    "VSpeedRow",
    "composite_parameters",
    "kias_to_kcas",
    "part_b_table",
    "performance_vs_speed",
    "torque_reference_ft_lbf",
    "vspeed_row",
]
__version__ = "0.1.0"
