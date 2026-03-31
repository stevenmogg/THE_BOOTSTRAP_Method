import sqlite3

from bootstrap_method.db import SCHEMA_SQL, init_db


def test_init_db_creates_aircraft_and_child_table():
    conn = sqlite3.connect(":memory:")
    init_db(conn)
    conn.execute(
        "INSERT INTO aircraft (name) VALUES (?)",
        ("Test ship",),
    )
    aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        "INSERT INTO aircraft_kias_calibration (aircraft_id, kias, kcas) VALUES (?,?,?)",
        (aid, 60.0, 61.2),
    )
    conn.commit()
    row = conn.execute(
        "SELECT kcas FROM aircraft_kias_calibration WHERE aircraft_id = ? AND kias = ?",
        (aid, 60.0),
    ).fetchone()
    assert row[0] == 61.2

    conn.execute("DELETE FROM aircraft WHERE id = ?", (aid,))
    conn.commit()
    assert (
        conn.execute(
            "SELECT COUNT(*) FROM aircraft_kias_calibration WHERE aircraft_id = ?",
            (aid,),
        ).fetchone()[0]
        == 0
    )


def test_schema_sql_is_idempotent_string():
    assert "aircraft_kias_calibration" in SCHEMA_SQL
    assert "ON DELETE CASCADE" in SCHEMA_SQL
