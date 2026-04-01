"""SQLite schema: one aircraft row + child table for KIAS→KCAS calibration points."""

from __future__ import annotations

import sqlite3

# Single-user local DB. KIAS calibration is normalized (one row per knot pair) for
# easy editing, diffing, and import/export — not a JSON blob on aircraft.
SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS aircraft (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,
    tail_number         TEXT,
    notes               TEXT,
    propeller_type      TEXT NOT NULL DEFAULT 'fixed_pitch'
                        CHECK (propeller_type IN ('fixed_pitch', 'constant_speed')),
    flaps_gear_note     TEXT,
    -- Bootstrap Data Plate (fixed-pitch); app validates ranges as implemented
    wing_area_s_ft2     REAL,
    wing_span_b_ft      REAL,
    rated_power_p0_hp   REAL,
    rated_speed_n0_rpm  REAL,
    prop_diameter_d_ft  REAL,
    parasite_cd0        REAL,
    efficiency_e        REAL,
    prop_polar_slope_m  REAL,
    prop_polar_intercept_b REAL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS aircraft_kias_calibration (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    aircraft_id  INTEGER NOT NULL,
    kias         REAL NOT NULL,
    kcas         REAL NOT NULL,
    FOREIGN KEY (aircraft_id) REFERENCES aircraft(id) ON DELETE CASCADE,
    UNIQUE (aircraft_id, kias)
);

CREATE INDEX IF NOT EXISTS idx_kias_cal_aircraft_kias
    ON aircraft_kias_calibration (aircraft_id, kias);
"""


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    cur = conn.execute(f"PRAGMA table_info({table})")
    return {str(r[1]) for r in cur.fetchall()}


def _migrate_schema(conn: sqlite3.Connection) -> None:
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='app_settings'"
    )
    if cur.fetchone() is None:
        conn.execute(
            """
            CREATE TABLE app_settings (
                key   TEXT PRIMARY KEY,
                value REAL NOT NULL
            )
            """
        )
    cols = _table_columns(conn, "aircraft")
    if "flight_test_inputs_json" not in cols:
        conn.execute("ALTER TABLE aircraft ADD COLUMN flight_test_inputs_json TEXT")
    if "perf_kcas_min" not in cols:
        conn.execute("ALTER TABLE aircraft ADD COLUMN perf_kcas_min REAL")
    if "perf_kcas_max" not in cols:
        conn.execute("ALTER TABLE aircraft ADD COLUMN perf_kcas_max REAL")
    if "perf_kcas_step" not in cols:
        conn.execute("ALTER TABLE aircraft ADD COLUMN perf_kcas_step REAL")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    _migrate_schema(conn)
    conn.commit()
