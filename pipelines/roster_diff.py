"""Pipeline B — roster snapshot + movement detection.

Daily, after the Euroleague pull: python -m pipelines.roster_diff

Snapshots every EL/EC club's current roster, then diffs against the most
recent prior snapshot. The diff itself is a pure function
(diff_snapshots) so every edge case is unit-testable without a network.

Detection rules (movements are *detected*, never editorially verified):
- player left team X and appeared at team Y            -> one 'transfer'
- player appeared at Y with no EL/EC departure          -> 'arrival'
  (from_label carries the feed's lastTeam origin text)
- player left X and reappeared nowhere                  -> 'departure',
  but only after the player is absent from TWO consecutive snapshots —
  a single missing day is treated as a feed glitch and ignored.
- first snapshot ever for a season                      -> baseline only,
  zero movements (off-season churn is not a movement day).
- teams missing from today's feed entirely (dropped out of the
  competition) do not generate per-player departures.

Noise filter: movements are only recorded for players with a birth date
and either prior EL/EC minutes or a squad number (dorsal) — this drops
junior-team placeholders.

Stint bootstrap (people feed): each club's people list includes startDate /
endDate / lastTeam even for inactive leavers (e.g. John Konchar at OLY).
We derive arrivals/departures from those stints every run so the market is
not empty when only one daily snapshot exists yet.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from dataclasses import dataclass, field

from pipelines.lib import db
from pipelines.lib.euroleague_client import EuroleagueClient
from pipelines.lib.qa_gates import run_gates
from pipelines.euroleague_pull import current_season_year

MATCHING_WINDOW_DAYS = 21


def _date_only(value: str | None) -> str | None:
    if not value:
        return None
    return value[:10]


def _norm_club(text: str | None) -> str:
    if not text:
        return ""
    t = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    # Drop common legal / city noise for same-club re-registration checks.
    for noise in (
        " bc",
        " basketball",
        " club",
        " sk",
        " kk",
        " piraeus",
        " istanbul",
        " athens",
        " milano",
        " munich",
    ):
        t = t.replace(noise.strip(), " ")
    return " ".join(t.split())


def is_season_end_placeholder(end: str | None) -> bool:
    """Active contracts usually end 30 June — not a real departure day."""
    d = _date_only(end)
    if not d:
        return True
    try:
        parsed = dt.date.fromisoformat(d)
    except ValueError:
        return True
    return parsed.month == 6 and parsed.day == 30


def same_club(last_team: str | None, club_name: str | None, club_code: str) -> bool:
    lt = _norm_club(last_team)
    if not lt or lt in {"", "--", "-"}:
        return False
    if lt == _norm_club(club_code):
        return True
    cn = _norm_club(club_name)
    if cn and (lt in cn or cn in lt):
        return True
    # Shared tokens (e.g. "olympiacos" vs "olympiacos piraeus")
    lt_toks = set(lt.split())
    cn_toks = set(cn.split())
    return bool(lt_toks & cn_toks) and len(lt_toks & cn_toks) >= 1


def movements_from_people_stints(
    entries: list[dict],
    *,
    team_id: str,
    team_name: str,
    season_id: str,
    season_start: dt.date,
    today: dt.date,
) -> list[Movement]:
    """Derive arrivals/departures from one club's people feed (incl. inactive)."""
    out: list[Movement] = []
    for entry in entries:
        if entry.get("type") != "J":
            continue
        person = entry.get("person") or {}
        code = person.get("code")
        if not code:
            continue
        start = _date_only(entry.get("startDate"))
        end = _date_only(entry.get("endDate"))
        last_team = entry.get("lastTeam")
        active = bool(entry.get("active", True))

        if start:
            try:
                start_d = dt.date.fromisoformat(start)
            except ValueError:
                start_d = None
            if (
                start_d
                and season_start <= start_d <= today
                and not same_club(last_team, team_name, team_id)
            ):
                out.append(
                    Movement(
                        player_id=code,
                        movement_type="arrival",
                        to_team_id=team_id,
                        from_label=last_team if last_team not in (None, "", "--") else None,
                        low_confidence=False,
                        date=start,
                    )
                )

        if end and not is_season_end_placeholder(end) and not active:
            try:
                end_d = dt.date.fromisoformat(end)
            except ValueError:
                end_d = None
            if end_d and season_start <= end_d <= today:
                out.append(
                    Movement(
                        player_id=code,
                        movement_type="departure",
                        from_team_id=team_id,
                        low_confidence=False,
                        date=end,
                    )
                )
    return out


def persist_movement(conn, m: Movement, *, season_id: str, fallback_date: str) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO movements
           (player_id, date_detected, season_id, from_team_id, to_team_id,
            from_label, movement_type, status, low_confidence)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed_roster', ?)""",
        (
            m.player_id,
            m.date or fallback_date,
            season_id,
            m.from_team_id,
            m.to_team_id,
            m.from_label,
            m.movement_type,
            int(m.low_confidence),
        ),
    )


@dataclass(frozen=True)
class RosterRow:
    team_id: str
    player_id: str
    dorsal: str | None = None
    last_team: str | None = None


@dataclass
class Movement:
    player_id: str
    movement_type: str  # transfer | arrival | departure
    from_team_id: str | None = None
    to_team_id: str | None = None
    from_label: str | None = None
    low_confidence: bool = False
    # When set (stint bootstrap), used as date_detected instead of "today".
    date: str | None = None


@dataclass
class DiffContext:
    """Everything the pure diff needs beyond the two snapshots."""

    prev_date: str | None = None
    today: str = ""
    is_new_season: bool = False
    eligible_players: set[str] = field(default_factory=set)
    # players absent from exactly one prior snapshot, awaiting confirmation:
    pending_absent: set[str] = field(default_factory=set)


def diff_snapshots(
    prev: list[RosterRow], curr: list[RosterRow], ctx: DiffContext
) -> tuple[list[Movement], set[str]]:
    """Returns (movements, newly_absent). newly_absent are players missing
    today for the first time — they become departures only if still missing
    on the next run (two-snapshot absence rule)."""
    if not prev or ctx.is_new_season:
        return [], set()

    prev_by_player = {r.player_id: r for r in prev}
    curr_by_player = {r.player_id: r for r in curr}
    stable_teams = {r.team_id for r in prev} & {r.team_id for r in curr}

    low_confidence = False
    if ctx.prev_date and ctx.today:
        gap = (dt.date.fromisoformat(ctx.today) - dt.date.fromisoformat(ctx.prev_date)).days
        low_confidence = gap > MATCHING_WINDOW_DAYS

    movements: list[Movement] = []
    newly_absent: set[str] = set()

    for player_id, curr_row in curr_by_player.items():
        if player_id not in ctx.eligible_players:
            continue
        prev_row = prev_by_player.get(player_id)
        if prev_row is None:
            movements.append(Movement(
                player_id=player_id,
                movement_type="arrival",
                to_team_id=curr_row.team_id,
                from_label=curr_row.last_team,
                low_confidence=low_confidence,
            ))
        elif prev_row.team_id != curr_row.team_id:
            movements.append(Movement(
                player_id=player_id,
                movement_type="transfer",
                from_team_id=prev_row.team_id,
                to_team_id=curr_row.team_id,
                low_confidence=low_confidence,
            ))

    for player_id, prev_row in prev_by_player.items():
        if player_id in curr_by_player or player_id not in ctx.eligible_players:
            continue
        if prev_row.team_id not in stable_teams:
            continue  # whole team left the competition — not player departures
        if player_id in ctx.pending_absent:
            movements.append(Movement(
                player_id=player_id,
                movement_type="departure",
                from_team_id=prev_row.team_id,
                low_confidence=low_confidence,
            ))
        else:
            newly_absent.add(player_id)

    return movements, newly_absent


# ---- IO / orchestration ---------------------------------------------------


def snapshot_competition(
    conn, client: EuroleagueClient, year: int, today: str
) -> tuple[list[RosterRow], list[Movement]]:
    """Pull every club's people feed, write today's roster_snapshots, backfill
    bios, and derive stint-based movements (incl. inactive leavers)."""
    season_id = client.season_id(year)
    season_start = dt.date(year, 7, 1)
    today_d = dt.date.fromisoformat(today)
    rows: list[RosterRow] = []
    stint_moves: list[Movement] = []
    for club in client.get_clubs(year):
        people = client.get_people(year, club["code"])
        stint_moves.extend(
            movements_from_people_stints(
                people,
                team_id=club["code"],
                team_name=club.get("name") or club["code"],
                season_id=season_id,
                season_start=season_start,
                today=today_d,
            )
        )
        for entry in people:
            if entry.get("type") != "J" or not entry.get("active", True):
                continue
            person = entry.get("person") or {}
            code = person.get("code")
            if not code:
                continue
            row = RosterRow(
                team_id=club["code"],
                player_id=code,
                dorsal=entry.get("dorsal"),
                last_team=entry.get("lastTeam"),
            )
            rows.append(row)
            db.upsert(
                conn, "roster_snapshots",
                ["snapshot_date", "season_id", "team_id", "player_id"],
                {
                    "snapshot_date": today,
                    "season_id": season_id,
                    "team_id": row.team_id,
                    "player_id": row.player_id,
                    "dorsal": row.dorsal,
                    "position_name": entry.get("positionName"),
                    "active": 1,
                    "stint_start": (entry.get("startDate") or "")[:10] or None,
                    "stint_end": (entry.get("endDate") or "")[:10] or None,
                    "last_team": row.last_team,
                },
            )
            # Always refresh bios for leavers still on the people feed
            db.upsert(conn, "players", ["player_id"], {
                "player_id": code,
                "full_name": person.get("name") or code,
                "birth_date": (person.get("birthDate") or "")[:10] or None,
                "country": (person.get("country") or {}).get("name"),
                "position": entry.get("positionName"),
                "height_cm": person.get("height") or None,
            })
        # Inactive players (leavers) — still upsert into players for movement links
        for entry in people:
            if entry.get("type") != "J" or entry.get("active", True):
                continue
            person = entry.get("person") or {}
            code = person.get("code")
            if not code:
                continue
            db.upsert(conn, "players", ["player_id"], {
                "player_id": code,
                "full_name": person.get("name") or code,
                "birth_date": (person.get("birthDate") or "")[:10] or None,
                "country": (person.get("country") or {}).get("name"),
                "position": entry.get("positionName"),
                "height_cm": person.get("height") or None,
            })
    return rows, stint_moves


def is_eligible(conn, row: RosterRow) -> bool:
    has_birth_date = conn.execute(
        "SELECT 1 FROM players WHERE player_id = ? AND birth_date IS NOT NULL",
        (row.player_id,),
    ).fetchone()
    if not has_birth_date:
        return False
    if row.dorsal:
        return True
    minutes = conn.execute(
        """SELECT COUNT(*) FROM player_season_stats
           WHERE player_id = ? AND source = 'euroleague' AND minutes > 0""",
        (row.player_id,),
    ).fetchone()[0]
    return minutes > 0


def load_snapshot(conn, season_id: str, snapshot_date: str) -> list[RosterRow]:
    return [
        RosterRow(r["team_id"], r["player_id"], r["dorsal"], r["last_team"])
        for r in conn.execute(
            """SELECT team_id, player_id, dorsal, last_team FROM roster_snapshots
               WHERE season_id = ? AND snapshot_date = ?""",
            (season_id, snapshot_date),
        )
    ]


def prev_snapshot_date(conn, season_id: str, today: str) -> str | None:
    return conn.execute(
        """SELECT MAX(snapshot_date) FROM roster_snapshots
           WHERE season_id = ? AND snapshot_date < ?""",
        (season_id, today),
    ).fetchone()[0]


def pending_absent(conn, season_id: str, today: str) -> set[str]:
    """Players present two snapshots ago but missing from the last one —
    absent-once, due for departure confirmation this run."""
    dates = [
        r[0]
        for r in conn.execute(
            """SELECT DISTINCT snapshot_date FROM roster_snapshots
               WHERE season_id = ? AND snapshot_date < ?
               ORDER BY snapshot_date DESC LIMIT 2""",
            (season_id, today),
        )
    ]
    if len(dates) < 2:
        return set()
    last, before = dates
    return {
        r["player_id"]
        for r in conn.execute(
            """SELECT player_id FROM roster_snapshots
               WHERE season_id = ? AND snapshot_date = ?
                 AND player_id NOT IN (
                   SELECT player_id FROM roster_snapshots
                   WHERE season_id = ? AND snapshot_date = ?
                 )""",
            (season_id, before, season_id, last),
        )
    }


def main() -> None:
    today = dt.date.today().isoformat()
    year = current_season_year()

    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)

    for competition in ("E", "U"):
        client = EuroleagueClient(competition)
        season_id = client.season_id(year)

        prev_date = prev_snapshot_date(conn, season_id, today)
        prev_rows = load_snapshot(conn, season_id, prev_date) if prev_date else []
        pending = pending_absent(conn, season_id, today)

        curr_rows, stint_moves = snapshot_competition(conn, client, year, today)

        ctx = DiffContext(
            prev_date=prev_date,
            today=today,
            is_new_season=prev_date is None,
            eligible_players={
                r.player_id for r in [*prev_rows, *curr_rows] if is_eligible(conn, r)
            },
            pending_absent=pending,
        )
        movements, _ = diff_snapshots(prev_rows, curr_rows, ctx)

        for m in movements:
            persist_movement(conn, m, season_id=season_id, fallback_date=today)
        for m in stint_moves:
            persist_movement(conn, m, season_id=season_id, fallback_date=today)
        print(
            f"{season_id}: {len(curr_rows)} roster rows, "
            f"{len(movements)} snapshot diffs, {len(stint_moves)} stint moves"
        )

    conn.commit()
    failures = run_gates(conn, movement_date=today, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)

    conn.close()
    db.promote(scratch)
    print("ok: roster snapshot + diff complete")


if __name__ == "__main__":
    main()
