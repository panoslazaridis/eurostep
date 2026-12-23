"""Phase 3 behaviour. These tests describe the corrected rules.

They are written against the current bugs first: a failing run is the
record that the old behaviour is still in place.
"""
from __future__ import annotations

import json
from pathlib import Path

from pipelines.euroleague_pull import normalize_boxscore
from pipelines.export.games import team_plus_minus
from pipelines.lib.claim_parse import group_rumour_claims, parse_claim_headlines
from pipelines.lib.clubs import build_alias_index, resolve_club, same_club
from pipelines.lib.current_club import current_club
from pipelines.lib.identity import normalize_name
from pipelines.lib.movements import merge_movements
from pipelines.lib.nationalities import nationalities_from_wikidata

FIXTURES = Path(__file__).parent / "fixtures"

CLUBS = [
    {"team_id": "BGS", "name": "Recoletas Salud San Pablo Burgos"},
    {"team_id": "LJU", "name": "Cedevita Olimpija Ljubljana"},
    {"team_id": "CED", "name": "Cedevita Zagreb"},
    {"team_id": "BOS", "name": "BOSNA BH Telecom Sarajevo"},
    {"team_id": "BES", "name": "Besiktas Fuzul Istanbul"},
    {"team_id": "OLY", "name": "Olympiacos Piraeus"},
]


def test_burgos_and_olimpija_labels_resolve_to_one_club():
    index = build_alias_index(CLUBS)
    assert resolve_club("SAN PABLO BURGOS", index) == "BGS"
    assert resolve_club("CEDEVITA OLIMPIJA", index) == "LJU"
    assert resolve_club("BOSNA BH", index) == "BOS"
    assert resolve_club("CEDEVITA", index) is None
    assert resolve_club("NEW YORK KNICKS", index) is None


def test_same_club_does_not_collapse_cedevita_zagreb():
    index = build_alias_index(CLUBS)
    assert same_club("CEDEVITA OLIMPIJA", "Cedevita Olimpija Ljubljana", "LJU", index)
    assert not same_club("CEDEVITA OLIMPIJA", "Cedevita Zagreb", "CED", index)
    assert not same_club("SAN PABLO BURGOS", "Besiktas Fuzul Istanbul", "BES", index)


def test_snapshot_arrival_drops_same_club_origin():
    from pipelines.roster_diff import DiffContext, RosterRow, diff_snapshots

    index = build_alias_index(CLUBS)
    prev = [RosterRow("BES", "P2")]
    curr = [
        RosterRow("BES", "P2"),
        RosterRow("BGS", "P1", last_team="SAN PABLO BURGOS"),
    ]
    movements, _ = diff_snapshots(
        prev,
        curr,
        DiffContext(
            prev_date="2026-12-21",
            today="2026-12-22",
            eligible_players={"P1", "P2"},
        ),
        clubs=index,
    )
    assert movements == []


def test_perry_rows_merge_to_one_transfer_and_konchar_stays_split():
    index = build_alias_index(CLUBS)
    merged = merge_movements(
        [
            {
                "player_id": "015181",
                "date_detected": "2026-12-21",
                "movement_type": "arrival",
                "from_team_id": None,
                "from_label": "BOSNA BH",
                "to_team_id": "BES",
                "season_id": "E2026",
            },
            {
                "player_id": "015181",
                "date_detected": "2026-12-22",
                "movement_type": "arrival",
                "from_team_id": None,
                "from_label": "BOSNA BH",
                "to_team_id": "BES",
                "season_id": "E2026",
            },
            {
                "player_id": "015181",
                "date_detected": "2026-12-22",
                "movement_type": "departure",
                "from_team_id": "BOS",
                "from_label": None,
                "to_team_id": None,
                "season_id": "U2026",
            },
            {
                "player_id": "015402",
                "date_detected": "2026-10-28",
                "movement_type": "arrival",
                "from_team_id": None,
                "from_label": "NEW YORK KNICKS",
                "to_team_id": "OLY",
                "season_id": "E2026",
            },
            {
                "player_id": "015402",
                "date_detected": "2026-11-30",
                "movement_type": "departure",
                "from_team_id": "OLY",
                "from_label": None,
                "to_team_id": None,
                "season_id": "E2026",
            },
        ],
        index,
    )
    perry = [row for row in merged if row["player_id"] == "015181"]
    assert len(perry) == 1
    assert perry[0]["movement_type"] == "transfer"
    assert perry[0]["from_team_id"] == "BOS"
    assert perry[0]["to_team_id"] == "BES"
    konchar = [row for row in merged if row["player_id"] == "015402"]
    assert {row["movement_type"] for row in konchar} == {"arrival", "departure"}
    assert len(konchar) == 2


def test_current_club_prefers_the_only_roster_then_the_newest_snapshot():
    assert current_club(
        roster_clubs=[("BES", "2026-12-23")],
        stats_club="BOS",
    ) == "BES"
    assert current_club(
        roster_clubs=[("MAD", "2026-12-22"), ("TNF", "2026-12-23")],
        stats_club="MAD",
    ) == "TNF"
    tied = current_club(
        roster_clubs=[("MAD", "2026-12-23"), ("TNF", "2026-12-23")],
        stats_club="MAD",
    )
    assert tied == "MAD"
    assert current_club(roster_clubs=[], stats_club="LLI") == "LLI"


def test_injury_and_quote_headlines_are_not_transfer_claims():
    phrases = [
        (normalize_name("SHORTS, TJ"), "012608"),
        (normalize_name("PERRIN, ZACHARIE"), "011579"),
        (normalize_name("HIFI, NADIR"), "012640"),
    ]
    phrases.sort(key=lambda item: len(item[0]), reverse=True)
    assert parse_claim_headlines(
        "Valencia, ankle injury for TJ Shorts: he will miss Tenerife game",
        phrases,
    ) == []
    assert parse_claim_headlines(
        "Baskonia sidelines Zacharie Perrin with left hamstring strain",
        phrases,
    ) == []
    assert parse_claim_headlines(
        'David Kahn on keeping Nadir Hifi forever: "When he is no longer under contract, we hope to sign him to a new one"',
        phrases,
    ) == []


def test_butler_headline_keeps_german_only_for_the_release_claim():
    phrases = [
        (normalize_name("GERMAN, EUGENE"), "015152"),
        (normalize_name("BUTLER, JARED"), "014163"),
    ]
    phrases.sort(key=lambda item: len(item[0]), reverse=True)
    claims = parse_claim_headlines(
        "Hapoel nears Jared Butler deal with Zvezda, releases Eugene German",
        phrases,
    )
    by_player = {claim.player_id: claim.claim_type for claim in claims}
    assert by_player["014163"] in {"interest", "talks"}
    assert by_player["015152"] == "departure"


def test_punctuated_initials_match_the_feed_name():
    assert normalize_name("T.J. Shorts") == normalize_name("SHORTS, TJ")


def test_boxscore_team_plus_minus_is_the_score_margin():
    raw = json.loads((FIXTURES / "boxscore_v2_min.json").read_text())
    box = normalize_boxscore(raw)
    assert box["home"]["total"]["pts"] == 18
    assert box["away"]["total"]["pts"] == 27
    assert team_plus_minus(18, 27) == -9
    assert team_plus_minus(27, 18) == 9
    assert box["home"]["total"]["min"] == 40.0


def test_wikidata_citizenship_keeps_every_returned_nationality():
    entity = {
        "claims": {
            "P27": [
                {"mainsnak": {"datavalue": {"value": {"id": "Q219"}}}},
                {"mainsnak": {"datavalue": {"value": {"id": "Q229"}}}},
                {"mainsnak": {"datavalue": {"value": {"id": "Q41"}}}},
            ]
        }
    }
    labels = {"Q219": "Bulgaria", "Q229": "Cyprus", "Q41": "Greece"}
    assert nationalities_from_wikidata(entity, labels) == ["Bulgaria", "Cyprus", "Greece"]


def test_stewart_and_steward_are_different_people():
    import sqlite3
    from pathlib import Path

    conn = sqlite3.connect(Path(__file__).resolve().parents[2] / "data" / "eurostep.sqlite")
    rows = {
        row[0]: row
        for row in conn.execute(
            "SELECT player_id, full_name, birth_date FROM players WHERE player_id IN ('012700', '013861')"
        )
    }
    assert rows["012700"][1] != rows["013861"][1]
    assert rows["012700"][2] != rows["013861"][2]


def test_hifi_contract_feature_is_not_a_transfer_claim():
    phrases = [(normalize_name("HIFI, NADIR"), "012640")]
    assert parse_claim_headlines(
        "Nadir Hifi contract: Why Paris has the best deal in the EuroLeague",
        phrases,
    ) == []


def test_german_leave_headline_does_not_blame_butler():
    phrases = [
        (normalize_name("GERMAN, EUGENE"), "015152"),
        (normalize_name("BUTLER, JARED"), "014163"),
    ]
    phrases.sort(key=lambda item: len(item[0]), reverse=True)
    claims = parse_claim_headlines(
        "Eugene German leaves Hapoel Tel Aviv amid expected Jared Butler arrival",
        phrases,
    )
    by_player = {claim.player_id: claim.claim_type for claim in claims}
    assert by_player["015152"] == "departure"
    assert by_player.get("014163") != "departure"


def test_mixed_injury_headline_keeps_the_transfer_claim():
    phrases = [
        (normalize_name("HOWARD, WILLIAM"), "002534"),
        (normalize_name("RADOVIC, ROK"), "009392"),
        (normalize_name("LIVINGSTON II, OTIS"), "014838"),
        (normalize_name("TOBEY, MIKE"), "008966"),
    ]
    phrases.sort(key=lambda item: len(item[0]), reverse=True)
    howard = parse_claim_headlines(
        "William Howard joins Bourg, Rok Radovic out with concussion",
        phrases,
    )
    assert [(claim.player_id, claim.claim_type) for claim in howard] == [("002534", "signing")]
    livingston = parse_claim_headlines(
        "Girona officially brings back Otis Livingston II from Cluj",
        phrases,
    )
    assert livingston[0].claim_type == "signing"
    tobey = parse_claim_headlines("After Nemanja Nedovic, Unicaja lands Mike Tobey", phrases)
    assert any(claim.player_id == "008966" and claim.claim_type == "signing" for claim in tobey)


def test_jones_shutdown_is_a_denial():
    phrases = [(normalize_name("JONES, CHRIS"), "010568")]
    claims = parse_claim_headlines(
        "Chris Jones shuts down Crvena Zvezda exit rumors",
        phrases,
    )
    assert len(claims) == 1
    assert claims[0].claim_type == "denial"


def test_butler_stories_group_into_one_rumour():
    clubs = [
        {"team_id": "HTA", "name": "Hapoel IBI Tel Aviv"},
        {"team_id": "JER", "name": "Hapoel Midtown Jerusalem"},
        {"team_id": "TEL", "name": "Maccabi Playtika Tel Aviv"},
        {"team_id": "RED", "name": "Crvena Zvezda Meridianbet Belgrade"},
        {"team_id": "MUN", "name": "FC Bayern Munich"},
    ]
    rows = [
        {"player_id": "014163", "summary": "Hapoel Tel Aviv officially signs Jared Butler through 2029", "source_url": "https://example.test/a"},
        {"player_id": "014163", "summary": "Crvena Zvezda confirms Jared Butler talks", "source_url": "https://example.test/b"},
        {"player_id": "014163", "summary": "Jared Butler officially leaves Crvena Zvezda, joins Hapoel Tel Aviv", "source_url": "https://example.test/e"},
        {"player_id": "014163", "summary": "Hapoel owner nears Jared Butler deal", "source_url": "https://example.test/f"},
        {"player_id": "015152", "summary": "Eugene German leaves Hapoel Tel Aviv", "source_url": "https://example.test/c"},
        {"player_id": "015152", "summary": "Hapoel nears Jared Butler deal with Zvezda, releases Eugene German", "source_url": "https://example.test/g"},
        {"player_id": "015152", "summary": "Eugene German signs with Bayern", "source_url": "https://example.test/d"},
    ]
    groups = group_rumour_claims(rows, clubs)
    butler = [group for group in groups if group[0]["player_id"] == "014163"]
    german = [group for group in groups if group[0]["player_id"] == "015152"]
    assert len(butler) == 1
    assert len(butler[0]) == 4
    assert len(german) == 2
    assert sorted(len(group) for group in german) == [1, 2]


def test_named_movement_examples_are_corrected_in_the_store():
    import sqlite3
    from pathlib import Path

    conn = sqlite3.connect(Path(__file__).resolve().parents[2] / "data" / "eurostep.sqlite")
    conn.row_factory = sqlite3.Row

    def moves(name: str):
        return list(conn.execute(
            """SELECT m.date_detected, m.movement_type, m.from_label, m.from_team_id, m.to_team_id, m.status
               FROM movements m JOIN players p ON p.player_id = m.player_id
               WHERE p.full_name = ? ORDER BY m.date_detected""",
            (name,),
        ))

    for name in ("MARTIN, SAMUEL", "MAIGA, NOUHOU MAHAMANE"):
        rows = moves(name)
        assert not any(
            row["to_team_id"] == "BGS" and (row["from_label"] or "").upper().find("BURGOS") >= 0
            for row in rows
        )
    for name in ("CIPERLE, MAKS", "HEGIC, TIM"):
        rows = moves(name)
        assert not any(
            row["to_team_id"] == "LJU" and "OLIMPIJA" in (row["from_label"] or "").upper()
            for row in rows
        )
    perry = moves("PERRY, REGINALD")
    assert len([row for row in perry if row["to_team_id"] == "BES"]) == 1
    assert perry[-1]["movement_type"] == "transfer"
    assert all(row["status"] == "detected" for row in perry)
    konchar = moves("KONCHAR, JOHN")
    assert {row["movement_type"] for row in konchar} >= {"arrival", "departure"}
