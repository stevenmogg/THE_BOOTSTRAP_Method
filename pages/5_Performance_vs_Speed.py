"""Part C: thrust, drag, climb, glide vs KCAS (weight & altitude on this page)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bootstrap_method.models import OperatingPoint
from bootstrap_method.persistence import get_bootstrap_data_plate
from bootstrap_method.tables import performance_vs_speed
from streamlit_app.session import get_db_connection, init_session_state, render_aircraft_sidebar

st.set_page_config(page_title="Performance vs speed", layout="wide")

init_session_state()
render_aircraft_sidebar()

st.header("Performance vs speed (Part C)")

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

c1, c2 = st.columns(2)
with c1:
    w = st.number_input("Gross weight (lbf)", min_value=100.0, max_value=20000.0, value=2250.0, step=50.0)
with c2:
    h_d = st.number_input("Density altitude (ft)", min_value=-2000.0, max_value=60000.0, value=4220.0, step=100.0)

st.subheader("KCAS sweep")
c3, c4, c5 = st.columns(3)
with c3:
    k0 = st.number_input("KCAS min", value=50.0, step=1.0)
with c4:
    k1 = st.number_input("KCAS max", value=120.0, step=1.0)
with c5:
    kstep = st.number_input("KCAS step", value=3.0, min_value=0.5, step=1.0)

if k1 < k0:
    st.error("KCAS max must be ≥ min.")
    st.stop()

grid = []
x = k0
while x <= k1 + 1e-6:
    grid.append(round(x, 4))
    x += kstep

op = OperatingPoint(gross_weight_lbf=w, density_altitude_ft=h_d)
df = performance_vs_speed(bdp, op, grid)

st.subheader("Table")
st.dataframe(
    df.style.format(
        {
            "KCAS": "{:.1f}",
            "thrust_lbf": "{:.2f}",
            "drag_lbf": "{:.2f}",
            "ROC_fpm": "{:.2f}",
            "AOC_deg": "{:.3f}",
            "ROS_fpm": "{:.2f}",
            "AOS_deg": "{:.3f}",
        }
    ),
    width="stretch",
)

st.subheader("Charts")
c6, c7 = st.columns(2)
with c6:
    st.markdown("**Thrust & drag (lbf)**")
    st.line_chart(df.set_index("KCAS")[["thrust_lbf", "drag_lbf"]], height=260)
with c7:
    st.markdown("**ROC & ROS (ft/min)**")
    st.line_chart(df.set_index("KCAS")[["ROC_fpm", "ROS_fpm"]], height=260)
