"""JSBSim Cozy model against the blended plate and Steven's measured points.

Tolerances are stated on each test. The leg-1 177 KTAS point and both fuel
flows are asserted as misses: eng_io320 cannot meet them together with the
static RPM and the 173 KTAS cruise. FlightGear is not required.
"""

from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer

import pytest

pytest.importorskip("jsbsim")

from cozy_live.assumptions import (
    CRUISE_HIGH_OAT_C,
    CRUISE_HIGH_PA_FT,
    CRUISE_HIGH_WEIGHT_KG,
    LEG1_GPS_ALT_FT,
    LEG1_OAT_C,
    LEG1_WEIGHT_KG,
)
from cozy_live.client import CozyClient
from cozy_live.fdm_xml import render_aircraft_xml
from cozy_live.generate import AIRCRAFT_XML, PROPELLER_XML
from cozy_live.performance import balanced_level, glide, litres_per_hour, static_rpm, zero_thrust_ld_max
from cozy_live.plate import blended_metric_actual, load_plate
from cozy_live.propeller import render_propeller_xml
from cozy_live.service import _Handler
from cozy_live.session import CozyModel

# Throttle that holds about 2700 RPM with the tuned prop and BSFC 0.382.
CRUISE_THROTTLE = 0.86


def _isa_dev_c(pressure_alt_ft: float, oat_c: float) -> float:
    return oat_c - (15.0 - 0.0065 * pressure_alt_ft * 0.3048)


@pytest.fixture(scope="module")
def model():
    return CozyModel(load_plate())


def test_committed_xml_matches_generator():
    plate = load_plate()
    assert AIRCRAFT_XML.read_text() == render_aircraft_xml(plate)
    assert PROPELLER_XML.read_text() == render_propeller_xml(
        plate.prop_m, plate.prop_b, plate.prop_diameter_in
    )


def test_best_glide_ratio_near_13_4(model):
    """Idle-polar L/Dmax. Tolerance ±0.15 on the blended plate's 13.39."""
    row = zero_thrust_ld_max(model)
    target = blended_metric_actual("ld_90")
    assert target == pytest.approx(13.4, abs=0.001)
    assert row["ld"] == pytest.approx(row["bootstrap_ld_max"], abs=0.1)
    assert row["ld"] == pytest.approx(target, abs=0.15)
    point = glide(model, weight_kg=697, altitude_ft=6000, ias_kt=90, mode="zero_thrust")
    assert point["ld"] == pytest.approx(target, abs=0.25)


def test_static_rpm_2400(model):
    """Full-throttle sea-level static. Tolerance ±40 RPM."""
    row = static_rpm(model)
    assert row["engine_running"]
    assert row["rpm"] == pytest.approx(2400, abs=40)


def test_high_cruise_173_ktas_at_2700_rpm(model):
    """700 kg, 8400 ft PA, OAT 4.4 C (GPS 8511 ft, DA about 9107 ft).

    Tolerance ±4 kt on 173 KTAS and ±50 RPM on 2700. The ±3 kt leg-1 band
    is tighter than this anchor; 173 kt was logged as a 172–175 kt band.
    """
    row = balanced_level(
        model,
        altitude_ft=CRUISE_HIGH_PA_FT,
        isa_dev_c=_isa_dev_c(CRUISE_HIGH_PA_FT, CRUISE_HIGH_OAT_C),
        weight_kg=CRUISE_HIGH_WEIGHT_KG,
        throttle=CRUISE_THROTTLE,
        tas_low=171.0,
        tas_high=176.0,
    )
    assert row["bracket_crossed"]
    assert row["tas_kt"] == pytest.approx(173.0, abs=4.0)
    assert row["rpm"] == pytest.approx(2700.0, abs=50.0)


def test_leg1_177_ktas_is_not_met_with_the_same_prop(model):
    """730 kg, GPS 6425 ft, OAT 11.5 C, target 177 ± 3 kt at 2700 RPM.

    The prop that holds 2400 RPM static and about 174–176 KTAS at 8400 ft
    levels near 173 KTAS here. That is outside the ±3 kt band (177 minus 3).
    Raising thrust enough to gain the rest also pushes the 8400 ft cruise
    further above 173 KTAS.
    """
    row = balanced_level(
        model,
        altitude_ft=LEG1_GPS_ALT_FT,
        isa_dev_c=_isa_dev_c(LEG1_GPS_ALT_FT, LEG1_OAT_C),
        weight_kg=LEG1_WEIGHT_KG,
        throttle=CRUISE_THROTTLE,
        tas_low=168.0,
        tas_high=175.0,
    )
    assert row["bracket_crossed"]
    assert row["rpm"] == pytest.approx(2700.0, abs=80.0)
    assert row["tas_kt"] == pytest.approx(173.0, abs=2.5)
    assert abs(row["tas_kt"] - 177.0) > 3.0


def test_cruise_fuel_stays_above_28_lph(model):
    """BSFC is the PR #2 implied 0.382 lb/hp/h.

    JSBSim 1.3.3 does not make fuel flow equal BSFC times horsepower, and
    raising BSFC further cuts power so the 173 KTAS / 2700 RPM point is lost.
    Tolerance on the achieved flow is ±2 L/h around 35. The 28 L/h target
    is asserted as missed.
    """
    row = balanced_level(
        model,
        altitude_ft=CRUISE_HIGH_PA_FT,
        isa_dev_c=_isa_dev_c(CRUISE_HIGH_PA_FT, CRUISE_HIGH_OAT_C),
        weight_kg=CRUISE_HIGH_WEIGHT_KG,
        throttle=CRUISE_THROTTLE,
        tas_low=171.0,
        tas_high=176.0,
    )
    assert row["fuel_flow_lph"] == pytest.approx(35.0, abs=2.0)
    assert abs(row["fuel_flow_lph"] - blended_metric_actual("cruise_fuel_L_per_h")) > 4.0


def test_idle_fuel_is_stored_not_forced(model):
    """Measured idle fuel is 6 L/h at about 1100 RPM. eng_io320 has one fuel model.

    Throttle closed at the glide settles near 800 RPM and about 2.4 L/h.
    There is no separate idle BSFC to raise that to 6 L/h without also
    raising the cruise burn.
    """
    assert blended_metric_actual("idle_fuel_L_per_h") == pytest.approx(6.0)
    point = model.settle(
        altitude_ft=6000.0,
        tas_kt=100.0,
        alpha_deg=5.0,
        throttle=0.0,
        isa_dev_c=0.0,
        weight_lb=697.0 * 2.2046226218,
        seconds=10.0,
    )
    lph = litres_per_hour(point.fuel_flow_gph)
    assert point.rpm == pytest.approx(800, abs=150)
    assert lph == pytest.approx(2.4, abs=1.0)
    assert lph < 4.0


def test_http_health_and_glide(model):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        client = CozyClient(f"http://127.0.0.1:{port}")
        health = client.health()
        assert health["ok"] is True
        assert health["ld_max"] == pytest.approx(model.plate.ld_max, abs=0.01)
        row = client.glide(weight_kg=697, altitude_ft=6000, ias_kt=90, mode="zero_thrust")
        assert row["ld"] == pytest.approx(13.4, abs=0.3)
    finally:
        server.shutdown()
