"""Part C: thrust, drag, climb, glide vs KCAS (weight & altitude on this page)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bootstrap_method.models import OperatingPoint
from bootstrap_method.persistence import (
    get_aircraft_perf_kcas_sweep,
    get_aircraft_row,
    get_bootstrap_data_plate,
    missing_bdp_scalar_columns,
    update_aircraft_perf_kcas_sweep,
)
from bootstrap_method.tables import performance_vs_speed
from streamlit_app.glossary import tip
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

aid = st.session_state.aircraft_id
bdp = get_bootstrap_data_plate(conn, aid)
if bdp is None:
    row = get_aircraft_row(conn, aid)
    missing = missing_bdp_scalar_columns(row)
    st.error(
        "**Bootstrap Data Plate** is incomplete in the database for this aircraft. "
        "This page reads saved rows only — use **Bootstrap Data Plate** and click **Save BDP**."
    )
    if missing:
        st.caption(f"Missing or empty in DB: `{', '.join(missing)}`")
    st.stop()


k0_default, k1_default, kstep_default = get_aircraft_perf_kcas_sweep(conn, aid)
key_k0 = f"perf_k0_{aid}"
key_k1 = f"perf_k1_{aid}"
key_ks = f"perf_kstep_{aid}"


def _save_kcas_sweep() -> None:
    k0v = float(st.session_state.get(key_k0, k0_default))
    k1v = float(st.session_state.get(key_k1, k1_default))
    ksv = float(st.session_state.get(key_ks, kstep_default))
    if k1v < k0v or ksv <= 0:
        return
    update_aircraft_perf_kcas_sweep(
        conn,
        aid,
        kcas_min=k0v,
        kcas_max=k1v,
        kcas_step=ksv,
    )


c1, c2 = st.columns(2)
with c1:
    w = st.number_input(
        "Gross weight (lbf)",
        min_value=100.0,
        max_value=20000.0,
        value=2250.0,
        step=50.0,
        help="Aircraft weight used for this KCAS sweep.",
        key=f"perf_w_{aid}",
    )
with c2:
    h_d = st.number_input(
        "Density altitude (ft)",
        min_value=-2000.0,
        max_value=60000.0,
        value=4220.0,
        step=100.0,
        help=tip("density_altitude_ft"),
        key=f"perf_h_{aid}",
    )

st.subheader("KCAS sweep")
c3, c4, c5 = st.columns(3)
with c3:
    k0 = st.number_input(
        "KCAS min",
        value=k0_default,
        step=1.0,
        help=tip("KCAS"),
        key=key_k0,
        on_change=_save_kcas_sweep,
    )
with c4:
    k1 = st.number_input(
        "KCAS max",
        value=k1_default,
        step=1.0,
        help=tip("KCAS"),
        key=key_k1,
        on_change=_save_kcas_sweep,
    )
with c5:
    kstep = st.number_input(
        "KCAS step",
        value=kstep_default,
        min_value=0.5,
        step=1.0,
        help=tip("KCAS"),
        key=key_ks,
        on_change=_save_kcas_sweep,
    )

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
    df,
    width="stretch",
    column_config={
        "KCAS": st.column_config.NumberColumn("KCAS", help=tip("KCAS"), format="%.1f"),
        "thrust_lbf": st.column_config.NumberColumn("thrust_lbf", help=tip("thrust_lbf"), format="%.2f"),
        "drag_lbf": st.column_config.NumberColumn("drag_lbf", help=tip("drag_lbf"), format="%.2f"),
        "ROC_fpm": st.column_config.NumberColumn("ROC_fpm", help=tip("ROC_fpm"), format="%.2f"),
        "AOC_deg": st.column_config.NumberColumn("AOC_deg", help=tip("AOC_deg"), format="%.3f"),
        "ROS_fpm": st.column_config.NumberColumn("ROS_fpm", help=tip("ROS_fpm"), format="%.2f"),
        "AOS_deg": st.column_config.NumberColumn("AOS_deg", help=tip("AOS_deg"), format="%.3f"),
    },
)

st.subheader("Charts")
c6, c7 = st.columns(2)
with c6:
    st.markdown("**Thrust & drag (lbf)**")
    st.line_chart(
        df.set_index("KCAS")[["thrust_lbf", "drag_lbf"]].rename(
            columns={
                "thrust_lbf": "thrust_lbf - propeller thrust",
                "drag_lbf": "drag_lbf - aerodynamic drag",
            }
        ),
        height=260,
    )
with c7:
    st.markdown("**ROC & ROS (ft/min)**")
    st.line_chart(
        df.set_index("KCAS")[["ROC_fpm", "ROS_fpm"]].rename(
            columns={
                "ROC_fpm": "ROC_fpm - climb rate",
                "ROS_fpm": "ROS_fpm - sink rate",
            }
        ),
        height=260,
    )
