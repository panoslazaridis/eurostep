"""Write data/exports from the live database."""
from __future__ import annotations

import shutil

from pipelines.euroleague_pull import current_season_year
from pipelines.export.competitions import write_competitions
from pipelines.export.games import write_games
from pipelines.export.helpers import write_freshness, write_json
from pipelines.export.market import write_market
from pipelines.export.players import write_players
from pipelines.export.team_values import write_team_values
from pipelines.export.teams import write_teams
from pipelines.lib import db


def main() -> None:
    conn = db.connect()
    db.migrate(conn)
    out = db.EXPORTS_DIR

    seasons = {r["season_id"]: dict(r) for r in conn.execute("SELECT * FROM seasons")}
    teams = {r["team_id"]: dict(r) for r in conn.execute("SELECT * FROM teams")}
    players = {r["player_id"]: dict(r) for r in conn.execute("SELECT * FROM players")}
    all_stats = [dict(r) for r in conn.execute("SELECT * FROM player_season_stats")]

    stats_by_player: dict[str, list] = {}
    for row in all_stats:
        stats_by_player.setdefault(row["player_id"], []).append(row)

    # Rebuild sharded dirs from scratch so removed entities leave no orphans.
    for shard in ("players", "teams", "competitions", "index"):
        shutil.rmtree(out / shard, ignore_errors=True)

    write_json(out / "seasons.json", sorted(seasons.values(), key=lambda s: s["season_id"]))

    current_year = current_season_year()
    player_index = write_players(conn, out, seasons, teams, players, stats_by_player, current_year)
    write_teams(conn, out, teams, players, stats_by_player, seasons, current_year)
    write_competitions(conn, out, seasons, teams, players, all_stats)
    write_team_values(conn, out, teams, current_year)
    write_games(conn, out, teams, current_year)
    write_market(conn, out, teams, players, stats_by_player, seasons, player_index, current_year)
    write_freshness(out)

    print(f"ok: exports written to {out} (current season year {current_year})")
