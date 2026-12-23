"""Current-season club value totals."""
from __future__ import annotations

from pipelines.export.helpers import current_club_map, latest_valuation, write_json


def write_team_values(conn, out, teams, current_year):
    seasons = {r["season_id"]: dict(r) for r in conn.execute("SELECT * FROM seasons")}
    stats_by_player: dict[str, list] = {}
    for row in conn.execute("SELECT * FROM player_season_stats"):
        stats_by_player.setdefault(row["player_id"], []).append(dict(row))
    clubs = current_club_map(conn, stats_by_player, seasons, current_year)
    team_values = []
    for team_id, team in teams.items():
        roster_ids = sorted(pid for pid, club in clubs.items() if club == team_id)
        if not roster_ids:
            continue
        vals = [latest_valuation(conn, pid) for pid in roster_ids]
        valued = [v for v in vals if v]
        total = sum(v["value_eur"] for v in valued)
        comps = [
            r["season_id"][0]
            for r in conn.execute(
                """SELECT DISTINCT season_id FROM roster_snapshots
                   WHERE team_id = ? AND season_id IN (?, ?)""",
                (team_id, f"E{current_year}", f"U{current_year}"),
            )
        ]
        team_values.append({
            "id": team_id,
            "name": team["name"],
            "short_code": team["short_code"],
            "logo_url": team.get("logo_url"),
            "competitions": sorted(set(comps)),
            "roster_size": len(roster_ids),
            "valued_players": len(valued),
            "roster_value_eur": total,
            "roster_value_low": int(total * 0.85) if total else 0,
            "roster_value_high": int(total * 1.15) if total else 0,
        })
    team_values.sort(key=lambda t: -t["roster_value_eur"])
    write_json(out / "teams_value.json", team_values)
