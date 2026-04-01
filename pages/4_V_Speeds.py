"""Part B: V-speeds vs density altitude (gross weight on this page)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bootstrap_method.persistence import get_aircraft_row, get_bootstrap_data_plate, missing_bdp_scalar_columns
from bootstrap_method.tables import part_b_table
from streamlit_app.glossary import tip
from streamlit_app.session import get_db_connection, init_session_state, render_aircraft_sidebar

st.set_page_config(page_title="V-speeds", layout="wide")

init_session_state()
render_aircraft_sidebar()

st.header("V-speeds (Part B)")

if st.session_state.aircraft_id is None:
    st.warning("Choose an aircraft in the sidebar.")
    st.stop()

try:
    conn = get_db_connection()
except Exception as e:
    st.error(str(e))
    st.stop()

aid = st.session_state.aircraft_id
bdp = get_bootstrap_data_plate(conn, aid)
if bdp is None:
    row = get_aircraft_row(conn, aid)
    missing = missing_bdp_scalar_columns(row)
    st.error(
        "**Bootstrap Data Plate** is incomplete in the database for this aircraft. "
        "The V-speeds page reads saved rows only — numbers you see on the Data Plate screen are not used until you click **Save BDP**."
    )
    if missing:
        st.caption(f"Missing or empty in DB: `{', '.join(missing)}`")
    st.stop()

st.caption("Set **gross weight** and **density altitude** samples here (not global).")

w = st.number_input(
    "Gross weight (lbf)",
    min_value=100.0,
    max_value=20000.0,
    value=2250.0,
    step=50.0,
    help="Aircraft weight used for all Part B outputs.",
    key=f"v_b_w_{aid}",
)

st.subheader("Density altitude samples (ft)")
mode = st.radio("Input style", ("List", "Range"), horizontal=True, key=f"v_b_mode_{aid}")
if mode == "List":
    txt = st.text_area(
        "One altitude per line (ft)",
        value="0\n2000\n4000\n6000\n8000\n10000",
        height=120,
        key=f"v_b_alts_list_{aid}",
    )
    alts = []
    for line in txt.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            alts.append(float(line))
        except ValueError:
            st.error(f"Not a number: {line!r}")
            st.stop()
else:
    c1, c2, c3 = st.columns(3)
    with c1:
        h0 = st.number_input("Start (ft)", value=0.0, step=500.0, key=f"v_b_h0_{aid}")
    with c2:
        h1 = st.number_input("End (ft)", value=12000.0, step=500.0, key=f"v_b_h1_{aid}")
    with c3:
        step = st.number_input("Step (ft)", value=2000.0, min_value=100.0, step=500.0, key=f"v_b_hstep_{aid}")
    if h1 < h0:
        st.error("End must be ≥ start.")
        st.stop()
    alts = []
    x = h0
    while x <= h1 + 1e-6:
        alts.append(x)
        x += step

if not alts:
    st.warning("Add at least one density altitude.")
    st.stop()

df = part_b_table(bdp, w, alts)
st.subheader("Results")
st.dataframe(
    df,
    width="stretch",
    column_config={
        "density_altitude_ft": st.column_config.NumberColumn("density_altitude_ft", help=tip("density_altitude_ft"), format="%.1f"),
        "VM_kcas": st.column_config.NumberColumn("VM_kcas", help=tip("VM_kcas"), format="%.2f"),
        "Vm_kcas": st.column_config.NumberColumn("Vm_kcas", help=tip("Vm_kcas"), format="%.2f"),
        "Vx_kcas": st.column_config.NumberColumn("Vx_kcas", help=tip("Vx_kcas"), format="%.2f"),
        "AOCmax_deg": st.column_config.NumberColumn("AOCmax_deg", help=tip("AOCmax_deg"), format="%.3f"),
        "Vy_kcas": st.column_config.NumberColumn("Vy_kcas", help=tip("Vy_kcas"), format="%.2f"),
        "ROCmax_fpm": st.column_config.NumberColumn("ROCmax_fpm", help=tip("ROCmax_fpm"), format="%.2f"),
        "Vbg_kcas": st.column_config.NumberColumn("Vbg_kcas", help=tip("Vbg_kcas"), format="%.2f"),
        "BGA_deg": st.column_config.NumberColumn("BGA_deg", help=tip("BGA_deg"), format="%.3f"),
        "Vmd_kcas": st.column_config.NumberColumn("Vmd_kcas", help=tip("Vmd_kcas"), format="%.2f"),
        "ROSmin_fpm": st.column_config.NumberColumn("ROSmin_fpm", help=tip("ROSmin_fpm"), format="%.2f"),
    },
)

chart_df = df.set_index("density_altitude_ft")[
    ["VM_kcas", "Vy_kcas", "Vbg_kcas", "ROCmax_fpm"]
].rename(
    columns={
        "VM_kcas": "VM_kcas - minimum-power speed (KCAS)",
        "Vy_kcas": "Vy_kcas - best rate-of-climb speed (KCAS)",
        "Vbg_kcas": "Vbg_kcas - best glide speed (KCAS)",
        "ROCmax_fpm": "ROCmax_fpm - max climb rate (ft/min)",
    }
)
st.subheader("Charts")
st.line_chart(chart_df, height=320)
