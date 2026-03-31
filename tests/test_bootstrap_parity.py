"""Regression against bootstp1.xls (Cessna 172 example shipped with the sheet)."""

from __future__ import annotations

from pathlib import Path

import pytest
import xlrd

from bootstrap_method.models import BootstrapDataPlate, OperatingPoint
from bootstrap_method.tables import performance_vs_speed
from bootstrap_method.vspeeds import vspeed_row

ROOT = Path(__file__).resolve().parents[1]
XLS = ROOT / "bootstp1.xls"


@pytest.fixture(scope="module")
def sheet():
    return xlrd.open_workbook(str(XLS)).sheet_by_index(0)


@pytest.fixture(scope="module")
def cessna_bdp() -> BootstrapDataPlate:
    sh = xlrd.open_workbook(str(XLS)).sheet_by_index(0)
    return BootstrapDataPlate(
        wing_area_s_ft2=float(sh.cell_value(38, 1)),
        wing_span_b_ft=float(sh.cell_value(39, 1)),
        rated_power_hp=float(sh.cell_value(40, 1)),
        rated_engine_speed_rpm=float(sh.cell_value(41, 1)),
        prop_diameter_d_ft=float(sh.cell_value(42, 1)),
        parasite_cd0=float(sh.cell_value(43, 1)),
        oswald_e=float(sh.cell_value(44, 1)),
        prop_polar_slope_m=float(sh.cell_value(45, 1)),
        prop_polar_intercept_b=float(sh.cell_value(46, 1)),
        engine_dropoff_c=float(sh.cell_value(35, 15)),
    )


def test_part_b_row_density_altitude_4220(sheet, cessna_bdp: BootstrapDataPlate):
    row_idx = 64  # Excel row 65
    h = float(sheet.cell_value(row_idx, 0))
    op = OperatingPoint(gross_weight_lbf=2250.0, density_altitude_ft=h)
    r = vspeed_row(cessna_bdp, op)

    assert r.vm_kcas == pytest.approx(float(sheet.cell_value(row_idx, 1)), rel=1e-4)
    assert r.vmin_kcas == pytest.approx(float(sheet.cell_value(row_idx, 2)), rel=1e-4)
    assert r.vx_kcas == pytest.approx(float(sheet.cell_value(row_idx, 3)), rel=1e-4)
    assert r.aocmax_deg == pytest.approx(float(sheet.cell_value(row_idx, 4)), rel=1e-4)
    assert r.vy_kcas == pytest.approx(float(sheet.cell_value(row_idx, 5)), rel=1e-4)
    assert r.rocmax_fpm == pytest.approx(float(sheet.cell_value(row_idx, 6)), rel=1e-4)
    assert r.vbg_kcas == pytest.approx(float(sheet.cell_value(row_idx, 7)), rel=1e-4)
    assert r.bga_deg == pytest.approx(float(sheet.cell_value(row_idx, 8)), rel=1e-4)
    assert r.vmd_kcas == pytest.approx(float(sheet.cell_value(row_idx, 9)), rel=1e-4)
    assert r.rosmin_fpm == pytest.approx(float(sheet.cell_value(row_idx, 10)), rel=1e-4)


def test_part_c_speed_grid(sheet, cessna_bdp: BootstrapDataPlate):
    op = OperatingPoint(gross_weight_lbf=2250.0, density_altitude_ft=4220.8)
    speeds = [53.0, 56.0, 59.0, 62.0, 65.0, 68.0, 71.0, 74.0, 77.0, 80.0]
    df = performance_vs_speed(cessna_bdp, op, speeds)
    for i, kcas in enumerate(speeds):
        xrow = 85 + i  # Excel rows 86–95 (0-based sheet row 85 = 53 KCAS)
        assert df.iloc[i]["KCAS"] == kcas
        assert df.iloc[i]["thrust_lbf"] == pytest.approx(float(sheet.cell_value(xrow, 1)), rel=1e-4)
        assert df.iloc[i]["drag_lbf"] == pytest.approx(float(sheet.cell_value(xrow, 2)), rel=1e-4)
        assert df.iloc[i]["ROC_fpm"] == pytest.approx(float(sheet.cell_value(xrow, 3)), rel=1e-4)
        assert df.iloc[i]["AOC_deg"] == pytest.approx(float(sheet.cell_value(xrow, 4)), rel=1e-4)
        assert df.iloc[i]["ROS_fpm"] == pytest.approx(float(sheet.cell_value(xrow, 5)), rel=1e-4)
        assert df.iloc[i]["AOS_deg"] == pytest.approx(float(sheet.cell_value(xrow, 6)), rel=1e-4)


def test_engine_dropoff_c_from_spreadsheet(sheet):
    assert float(sheet.cell_value(35, 15)) == pytest.approx(0.12)
