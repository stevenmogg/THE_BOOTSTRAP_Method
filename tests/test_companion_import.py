"""Parse C172 companion workbook."""

from pathlib import Path

import pytest

from bootstrap_method.companion_import import CompanionImportResult, _tblruns_header_map, parse_companion_workbook
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
# Builder default output (run: python tools/build_c172_companion.py)
C172 = ROOT / "C172_Sawtooth_Bootstrap_Companion_TEMPLATE.xlsx"


def test_sawtooth_grid_layout_on_c172():
    """Companion no longer embeds an Excel table (tblRuns); import uses fixed column layout."""
    if not C172.exists():
        pytest.skip("C172 companion xlsx not built")
    wb = load_workbook(C172)
    ws = wb["Sawtooth_runs"]
    assert _tblruns_header_map(ws) is None
    assert ws.cell(3, 2).value == "Type"
    assert ws.cell(3, 4).value == "KCAS_from_calib"
    assert ws.cell(4, 4).value is not None and str(ws.cell(4, 4).value).startswith("=IF(")


def test_parse_c172_companion():
    if not C172.exists():
        pytest.skip("C172 companion xlsx not built")
    r = parse_companion_workbook(C172)
    assert "Cessna" in r.aircraft_name or "172" in r.aircraft_name
    assert r.tail_number == "N6346D"
    assert r.wing_area_s_ft2 == pytest.approx(174)
    assert r.wing_span_b_ft == pytest.approx(35.83333333333334)
    assert r.rated_power_p0_hp == 160
    assert r.rated_speed_n0_rpm == 2700
    assert r.prop_diameter_d_in == 75
    assert r.parasite_cd0 == pytest.approx(0.037557170774611515)
    assert r.efficiency_e == pytest.approx(0.7326312081023876)
    assert r.prop_polar_slope_m == pytest.approx(1.6823706232465996)
    assert r.prop_polar_intercept_b == pytest.approx(-0.05266763121477744)
    assert len(r.kias_pairs) >= 10
    assert r.vx_kcas is not None
    assert r.vbg_kcas is not None


def test_session_roundtrip():
    r = CompanionImportResult(aircraft_name="X", tail_number="N1", wing_area_s_ft2=1.0, wing_span_b_ft=2.0, rated_power_p0_hp=3.0, rated_speed_n0_rpm=4.0, prop_diameter_d_in=5.0, kias_pairs=[(40.0, 41.0)])
    d = r.to_session_dict()
    r2 = CompanionImportResult.from_session_dict(d)
    assert r2.kias_pairs == [(40.0, 41.0)]
