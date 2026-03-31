"""Bootstrap composite parameters E, F, G, H, K, Q, R, U (PoLA eq. 7.1–7.18 area)."""

from __future__ import annotations

import math

from bootstrap_method.atmosphere import density_altitude_ft_to_sigma, engine_dropoff_factor
from bootstrap_method.constants import RHO0_SLUG_FT3
from bootstrap_method.models import BootstrapDataPlate, Composites, OperatingPoint


def torque_reference_ft_lbf(bdp: BootstrapDataPlate) -> float:
    """M₀ = P₀ / (2π n); P₀ in ft·lbf/s, n in rev/s."""
    return bdp.power_ft_lbf_per_s / (2.0 * math.pi * bdp.engine_speed_rps)


def composite_parameters(bdp: BootstrapDataPlate, op: OperatingPoint) -> Composites:
    """Sea-level–referenced composites scaled to (W, h_ρ)."""
    sigma = density_altitude_ft_to_sigma(op.density_altitude_ft)
    phi = engine_dropoff_factor(sigma, bdp.engine_dropoff_c)
    w = op.gross_weight_lbf
    s = bdp.wing_area_s_ft2
    b = bdp.wing_span_b_ft
    d = bdp.prop_diameter_d_ft
    ar = bdp.aspect_ratio

    m = bdp.prop_polar_slope_m
    m0 = torque_reference_ft_lbf(bdp)

    e0 = m * m0 * 2.0 * math.pi / d
    f0 = RHO0_SLUG_FT3 * d**2 * bdp.prop_polar_intercept_b
    g0 = RHO0_SLUG_FT3 * s * bdp.parasite_cd0 / 2.0
    h0 = 2.0 * w**2 / (RHO0_SLUG_FT3 * s * math.pi * bdp.oswald_e * ar)
    k0 = f0 - g0
    q0 = e0 / k0
    r0 = h0 / k0
    u0 = h0 / g0

    return Composites(
        E=phi * e0,
        F=sigma * f0,
        G=sigma * g0,
        H=h0 / sigma,
        K=sigma * k0,
        Q=phi * q0 / sigma,
        R=r0 / (sigma**2),
        U=u0 / (sigma**2),
    )
