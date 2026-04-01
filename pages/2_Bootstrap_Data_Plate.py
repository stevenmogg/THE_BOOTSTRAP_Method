"""Nine BDP scalars + save to SQLite."""

from __future__ import annotations

import json

import streamlit as st

from bootstrap_method.lowry_bdp_identification import LowryGeometryAndPower, try_identify_from_flight_test_json
from bootstrap_method.persistence import (
    get_aircraft_flight_test_dict,
    get_aircraft_row,
    get_bootstrap_data_plate,
    get_lowry_identification_constants,
    update_aircraft_bdp,
    update_aircraft_flight_test_json,
)
from streamlit_app.glossary import tip
from streamlit_app.session import get_db_connection, init_session_state, render_aircraft_sidebar

st.set_page_config(page_title="Bootstrap Data Plate", layout="wide")

init_session_state()
render_aircraft_sidebar()

st.header("Bootstrap Data Plate")
st.caption(
    "Values below load from the database for the active aircraft. **Save BDP** writes them back — "
    "**V-speeds** and **Performance** use only saved data, not unsaved edits."
)

if st.session_state.aircraft_id is None:
    st.warning("Choose an aircraft in the sidebar or create one on **Aircraft**.")
    st.stop()

try:
    conn = get_db_connection()
except Exception as e:
    st.error(str(e))
    st.stop()

row = get_aircraft_row(conn, st.session_state.aircraft_id)
if not row:
    st.error("Aircraft not found.")
    st.stop()

st.caption(f"Editing: **{row['name']}** ({row.get('tail_number') or '—'})")

# Widget keys must include aircraft_id: Streamlit ignores `value=` when a key already exists,
# so switching active aircraft would otherwise keep the previous aircraft's field values.
_aid = st.session_state.aircraft_id


def num(label: str, field: str, value: float | None, help_key: str):
    return st.number_input(
        label,
        value=float(value) if value is not None else 0.0,
        format="%.6g",
        key=f"bdp_{_aid}_{field}",
        help=tip(help_key),
    )

c1, c2 = st.columns(2)
with c1:
    s = num("Wing area S (ft²)", "s", row["wing_area_s_ft2"], "S")
    b = num("Wing span B (ft)", "b", row["wing_span_b_ft"], "B")
    p0 = num("Rated power P₀ (hp)", "p0", row["rated_power_p0_hp"], "P0")
    n0 = num("Rated engine speed N₀ (RPM)", "n0", row["rated_speed_n0_rpm"], "N0")
    d = num("Propeller diameter d (ft)", "d", row["prop_diameter_d_ft"], "d")
with c2:
    cd0 = num("Parasite drag coefficient CD₀", "cd0", row["parasite_cd0"], "CD0")
    e = num("Oswald efficiency e", "e", row["efficiency_e"], "e")
    m = num("Prop polar slope m", "m", row["prop_polar_slope_m"], "m")
    bpol = num("Prop polar intercept b", "bpol", row["prop_polar_intercept_b"], "b")

if s > 0 and b > 0:
    st.metric("Aspect ratio (derived)", f"{b**2 / s:.4f}")
    st.caption(f"AR help: {tip('AR')}")

if st.button("Save BDP"):
    update_aircraft_bdp(
        conn,
        st.session_state.aircraft_id,
        wing_area_s_ft2=s,
        wing_span_b_ft=b,
        rated_power_p0_hp=p0,
        rated_speed_n0_rpm=n0,
        prop_diameter_d_ft=d,
        parasite_cd0=cd0,
        efficiency_e=e,
        prop_polar_slope_m=m,
        prop_polar_intercept_b=bpol,
    )
    st.success("Saved.")
    st.rerun()

plate = get_bootstrap_data_plate(conn, st.session_state.aircraft_id)
if plate:
    st.success("BDP is complete — V-speeds and Performance pages can run.")
else:
    st.info("Fill all fields to enable performance calculations.")

st.subheader("Identify CD₀, e, m, b from sawtooth")
ft = get_aircraft_flight_test_dict(conn, st.session_state.aircraft_id)
if not ft:
    st.caption(
        "No stored sawtooth climb/glide block yet. Import a companion workbook on **Aircraft**, "
        "or paste JSON below (keys `climb` / `glide` with weight, PA top/bottom, OAT °F, KCAS, delta_t_s; "
        "optional `tapeline_delta_h_override_ft` per segment matches bootstp1 P17/P25 when ≠ |ΔPA|)."
    )
    raw_json = st.text_area(
        "Flight-test JSON (optional)", value="", height=120, key=f"ft_json_paste_{_aid}"
    )
    if st.button("Store flight-test JSON"):
        try:
            parsed = json.loads(raw_json) if raw_json.strip() else None
            if not parsed:
                st.error("Empty JSON.")
            else:
                update_aircraft_flight_test_json(conn, st.session_state.aircraft_id, json.dumps(parsed))
                st.success("Stored.")
                st.rerun()
        except json.JSONDecodeError as e:
            st.error(f"Invalid JSON: {e}")
else:
    with st.expander("Stored sawtooth inputs (climb + glide)", expanded=False):
        st.json(ft)

geom_ok = all(
    row.get(k) is not None and float(row[k]) > 0
    for k in (
        "wing_area_s_ft2",
        "wing_span_b_ft",
        "rated_power_p0_hp",
        "rated_speed_n0_rpm",
        "prop_diameter_d_ft",
    )
)
if ft and geom_ok:
    gp = LowryGeometryAndPower(
        wing_area_s_ft2=float(row["wing_area_s_ft2"]),
        wing_span_b_ft=float(row["wing_span_b_ft"]),
        rated_power_hp=float(row["rated_power_p0_hp"]),
        rated_engine_speed_rpm=float(row["rated_speed_n0_rpm"]),
        prop_diameter_d_ft=float(row["prop_diameter_d_ft"]),
    )
    const = get_lowry_identification_constants(conn)
    identified = try_identify_from_flight_test_json(ft, gp, const)
    if identified is None:
        st.warning(
            "Could not identify (need complete climb and glide segments, positive times and altitude change, "
            "and glide data must give (V·Δt/Δh)² > 1 for Oswald e)."
        )
    else:
        cd0_i, e_i, m_i, b_i = identified
        ic1, ic2, ic3, ic4 = st.columns(4)
        ic1.metric("CD₀ (computed)", f"{cd0_i:.6f}")
        ic2.metric("e (computed)", f"{e_i:.6f}")
        ic3.metric("m (computed)", f"{m_i:.6f}")
        ic4.metric("b (computed)", f"{b_i:.6f}")
        if st.button("Apply computed values to this aircraft", type="primary"):
            update_aircraft_bdp(
                conn,
                st.session_state.aircraft_id,
                parasite_cd0=cd0_i,
                efficiency_e=e_i,
                prop_polar_slope_m=m_i,
                prop_polar_intercept_b=b_i,
            )
            st.success("Applied CD₀, e, m, b.")
            st.rerun()
elif ft and not geom_ok:
    st.info("Enter wing area, span, power, RPM, and prop diameter above before identifying.")
