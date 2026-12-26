"""The merge runs every day against moves it has already merged."""
from pipelines.lib.movements import merge_movements

INDEX = {"OLYMPIACOS": "OLY", "PARIS BASKETBALL": "PRS"}


def _move(kind, date, from_id=None, to_id=None, **extra):
    return {
        "player_id": "P1",
        "date_detected": date,
        "season_id": "E2026",
        "from_team_id": from_id,
        "to_team_id": to_id,
        "from_label": None,
        "movement_type": kind,
        **extra,
    }


def _feed():
    return [
        _move("departure", "2026-11-03", from_id="OLY"),
        _move("arrival", "2026-11-04", to_id="PRS"),
    ]


def test_feed_moves_already_stored_as_a_transfer_do_not_duplicate_it():
    stored = merge_movements(_feed(), INDEX)
    assert [row["movement_type"] for row in stored] == ["transfer"]
    assert merge_movements([*stored, *_feed()], INDEX) == stored


def test_rerun_keeps_details_added_to_the_stored_transfer():
    stored = [_move("transfer", "2026-11-03", "OLY", "PRS", fee_eur=500_000, source_url="https://example.com/a")]
    merged = merge_movements([*_feed(), *stored], INDEX)
    assert len(merged) == 1
    assert merged[0]["fee_eur"] == 500_000
    assert merged[0]["source_url"] == "https://example.com/a"


def test_a_repeat_move_outside_the_window_stays_separate():
    later = _move("transfer", "2026-12-10", "OLY", "PRS")
    merged = merge_movements([*_feed(), later], INDEX)
    assert [row["date_detected"] for row in merged] == ["2026-11-03", "2026-12-10"]
