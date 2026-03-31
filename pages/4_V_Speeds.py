"""Part B: V-speeds vs density altitude (gross weight on this page)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bootstrap_method.persistence import get_bootstrap_data_plate
from bootstrap_method.tables import part_b_table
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

bdp = get_bootstrap_data_plate(conn, st.session_state.aircraft_id)
if bdp is None:
    st.error("Complete the **Bootstrap Data Plate** first.")
    st.stop()

st.caption("Set **gross weight** and **density altitude** samples here (not global).")

w = st.number_input("Gross weight (lbf)", min_value=100.0, max_value=20000.0, value=2250.0, step=50.0)

st.subheader("Density altitude samples (ft)")
mode = st.radio("Input style", ("List", "Range"), horizontal=True)
if mode == "List":
    txt = st.text_area(
        "One altitude per line (ft)",
        value="0\n2000\n4000\n6000\n8000\n10000",
        height=120,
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
        h0 = st.number_input("Start (ft)", value=0.0, step=500.0)
    with c2:
        h1 = st.number_input("End (ft)", value=12000.0, step=500.0)
    with c3:
        step = st.number_input("Step (ft)", value=2000.0, min_value=100.0, step=500.0)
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
    df.style.format(
        {
            "density_altitude_ft": "{:.1f}",
            "VM_kcas": "{:.2f}",
            "Vm_kcas": "{:.2f}",
            "Vx_kcas": "{:.2f}",
            "AOCmax_deg": "{:.3f}",
            "Vy_kcas": "{:.2f}",
            "ROCmax_fpm": "{:.2f}",
            "Vbg_kcas": "{:.2f}",
            "BGA_deg": "{:.3f}",
            "Vmd_kcas": "{:.2f}",
            "ROSmin_fpm": "{:.2f}",
        }
    ),
    width="stretch",
)

chart_df = df.set_index("density_altitude_ft")[
    ["VM_kcas", "Vy_kcas", "Vbg_kcas", "ROCmax_fpm"]
]
st.subheader("Charts")
st.line_chart(chart_df, height=320)
