"""Blended Bootstrap data plate for Cozy III VH-COZ (Chase), 8 Dec 2026.

The plate is an idle, windmilling glide polar. CD0, e, m and b are a weighted
least-squares blend of the prior plate and the workbook-identified plate.
Cruise fuel flow calibrates BSFC only. It is not an aerodynamic residual.
The idle-glide fuel flow is recorded and is not a fit anchor.

Run ``tools/fit_coz_blended_plate.py --write`` to refresh the JSON and the
workbook sheet.
"""

from __future__ import annotations

import html
import json
import math
import re
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import numpy as np

from bootstrap_method.atmosphere import (
    density_altitude_ft_to_sigma,
    engine_dropoff_factor,
    kcas_to_true_airspeed_ft_per_s,
    sigma_from_pressure_altitude_ft_and_oat_f,
    true_airspeed_ft_per_s_to_kcas,
)
from bootstrap_method.composites import composite_parameters
from bootstrap_method.constants import ENGINE_DROPOFF_C, KNOTS_TO_FPS, RHO0_SLUG_FT3
from bootstrap_method.kias import kias_to_kcas, kias_to_kcas_delta_bracket
from bootstrap_method.lowry_bdp_identification import (
    LowryGeometryAndPower,
    LowryIdentificationConstants,
    SawtoothSegment,
    identify_cd0_oswald_e_m_b,
)
from bootstrap_method.models import BootstrapDataPlate, OperatingPoint
from bootstrap_method.steady_flight import power_off_sink_fpm
from bootstrap_method.thrust_drag import drag_lbf, thrust_lbf
from bootstrap_method.vspeeds import tas_vbg_fps, tas_vmax_fps, vspeed_row

PLATE_ID = "Blended_plate_2026-12-08"
SHEET_NAME = "Blended_plate_2026-12-08"

# Workbook geometry. Span is the cached value of =313/12. Aspect ratio 7.12 is the rounded quote.
WING_AREA_FT2 = 95.6
WING_SPAN_FT = 313.0 / 12.0
POWER_HP = 160.0
RATED_RPM = 2700.0
PROP_IN = 66.0
PROP_FT = 66.0 / 12.0
KG_TO_LBF = 2.2046226

# Prior plate: published L/Dmax 14 and flat-plate area 2.2 ft^2. The prop polar is
# refit to assumed targets, not to the 8 Dec flight.
PRIOR_FLAT_PLATE_FT2 = 2.2
PRIOR_LD_MAX = 14.0
PRIOR_FIT_WEIGHT_LBF = 1452.0
PRIOR_TAS_TARGET_KT = 180.0
PRIOR_ROC_TARGET_FPM = 1800.0

# Workbook identification rows. Times are the sheet values and are not edited.
# Run 10 is the non-monotonic glide and is excluded from the fit targets below.
SAWTOOTH_WEIGHT_LBF = 1452.0
SAWTOOTH_TOP_FT = 6500.0
SAWTOOTH_BOTTOM_FT = 6000.0
SAWTOOTH_OAT_F = 59.0
SAWTOOTH_GLIDE_KIAS = 85.0
SAWTOOTH_GLIDE_S = 40.63
SAWTOOTH_CLIMB_KIAS = 75.0
SAWTOOTH_CLIMB_S = 29.0

# 8 Dec flight.
W_CRUISE_HIGH_KG = 700.0
W_CRUISE_LEG1_KG = 730.0
W_GLIDE_KG = 697.0
CRUISE_HIGH_PA_FT = 8400.0
CRUISE_HIGH_OAT_C = 4.4
LEG1_DA_FT = 7500.0
LEG1_DA_LO_FT = 7350.0
LEG1_DA_HI_FT = 7650.0
LEG1_GPS_ALT_FT = (6493.0 + 6385.0 + 6398.0) / 3.0  # 6425.333 ft
GLIDE_KIAS = 90.0
HEADWIND_KT = 10.0
DESCENT_TOP_FT = 8500.0
PATTERN_ALT_FT = 1467.0
FIELD_ELEV_FT = 467.0
ALT_2400_FT = 2400.0
DISTANCE_OUT_NM = 11.24
NM_TO_FT = 6076.11549
ISA_PLUS_C = 5.0
ISA_LAPSE_C_PER_FT = 0.0019812
WINDMILL_DRAG_LBF = 5.0

# Fuel. Not an aerodynamic residual.
BSFC_DEFAULT = 0.45
AVGAS_KG_PER_L = 0.72
CRUISE_FUEL_LPH = 28.0
IDLE_FUEL_LPH = 6.0
IDLE_PREDICTED_TEXT = "not predicted by Bootstrap (idle)"

# Regularizer. z = 0 is the prior plate and z = 1 is the workbook plate.
# The center is wide so the 8 Dec anchors set the blend. The suspect sawtooth
# glide is excluded from the data vector rather than pinned as a target.
CENTER_Z = (0.50, 0.50, 0.50, 0.50)
CENTER_SIGMA = (0.75, 0.75, 0.75, 0.75)
SPLIT_DRAG_SIGMA = 0.08
SPLIT_PROP_SIGMA = 0.30
BOX_SIGMA = 0.25

COZY_KIAS_PAIRS: tuple[tuple[float, float], ...] = (
    (40.0, 45.0),
    (50.0, 54.0),
    (60.0, 63.0),
    (70.0, 73.0),
    (80.0, 81.0),
    (90.0, 90.0),
    (100.0, 102.0),
    (110.0, 114.0),
    (120.0, 126.0),
    (130.0, 137.0),
    (140.0, 147.3),
    (150.0, 157.6),
    (160.0, 168.0),
    (170.0, 178.5),
    (180.0, 189.0),
)

EXCLUDED_FROM_FIT = (
    "Sawtooth_runs run 10, glide 85 KIAS / 40.63 s (non-monotonic versus 90 KIAS / 33.2 s). Not a fit target. The workbook plate still uses it and is only the far end of a wide prior.",
    "Sawtooth_runs run 11, glide 90 KIAS / 33.2 s. Same non-monotonic pair. Not a fit target.",
    "No other sawtooth time or speed was edited, and none of those rows is a fit target.",
    "Cruise fuel flow 28 L/h. Used only to back out BSFC from shaft power.",
    "Idle glide fuel flow about 6 L/h. Recorded for descent planning. Bootstrap does not predict it.",
)


@dataclass(frozen=True)
class Anchor:
    key: str
    actual: float
    sigma: float
    unit: str
    label: str
    note: str


# Sigmas are the weights: residual = (prediction - actual) / sigma.
ANCHORS: tuple[Anchor, ...] = (
    Anchor(
        "cruise_tas_high_kt",
        173.0,
        1.5,
        "kt",
        "Cruise TAS, pre-glide, 8511 ft GPS, 8400 ft PA, OAT 4.4 C, 700 kg, about 2700 RPM",
        "Derived central value 173 kt (band 172-175). Sigma 1.5 kt is half the width of that band, so this anchor has four times the weight of the three-leg anchor. The owner's 175 KTAS claim is not a separate target.",
    ),
    Anchor(
        "cruise_tas_leg1_kt",
        177.0,
        3.0,
        "kt",
        "Cruise TAS, leg 1 three-leg GPS calibration, 12:05-12:09 AEDT, mean GPS 6425 ft, DA 7500 ft, 730 kg",
        "177.0 kt +/- 3. The Monte Carlo 5-95% range is 172-182 kt, which is the same 3 kt standard uncertainty. Wind 305 deg T at 7.6 kt is already removed. Throttle and RPM were not logged; full throttle at 2700 RPM is assumed.",
    ),
    Anchor(
        "ld_90",
        13.4,
        0.15,
        "",
        "Still-air glide ratio at 90 KIAS, idle, windmilling, 697 kg",
        "Primary idle-glide anchor. Band 13.15-13.45. This plate represents idle and a windmilling prop, the same way the workbook identification folded idle drag into CD0.",
    ),
    Anchor(
        "sink_fpm",
        745.0,
        35.0,
        "fpm",
        "Sink rate at 90 KIAS, model mean from 8500 ft to 1467 ft",
        "Actual 745 fpm is the primary-segment tapeline sink (GPS 746). The model value is the mean over the whole descent, matching the 8 Dec comparison table. Sigma is inflated because the two definitions differ and because sink repeats the L/D information.",
    ),
    Anchor(
        "ground_ld",
        11.9,
        0.45,
        "",
        "Ground glide ratio, constant 10 kt headwind",
        "Actual 11.9 is the primary-segment tapeline ground ratio. The model value is the straight descent from 8500 ft to 1467 ft. A 1 kt wind error moves it by about 0.15.",
    ),
    Anchor(
        "descent_time_s",
        574.0,
        40.0,
        "s",
        "Time from 8500 ft to pattern altitude 1467 ft",
        "The last about 3 minutes were a faster circuit (groundspeed 99-105 kt), not a 90 KIAS glide. Downweighted.",
    ),
    Anchor(
        "distance_nm",
        14.5,
        1.0,
        "nm",
        "Ground distance from 8500 ft to 1467 ft",
        "Actual 14.5 nm is track flown, including the circuit, not the straight-glide distance. Downweighted.",
    ),
    Anchor(
        "height_over_field_ft",
        2400.0,
        500.0,
        "ft",
        "Height over the field, straight glide from 8500 ft at 11.24 nm, 10 kt headwind",
        "Steven's figure is about 2400 ft. GPS shows 2430 ft at 0.9 nm and 2170 ft at 0.54 nm abeam. The arrival includes the zoom and the faster circuit, so this anchor is downweighted. It is not forced to agree with L/D 13.4.",
    ),
)


def default_json_path() -> Path:
    return Path(__file__).resolve().parent / "data" / "coz_vhcoz_blended_plate_2026-12-08.json"


def default_workbook_path() -> Path:
    return Path(__file__).resolve().parents[1] / "Cozy_COZ_Sawtooth_Bootstrap_Companion.xlsx"


def aspect_ratio() -> float:
    return WING_SPAN_FT ** 2 / WING_AREA_FT2


def sigma_map(overrides: dict[str, float] | None = None) -> dict[str, float]:
    sigmas = {anchor.key: anchor.sigma for anchor in ANCHORS}
    if overrides:
        sigmas.update(overrides)
    return sigmas


def _bisect(fn, target: float, lo: float, hi: float, n: int = 64) -> float:
    """Same bracket walk as the 8 Dec comparison script."""
    flo = fn(lo) - target
    for _ in range(n):
        mid = 0.5 * (lo + hi)
        fm = fn(mid) - target
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _plate(cd0: float, e: float, m: float, b: float) -> BootstrapDataPlate:
    return BootstrapDataPlate(
        WING_AREA_FT2,
        WING_SPAN_FT,
        POWER_HP,
        RATED_RPM,
        PROP_FT,
        cd0,
        e,
        m,
        b,
    )


@lru_cache(maxsize=1)
def prior_plate() -> BootstrapDataPlate:
    """CD0 and e from L/Dmax 14. m and b refit to the assumed 180 kt / 1800 fpm targets."""
    cd0 = PRIOR_FLAT_PLATE_FT2 / WING_AREA_FT2
    e = (2.0 * PRIOR_LD_MAX) ** 2 * PRIOR_FLAT_PLATE_FT2 / (math.pi * WING_SPAN_FT ** 2)

    def tas_at(m: float, b: float) -> float:
        comp = composite_parameters(
            _plate(cd0, e, m, b),
            OperatingPoint(PRIOR_FIT_WEIGHT_LBF, 8000.0),
        )
        return tas_vmax_fps(comp) / KNOTS_TO_FPS

    def m_for_b(b: float) -> float:
        return _bisect(lambda m: tas_at(m, b), PRIOR_TAS_TARGET_KT, 0.3, 4.0)

    def roc_sl(b: float) -> float:
        return vspeed_row(
            _plate(cd0, e, m_for_b(b), b),
            OperatingPoint(PRIOR_FIT_WEIGHT_LBF, 0.0),
        ).rocmax_fpm

    b = _bisect(lambda bb: -roc_sl(bb), -PRIOR_ROC_TARGET_FPM, -0.06, -0.0005)
    return _plate(cd0, e, m_for_b(b), b)


def sawtooth_tapeline_dh_ft() -> float:
    """bootstp1-style tapeline change for a 500 ft pressure-altitude block at 59 F."""
    t_isa = 288.15 - 0.0065 * 6250.0 * 0.3048
    t_act = (SAWTOOTH_OAT_F - 32.0) * 5.0 / 9.0 + 273.15
    return 500.0 * t_act / t_isa


@lru_cache(maxsize=1)
def workbook_kcas() -> tuple[float, float]:
    """Return (glide KCAS, climb KCAS) with the workbook's next-knot calibration."""
    pairs = list(COZY_KIAS_PAIRS)
    glide = kias_to_kcas_delta_bracket(SAWTOOTH_GLIDE_KIAS, pairs)
    climb = kias_to_kcas_delta_bracket(SAWTOOTH_CLIMB_KIAS, pairs)
    return glide, climb


@lru_cache(maxsize=1)
def workbook_plate() -> BootstrapDataPlate:
    """identify_cd0_oswald_e_m_b on sawtooth run 10 (glide) and run 2 (climb)."""
    glide_kcas, climb_kcas = workbook_kcas()
    dh = sawtooth_tapeline_dh_ft()
    const = LowryIdentificationConstants(RHO0_SLUG_FT3, KNOTS_TO_FPS, ENGINE_DROPOFF_C)
    geom = LowryGeometryAndPower(WING_AREA_FT2, WING_SPAN_FT, POWER_HP, RATED_RPM, PROP_FT)
    glide = SawtoothSegment(
        weight_lbf=SAWTOOTH_WEIGHT_LBF,
        top_pressure_altitude_ft=SAWTOOTH_TOP_FT,
        bottom_pressure_altitude_ft=SAWTOOTH_BOTTOM_FT,
        oat_f=SAWTOOTH_OAT_F,
        kcas=glide_kcas,
        delta_t_s=SAWTOOTH_GLIDE_S,
        tapeline_delta_h_override_ft=dh,
    )
    climb = SawtoothSegment(
        weight_lbf=SAWTOOTH_WEIGHT_LBF,
        top_pressure_altitude_ft=SAWTOOTH_TOP_FT,
        bottom_pressure_altitude_ft=SAWTOOTH_BOTTOM_FT,
        oat_f=SAWTOOTH_OAT_F,
        kcas=climb_kcas,
        delta_t_s=SAWTOOTH_CLIMB_S,
        tapeline_delta_h_override_ft=dh,
    )
    cd0, e, m, b = identify_cd0_oswald_e_m_b(glide, climb, geom, const)
    return _plate(cd0, e, m, b)


def plate_from_z(z: tuple[float, float, float, float] | np.ndarray) -> BootstrapDataPlate:
    """Linear blend. z=0 is the prior plate and z=1 is the workbook plate."""
    prior = prior_plate()
    book = workbook_plate()

    def mix(a: float, b: float, t: float) -> float:
        return a + float(t) * (b - a)

    return _plate(
        mix(prior.parasite_cd0, book.parasite_cd0, z[0]),
        mix(prior.oswald_e, book.oswald_e, z[1]),
        mix(prior.prop_polar_slope_m, book.prop_polar_slope_m, z[2]),
        mix(prior.prop_polar_intercept_b, book.prop_polar_intercept_b, z[3]),
    )


def z_of_plate(plate: BootstrapDataPlate) -> tuple[float, float, float, float]:
    prior = prior_plate()
    book = workbook_plate()

    def coord(value: float, a: float, b: float) -> float:
        span = b - a
        if span == 0:
            return 0.0
        return (value - a) / span

    return (
        coord(plate.parasite_cd0, prior.parasite_cd0, book.parasite_cd0),
        coord(plate.oswald_e, prior.oswald_e, book.oswald_e),
        coord(plate.prop_polar_slope_m, prior.prop_polar_slope_m, book.prop_polar_slope_m),
        coord(plate.prop_polar_intercept_b, prior.prop_polar_intercept_b, book.prop_polar_intercept_b),
    )


def ld_max(plate: BootstrapDataPlate) -> float:
    return 0.5 * math.sqrt(math.pi * plate.oswald_e * plate.aspect_ratio / plate.parasite_cd0)


def density_altitude_ft_from_sigma(sigma: float) -> float:
    lo, hi = -5000.0, 30000.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if density_altitude_ft_to_sigma(mid) > sigma:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def sigma_isa_plus(pressure_altitude_ft: float, delta_c: float) -> float:
    oat_c = 15.0 - ISA_LAPSE_C_PER_FT * pressure_altitude_ft + delta_c
    oat_f = oat_c * 9.0 / 5.0 + 32.0
    return sigma_from_pressure_altitude_ft_and_oat_f(pressure_altitude_ft, oat_f)


_PROFILES: dict[tuple[float, float, float, float], tuple] = {}


def altitude_profile(h0: float, h1: float, delta_c: float = ISA_PLUS_C, dh: float = 10.0) -> tuple:
    key = (h0, h1, delta_c, dh)
    cached = _PROFILES.get(key)
    if cached is not None:
        return cached
    steps = []
    h = float(h0)
    while h > h1 + 1e-6:
        step = min(dh, h - h1)
        hm = h - 0.5 * step
        sigma = sigma_isa_plus(hm, delta_c)
        h = h - step
        steps.append((step, sigma, h))
    packed = tuple(steps)
    _PROFILES[key] = packed
    return packed


@lru_cache(maxsize=1)
def glide_kcas() -> float:
    return kias_to_kcas(GLIDE_KIAS, list(COZY_KIAS_PAIRS))


def drag_at_kcas(plate: BootstrapDataPlate, weight_lbf: float, kcas: float) -> float:
    """Parasite plus induced drag at fixed KCAS.

    At constant calibrated airspeed this drag does not depend on density.
    One call to drag_lbf is the value used on every altitude step.
    """
    comp = composite_parameters(plate, OperatingPoint(weight_lbf, 0.0))
    tas = kcas_to_true_airspeed_ft_per_s(kcas, 1.0)
    return drag_lbf(comp, tas)


def _integrate(drag: float, weight: float, kcas: float, h1: float, headwind_kt: float) -> tuple[float, float]:
    t = 0.0
    x = 0.0
    for step, sigma, _end in altitude_profile(DESCENT_TOP_FT, h1):
        tas = kcas * KNOTS_TO_FPS / math.sqrt(sigma)
        dt = step / (drag * tas / weight)
        t += dt
        x += (tas - headwind_kt * KNOTS_TO_FPS) * dt
    return t, x


def descent_summary(plate: BootstrapDataPlate, headwind_kt: float = HEADWIND_KT) -> dict[str, float]:
    weight = W_GLIDE_KG * KG_TO_LBF
    kcas = glide_kcas()
    drag = drag_at_kcas(plate, weight, kcas)
    t_pat, x_pat = _integrate(drag, weight, kcas, PATTERN_ALT_FT, headwind_kt)
    t = 0.0
    x = 0.0
    h_at = None
    t_2400 = None
    x_2400 = None
    distance_ft = DISTANCE_OUT_NM * NM_TO_FT
    for step, sigma, end_h in altitude_profile(DESCENT_TOP_FT, FIELD_ELEV_FT):
        tas = kcas * KNOTS_TO_FPS / math.sqrt(sigma)
        dt = step / (drag * tas / weight)
        t += dt
        x += (tas - headwind_kt * KNOTS_TO_FPS) * dt
        if t_2400 is None and end_h <= ALT_2400_FT + 1e-6:
            t_2400 = t
            x_2400 = x / NM_TO_FT
        if h_at is None and x >= distance_ft:
            h_at = end_h
    if h_at is None:
        h_at = FIELD_ELEV_FT
    loss = DESCENT_TOP_FT - PATTERN_ALT_FT
    return {
        "descent_time_s": t_pat,
        "distance_nm": x_pat / NM_TO_FT,
        "sink_fpm": loss / t_pat * 60.0,
        "ground_ld": x_pat / loss,
        "height_over_field_ft": float(h_at),
        "t_2400_s": float(t_2400) if t_2400 is not None else float("nan"),
        "x_2400_nm": float(x_2400) if x_2400 is not None else float("nan"),
    }


def tas_at_density_altitude(plate: BootstrapDataPlate, weight_lbf: float, density_altitude_ft: float) -> float:
    comp = composite_parameters(plate, OperatingPoint(weight_lbf, density_altitude_ft))
    tas = tas_vmax_fps(comp)
    if math.isnan(tas):
        return float("nan")
    return tas / KNOTS_TO_FPS


def kcas_to_kias(kcas: float) -> float:
    lo, hi = 40.0, 180.0
    pairs = list(COZY_KIAS_PAIRS)
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if kias_to_kcas(mid, pairs) < kcas:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def point_sink_fpm(plate: BootstrapDataPlate, density_altitude_ft: float) -> float:
    weight = W_GLIDE_KG * KG_TO_LBF
    sigma = density_altitude_ft_to_sigma(density_altitude_ft)
    comp = composite_parameters(plate, OperatingPoint(weight, density_altitude_ft))
    tas = kcas_to_true_airspeed_ft_per_s(glide_kcas(), sigma)
    return power_off_sink_fpm(comp, tas, weight)


def evaluate_plate(plate: BootstrapDataPlate, headwind_kt: float = HEADWIND_KT) -> dict[str, float]:
    """Cruise, idle glide and descent predictions for one plate."""
    weight_high = W_CRUISE_HIGH_KG * KG_TO_LBF
    oat_f = CRUISE_HIGH_OAT_C * 9.0 / 5.0 + 32.0
    sigma_high = sigma_from_pressure_altitude_ft_and_oat_f(CRUISE_HIGH_PA_FT, oat_f)
    da_high = density_altitude_ft_from_sigma(sigma_high)
    comp_high = composite_parameters(plate, OperatingPoint(weight_high, da_high))
    tas_high_fps = tas_vmax_fps(comp_high)
    phi = engine_dropoff_factor(sigma_high, plate.engine_dropoff_c)
    if math.isnan(tas_high_fps):
        tas_high = float("nan")
        kcas_high = float("nan")
        thrust = float("nan")
    else:
        tas_high = tas_high_fps / KNOTS_TO_FPS
        kcas_high = true_airspeed_ft_per_s_to_kcas(tas_high_fps, sigma_high)
        thrust = thrust_lbf(comp_high, tas_high_fps)

    weight_leg = W_CRUISE_LEG1_KG * KG_TO_LBF
    sigma_leg = density_altitude_ft_to_sigma(LEG1_DA_FT)
    comp_leg = composite_parameters(plate, OperatingPoint(weight_leg, LEG1_DA_FT))
    tas_leg_fps = tas_vmax_fps(comp_leg)
    if math.isnan(tas_leg_fps):
        tas_leg = float("nan")
        kcas_leg = float("nan")
    else:
        tas_leg = tas_leg_fps / KNOTS_TO_FPS
        kcas_leg = true_airspeed_ft_per_s_to_kcas(tas_leg_fps, sigma_leg)

    weight_glide = W_GLIDE_KG * KG_TO_LBF
    kcas = glide_kcas()
    drag = drag_at_kcas(plate, weight_glide, kcas)
    descent = descent_summary(plate, headwind_kt)
    row = vspeed_row(plate, OperatingPoint(weight_glide, 7000.0))
    out = {
        "cruise_tas_high_kt": tas_high,
        "cruise_high_kcas": kcas_high,
        "cruise_high_da_ft": da_high,
        "cruise_high_sigma": sigma_high,
        "cruise_high_hp": phi * plate.rated_power_hp,
        "cruise_high_thrust_lbf": thrust,
        "cruise_tas_leg1_kt": tas_leg,
        "cruise_leg1_kcas": kcas_leg,
        "cruise_tas_leg1_da7350_kt": tas_at_density_altitude(plate, weight_leg, LEG1_DA_LO_FT),
        "cruise_tas_leg1_da7650_kt": tas_at_density_altitude(plate, weight_leg, LEG1_DA_HI_FT),
        "ld_90": weight_glide / drag,
        "ld_max": ld_max(plate),
        "drag_90_lbf": drag,
        "point_sink_6200_fpm": point_sink_fpm(plate, 6200.0),
        "point_sink_7000_fpm": point_sink_fpm(plate, 7000.0),
        "vbg_kcas": row.vbg_kcas,
        "vbg_kias": kcas_to_kias(row.vbg_kcas),
    }
    out.update(descent)
    return out


def shaft_hp_at_density_altitude(density_altitude_ft: float) -> float:
    sigma = density_altitude_ft_to_sigma(density_altitude_ft)
    return engine_dropoff_factor(sigma, ENGINE_DROPOFF_C) * POWER_HP


def fuel_mass_lb_per_h(litres_per_h: float) -> float:
    return litres_per_h * AVGAS_KG_PER_L * KG_TO_LBF


def bsfc_plausibility(bsfc: float) -> str:
    if 0.38 <= bsfc <= 0.42:
        where = "inside the usual best-economy band for a leaned IO-320 (about 0.38-0.42 lb/hp/h)"
    elif 0.36 <= bsfc < 0.38:
        where = "just lean of the usual best-economy band (about 0.38-0.42 lb/hp/h)"
    elif 0.42 < bsfc < 0.45:
        where = "between best economy (about 0.38-0.42) and best power (about 0.45-0.50)"
    elif 0.45 <= bsfc <= 0.50:
        where = "inside the usual best-power band (about 0.45-0.50 lb/hp/h)"
    else:
        where = "outside the usual 0.38-0.50 lb/hp/h range for a normally aspirated piston engine"
    return (
        f"Implied BSFC is {bsfc:.3f} lb/hp/h, {where}. "
        "Best power is about 0.45-0.50. "
        "The figure is plausible for a leaned IO-320 if the cruise really was full throttle. "
        "It was not used to adjust CD0, e, m or b."
    )


def fuel_report(shaft_hp: float) -> dict:
    """BSFC and fuel flow. Independent of CD0, e, m and b except through the shared shaft-power model."""
    actual_lb_h = fuel_mass_lb_per_h(CRUISE_FUEL_LPH)
    predicted_lb_h = BSFC_DEFAULT * shaft_hp
    predicted_lph = predicted_lb_h / KG_TO_LBF / AVGAS_KG_PER_L
    implied = actual_lb_h / shaft_hp
    band = {}
    for da in (9100.0, 9400.0):
        hp = shaft_hp_at_density_altitude(da)
        band[str(int(da))] = {
            "shaft_hp": hp,
            "implied_bsfc_lb_per_hp_h": actual_lb_h / hp,
            "predicted_L_per_h_at_bsfc_0_45": (BSFC_DEFAULT * hp) / KG_TO_LBF / AVGAS_KG_PER_L,
        }
    idle_lb_h = fuel_mass_lb_per_h(IDLE_FUEL_LPH)
    return {
        "used_in_aerodynamic_fit": False,
        "bsfc_default_lb_per_hp_h": BSFC_DEFAULT,
        "bsfc_default_meaning": "Assumed best-power BSFC. Not a repo parameter. Used only to predict fuel flow.",
        "avgas_kg_per_L": AVGAS_KG_PER_L,
        "cruise": {
            "actual_L_per_h": CRUISE_FUEL_LPH,
            "actual_kg_per_h": CRUISE_FUEL_LPH * AVGAS_KG_PER_L,
            "actual_lb_per_h": actual_lb_h,
            "condition": (
                "8 Dec 2026 pre-glide cruise, about 8500 ft GPS, DA about 9100-9400 ft, "
                "173-175 KTAS, about 700 kg, about 2700 RPM. Owner report."
            ),
            "shaft_hp": shaft_hp,
            "shaft_power_model": (
                "phi * 160 hp with phi = (sigma - 0.12) / 0.88 at the pre-glide pressure altitude "
                "and OAT. The same power on the prior, workbook and blended plates."
            ),
            "predicted_L_per_h_at_bsfc_0_45": predicted_lph,
            "pct_error_at_bsfc_0_45": (predicted_lph - CRUISE_FUEL_LPH) / CRUISE_FUEL_LPH * 100.0,
            "implied_bsfc_lb_per_hp_h": implied,
            "implied_bsfc_over_da_9100_to_9400": band,
            "plausibility": bsfc_plausibility(implied),
            "used_in_aerodynamic_fit": False,
        },
        "idle_glide": {
            "actual_L_per_h": IDLE_FUEL_LPH,
            "actual_kg_per_h": IDLE_FUEL_LPH * AVGAS_KG_PER_L,
            "actual_lb_per_h": idle_lb_h,
            "actual_usg_per_h": IDLE_FUEL_LPH / 3.785411784,
            "predicted": None,
            "predicted_text": IDLE_PREDICTED_TEXT,
            "used_in_fit": False,
            "provenance": (
                "Owner report, 8 Dec 2026 idle glide. About 1100 RPM, windmilling Silver Bullet 66x75, "
                "IO-320, about 90 KIAS, descending from about 8700 ft. About 6 L/h."
            ),
            "repo_model": (
                "The repository has no idle, friction or fuel-flow model. "
                "power_off_sink_fpm is an aerodynamic sink. At a windmilling idle, net shaft power is "
                "about zero, so 0.45 times that power is about 0 L/h and is not a prediction of 6 L/h."
            ),
            "flagged_unit_conversion": (
                f"6 L/h at 0.72 kg/L is {IDLE_FUEL_LPH * AVGAS_KG_PER_L:.2f} kg/h "
                f"({idle_lb_h:.1f} lb/h, {IDLE_FUEL_LPH / 3.785411784:.1f} USG/h). "
                f"Dividing by the default BSFC 0.45 would imply {idle_lb_h / BSFC_DEFAULT:.0f} hp. "
                "That division is not a Bootstrap result and was not used in the fit."
            ),
        },
    }


def zero_thrust_estimate(plate: BootstrapDataPlate, evaluation: dict[str, float]) -> dict:
    """Separate zero-thrust L/D by removing an assumed 5 lbf of windmill drag.

    The fitted plate already matches the idle glide, so this drag is not added
    on top of CD0. Dynamic pressure at fixed KCAS does not depend on density.
    """
    kcas = glide_kcas()
    q = 0.5 * RHO0_SLUG_FT3 * (kcas * KNOTS_TO_FPS) ** 2
    d_cd0 = WINDMILL_DRAG_LBF / (q * WING_AREA_FT2)
    cd0_zero = plate.parasite_cd0 - d_cd0
    weight = W_GLIDE_KG * KG_TO_LBF
    drag = evaluation["drag_90_lbf"]
    ld_point = weight / (drag - WINDMILL_DRAG_LBF)
    ld_max_zero = 0.5 * math.sqrt(math.pi * plate.oswald_e * plate.aspect_ratio / cd0_zero)
    return {
        "windmill_drag_lbf": WINDMILL_DRAG_LBF,
        "role": "Annotation only. Not a fit parameter and not added to the idle plate.",
        "source": (
            "The 8 Dec comparison found that the prior, zero-thrust plate needed about 5 lbf "
            "more drag to match the idle glide. The prop polar at zero shaft power is not used: "
            "it predicts 30 lbf-class drag and an L/D near 10, which the flight does not support."
        ),
        "cd0_increment": d_cd0,
        "cd0_zero_thrust": cd0_zero,
        "ld_90_kias_zero_thrust": ld_point,
        "ld_max_zero_thrust": ld_max_zero,
        "idle_ld_90": evaluation["ld_90"],
        "idle_ld_max": evaluation["ld_max"],
    }


def _box(z: float) -> float:
    if z < 0.0:
        return z / BOX_SIGMA
    if z > 1.0:
        return (z - 1.0) / BOX_SIGMA
    return 0.0


def regularizer_terms(z: tuple[float, ...] | np.ndarray) -> list[tuple[str, float]]:
    names = ("cd0", "e", "m", "b")
    terms = [
        (f"reg:center_{names[i]}", (float(z[i]) - CENTER_Z[i]) / CENTER_SIGMA[i])
        for i in range(4)
    ]
    terms.append(("reg:split_drag", (float(z[0]) - float(z[1])) / SPLIT_DRAG_SIGMA))
    terms.append(("reg:split_prop", (float(z[2]) - float(z[3])) / SPLIT_PROP_SIGMA))
    terms.extend((f"reg:box_{names[i]}", _box(float(z[i]))) for i in range(4))
    return terms


def residual_terms(
    z: tuple[float, ...] | np.ndarray,
    sigmas: dict[str, float] | None = None,
) -> list[tuple[str, float]]:
    """Data residuals plus the blend regularizer. Fuel flow is not read."""
    sigmas = sigma_map() if sigmas is None else sigmas
    try:
        plate = plate_from_z(z)
        if plate.parasite_cd0 <= 0.005 or plate.oswald_e <= 0.15 or plate.prop_polar_slope_m <= 0.0:
            raise ValueError("nonphysical plate")
        evaluation = evaluate_plate(plate)
    except (ValueError, ZeroDivisionError, OverflowError):
        evaluation = None
    terms: list[tuple[str, float]] = []
    for anchor in ANCHORS:
        if evaluation is None or not math.isfinite(evaluation[anchor.key]):
            terms.append((f"data:{anchor.key}", 25.0))
        else:
            terms.append((f"data:{anchor.key}", (evaluation[anchor.key] - anchor.actual) / sigmas[anchor.key]))
    terms.extend(regularizer_terms(z))
    return terms


def residual_vector(z: tuple[float, ...] | np.ndarray, sigmas: dict[str, float] | None = None) -> list[float]:
    return [value for _name, value in residual_terms(z, sigmas)]


def _cost(terms: list[tuple[str, float]]) -> float:
    return float(sum(value * value for _name, value in terms))


def _pack(terms: list[tuple[str, float]]) -> np.ndarray:
    values = np.array([value for _name, value in terms], dtype=float)
    return np.nan_to_num(values, nan=100.0, posinf=100.0, neginf=-100.0)


def levenberg_marquardt(z0: tuple[float, ...], sigmas: dict[str, float], iterations: int = 25) -> tuple[float, ...]:
    z = np.asarray(z0, dtype=float).copy()
    lam = 1e-2
    residual = _pack(residual_terms(z, sigmas))
    cost = float(residual @ residual)
    step = np.zeros_like(z)
    for _ in range(iterations):
        jac = np.empty((residual.size, z.size))
        for j in range(z.size):
            delta = np.zeros_like(z)
            delta[j] = 1e-4
            plus = _pack(residual_terms(z + delta, sigmas))
            minus = _pack(residual_terms(z - delta, sigmas))
            jac[:, j] = (plus - minus) / 2e-4
        gram = jac.T @ jac
        grad = jac.T @ residual
        accepted = False
        for _attempt in range(10):
            try:
                step = np.linalg.solve(gram + lam * np.eye(z.size), -grad)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            scale = float(np.max(np.abs(step)))
            if scale > 0.35:
                step = step * (0.35 / scale)
            trial = z + step
            trial_residual = _pack(residual_terms(trial, sigmas))
            trial_cost = float(trial_residual @ trial_residual)
            if trial_cost < cost:
                z = trial
                residual = trial_residual
                cost = trial_cost
                lam = max(lam / 3.0, 1e-6)
                accepted = True
                break
            lam *= 5.0
        if not accepted or float(np.max(np.abs(step))) < 1e-6:
            break
    return tuple(float(value) for value in z)


def fit_blend(sigmas: dict[str, float] | None = None) -> tuple[float, float, float, float]:
    """Weighted least squares on (z_cd0, z_e, z_m, z_b), started from a two-parameter grid."""
    sigmas = sigma_map() if sigmas is None else sigmas
    best_z = (0.5, 0.5, 0.5, 0.5)
    best_cost = float("inf")
    grid = [i / 10.0 for i in range(11)]
    for z_drag in grid:
        for z_prop in grid:
            z = (z_drag, z_drag, z_prop, z_prop)
            cost = _cost(residual_terms(z, sigmas))
            if cost < best_cost:
                best_cost = cost
                best_z = z
    refined = levenberg_marquardt(best_z, sigmas)
    if _cost(residual_terms(refined, sigmas)) <= best_cost + 1e-9:
        return refined
    return best_z


def _best_prop_z(z_drag: float, sigmas: dict[str, float]) -> float:
    best_z = 0.5
    best_cost = float("inf")
    for z_prop in np.linspace(-0.05, 1.15, 25):
        z = (z_drag, z_drag, float(z_prop), float(z_prop))
        terms = residual_terms(z, sigmas)
        cost = sum(value * value for name, value in terms if "cruise_tas" in name or name.startswith("reg:"))
        if cost < best_cost:
            best_cost = cost
            best_z = float(z_prop)
    return best_z


def _z_drag_for(metric: str, target: float, sigmas: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Drag blend that hits one glide metric. The glide metric does not depend on the prop.

    The prop blend is refit afterwards so the cruise columns on that row are the
    cruise-optimal companions of that drag polar.
    """
    lo, hi = -0.15, 1.25
    for _ in range(36):
        mid = 0.5 * (lo + hi)
        evaluation = evaluate_plate(plate_from_z((mid, mid, 0.5, 0.5)))
        # Both L/D and height fall as drag blend z increases.
        if evaluation[metric] > target:
            lo = mid
        else:
            hi = mid
    z_drag = 0.5 * (lo + hi)
    z_prop = _best_prop_z(z_drag, sigmas)
    evaluation = evaluate_plate(plate_from_z((z_drag, z_drag, z_prop, z_prop)))
    evaluation["z_drag"] = z_drag
    evaluation["z_prop"] = z_prop
    return z_drag, evaluation


def _plate_record(plate: BootstrapDataPlate, evaluation: dict[str, float] | None = None) -> dict:
    record = {
        "cd0": plate.parasite_cd0,
        "e": plate.oswald_e,
        "m": plate.prop_polar_slope_m,
        "b": plate.prop_polar_intercept_b,
        "ld_max": ld_max(plate),
    }
    if evaluation is not None:
        record["vbg_kcas"] = evaluation["vbg_kcas"]
        record["vbg_kias"] = evaluation["vbg_kias"]
    return record


def _pct(predicted: float | None, actual: float | None) -> float | None:
    if predicted is None or actual in (None, 0) or not math.isfinite(predicted):
        return None
    return (predicted - actual) / actual * 100.0


def _metric_row(
    key: str,
    label: str,
    unit: str,
    actual: float | None,
    blended: float | None,
    prior: float | None,
    workbook: float | None,
    note: str,
    fit_target: bool,
    predicted_text: str | None = None,
) -> dict:
    return {
        "key": key,
        "label": label,
        "unit": unit,
        "actual": actual,
        "blended": blended,
        "predicted_text": predicted_text,
        "pct_error": _pct(blended, actual),
        "prior": prior,
        "workbook": workbook,
        "fit_target": fit_target,
        "note": note,
    }


def _assumptions() -> list[str]:
    return [
        "BSFC 0.45 lb/hp/h is an assumed best-power value. It is not in the repository. Avgas is taken as 0.72 kg/L, so 28 L/h is 20.16 kg/h (44.4 lb/h). Fuel flow does not enter the CD0, e, m, b residuals.",
        "Predicted shaft power is phi times 160 hp, with the repository drop-off C = 0.12. It is the same number on every plate. BSFC uses that shaft power, not thrust times speed.",
        "Pre-glide cruise uses 700 kg, pressure altitude 8400 ft and OAT 4.4 C (ISA+6). The repository converts that to density altitude about 9107 ft. GPS altitude was 8511 ft. The stated density-altitude band is 9100-9400 ft.",
        "Leg 1 three-leg cruise uses 730 kg and density altitude 7500 ft, the centre of the stated 7350-7650 ft band. The three GPS-altitude means are 6493, 6385 and 6398 ft (average 6425 ft). At 6425 ft and OAT 11.5 C the repository density altitude is about 7500 ft. Wind was 305 deg T at 7.6 kt and is already removed from the 177 kt TAS.",
        "Both cruise anchors assume full throttle at about 2700 RPM. The three-leg throttle and RPM were not logged. That assumption is flagged, not measured.",
        "The glide integration treats GPS altitude as pressure altitude, uses ISA+5, a constant 10 kt headwind, 90 KIAS = 90 KCAS from the workbook table, and 697 kg. YMNG elevation is 467 ft, so pattern altitude is 1467 ft. The nautical mile is 6076.11549 ft.",
        "The fitted polar is the idle, windmilling polar. A separate zero-thrust L/D removes an assumed 5 lbf of windmill drag and is not added on top of CD0.",
        "Sawtooth times and speeds were not edited. The non-monotonic glide pair (85 KIAS at 40.63 s, 90 KIAS at 33.2 s) is excluded from the fit targets.",
    ]


def _open_questions() -> list[str]:
    return [
        "Are the Sawtooth_runs rows Chase flights, and what is their date? The Notes column used to be Cessna 172 template text. Times were not changed.",
        "Glide times are non-monotonic: 85 KIAS is 40.63 s and 90 KIAS is 33.2 s. Which of those rows, if either, should be used to identify a plate?",
        "Run 4 is typed climb at 85 KIAS and 27.41 s, but Part_A_summary copies 27.41 s into the glide block. Which is right?",
        "The idle L/D of 13.4 and the height over the field of about 2400 ft are not both reproduced by one straight 90 KIAS glide. The last three minutes were a faster circuit. Which figure should the plate match for planning?",
        "Pre-glide derived TAS is 173 kt (172-175). The owner figure is 175 KTAS above 6000 ft at 2700 RPM. The three-leg result is 177 kt +/- 3 at about 6400 ft. Were all of these full throttle?",
        "The 12:05-12:09 three-leg did not log throttle or RPM. The fit assumes 2700 RPM and full throttle. If the power was lower, 177 kt should not be a full-throttle anchor.",
        "Was the 28 L/h cruise leaned for best economy, or best power? The implied BSFC answers that only if shaft power really was phi times 160 hp.",
        "Please confirm the idle fuel flow of about 6 L/h: 1100 RPM, mixture, and whether 6 L/h is a steady reading.",
        "Is a constant 10 kt headwind the planning assumption? The layered wind on the glide was about 9-11 kt, stronger aloft. GPS altitude and pressure altitude still differ by a few hundred feet.",
    ]


def build_document(sigmas: dict[str, float] | None = None) -> dict:
    sigmas = sigma_map() if sigmas is None else sigmas
    z = fit_blend(sigmas)
    plate = plate_from_z(z)
    evaluation = evaluate_plate(plate)
    prior = prior_plate()
    book = workbook_plate()
    prior_ev = evaluate_plate(prior)
    book_ev = evaluate_plate(book)
    terms = residual_terms(z, sigmas)
    costs = {name: value * value for name, value in terms}
    data_cost = sum(value for name, value in costs.items() if name.startswith("data:"))
    reg_cost = sum(value for name, value in costs.items() if name.startswith("reg:"))

    metrics = []
    for anchor in ANCHORS:
        metrics.append(
            _metric_row(
                anchor.key,
                anchor.label,
                anchor.unit,
                anchor.actual,
                evaluation[anchor.key],
                prior_ev[anchor.key],
                book_ev[anchor.key],
                anchor.note,
                True,
            )
        )
    fuel = fuel_report(evaluation["cruise_high_hp"])
    metrics.append(
        _metric_row(
            "cruise_fuel_L_per_h",
            "Fuel flow at BSFC 0.45 lb/hp/h, pre-glide cruise power",
            "L/h",
            CRUISE_FUEL_LPH,
            fuel["cruise"]["predicted_L_per_h_at_bsfc_0_45"],
            fuel["cruise"]["predicted_L_per_h_at_bsfc_0_45"],
            fuel["cruise"]["predicted_L_per_h_at_bsfc_0_45"],
            "Same prediction on every plate because shaft power is phi times 160 hp. Not an aerodynamic fit target. Actual 28 L/h is the owner's 8 Dec reading.",
            False,
        )
    )
    metrics.append(
        _metric_row(
            "implied_bsfc",
            "BSFC implied by 28 L/h divided by predicted shaft horsepower",
            "lb/hp/h",
            None,
            fuel["cruise"]["implied_bsfc_lb_per_hp_h"],
            fuel["cruise"]["implied_bsfc_lb_per_hp_h"],
            fuel["cruise"]["implied_bsfc_lb_per_hp_h"],
            fuel["cruise"]["plausibility"],
            False,
        )
    )
    metrics.append(
        _metric_row(
            "idle_fuel_L_per_h",
            "Idle glide fuel flow, about 1100 RPM, windmilling",
            "L/h",
            IDLE_FUEL_LPH,
            None,
            None,
            None,
            fuel["idle_glide"]["repo_model"] + " " + fuel["idle_glide"]["flagged_unit_conversion"],
            False,
            predicted_text=IDLE_PREDICTED_TEXT,
        )
    )

    z_ld, ev_ld = _z_drag_for("ld_90", 13.4, sigmas)
    z_height, ev_height = _z_drag_for("height_over_field_ft", 2400.0, sigmas)
    tradeoff_summary = (
        f"A drag blend z={z_ld:.2f} (0 = prior, 1 = workbook) meets still-air L/D "
        f"{ev_ld['ld_90']:.2f} and predicts {ev_ld['height_over_field_ft']:.0f} ft over the field, "
        f"with cruise TAS {ev_ld['cruise_tas_high_kt']:.1f} kt and {ev_ld['cruise_tas_leg1_kt']:.1f} kt. "
        f"A drag blend z={z_height:.2f} meets {ev_height['height_over_field_ft']:.0f} ft over the field "
        f"and predicts L/D {ev_height['ld_90']:.2f}, with cruise TAS {ev_height['cruise_tas_high_kt']:.1f} kt "
        f"and {ev_height['cruise_tas_leg1_kt']:.1f} kt. "
        f"The weighted fit keeps the idle-glide anchors (L/D {evaluation['ld_90']:.2f}, "
        f"height {evaluation['height_over_field_ft']:.0f} ft). "
        "L/D 13.4 and 2400 ft over the field are not the same straight 90 KIAS glide: "
        "the height includes the zoom and the faster circuit."
    )

    equal = sigma_map({"cruise_tas_high_kt": 3.0, "cruise_tas_leg1_kt": 3.0})
    z_equal = fit_blend(equal)
    plate_equal = plate_from_z(z_equal)
    eval_equal = evaluate_plate(plate_equal)

    diagnostics = {
        "point_sink_6200_fpm": {
            "blended": evaluation["point_sink_6200_fpm"],
            "actual_fpm": 745.0,
            "pct_error": _pct(evaluation["point_sink_6200_fpm"], 745.0),
            "note": "Point sink at density altitude 6200 ft, near the measured glide mean. Not the fit-row mean.",
        },
        "segment_8500_to_2400": {
            "blended_time_s": evaluation["t_2400_s"],
            "blended_distance_nm": evaluation["x_2400_nm"],
            "actual_time_s": 471.0,
            "actual_distance_nm": 11.65,
            "note": "Cleaner than the descent to pattern, but the track still includes the arrival. Not a fit target.",
        },
        "owner_175_ktas": {
            "blended_high_cruise_kt": evaluation["cruise_tas_high_kt"],
            "pct_error_vs_175": _pct(evaluation["cruise_tas_high_kt"], 175.0),
            "note": "Owner-confirmed 175 KTAS at 2700 RPM above 6000 ft. Compared, not fitted.",
        },
        "leg1_kcas_vs_158": {
            "blended_kcas": evaluation["cruise_leg1_kcas"],
            "stated_implied_cas_kt": 158.0,
            "note": "The stated 158 kt CAS is 177 kt TAS times sqrt(sigma) at this density altitude. It is not an independent pitot measurement.",
        },
        "headwind_height_ft": {
            str(int(wind)): descent_summary(plate, wind)["height_over_field_ft"]
            for wind in (0.0, 9.0, 10.0, 11.0)
        },
    }

    glide_k, climb_k = workbook_kcas()
    return {
        "plate_id": PLATE_ID,
        "aircraft": "Cozy III",
        "tail": "VH-COZ",
        "name": "Chase",
        "flight_date": "2026-12-08",
        "role": "Idle and windmilling glide plate, blended from the prior plate and the workbook-identified plate, fitted to the 8 Dec 2026 flight.",
        "geometry": {
            "wing_area_s_ft2": WING_AREA_FT2,
            "wing_span_b_ft": WING_SPAN_FT,
            "aspect_ratio": aspect_ratio(),
            "aspect_ratio_quoted": 7.12,
            "prop_diameter_in": PROP_IN,
            "prop_diameter_ft": PROP_FT,
            "rated_power_hp": POWER_HP,
            "rated_speed_rpm": RATED_RPM,
            "engine_dropoff_c": ENGINE_DROPOFF_C,
            "engine": "Lycoming IO-320, 160 hp at 2700 RPM",
            "propeller": "Silver Bullet 66x75, designed by Gary Hertzler, made by Dale Martin, SAE 2",
            "static_rpm_sea_level": 2400,
        },
        "parameters": {
            "cd0": plate.parasite_cd0,
            "e": plate.oswald_e,
            "m": plate.prop_polar_slope_m,
            "b": plate.prop_polar_intercept_b,
            "ld_max": evaluation["ld_max"],
            "vbg_kcas_697kg": evaluation["vbg_kcas"],
            "vbg_kias_697kg": evaluation["vbg_kias"],
        },
        "blend_z": {
            "cd0": z[0],
            "e": z[1],
            "m": z[2],
            "b": z[3],
            "meaning": "0 is the prior plate and 1 is the workbook-identified plate. Values outside 0 to 1 are an extrapolation past that segment.",
        },
        "reference_plates": {
            "prior": {
                **_plate_record(prior, prior_ev),
                "source": "CD0 and e from flat-plate area 2.2 ft^2 and L/Dmax 14. m and b refit to assumed targets of 180 KTAS at 8000 ft density altitude and 1800 fpm sea-level climb, at 1452 lb. Not an 8 Dec flight fit.",
            },
            "workbook_identified": {
                **_plate_record(book, book_ev),
                "glide_kcas": glide_k,
                "glide_seconds": SAWTOOTH_GLIDE_S,
                "climb_kcas": climb_k,
                "climb_seconds": SAWTOOTH_CLIMB_S,
                "tapeline_dh_ft": sawtooth_tapeline_dh_ft(),
                "source": "identify_cd0_oswald_e_m_b on Sawtooth_runs run 10 (85 KIAS, 40.63 s glide) and run 2 (75 KIAS, 29.0 s climb). The glide row is non-monotonic and is excluded from the blended-plate targets. This plate is kept.",
            },
        },
        "zero_thrust_estimate": zero_thrust_estimate(plate, evaluation),
        "metrics": metrics,
        "diagnostics": diagnostics,
        "fuel": fuel,
        "fit": {
            "method": "Weighted least squares on CD0, e, m and b. The two published plates are the ends of the regularizer, not hard bounds.",
            "weighting": "Each anchor residual is (prediction - actual) / sigma. Cruise weight is inverse variance.",
            "cruise_weight_ratio_high_to_leg1": (sigmas["cruise_tas_leg1_kt"] / sigmas["cruise_tas_high_kt"]) ** 2,
            "sigmas": sigmas,
            "excluded": list(EXCLUDED_FROM_FIT),
            "regularizer": {
                "center_z": list(CENTER_Z),
                "center_sigma": list(CENTER_SIGMA),
                "split_drag_sigma": SPLIT_DRAG_SIGMA,
                "split_prop_sigma": SPLIT_PROP_SIGMA,
                "box_sigma_outside_0_to_1": BOX_SIGMA,
            },
            "cost_data": data_cost,
            "cost_regularizer": reg_cost,
            "cost_by_term": costs,
            "tradeoff": {
                "summary": tradeoff_summary,
                "ld_matched_z_drag": z_ld,
                "ld_matched": {
                    "ld_90": ev_ld["ld_90"],
                    "height_over_field_ft": ev_ld["height_over_field_ft"],
                    "cruise_tas_high_kt": ev_ld["cruise_tas_high_kt"],
                    "cruise_tas_leg1_kt": ev_ld["cruise_tas_leg1_kt"],
                    "sink_fpm": ev_ld["sink_fpm"],
                },
                "height_matched_z_drag": z_height,
                "height_matched": {
                    "ld_90": ev_height["ld_90"],
                    "height_over_field_ft": ev_height["height_over_field_ft"],
                    "cruise_tas_high_kt": ev_height["cruise_tas_high_kt"],
                    "cruise_tas_leg1_kt": ev_height["cruise_tas_leg1_kt"],
                    "sink_fpm": ev_height["sink_fpm"],
                },
                "anchors_mutually_inconsistent": abs(z_ld - z_height) > 0.15,
            },
            "sensitivity_both_cruise_sigma_3kt": {
                "note": "Same fit with both cruise anchors at sigma 3 kt, so the pre-glide band is not given extra weight.",
                "parameters": _plate_record(plate_equal, eval_equal),
                "blend_z": {
                    "cd0": z_equal[0],
                    "e": z_equal[1],
                    "m": z_equal[2],
                    "b": z_equal[3],
                },
                "cruise_tas_high_kt": eval_equal["cruise_tas_high_kt"],
                "cruise_tas_leg1_kt": eval_equal["cruise_tas_leg1_kt"],
                "ld_90": eval_equal["ld_90"],
            },
        },
        "assumptions": _assumptions(),
        "open_questions": _open_questions(),
        "provenance": {
            "script": "tools/fit_coz_blended_plate.py",
            "module": "bootstrap_method/coz_blended_plate.py",
            "functions": [
                "composites.composite_parameters",
                "thrust_drag.drag_lbf",
                "thrust_drag.thrust_lbf",
                "steady_flight.power_off_sink_fpm",
                "vspeeds.tas_vmax_fps",
                "vspeeds.tas_vbg_fps",
                "vspeeds.vspeed_row",
                "atmosphere.sigma_from_pressure_altitude_ft_and_oat_f",
                "atmosphere.density_altitude_ft_to_sigma",
                "atmosphere.engine_dropoff_factor",
                "kias.kias_to_kcas",
                "kias.kias_to_kcas_delta_bracket",
                "lowry_bdp_identification.identify_cd0_oswald_e_m_b",
            ],
            "inputs": {
                "comparison": "8 Dec 2026 bootstrap-versus-actual table (pre-glide 173 kt, glide L/D 13.4, sink 745 fpm, time 574 s, distance 14.5 nm, height about 2400 ft).",
                "three_leg": (
                    "Leg 1 three-leg GPS calibration 12:05-12:09 AEDT, TAS 177.0 kt +/- 3, "
                    "Monte Carlo 5-95% 172-182 kt, wind 305 deg T at 7.6 kt, GPS altitudes "
                    "6493/6385/6398 ft, OAT 10-13 C, DA 7350-7650 ft, weight about 730 kg. "
                    "The write-up path /cursor/stores/bot/coz-2026-12-08/2026-12-08_three_leg_tas.md "
                    "was not mounted for this run; these are the stated figures."
                ),
                "fuel_cruise": "Owner: 28 L/h at the pre-glide cruise.",
                "fuel_idle": "Owner: about 6 L/h on the idle glide.",
            },
        },
    }


def format_report(doc: dict) -> str:
    p = doc["parameters"]
    lines = [
        f"{doc['plate_id']}  {doc['aircraft']} {doc['tail']} ({doc['name']})",
        (
            f"CD0 {p['cd0']:.5f}   e {p['e']:.4f}   m {p['m']:.4f}   b {p['b']:.5f}   "
            f"L/Dmax {p['ld_max']:.2f}   Vbg {p['vbg_kcas_697kg']:.1f} KCAS "
            f"({p['vbg_kias_697kg']:.1f} KIAS) at 697 kg"
        ),
        (
            "Blend z (0 prior, 1 workbook): "
            + ", ".join(f"{name} {doc['blend_z'][name]:.3f}" for name in ("cd0", "e", "m", "b"))
        ),
        "",
        "| Quantity | Blended | Actual | Error | Prior | Workbook |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in doc["metrics"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    row["label"],
                    _fmt_pred(row),
                    _fmt(row["actual"], row["unit"]),
                    _fmt_pct(row["pct_error"]),
                    _fmt(row["prior"], row["unit"]),
                    _fmt(row["workbook"], row["unit"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            doc["fit"]["tradeoff"]["summary"],
            "",
            doc["fuel"]["cruise"]["plausibility"],
            "",
            doc["fuel"]["idle_glide"]["predicted_text"]
            + f" — measured {IDLE_FUEL_LPH:.0f} L/h. "
            + doc["fuel"]["idle_glide"]["flagged_unit_conversion"],
            "",
            "Open questions:",
        ]
    )
    lines.extend(f"- {item}" for item in doc["open_questions"])
    return "\n".join(lines)


def _fmt(value: float | None, unit: str) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "—"
    if unit in ("fpm", "ft", "s"):
        text = f"{value:.0f}"
    elif unit == "nm":
        text = f"{value:.1f}"
    elif unit == "kt":
        text = f"{value:.1f}"
    elif unit == "L/h":
        text = f"{value:.1f}"
    elif unit == "lb/hp/h":
        text = f"{value:.3f}"
    elif unit == "":
        text = f"{value:.2f}"
    else:
        text = f"{value:.4g}"
    return f"{text} {unit}".strip()


def _fmt_pred(row: dict) -> str:
    if row.get("predicted_text"):
        return row["predicted_text"]
    return _fmt(row["blended"], row["unit"])


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:+.1f}%"


def save_document(doc: dict, path: Path | None = None) -> Path:
    path = default_json_path() if path is None else Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return path


def load_document(path: Path | None = None) -> dict:
    path = default_json_path() if path is None else Path(path)
    return json.loads(path.read_text(encoding="utf-8"))


def load_blended_plate(path: Path | None = None) -> BootstrapDataPlate:
    doc = load_document(path)
    g = doc["geometry"]
    p = doc["parameters"]
    return BootstrapDataPlate(
        float(g["wing_area_s_ft2"]),
        float(g["wing_span_b_ft"]),
        float(g["rated_power_hp"]),
        float(g["rated_speed_rpm"]),
        float(g["prop_diameter_ft"]),
        float(p["cd0"]),
        float(p["e"]),
        float(p["m"]),
        float(p["b"]),
    )


# --- workbook notes and sheet (zip edit, so charts and cached formulas stay) ---

SAWTOOTH_NOTES: dict[int, str] = {
    4: "Cozy III VH-COZ (Chase) climb, Lycoming IO-320, Silver Bullet 66x75. Source/date to be confirmed by owner. Measured time and speed were not edited.",
    5: "Cozy III VH-COZ (Chase) climb, Lycoming IO-320, Silver Bullet 66x75. Source/date to be confirmed by owner. Workbook-identified plate uses this row (75 KIAS, 29.0 s) as the minimum climb product. Measured time and speed were not edited.",
    6: "Cozy III VH-COZ (Chase) climb, Lycoming IO-320, Silver Bullet 66x75. Source/date to be confirmed by owner. Measured time and speed were not edited.",
    7: "Cozy III VH-COZ (Chase) run typed C (climb), 85 KIAS, 27.41 s, IO-320. Source/date to be confirmed by owner. Part_A_summary copies 27.41 s into the glide block; that use is not confirmed. Type, time and speed were not edited.",
    8: "Cozy III VH-COZ (Chase) climb, Lycoming IO-320, Silver Bullet 66x75. Source/date to be confirmed by owner. Measured time and speed were not edited.",
    9: "Cozy III VH-COZ (Chase) climb, Lycoming IO-320, Silver Bullet 66x75. Source/date to be confirmed by owner. Measured time and speed were not edited.",
    10: "Cozy III VH-COZ (Chase) idle glide, IO-320, windmilling Silver Bullet. Source/date to be confirmed by owner. Glide times are non-monotonic (85 KIAS 40.63 s vs 90 KIAS 33.2 s); Steven to confirm. Measured time and speed were not edited.",
    11: "Cozy III VH-COZ (Chase) idle glide, IO-320, windmilling Silver Bullet. Source/date to be confirmed by owner. Glide times are non-monotonic (85 KIAS 40.63 s vs 90 KIAS 33.2 s); Steven to confirm. Measured time and speed were not edited.",
    12: "Cozy III VH-COZ (Chase) idle glide, IO-320, windmilling Silver Bullet. Source/date to be confirmed by owner. Glide times are non-monotonic (85 KIAS 40.63 s vs 90 KIAS 33.2 s); Steven to confirm. Measured time and speed were not edited.",
    13: "Cozy III VH-COZ (Chase) idle glide, 85 KIAS, 40.63 s, IO-320, windmilling prop. Source/date to be confirmed by owner. SUSPECT: glide time is non-monotonic against 90 KIAS at 33.2 s. Excluded as a fit target for the 8 Dec 2026 blended plate. The workbook-identified plate used this row as its max-glide product and is only a soft prior. Measured time and speed were NOT changed.",
    14: "Cozy III VH-COZ (Chase) idle glide, 90 KIAS, 33.2 s, IO-320, windmilling prop. Source/date to be confirmed by owner. SUSPECT: non-monotonic against 85 KIAS at 40.63 s. Steven to confirm. Excluded as a fit target for the 8 Dec 2026 blended plate. Measured time and speed were NOT changed.",
    15: "Cozy III VH-COZ (Chase) idle glide, IO-320, windmilling Silver Bullet. Source/date to be confirmed by owner. Part of a non-monotonic glide series (85 KIAS 40.63 s vs 90 KIAS 33.2 s); Steven to confirm. Measured time and speed were not edited.",
}

EXPECTED_SAWTOOTH_ROWS: dict[int, tuple[str, float, float]] = {
    4: ("C", 70.0, 32.18),
    5: ("C", 75.0, 29.0),
    6: ("C", 80.0, 30.86),
    7: ("C", 85.0, 27.41),
    8: ("C", 90.0, 25.74),
    9: ("C", 100.0, 23.0),
    10: ("G", 70.0, 40.04),
    11: ("G", 75.0, 42.0),
    12: ("G", 80.0, 38.0),
    13: ("G", 85.0, 40.63),
    14: ("G", 90.0, 33.2),
    15: ("G", 100.0, 29.98),
}


def _assert_sawtooth_unchanged(path: Path) -> None:
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=False)
    ws = wb["Sawtooth_runs"]
    for row, (typ, kias, dt) in EXPECTED_SAWTOOTH_ROWS.items():
        got_type = ws.cell(row, 2).value
        got_kias = ws.cell(row, 3).value
        got_dt = ws.cell(row, 7).value
        if got_type != typ or abs(float(got_kias) - kias) > 1e-6 or abs(float(got_dt) - dt) > 1e-6:
            raise RuntimeError(f"Refusing to edit notes: row {row} is {got_type} {got_kias} {got_dt}, expected {typ} {kias} {dt}")
    wb.close()


_SI_RE = re.compile(r"<si>(.*?)</si>", re.DOTALL)
_T_RE = re.compile(r"<t(?: [^>]*)?>(.*?)</t>", re.DOTALL)


def _replace_notes(sheet_xml: str, sst_xml: str) -> tuple[str, str]:
    blocks = _SI_RE.findall(sst_xml)
    texts = []
    for block in blocks:
        match = _T_RE.search(block)
        texts.append(html.unescape(match.group(1)) if match else "")
    index_of = {text: i for i, text in enumerate(texts)}
    new_sis: list[str] = []
    for row, text in SAWTOOTH_NOTES.items():
        if text not in index_of:
            index_of[text] = len(texts) + len(new_sis)
            new_sis.append(f"<si><t>{xml_escape(text)}</t></si>")
        idx = index_of[text]
        sheet_xml, count = re.subn(
            rf'(<c r="O{row}" t="s"><v>)\d+(</v></c>)',
            rf"\g<1>{idx}\g<2>",
            sheet_xml,
            count=1,
        )
        if count != 1:
            raise RuntimeError(f"Notes cell O{row} was not found")
    if new_sis:
        sst_xml = sst_xml.replace("</sst>", "".join(new_sis) + "</sst>")
    unique = len(blocks) + len(new_sis)
    sst_xml, count = re.subn(r'uniqueCount="\d+"', f'uniqueCount="{unique}"', sst_xml, count=1)
    if count != 1:
        raise RuntimeError("sharedStrings uniqueCount was not found")
    return sheet_xml, sst_xml


def _col_letter(index: int) -> str:
    letters = ""
    n = index
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _sheet_xml(cells: list[tuple[int, int, object]]) -> str:
    rows: dict[int, list[tuple[int, object]]] = {}
    max_col = 1
    max_row = 1
    for row, col, value in cells:
        rows.setdefault(row, []).append((col, value))
        max_col = max(max_col, col)
        max_row = max(max_row, row)
    body = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
        f'<dimension ref="A1:{_col_letter(max_col)}{max_row}"/>',
        "<sheetViews><sheetView workbookViewId=\"0\"/></sheetViews>",
        "<cols>",
        '<col min="1" max="1" width="88" customWidth="1"/>',
        '<col min="2" max="8" width="22" customWidth="1"/>',
        "</cols>",
        "<sheetData>",
    ]
    for row in sorted(rows):
        body.append(f'<row r="{row}">')
        for col, value in sorted(rows[row]):
            ref = f"{_col_letter(col)}{row}"
            if isinstance(value, str):
                body.append(f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(value)}</t></is></c>')
            else:
                body.append(f'<c r="{ref}"><v>{value:.12g}</v></c>')
        body.append("</row>")
    body.append("</sheetData></worksheet>")
    return "".join(body)


def _blended_sheet_cells(doc: dict) -> list[tuple[int, int, object]]:
    p = doc["parameters"]
    g = doc["geometry"]
    z = doc["blend_z"]
    prior = doc["reference_plates"]["prior"]
    book = doc["reference_plates"]["workbook_identified"]
    fuel = doc["fuel"]
    cells: list[tuple[int, int, object]] = []

    def put(row: int, col: int, value: object) -> None:
        cells.append((row, col, value))

    put(1, 1, "Blended Bootstrap data plate — Cozy III VH-COZ (Chase) — 8 Dec 2026")
    put(2, 1, doc["role"])
    put(4, 1, "Parameter")
    put(4, 2, "Value")
    rows = [
        (5, "cd0", p["cd0"], ""),
        (6, "oswald_e", p["e"], ""),
        (7, "prop_polar_slope_m", p["m"], ""),
        (8, "prop_polar_intercept_b", p["b"], ""),
        (9, "ld_max", p["ld_max"], ""),
        (10, "vbg_kcas_697kg", p["vbg_kcas_697kg"], "KCAS"),
        (11, "vbg_kias_697kg", p["vbg_kias_697kg"], "KIAS"),
        (12, "z_cd0_prior0_workbook1", z["cd0"], ""),
        (13, "z_e_prior0_workbook1", z["e"], ""),
        (14, "z_m_prior0_workbook1", z["m"], ""),
        (15, "z_b_prior0_workbook1", z["b"], ""),
        (16, "wing_area_s_ft2", g["wing_area_s_ft2"], "ft^2"),
        (17, "wing_span_b_ft", g["wing_span_b_ft"], "ft"),
        (18, "aspect_ratio", g["aspect_ratio"], "quoted 7.12"),
        (19, "prop_diameter_in", g["prop_diameter_in"], "in"),
        (20, "rated_power_hp", g["rated_power_hp"], "hp"),
        (21, "rated_speed_rpm", g["rated_speed_rpm"], "RPM"),
    ]
    for row, label, value, unit in rows:
        put(row, 1, label)
        put(row, 2, value)
        if unit:
            put(row, 3, unit)
    put(23, 1, "Reference plates kept")
    put(24, 1, "prior_cd0")
    put(24, 2, prior["cd0"])
    put(25, 1, "prior_e")
    put(25, 2, prior["e"])
    put(26, 1, "prior_m")
    put(26, 2, prior["m"])
    put(27, 1, "prior_b")
    put(27, 2, prior["b"])
    put(28, 1, "prior_ld_max")
    put(28, 2, prior["ld_max"])
    put(29, 1, "workbook_cd0")
    put(29, 2, book["cd0"])
    put(30, 1, "workbook_e")
    put(30, 2, book["e"])
    put(31, 1, "workbook_m")
    put(31, 2, book["m"])
    put(32, 1, "workbook_b")
    put(32, 2, book["b"])
    put(33, 1, "workbook_ld_max")
    put(33, 2, book["ld_max"])
    put(35, 1, "Fuel (not used to fit CD0, e, m, b)")
    put(36, 1, "bsfc_default_lb_per_hp_h")
    put(36, 2, BSFC_DEFAULT)
    put(37, 1, "cruise_fuel_actual_L_per_h")
    put(37, 2, CRUISE_FUEL_LPH)
    put(38, 1, "cruise_fuel_predicted_L_per_h_at_bsfc_0_45")
    put(38, 2, fuel["cruise"]["predicted_L_per_h_at_bsfc_0_45"])
    put(39, 1, "cruise_fuel_pct_error")
    put(39, 2, fuel["cruise"]["pct_error_at_bsfc_0_45"])
    put(40, 1, "implied_bsfc_lb_per_hp_h")
    put(40, 2, fuel["cruise"]["implied_bsfc_lb_per_hp_h"])
    put(41, 1, "shaft_hp_preglide")
    put(41, 2, fuel["cruise"]["shaft_hp"])
    put(42, 1, "idle_fuel_actual_L_per_h")
    put(42, 2, IDLE_FUEL_LPH)
    put(43, 1, "idle_fuel_predicted")
    put(43, 2, IDLE_PREDICTED_TEXT)
    put(44, 1, "idle_fuel_used_in_fit")
    put(44, 2, "false")
    put(46, 1, "Metric")
    put(46, 2, "Blended")
    put(46, 3, "Actual")
    put(46, 4, "Pct error")
    put(46, 5, "Prior")
    put(46, 6, "Workbook")
    put(46, 7, "Fit target")
    put(46, 8, "Note")
    for i, row in enumerate(doc["metrics"]):
        r = 47 + i
        put(r, 1, row["label"])
        if row.get("predicted_text"):
            put(r, 2, row["predicted_text"])
        elif row["blended"] is not None:
            put(r, 2, row["blended"])
        if row["actual"] is not None:
            put(r, 3, row["actual"])
        if row["pct_error"] is not None:
            put(r, 4, row["pct_error"])
        if row["prior"] is not None:
            put(r, 5, row["prior"])
        if row["workbook"] is not None:
            put(r, 6, row["workbook"])
        put(r, 7, "yes" if row["fit_target"] else "no")
        put(r, 8, row["note"])
    base = 47 + len(doc["metrics"]) + 2
    put(base, 1, "Trade-off")
    put(base + 1, 1, doc["fit"]["tradeoff"]["summary"])
    put(base + 3, 1, "Assumptions")
    for i, text in enumerate(doc["assumptions"]):
        put(base + 4 + i, 1, text)
    q0 = base + 4 + len(doc["assumptions"]) + 1
    put(q0, 1, "Open questions for Steven")
    for i, text in enumerate(doc["open_questions"]):
        put(q0 + 1 + i, 1, text)
    return cells


def _ensure_workbook_parts(workbook: str, rels: str, content_types: str, app: str) -> tuple[str, str, str, str]:
    if SHEET_NAME not in workbook:
        needle = '<sheet name="Part_A_summary" sheetId="4" r:id="rId4"/>'
        if needle not in workbook:
            raise RuntimeError("Part_A_summary sheet tag missing")
        tag = f'<sheet name="{SHEET_NAME}" sheetId="5" r:id="rId10"/>'
        workbook = workbook.replace(needle, needle + tag, 1)
    if "worksheets/sheet5.xml" not in rels:
        rel = (
            '<Relationship Id="rId10" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet5.xml"/>'
        )
        rels = rels.replace("</Relationships>", rel + "</Relationships>", 1)
    if "/xl/worksheets/sheet5.xml" not in content_types:
        override = (
            '<Override PartName="/xl/worksheets/sheet5.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        content_types = content_types.replace("</Types>", override + "</Types>", 1)
    if SHEET_NAME not in app:
        app = app.replace("<vt:i4>4</vt:i4>", "<vt:i4>5</vt:i4>", 1)
        app = app.replace(
            '<vt:vector size="4" baseType="lpstr">',
            '<vt:vector size="5" baseType="lpstr">',
            1,
        )
        app = app.replace(
            "<vt:lpstr>Part_A_summary</vt:lpstr></vt:vector>",
            f"<vt:lpstr>Part_A_summary</vt:lpstr><vt:lpstr>{SHEET_NAME}</vt:lpstr></vt:vector>",
            1,
        )
    return workbook, rels, content_types, app


def update_companion_workbook(doc: dict, path: Path | None = None) -> Path:
    """Replace C172 notes and write the blended-plate sheet. Measured times stay put."""
    path = default_workbook_path() if path is None else Path(path)
    _assert_sawtooth_unchanged(path)
    with zipfile.ZipFile(path) as archive:
        order = [info.filename for info in archive.infolist()]
        files = {name: archive.read(name) for name in order}
    sheet, strings = _replace_notes(
        files["xl/worksheets/sheet3.xml"].decode("utf-8"),
        files["xl/sharedStrings.xml"].decode("utf-8"),
    )
    files["xl/worksheets/sheet3.xml"] = sheet.encode("utf-8")
    files["xl/sharedStrings.xml"] = strings.encode("utf-8")
    workbook, rels, content_types, app = _ensure_workbook_parts(
        files["xl/workbook.xml"].decode("utf-8"),
        files["xl/_rels/workbook.xml.rels"].decode("utf-8"),
        files["[Content_Types].xml"].decode("utf-8"),
        files["docProps/app.xml"].decode("utf-8"),
    )
    files["xl/workbook.xml"] = workbook.encode("utf-8")
    files["xl/_rels/workbook.xml.rels"] = rels.encode("utf-8")
    files["[Content_Types].xml"] = content_types.encode("utf-8")
    files["docProps/app.xml"] = app.encode("utf-8")
    files["xl/worksheets/sheet5.xml"] = _sheet_xml(_blended_sheet_cells(doc)).encode("utf-8")
    if "xl/worksheets/sheet5.xml" not in order:
        order.append("xl/worksheets/sheet5.xml")
    tmp = path.with_suffix(".xlsx.tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for name in order:
            out.writestr(name, files[name])
    tmp.replace(path)
    return path
