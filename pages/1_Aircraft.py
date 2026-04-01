"""Fleet: create, edit, delete, set active aircraft."""

from __future__ import annotations

import json

import streamlit as st

from bootstrap_method.companion_import import (
    CompanionImportResult,
    flight_test_inputs_from_companion,
    parse_companion_workbook,
)
from bootstrap_method.lowry_bdp_identification import LowryGeometryAndPower, try_identify_from_flight_test_json
from bootstrap_method.persistence import (
    aircraft_label,
    create_aircraft,
    delete_aircraft,
    get_aircraft_flight_test_dict,
    get_aircraft_row,
    get_lowry_identification_constants,
    list_aircraft,
    replace_kias_calibration,
    update_aircraft_bdp,
    update_aircraft_flight_test_json,
    update_aircraft_meta,
)
from streamlit_app.session import (
    get_db_connection,
    init_session_state,
    invalidate_sidebar_aircraft_select,
    request_active_aircraft,
    render_aircraft_sidebar,
)

st.set_page_config(page_title="Aircraft", layout="wide")

init_session_state()
render_aircraft_sidebar()

st.header("Aircraft")

try:
    conn = get_db_connection()
except Exception as e:
    st.error(f"Could not open database: {e}")
    st.stop()


def recalculate_identified_bdp(aid: int) -> bool:
    """Recompute CD0/e/m/b from stored flight-test JSON and save to DB."""
    full = get_aircraft_row(conn, aid)
    if not full:
        st.error("Aircraft not found.")
        return False
    ft = get_aircraft_flight_test_dict(conn, aid)
    if not ft:
        st.warning("No stored sawtooth flight-test JSON for this aircraft.")
        return False

    geom_keys = (
        "wing_area_s_ft2",
        "wing_span_b_ft",
        "rated_power_p0_hp",
        "rated_speed_n0_rpm",
        "prop_diameter_d_ft",
    )
    if not all(full.get(k) is not None for k in geom_keys):
        st.warning("Need wing area/span, power, RPM, and prop diameter before recalculation.")
        return False

    gp = LowryGeometryAndPower(
        wing_area_s_ft2=float(full["wing_area_s_ft2"]),
        wing_span_b_ft=float(full["wing_span_b_ft"]),
        rated_power_hp=float(full["rated_power_p0_hp"]),
        rated_engine_speed_rpm=float(full["rated_speed_n0_rpm"]),
        prop_diameter_d_ft=float(full["prop_diameter_d_ft"]),
    )
    ids = try_identify_from_flight_test_json(ft, gp, get_lowry_identification_constants(conn))
    if not ids:
        st.warning("Could not identify CD0/e/m/b from the stored climb/glide data.")
        return False

    cd0_n, e_n, m_n, b_n = ids
    update_aircraft_bdp(
        conn,
        aid,
        parasite_cd0=cd0_n,
        efficiency_e=e_n,
        prop_polar_slope_m=m_n,
        prop_polar_intercept_b=b_n,
    )
    return True


def apply_companion_to_aircraft(aid: int, pv: CompanionImportResult, notes: str | None) -> None:
    """Write imported BDP, KIAS, and sawtooth data into an existing aircraft row."""
    kw: dict = {}
    if pv.wing_area_s_ft2 is not None:
        kw["wing_area_s_ft2"] = pv.wing_area_s_ft2
    if pv.wing_span_b_ft is not None:
        kw["wing_span_b_ft"] = pv.wing_span_b_ft
    if pv.rated_power_p0_hp is not None:
        kw["rated_power_p0_hp"] = pv.rated_power_p0_hp
    if pv.rated_speed_n0_rpm is not None:
        kw["rated_speed_n0_rpm"] = pv.rated_speed_n0_rpm
    if pv.prop_diameter_d_in is not None:
        kw["prop_diameter_d_ft"] = pv.prop_diameter_d_in / 12.0
    if pv.parasite_cd0 is not None:
        kw["parasite_cd0"] = pv.parasite_cd0
    if pv.efficiency_e is not None:
        kw["efficiency_e"] = pv.efficiency_e
    if pv.prop_polar_slope_m is not None:
        kw["prop_polar_slope_m"] = pv.prop_polar_slope_m
    if pv.prop_polar_intercept_b is not None:
        kw["prop_polar_intercept_b"] = pv.prop_polar_intercept_b
    if kw:
        update_aircraft_bdp(conn, aid, **kw)

    # Always replace KIAS calibration on import so it stays coupled to the workbook.
    replace_kias_calibration(conn, aid, pv.kias_pairs)
    if notes is not None:
        update_aircraft_meta(conn, aid, notes=notes)

    ft = flight_test_inputs_from_companion(pv)
    if ft:
        update_aircraft_flight_test_json(conn, aid, json.dumps(ft))

    # If workbook didn't provide CD0/e/m/b but sawtooth is present, compute and save now.
    if ft and (
        pv.parasite_cd0 is None
        or pv.efficiency_e is None
        or pv.prop_polar_slope_m is None
        or pv.prop_polar_intercept_b is None
    ):
        recalculate_identified_bdp(aid)

rows = list_aircraft(conn)

if rows:
    st.subheader("Fleet")
    for r in rows:
        with st.expander(f"{r['name']} ({r['tail_number'] or '—'})", expanded=False):
            full = get_aircraft_row(conn, r["id"])
            assert full is not None
            c1, c2 = st.columns(2)
            with c1:
                new_name = st.text_input("Name", value=full["name"], key=f"n_{r['id']}")
                new_tail = st.text_input("Tail number", value=full["tail_number"] or "", key=f"t_{r['id']}")
            with c2:
                new_notes = st.text_area("Notes", value=full["notes"] or "", key=f"notes_{r['id']}", height=100)
            b1, b2, b3, b4 = st.columns(4)
            with b1:
                if st.button("Save", key=f"save_{r['id']}"):
                    update_aircraft_meta(
                        conn,
                        r["id"],
                        name=new_name,
                        tail_number=new_tail or None,
                        notes=new_notes or None,
                    )
                    st.success("Saved.")
                    st.rerun()
            with b2:
                if st.button("Set active", key=f"act_{r['id']}"):
                    request_active_aircraft(r["id"])
                    invalidate_sidebar_aircraft_select()
                    st.success("Active aircraft updated.")
                    st.rerun()
            with b3:
                if st.button("Recalculate CD0/e/m/b", key=f"recalc_{r['id']}"):
                    if recalculate_identified_bdp(r["id"]):
                        st.success("Recalculated and saved CD0/e/m/b from stored sawtooth data.")
                        st.rerun()
            with b4:
                if st.button("Delete", key=f"del_{r['id']}", type="primary"):
                    delete_aircraft(conn, r["id"])
                    if st.session_state.aircraft_id == r["id"]:
                        request_active_aircraft(None)
                        invalidate_sidebar_aircraft_select()
                    st.rerun()
else:
    st.info("No aircraft yet — create one below.")

st.subheader("Import from companion workbook")
st.caption(
    "Companion layout (regenerate with `tools/build_*_companion.py` → `*_TEMPLATE.xlsx` by default so your edited workbook is not overwritten; use `--out` to choose another path): "
    "required sheets **KIAS_calibration** (40–180 kt / 10 kt: KIAS col A, KCAS col B, Delta col C), **Sawtooth_runs** (grid A3:O103: "
    "Type, KIAS, KCAS_from_calib, override, KCAS_eff, Δt, KCAS×Δt, weights/PA/OAT, ClimbProd/GlideProd, Notes), "
    "and **Part_A_summary** (user guide, climb/glide rows, POH easy-five, plus **parasite_cd0** / **efficiency_e** / **prop_polar_slope_m** / **prop_polar_intercept_b**). "
    "Optional **Instructions** for **Aircraft:** / **Tail:** lines. "
    "Imports POH easy-five, KIAS pairs, and sawtooth Vx/Vbg (from table columns when Excel has calculated them, "
    "otherwise from the same min/max product logic as the sheet). "
    "**CD₀, e, m, b** can be filled from the spreadsheet or computed on the **Bootstrap Data Plate** page from these rows."
)
up = st.file_uploader("Companion Excel file", type=["xlsx"], key="companion_upload")
c_imp1, c_imp2, c_imp3 = st.columns(3)
with c_imp1:
    preview_clicked = st.button("Preview import", disabled=up is None)
with c_imp2:
    if st.button("Clear import preview") and "companion_import_preview" in st.session_state:
        del st.session_state["companion_import_preview"]
        st.session_state.pop("_companion_upload_name", None)
        st.rerun()
with c_imp3:
    pass

if preview_clicked and up is not None:
    try:
        raw = up.getvalue()
        parsed = parse_companion_workbook(raw)
        st.session_state["companion_import_preview"] = parsed.to_session_dict()
        st.session_state["_companion_upload_name"] = up.name
        st.success(f"Parsed **{up.name}** — review below and create aircraft.")
        st.rerun()
    except Exception as e:
        st.error(f"Could not read workbook: {e}")

if "companion_import_preview" in st.session_state:
    pv = CompanionImportResult.from_session_dict(st.session_state["companion_import_preview"])
    fn = st.session_state.get("_companion_upload_name", "workbook")
    with st.expander(f"Import preview — {fn}", expanded=True):
        for msg in pv.import_errors:
            st.warning(msg)
        with st.form("create_from_companion"):
            in_name = st.text_input("Aircraft name", value=pv.aircraft_name, key="imp_name")
            in_tail = st.text_input("Tail number", value=pv.tail_number or "", key="imp_tail")
            in_notes = st.text_area(
                "Notes",
                value=pv.suggested_notes(),
                height=160,
                key="imp_notes",
            )
            st.markdown("**POH / easy five (stored in database)**")
            ic1, ic2, ic3 = st.columns(3)
            with ic1:
                st.write(f"S = {pv.wing_area_s_ft2} ft²")
                st.write(f"b = {pv.wing_span_b_ft} ft")
            with ic2:
                st.write(f"P₀ = {pv.rated_power_p0_hp} hp")
                st.write(f"N₀ = {pv.rated_speed_n0_rpm} RPM")
            with ic3:
                if pv.prop_diameter_d_in is not None:
                    st.write(
                        f"Prop = {pv.prop_diameter_d_in} in ({pv.prop_diameter_d_in / 12.0:.4f} ft)"
                    )
                else:
                    st.write("Prop = —")
            st.markdown("**CD₀, e, m, b (from Part_A_summary if present)**")
            st.write(
                f"CD₀ = {pv.parasite_cd0} | e = {pv.efficiency_e} | m = {pv.prop_polar_slope_m} | b = {pv.prop_polar_intercept_b}"
            )
            st.markdown("**Sawtooth summary (in notes text above)**")
            sc1, sc2 = st.columns(2)
            with sc1:
                st.caption(
                    f"Climb: Vx ≈ {pv.vx_kcas} KCAS, Δt = {pv.dtx_s} s, W = {pv.climb_weight_lb} lb"
                )
            with sc2:
                st.caption(
                    f"Glide: Vbg ≈ {pv.vbg_kcas} KCAS, Δt = {pv.dtbg_s} s, W = {pv.glide_weight_lb} lb"
                )
            st.caption(f"**KIAS calibration:** {len(pv.kias_pairs)} points")
            c_imp_a, c_imp_b = st.columns(2)
            with c_imp_a:
                submitted_imp = st.form_submit_button("Create aircraft from import", type="primary")
            with c_imp_b:
                apply_to_active = st.form_submit_button("Apply import to active aircraft")

            if submitted_imp:
                if not in_name.strip():
                    st.error("Name is required.")
                else:
                    aid = create_aircraft(conn, in_name.strip(), in_tail.strip() or None)
                    apply_companion_to_aircraft(aid, pv, in_notes.strip() or None)

                    request_active_aircraft(aid)
                    invalidate_sidebar_aircraft_select()
                    del st.session_state["companion_import_preview"]
                    st.session_state.pop("_companion_upload_name", None)
                    st.success(
                        f"Created **{aircraft_label(get_aircraft_row(conn, aid))}** — review Data Plate for any missing BDP fields."
                    )
                    st.rerun()
            elif apply_to_active:
                aid = st.session_state.aircraft_id
                if aid is None:
                    st.error("No active aircraft selected in the sidebar.")
                else:
                    apply_companion_to_aircraft(aid, pv, in_notes.strip() or None)
                    st.success(
                        f"Applied import to active aircraft **{aircraft_label(get_aircraft_row(conn, aid))}** (including KIAS calibration)."
                    )
                    st.rerun()

st.subheader("New aircraft")
with st.form("new_air"):
    name = st.text_input("Name *", placeholder="e.g. Cessna 172")
    tail = st.text_input("Tail number", placeholder="N12345")
    submitted = st.form_submit_button("Create")
    if submitted:
        if not name or not name.strip():
            st.error("Name is required.")
        else:
            aid = create_aircraft(conn, name, tail or None)
            request_active_aircraft(aid)
            invalidate_sidebar_aircraft_select()
            st.success(f"Created {aircraft_label(get_aircraft_row(conn, aid))}.")
            st.rerun()
