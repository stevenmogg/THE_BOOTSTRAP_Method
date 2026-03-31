"""Bootstrap Method — home. Run: streamlit run app.py"""

from __future__ import annotations

import streamlit as st

from streamlit_app.session import init_session_state, render_aircraft_sidebar

st.set_page_config(
    page_title="Bootstrap Method",
    page_icon="✈️",
    layout="wide",
)

init_session_state()
render_aircraft_sidebar()

st.title("Bootstrap Method")
st.markdown(
    """
Fixed-pitch **Bootstrap** performance (Lowry / `bootstp1` logic). Use the sidebar to choose the **active aircraft**, then:

1. **Aircraft** — create and manage profiles  
2. **Bootstrap Data Plate** — enter the nine BDP parameters  
3. **KIAS calibration** — per-aircraft ASI correction table  
4. **V-speeds** — Part B table vs density altitude (weight on that page)  
5. **Performance vs speed** — Part C thrust, drag, climb, glide (weight and altitude on that page)  
6. **Settings** — SQLite path and Lowry constants (ρ₀, KCAS→TAS factor, engine drop-off **C**)  
"""
)

st.divider()
st.caption("Operating weight and density altitude are set on the V-speeds and Performance pages, not globally.")
