"""VH-COZ plate is the PR #2 blended plate, not the earlier sawtooth-grid plate."""

from __future__ import annotations

import pytest

from bootstrap_method.models import OperatingPoint
from bootstrap_method.vspeeds import vspeed_row
from cozy_live.assumptions import EMPTY_WEIGHT_KG, EMPTY_WEIGHT_LB, LB_PER_KG
from cozy_live.fdm_xml import render_aircraft_xml
from cozy_live.plate import blended_plate_document, kg_to_lb, load_plate


def test_blended_plate_matches_pr2_json():
    plate = load_plate()
    params = blended_plate_document()["parameters"]
    assert plate.cd0 == params["cd0"]
    assert plate.oswald_e == params["e"]
    assert plate.prop_m == params["m"]
    assert plate.prop_b == params["b"]
    assert plate.ld_max == pytest.approx(params["ld_max"], abs=1e-9)
    assert "cursor/coz-blended-plate-8a1d" in plate.plate_source
    row = vspeed_row(plate.as_bootstrap(), OperatingPoint(kg_to_lb(697.0), 7000.0))
    assert row.vbg_kcas == pytest.approx(params["vbg_kcas_697kg"], abs=0.05)


def test_empty_weight_is_494_kg():
    assert EMPTY_WEIGHT_KG == 494.0
    assert EMPTY_WEIGHT_LB == pytest.approx(494.0 * LB_PER_KG, abs=1e-6)
    xml = render_aircraft_xml(load_plate())
    assert f"{EMPTY_WEIGHT_LB:.1f}" in xml
