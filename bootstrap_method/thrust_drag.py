"""Thrust and drag vs true airspeed (ft/s). PoLA eq. 7.35–7.37."""

from __future__ import annotations

from bootstrap_method.models import Composites


def thrust_lbf(c: Composites, v_tas_fps: float) -> float:
    """Full-throttle thrust T(V)."""
    return c.E + c.F * v_tas_fps**2


def drag_lbf(c: Composites, v_tas_fps: float) -> float:
    """Parasite + induced drag D(V)."""
    return c.G * v_tas_fps**2 + c.H / v_tas_fps**2
