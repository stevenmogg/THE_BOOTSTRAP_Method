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
    if "_pending_aircraft_id" not in st.session_state:
        st.session_state._pending_aircraft_id = None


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


def invalidate_sidebar_aircraft_select() -> None:
    """Back-compat cleanup for old sidebar key."""
    st.session_state.pop("sidebar_aircraft_select", None)


def _normalize_aircraft_id(value) -> int | None:
    """Coerce session/widget values to int so membership checks match SQLite row ids."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def request_active_aircraft(aircraft_id: int | None) -> None:
    """Queue an active-aircraft change for the next rerun before sidebar widgets render."""
    st.session_state._pending_aircraft_id = _normalize_aircraft_id(aircraft_id)


def on_sqlite_path_changed(new_path: str) -> None:
    st.session_state.sqlite_path = new_path.strip() or default_sqlite_path_str()
    invalidate_db_connection()
    request_active_aircraft(None)
    invalidate_sidebar_aircraft_select()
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
        invalidate_sidebar_aircraft_select()
        st.sidebar.caption("**Active:** —")
        return

    # Preserve list_aircraft order (name, id); coerce ids to int for consistent dict keys / SQL.
    ids = [int(r["id"]) for r in rows]
    ids_set = set(ids)
    options = {int(r["id"]): f"{r['name']} ({r['tail_number'] or '—'})" for r in rows}

    current = _normalize_aircraft_id(st.session_state.aircraft_id)
    pending = _normalize_aircraft_id(st.session_state.pop("_pending_aircraft_id", None))
    if pending in ids_set:
        current = pending
        st.session_state.aircraft_id = current
    if current is None or current not in ids_set:
        current = ids[0]
        st.session_state.aircraft_id = current
    else:
        st.session_state.aircraft_id = current

    st.sidebar.selectbox(
        "Active aircraft",
        ids,
        format_func=lambda i: options[int(i)],
        key="aircraft_id",
    )

    full = get_aircraft_row(conn, st.session_state.aircraft_id)
    st.sidebar.caption(f"**Selected:** {aircraft_label(full)}")
