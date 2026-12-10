"""JSBSim Cozy model against the Bootstrap plate and the owner's flight points.

These tests need the ``jsbsim`` package and do not need FlightGear.
"""

from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer

import pytest

pytest.importorskip("jsbsim")

from cozy_live.client import CozyClient
from cozy_live.fdm_xml import render_aircraft_xml
from cozy_live.generate import AIRCRAFT_XML, PROPELLER_XML
from cozy_live.performance import cruise, glide, static_rpm, zero_thrust_ld_max
from cozy_live.plate import load_plate, prior_plate_ld_max
from cozy_live.propeller import render_propeller_xml
from cozy_live.service import _Handler
from cozy_live.session import CozyModel


@pytest.fixture(scope="module")
def model():
    return CozyModel(load_plate())


def test_committed_xml_matches_generator():
    plate = load_plate()
    assert AIRCRAFT_XML.read_text() == render_aircraft_xml(plate)
    assert PROPELLER_XML.read_text() == render_propeller_xml(
        plate.prop_m, plate.prop_b, plate.prop_diameter_in
    )


def test_zero_thrust_ld_matches_bootstrap_plate(model):
    row = zero_thrust_ld_max(model)
    assert row["ld"] == pytest.approx(row["bootstrap_ld_max"], abs=0.15)
    # The prior plate (not in the workbook) is the "about 14" figure.
    # The sawtooth plate is an idle-glide reduction and sits lower, near 13.0.
    assert row["ld"] == pytest.approx(prior_plate_ld_max(), abs=1.2)
    assert row["prior_plate_ld_max"] == pytest.approx(14.0, abs=0.05)


def test_glide_at_90_kias_matches_bootstrap_and_sits_near_the_flight_band(model):
    """90 KIAS is 90 KCAS on the Cozy calibration.

    Measured idle glide (about 1100 RPM, windmilling) was L/D 13.2–13.5.
    The sawtooth plate's zero-thrust L/D at this weight and speed is about 13.0,
    because that plate was reduced from an idle glide. The model must match the
    plate; the half-point gap to the later flight is reported, not forced.
    """
    row = glide(model, weight_kg=697, altitude_ft=6000, ias_kt=90, mode="zero_thrust")
    assert row["kcas_kt"] == pytest.approx(90.0)
    assert row["ld"] == pytest.approx(row["bootstrap_ld"], abs=0.25)
    assert row["ld"] == pytest.approx(13.35, abs=0.7)


def test_static_rpm_near_2400(model):
    row = static_rpm(model)
    assert row["engine_running"]
    assert row["rpm"] == pytest.approx(2400, abs=120)
    assert row["thrust_lbf"] > 300


def test_cruise_near_flight_point(model):
    """8 Dec 2026: about 173 KTAS at 8511 ft, ISA+6, about 700 kg, near 2700 RPM."""
    row = cruise(model, weight_kg=700, altitude_ft=8511, rpm=2700, isa_dev_c=6)
    assert row["engine_running"]
    assert row["tas_kt"] == pytest.approx(173, abs=12)
    assert row["rpm"] == pytest.approx(2700, abs=250)
    assert row["fuel_flow_gph"] > 0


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
        assert row["ld"] == pytest.approx(13.0, abs=0.4)
    finally:
        server.shutdown()
