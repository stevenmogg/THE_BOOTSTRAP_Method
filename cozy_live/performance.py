"""Performance queries against the live Cozy JSBSim model.

Speeds asked for as KIAS are turned into KCAS with the companion workbook's
bracket rule (``kias_to_kcas_delta_bracket``), then into true airspeed with
the Bootstrap density ratio at the requested pressure altitude and ISA deviation.
"""

from __future__ import annotations

import math
from typing import Any

from bootstrap_method.kias import kias_to_kcas_delta_bracket

from cozy_live.assumptions import (
    AVGAS_KG_PER_L,
    CL0,
    FLIGHT_CRUISE_ALT_FT,
    LB_PER_KG,
    FLIGHT_CRUISE_ISA_DEV_C,
    FLIGHT_CRUISE_KTAS,
    FLIGHT_CRUISE_WEIGHT_KG,
    FLIGHT_IDLE_IAS_KT,
    FLIGHT_IDLE_LD_HIGH,
    FLIGHT_IDLE_LD_LOW,
    OWNER_CRUISE_RPM,
    OWNER_STATIC_RPM,
)
from cozy_live.plate import (
    CozyPlate,
    bootstrap_climb,
    bootstrap_cruise_tas_kt,
    bootstrap_glide_ld,
    density_altitude_ft,
    kg_to_lb,
    oat_f_from_isa_dev,
    prior_plate_ld_max,
)
from cozy_live.session import KTS_TO_FPS, CozyModel, Point
from bootstrap_method.atmosphere import sigma_from_pressure_altitude_ft_and_oat_f


def _sigma(altitude_ft: float, isa_dev_c: float) -> float:
    return sigma_from_pressure_altitude_ft_and_oat_f(
        altitude_ft, oat_f_from_isa_dev(altitude_ft, isa_dev_c)
    )


def kias_to_tas(plate: CozyPlate, ias_kt: float, altitude_ft: float, isa_dev_c: float) -> tuple[float, float]:
    kcas = kias_to_kcas_delta_bracket(ias_kt, list(plate.kias_pairs))
    tas = kcas / math.sqrt(_sigma(altitude_ft, isa_dev_c))
    return kcas, tas


def _gamma_deg(axial: float, normal: float) -> float:
    return math.degrees(math.atan2(axial, normal))


def _ld_from_gamma(gamma_deg: float) -> float:
    g = math.radians(gamma_deg)
    s = math.sin(g)
    if abs(s) < 1e-6:
        return float("inf")
    return abs(math.cos(g) / s)


def _point_dict(p: Point, **extra: Any) -> dict[str, Any]:
    gamma = _gamma_deg(p.axial_lbf, max(p.normal_lbf, 1.0))
    sink = -p.tas_kt * KTS_TO_FPS * math.sin(math.radians(gamma)) * 60.0
    out = {
        "tas_kt": round(p.tas_kt, 2),
        "alpha_deg": round(p.alpha_deg, 2),
        "throttle": round(p.throttle, 3),
        "rpm": round(p.rpm, 1),
        "power_hp": round(p.power_hp, 1),
        "thrust_lbf": round(p.thrust_lbf, 1),
        "lift_lbf": round(p.lift_lbf, 1),
        "drag_lbf": round(p.drag_lbf, 1),
        "weight_lb": round(p.weight_lb, 1),
        "fuel_flow_gph": round(p.fuel_flow_gph, 2),
        "fuel_flow_pph": round(p.fuel_flow_gph * 6.0, 2),
        "fuel_flow_lph": round((p.fuel_flow_gph * 6.0 / LB_PER_KG) / AVGAS_KG_PER_L, 2),
        "elevator_deg": round(p.elevator_deg, 2),
        "gamma_deg": round(gamma, 2),
        "roc_fpm": round(-sink, 1),
        "sink_fpm": round(sink, 1),
        "ld": None if math.isinf(_ld_from_gamma(gamma)) else round(_ld_from_gamma(gamma), 2),
        "engine_running": p.running,
        "sigma": round(p.sigma, 4),
        "oat_f": round(p.temperature_f, 1),
    }
    out.update(extra)
    return out


def static_rpm(model: CozyModel) -> dict[str, Any]:
    """Full-throttle brake-held static point at sea level."""
    p = model.settle(
        altitude_ft=0.0,
        tas_kt=0.0,
        alpha_deg=0.0,
        throttle=1.0,
        isa_dev_c=0.0,
        weight_lb=kg_to_lb(FLIGHT_CRUISE_WEIGHT_KG),
        seconds=11.0,
        hold_alpha=False,
        ground_static=True,
    )
    return {
        "rpm": round(p.rpm, 1),
        "target_rpm": OWNER_STATIC_RPM,
        "thrust_lbf": round(p.thrust_lbf, 1),
        "power_hp": round(p.power_hp, 1),
        "engine_running": p.running,
    }


def zero_thrust_ld_max(model: CozyModel) -> dict[str, Any]:
    """L/D from the aero tables at the Bootstrap L/Dmax angle of attack.

    Propeller thrust is not included. This is the clean reading of the polar
    that was written into the FDM from the data plate.
    """
    plate = model.plate
    alpha = (plate.cl_ld_max - 0.20) / plate.cl_alpha_per_deg
    lift, drag, _q = model.aero_only(altitude_ft=6000.0, tas_kt=100.0, alpha_deg=alpha)
    ld = lift / drag if drag else float("nan")
    return {
        "alpha_deg": round(alpha, 2),
        "lift_lbf": round(lift, 1),
        "drag_lbf": round(drag, 1),
        "ld": round(ld, 3),
        "bootstrap_ld_max": round(plate.ld_max, 3),
        "prior_plate_ld_max": round(prior_plate_ld_max(), 3),
        "note": (
            "bootstrap_ld_max is the blended 8 Dec 2026 plate from PR #2, "
            "which is the idle windmilling polar (L/Dmax about 13.39). "
            "prior_plate_ld_max is the older CD0=0.023, e=0.81, A=7.12 figure of about 14."
        ),
    }


def glide(
    model: CozyModel,
    *,
    weight_kg: float,
    altitude_ft: float,
    ias_kt: float,
    mode: str = "zero_thrust",
    isa_dev_c: float = 0.0,
) -> dict[str, Any]:
    """Still-air glide at one KIAS.

    ``zero_thrust`` uses aerodynamic lift and drag only.
    ``idle`` runs the engine at throttle 0 so the propeller is included.
    """
    if mode not in ("zero_thrust", "idle"):
        raise ValueError("mode must be zero_thrust or idle")
    plate = model.plate
    weight_lb = kg_to_lb(weight_kg)
    kcas, tas = kias_to_tas(plate, ias_kt, altitude_ft, isa_dev_c)
    da = density_altitude_ft(altitude_ft, isa_dev_c)
    if mode == "zero_thrust":
        # Alpha for this KCAS from CL = W/(qS), then read the polar.
        sig = _sigma(altitude_ft, isa_dev_c)
        v = tas * KTS_TO_FPS
        q = 0.5 * 0.002377 * sig * v * v
        cl = weight_lb / (q * plate.wing_area_ft2)
        alpha = (cl - CL0) / plate.cl_alpha_per_deg
        lift, drag, _q = model.aero_only(
            altitude_ft=altitude_ft, tas_kt=tas, alpha_deg=alpha, isa_dev_c=isa_dev_c
        )
        # T = 0. sin γ = -D/W, cos γ = L/W, renormalise if the alpha is slightly off.
        axial = -drag
        normal = lift
        gamma = _gamma_deg(axial, normal)
        ld = _ld_from_gamma(gamma)
        sink = -tas * KTS_TO_FPS * math.sin(math.radians(gamma)) * 60.0
        result = {
            "mode": mode,
            "weight_kg": weight_kg,
            "altitude_ft": altitude_ft,
            "isa_dev_c": isa_dev_c,
            "ias_kt": ias_kt,
            "kcas_kt": round(kcas, 2),
            "tas_kt": round(tas, 2),
            "alpha_deg": round(alpha, 2),
            "ld": round(ld, 2),
            "sink_fpm": round(sink, 1),
            "gamma_deg": round(gamma, 2),
            "lift_lbf": round(lift, 1),
            "drag_lbf": round(drag, 1),
            "thrust_lbf": 0.0,
            "rpm": None,
            "bootstrap_ld": round(bootstrap_glide_ld(plate, weight_lb, da, kcas), 2),
            "bootstrap_ld_max": round(plate.ld_max, 2),
        }
        return result

    p = model.settle(
        altitude_ft=altitude_ft,
        tas_kt=tas,
        alpha_deg=_alpha_for(plate, weight_lb, tas, altitude_ft, isa_dev_c),
        throttle=0.0,
        isa_dev_c=isa_dev_c,
        weight_lb=weight_lb,
        seconds=10.0,
    )
    # Idle may include a little prop force. Report the force-balance L/D.
    body = _point_dict(p)
    body.update(
        {
            "mode": mode,
            "weight_kg": weight_kg,
            "altitude_ft": altitude_ft,
            "isa_dev_c": isa_dev_c,
            "ias_kt": ias_kt,
            "kcas_kt": round(kcas, 2),
            "bootstrap_ld": round(bootstrap_glide_ld(plate, weight_lb, da, kcas), 2),
            "measured_idle_ld_band": [FLIGHT_IDLE_LD_LOW, FLIGHT_IDLE_LD_HIGH],
            "measured_idle_ias_kt": FLIGHT_IDLE_IAS_KT,
        }
    )
    return body


def _alpha_for(plate: CozyPlate, weight_lb: float, tas_kt: float, altitude_ft: float, isa_dev_c: float) -> float:
    sig = _sigma(altitude_ft, isa_dev_c)
    v = tas_kt * KTS_TO_FPS
    q = 0.5 * 0.002377 * sig * v * v
    cl = weight_lb / max(q * plate.wing_area_ft2, 1.0)
    return max(-2.0, min(8.0, (cl - CL0) / plate.cl_alpha_per_deg))


def best_glide(
    model: CozyModel,
    *,
    weight_kg: float,
    altitude_ft: float,
    mode: str = "zero_thrust",
    isa_dev_c: float = 0.0,
) -> dict[str, Any]:
    """Search KIAS for the best still-air L/D in the Bootstrap band."""
    best = None
    best_ld = -1.0
    # The plate's best glide is near 85–90 KCAS. Sample around it.
    for ias in (70, 80, 85, 90, 100, 110):
        row = glide(
            model,
            weight_kg=weight_kg,
            altitude_ft=altitude_ft,
            ias_kt=float(ias),
            mode=mode,
            isa_dev_c=isa_dev_c,
        )
        ld = row.get("ld") or 0.0
        if ld > best_ld:
            best_ld = ld
            best = row
    assert best is not None
    best["best"] = True
    return best


def litres_per_hour(fuel_flow_gph: float) -> float:
    """JSBSim gallons/hour at 6 lb/US gal, then the PR #2 avgas density 0.72 kg/L."""
    lb_per_h = fuel_flow_gph * 6.0
    return (lb_per_h / LB_PER_KG) / AVGAS_KG_PER_L


def balanced_level(
    model: CozyModel,
    *,
    altitude_ft: float,
    isa_dev_c: float,
    weight_kg: float,
    throttle: float,
    tas_low: float,
    tas_high: float,
) -> dict[str, Any]:
    """TAS where thrust matches drag, bracketed at one fixed throttle.

    RPM and fuel flow are interpolated with the same fraction. The bracket
    must contain a sign change in excess thrust.
    """
    weight_lb = kg_to_lb(weight_kg)
    ends = []
    for tas in (tas_low, tas_high):
        alpha = _alpha_for(model.plate, weight_lb, tas, altitude_ft, isa_dev_c)
        ends.append(
            model.settle(
                altitude_ft=altitude_ft,
                tas_kt=tas,
                alpha_deg=alpha,
                throttle=throttle,
                isa_dev_c=isa_dev_c,
                weight_lb=weight_lb,
                seconds=8.0,
            )
        )
    lo, hi = ends
    span = lo.axial_lbf - hi.axial_lbf
    frac = 0.5 if abs(span) < 1e-6 else lo.axial_lbf / span
    frac = min(1.0, max(0.0, frac))
    tas = tas_low + frac * (tas_high - tas_low)
    rpm = lo.rpm + frac * (hi.rpm - lo.rpm)
    gph = lo.fuel_flow_gph + frac * (hi.fuel_flow_gph - lo.fuel_flow_gph)
    hp = lo.power_hp + frac * (hi.power_hp - lo.power_hp)
    return {
        "tas_kt": tas,
        "rpm": rpm,
        "fuel_flow_gph": gph,
        "fuel_flow_lph": litres_per_hour(gph),
        "power_hp": hp,
        "throttle": throttle,
        "excess_low_lbf": lo.axial_lbf,
        "excess_high_lbf": hi.axial_lbf,
        "bracket_crossed": lo.axial_lbf * hi.axial_lbf <= 0.0,
    }


def cruise(
    model: CozyModel,
    *,
    weight_kg: float,
    altitude_ft: float,
    rpm: float,
    isa_dev_c: float = 0.0,
) -> dict[str, Any]:
    """Level-flight TAS and fuel flow near the requested RPM.

    Throttle is driven so thrust matches drag. TAS is searched so the
    resulting RPM is near the request. Fixed-pitch RPM is an outcome of
    throttle and speed; the search reports the closest level point.
    """
    plate = model.plate
    weight_lb = kg_to_lb(weight_kg)
    da = density_altitude_ft(altitude_ft, isa_dev_c)
    boot_tas = bootstrap_cruise_tas_kt(plate, weight_lb, da)
    # Sample a band around the Bootstrap full-throttle TAS. Four points is
    # enough to see where RPM crosses the request.
    center = boot_tas if math.isfinite(boot_tas) else 170.0
    samples = []
    for tas in (center - 15.0, center - 5.0, center + 5.0, center + 15.0):
        if tas < 110.0:
            continue
        p = model.level_flight(
            altitude_ft=altitude_ft,
            tas_kt=tas,
            isa_dev_c=isa_dev_c,
            weight_lb=weight_lb,
            seconds=11.0,
        )
        samples.append(p)
    if not samples:
        raise RuntimeError("cruise search produced no points")
    best = min(samples, key=lambda p: abs(p.rpm - rpm))
    # One refinement halfway toward a neighbour on the other side of the target, if any.
    below = [p for p in samples if p.rpm <= rpm]
    above = [p for p in samples if p.rpm >= rpm]
    if below and above:
        lo = max(below, key=lambda p: p.rpm)
        hi = min(above, key=lambda p: p.rpm)
        mid = 0.5 * (lo.tas_kt + hi.tas_kt)
        refined = model.level_flight(
            altitude_ft=altitude_ft,
            tas_kt=mid,
            isa_dev_c=isa_dev_c,
            weight_lb=weight_lb,
        )
        if abs(refined.rpm - rpm) < abs(best.rpm - rpm):
            best = refined
    body = _point_dict(best)
    body.update(
        {
            "weight_kg": weight_kg,
            "altitude_ft": altitude_ft,
            "isa_dev_c": isa_dev_c,
            "rpm_request": rpm,
            "bootstrap_full_throttle_tas_kt": None if not math.isfinite(boot_tas) else round(boot_tas, 1),
            "flight_target_tas_kt": FLIGHT_CRUISE_KTAS,
            "flight_target_rpm": OWNER_CRUISE_RPM,
            "flight_target_altitude_ft": FLIGHT_CRUISE_ALT_FT,
            "flight_target_isa_dev_c": FLIGHT_CRUISE_ISA_DEV_C,
            "density_altitude_ft": round(da, 0),
        }
    )
    return body


def climb(
    model: CozyModel,
    *,
    weight_kg: float,
    altitude_ft: float,
    isa_dev_c: float = 0.0,
    kcas: float | None = None,
) -> dict[str, Any]:
    """Full-throttle climb. Defaults to a short search around Bootstrap Vy."""
    plate = model.plate
    weight_lb = kg_to_lb(weight_kg)
    da = density_altitude_ft(altitude_ft, isa_dev_c)
    vy, roc_boot = bootstrap_climb(plate, weight_lb, da)
    sig = _sigma(altitude_ft, isa_dev_c)
    if kcas is None:
        kcas_list = [vy - 10.0, vy, vy + 10.0]
    else:
        kcas_list = [kcas]
    best = None
    best_roc = -1e9
    for kc in kcas_list:
        if not math.isfinite(kc) or kc < 60:
            continue
        tas = kc / math.sqrt(sig)
        alpha = _alpha_for(plate, weight_lb, tas, altitude_ft, isa_dev_c)
        p = model.settle(
            altitude_ft=altitude_ft,
            tas_kt=tas,
            alpha_deg=alpha,
            throttle=1.0,
            isa_dev_c=isa_dev_c,
            weight_lb=weight_lb,
            seconds=10.0,
        )
        row = _point_dict(p, kcas_kt=round(kc, 1))
        if row["roc_fpm"] > best_roc:
            best_roc = row["roc_fpm"]
            best = row
    if best is None:
        raise RuntimeError("climb search produced no points")
    best["bootstrap_vy_kcas"] = None if not math.isfinite(vy) else round(vy, 1)
    best["bootstrap_roc_fpm"] = None if not math.isfinite(roc_boot) else round(roc_boot, 0)
    best["weight_kg"] = weight_kg
    best["altitude_ft"] = altitude_ft
    best["isa_dev_c"] = isa_dev_c
    best["density_altitude_ft"] = round(da, 0)
    return best


def trim(
    model: CozyModel,
    *,
    weight_kg: float,
    altitude_ft: float,
    ias_kt: float | None = None,
    tas_kt: float | None = None,
    throttle: float | None = None,
    rpm: float | None = None,
    isa_dev_c: float = 0.0,
) -> dict[str, Any]:
    """Steady point at a speed, with elevator driven to the requested alpha.

    Pass ``throttle`` or ``rpm``. An RPM request uses the level-flight search.
    """
    plate = model.plate
    weight_lb = kg_to_lb(weight_kg)
    if tas_kt is None:
        if ias_kt is None:
            raise ValueError("trim needs ias_kt or tas_kt")
        _kcas, tas_kt = kias_to_tas(plate, ias_kt, altitude_ft, isa_dev_c)
    if rpm is not None and throttle is None:
        return cruise(
            model,
            weight_kg=weight_kg,
            altitude_ft=altitude_ft,
            rpm=rpm,
            isa_dev_c=isa_dev_c,
        )
    if throttle is None:
        throttle = 0.75
    alpha = _alpha_for(plate, weight_lb, tas_kt, altitude_ft, isa_dev_c)
    p = model.settle(
        altitude_ft=altitude_ft,
        tas_kt=tas_kt,
        alpha_deg=alpha,
        throttle=throttle,
        isa_dev_c=isa_dev_c,
        weight_lb=weight_lb,
        seconds=10.0,
    )
    body = _point_dict(p)
    body.update(
        {
            "weight_kg": weight_kg,
            "altitude_ft": altitude_ft,
            "isa_dev_c": isa_dev_c,
            "ias_kt": ias_kt,
        }
    )
    return body
