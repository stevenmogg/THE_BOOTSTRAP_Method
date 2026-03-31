"""Parse Sawtooth companion .xlsx (any path; e.g. C172_*_TEMPLATE.xlsx from tools/build_c172_companion.py)."""

from __future__ import annotations

import io
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

from bootstrap_method.kias import kias_to_kcas_delta_bracket

REQUIRED_SHEETS = ("KIAS_calibration", "Sawtooth_runs", "Part_A_summary")

# Last data row on KIAS_calibration sheet (must match tools/build_sawtooth_companion.CALIB_LAST_DATA_ROW).
_COMPANION_CALIB_LAST_DATA_ROW = 18


def _as_float(v: Any) -> float | None:
    """Numeric cell value for import; ignores bool, blanks, and non-numeric text."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _get_tblruns_table(ws) -> Any | None:
    """Return the ListObject Table for tblRuns (case-insensitive name match)."""
    tables = getattr(ws, "tables", None) or getattr(ws, "_tables", None)
    if not tables:
        return None
    if "tblRuns" in tables:
        return tables["tblRuns"]
    for name in tables:
        if isinstance(name, str) and name.lower() == "tblruns":
            return tables[name]
    return None


@dataclass
class CompanionImportResult:
    """Data extracted from a companion workbook for creating an aircraft profile."""

    aircraft_name: str
    tail_number: str | None
    wing_area_s_ft2: float | None
    wing_span_b_ft: float | None
    rated_power_p0_hp: float | None
    rated_speed_n0_rpm: float | None
    prop_diameter_d_in: float | None
    parasite_cd0: float | None = None
    efficiency_e: float | None = None
    prop_polar_slope_m: float | None = None
    prop_polar_intercept_b: float | None = None
    kias_pairs: list[tuple[float, float]] = field(default_factory=list)
    # Sawtooth-derived (matches Part_A_summary when Excel has not cached formulas)
    vx_kcas: float | None = None
    dtx_s: float | None = None
    climb_weight_lb: float | None = None
    climb_top_pa_ft: float | None = None
    climb_bottom_pa_ft: float | None = None
    climb_oat_f: float | None = None
    vbg_kcas: float | None = None
    dtbg_s: float | None = None
    glide_weight_lb: float | None = None
    glide_top_pa_ft: float | None = None
    glide_bottom_pa_ft: float | None = None
    glide_oat_f: float | None = None
    import_errors: list[str] = field(default_factory=list)

    def suggested_notes(self) -> str:
        lines = ["Imported from companion workbook."]
        if self.vx_kcas is not None:
            lines.append(
                f"Sawtooth summary (climb): Vx ≈ {self.vx_kcas:.2f} KCAS, Dtx = {self.dtx_s} s, "
                f"W = {self.climb_weight_lb} lb, PA {self.climb_bottom_pa_ft}–{self.climb_top_pa_ft} ft, OAT {self.climb_oat_f} °F."
            )
        if self.vbg_kcas is not None:
            lines.append(
                f"Sawtooth summary (glide): Vbg ≈ {self.vbg_kcas:.2f} KCAS, Dtbg = {self.dtbg_s} s, "
                f"W = {self.glide_weight_lb} lb, PA {self.glide_bottom_pa_ft}–{self.glide_top_pa_ft} ft, OAT {self.glide_oat_f} °F."
            )
        lines.append(
            "If Part_A_summary did not include CD₀, e, m, b, the app can compute them from sawtooth climb/glide "
            "rows (see Bootstrap Data Plate or re-import)."
        )
        return "\n".join(lines)

    def to_session_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["kias_pairs"] = [[a, b] for a, b in self.kias_pairs]
        return d

    @staticmethod
    def from_session_dict(d: dict[str, Any]) -> CompanionImportResult:
        pairs = [(float(x[0]), float(x[1])) for x in d.get("kias_pairs", [])]
        kw = {k: v for k, v in d.items() if k != "kias_pairs"}
        for k in ("parasite_cd0", "efficiency_e", "prop_polar_slope_m", "prop_polar_intercept_b"):
            kw.setdefault(k, None)
        return CompanionImportResult(**kw, kias_pairs=pairs)


def _parse_instructions_aircraft(ws) -> tuple[str, str | None]:
    name, tail = "Imported aircraft", None
    if ws is None:
        return name, tail
    for row in ws.iter_rows(min_row=1, max_row=50, min_col=1, max_col=1):
        v = row[0].value
        if not isinstance(v, str):
            continue
        s = v.strip()
        m = re.match(r"(?i)aircraft:\s*(.+)", s)
        if m:
            name = m.group(1).strip()
        m = re.match(r"(?i)tail:\s*(.+)", s)
        if m:
            tail = m.group(1).strip() or None
    return name, tail


def _read_kias_calibration(ws) -> list[tuple[float, float]]:
    pairs: list[tuple[float, float]] = []
    for r in range(4, _COMPANION_CALIB_LAST_DATA_ROW + 1):
        a, b = ws.cell(r, 1).value, ws.cell(r, 2).value
        if a is None and b is None:
            continue
        try:
            pairs.append((float(a), float(b)))
        except (TypeError, ValueError):
            continue
    pairs.sort(key=lambda t: t[0])
    return pairs


def _kcas_for_row(
    kias: float,
    kias_pairs: list[tuple[float, float]],
    override: Any,
    calib_cell: Any,
) -> float:
    if override is not None and isinstance(override, (int, float)) and not isinstance(override, bool):
        return float(override)
    if calib_cell is not None and isinstance(calib_cell, (int, float)) and not isinstance(calib_cell, bool):
        return float(calib_cell)
    if kias_pairs:
        try:
            return kias_to_kcas_delta_bracket(kias, kias_pairs)
        except ValueError:
            return kias
    return kias


def _tblruns_header_map(ws) -> tuple[int, int, int, dict[str, int]] | None:
    """
    Return (header_row, first_data_row, last_data_row, column_name -> 1-based col index)
    for Excel table tblRuns, or None if missing / unusable.
    """
    tbl = _get_tblruns_table(ws)
    if tbl is None:
        return None
    ref = getattr(tbl, "ref", None)
    if not ref:
        return None
    min_c, min_r, max_c, max_r = range_boundaries(ref)
    headers: dict[str, int] = {}
    for c in range(min_c, max_c + 1):
        v = ws.cell(min_r, c).value
        if v is not None and str(v).strip():
            headers[str(v).strip()] = c
    if "Type" not in headers or "KIAS" not in headers or "Delta_t_s" not in headers:
        return None
    return min_r, min_r + 1, max_r, headers


def _col(cmap: dict[str, int], name: str, default: int) -> int:
    return cmap.get(name, default)


def _read_sawtooth_runs(ws, kias_pairs: list[tuple[float, float]]) -> list[dict[str, Any]]:
    """Read C/G runs from Excel table tblRuns if present; else fixed Sawtooth layout (rows 4–103)."""
    layout = _tblruns_header_map(ws)
    if layout:
        _hdr_r, r1, r2, cmap = layout
    else:
        r1, r2 = 4, 103
        cmap = {
            "Type": 2,
            "KIAS": 3,
            "KCAS_from_calib": 4,
            "KCAS_override": 5,
            "KCAS_eff": 6,
            "Delta_t_s": 7,
            "Weight_lb": 8,
            "KCAS_times_Dt": 9,
            "Top_PA_ft": 10,
            "Bottom_PA_ft": 11,
            "Mid_OAT_F": 12,
            "ClimbProd": 13,
            "GlideProd": 14,
        }

    c_type = _col(cmap, "Type", 2)
    c_kias = _col(cmap, "KIAS", 3)
    c_calib = _col(cmap, "KCAS_from_calib", 4)
    c_over = _col(cmap, "KCAS_override", 5)
    c_kcas = _col(cmap, "KCAS_eff", 6)
    c_dt = _col(cmap, "Delta_t_s", 7)
    c_wt = _col(cmap, "Weight_lb", 8)
    c_kcdt = _col(cmap, "KCAS_times_Dt", 9)
    c_top = _col(cmap, "Top_PA_ft", 10)
    c_bot = _col(cmap, "Bottom_PA_ft", 11)
    c_oat = _col(cmap, "Mid_OAT_F", 12)
    c_climb_prod = _col(cmap, "ClimbProd", 13)
    c_glide_prod = _col(cmap, "GlideProd", 14)

    rows: list[dict[str, Any]] = []
    for r in range(r1, r2 + 1):
        typ = ws.cell(r, c_type).value
        if typ is None or str(typ).strip() == "":
            continue
        t = str(typ).strip().upper()
        if t not in ("C", "G"):
            continue
        kias = ws.cell(r, c_kias).value
        dt = ws.cell(r, c_dt).value
        if kias is None or dt is None:
            continue
        try:
            kias_f = float(kias)
            dt_f = float(dt)
        except (TypeError, ValueError):
            continue
        ke = ws.cell(r, c_kcas).value
        if ke is not None and isinstance(ke, (int, float)) and not isinstance(ke, bool):
            kcas = float(ke)
        else:
            kcas = _kcas_for_row(
                kias_f,
                kias_pairs,
                ws.cell(r, c_over).value,
                ws.cell(r, c_calib).value,
            )
        # Match Part_A_summary / Excel: prefer ClimbProd or GlideProd, then KCAS_times_Dt, else KCAS_eff×Δt.
        typed_prod = (
            _as_float(ws.cell(r, c_climb_prod).value)
            if t == "C"
            else _as_float(ws.cell(r, c_glide_prod).value)
        )
        kcdt_prod = _as_float(ws.cell(r, c_kcdt).value)
        if typed_prod is not None:
            prod = typed_prod
        elif kcdt_prod is not None:
            prod = kcdt_prod
        else:
            prod = kcas * dt_f

        def num(c: int) -> float | None:
            return _as_float(ws.cell(r, c).value)

        rows.append(
            {
                "row": r,
                "type": t,
                "kias": kias_f,
                "kcas": kcas,
                "dt": dt_f,
                "product": prod,
                "weight": num(c_wt),
                "top_pa": num(c_top),
                "bottom_pa": num(c_bot),
                "oat": num(c_oat),
            }
        )
    return rows


def _summarize_sawtooth(runs: list[dict[str, Any]]) -> dict[str, Any]:
    climbs = [x for x in runs if x["type"] == "C"]
    glides = [x for x in runs if x["type"] == "G"]
    out: dict[str, Any] = {}
    if climbs:
        best = min(climbs, key=lambda x: x["product"])
        out.update(
            {
                "vx_kcas": best["kcas"],
                "dtx_s": best["dt"],
                "climb_weight_lb": best["weight"],
                "climb_top_pa_ft": best["top_pa"],
                "climb_bottom_pa_ft": best["bottom_pa"],
                "climb_oat_f": best["oat"],
            }
        )
    if glides:
        bestg = max(glides, key=lambda x: x["product"])
        out.update(
            {
                "vbg_kcas": bestg["kcas"],
                "dtbg_s": bestg["dt"],
                "glide_weight_lb": bestg["weight"],
                "glide_top_pa_ft": bestg["top_pa"],
                "glide_bottom_pa_ft": bestg["bottom_pa"],
                "glide_oat_f": bestg["oat"],
            }
        )
    return out


def _read_poh_from_summary(ws) -> dict[str, float | None]:
    """Read POH + Data Plate aerodynamics/prop rows by label in column A (Part_A_summary)."""
    poh: dict[str, float | None] = {
        "wing_area_s_ft2": None,
        "wing_span_b_ft": None,
        "rated_power_p0_hp": None,
        "rated_speed_n0_rpm": None,
        "prop_diameter_d_in": None,
        "parasite_cd0": None,
        "efficiency_e": None,
        "prop_polar_slope_m": None,
        "prop_polar_intercept_b": None,
    }
    # Exact labels from companion generator + common variants
    label_to_key: dict[str, str] = {}
    for a, b in [
        ("Wing_area_S_ft2", "wing_area_s_ft2"),
        ("Wing_span_B_ft", "wing_span_b_ft"),
        ("Rated_power_P0_hp", "rated_power_p0_hp"),
        ("Rated_speed_N0_RPM", "rated_speed_n0_rpm"),
        ("Prop_diameter_d_in", "prop_diameter_d_in"),
        ("parasite_cd0", "parasite_cd0"),
        ("efficiency_e", "efficiency_e"),
        ("prop_polar_slope_m", "prop_polar_slope_m"),
        ("prop_polar_intercept_b", "prop_polar_intercept_b"),
    ]:
        label_to_key[a] = b
        label_to_key[a.lower()] = b
        label_to_key[a.replace("_", " ")] = b
    for r in range(1, 90):
        raw = ws.cell(r, 1).value
        if raw is None:
            continue
        label = str(raw).strip()
        key = label_to_key.get(label) or label_to_key.get(label.lower())
        if not key:
            continue
        val = ws.cell(r, 2).value
        try:
            poh[key] = float(val) if val is not None and val != "" else None
        except (TypeError, ValueError):
            poh[key] = None
    return poh


def flight_test_inputs_from_companion(pv: CompanionImportResult) -> dict[str, Any] | None:
    """
    Serialize climb/glide sawtooth summary for Lowry B44–B47 identification.

    Elapsed times are the same quantities as bootstp1 B21 / B29 (seconds along the segment).
    """
    out: dict[str, Any] = {}
    if all(
        x is not None
        for x in (
            pv.climb_weight_lb,
            pv.climb_top_pa_ft,
            pv.climb_bottom_pa_ft,
            pv.climb_oat_f,
            pv.vx_kcas,
            pv.dtx_s,
        )
    ):
        out["climb"] = {
            "weight_lbf": float(pv.climb_weight_lb),
            "top_pressure_altitude_ft": float(pv.climb_top_pa_ft),
            "bottom_pressure_altitude_ft": float(pv.climb_bottom_pa_ft),
            "oat_f": float(pv.climb_oat_f),
            "kcas": float(pv.vx_kcas),
            "delta_t_s": float(pv.dtx_s),
        }
    if all(
        x is not None
        for x in (
            pv.glide_weight_lb,
            pv.glide_top_pa_ft,
            pv.glide_bottom_pa_ft,
            pv.glide_oat_f,
            pv.vbg_kcas,
            pv.dtbg_s,
        )
    ):
        out["glide"] = {
            "weight_lbf": float(pv.glide_weight_lb),
            "top_pressure_altitude_ft": float(pv.glide_top_pa_ft),
            "bottom_pressure_altitude_ft": float(pv.glide_bottom_pa_ft),
            "oat_f": float(pv.glide_oat_f),
            "kcas": float(pv.vbg_kcas),
            "delta_t_s": float(pv.dtbg_s),
        }
    return out if out else None


def _read_cached_summary_from_excel(ws) -> dict[str, Any]:
    """Use Part_A_summary column B if Excel cached formula results (rows found by section + label)."""
    out: dict[str, Any] = {}
    section: str | None = None
    for r in range(1, 120):
        cell_a = ws.cell(r, 1).value
        lab = str(cell_a).strip() if cell_a is not None else ""
        if isinstance(cell_a, str):
            if lab.startswith("Climb test"):
                section = "climb"
                continue
            if lab.startswith("Glide test"):
                section = "glide"
                continue
            if lab.startswith("POH / manual") or lab.startswith("POH/"):
                break

        v = ws.cell(r, 2).value
        if v is None or not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        fv = float(v)

        if section == "climb":
            if lab == "Vx_KCAS_min_product":
                out["vx_kcas"] = fv
            elif lab == "Dtx_at_that_row_s":
                out["dtx_s"] = fv
            elif lab == "Climb_weight_lb":
                out["climb_weight_lb"] = fv
            elif lab == "Top_PA_ft":
                out["climb_top_pa_ft"] = fv
            elif lab == "Bottom_PA_ft":
                out["climb_bottom_pa_ft"] = fv
            elif lab == "Mid_OAT_F":
                out["climb_oat_f"] = fv
        elif section == "glide":
            if lab == "Vbg_KCAS_max_product":
                out["vbg_kcas"] = fv
            elif lab == "Dtbg_s":
                out["dtbg_s"] = fv
            elif lab == "Glide_weight_lb":
                out["glide_weight_lb"] = fv
            elif lab == "Top_PA_ft":
                out["glide_top_pa_ft"] = fv
            elif lab == "Bottom_PA_ft":
                out["glide_bottom_pa_ft"] = fv
            elif lab == "Mid_OAT_F":
                out["glide_oat_f"] = fv
    return out


def parse_companion_workbook(source: str | Path | bytes | BinaryIO) -> CompanionImportResult:
    """
    Load a companion .xlsx and extract aircraft identity, POH easy-five, KIAS table,
    and sawtooth summary (from Python parity with the Sawtooth grid if formulas not cached).
    """
    errors: list[str] = []
    if isinstance(source, (str, Path)):
        wb = load_workbook(str(source), data_only=True)
    elif isinstance(source, bytes):
        wb = load_workbook(io.BytesIO(source), data_only=True)
    else:
        wb = load_workbook(source, data_only=True)

    for sh in REQUIRED_SHEETS:
        if sh not in wb.sheetnames:
            errors.append(f"Missing sheet: {sh}")

    ws_inst = wb["Instructions"] if "Instructions" in wb.sheetnames else None
    name, tail = _parse_instructions_aircraft(ws_inst)

    ws_cal = wb["KIAS_calibration"]
    pairs = _read_kias_calibration(ws_cal)
    if not pairs:
        errors.append("No KIAS calibration points found (sheet KIAS_calibration, rows A4:B…).")

    ws_run = wb["Sawtooth_runs"]
    runs = _read_sawtooth_runs(ws_run, pairs)
    summary_py = _summarize_sawtooth(runs)

    ws_sum = wb["Part_A_summary"]
    poh = _read_poh_from_summary(ws_sum)
    summary_xl = _read_cached_summary_from_excel(ws_sum)
    summary = {**summary_py, **{k: v for k, v in summary_xl.items() if v is not None}}

    return CompanionImportResult(
        aircraft_name=name,
        tail_number=tail,
        wing_area_s_ft2=poh["wing_area_s_ft2"],
        wing_span_b_ft=poh["wing_span_b_ft"],
        rated_power_p0_hp=poh["rated_power_p0_hp"],
        rated_speed_n0_rpm=poh["rated_speed_n0_rpm"],
        prop_diameter_d_in=poh["prop_diameter_d_in"],
        parasite_cd0=poh["parasite_cd0"],
        efficiency_e=poh["efficiency_e"],
        prop_polar_slope_m=poh["prop_polar_slope_m"],
        prop_polar_intercept_b=poh["prop_polar_intercept_b"],
        kias_pairs=pairs,
        vx_kcas=summary.get("vx_kcas"),
        dtx_s=summary.get("dtx_s"),
        climb_weight_lb=summary.get("climb_weight_lb"),
        climb_top_pa_ft=summary.get("climb_top_pa_ft"),
        climb_bottom_pa_ft=summary.get("climb_bottom_pa_ft"),
        climb_oat_f=summary.get("climb_oat_f"),
        vbg_kcas=summary.get("vbg_kcas"),
        dtbg_s=summary.get("dtbg_s"),
        glide_weight_lb=summary.get("glide_weight_lb"),
        glide_top_pa_ft=summary.get("glide_top_pa_ft"),
        glide_bottom_pa_ft=summary.get("glide_bottom_pa_ft"),
        glide_oat_f=summary.get("glide_oat_f"),
        import_errors=errors,
    )
