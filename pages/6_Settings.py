"""Database path and app preferences."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from bootstrap_method.constants import ENGINE_DROPOFF_C, KNOTS_TO_FPS, RHO0_SLUG_FT3
from bootstrap_method.persistence import get_app_setting, set_app_setting
from streamlit_app.session import (
    default_sqlite_path_str,
    get_db_connection,
    init_session_state,
    on_sqlite_path_changed,
    render_aircraft_sidebar,
)

st.set_page_config(page_title="Settings", layout="wide")

init_session_state()
render_aircraft_sidebar()

st.header("Settings")

st.subheader("SQLite database")
st.markdown(
    "Performance data and aircraft profiles are stored in a single SQLite file. "
    "Changing the path switches to another file (it is created if missing)."
)

current = st.session_state.get("sqlite_path", default_sqlite_path_str())
new_path = st.text_input("Database file path", value=current, help="Absolute or project-relative path")

if st.button("Apply database path", type="primary"):
    on_sqlite_path_changed(new_path)
    st.success(f"Using `{st.session_state.sqlite_path}`")
    st.rerun()

p = Path(st.session_state.sqlite_path)
st.caption(f"Parent folder exists: **{p.parent.exists()}** — file exists: **{p.exists()}**")

st.subheader("Defaults")
st.caption(f"Built-in default path: `{default_sqlite_path_str()}`")

st.subheader("Lowry / flight-test constants")
st.caption(
    "Used for **CD₀, e, m, b** identification from sawtooth climb and glide rows (bootstp1 B44–B47). "
    "Sea-level density and KCAS→TAS match the spreadsheet; engine drop-off **C** is also used as φ in performance."
)
try:
    _conn = get_db_connection()
except Exception as e:
    st.error(str(e))
    _conn = None

if _conn is not None:
    r0 = st.number_input(
        "Sea-level density ρ₀ (slug/ft³)",
        value=float(get_app_setting(_conn, "rho0_slug_ft3")),
        format="%.7f",
        help=f"bootstp1 default ≈ {RHO0_SLUG_FT3}",
        key="settings_rho0",
    )
    ktf = st.number_input(
        "KCAS → TAS factor (ft/s per knot at σ=1)",
        value=float(get_app_setting(_conn, "knots_to_fps")),
        format="%.8f",
        help=f"Inverse of bootstp1 knot/(ft/s) ≈ {KNOTS_TO_FPS}",
        key="settings_ktf",
    )
    cdrop = st.number_input(
        "Engine altitude power drop-off C",
        value=float(get_app_setting(_conn, "engine_dropoff_c")),
        format="%.4f",
        min_value=0.0,
        max_value=0.99,
        help=f"Spreadsheet P36 / φ model; default {ENGINE_DROPOFF_C}",
        key="settings_c",
    )
    if st.button("Save Lowry constants", type="primary"):
        set_app_setting(_conn, "rho0_slug_ft3", r0)
        set_app_setting(_conn, "knots_to_fps", ktf)
        set_app_setting(_conn, "engine_dropoff_c", cdrop)
        st.success("Saved.")
        st.rerun()
