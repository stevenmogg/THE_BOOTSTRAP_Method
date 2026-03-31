"""Density ratio σ and engine drop-off φ vs density altitude (ISA troposphere)."""

from __future__ import annotations

import math

from bootstrap_method.constants import (
    Exponent_density_ratio,
    KNOTS_TO_FPS,
    Lapse_ISA_K_PER_M,
    T0_ISA_K,
)


def density_altitude_ft_to_sigma(density_altitude_ft: float) -> float:
    """ρ/ρ₀ for ISA troposphere at the given density altitude (ft)."""
    h_m = density_altitude_ft * 0.3048
    t_k = T0_ISA_K - Lapse_ISA_K_PER_M * h_m
    return (t_k / T0_ISA_K) ** Exponent_density_ratio


def engine_dropoff_factor(sigma: float, c: float) -> float:
    """φ = (σ − C) / (1 − C); spreadsheet cell PHI (bootstp1)."""
    return (sigma - c) / (1.0 - c)


def sigma_from_pressure_altitude_ft_and_oat_f(pressure_altitude_ft: float, oat_f: float) -> float:
    """
    Density ratio σ = ρ/ρ₀ using ISA pressure at the given pressure altitude and actual OAT (°F).

    Matches bootstp1 intermediate cells (e.g. Sigma_x, Sigma_bg) when PA and midpoint OAT
    match the spreadsheet climb/glide blocks.
    """
    p0_pa = 101_325.0
    t0_k = T0_ISA_K
    lapse = Lapse_ISA_K_PER_M
    r_air = 287.05
    g = 9.80665
    h_m = pressure_altitude_ft * 0.3048
    t_isa_k = t0_k - lapse * h_m
    if t_isa_k <= 1.0:
        t_isa_k = 216.65
    expo = g / (r_air * lapse)
    p_h = p0_pa * (t_isa_k / t0_k) ** expo
    t_act_k = (oat_f - 32.0) * 5.0 / 9.0 + 273.15
    if t_act_k <= 1.0:
        raise ValueError("OAT yields non-physical temperature")
    return (p_h / p0_pa) * (t0_k / t_act_k)


def kcas_to_true_airspeed_ft_per_s(kcas: float, sigma: float) -> float:
    """True airspeed (ft/s) from calibrated airspeed (KCAS) and density ratio."""
    return (kcas * KNOTS_TO_FPS) / math.sqrt(sigma)


def true_airspeed_ft_per_s_to_kcas(v_fps: float, sigma: float) -> float:
    """KCAS from true airspeed (ft/s) and density ratio."""
    return (v_fps * math.sqrt(sigma)) / KNOTS_TO_FPS
