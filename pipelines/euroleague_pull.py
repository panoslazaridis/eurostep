"""Pipeline A — Euroleague pull.

Daily: python -m pipelines.euroleague_pull            (current season, E + U)
Backfill: python -m pipelines.euroleague_pull --seasons 2016 2017 ... 2025

Writes to a scratch copy of the DB, runs QA gates, and only then promotes
it to data/eurostep.sqlite. Any exception exits non-zero with the live DB
untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from pipelines.lib import db
from pipelines.lib.euroleague_client import EuroleagueClient, pick
from pipelines.lib.qa_gates import run_gates

SEASON_FLOOR = 2016

# Re-fetch box scores for games tip-off'd within this many days (late corrections).
BOXSCORE_REFRESH_DAYS = 3


def current_season_year(today: dt.date | None = None) -> int:
    """Seasons run Oct-May; from July onward the 'current' season is the
    upcoming one (rosters churn all summer)."""
    today = today or dt.date.today()
    return today.year if today.month >= 7 else today.year - 1


def season_label(year: int) -> str:
    return f"{year}-{str(year + 1)[2:]}"


def _date_part(value: str | None) -> str | None:
    return value[:10] if value else None


def _stat_int(value) -> int | None:
    if value is None:
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _normalize_line(stats: dict) -> dict:
    """Map Competition Engine box-score fields to site-facing keys."""
    seconds = stats.get("timePlayed")
    try:
        minutes = round(float(seconds) / 60.0, 1) if seconds is not None else None
    except (TypeError, ValueError):
        minutes = None
    return {
        "min": minutes,
        "pts": _stat_int(stats.get("points")),
        "fg2m": _stat_int(stats.get("fieldGoalsMade2")),
        "fg2a": _stat_int(stats.get("fieldGoalsAttempted2")),
        "fg3m": _stat_int(stats.get("fieldGoalsMade3")),
        "fg3a": _stat_int(stats.get("fieldGoalsAttempted3")),
        "ftm": _stat_int(stats.get("freeThrowsMade")),
        "fta": _stat_int(stats.get("freeThrowsAttempted")),
        "orb": _stat_int(stats.get("offensiveRebounds")),
        "drb": _stat_int(stats.get("defensiveRebounds")),
        "reb": _stat_int(stats.get("totalRebounds")),
        "ast": _stat_int(stats.get("assistances")),
        "stl": _stat_int(stats.get("steals")),
        "tov": _stat_int(stats.get("turnovers")),
        "blk": _stat_int(stats.get("blocksFavour")),
        "blka": _stat_int(stats.get("blocksAgainst")),
        "pf": _stat_int(stats.get("foulsCommited")),
        "fd": _stat_int(stats.get("foulsReceived")),
        "pir": _stat_int(stats.get("valuation")),
        "pm": _stat_int(stats.get("plusMinus")),
    }


def normalize_boxscore(raw: dict) -> dict:
    """Competition Engine stats payload -> {home, away} box score.

    Note: in this feed `team` is team-only residual stats (not club identity);
    club codes come from each player row's `player.club`.
    """

    def side(block: dict | None) -> dict:
        block = block or {}
        players = []
        team_code = team_name = None
        for row in block.get("players") or []:
            pl = row.get("player") or {}
            person = pl.get("person") or {}
            club = pl.get("club") or {}
            if team_code is None and club.get("code"):
                team_code = club.get("code")
                team_name = club.get("name")
            st = row.get("stats") or {}
            line = _normalize_line(st)
            players.append({
                "player_id": person.get("code"),
                "player": person.get("name"),
                "dorsal": pl.get("dorsal") or st.get("dorsal"),
                "starter": bool(st.get("startFive") or st.get("startFive2")),
                **line,
            })
        # Starters first, then minutes desc (DNP / low minutes at bottom).
        players.sort(
            key=lambda p: (
                0 if p.get("starter") else 1,
                -(p.get("min") or 0),
                p.get("player") or "",
            )
        )
        return {
            "team_id": team_code,
            "team": team_name,
            "players": players,
            "total": _normalize_line(block.get("total") or {}),
        }

    return {"home": side(raw.get("local")), "away": side(raw.get("road"))}


def pull_games(client: EuroleagueClient, conn, year: int) -> None:
    """Refresh schedule + scores only (fast path for keeping the home strip current)."""
    season_id = client.season_id(year)
    db.upsert(conn, "seasons", ["season_id"], {
        "season_id": season_id,
        "competition": client.competition,
        "start_year": year,
        "label": season_label(year),
    })
    for game in client.get_games(year):
        local, road = game.get("local") or {}, game.get("road") or {}
        db.upsert(conn, "games", ["season_id", "gamecode"], {
            "season_id": season_id,
            "gamecode": game["gameCode"],
            "round": game.get("round"),
            "phase": (game.get("phaseType") or {}).get("name"),
            "utc_date": game.get("utcDate"),
            "home_team_id": (local.get("club") or {}).get("code"),
            "away_team_id": (road.get("club") or {}).get("code"),
            "home_score": local.get("score") if game.get("played") else None,
            "away_score": road.get("score") if game.get("played") else None,
            "played": 1 if game.get("played") else 0,
        })


def pull_boxscores(client: EuroleagueClient, conn, year: int) -> int:
    """Fetch box scores for played games in this competition/season.

    Skips games already stored unless tip-off was within BOXSCORE_REFRESH_DAYS
    (covers late stat corrections). Returns number of box scores written.
    """
    season_id = client.season_id(year)
    today = dt.date.today()
    floor = (today - dt.timedelta(days=BOXSCORE_REFRESH_DAYS)).isoformat()
    existing = {
        r["gamecode"]: True
        for r in conn.execute(
            "SELECT gamecode FROM game_boxscores WHERE season_id = ?",
            (season_id,),
        )
    }
    targets = [
        dict(r)
        for r in conn.execute(
            """SELECT gamecode, utc_date FROM games
               WHERE season_id = ? AND played = 1
               ORDER BY utc_date""",
            (season_id,),
        )
    ]
    written = 0
    for row in targets:
        code = row["gamecode"]
        tip = (row["utc_date"] or "")[:10]
        if code in existing and tip and tip < floor:
            continue
        raw = client.get_game_stats(year, code)
        if not raw:
            continue
        payload = normalize_boxscore(raw)
        # Ensure players exist for roster links on the game page.
        for side in (payload["home"], payload["away"]):
            for p in side.get("players") or []:
                pid, name = p.get("player_id"), p.get("player")
                if pid and name:
                    db.upsert(conn, "players", ["player_id"], {
                        "player_id": pid,
                        "full_name": name,
                    })
        db.upsert(conn, "game_boxscores", ["season_id", "gamecode"], {
            "season_id": season_id,
            "gamecode": code,
            "payload": json.dumps(payload, sort_keys=True, ensure_ascii=False),
        })
        written += 1
    return written


def pull_season(client: EuroleagueClient, conn, year: int) -> None:
    season_id = client.season_id(year)
    db.upsert(conn, "seasons", ["season_id"], {
        "season_id": season_id,
        "competition": client.competition,
        "start_year": year,
        "label": season_label(year),
    })

    clubs = client.get_clubs(year)
    for club in clubs:
        # Club names carry sponsors and change season to season; a team's
        # canonical name is the one from its most recent season, so older
        # pulls (backfill order is arbitrary) must not overwrite it.
        newest_known = conn.execute(
            """SELECT MAX(s.start_year) FROM team_seasons ts
               JOIN seasons s ON s.season_id = ts.season_id
               WHERE ts.team_id = ?""",
            (club["code"],),
        ).fetchone()[0]
        crest = ((club.get("images") or {}).get("crest") or None)
        if newest_known is None or year >= newest_known:
            row = {
                "team_id": club["code"],
                "name": club.get("name") or club["code"],
                "short_code": club.get("abbreviatedName") or club.get("tvCode"),
            }
            if crest:
                row["logo_url"] = crest
            db.upsert(conn, "teams", ["team_id"], row)
        else:
            conn.execute(
                "INSERT OR IGNORE INTO teams (team_id, name, short_code, logo_url) "
                "VALUES (?, ?, ?, ?)",
                (
                    club["code"],
                    club.get("name") or club["code"],
                    club.get("abbreviatedName") or club.get("tvCode"),
                    crest,
                ),
            )
            # Always refresh crest when the feed has one (URLs are stable CDN links).
            if crest:
                conn.execute(
                    "UPDATE teams SET logo_url = ? WHERE team_id = ?",
                    (crest, club["code"]),
                )
        db.upsert(conn, "team_seasons", ["season_id", "team_id"], {
            "season_id": season_id,
            "team_id": club["code"],
        })

    pull_games(client, conn, year)
    n_box = pull_boxscores(client, conn, year)
    print(f"  box scores written/updated: {n_box}", flush=True)

    stats = client.get_player_season_stats(year)
    for row in stats:
        player_id = pick(row, "player.code")
        if not player_id:
            continue
        db.upsert(conn, "players", ["player_id"], {
            "player_id": player_id,
            "full_name": pick(row, "player.name") or player_id,
        })
        db.upsert(conn, "player_season_stats", ["player_id", "season_id", "source"], {
            "player_id": player_id,
            "season_id": season_id,
            "team_id": pick(row, "player.team.code"),
            "source": "euroleague",
            "games": row.get("gamesPlayed"),
            "games_started": row.get("gamesStarted"),
            "minutes": row.get("minutesPlayed"),
            "pts": row.get("pointsScored"),
            "fg2m": row.get("twoPointersMade"),
            "fg2a": row.get("twoPointersAttempted"),
            "fg3m": row.get("threePointersMade"),
            "fg3a": row.get("threePointersAttempted"),
            "ftm": row.get("freeThrowsMade"),
            "fta": row.get("freeThrowsAttempted"),
            "orb": row.get("offensiveRebounds"),
            "drb": row.get("defensiveRebounds"),
            "reb": row.get("totalRebounds"),
            "ast": row.get("assists"),
            "stl": row.get("steals"),
            "blk": row.get("blocks"),
            "blka": row.get("blocksAgainst"),
            "tov": row.get("turnovers"),
            "pf": row.get("foulsCommited"),
            "fd": row.get("foulsDrawn"),
            "pir": row.get("pir"),
        })

    # People feed: bio fields (birth date, country, position, height) that
    # season stats do not carry. Players only (type 'J').
    for club in clubs:
        for entry in client.get_people(year, club["code"]):
            if entry.get("type") != "J":
                continue
            person = entry.get("person") or {}
            code = person.get("code")
            if not code:
                continue
            existing = conn.execute(
                "SELECT full_name FROM players WHERE player_id = ?", (code,)
            ).fetchone()
            db.upsert(conn, "players", ["player_id"], {
                "player_id": code,
                "full_name": person.get("name") or (existing and existing["full_name"]) or code,
                "birth_date": _date_part(person.get("birthDate")),
                "country": (person.get("country") or {}).get("name"),
                "position": entry.get("positionName"),
                "height_cm": person.get("height") or None,
            })

    # Standings only exist for regular-season rounds; playoff rounds 404.
    last_round = conn.execute(
        """SELECT MAX(round) FROM games
           WHERE season_id = ? AND played = 1 AND phase = 'Regular Season'""",
        (season_id,),
    ).fetchone()[0]
    if last_round:
        for row in client.get_standings(year, last_round):
            team_id = pick(row, "club.code", "team.code")
            if not team_id:
                continue
            db.upsert(
                conn, "standings",
                ["season_id", "round", "group_name", "team_id"],
                {
                    "season_id": season_id,
                    "round": last_round,
                    "group_name": pick(row, "group.name", "groupName") or "",
                    "team_id": team_id,
                    "position": row.get("position"),
                    "games_played": row.get("gamesPlayed"),
                    "wins": row.get("gamesWon"),
                    "losses": row.get("gamesLost"),
                    "points_for": row.get("pointsFor"),
                    "points_against": row.get("pointsAgainst"),
                },
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seasons", type=int, nargs="+",
                        help=f"season start years to pull (default: current; floor {SEASON_FLOOR})")
    parser.add_argument(
        "--games-only",
        action="store_true",
        help="refresh schedule/scores only (skip clubs, stats, standings)",
    )
    args = parser.parse_args()
    years = args.seasons or [current_season_year()]
    if min(years) < SEASON_FLOOR:
        sys.exit(f"seasons before {SEASON_FLOOR} are out of scope")

    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)

    season_ids = []
    for competition in ("E", "U"):
        client = EuroleagueClient(competition)
        for year in years:
            print(
                f"pulling {client.season_id(year)}"
                f"{' (games only)' if args.games_only else ''} ...",
                flush=True,
            )
            if args.games_only:
                pull_games(client, conn, year)
                n_box = pull_boxscores(client, conn, year)
                print(f"  box scores written/updated: {n_box}", flush=True)
            else:
                pull_season(client, conn, year)
            season_ids.append(client.season_id(year))
    conn.commit()

    # Games-only skips club/stats churn; still enforce minutes + nondecreasing rows.
    failures = run_gates(
        conn,
        season_ids=None if args.games_only else season_ids,
        baseline_path=db.DB_PATH,
    )
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)

    conn.close()
    db.promote(scratch)
    print(f"ok: pulled {', '.join(season_ids)}")


if __name__ == "__main__":
    main()
