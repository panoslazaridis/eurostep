from pipelines.roster_diff import DiffContext, Movement, RosterRow, diff_snapshots


def ctx(**kwargs) -> DiffContext:
    defaults = dict(
        prev_date="2026-07-28",
        today="2026-07-29",
        is_new_season=False,
        eligible_players={"P1", "P2", "P3", "P4"},
        pending_absent=set(),
    )
    defaults.update(kwargs)
    return DiffContext(**defaults)


def test_first_run_is_baseline_with_zero_movements():
    curr = [RosterRow("AAA", "P1"), RosterRow("BBB", "P2")]
    movements, absent = diff_snapshots([], curr, ctx(prev_date=None, is_new_season=True))
    assert movements == []
    assert absent == set()


def test_transfer_between_clubs_is_one_movement():
    prev = [RosterRow("AAA", "P1"), RosterRow("BBB", "P2")]
    curr = [RosterRow("BBB", "P1"), RosterRow("BBB", "P2")]
    movements, _ = diff_snapshots(prev, curr, ctx())
    assert len(movements) == 1
    m = movements[0]
    assert (m.movement_type, m.from_team_id, m.to_team_id) == ("transfer", "AAA", "BBB")


def test_arrival_from_outside_carries_origin_label():
    prev = [RosterRow("AAA", "P1")]
    curr = [RosterRow("AAA", "P1"), RosterRow("AAA", "P2", last_team="AL NASSR BC")]
    movements, _ = diff_snapshots(prev, curr, ctx())
    assert len(movements) == 1
    assert movements[0].movement_type == "arrival"
    assert movements[0].from_label == "AL NASSR BC"


def test_departure_needs_two_consecutive_absences():
    prev = [RosterRow("AAA", "P1"), RosterRow("AAA", "P2")]
    curr = [RosterRow("AAA", "P1")]
    # first absence: no movement yet, flagged for next run
    movements, absent = diff_snapshots(prev, curr, ctx())
    assert movements == []
    assert absent == {"P2"}
    # second absence: departure confirmed
    movements, absent = diff_snapshots(prev, curr, ctx(pending_absent={"P2"}))
    assert len(movements) == 1
    assert movements[0].movement_type == "departure"
    assert movements[0].from_team_id == "AAA"
    assert absent == set()


def test_team_leaving_competition_emits_no_departures():
    prev = [RosterRow("AAA", "P1"), RosterRow("GONE", "P2"), RosterRow("GONE", "P3")]
    curr = [RosterRow("AAA", "P1")]
    movements, absent = diff_snapshots(prev, curr, ctx(pending_absent={"P2", "P3"}))
    assert movements == []
    assert absent == set()


def test_ineligible_players_are_filtered():
    prev = [RosterRow("AAA", "P1")]
    curr = [RosterRow("AAA", "P1"), RosterRow("AAA", "JUNIOR")]
    movements, _ = diff_snapshots(prev, curr, ctx())  # JUNIOR not in eligible set
    assert movements == []


def test_stale_prior_snapshot_flags_low_confidence():
    prev = [RosterRow("AAA", "P1")]
    curr = [RosterRow("BBB", "P1")]
    movements, _ = diff_snapshots(
        prev, curr, ctx(prev_date="2026-06-01", today="2026-07-29")
    )
    assert len(movements) == 1
    assert movements[0].low_confidence is True


def test_same_snapshot_twice_is_quiet():
    rows = [RosterRow("AAA", "P1"), RosterRow("BBB", "P2")]
    movements, absent = diff_snapshots(rows, rows, ctx())
    assert movements == []
    assert absent == set()
