"""Global session state and DB connection (Streamlit reruns)."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from bootstrap_method.persistence import connect

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / "data" / "bootstrap.db"


def default_sqlite_path_str() -> str:
    return str(DEFAULT_DB_PATH)


def init_session_state() -> None:
    if "sqlite_path" not in st.session_state:
        st.session_state.sqlite_path = default_sqlite_path_str()
    if "aircraft_id" not in st.session_state:
        st.session_state.aircraft_id = None
    if "db_revision" not in st.session_state:
        st.session_state.db_revision = 0


def invalidate_db_connection() -> None:
    conn = st.session_state.pop("_sqlite_conn", None)
    st.session_state.pop("_db_path", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def get_db_connection():
    """Open (or reopen) SQLite connection for current `sqlite_path`."""
    path = st.session_state.sqlite_path
    if st.session_state.get("_db_path") != path or "_sqlite_conn" not in st.session_state:
        invalidate_db_connection()
        st.session_state._sqlite_conn = connect(path)
        st.session_state._db_path = path
    return st.session_state._sqlite_conn


def on_sqlite_path_changed(new_path: str) -> None:
    st.session_state.sqlite_path = new_path.strip() or default_sqlite_path_str()
    invalidate_db_connection()
    st.session_state.aircraft_id = None
    st.session_state.db_revision = st.session_state.get("db_revision", 0) + 1


def render_aircraft_sidebar() -> None:
    """Minimal sidebar: active aircraft label + selector."""
    st.sidebar.markdown("### Aircraft")
    try:
        conn = get_db_connection()
    except Exception as e:
        st.sidebar.error(f"Database error: {e}")
        return

    from bootstrap_method.persistence import aircraft_label, get_aircraft_row, list_aircraft

    rows = list_aircraft(conn)
    if not rows:
        st.sidebar.info("No aircraft yet — add one on **Aircraft**.")
        st.session_state.aircraft_id = None
        st.sidebar.caption("**Active:** —")
        return

    options = {r["id"]: f"{r['name']} ({r['tail_number'] or '—'})" for r in rows}
    ids = list(options.keys())
    current = st.session_state.aircraft_id
    if current not in options:
        current = ids[0]
        st.session_state.aircraft_id = current

    idx = ids.index(current)
    chosen = st.sidebar.selectbox(
        "Active aircraft",
        ids,
        index=idx,
        format_func=lambda i: options[i],
        key="sidebar_aircraft_select",
    )
    st.session_state.aircraft_id = chosen

    full = get_aircraft_row(conn, chosen)
    st.sidebar.caption(f"**Selected:** {aircraft_label(full)}")
