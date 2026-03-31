"""ROC, AOC, power-off sink, glide angle at a given true airspeed. PoLA eq. 7.39–7.41."""

from __future__ import annotations

import math

from bootstrap_method.models import Composites
from bootstrap_method.thrust_drag import drag_lbf, thrust_lbf


def roc_fpm(c: Composites, v_tas_fps: float, gross_weight_lbf: float) -> float:
    """Full-throttle rate of climb (ft/min), positive up."""
    num = c.E * v_tas_fps + c.K * v_tas_fps**3 - c.H / v_tas_fps
    return 60.0 * num / gross_weight_lbf


def angle_of_climb_deg(c: Composites, v_tas_fps: float, gross_weight_lbf: float) -> float:
    """Climb angle (deg) from excess thrust (matches small-angle PoLA forms)."""
    t = thrust_lbf(c, v_tas_fps)
    d = drag_lbf(c, v_tas_fps)
    return math.degrees(math.asin(max(-1.0, min(1.0, (t - d) / gross_weight_lbf))))


def angle_of_climb_from_roc_deg(roc_fpm: float, v_tas_fps: float) -> float:
    """γ = arcsin(ROC / (60 V)); matches bootstp1 Part C AOC column."""
    if v_tas_fps <= 0:
        return float("nan")
    s = max(-1.0, min(1.0, roc_fpm / (60.0 * v_tas_fps)))
    return math.degrees(math.asin(s))


def glide_angle_from_ros_deg(ros_fpm: float, v_tas_fps: float) -> float:
    """γ = arcsin(ROS / (60 V)); matches bootstp1 Part C AOS column (idle glide)."""
    if v_tas_fps <= 0:
        return float("nan")
    s = max(-1.0, min(1.0, ros_fpm / (60.0 * v_tas_fps)))
    return math.degrees(math.asin(s))


def power_off_sink_fpm(c: Composites, v_tas_fps: float, gross_weight_lbf: float) -> float:
    """Idle glide: rate of sink magnitude (ft/min), positive downward."""
    d = drag_lbf(c, v_tas_fps)
    return 60.0 * d * v_tas_fps / gross_weight_lbf


def power_off_glide_angle_deg(c: Composites, gross_weight_lbf: float) -> float:
    """Best-glide angle magnitude (deg) from 2√(GH)/W; PoLA eq. 7.51."""
    return abs(math.degrees(math.asin(max(-1.0, min(1.0, 2.0 * math.sqrt(c.G * c.H) / gross_weight_lbf)))))


def roc_at_vmd_fpm(c: Composites, vmd_tas_fps: float, gross_weight_lbf: float) -> float:
    """Vertical speed (ft/min) at minimum-descent airspeed; negative is sink."""
    roc = (-c.G * vmd_tas_fps**3 - c.H / vmd_tas_fps) / gross_weight_lbf
    return 60.0 * roc
