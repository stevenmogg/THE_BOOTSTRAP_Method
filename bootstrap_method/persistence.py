"""SQLite CRUD for aircraft and KIAS calibration (single-user local DB)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from bootstrap_method.constants import ENGINE_DROPOFF_C, KNOTS_TO_FPS, RHO0_SLUG_FT3
from bootstrap_method.db.schema import init_db
from bootstrap_method.lowry_bdp_identification import LowryIdentificationConstants
from bootstrap_method.models import BootstrapDataPlate

_APP_SETTING_DEFAULTS: dict[str, float] = {
    "rho0_slug_ft3": RHO0_SLUG_FT3,
    "knots_to_fps": KNOTS_TO_FPS,
    "engine_dropoff_c": ENGINE_DROPOFF_C,
}


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    ensure_app_settings_defaults(conn)
    return conn


def ensure_app_settings_defaults(conn: sqlite3.Connection) -> None:
    for key, val in _APP_SETTING_DEFAULTS.items():
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
            (key, float(val)),
        )
    conn.commit()


def get_app_setting(conn: sqlite3.Connection, key: str) -> float:
    ensure_app_settings_defaults(conn)
    cur = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    if row is None:
        return float(_APP_SETTING_DEFAULTS[key])
    return float(row[0])


def set_app_setting(conn: sqlite3.Connection, key: str, value: float) -> None:
    if key not in _APP_SETTING_DEFAULTS:
        raise ValueError(f"Unknown app setting: {key}")
    conn.execute(
        """
        INSERT INTO app_settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, float(value)),
    )
    conn.commit()


def get_lowry_identification_constants(conn: sqlite3.Connection) -> LowryIdentificationConstants:
    return LowryIdentificationConstants(
        sea_level_density_slug_ft3=get_app_setting(conn, "rho0_slug_ft3"),
        knots_to_fps=get_app_setting(conn, "knots_to_fps"),
        engine_dropoff_c=get_app_setting(conn, "engine_dropoff_c"),
    )


def get_aircraft_flight_test_dict(conn: sqlite3.Connection, aircraft_id: int) -> dict[str, Any] | None:
    row = get_aircraft_row(conn, aircraft_id)
    if not row:
        return None
    raw = row.get("flight_test_inputs_json")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def list_aircraft(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    cur = conn.execute(
        "SELECT id, name, tail_number, notes, created_at FROM aircraft ORDER BY name COLLATE NOCASE, id"
    )
    return [dict(r) for r in cur.fetchall()]


def get_aircraft_row(conn: sqlite3.Connection, aircraft_id: int) -> dict[str, Any] | None:
    cur = conn.execute("SELECT * FROM aircraft WHERE id = ?", (aircraft_id,))
    row = cur.fetchone()
    return dict(row) if row else None


def create_aircraft(conn: sqlite3.Connection, name: str, tail_number: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO aircraft (name, tail_number) VALUES (?, ?)",
        (name.strip(), tail_number.strip() if tail_number else None),
    )
    conn.commit()
    return int(cur.lastrowid)


def update_aircraft_meta(
    conn: sqlite3.Connection,
    aircraft_id: int,
    *,
    name: str | None = None,
    tail_number: str | None = None,
    notes: str | None = None,
    flaps_gear_note: str | None = None,
) -> None:
    fields: list[str] = []
    vals: list[Any] = []
    if name is not None:
        fields.append("name = ?")
        vals.append(name.strip())
    if tail_number is not None:
        fields.append("tail_number = ?")
        vals.append(tail_number.strip() if tail_number else None)
    if notes is not None:
        fields.append("notes = ?")
        vals.append(notes)
    if flaps_gear_note is not None:
        fields.append("flaps_gear_note = ?")
        vals.append(flaps_gear_note)
    if not fields:
        return
    fields.append("updated_at = datetime('now')")
    vals.append(aircraft_id)
    conn.execute(f"UPDATE aircraft SET {', '.join(fields)} WHERE id = ?", vals)
    conn.commit()


def update_aircraft_flight_test_json(
    conn: sqlite3.Connection, aircraft_id: int, payload: str | None
) -> None:
    conn.execute(
        """
        UPDATE aircraft
        SET flight_test_inputs_json = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (payload, aircraft_id),
    )
    conn.commit()


def update_aircraft_bdp(conn: sqlite3.Connection, aircraft_id: int, **kwargs: float | None) -> None:
    """Update BDP columns; keys use DB names: wing_area_s_ft2, rated_power_p0_hp, etc."""
    col_map = {
        "wing_area_s_ft2": "wing_area_s_ft2",
        "wing_span_b_ft": "wing_span_b_ft",
        "rated_power_p0_hp": "rated_power_p0_hp",
        "rated_speed_n0_rpm": "rated_speed_n0_rpm",
        "prop_diameter_d_ft": "prop_diameter_d_ft",
        "parasite_cd0": "parasite_cd0",
        "efficiency_e": "efficiency_e",
        "prop_polar_slope_m": "prop_polar_slope_m",
        "prop_polar_intercept_b": "prop_polar_intercept_b",
    }
    sets: list[str] = []
    vals: list[Any] = []
    for py_key, val in kwargs.items():
        if py_key not in col_map:
            continue
        sets.append(f"{col_map[py_key]} = ?")
        vals.append(val)
    if not sets:
        return
    sets.append("updated_at = datetime('now')")
    vals.append(aircraft_id)
    conn.execute(f"UPDATE aircraft SET {', '.join(sets)} WHERE id = ?", vals)
    conn.commit()


def delete_aircraft(conn: sqlite3.Connection, aircraft_id: int) -> None:
    conn.execute("DELETE FROM aircraft WHERE id = ?", (aircraft_id,))
    conn.commit()


def get_kias_pairs(conn: sqlite3.Connection, aircraft_id: int) -> list[tuple[float, float]]:
    cur = conn.execute(
        "SELECT kias, kcas FROM aircraft_kias_calibration WHERE aircraft_id = ? ORDER BY kias",
        (aircraft_id,),
    )
    return [(float(r[0]), float(r[1])) for r in cur.fetchall()]


def replace_kias_calibration(conn: sqlite3.Connection, aircraft_id: int, pairs: list[tuple[float, float]]) -> None:
    conn.execute("DELETE FROM aircraft_kias_calibration WHERE aircraft_id = ?", (aircraft_id,))
    for kias, kcas in pairs:
        conn.execute(
            "INSERT INTO aircraft_kias_calibration (aircraft_id, kias, kcas) VALUES (?,?,?)",
            (aircraft_id, kias, kcas),
        )
    conn.commit()


def aircraft_label(row: dict[str, Any] | None) -> str:
    if not row:
        return "—"
    tail = row.get("tail_number") or "—"
    return f"{row.get('name', '?')} ({tail})"


def row_to_bootstrap_data_plate(
    row: dict[str, Any], *, engine_dropoff_c: float | None = None
) -> BootstrapDataPlate | None:
    """Return plate if all BDP fields are present; else None."""
    keys = [
        "wing_area_s_ft2",
        "wing_span_b_ft",
        "rated_power_p0_hp",
        "rated_speed_n0_rpm",
        "prop_diameter_d_ft",
        "parasite_cd0",
        "efficiency_e",
        "prop_polar_slope_m",
        "prop_polar_intercept_b",
    ]
    if any(row.get(k) is None for k in keys):
        return None
    c = ENGINE_DROPOFF_C if engine_dropoff_c is None else float(engine_dropoff_c)
    return BootstrapDataPlate(
        wing_area_s_ft2=float(row["wing_area_s_ft2"]),
        wing_span_b_ft=float(row["wing_span_b_ft"]),
        rated_power_hp=float(row["rated_power_p0_hp"]),
        rated_engine_speed_rpm=float(row["rated_speed_n0_rpm"]),
        prop_diameter_d_ft=float(row["prop_diameter_d_ft"]),
        parasite_cd0=float(row["parasite_cd0"]),
        oswald_e=float(row["efficiency_e"]),
        prop_polar_slope_m=float(row["prop_polar_slope_m"]),
        prop_polar_intercept_b=float(row["prop_polar_intercept_b"]),
        engine_dropoff_c=c,
    )


def get_bootstrap_data_plate(conn: sqlite3.Connection, aircraft_id: int) -> BootstrapDataPlate | None:
    row = get_aircraft_row(conn, aircraft_id)
    if not row:
        return None
    c = get_app_setting(conn, "engine_dropoff_c")
    return row_to_bootstrap_data_plate(row, engine_dropoff_c=c)
