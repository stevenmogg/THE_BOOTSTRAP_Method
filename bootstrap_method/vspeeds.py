"""Characteristic speeds (PoLA §7.2) and one Part B row."""

from __future__ import annotations

import math

from bootstrap_method.atmosphere import (
    density_altitude_ft_to_sigma,
    kcas_to_true_airspeed_ft_per_s,
    true_airspeed_ft_per_s_to_kcas,
)
from bootstrap_method.composites import composite_parameters
from bootstrap_method.models import BootstrapDataPlate, Composites, OperatingPoint, VSpeedRow
from bootstrap_method.steady_flight import roc_at_vmd_fpm, roc_fpm


def _sqrt_pos(x: float) -> float:
    return math.sqrt(x) if x > 0 else float("nan")


def tas_vmax_fps(c: Composites) -> float:
    """Maximum level-flight TAS (ft/s); PoLA eq. 7.19."""
    inner = c.Q**2 / 4.0 + c.R
    return _sqrt_pos(-c.Q / 2.0 + _sqrt_pos(inner))


def tas_vmin_fps(c: Composites) -> float:
    """Minimum level-flight TAS (ft/s); PoLA eq. 7.21."""
    inner = c.Q**2 / 4.0 + c.R
    return _sqrt_pos(-c.Q / 2.0 - _sqrt_pos(inner))


def tas_vy_fps(c: Composites) -> float:
    """Best-rate-of-climb TAS (ft/s); PoLA eq. 7.24."""
    inner = c.Q**2 / 36.0 - c.R / 3.0
    return _sqrt_pos(-c.Q / 6.0 + _sqrt_pos(inner))


def tas_vx_fps(c: Composites) -> float:
    """Best-angle-of-climb TAS (ft/s); PoLA eq. 7.27."""
    return (-c.R) ** 0.25


def tas_vbg_fps(c: Composites) -> float:
    """Best-glide TAS (ft/s); PoLA eq. 7.31."""
    return c.U**0.25


def tas_vmd_fps(c: Composites) -> float:
    """Minimum-sink TAS (ft/s); PoLA eq. 7.33."""
    return (c.U / 3.0) ** 0.25


def aocmax_deg(c: Composites, gross_weight_lbf: float) -> float:
    """Maximum climb angle (deg); PoLA eq. 7.44."""
    rad = math.asin(max(-1.0, min(1.0, (c.E - 2.0 * math.sqrt(-c.K * c.H)) / gross_weight_lbf)))
    return math.degrees(rad)


def bga_deg(c: Composites, gross_weight_lbf: float) -> float:
    """Best glide angle magnitude (deg); PoLA eq. 7.51."""
    rad = math.asin(max(-1.0, min(1.0, 2.0 * math.sqrt(c.G * c.H) / gross_weight_lbf)))
    return abs(math.degrees(rad))


def vspeed_row(bdp: BootstrapDataPlate, op: OperatingPoint) -> VSpeedRow:
    """Full Part B row at one density altitude and weight."""
    c = composite_parameters(bdp, op)
    sigma = density_altitude_ft_to_sigma(op.density_altitude_ft)
    w = op.gross_weight_lbf

    vm_t = tas_vmax_fps(c)
    vmin_t = tas_vmin_fps(c)
    vy_t = tas_vy_fps(c)
    vx_t = tas_vx_fps(c)
    vbg_t = tas_vbg_fps(c)
    vmd_t = tas_vmd_fps(c)

    vm_k = true_airspeed_ft_per_s_to_kcas(vm_t, sigma) if not math.isnan(vm_t) else float("nan")
    vmin_k = true_airspeed_ft_per_s_to_kcas(vmin_t, sigma) if not math.isnan(vmin_t) else float("nan")
    vy_k = true_airspeed_ft_per_s_to_kcas(vy_t, sigma) if not math.isnan(vy_t) else float("nan")
    vx_k = true_airspeed_ft_per_s_to_kcas(vx_t, sigma) if not math.isnan(vx_t) else float("nan")
    vbg_k = true_airspeed_ft_per_s_to_kcas(vbg_t, sigma) if not math.isnan(vbg_t) else float("nan")
    vmd_k = true_airspeed_ft_per_s_to_kcas(vmd_t, sigma) if not math.isnan(vmd_t) else float("nan")

    rocmax = roc_fpm(c, vy_t, w) if not math.isnan(vy_t) else float("nan")
    rosmin = -roc_at_vmd_fpm(c, vmd_t, w) if not math.isnan(vmd_t) else float("nan")

    return VSpeedRow(
        density_altitude_ft=op.density_altitude_ft,
        vm_kcas=vm_k,
        vmin_kcas=vmin_k,
        vx_kcas=vx_k,
        aocmax_deg=aocmax_deg(c, w),
        vy_kcas=vy_k,
        rocmax_fpm=rocmax,
        vbg_kcas=vbg_k,
        bga_deg=bga_deg(c, w),
        vmd_kcas=vmd_k,
        rosmin_fpm=rosmin,
    )


def level_flight_kcas_range_hint(bdp: BootstrapDataPlate, op: OperatingPoint) -> tuple[float, float]:
    """Return (Vm, VM) in KCAS for quick level-flight band (may be NaN if out of envelope)."""
    c = composite_parameters(bdp, op)
    sigma = density_altitude_ft_to_sigma(op.density_altitude_ft)
    lo = tas_vmin_fps(c)
    hi = tas_vmax_fps(c)
    if math.isnan(lo) or math.isnan(hi):
        return float("nan"), float("nan")
    return (
        true_airspeed_ft_per_s_to_kcas(lo, sigma),
        true_airspeed_ft_per_s_to_kcas(hi, sigma),
    )
