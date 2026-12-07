"""DB -> data/exports/*.json, the only thing the site build reads.

Deterministic by construction: sorted keys, sorted lists, fixed formatting,
no timestamps in payloads. A pull that changed nothing produces
byte-identical exports, so `git diff --quiet -- data/exports` is the
commit gate.

Run: python -m pipelines.export
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from pipelines.lib import db
from pipelines.euroleague_pull import current_season_year

LEADER_CATEGORIES = ("pts", "reb", "ast", "pir")
LEADER_MIN_GAMES = 5
LEADER_TOP_N = 10


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1) + "\n")


def round1(value, digits: int = 1):
    return None if value is None else round(value, digits)


def per_game(row: dict) -> dict:
    games = row["games"] or 0
    if not games:
        return {}
    return {
        stat: round1(row[stat] / games)
        for stat in ("minutes", "pts", "reb", "ast", "stl", "blk", "tov", "pir")
        if row[stat] is not None
    }


def per36(row: dict) -> dict:
    minutes = row["minutes"] or 0
    if minutes < 1:
        return {}
    return {
        stat: round1(row[stat] * 36 / minutes)
        for stat in ("pts", "reb", "ast", "stl", "blk", "tov", "pir")
        if row[stat] is not None
    }


def shooting(row: dict) -> dict:
    out = {}
    for label, made, att in (("fg2", "fg2m", "fg2a"), ("fg3", "fg3m", "fg3a"), ("ft", "ftm", "fta")):
        if row[att]:
            out[f"{label}_pct"] = round1(100 * row[made] / row[att])
    return out


def season_stat_entry(row: dict, seasons: dict, teams: dict) -> dict:
    season = seasons[row["season_id"]]
    return {
        "season_id": row["season_id"],
        "competition": season["competition"],
        "label": season["label"],
        "start_year": season["start_year"],
        "team_id": row["team_id"],
        "team": teams.get(row["team_id"], {}).get("name"),
        "source": "nba" if row["source"] == "nba" else "euroleague",
        "provenance": "official",
        "games": row["games"],
        "games_started": row["games_started"],
        "minutes": round1(row["minutes"]),
        "totals": {
            stat: round1(row[stat], 0)
            for stat in ("pts", "reb", "ast", "stl", "blk", "tov", "pir")
            if row[stat] is not None
        },
        "per_game": per_game(row),
        "per36": per36(row),
        **shooting(row),
    }


def latest_valuation(conn, player_id: str) -> dict | None:
    row = conn.execute(
        """SELECT valuation_date, value_eur, value_low, value_high, model_version
           FROM valuations WHERE player_id = ?
           ORDER BY valuation_date DESC, model_version DESC LIMIT 1""",
        (player_id,),
    ).fetchone()
    if not row:
        return None
    return {
        "date": row["valuation_date"],
        "value_eur": row["value_eur"],
        "low": row["value_low"],
        "high": row["value_high"],
        "model_version": row["model_version"],
        "provenance": "model",
    }


def movement_entry(row: dict, teams: dict, players: dict) -> dict:
    return {
        "player_id": row["player_id"],
        "player": players.get(row["player_id"], {}).get("full_name"),
        "date": row["date_detected"],
        "season_id": row["season_id"],
        "type": row["movement_type"],
        "status": row["status"],
        "provenance": "derived",
        "from_team_id": row["from_team_id"],
        "from": teams.get(row["from_team_id"], {}).get("name") or row["from_label"],
        "to_team_id": row["to_team_id"],
        "to": teams.get(row["to_team_id"], {}).get("name"),
        "low_confidence": bool(row["low_confidence"]),
        "fee_eur": row["fee_eur"],
        "salary_eur": row["salary_eur"],
        "contract_years": row["contract_years"],
        "source_url": row["source_url"],
    }


def main() -> None:
    conn = db.connect()
    db.migrate(conn)
    out = db.EXPORTS_DIR

    seasons = {r["season_id"]: dict(r) for r in conn.execute("SELECT * FROM seasons")}
    teams = {r["team_id"]: dict(r) for r in conn.execute("SELECT * FROM teams")}
    players = {r["player_id"]: dict(r) for r in conn.execute("SELECT * FROM players")}
    all_stats = [dict(r) for r in conn.execute("SELECT * FROM player_season_stats")]
    all_movements = [
        dict(r) for r in conn.execute("SELECT * FROM movements ORDER BY date_detected DESC, movement_id")
    ]

    stats_by_player: dict[str, list] = {}
    for row in all_stats:
        stats_by_player.setdefault(row["player_id"], []).append(row)

    # Rebuild sharded dirs from scratch so removed entities leave no orphans.
    for shard in ("players", "teams", "competitions", "index"):
        shutil.rmtree(out / shard, ignore_errors=True)

    write_json(out / "seasons.json", sorted(seasons.values(), key=lambda s: s["season_id"]))

    # --- players ---------------------------------------------------------
    def sort_key(entry):
        return (entry["start_year"], entry["competition"], entry["season_id"])

    def latest_team(player_id: str):
        rows = [r for r in stats_by_player.get(player_id, []) if r["source"] == "euroleague"]
        if not rows:
            return None
        rows.sort(key=lambda r: seasons[r["season_id"]]["start_year"])
        return rows[-1]["team_id"]

    player_index = []
    for player_id, player in players.items():
        stat_entries = sorted(
            (season_stat_entry(r, seasons, teams) for r in stats_by_player.get(player_id, [])),
            key=sort_key,
        )
        team_id = latest_team(player_id)
        movements = [
            movement_entry(dict(r), teams, players)
            for r in conn.execute(
                "SELECT * FROM movements WHERE player_id = ? ORDER BY date_detected DESC, movement_id",
                (player_id,),
            )
        ]
        valuation_history = [
            {
                "date": r["valuation_date"],
                "value_eur": r["value_eur"],
                "low": r["value_low"],
                "high": r["value_high"],
                "model_version": r["model_version"],
            }
            for r in conn.execute(
                "SELECT * FROM valuations WHERE player_id = ? ORDER BY valuation_date, model_version",
                (player_id,),
            )
        ]
        # Latest injury status only (GDPR-minimal: status, never medical detail).
        injury = conn.execute(
            """SELECT as_of, status, provenance, source_url, source_outlet, round, season_id
               FROM injury_status WHERE player_id = ?
               ORDER BY as_of DESC LIMIT 1""",
            (player_id,),
        ).fetchone()
        contract = conn.execute(
            """SELECT contract_end_year, announced_on, provenance, source_url, source_outlet, confidence
               FROM contracts WHERE player_id = ?
               ORDER BY contract_end_year DESC, confidence DESC LIMIT 1""",
            (player_id,),
        ).fetchone()
        player_claims = [
            {
                "claim_type": r["claim_type"],
                "summary": r["summary"],
                "status": r["status"],
                "source_outlet": r["source_outlet"],
                "source_url": r["source_url"],
                "published_at": r["published_at"],
                "confidence": r["confidence"],
                "trending": bool(r["trending"]),
            }
            for r in conn.execute(
                """SELECT * FROM claims WHERE player_id = ?
                   ORDER BY published_at DESC LIMIT 20""",
                (player_id,),
            )
        ]
        write_json(out / "players" / f"{player_id}.json", {
            "id": player_id,
            "name": player["full_name"],
            "birth_date": player["birth_date"],
            "country": player["country"],
            "position": player["position"],
            "height_cm": player["height_cm"],
            "team_id": team_id,
            "team": teams.get(team_id, {}).get("name"),
            "nba_person_id": player["nba_person_id"],
            "seasons": stat_entries,
            "movements": movements,
            "valuation": latest_valuation(conn, player_id),
            "valuation_history": valuation_history,
            "availability": dict(injury) if injury else None,
            "contract": dict(contract) if contract else None,
            "claims": player_claims,
        })
        player_index.append({
            "id": player_id,
            "name": player["full_name"],
            "team_id": team_id,
            "team": teams.get(team_id, {}).get("name"),
            "position": player["position"],
            "country": player["country"],
            "valuation": latest_valuation(conn, player_id),
        })
    write_json(out / "index" / "players.json", sorted(player_index, key=lambda p: p["id"]))

    # --- teams -----------------------------------------------------------
    current_year = current_season_year()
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
                if latest_team(pid) == team_id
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
        write_json(out / "teams" / f"{team_id}.json", {
            "id": team_id,
            "name": team["name"],
            "short_code": team["short_code"],
            "season_ids": season_ids,
            "roster": roster,
            "roster_source": roster_source,
            "movements": ins_outs,
        })
    write_json(out / "index" / "teams.json", sorted(
        (
            {"id": t["team_id"], "name": t["name"], "short_code": t["short_code"]}
            for t in teams.values()
        ),
        key=lambda t: t["id"],
    ))

    # --- competitions ----------------------------------------------------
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
        def game_entry(r) -> dict:
            return {
                "season_id": r["season_id"],
                "gamecode": r["gamecode"],
                "round": r["round"],
                "utc_date": r["utc_date"],
                "home_team_id": r["home_team_id"],
                "home": teams.get(r["home_team_id"], {}).get("name"),
                "away_team_id": r["away_team_id"],
                "away": teams.get(r["away_team_id"], {}).get("name"),
                "home_score": r["home_score"],
                "away_score": r["away_score"],
                "played": bool(r["played"]),
            }

        # Full season slate for League / Historical views (cap keeps JSON lean).
        season_games = [
            game_entry(r)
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
        })

    # --- teams by estimated roster value (current-season clubs) ----------
    team_values = []
    for team_id, team in teams.items():
        # Prefer current-season snapshot roster when present.
        roster_ids = [
            r["player_id"]
            for r in conn.execute(
                """SELECT player_id FROM roster_snapshots
                   WHERE team_id = ? AND season_id IN (?, ?)
                   AND snapshot_date = (
                     SELECT MAX(snapshot_date) FROM roster_snapshots
                     WHERE team_id = ? AND season_id IN (?, ?)
                   )""",
                (team_id, f"E{current_year}", f"U{current_year}",
                 team_id, f"E{current_year}", f"U{current_year}"),
            )
        ]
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
            "competitions": sorted(set(comps)),
            "roster_size": len(roster_ids),
            "valued_players": len(valued),
            "roster_value_eur": total,
            "roster_value_low": int(total * 0.85) if total else 0,
            "roster_value_high": int(total * 1.15) if total else 0,
        })
    team_values.sort(key=lambda t: -t["roster_value_eur"])
    write_json(out / "teams_value.json", team_values)

    # --- home page feeds --------------------------------------------------
    recent = [
        {
            "season_id": r["season_id"],
            "gamecode": r["gamecode"],
            "round": r["round"],
            "utc_date": r["utc_date"],
            "home_team_id": r["home_team_id"],
            "home": teams.get(r["home_team_id"], {}).get("name"),
            "away_team_id": r["away_team_id"],
            "away": teams.get(r["away_team_id"], {}).get("name"),
            "home_score": r["home_score"],
            "away_score": r["away_score"],
            "played": bool(r["played"]),
        }
        for r in conn.execute(
            """SELECT * FROM (
                 SELECT * FROM games WHERE played = 1 ORDER BY utc_date DESC LIMIT 10
               )
               UNION ALL
               SELECT * FROM (
                 SELECT * FROM games WHERE played = 0 AND utc_date >= date('now')
                 ORDER BY utc_date ASC LIMIT 10
               )"""
        )
    ]
    write_json(out / "games_recent.json", recent)

    write_json(out / "movements.json", [
        movement_entry(dict(r), teams, players)
        for r in conn.execute(
            """SELECT * FROM movements
               WHERE date_detected >= date('now', '-90 days')
               ORDER BY date_detected DESC, movement_id LIMIT 500"""
        )
    ])

    # Risers & fallers: latest value vs the closest valuation ~90 days back
    # (same model version, so a recalibration never fakes a market move).
    def trend(player_id: str, latest: dict) -> float | None:
        row = conn.execute(
            """SELECT value_eur FROM valuations
               WHERE player_id = ? AND model_version = ?
                 AND valuation_date <= date(?, '-90 days')
               ORDER BY valuation_date DESC LIMIT 1""",
            (player_id, latest["model_version"], latest["date"]),
        ).fetchone()
        if not row or not row["value_eur"]:
            return None
        return round(100 * (latest["value_eur"] - row["value_eur"]) / row["value_eur"], 1)

    values = []
    for p in (q for q in player_index if q["valuation"]):
        change = trend(p["id"], p["valuation"])
        values.append({**p, "change_90d_pct": change})
    values.sort(key=lambda p: -p["valuation"]["value_eur"])
    movers = sorted(
        (p for p in values if p["change_90d_pct"] is not None),
        key=lambda p: p["change_90d_pct"],
    )
    # Trending claims (two-source gated in claims_pull)
    trending_claims = []
    for r in conn.execute(
        """SELECT c.*, p.full_name AS player
           FROM claims c JOIN players p ON p.player_id = c.player_id
           WHERE c.trending = 1
           ORDER BY c.confidence DESC, c.published_at DESC LIMIT 40"""
    ):
        trending_claims.append({
            "player_id": r["player_id"],
            "player": r["player"],
            "claim_type": r["claim_type"],
            "summary": r["summary"],
            "status": r["status"],
            "source_outlet": r["source_outlet"],
            "source_url": r["source_url"],
            "published_at": r["published_at"],
            "confidence": r["confidence"],
        })

    write_json(out / "market.json", {
        "values": values[:200],
        "risers": [p for p in reversed(movers) if p["change_90d_pct"] > 0][:10],
        "fallers": [p for p in movers if p["change_90d_pct"] < 0][:10],
        "trending": trending_claims,
    })

    # Current availability board (status only)
    availability = [
        {
            "player_id": r["player_id"],
            "player": players.get(r["player_id"], {}).get("full_name"),
            "team_id": latest_team(r["player_id"]),
            "team": teams.get(latest_team(r["player_id"]), {}).get("name"),
            "status": r["status"],
            "as_of": r["as_of"],
            "round": r["round"],
            "provenance": r["provenance"],
            "source_url": r["source_url"],
            "source_outlet": r["source_outlet"],
        }
        for r in conn.execute(
            """SELECT i.* FROM injury_status i
               INNER JOIN (
                 SELECT player_id, MAX(as_of) AS as_of FROM injury_status GROUP BY player_id
               ) latest ON latest.player_id = i.player_id AND latest.as_of = i.as_of
               WHERE i.status IN ('out', 'questionable')
               ORDER BY i.status, i.as_of DESC"""
        )
    ]
    write_json(out / "availability.json", availability)

    print(f"ok: exports written to {out} (current season year {current_year})")


if __name__ == "__main__":
    main()
