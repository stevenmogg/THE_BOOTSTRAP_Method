"""Bootstrap data plate for Cozy III VH-COZ, taken from the companion workbook.

The workbook stores geometry, power and the sawtooth grid. It does not store
CD0, e, m or b. Those four are identified with
``bootstrap_method.lowry_bdp_identification.identify_cd0_oswald_e_m_b`` from the
sawtooth row with the smallest climb product and the row with the largest
glide product — the same rule as ``_summarize_sawtooth``.

Part_A_summary's cached glide time (27.41 s at 85 KCAS) is not used. 27.41 s
is the climb elapsed time at 85 KCAS; the 85 KCAS glide row, which has the
largest glide product, is 40.63 s. Using 27.41 s yields L/Dmax about 8.8,
which disagrees with the grid and with the measured idle glide.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from bootstrap_method.atmosphere import (
    density_altitude_ft_to_sigma,
    kcas_to_true_airspeed_ft_per_s,
    sigma_from_pressure_altitude_ft_and_oat_f,
)
from bootstrap_method.companion_import import (
    _read_kias_calibration,
    _read_sawtooth_runs,
    _summarize_sawtooth,
    parse_companion_workbook,
)
from bootstrap_method.composites import composite_parameters
from bootstrap_method.constants import ENGINE_DROPOFF_C, KNOTS_TO_FPS, RHO0_SLUG_FT3
from bootstrap_method.lowry_bdp_identification import (
    LowryGeometryAndPower,
    LowryIdentificationConstants,
    SawtoothSegment,
    identify_cd0_oswald_e_m_b,
)
from bootstrap_method.models import BootstrapDataPlate, OperatingPoint
from bootstrap_method.steady_flight import power_off_sink_fpm
from bootstrap_method.thrust_drag import drag_lbf, thrust_lbf
from bootstrap_method.vspeeds import vspeed_row
from cozy_live.assumptions import (
    BLENDED_PLATE_ID,
    BLENDED_PLATE_SOURCE_BRANCH,
    LB_PER_KG,
    OWNER_PROP_DIAMETER_IN,
    PRIOR_ASPECT_RATIO,
    PRIOR_CD0,
    PRIOR_E,
    SECTION_LIFT_SLOPE_PER_RAD,
)

BLENDED_PLATE_PATH = Path(__file__).resolve().parent / "data" / "coz_vhcoz_blended_plate_2026-12-08.json"

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKBOOK = REPO_ROOT / "Cozy_COZ_Sawtooth_Bootstrap_Companion.xlsx"


def parabolic_ld_max(cd0: float, oswald_e: float, aspect_ratio: float) -> float:
    """L/Dmax of CD = CD0 + CL²/(π e AR)."""
    return 0.5 * math.sqrt(math.pi * oswald_e * aspect_ratio / cd0)


def cl_at_ld_max(cd0: float, oswald_e: float, aspect_ratio: float) -> float:
    return math.sqrt(cd0 * math.pi * oswald_e * aspect_ratio)


def prior_plate_ld_max() -> float:
    """L/Dmax of the quoted prior plate (CD0 0.023, e 0.81, A 7.12). About 14."""
    return parabolic_ld_max(PRIOR_CD0, PRIOR_E, PRIOR_ASPECT_RATIO)


@dataclass(frozen=True)
class CozyPlate:
    """One fixed-pitch Bootstrap plate plus the bookkeeping behind it."""

    wing_area_ft2: float
    wing_span_ft: float
    rated_power_hp: float
    rated_rpm: float
    prop_diameter_ft: float
    cd0: float
    oswald_e: float
    prop_m: float
    prop_b: float
    engine_dropoff_c: float
    kias_pairs: tuple[tuple[float, float], ...]
    climb_kcas: float
    climb_dt_s: float
    glide_kcas: float
    glide_dt_s: float
    sawtooth_weight_lb: float
    sawtooth_top_ft: float
    sawtooth_bottom_ft: float
    sawtooth_oat_f: float
    workbook_prop_diameter_in: float
    plate_source: str
    aircraft_name: str
    tail: str

    @property
    def prop_diameter_in(self) -> float:
        return self.prop_diameter_ft * 12.0

    @property
    def aspect_ratio(self) -> float:
        return self.wing_span_ft**2 / self.wing_area_ft2

    @property
    def reference_chord_ft(self) -> float:
        """S/b. Bootstrap reference chord, not the main-wing geometric chord."""
        return self.wing_area_ft2 / self.wing_span_ft

    @property
    def induced_drag_factor(self) -> float:
        """1/(π e AR) so CD = CD0 + factor·CL²."""
        return 1.0 / (math.pi * self.oswald_e * self.aspect_ratio)

    @property
    def cl_alpha_per_rad(self) -> float:
        """Prandtl lifting-line CLα from aspect ratio and a0 = 2π."""
        a0 = SECTION_LIFT_SLOPE_PER_RAD
        return a0 / (1.0 + a0 / (math.pi * self.aspect_ratio))

    @property
    def cl_alpha_per_deg(self) -> float:
        return self.cl_alpha_per_rad * math.pi / 180.0

    @property
    def ld_max(self) -> float:
        return parabolic_ld_max(self.cd0, self.oswald_e, self.aspect_ratio)

    @property
    def cl_ld_max(self) -> float:
        return cl_at_ld_max(self.cd0, self.oswald_e, self.aspect_ratio)

    def as_bootstrap(self) -> BootstrapDataPlate:
        return BootstrapDataPlate(
            wing_area_s_ft2=self.wing_area_ft2,
            wing_span_b_ft=self.wing_span_ft,
            rated_power_hp=self.rated_power_hp,
            rated_engine_speed_rpm=self.rated_rpm,
            prop_diameter_d_ft=self.prop_diameter_ft,
            parasite_cd0=self.cd0,
            oswald_e=self.oswald_e,
            prop_polar_slope_m=self.prop_m,
            prop_polar_intercept_b=self.prop_b,
            engine_dropoff_c=self.engine_dropoff_c,
        )


def blended_plate_document() -> dict:
    """PR #2 blended plate. Scalars are loaded, not retyped."""
    return json.loads(BLENDED_PLATE_PATH.read_text())


def implied_cruise_bsfc_lb_per_hp_h() -> float:
    """BSFC that turns the plate's shaft power into the measured 28 L/h."""
    return float(blended_plate_document()["fuel"]["cruise"]["implied_bsfc_lb_per_hp_h"])


def cruise_fuel_lb_per_h() -> float:
    return float(blended_plate_document()["fuel"]["cruise"]["actual_lb_per_h"])


def blended_metric_actual(key: str) -> float:
    doc = blended_plate_document()
    for row in doc["metrics"]:
        if row.get("key") == key:
            return float(row["actual"])
    raise KeyError(key)


def load_plate(workbook: str | Path | None = None) -> CozyPlate:
    """Return the VH-COZ plate the FDM uses.

    Geometry, power and the KIAS table still come from the companion workbook.
    CD₀, e, m and b are the blended 8 Dec 2026 plate from PR #2, not the
    sawtooth-grid identification this FDM used before that retune.
    """
    path = Path(workbook) if workbook is not None else DEFAULT_WORKBOOK
    parsed = parse_companion_workbook(path)
    if parsed.import_errors:
        raise RuntimeError(f"companion import errors: {parsed.import_errors}")
    for label, value in (
        ("wing area", parsed.wing_area_s_ft2),
        ("wing span", parsed.wing_span_b_ft),
        ("rated power", parsed.rated_power_p0_hp),
        ("rated RPM", parsed.rated_speed_n0_rpm),
        ("prop diameter", parsed.prop_diameter_d_in),
    ):
        if value is None or value <= 0:
            raise RuntimeError(f"workbook is missing {label}")

    wb = load_workbook(path, data_only=True)
    pairs = _read_kias_calibration(wb["KIAS_calibration"])
    runs = _read_sawtooth_runs(wb["Sawtooth_runs"], pairs)
    summary = _summarize_sawtooth(runs)
    required = (
        "vx_kcas",
        "dtx_s",
        "vbg_kcas",
        "dtbg_s",
        "climb_weight_lb",
        "glide_weight_lb",
        "climb_top_pa_ft",
        "climb_bottom_pa_ft",
        "climb_oat_f",
        "glide_top_pa_ft",
        "glide_bottom_pa_ft",
        "glide_oat_f",
    )
    missing = [k for k in required if summary.get(k) is None]
    if missing:
        raise RuntimeError(f"sawtooth grid did not yield {missing}")

    # Owner-confirmed diameter (PR #1 / Steven Mogg). The workbook on main
    # still has 66.5 in. m and b depend on diameter; CD0 and e do not.
    diameter_in = OWNER_PROP_DIAMETER_IN
    diameter_ft = diameter_in / 12.0

    blended = blended_plate_document()
    params = blended["parameters"]
    cd0 = float(params["cd0"])
    e = float(params["e"])
    m = float(params["m"])
    b = float(params["b"])
    # Grid identification is kept only as a note. It is not the model plate.
    const = LowryIdentificationConstants(
        sea_level_density_slug_ft3=RHO0_SLUG_FT3,
        knots_to_fps=KNOTS_TO_FPS,
        engine_dropoff_c=ENGINE_DROPOFF_C,
    )
    gp = LowryGeometryAndPower(
        wing_area_s_ft2=float(parsed.wing_area_s_ft2),
        wing_span_b_ft=float(parsed.wing_span_b_ft),
        rated_power_hp=float(parsed.rated_power_p0_hp),
        rated_engine_speed_rpm=float(parsed.rated_speed_n0_rpm),
        prop_diameter_d_ft=diameter_ft,
    )
    grid_cd0, grid_e, grid_m, grid_b = identify_cd0_oswald_e_m_b(
        SawtoothSegment(
            weight_lbf=float(summary["glide_weight_lb"]),
            top_pressure_altitude_ft=float(summary["glide_top_pa_ft"]),
            bottom_pressure_altitude_ft=float(summary["glide_bottom_pa_ft"]),
            oat_f=float(summary["glide_oat_f"]),
            kcas=float(summary["vbg_kcas"]),
            delta_t_s=float(summary["dtbg_s"]),
        ),
        SawtoothSegment(
            weight_lbf=float(summary["climb_weight_lb"]),
            top_pressure_altitude_ft=float(summary["climb_top_pa_ft"]),
            bottom_pressure_altitude_ft=float(summary["climb_bottom_pa_ft"]),
            oat_f=float(summary["climb_oat_f"]),
            kcas=float(summary["vx_kcas"]),
            delta_t_s=float(summary["dtx_s"]),
        ),
        gp,
        const,
    )
    source = (
        f"{BLENDED_PLATE_ID} ({blended['plate_id']}) loaded from "
        f"{BLENDED_PLATE_PATH.name}, copied from "
        f"bootstrap_method/data/{BLENDED_PLATE_PATH.name} on "
        f"{BLENDED_PLATE_SOURCE_BRANCH} (PR #2). "
        f"CD0={cd0:.8f} e={e:.8f} m={m:.8f} b={b:.8f} "
        f"L/Dmax={float(params['ld_max']):.4f} "
        f"Vbg={float(params['vbg_kcas_697kg']):.2f} KCAS at 697 kg. "
        "Replaces the sawtooth-grid plate "
        f"(CD0={grid_cd0:.5f} e={grid_e:.4f} m={grid_m:.4f} b={grid_b:.5f} "
        f"from Vx {summary['vx_kcas']:.0f} KCAS / {summary['dtx_s']:.2f} s and "
        f"Vbg {summary['vbg_kcas']:.0f} KCAS / {summary['dtbg_s']:.2f} s)."
    )

    return CozyPlate(
        wing_area_ft2=float(parsed.wing_area_s_ft2),
        wing_span_ft=float(parsed.wing_span_b_ft),
        rated_power_hp=float(parsed.rated_power_p0_hp),
        rated_rpm=float(parsed.rated_speed_n0_rpm),
        prop_diameter_ft=diameter_ft,
        cd0=float(cd0),
        oswald_e=float(e),
        prop_m=float(m),
        prop_b=float(b),
        engine_dropoff_c=ENGINE_DROPOFF_C,
        kias_pairs=tuple((float(a), float(b_)) for a, b_ in pairs),
        climb_kcas=float(summary["vx_kcas"]),
        climb_dt_s=float(summary["dtx_s"]),
        glide_kcas=float(summary["vbg_kcas"]),
        glide_dt_s=float(summary["dtbg_s"]),
        sawtooth_weight_lb=float(summary["glide_weight_lb"]),
        sawtooth_top_ft=float(summary["glide_top_pa_ft"]),
        sawtooth_bottom_ft=float(summary["glide_bottom_pa_ft"]),
        sawtooth_oat_f=float(summary["glide_oat_f"]),
        workbook_prop_diameter_in=float(parsed.prop_diameter_d_in),
        plate_source=source,
        aircraft_name=parsed.aircraft_name,
        tail=parsed.tail_number or "COZ",
    )


def oat_f_from_isa_dev(pressure_altitude_ft: float, isa_dev_c: float) -> float:
    """Outside air temperature in °F at a pressure altitude and ISA deviation (°C)."""
    h_m = pressure_altitude_ft * 0.3048
    t_c = 15.0 - 0.0065 * h_m + isa_dev_c
    return t_c * 9.0 / 5.0 + 32.0


def density_altitude_ft(pressure_altitude_ft: float, isa_dev_c: float) -> float:
    """Density altitude whose ISA density matches this pressure altitude and OAT."""
    sig = sigma_from_pressure_altitude_ft_and_oat_f(
        pressure_altitude_ft, oat_f_from_isa_dev(pressure_altitude_ft, isa_dev_c)
    )
    lo, hi = -2000.0, 40000.0
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        if density_altitude_ft_to_sigma(mid) > sig:
            lo = mid
        else:
            hi = mid
    return lo


def kg_to_lb(weight_kg: float) -> float:
    return weight_kg * LB_PER_KG


def bootstrap_cruise_tas_kt(plate: CozyPlate, weight_lb: float, density_altitude: float) -> float:
    """Full-throttle level-flight TAS (kt) where Bootstrap thrust equals drag."""
    bdp = plate.as_bootstrap()
    op = OperatingPoint(gross_weight_lbf=weight_lb, density_altitude_ft=density_altitude)
    comp = composite_parameters(bdp, op)
    sigma = density_altitude_ft_to_sigma(density_altitude)
    best = None
    kcas = 60.0
    while kcas < 220.0:
        v = kcas_to_true_airspeed_ft_per_s(kcas, sigma)
        excess = thrust_lbf(comp, v) - drag_lbf(comp, v)
        if excess >= 0.0:
            best = v / KNOTS_TO_FPS
        kcas += 0.5
    if best is None:
        return float("nan")
    return best


def bootstrap_glide_ld(plate: CozyPlate, weight_lb: float, density_altitude: float, kcas: float) -> float:
    """Still-air L/D = cot|γ| from the power-off Bootstrap drag at this KCAS."""
    bdp = plate.as_bootstrap()
    op = OperatingPoint(gross_weight_lbf=weight_lb, density_altitude_ft=density_altitude)
    comp = composite_parameters(bdp, op)
    sigma = density_altitude_ft_to_sigma(density_altitude)
    v = kcas_to_true_airspeed_ft_per_s(kcas, sigma)
    drag = drag_lbf(comp, v)
    sin_g = drag / weight_lb
    if sin_g <= 0.0 or sin_g >= 1.0:
        return float("nan")
    return math.sqrt(1.0 / sin_g**2 - 1.0)


def bootstrap_sink_fpm(plate: CozyPlate, weight_lb: float, density_altitude: float, kcas: float) -> float:
    bdp = plate.as_bootstrap()
    op = OperatingPoint(gross_weight_lbf=weight_lb, density_altitude_ft=density_altitude)
    comp = composite_parameters(bdp, op)
    sigma = density_altitude_ft_to_sigma(density_altitude)
    v = kcas_to_true_airspeed_ft_per_s(kcas, sigma)
    return power_off_sink_fpm(comp, v, weight_lb)


def bootstrap_climb(plate: CozyPlate, weight_lb: float, density_altitude: float):
    """Return (Vy KCAS, max ROC ft/min) from the Bootstrap plate."""
    row = vspeed_row(
        plate.as_bootstrap(),
        OperatingPoint(gross_weight_lbf=weight_lb, density_altitude_ft=density_altitude),
    )
    return row.vy_kcas, row.rocmax_fpm
