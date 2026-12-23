"""Recent games and current-season box scores."""
from __future__ import annotations

import json
import shutil

from pipelines.export.helpers import game_entry, write_json


def team_plus_minus(team_score: int | None, opponent_score: int | None) -> int | None:
    """Team +/- is the score margin, not the sum of player plus/minus."""
    if team_score is None or opponent_score is None:
        return None
    return int(team_score) - int(opponent_score)


def write_games(conn, out, teams, current_year):
    # Current EuroLeague + EuroCup only. Recent finals first, then upcoming tip-offs.
    # Compare on the date prefix so ISO `...Z` timestamps sort against date('now').
    e_id, u_id = f"E{current_year}", f"U{current_year}"
    recent_played = [
        game_entry(r, teams)
        for r in conn.execute(
            """SELECT * FROM games
               WHERE played = 1 AND season_id IN (?, ?)
               ORDER BY utc_date DESC, gamecode DESC
               LIMIT 12""",
            (e_id, u_id),
        )
    ]
    upcoming = [
        game_entry(r, teams)
        for r in conn.execute(
            """SELECT * FROM games
               WHERE played = 0 AND season_id IN (?, ?)
                 AND substr(utc_date, 1, 10) >= date('now')
               ORDER BY utc_date ASC, gamecode ASC
               LIMIT 12""",
            (e_id, u_id),
        )
    ]
    write_json(out / "games_recent.json", recent_played + upcoming)

    # --- per-game box scores (current season EL + EC) ---------------------
    games_out = out / "games"
    # Drop stale season folders we no longer export; keep only what we rewrite.
    if games_out.exists():
        for child in games_out.iterdir():
            if child.is_dir() and child.name not in (e_id, u_id):
                shutil.rmtree(child)
    for season_id in (e_id, u_id):
        season_dir = games_out / season_id
        if season_dir.exists():
            shutil.rmtree(season_dir)
        season_dir.mkdir(parents=True, exist_ok=True)
        game_meta = {
            r["gamecode"]: game_entry(r, teams)
            for r in conn.execute(
                "SELECT * FROM games WHERE season_id = ?", (season_id,)
            )
        }
        for r in conn.execute(
            "SELECT gamecode, payload FROM game_boxscores WHERE season_id = ?",
            (season_id,),
        ):
            meta = game_meta.get(r["gamecode"])
            if not meta:
                continue
            box = json.loads(r["payload"])
            if meta.get("played"):
                home_pm = team_plus_minus(meta.get("home_score"), meta.get("away_score"))
                away_pm = team_plus_minus(meta.get("away_score"), meta.get("home_score"))
                if box.get("home", {}).get("total") is not None and home_pm is not None:
                    box["home"]["total"]["pm"] = home_pm
                if box.get("away", {}).get("total") is not None and away_pm is not None:
                    box["away"]["total"]["pm"] = away_pm
            write_json(
                season_dir / f"{r['gamecode']}.json",
                {**meta, "boxscore": box},
            )
