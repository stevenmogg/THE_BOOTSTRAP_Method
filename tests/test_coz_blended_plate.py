"""Cozy VH-COZ blended plate: 8 Dec 2026 fit, fuel, and workbook notes."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from bootstrap_method.atmosphere import (
    density_altitude_ft_to_sigma,
    kcas_to_true_airspeed_ft_per_s,
)
from bootstrap_method.companion_import import parse_companion_workbook
from bootstrap_method.composites import composite_parameters
from bootstrap_method.constants import KNOTS_TO_FPS
from bootstrap_method.coz_blended_plate import (
    ANCHORS,
    COZY_KIAS_PAIRS,
    CRUISE_FUEL_LPH,
    IDLE_FUEL_LPH,
    IDLE_PREDICTED_TEXT,
    KG_TO_LBF,
    LEG1_DA_FT,
    W_CRUISE_LEG1_KG,
    W_GLIDE_KG,
    build_document,
    drag_at_kcas,
    evaluate_plate,
    fuel_mass_lb_per_h,
    glide_kcas,
    load_blended_plate,
    load_document,
    point_sink_fpm,
    prior_plate,
    residual_terms,
    sawtooth_tapeline_dh_ft,
    sigma_map,
    workbook_kcas,
    workbook_plate,
)
from bootstrap_method.kias import kias_to_kcas, kias_to_kcas_delta_bracket
from bootstrap_method.models import OperatingPoint
from bootstrap_method.steady_flight import power_off_sink_fpm
from bootstrap_method.thrust_drag import drag_lbf
from bootstrap_method.vspeeds import tas_vmax_fps

ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / "Cozy_COZ_Sawtooth_Bootstrap_Companion.xlsx"


def test_kias_table_matches_workbook_and_glide_speed_is_90():
    wb = load_workbook(WORKBOOK, data_only=False)
    ws = wb["KIAS_calibration"]
    pairs = []
    for row in range(4, 19):
        pairs.append((float(ws.cell(row, 1).value), float(ws.cell(row, 2).value)))
    wb.close()
    assert pairs == list(COZY_KIAS_PAIRS)
    assert glide_kcas() == pytest.approx(90.0)
    assert kias_to_kcas(90.0, list(COZY_KIAS_PAIRS)) == pytest.approx(90.0)
    glide_k, climb_k = workbook_kcas()
    assert glide_k == pytest.approx(kias_to_kcas_delta_bracket(85.0, pairs))
    assert climb_k == pytest.approx(76.0)
    assert glide_k == pytest.approx(85.0)


def test_drag_at_fixed_kcas_matches_drag_lbf_at_two_altitudes():
    plate = prior_plate()
    weight = W_GLIDE_KG * KG_TO_LBF
    drag = drag_at_kcas(plate, weight, 90.0)
    for da in (0.0, 6200.0, 9000.0):
        comp = composite_parameters(plate, OperatingPoint(weight, da))
        sigma = density_altitude_ft_to_sigma(da)
        tas = kcas_to_true_airspeed_ft_per_s(90.0, sigma)
        assert drag == pytest.approx(drag_lbf(comp, tas), rel=1e-9)
        assert point_sink_fpm(plate, da) == pytest.approx(power_off_sink_fpm(comp, tas, weight), rel=1e-9)


def test_prior_and_workbook_plates_match_the_published_identification():
    prior = prior_plate()
    assert prior.parasite_cd0 == pytest.approx(0.0230125523, rel=1e-6)
    assert prior.oswald_e == pytest.approx(0.80697984, rel=1e-5)
    assert prior.prop_polar_slope_m == pytest.approx(1.13103, rel=1e-3)
    assert prior.prop_polar_intercept_b == pytest.approx(-0.019264, abs=2e-4)
    assert sawtooth_tapeline_dh_ft() == pytest.approx(522.451, abs=0.01)
    book = workbook_plate()
    assert book.parasite_cd0 == pytest.approx(0.02479254, rel=1e-4)
    assert book.oswald_e == pytest.approx(0.691085, rel=1e-4)
    assert book.prop_polar_slope_m == pytest.approx(1.20351, rel=1e-3)
    assert book.prop_polar_intercept_b == pytest.approx(-0.022515, abs=2e-4)


def test_prior_cruise_and_descent_match_the_8_dec_comparison():
    ev = evaluate_plate(prior_plate())
    assert ev["cruise_tas_high_kt"] == pytest.approx(178.38, abs=0.08)
    assert ev["ld_90"] == pytest.approx(13.94, abs=0.02)
    assert ev["descent_time_s"] == pytest.approx(594.0, abs=1.5)
    assert ev["distance_nm"] == pytest.approx(14.48, abs=0.05)
    assert ev["height_over_field_ft"] == pytest.approx(3040.0, abs=20.0)
    assert ev["sink_fpm"] == pytest.approx(710.0, abs=3.0)


def test_leg1_tas_uses_730kg_and_density_altitude_7500():
    plate = workbook_plate()
    ev = evaluate_plate(plate)
    comp = composite_parameters(plate, OperatingPoint(W_CRUISE_LEG1_KG * KG_TO_LBF, LEG1_DA_FT))
    tas = tas_vmax_fps(comp) / KNOTS_TO_FPS
    assert ev["cruise_tas_leg1_kt"] == pytest.approx(tas)
    assert LEG1_DA_FT == 7500.0


def test_cruise_anchors_are_weighted_by_stated_uncertainty():
    sigmas = sigma_map()
    assert sigmas["cruise_tas_high_kt"] == 1.5
    assert sigmas["cruise_tas_leg1_kt"] == 3.0
    high = next(a for a in ANCHORS if a.key == "cruise_tas_high_kt")
    leg = next(a for a in ANCHORS if a.key == "cruise_tas_leg1_kt")
    assert high.actual == 173.0
    assert leg.actual == 177.0
    assert (1.0 / high.sigma ** 2) / (1.0 / leg.sigma ** 2) == pytest.approx(4.0)
    names = [name for name, _value in residual_terms((0.4, 0.4, 0.8, 0.8))]
    assert "data:cruise_tas_high_kt" in names
    assert "data:cruise_tas_leg1_kt" in names
    assert not any("fuel" in name or "bsfc" in name or "idle" in name for name in names)


def test_fuel_measurement_does_not_change_aerodynamic_residuals(monkeypatch):
    import bootstrap_method.coz_blended_plate as plate_module

    z = (0.35, 0.35, 0.8, 0.8)
    before = residual_terms(z)
    monkeypatch.setattr(plate_module, "CRUISE_FUEL_LPH", 99.0)
    monkeypatch.setattr(plate_module, "IDLE_FUEL_LPH", 1.0)
    monkeypatch.setattr(plate_module, "BSFC_DEFAULT", 0.99)
    assert residual_terms(z) == before


def test_stored_plate_matches_a_fresh_fit_and_keeps_both_cruise_anchors():
    fresh = build_document()
    stored = load_document()
    for key in ("cd0", "e", "m", "b", "ld_max", "vbg_kcas_697kg"):
        assert fresh["parameters"][key] == pytest.approx(stored["parameters"][key], rel=1e-5, abs=1e-6)
    assert fresh["fit"]["cruise_weight_ratio_high_to_leg1"] == pytest.approx(4.0)
    keys = {row["key"] for row in stored["metrics"]}
    assert "cruise_tas_high_kt" in keys
    assert "cruise_tas_leg1_kt" in keys
    assert "cruise_fuel_L_per_h" in keys
    assert "idle_fuel_L_per_h" in keys
    idle = next(row for row in stored["metrics"] if row["key"] == "idle_fuel_L_per_h")
    assert idle["predicted_text"] == IDLE_PREDICTED_TEXT
    assert idle["fit_target"] is False
    assert idle["actual"] == IDLE_FUEL_LPH
    fuel = next(row for row in stored["metrics"] if row["key"] == "cruise_fuel_L_per_h")
    assert fuel["fit_target"] is False
    assert fuel["actual"] == CRUISE_FUEL_LPH
    assert stored["fuel"]["cruise"]["used_in_aerodynamic_fit"] is False
    assert stored["fuel"]["idle_glide"]["used_in_fit"] is False
    assert stored["fit"]["tradeoff"]["anchors_mutually_inconsistent"] is True
    plate = load_blended_plate()
    assert isinstance(plate.parasite_cd0, float)
    assert plate.rated_power_hp == 160
    assert plate.prop_diameter_d_ft == pytest.approx(5.5)
    assert plate.parasite_cd0 == pytest.approx(stored["parameters"]["cd0"])


def test_implied_bsfc_is_fuel_flow_divided_by_shaft_power():
    doc = load_document()
    hp = doc["fuel"]["cruise"]["shaft_hp"]
    lb_h = fuel_mass_lb_per_h(CRUISE_FUEL_LPH)
    assert doc["fuel"]["cruise"]["actual_lb_per_h"] == pytest.approx(lb_h)
    assert doc["fuel"]["cruise"]["implied_bsfc_lb_per_hp_h"] == pytest.approx(lb_h / hp)
    # Same shaft power on the prior plate: fuel is not an aerodynamic parameter.
    assert evaluate_plate(prior_plate())["cruise_high_hp"] == pytest.approx(hp, rel=1e-6)
    assert evaluate_plate(workbook_plate())["cruise_high_hp"] == pytest.approx(hp, rel=1e-6)
    bsfc = doc["fuel"]["cruise"]["implied_bsfc_lb_per_hp_h"]
    assert 0.36 < bsfc < 0.45
    assert "best-economy" in doc["fuel"]["cruise"]["plausibility"] or "0.38" in doc["fuel"]["cruise"]["plausibility"]


def test_workbook_notes_flag_suspect_glides_and_keep_measured_times():
    wb = load_workbook(WORKBOOK, data_only=False)
    ws = wb["Sawtooth_runs"]
    expected = {
        4: ("C", 70, 32.18),
        5: ("C", 75, 29, ),
        7: ("C", 85, 27.41),
        13: ("G", 85, 40.63),
        14: ("G", 90, 33.2),
    }
    for row, (typ, kias, dt) in expected.items():
        assert ws.cell(row, 2).value == typ
        assert float(ws.cell(row, 3).value) == pytest.approx(kias)
        assert float(ws.cell(row, 7).value) == pytest.approx(dt)
    for row in range(4, 16):
        note = str(ws.cell(row, 15).value)
        assert "Lowry Table 4" not in note
        assert "Cessna" not in note
        assert "Cozy III VH-COZ" in note
    assert "non-monotonic" in str(ws.cell(13, 15).value)
    assert "40.63" in str(ws.cell(13, 15).value)
    assert "33.2" in str(ws.cell(14, 15).value)
    assert "SUSPECT" in str(ws.cell(13, 15).value)
    part = wb["Part_A_summary"]
    assert part["B28"].value == 160
    assert part["B29"].value == 2700
    assert part["B30"].value == "=5*12+6"
    assert "Silver Bullet" in str(part["B35"].value)
    assert "Hertzler" in str(part["B35"].value)
    assert "Dale Martin" in str(part["B35"].value)
    assert part["B37"].value == "SAE 2"
    assert part["B38"].value == 75
    assert "IO-320" in str(part["B40"].value)
    assert part["B42"].value == 2400
    assert "175" in str(part["B44"].value)
    assert part["B19"].value == 27.41
    blended = wb["Blended_plate_2026-12-08"]
    labels = [blended.cell(r, 1).value for r in range(1, 50)]
    assert "cd0" in labels
    assert "workbook_cd0" in labels
    assert "prior_cd0" in labels
    assert "idle_fuel_predicted" in labels
    assert any(IDLE_PREDICTED_TEXT == blended.cell(r, 2).value for r in range(1, 80))
    wb.close()


def test_prop_import_and_chart_parts_survive():
    parsed = parse_companion_workbook(WORKBOOK)
    assert parsed.rated_power_p0_hp == 160
    assert parsed.rated_speed_n0_rpm == 2700
    assert parsed.prop_diameter_d_in == 66
    assert parsed.wing_area_s_ft2 == pytest.approx(95.6)
    assert parsed.import_errors == []
    names = set(zipfile.ZipFile(WORKBOOK).namelist())
    for part in (
        "xl/charts/chart1.xml",
        "xl/charts/style1.xml",
        "xl/charts/colors1.xml",
        "xl/sharedStrings.xml",
        "xl/metadata.xml",
        "xl/worksheets/sheet5.xml",
    ):
        assert part in names


def test_leg1_weight_is_the_stated_interpolation():
    # 11:33 takeoff 741 kg to 12:29 Temora 723 kg. Mid-calibration 12:07 is 34/56 of the way.
    weight = 741.0 + (723.0 - 741.0) * (34.0 / 56.0)
    assert weight == pytest.approx(730.07, abs=0.1)
    assert W_CRUISE_LEG1_KG == 730.0
