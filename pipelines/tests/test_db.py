import sqlite3

from pipelines.lib import db


def make_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.migrate(conn)
    return conn


def test_upsert_inserts_then_updates():
    conn = make_conn()
    db.upsert(conn, "players", ["player_id"], {"player_id": "P1", "full_name": "Old Name"})
    db.upsert(conn, "players", ["player_id"], {"player_id": "P1", "full_name": "New Name"})
    rows = conn.execute("SELECT * FROM players").fetchall()
    assert len(rows) == 1
    assert rows[0]["full_name"] == "New Name"


def test_upsert_is_idempotent():
    conn = make_conn()
    row = {"player_id": "P1", "full_name": "Same", "country": "Greece"}
    db.upsert(conn, "players", ["player_id"], row)
    db.upsert(conn, "players", ["player_id"], row)
    assert conn.execute("SELECT COUNT(*) FROM players").fetchone()[0] == 1


def test_movement_dedupe_index_absorbs_reruns():
    conn = make_conn()
    for _ in range(2):
        conn.execute(
            """INSERT OR IGNORE INTO movements
               (player_id, date_detected, movement_type, from_team_id, to_team_id)
               VALUES ('P1', '2026-07-29', 'transfer', 'AAA', 'BBB')"""
        )
        conn.execute(
            """INSERT OR IGNORE INTO movements
               (player_id, date_detected, movement_type, to_team_id)
               VALUES ('P1', '2026-07-29', 'arrival', 'BBB')"""
        )
    assert conn.execute("SELECT COUNT(*) FROM movements").fetchone()[0] == 2
