#!/usr/bin/env python3
"""Build Sawtooth Bootstrap companion workbooks (flight-test entry + KIAS→KCAS calibration)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
# Default filename avoids clobbering a manually edited Sawtooth_Bootstrap_Companion.xlsx in the repo root.
OUT = ROOT / "Sawtooth_Bootstrap_Companion_TEMPLATE.xlsx"

GREEN = PatternFill("solid", fgColor="C6EFCE")
HEADER_FONT = Font(bold=True)

# KIAS_calibration: 40–180 kt in 10 kt steps (15 rows). Col C = KCAS−KIAS for that knot.
CALIB_KIAS_START = 40
CALIB_KIAS_END = 180
CALIB_KIAS_STEP = 10
CALIB_FIRST_DATA_ROW = 4
CALIB_NUM_ROWS = (CALIB_KIAS_END - CALIB_KIAS_START) // CALIB_KIAS_STEP + 1
CALIB_LAST_DATA_ROW = CALIB_FIRST_DATA_ROW + CALIB_NUM_ROWS - 1

PART_A_USER_GUIDE = (
    "HOW TO FILL THE CLIMB / GLIDE BLOCK (columns A–B in the sections below)\n\n"
    "1) Use the chart on the Sawtooth_runs sheet: KCAS×Δt is plotted against KCAS. "
    "Climbs (blue) form a cup — best angle-of-climb speed Vx is at the minimum of that curve (Lowry Fig. 3). "
    "Glides (orange) form a hill — best glide speed Vbg is at the maximum.\n\n"
    "2) Rows labeled Vx_KCAS_min_product … Mid_OAT_F are filled by formulas from the Sawtooth_runs grid "
    "(first row matching the smallest climb product / largest glide product). "
    "If you smooth the curves by hand or have tied products, select your speeds from the chart, "
    "then type KCAS, Δt, weight, top/bottom PA, and OAT directly in column B (paste values over the formula if needed).\n\n"
    "3) Every run must use the same top and bottom pressure altitude. "
    "Use the climb-block weight and OAT for the full-throttle sawtooth climbs; "
    "use the glide-block weight and OAT for the idle glides (they may differ between blocks).\n\n"
    "4) Copy the final numbers into bootstp1.xls Part A green cells or into the Streamlit app.\n\n"
    "5) Below the POH block on Part_A_summary, enter parasite CD₀, Oswald e, and prop polar m & b "
    "(same names as bootstp1 / the app Data Plate)."
)


def _add_sawtooth_kcas_chart(wss, *, first_data: int = 4, last_data: int = 103) -> None:
    """Scatter chart: ClimbProd vs KCAS_eff and GlideProd vs KCAS_eff (NA points skipped in Excel)."""
    chart = ScatterChart()
    chart.title = "KCAS×Δt vs KCAS (Vx at climb minimum, Vbg at glide maximum)"
    chart.style = 12
    # openpyxl defaults both value axes to the left; scatter charts need X on the bottom or Excel may repair.
    chart.x_axis.axPos = "b"
    chart.y_axis.axPos = "l"
    chart.x_axis.title = "KCAS"
    chart.y_axis.title = "KCAS × Δt (kt·s)"
    chart.legend.position = "b"
    chart.height = 10.5
    chart.width = 18.0

    xvalues = Reference(wss, min_col=6, min_row=first_data, max_row=last_data)
    y_climb = Reference(wss, min_col=13, min_row=first_data, max_row=last_data)
    chart.series.append(Series(y_climb, xvalues=xvalues, title="Climbs → min = Vx"))
    y_glide = Reference(wss, min_col=14, min_row=first_data, max_row=last_data)
    chart.series.append(Series(y_glide, xvalues=xvalues, title="Glides → max = Vbg"))

    wss.add_chart(chart, "Q5")


def kcas_lookup_delta_formula(saw_row: int) -> str:
    """
    KCAS ≈ indicated KIAS (Sawtooth col C) + delta from calibration row with smallest tab KIAS >= indicated
    (MATCH/INDEX on sorted A; next-higher bracket when strictly between knots).
    """
    lo, hi = CALIB_FIRST_DATA_ROW, CALIB_LAST_DATA_ROW
    a = f"'KIAS_calibration'!$A${lo}:$A${hi}"
    c_rng = f"'KIAS_calibration'!$C${lo}:$C${hi}"
    a_lo = f"'KIAS_calibration'!$A${lo}"
    a_hi = f"'KIAS_calibration'!$A${hi}"
    cr = f"C{saw_row}"
    inner = (
        f'IF({cr}>INDEX({a},MATCH({cr},{a},1)),'
        f'MIN(MATCH({cr},{a},1)+1,ROWS({a})),'
        f'MATCH({cr},{a},1))'
    )
    return (
        f'=IF({cr}="","",'
        f'IF({cr}>{a_hi},{cr}+INDEX({c_rng},ROWS({a})),'
        f'IF({cr}<{a_lo},{cr}+INDEX({c_rng},1),'
        f'{cr}+INDEX({c_rng},{inner})))'
    )


# Part_A_summary references (no ListObject — Excel was removing table-body formulas on open).
_ST = "'Sawtooth_runs'!"
_ST_M = f"{_ST}$M$4:$M$103"
_ST_N = f"{_ST}$N$4:$N$103"


def _part_a_from_climb(col: str) -> str:
    rng = f"{_ST}${col}$4:${col}$103"
    return f'=IFERROR(INDEX({rng},MATCH(AGGREGATE(15,6,{_ST_M},1),{_ST_M},0)),"")'


def _part_a_from_glide(col: str) -> str:
    rng = f"{_ST}${col}$4:${col}$103"
    return f'=IFERROR(INDEX({rng},MATCH(AGGREGATE(14,6,{_ST_N},1),{_ST_N},0)),"")'


def create_companion_workbook() -> Workbook:
    """Blank template: Sawtooth_runs grid A3:O103 (not an Excel table — preserves formulas in Excel for Mac)."""
    wb = Workbook()
    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True

    # --- Instructions ---
    ws0 = wb.active
    ws0.title = "Instructions"
    ws0["A1"] = "Sawtooth climb / glide companion (fixed-pitch Bootstrap, Part A flight data)"
    ws0["A1"].font = Font(bold=True, size=14)
    ws0["A3"] = (
        "Purpose: record sawtooth runs (Table 4 style), apply per-aircraft KIAS→KCAS calibration, "
        "and read KCAS×Δt products. Use graphs of (KCAS×Δt) vs KCAS to refine Vx and Vbg per Lowry; "
        "this sheet also suggests Vx/Vbg from discrete min/max when you have enough points."
    )
    ws0["A5"] = (
        "Copy the resulting Vx, Dtx, Vbg, Dtbg, weights, pressure altitudes, and OAT into "
        "bootstp1.xls Part A (or into the Streamlit app when implemented)."
    )
    ws0["A7"] = "Rules: same top/bottom pressure altitude for every run; stabilize CAS before timing; note flaps/gear."
    ws0["A9"] = (
        "Excel: if KCAS_from_calib / KCAS_eff stay blank, turn on automatic calculation (Formulas → Calculation). "
        "KIAS_calibration lists KIAS every 10 kt (40–180); column C is KCAS−KIAS. "
        "Sawtooth KCAS_from_calib adds that delta to your indicated KIAS using the next knot at or above your speed."
    )
    for r in (3, 5, 7, 9):
        ws0[f"A{r}"].alignment = Alignment(wrap_text=True)
    ws0.column_dimensions["A"].width = 100

    # --- Calibration sheet ---
    wscal = wb.create_sheet("KIAS_calibration")
    wscal["A1"] = "KIAS → KCAS (calibrated ASI)"
    wscal["A1"].font = HEADER_FONT
    wscal["A2"] = (
        f"KIAS every {CALIB_KIAS_STEP} kt from {CALIB_KIAS_START}–{CALIB_KIAS_END} (column A). "
        f"Enter KCAS in column B (default 1:1). Column C = KCAS−KIAS for that row; Sawtooth adds C to indicated KIAS."
    )
    wscal["A2"].alignment = Alignment(wrap_text=True)
    wscal["A3"] = "KIAS"
    wscal["B3"] = "KCAS"
    wscal["C3"] = "Delta_KCAS"
    wscal["A3"].fill = GREEN
    wscal["B3"].fill = GREEN
    wscal["C3"].fill = GREEN
    wscal["A3"].font = HEADER_FONT
    wscal["B3"].font = HEADER_FONT
    wscal["C3"].font = HEADER_FONT
    for i, kias in enumerate(
        range(CALIB_KIAS_START, CALIB_KIAS_END + 1, CALIB_KIAS_STEP),
        start=0,
    ):
        r = CALIB_FIRST_DATA_ROW + i
        wscal.cell(row=r, column=1, value=float(kias))
        wscal.cell(row=r, column=2, value=float(kias))
        wscal.cell(row=r, column=3, value=f'=IF(B{r}="","",B{r}-A{r})')
        wscal.cell(row=r, column=1).fill = GREEN
        wscal.cell(row=r, column=2).fill = GREEN
        wscal.cell(row=r, column=3).fill = GREEN
    wscal.column_dimensions["A"].width = 10
    wscal.column_dimensions["B"].width = 10
    wscal.column_dimensions["C"].width = 12

    # --- Sawtooth sheet (plain grid A3:O103 — no Excel table; ListObjects caused formula removal on some Excel builds)
    wss = wb.create_sheet("Sawtooth_runs")
    wss.merge_cells("A1:O2")
    wss["A1"] = (
        "Enter Type as C (climb, full throttle) or G (glide, idle). "
        "Column C = indicated KIAS. KCAS_from_calib = KIAS + Delta_KCAS from the calibration row at the next 10 kt knot "
        "(≥ your KIAS) on KIAS_calibration, or use KCAS_override. "
        "ClimbProd/GlideProd feed Part_A_summary. Chart to the right for Vx/Vbg."
    )
    wss["A1"].alignment = Alignment(wrap_text=True)

    headers = [
        "Run",
        "Type",
        "KIAS",
        "KCAS_from_calib",
        "KCAS_override",
        "KCAS_eff",
        "Delta_t_s",
        "Weight_lb",
        "KCAS_times_Dt",
        "Top_PA_ft",
        "Bottom_PA_ft",
        "Mid_OAT_F",
        "ClimbProd",
        "GlideProd",
        "Notes",
    ]
    start_row = 4
    for col, h in enumerate(headers, 1):
        cell = wss.cell(row=start_row - 1, column=col, value=h)
        cell.font = HEADER_FONT
        cell.fill = GREEN

    first_data = start_row
    last_data = 103
    for r in range(first_data, last_data + 1):
        wss.cell(row=r, column=1, value=r - first_data + 1)
        wss.cell(row=r, column=2, value="")
        wss.cell(row=r, column=3, value="")
        wss.cell(row=r, column=4, value=kcas_lookup_delta_formula(r))
        wss.cell(row=r, column=5, value="")
        wss.cell(
            row=r,
            column=6,
            value=(
                f"=IF(ISNUMBER({get_column_letter(5)}{r}),{get_column_letter(5)}{r},"
                f'IF({get_column_letter(5)}{r}<>"",{get_column_letter(5)}{r},{get_column_letter(4)}{r}))'
            ),
        )
        wss.cell(row=r, column=7, value="")
        wss.cell(row=r, column=8, value="")
        wss.cell(row=r, column=9, value=f"={get_column_letter(6)}{r}*{get_column_letter(7)}{r}")
        wss.cell(row=r, column=10, value="")
        wss.cell(row=r, column=11, value="")
        wss.cell(row=r, column=12, value="")
        wss.cell(row=r, column=13, value=f'=IF({get_column_letter(2)}{r}="C",{get_column_letter(9)}{r},NA())')
        wss.cell(row=r, column=14, value=f'=IF({get_column_letter(2)}{r}="G",{get_column_letter(9)}{r},NA())')
        wss.cell(row=r, column=15, value="")

    wss.merge_cells("Q3:AD4")
    wss["Q3"] = (
        "Chart below: Climbs (min of curve → Vx). Glides (max → Vbg). "
        "Match Part_A_summary climb/glide block to the speeds you read here (see notes on that sheet)."
    )
    wss["Q3"].alignment = Alignment(wrap_text=True, vertical="top")
    _add_sawtooth_kcas_chart(wss, first_data=first_data, last_data=last_data)

    wss.column_dimensions["A"].width = 6
    wss.column_dimensions["B"].width = 6
    wss.column_dimensions["D"].width = 16
    wss.column_dimensions["E"].width = 14
    wss.column_dimensions["F"].width = 11
    for col in range(3, 16):
        if col not in (4, 5, 6):
            wss.column_dimensions[get_column_letter(col)].width = 14
    wss.column_dimensions["Q"].width = 14

    # --- Summary ---
    wsum = wb.create_sheet("Part_A_summary")
    wsum["A1"] = "Values for bootstp1.xls Part A (or app)"
    wsum["A1"].font = HEADER_FONT
    wsum.merge_cells("A2:B7")
    wsum["A2"] = PART_A_USER_GUIDE
    wsum["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    wsum.row_dimensions[2].height = 180

    wsum["A9"] = "Climb test (suggested from Sawtooth_runs)"
    wsum["A9"].font = HEADER_FONT
    wsum["A10"] = "Vx_KCAS_min_product"
    wsum["B10"] = _part_a_from_climb("F")
    wsum["A11"] = "Dtx_at_that_row_s"
    wsum["B11"] = _part_a_from_climb("G")
    wsum["A12"] = "Climb_weight_lb"
    wsum["B12"] = _part_a_from_climb("H")
    wsum["A13"] = "Top_PA_ft"
    wsum["B13"] = _part_a_from_climb("J")
    wsum["A14"] = "Bottom_PA_ft"
    wsum["B14"] = _part_a_from_climb("K")
    wsum["A15"] = "Mid_OAT_F"
    wsum["B15"] = _part_a_from_climb("L")

    wsum["A17"] = "Glide test (suggested from Sawtooth_runs)"
    wsum["A17"].font = HEADER_FONT
    wsum["A18"] = "Vbg_KCAS_max_product"
    wsum["B18"] = _part_a_from_glide("F")
    wsum["A19"] = "Dtbg_s"
    wsum["B19"] = _part_a_from_glide("G")
    wsum["A20"] = "Glide_weight_lb"
    wsum["B20"] = _part_a_from_glide("H")
    wsum["A21"] = "Top_PA_ft"
    wsum["B21"] = _part_a_from_glide("J")
    wsum["A22"] = "Bottom_PA_ft"
    wsum["B22"] = _part_a_from_glide("K")
    wsum["A23"] = "Mid_OAT_F"
    wsum["B23"] = _part_a_from_glide("L")

    wsum["A25"] = "POH / manual (easy BDP items) — enter beside bootstp1 green cells"
    wsum["A25"].font = HEADER_FONT
    for i, label in enumerate(
        [
            "Wing_area_S_ft2",
            "Wing_span_B_ft",
            "Rated_power_P0_hp",
            "Rated_speed_N0_RPM",
            "Prop_diameter_d_in",
        ],
        start=26,
    ):
        wsum.cell(row=i, column=1, value=label)
        wsum.cell(row=i, column=2, value="")

    wsum["A31"] = "Bootstrap drag & prop polar (Data Plate — same labels as app / bootstp1)"
    wsum["A31"].font = HEADER_FONT
    for i, label in enumerate(
        [
            "parasite_cd0",
            "efficiency_e",
            "prop_polar_slope_m",
            "prop_polar_intercept_b",
        ],
        start=32,
    ):
        wsum.cell(row=i, column=1, value=label)
        cell_b = wsum.cell(row=i, column=2, value="")
        cell_b.fill = GREEN

    wsum["A37"] = (
        "Note: Formula suggestions use the first Sawtooth_runs row that matches the global min climb / max glide product. "
        "Use the Sawtooth_runs chart if you need different Vx/Vbg."
    )
    wsum["A37"].alignment = Alignment(wrap_text=True)
    wsum.column_dimensions["A"].width = 36
    wsum.column_dimensions["B"].width = 22

    return wb


def apply_cessna172_lowry_example(wb: Workbook) -> None:
    """
    Fill Instructions, KIAS calibration (no ASI error), Sawtooth_runs, and POH hints
    from John Lowry's Cessna 172P / N6346D example in bootstp1.xls (Table 4 + extended grids).
    """
    ws0 = wb["Instructions"]
    ws0["A1"] = "C172 — Sawtooth companion (Lowry bootstp1 example aircraft)"
    ws0["A1"].font = Font(bold=True, size=14)
    ws0["A2"] = "Cessna 172P, N6346D — data copied from bootstp1.xls for testing / training."
    ws0["A2"].font = Font(italic=True)
    ws0["A10"] = "Identification (from Lowry spreadsheet)"
    ws0["A11"] = "Aircraft: Cessna 172P"
    ws0["A12"] = "Tail: N6346D"
    ws0["A13"] = "Pilot: John Lowry | Observer: Art Daniel"
    ws0["A14"] = "Flaps/gear: Up (as per example)"
    for rr in range(10, 15):
        ws0[f"A{rr}"].alignment = Alignment(wrap_text=True)

    wscal = wb["KIAS_calibration"]
    # Lowry: no ASI error — 1:1 KCAS=KIAS on the 40–180 / 10 kt grid (Delta_KCAS = 0 until B edited).
    k = CALIB_FIRST_DATA_ROW
    for x in range(CALIB_KIAS_START, CALIB_KIAS_END + 1, CALIB_KIAS_STEP):
        wscal.cell(row=k, column=1, value=float(x))
        wscal.cell(row=k, column=2, value=float(x))
        k += 1

    wss = wb["Sawtooth_runs"]
    first_data = 4
    # (type, kias, dt_s, weight, top_pa, bottom_pa, oat_f, notes)
    # Primary Table 4 runs (bootstp1.xls cols Run 1–4)
    runs: list[tuple[str, float, float, float, float, float, float, str]] = [
        ("C", 53.0, 66.09068351003835, 2261.0, 5250.0, 4750.0, 29.0, "Lowry Table 4 climb"),
        ("G", 62.0, 45.514991455647035, 2256.0, 5250.0, 4750.0, 29.5, "Lowry Table 4 glide"),
        ("C", 56.0, 60.14781359063847, 2251.0, 5250.0, 4750.0, 29.0, "Lowry Table 4 climb"),
        ("G", 65.0, 44.11020776874435, 2246.0, 5250.0, 4750.0, 29.5, "Lowry Table 4 glide"),
        # Additional climb speeds from bootstp1 climb grid (weight nominal 2250)
        ("C", 59.0, 55.99770642201835, 2250.0, 5250.0, 4750.0, 29.0, "Lowry climb series"),
        ("C", 62.0, 53.10494834148994, 2250.0, 5250.0, 4750.0, 29.0, "Lowry climb series"),
        ("C", 65.0, 51.16660845267202, 2250.0, 5250.0, 4750.0, 29.0, "Lowry climb series"),
        ("C", 68.0, 50.0136565380676, 2250.0, 5250.0, 4750.0, 29.0, "Lowry climb series"),
        # Additional glide speeds (bootstp1 glide grid; 62/65 duplicate speeds omitted)
        ("G", 68.0, 42.46702420640673, 2250.0, 5250.0, 4750.0, 29.5, "Lowry glide series"),
        ("G", 71.0, 40.64086558468581, 2250.0, 5250.0, 4750.0, 29.5, "Lowry glide series"),
        ("G", 74.0, 38.68744222897135, 2250.0, 5250.0, 4750.0, 29.5, "Lowry glide series"),
        ("G", 77.0, 36.672925272249344, 2250.0, 5250.0, 4750.0, 29.5, "Lowry glide series"),
    ]

    for i, (typ, kias, dt, wt, top, bot, oat, note) in enumerate(runs):
        r = first_data + i
        wss.cell(row=r, column=2, value=typ)
        wss.cell(row=r, column=3, value=kias)
        wss.cell(row=r, column=7, value=dt)
        wss.cell(row=r, column=8, value=wt)
        wss.cell(row=r, column=10, value=top)
        wss.cell(row=r, column=11, value=bot)
        wss.cell(row=r, column=12, value=oat)
        wss.cell(row=r, column=15, value=note)

    wsum = wb["Part_A_summary"]
    poh = {
        "Wing_area_S_ft2": 174.0,
        "Wing_span_B_ft": 35.0 + 10.0 / 12.0,
        "Rated_power_P0_hp": 160.0,
        "Rated_speed_N0_RPM": 2700.0,
        "Prop_diameter_d_in": 75.0,
    }
    # bootstp1.xls Cessna 172 example (xlrd rows 43–46, col B)
    bdp_lowry = {
        "parasite_cd0": 0.037557170774611515,
        "efficiency_e": 0.7326312081023876,
        "prop_polar_slope_m": 1.6823706232465996,
        "prop_polar_intercept_b": -0.05266763121477744,
    }
    for r in range(1, 45):
        lab = wsum.cell(row=r, column=1).value
        if isinstance(lab, str) and lab.strip() in poh:
            wsum.cell(row=r, column=2, value=poh[lab.strip()])
        if isinstance(lab, str) and lab.strip() in bdp_lowry:
            wsum.cell(row=r, column=2, value=bdp_lowry[lab.strip()])


def main() -> None:
    import argparse

    p = argparse.ArgumentParser(description="Write blank Sawtooth companion workbook (does not touch your edited .xlsx by default).")
    p.add_argument(
        "--out",
        type=Path,
        default=OUT,
        help=f"Output path (default: {OUT.name})",
    )
    args = p.parse_args()
    out = args.out.expanduser().resolve()
    wb = create_companion_workbook()
    wb.save(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
