"""Parity with bootstp1.xls B44–B47 (Cessna 172 example)."""

from __future__ import annotations

import pytest

from bootstrap_method.atmosphere import sigma_from_pressure_altitude_ft_and_oat_f
from bootstrap_method.constants import ENGINE_DROPOFF_C, KNOTS_TO_FPS, RHO0_SLUG_FT3
from bootstrap_method.lowry_bdp_identification import (
    LowryGeometryAndPower,
    LowryIdentificationConstants,
    SawtoothSegment,
    identify_cd0_oswald_e_m_b,
)


def test_sigma_matches_bootstp1_intermediate():
    # Within ~1e-5 rel of bootstp1 P18 / P26 (spreadsheet uses slightly different constants).
    assert sigma_from_pressure_altitude_ft_and_oat_f(5000.0, 29.0) == pytest.approx(0.8831199783300742, rel=2e-5)
    assert sigma_from_pressure_altitude_ft_and_oat_f(5000.0, 29.5) == pytest.approx(0.8822173618354604, rel=2e-5)


def test_identify_bdp_c172_example():
    glide = SawtoothSegment(
        weight_lbf=2250.0,
        top_pressure_altitude_ft=5250.0,
        bottom_pressure_altitude_ft=4750.0,
        oat_f=29.5,
        kcas=69.0,
        delta_t_s=42.06,
        tapeline_delta_h_override_ft=488.3015251936437,
    )
    climb = SawtoothSegment(
        weight_lbf=2235.0,
        top_pressure_altitude_ft=5250.0,
        bottom_pressure_altitude_ft=4750.0,
        oat_f=29.0,
        kcas=61.0,
        delta_t_s=52.89,
        tapeline_delta_h_override_ft=487.80244350395276,
    )
    gp = LowryGeometryAndPower(
        wing_area_s_ft2=174.0,
        wing_span_b_ft=35.0 + 10.0 / 12.0,
        rated_power_hp=160.0,
        rated_engine_speed_rpm=2700.0,
        prop_diameter_d_ft=6.25,
    )
    const = LowryIdentificationConstants(
        sea_level_density_slug_ft3=RHO0_SLUG_FT3,
        knots_to_fps=KNOTS_TO_FPS,
        engine_dropoff_c=ENGINE_DROPOFF_C,
    )
    cd0, e, m, b = identify_cd0_oswald_e_m_b(glide, climb, gp, const)
    # ~4e-6 rel on CD₀ from σ / TAS vs bootstp1 intermediates; e,m,b track that residual.
    assert cd0 == pytest.approx(0.037557170774611515, rel=5e-6)
    assert e == pytest.approx(0.7326312081023876, rel=5e-6)
    assert m == pytest.approx(1.6823706232465996, rel=2e-5)
    assert b == pytest.approx(-0.05266763121477744, rel=2e-5)


def test_identify_raises_when_glide_ratio_invalid():
    glide = SawtoothSegment(
        weight_lbf=2250.0,
        top_pressure_altitude_ft=5250.0,
        bottom_pressure_altitude_ft=4750.0,
        oat_f=29.5,
        kcas=69.0,
        delta_t_s=1.0,
    )
    climb = SawtoothSegment(
        weight_lbf=2235.0,
        top_pressure_altitude_ft=5250.0,
        bottom_pressure_altitude_ft=4750.0,
        oat_f=29.0,
        kcas=61.0,
        delta_t_s=52.89,
    )
    gp = LowryGeometryAndPower(
        wing_area_s_ft2=174.0,
        wing_span_b_ft=36.0,
        rated_power_hp=160.0,
        rated_engine_speed_rpm=2700.0,
        prop_diameter_d_ft=6.25,
    )
    const = LowryIdentificationConstants(RHO0_SLUG_FT3, KNOTS_TO_FPS, ENGINE_DROPOFF_C)
    with pytest.raises(ValueError, match="Oswald"):
        identify_cd0_oswald_e_m_b(glide, climb, gp, const)
