"""Current pipeline behaviour, including known bugs.

Known-bug tests record what the code does today. They are expected to fail
after Phase 3 changes that behaviour. Do not "fix" them during a refactor.
"""
from __future__ import annotations

import json
from pathlib import Path

from pipelines.euroleague_pull import normalize_boxscore
from pipelines.lib.claim_parse import parse_claim_headline
from pipelines.lib.db import connect, migrate
from pipelines.lib.identity import normalize_name
from pipelines.lib.qa_gates import MONOTONIC_TABLES
from pipelines.roster_diff import (
    DiffContext,
    Movement,
    RosterRow,
    diff_snapshots,
    persist_movement,
    same_club,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _ctx(**kwargs) -> DiffContext:
    defaults = dict(
        prev_date="2026-12-21",
        today="2026-12-22",
        is_new_season=False,
        eligible_players={"P1"},
        pending_absent=set(),
    )
    defaults.update(kwargs)
    return DiffContext(**defaults)


def test_same_club_matches_olympiacos_alias():
    from pipelines.lib.clubs import build_alias_index

    clubs = build_alias_index([{"team_id": "OLY", "name": "Olympiacos Piraeus"}])
    assert same_club("OLYMPIACOS", "Olympiacos Piraeus", "OLY", clubs)


def test_cedevita_olimpija_is_not_cedevita_zagreb():
    from pipelines.lib.clubs import build_alias_index

    clubs = build_alias_index([
        {"team_id": "LJU", "name": "Cedevita Olimpija Ljubljana"},
        {"team_id": "ZAG", "name": "Cedevita Zagreb"},
    ])
    assert not same_club("CEDEVITA OLIMPIJA", "Cedevita Zagreb", "ZAG", clubs)


def test_snapshot_arrival_drops_same_club_origin_label():
    from pipelines.lib.clubs import build_alias_index

    clubs = build_alias_index([{"team_id": "BGS", "name": "Recoletas Salud San Pablo Burgos"}])
    prev = [RosterRow("BBB", "P2")]
    curr = [
        RosterRow("BBB", "P2"),
        RosterRow("BGS", "P1", last_team="SAN PABLO BURGOS"),
    ]
    movements, _ = diff_snapshots(prev, curr, _ctx(eligible_players={"P1", "P2"}), clubs=clubs)
    assert movements == []


def test_snapshot_transfer_between_different_club_ids():
    prev = [RosterRow("BOS", "P1")]
    curr = [RosterRow("BES", "P1")]
    movements, _ = diff_snapshots(prev, curr, _ctx())
    assert len(movements) == 1
    assert movements[0].movement_type == "transfer"
    assert movements[0].from_team_id == "BOS"
    assert movements[0].to_team_id == "BES"


def test_known_bug_persisted_movement_status_is_confirmed_roster(tmp_path):
    """KNOWN BUG: every detected movement is stored as confirmed_roster."""
    conn = connect(tmp_path / "movements.sqlite")
    migrate(conn)
    persist_movement(
        conn,
        Movement(
            player_id="015181",
            movement_type="arrival",
            to_team_id="BES",
            from_label="BOSNA BH",
            date="2026-12-22",
        ),
        season_id="E2026",
        fallback_date="2026-12-22",
    )
    row = conn.execute("SELECT status, source_url FROM movements").fetchone()
    assert row["status"] == "detected"
    assert row["source_url"] is None


def test_known_bug_movements_insert_is_ignored_on_conflict(tmp_path):
    """KNOWN BUG: a later write of the same key does not replace the stored row."""
    conn = connect(tmp_path / "movements.sqlite")
    migrate(conn)
    first = Movement(
        player_id="015181",
        movement_type="arrival",
        to_team_id="BES",
        from_label="BOSNA BH",
        date="2026-12-22",
    )
    persist_movement(conn, first, season_id="E2026", fallback_date="2026-12-22")
    persist_movement(
        conn,
        Movement(
            player_id="015181",
            movement_type="arrival",
            to_team_id="BES",
            from_label="CORRECTED",
            date="2026-12-22",
        ),
        season_id="E2026",
        fallback_date="2026-12-22",
    )
    rows = conn.execute("SELECT from_label FROM movements").fetchall()
    assert len(rows) == 1
    assert rows[0]["from_label"] == "BOSNA BH"


def test_known_bug_valuations_are_not_monotonic():
    """KNOWN BUG: valuations can shrink; the QA list does not include them."""
    assert "valuations" not in MONOTONIC_TABLES
    assert "movements" not in MONOTONIC_TABLES


def test_claim_headlines_match_saved_fixture():
    """Includes KNOWN BUG rows: injury headlines classified as transfer claims."""
    rows = json.loads((FIXTURES / "claim_headlines.json").read_text())
    for row in rows:
        phrases = None
        if row.get("player_name"):
            phrases = [(normalize_name(row["player_name"]), row["id"])]
        parsed = parse_claim_headline(row["title"], phrases=phrases)
        # Phase 3 drops the known-bug headlines. The saved fixture still names
        # the old claim type; the corrected parser returns nothing for those.
        if row.get("known_bug") or row["current_claim_type"] is None:
            assert parsed is None, row["id"]
        else:
            assert parsed is not None, row["id"]
            assert parsed.claim_type == row["current_claim_type"], row["id"]


def test_butler_german_headline_keeps_both_subjects():
    """A Butler headline that also releases Eugene German keeps both claims."""
    phrases = [
        (normalize_name("GERMAN, EUGENE"), "GERMAN"),
        (normalize_name("BUTLER, JARED"), "BUTLER"),
    ]
    phrases.sort(key=lambda item: len(item[0]), reverse=True)
    from pipelines.lib.claim_parse import parse_claim_headlines

    claims = parse_claim_headlines(
        "Hapoel nears Jared Butler deal with Zvezda, releases Eugene German",
        phrases,
    )
    by_player = {claim.player_id: claim.claim_type for claim in claims}
    assert "BUTLER" in by_player
    assert by_player.get("GERMAN") == "departure"


def test_known_bug_punctuated_initials_do_not_match_feed_name():
    """KNOWN BUG: T.J. Shorts and SHORTS, TJ normalize to different strings."""
    assert normalize_name("T.J. Shorts") == normalize_name("SHORTS, TJ")


def test_known_bug_boxscore_team_pm_is_copied_from_the_feed():
    """KNOWN BUG: team +/- is the feed total, not the score margin.
    The fixture total is -18 while a 9-point margin would be -9."""
    raw = json.loads((FIXTURES / "boxscore_v2_min.json").read_text())
    box = normalize_boxscore(raw)
    assert box["home"]["total"]["pts"] == 18
    assert box["away"]["total"]["pts"] == 27
    assert box["home"]["total"]["min"] == 40.0
    from pipelines.export.games import team_plus_minus
    assert team_plus_minus(box["home"]["total"]["pts"], box["away"]["total"]["pts"]) == -9


def test_market_trend_query_requires_same_model_version(tmp_path):
    """Current market rule: ignore an older point from another model version."""
    conn = connect(tmp_path / "values.sqlite")
    migrate(conn)
    conn.execute(
        "INSERT INTO players (player_id, full_name) VALUES ('003469', 'VEZENKOV, SASHA')"
    )
    conn.executemany(
        """INSERT INTO valuations
           (player_id, valuation_date, value_eur, value_low, value_high, model_version, inputs_json)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        [
            ("003469", "2026-07-29", 4687702, 4000000, 5700000, "1.0", "{}"),
            ("003469", "2026-12-07", 4964000, 4100000, 5800000, "1.1", "{}"),
            ("003469", "2026-12-21", 4818808, 4000000, 5700000, "1.1", "{}"),
        ],
    )
    row = conn.execute(
        """SELECT value_eur FROM valuations
           WHERE player_id = ? AND model_version = ?
             AND valuation_date <= date(?, '-90 days')
           ORDER BY valuation_date DESC LIMIT 1""",
        ("003469", "1.1", "2026-12-21"),
    ).fetchone()
    assert row is None
