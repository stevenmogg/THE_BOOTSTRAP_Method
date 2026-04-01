"""Per-aircraft KIAS → KCAS table (child rows in SQLite)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bootstrap_method.kias import kias_to_kcas
from bootstrap_method.persistence import get_kias_pairs, replace_kias_calibration
from streamlit_app.glossary import tip
from streamlit_app.session import default_sqlite_path_str, get_db_connection, init_session_state, render_aircraft_sidebar

st.set_page_config(page_title="KIAS calibration", layout="wide")

init_session_state()
render_aircraft_sidebar()

st.header("KIAS calibration")

if st.session_state.aircraft_id is None:
    st.warning("Choose an aircraft in the sidebar.")
    st.stop()

try:
    conn = get_db_connection()
except Exception as e:
    st.error(str(e))
    st.stop()

st.caption(
    f"Database: `{st.session_state.get('sqlite_path', default_sqlite_path_str())}` — change path on **Settings**."
)

aid = st.session_state.aircraft_id
pairs = get_kias_pairs(conn, aid)
df = pd.DataFrame(pairs, columns=["KIAS", "KCAS"]) if pairs else pd.DataFrame({"KIAS": [], "KCAS": []})

st.markdown("Edit knots below (sorted **KIAS** required for interpolation). Use **Add row** in the editor or append rows.")
edited = st.data_editor(
    df,
    num_rows="dynamic",
    width="stretch",
    column_config={
        "KIAS": st.column_config.NumberColumn("KIAS", help=tip("KIAS"), format="%.2f"),
        "KCAS": st.column_config.NumberColumn("KCAS", help=tip("KCAS"), format="%.2f"),
    },
    key=f"kias_editor_{aid}",
)

c1, c2 = st.columns(2)
with c1:
    if st.button("Save calibration"):
        rows = []
        for _, r in edited.dropna(how="all").iterrows():
            try:
                ki = float(r["KIAS"])
                kc = float(r["KCAS"])
            except (TypeError, ValueError):
                st.error("All rows need numeric KIAS and KCAS.")
                break
            rows.append((ki, kc))
        else:
            kias_list = [x[0] for x in rows]
            if len(kias_list) != len(set(kias_list)):
                st.error("Duplicate KIAS values are not allowed.")
            elif rows != sorted(rows, key=lambda t: t[0]):
                st.error("Save requires rows sorted by increasing KIAS (reorder the table).")
            elif not rows:
                replace_kias_calibration(conn, aid, [])
                st.success("Cleared calibration.")
                st.rerun()
            else:
                replace_kias_calibration(conn, aid, rows)
                st.success("Saved.")
                st.rerun()

with c2:
    test_kias = st.number_input("Test KIAS", value=60.0, step=1.0, help=tip("KIAS"), key=f"kias_test_{aid}")
    if st.button("Preview KCAS"):
        try:
            pr = []
            for _, r in edited.dropna(how="all").iterrows():
                pr.append((float(r["KIAS"]), float(r["KCAS"])))
            pr.sort(key=lambda t: t[0])
            kc = kias_to_kcas(test_kias, pr)
            st.info(f"KCAS ≈ **{kc:.2f}**")
        except Exception as ex:
            st.warning(str(ex))
