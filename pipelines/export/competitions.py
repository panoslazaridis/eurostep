"""Competition season JSON."""
from __future__ import annotations

from pipelines.export.helpers import (
    LEADER_CATEGORIES,
    LEADER_MIN_GAMES,
    LEADER_TOP_N,
    build_playoffs,
    game_entry,
    round1,
    write_json,
)


def write_competitions(conn, out, seasons, teams, players, all_stats):
    for season_id, season in seasons.items():
        if season["competition"] not in ("E", "U"):
            continue
        last_round = conn.execute(
            "SELECT MAX(round) FROM standings WHERE season_id = ?", (season_id,)
        ).fetchone()[0]
        standings = [
            {
                "position": r["position"],
                "group": r["group_name"],
                "team_id": r["team_id"],
                "team": teams.get(r["team_id"], {}).get("name"),
                "games": r["games_played"],
                "wins": r["wins"],
                "losses": r["losses"],
                "points_for": r["points_for"],
                "points_against": r["points_against"],
            }
            for r in conn.execute(
                """SELECT * FROM standings WHERE season_id = ? AND round = ?
                   ORDER BY group_name, position""",
                (season_id, last_round),
            )
        ] if last_round else []

        season_stats = [
            r for r in all_stats
            if r["season_id"] == season_id and (r["games"] or 0) >= LEADER_MIN_GAMES
        ]
        leaders = {}
        for category in LEADER_CATEGORIES:
            ranked = sorted(
                season_stats,
                key=lambda r: (r[category] or 0) / r["games"],
                reverse=True,
            )[:LEADER_TOP_N]
            leaders[category] = [
                {
                    "player_id": r["player_id"],
                    "player": players.get(r["player_id"], {}).get("full_name"),
                    "team_id": r["team_id"],
                    "team": teams.get(r["team_id"], {}).get("name"),
                    "value": round1((r[category] or 0) / r["games"]),
                    "games": r["games"],
                }
                for r in ranked
            ]
        # Full season slate for League / Historical views (cap keeps JSON lean).
        season_games = [
            game_entry(r, teams)
            for r in conn.execute(
                """SELECT * FROM games WHERE season_id = ?
                   ORDER BY utc_date IS NULL, utc_date, gamecode""",
                (season_id,),
            )
        ]
        write_json(out / "competitions" / season["competition"] / f"{season_id}.json", {
            "season_id": season_id,
            "competition": season["competition"],
            "label": season["label"],
            "standings_round": last_round,
            "standings": standings,
            "leaders": leaders,
            "games": season_games,
            # Empty/partial until brackets exist — UI can branch on status.
            "playoffs": build_playoffs(conn, season_id, teams),
        })
