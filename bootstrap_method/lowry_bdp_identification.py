"""
Identify Bootstrap Data Plate drag and prop-polar parameters from Lowry sawtooth inputs.

Algebra matches bootstp1.xls cells B44–B47 (Cessna 172 example parity in tests).

B44: xls decompile is ambiguous; the workbook value matches W*dh/(V_TAS^3*sigma*rho0*dt*S).

B45: decompiled ``/PI()*P40`` is not left-associative in the saved result; use
4*CD0*((V*dt/dh)^2-1)/(pi*AR). (Naive (…/pi)*AR is wrong by ~AR^2.)

B46–B47: verified against cached B46/B47 when B46 inner term is
dh/dt + 4*Wx/(sig*rho0*S*pi*e*AR*Vx) and B47 is S*CD0/(2*d^2) - 2*Wx^2/(...*Vx^4).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from bootstrap_method.atmosphere import sigma_from_pressure_altitude_ft_and_oat_f


@dataclass(frozen=True)
class SawtoothSegment:
    """One climb or glide run: pressure altitudes (ft), OAT (°F), KCAS, elapsed time (s)."""

    weight_lbf: float
    top_pressure_altitude_ft: float
    bottom_pressure_altitude_ft: float
    oat_f: float
    kcas: float
    delta_t_s: float
    #: If set, use bootstp1-style tapeline altitude change (P17 / P25), not |ΔPA|.
    tapeline_delta_h_override_ft: float | None = None

    def tapeline_delta_h_ft(self) -> float:
        if self.tapeline_delta_h_override_ft is not None:
            return float(self.tapeline_delta_h_override_ft)
        return abs(self.top_pressure_altitude_ft - self.bottom_pressure_altitude_ft)

    def midpoint_pressure_altitude_ft(self) -> float:
        return (self.top_pressure_altitude_ft + self.bottom_pressure_altitude_ft) / 2.0

    def sigma(self) -> float:
        return sigma_from_pressure_altitude_ft_and_oat_f(self.midpoint_pressure_altitude_ft(), self.oat_f)


@dataclass(frozen=True)
class LowryIdentificationConstants:
    sea_level_density_slug_ft3: float
    knots_to_fps: float
    engine_dropoff_c: float


@dataclass(frozen=True)
class LowryGeometryAndPower:
    wing_area_s_ft2: float
    wing_span_b_ft: float
    rated_power_hp: float
    rated_engine_speed_rpm: float
    prop_diameter_d_ft: float

    @property
    def aspect_ratio(self) -> float:
        s = self.wing_area_s_ft2
        b = self.wing_span_b_ft
        if s <= 0:
            raise ValueError("wing area must be positive")
        return b * b / s

    @property
    def rated_power_ft_lbf_per_s(self) -> float:
        return self.rated_power_hp * 550.0

    @property
    def rated_engine_speed_rev_per_s(self) -> float:
        return self.rated_engine_speed_rpm / 60.0


def _tas_fps(kcas: float, sigma: float, knots_to_fps: float) -> float:
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    return kcas * knots_to_fps / math.sqrt(sigma)


def identify_cd0_oswald_e_m_b(
    glide: SawtoothSegment,
    climb: SawtoothSegment,
    gp: LowryGeometryAndPower,
    const: LowryIdentificationConstants,
) -> tuple[float, float, float, float]:
    """
    Return (CD0, e, m, b) per bootstp1 B44–B47.

    Glide/climb segment times are the elapsed times B21 / B29 in the spreadsheet (seconds).
    """
    rho0 = const.sea_level_density_slug_ft3
    c = const.engine_dropoff_c
    ktf = const.knots_to_fps

    s = gp.wing_area_s_ft2
    d = gp.prop_diameter_d_ft
    ar = gp.aspect_ratio
    p0_ftlbfs = gp.rated_power_ft_lbf_per_s
    n0 = gp.rated_engine_speed_rev_per_s

    if glide.delta_t_s <= 0 or climb.delta_t_s <= 0:
        raise ValueError("segment elapsed time must be positive")
    dh_g = glide.tapeline_delta_h_ft()
    dh_c = climb.tapeline_delta_h_ft()
    if dh_g <= 0 or dh_c <= 0:
        raise ValueError("tapeline altitude change must be non-zero")

    sig_g = glide.sigma()
    sig_c = climb.sigma()
    w_g = glide.weight_lbf
    w_x = climb.weight_lbf

    v_bg = _tas_fps(glide.kcas, sig_g, ktf)
    v_x = _tas_fps(climb.kcas, sig_c, ktf)

    dt_g = glide.delta_t_s
    dt_x = climb.delta_t_s

    cd0 = (w_g * dh_g) / (v_bg**3 * sig_g * rho0 * dt_g * s)
    ratio = (v_bg * dt_g / dh_g) ** 2
    if ratio <= 1.0:
        raise ValueError("glide data yields (V*Δt/Δh)² ≤ 1; cannot solve for Oswald e")
    e = 4.0 * cd0 * (ratio - 1.0) / (math.pi * ar)

    inner = dh_c / dt_x + (4.0 * w_x) / (sig_c * rho0 * s * math.pi * e * ar * v_x)
    m = (
        (1.0 - c)
        * n0
        * d
        * w_x
        * inner
        / ((sig_c - c) * p0_ftlbfs * v_x)
    )

    b = (s * cd0) / (2.0 * d * d) - (2.0 * w_x**2) / (
        sig_c**2 * rho0**2 * d**2 * s * math.pi * e * ar * v_x**4
    )
    return cd0, e, m, b


def sawtooth_segment_from_dict(d: dict[str, Any]) -> SawtoothSegment | None:
    """Build segment if all required keys are present and numeric."""
    keys = (
        "weight_lbf",
        "top_pressure_altitude_ft",
        "bottom_pressure_altitude_ft",
        "oat_f",
        "kcas",
        "delta_t_s",
    )
    if not all(k in d and d[k] is not None for k in keys):
        return None
    try:
        ovr = d.get("tapeline_delta_h_override_ft")
        return SawtoothSegment(
            weight_lbf=float(d["weight_lbf"]),
            top_pressure_altitude_ft=float(d["top_pressure_altitude_ft"]),
            bottom_pressure_altitude_ft=float(d["bottom_pressure_altitude_ft"]),
            oat_f=float(d["oat_f"]),
            kcas=float(d["kcas"]),
            delta_t_s=float(d["delta_t_s"]),
            tapeline_delta_h_override_ft=float(ovr) if ovr is not None else None,
        )
    except (TypeError, ValueError):
        return None


def try_identify_from_flight_test_json(
    flight_test: dict[str, Any] | None,
    gp: LowryGeometryAndPower,
    const: LowryIdentificationConstants,
) -> tuple[float, float, float, float] | None:
    """If JSON has complete climb+glide blocks, return (CD0, e, m, b); else None."""
    if not flight_test:
        return None
    g = sawtooth_segment_from_dict(flight_test.get("glide") or {})
    c = sawtooth_segment_from_dict(flight_test.get("climb") or {})
    if g is None or c is None:
        return None
    try:
        return identify_cd0_oswald_e_m_b(g, c, gp, const)
    except (ValueError, ZeroDivisionError):
        return None
