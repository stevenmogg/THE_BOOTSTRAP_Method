"""The Cozy plate is identified from the sawtooth grid, not from guessed coefficients."""

from __future__ import annotations

import math

import pytest

from cozy_live.assumptions import PRIOR_ASPECT_RATIO, PRIOR_CD0, PRIOR_E
from cozy_live.plate import load_plate, parabolic_ld_max


def test_grid_identification_not_the_cached_summary():
    plate = load_plate()
    # Min climb product is 76 KCAS / 29 s. Max glide product is 85 KCAS / 40.63 s.
    # Part_A_summary's cached glide time is 27.41 s, which is the climb time at 85 KCAS.
    assert plate.climb_kcas == pytest.approx(76.0)
    assert plate.climb_dt_s == pytest.approx(29.0)
    assert plate.glide_kcas == pytest.approx(85.0)
    assert plate.glide_dt_s == pytest.approx(40.63)
    assert plate.glide_dt_s != pytest.approx(27.41)


def test_plate_numbers_and_geometry():
    plate = load_plate()
    assert plate.wing_area_ft2 == pytest.approx(95.6)
    assert plate.wing_span_ft == pytest.approx(313 / 12)
    assert plate.aspect_ratio == pytest.approx(7.1165, abs=1e-3)
    assert plate.rated_power_hp == pytest.approx(160)
    assert plate.rated_rpm == pytest.approx(2700)
    # Owner-confirmed diameter. The workbook cell on main is still 66.5 in.
    assert plate.prop_diameter_in == pytest.approx(66.0)
    assert plate.workbook_prop_diameter_in == pytest.approx(66.5)
    assert plate.cd0 == pytest.approx(0.023727, rel=1e-3)
    assert plate.oswald_e == pytest.approx(0.7225, rel=1e-3)
    assert plate.prop_m == pytest.approx(1.1515, rel=1e-3)
    assert plate.prop_b == pytest.approx(-0.021516, rel=1e-3)
    assert plate.ld_max == pytest.approx(13.05, abs=0.02)
    assert "sawtooth grid" in plate.plate_source


def test_prior_plate_ld_is_about_14():
    """The quoted prior plate is not in the workbook. It is the 'about 14' figure."""
    ld = parabolic_ld_max(PRIOR_CD0, PRIOR_E, PRIOR_ASPECT_RATIO)
    assert ld == pytest.approx(14.0, abs=0.05)
    cl = math.sqrt(PRIOR_CD0 * math.pi * PRIOR_E * PRIOR_ASPECT_RATIO)
    assert cl == pytest.approx(0.6455, abs=0.002)
