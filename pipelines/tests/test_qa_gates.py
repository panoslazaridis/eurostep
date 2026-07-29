import sqlite3

import pytest

from pipelines.lib import db
from pipelines.lib.qa_gates import run_gates


@pytest.fixture
def conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.migrate(conn)
    return conn


def add_clubs(conn, season_id, n):
    for i in range(n):
        team = f"T{i:02d}"
        db.upsert(conn, "teams", ["team_id"], {"team_id": team, "name": team, "short_code": team})
        db.upsert(conn, "team_seasons", ["season_id", "team_id"],
                  {"season_id": season_id, "team_id": team})


def test_club_count_in_range_passes(conn):
    add_clubs(conn, "E2025", 20)
    assert run_gates(conn, season_ids=["E2025"]) == []


def test_club_count_too_low_fails(conn):
    add_clubs(conn, "E2025", 7)
    failures = run_gates(conn, season_ids=["E2025"])
    assert [f.gate for f in failures] == ["club_counts"]


def test_empty_season_is_not_a_failure(conn):
    # pre-season: no clubs pulled yet — nothing to validate
    assert run_gates(conn, season_ids=["E2026"]) == []


def test_eurocup_32_clubs_passes(conn):
    add_clubs(conn, "U2026", 32)
    assert run_gates(conn, season_ids=["U2026"]) == []


def test_impossible_minutes_fails(conn):
    db.upsert(conn, "players", ["player_id"], {"player_id": "P1", "full_name": "Test"})
    db.upsert(conn, "player_season_stats", ["player_id", "season_id", "source"], {
        "player_id": "P1", "season_id": "E2025", "source": "euroleague",
        "games": 10, "minutes": 490.0,
    })
    failures = run_gates(conn)
    assert [f.gate for f in failures] == ["minutes"]


def test_movement_explosion_fails(conn):
    db.upsert(conn, "players", ["player_id"], {"player_id": "P1", "full_name": "Test"})
    for i in range(50):
        conn.execute(
            """INSERT INTO movements (player_id, date_detected, movement_type, to_team_id)
               VALUES (?, ?, 'arrival', ?)""",
            ("P1", "2026-07-29", f"T{i}"),
        )
    failures = run_gates(conn, movement_date="2026-07-29")
    assert [f.gate for f in failures] == ["movement_explosion"]
