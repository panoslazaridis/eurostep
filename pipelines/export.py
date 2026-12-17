"""DB -> data/exports/*.json, the only thing the site build reads.

Deterministic by construction: sorted keys, sorted lists, fixed formatting,
no timestamps in entity payloads. A pull that changed nothing produces
byte-identical entity exports, so `git diff --quiet -- data/exports` is the
commit gate (meta/freshness.json is the intentional exception).

Run: python -m pipelines.export
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from pathlib import Path

from pipelines.lib import db
from pipelines.lib.health import HEALTH_PATH, PIPELINES as HEALTH_PIPELINES
from pipelines.euroleague_pull import current_season_year

LEADER_CATEGORIES = ("pts", "reb", "ast", "pir")
LEADER_MIN_GAMES = 5
LEADER_TOP_N = 10

# Non-regular-season phases that may feed a future bracket UI. Never invent a champion.
PLAYOFF_PHASES = (
    "Play-In",
    "Playoffs",
    "Eighthfinals",
    "Quarterfinals",
    "Semifinals",
    "Final Four",
    "Finals",
    "Top 16",
)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1) + "\n")


def round1(value, digits: int = 1):
    return None if value is None else round(value, digits)


def make_game_id(row: dict) -> str:
    """Stable game id. Prefer season+gamecode (DB PK); else date/home/away."""
    season_id = row.get("season_id") or "UNK"
    gamecode = row.get("gamecode")
    if gamecode is not None:
        return f"{season_id}_{gamecode}"
    date = (row.get("utc_date") or "undated")[:10]
    home = row.get("home_team_id") or "UNK"
    away = row.get("away_team_id") or "UNK"
    return f"{season_id}_{date}_{home}_{away}"


def parse_health_table(path: Path = HEALTH_PATH) -> dict[str, str]:
    """Parse HEALTH.md pipeline table -> {pipeline: last_data_change}."""
    out = {name: "never" for name in HEALTH_PIPELINES}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        m = re.match(r"^\|\s*([a-z_]+)\s*\|\s*(.+?)\s*\|$", line)
        if not m or m.group(1) == "pipeline":
            continue
        name = m.group(1)
        if name in out:
            out[name] = m.group(2).strip()
    return out


def write_freshness(out_dir: Path) -> None:
    """data/exports/meta/freshness.json — last data change per pipeline + export time.

    Shape matches site getFreshness(): pipelines map (null when never) plus
    convenience aliases for footer copy (rosters/values/euroleague/injuries).
    """
    exported_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw = parse_health_table()

    def as_of(name: str) -> str | None:
        val = raw.get(name, "never")
        return None if val in ("never", "—", "-", "") else val

    pipelines = {name: as_of(name) for name in HEALTH_PIPELINES}
    write_json(
        out_dir / "meta" / "freshness.json",
        {
            "exported_at": exported_at,
            "pipelines": pipelines,
            "rosters": pipelines.get("rosters"),
            "values": pipelines.get("valuation"),
            "valuation": pipelines.get("valuation"),
            "euroleague": pipelines.get("euroleague"),
            "injuries": pipelines.get("injuries"),
        },
    )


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


def _inputs_summary(inputs: dict) -> dict:
    """Compact, UI-friendly slice of stored valuation inputs (not full dump)."""
    seasons = []
    for s in (inputs.get("seasons") or [])[:3]:
        seasons.append({
            "season_id": s.get("season_id"),
            "competition": s.get("competition"),
            "pir_per36": round1(s.get("pir_per36"), 2),
            "minutes": round1(s.get("minutes"), 1),
            "minutes_share": round1(s.get("minutes_share"), 3),
        })
    return {
        "age": inputs.get("age"),
        "position": inputs.get("position"),
        "nba_career_minutes": round1(inputs.get("nba_career_minutes"), 1),
        "seasons": seasons,
    }


def latest_valuation(conn, player_id: str) -> dict | None:
    row = conn.execute(
        """SELECT valuation_date, value_eur, value_low, value_high, model_version, inputs_json
           FROM valuations WHERE player_id = ?
           ORDER BY valuation_date DESC, model_version DESC LIMIT 1""",
        (player_id,),
    ).fetchone()
    if not row:
        return None
    out = {
        "date": row["valuation_date"],
        "value_eur": row["value_eur"],
        "low": row["value_low"],
        "high": row["value_high"],
        "model_version": row["model_version"],
        "provenance": "model",
    }
    raw = row["inputs_json"]
    if raw:
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            payload = {}
        factors = payload.get("factors")
        if factors:
            out["factors"] = factors
        inputs = payload.get("inputs")
        if inputs:
            out["inputs"] = _inputs_summary(inputs)
    return out


def claim_sources(rows: list) -> list[dict]:
    """Deduped [{source_outlet, source_url}] from claim rows, sorted for determinism."""
    seen: set[str] = set()
    sources = []
    for r in sorted(rows, key=lambda x: (x["source_outlet"] or "", x["source_url"] or "")):
        url = r["source_url"] or ""
        if not url or url in seen:
            continue
        seen.add(url)
        sources.append({"source_outlet": r["source_outlet"], "source_url": url})
    return sources


def game_entry(r, teams: dict) -> dict:
    row = dict(r)
    gid = make_game_id(row)
    return {
        "id": gid,
        "game_id": gid,
        "season_id": row["season_id"],
        "gamecode": row["gamecode"],
        "round": row["round"],
        "phase": row.get("phase"),
        "utc_date": row["utc_date"],
        "home_team_id": row["home_team_id"],
        "home": teams.get(row["home_team_id"], {}).get("name"),
        "away_team_id": row["away_team_id"],
        "away": teams.get(row["away_team_id"], {}).get("name"),
        "home_score": row["home_score"],
        "away_score": row["away_score"],
        "played": bool(row["played"]),
    }


def build_playoffs(conn, season_id: str, teams: dict) -> dict:
    """Schema hook for bracket UI. Empty when pull has no postseason games yet."""
    rows = [
        dict(r)
        for r in conn.execute(
            """SELECT * FROM games
               WHERE season_id = ? AND phase IS NOT NULL AND phase != 'Regular Season'
               ORDER BY utc_date IS NULL, utc_date, gamecode""",
            (season_id,),
        )
    ]
    if not rows:
        return {
            "status": "unavailable",
            "note": "Playoff bracket not yet available for this season; no champion is inferred.",
            "rounds": [],
            "champion_team_id": None,
        }

    by_phase: dict[str, list] = {}
    for r in rows:
        by_phase.setdefault(r["phase"] or "Unknown", []).append(game_entry(r, teams))

    # Preserve a stable, meaningful order; unknown phases append alphabetically.
    ordered_phases = [p for p in PLAYOFF_PHASES if p in by_phase]
    ordered_phases += sorted(p for p in by_phase if p not in PLAYOFF_PHASES)

    return {
        "status": "partial",
        "note": "Postseason games listed by phase when present; champion is never inferred.",
        "rounds": [
            {"phase": phase, "games": by_phase[phase]}
            for phase in ordered_phases
        ],
        "champion_team_id": None,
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
        claim_rows = [
            dict(r)
            for r in conn.execute(
                """SELECT * FROM claims WHERE player_id = ?
                   ORDER BY published_at DESC LIMIT 20""",
                (player_id,),
            )
        ]
        # Dual-source enrichment: for each claim, attach sibling outlets
        # (same player + claim_type within the exported window).
        by_type: dict[str, list] = {}
        for r in claim_rows:
            by_type.setdefault(r["claim_type"], []).append(r)
        player_claims = []
        for r in claim_rows:
            sources = claim_sources(by_type.get(r["claim_type"], [r]))
            player_claims.append({
                "claim_type": r["claim_type"],
                "summary": r["summary"],
                "status": r["status"],
                "source_outlet": r["source_outlet"],
                "source_url": r["source_url"],
                "sources": sources,
                "published_at": r["published_at"],
                "confidence": r["confidence"],
                "trending": bool(r["trending"]),
            })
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

    # --- home page feeds --------------------------------------------------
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
            write_json(
                season_dir / f"{r['gamecode']}.json",
                {**meta, "boxscore": json.loads(r["payload"])},
            )

    # Keep the full current-season window (from 1 July), not just 90 days —
    # summer + in-season arrivals/departures all belong on The Market.
    season_floor = f"{current_year}-07-01"
    write_json(out / "movements.json", [
        movement_entry(dict(r), teams, players)
        for r in conn.execute(
            """SELECT * FROM movements
               WHERE date_detected >= ?
               ORDER BY date_detected DESC, movement_id LIMIT 1000""",
            (season_floor,),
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
    # Rumour feed: one row per article (not collapsed to one per player),
    # so competing reports (e.g. Dorsey→PAOK + Olympiacos denial) both show.
    # Sibling outlets for the same player still attach on `sources`.
    trending_rows = [
        dict(r)
        for r in conn.execute(
            """SELECT c.*, p.full_name AS player
               FROM claims c JOIN players p ON p.player_id = c.player_id
               WHERE c.trending = 1
               ORDER BY c.published_at DESC, c.confidence DESC"""
        )
    ]
    by_player_all: dict[str, list] = {}
    for r in trending_rows:
        by_player_all.setdefault(r["player_id"], []).append(r)

    trending_claims = []
    seen_urls: set[str] = set()
    seen_story: set[tuple[str, str]] = set()  # (player_id, summary) across mirror URLs
    for r in trending_rows:
        url = r["source_url"] or ""
        if url in seen_urls:
            continue
        story_key = (r["player_id"], (r["summary"] or "").strip().lower())
        if story_key in seen_story:
            continue
        seen_urls.add(url)
        seen_story.add(story_key)
        siblings = by_player_all.get(r["player_id"], [r])
        sources = claim_sources(siblings)
        trending_claims.append({
            "player_id": r["player_id"],
            "player": r["player"],
            "claim_type": r["claim_type"],
            "summary": r["summary"],
            "status": r["status"],
            "source_outlet": r["source_outlet"],
            "source_url": r["source_url"],
            "sources": sources,
            "published_at": r["published_at"],
            "confidence": r["confidence"],
            "outlet_count": len(sources),
        })
    trending_claims = trending_claims[:80]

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

    write_freshness(out)

    print(f"ok: exports written to {out} (current season year {current_year})")


if __name__ == "__main__":
    main()
