"""Team JSON and the team index."""
from __future__ import annotations

from pipelines.export.helpers import game_entry, latest_team, latest_valuation, movement_entry, write_json


def write_teams(conn, out, teams, players, stats_by_player, seasons):
    def club_of(player_id: str):
        return latest_team(player_id, stats_by_player, seasons)

    # Latest availability status per player (join onto roster entries below).
    availability_by_player = {
        r["player_id"]: {
            "status": r["status"],
            "as_of": r["as_of"],
            "provenance": r["provenance"],
            "source_url": r["source_url"],
            "source_outlet": r["source_outlet"],
            "round": r["round"],
        }
        for r in conn.execute(
            """SELECT i.* FROM injury_status i
               INNER JOIN (
                 SELECT player_id, MAX(as_of) AS as_of FROM injury_status GROUP BY player_id
               ) latest ON latest.player_id = i.player_id AND latest.as_of = i.as_of"""
        )
    }
    for team_id, team in teams.items():
        season_ids = [
            r["season_id"]
            for r in conn.execute(
                "SELECT season_id FROM team_seasons WHERE team_id = ? ORDER BY season_id", (team_id,)
            )
        ]
        # Roster = latest snapshot if present, else players whose most recent
        # stats season is this team's most recent stats season.
        snapshot_date = conn.execute(
            "SELECT MAX(snapshot_date) FROM roster_snapshots WHERE team_id = ?", (team_id,)
        ).fetchone()[0]
        if snapshot_date:
            roster_ids = [
                r["player_id"]
                for r in conn.execute(
                    """SELECT player_id FROM roster_snapshots
                       WHERE team_id = ? AND snapshot_date = ? AND active = 1
                       ORDER BY player_id""",
                    (team_id, snapshot_date),
                )
            ]
            roster_source = "roster_feed"
        else:
            roster_ids = sorted(
                pid for pid in stats_by_player
                if club_of(pid) == team_id
            )
            roster_source = "latest_season_stats"
        roster = [
            {
                "id": pid,
                "name": players[pid]["full_name"],
                "position": players[pid]["position"],
                "country": players[pid]["country"],
                "birth_date": players[pid]["birth_date"],
                "valuation": latest_valuation(conn, pid),
                "availability": availability_by_player.get(pid),
            }
            for pid in roster_ids if pid in players
        ]
        ins_outs = [
            movement_entry(dict(r), teams, players)
            for r in conn.execute(
                """SELECT * FROM movements
                   WHERE (from_team_id = ? OR to_team_id = ?)
                   ORDER BY date_detected DESC, movement_id LIMIT 50""",
                (team_id, team_id),
            )
        ]
        recent_team_games = [
            game_entry(r, teams)
            for r in conn.execute(
                """SELECT * FROM games
                   WHERE (home_team_id = ? OR away_team_id = ?) AND played = 1
                   ORDER BY utc_date DESC, gamecode DESC LIMIT 8""",
                (team_id, team_id),
            )
        ]
        upcoming_team_games = [
            game_entry(r, teams)
            for r in conn.execute(
                """SELECT * FROM games
                   WHERE (home_team_id = ? OR away_team_id = ?)
                     AND played = 0 AND utc_date >= date('now')
                   ORDER BY utc_date ASC, gamecode ASC LIMIT 8""",
                (team_id, team_id),
            )
        ]
        write_json(out / "teams" / f"{team_id}.json", {
            "id": team_id,
            "name": team["name"],
            "short_code": team["short_code"],
            "logo_url": team.get("logo_url"),
            "season_ids": season_ids,
            "roster": roster,
            "roster_source": roster_source,
            "movements": ins_outs,
            "recent_games": recent_team_games,
            "upcoming_games": upcoming_team_games,
        })
    write_json(out / "index" / "teams.json", sorted(
        (
            {
                "id": t["team_id"],
                "name": t["name"],
                "short_code": t["short_code"],
                "logo_url": t.get("logo_url"),
            }
            for t in teams.values()
        ),
        key=lambda t: t["id"],
    ))
