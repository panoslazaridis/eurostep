"""Shared export shaping. File formats stay the same."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from pipelines.lib.health import HEALTH_PATH, PIPELINES as HEALTH_PIPELINES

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


def claim_entry(row: dict, sources: list[dict], *, market: bool) -> dict:
    """One exported claim. Player files and the market feed share the core fields."""
    entry = {
        "claim_type": row["claim_type"],
        "summary": row["summary"],
        "status": row["status"],
        "source_outlet": row["source_outlet"],
        "source_url": row["source_url"],
        "sources": sources,
        "published_at": row["published_at"],
        "confidence": row["confidence"],
    }
    if market:
        entry["player_id"] = row["player_id"]
        entry["player"] = row["player"]
        entry["outlet_count"] = len(sources)
    else:
        entry["trending"] = bool(row["trending"])
    return entry



def latest_team(player_id: str, stats_by_player: dict, seasons: dict):
    """Club on the latest EuroLeague/EuroCup stats row."""
    rows = [r for r in stats_by_player.get(player_id, []) if r["source"] == "euroleague"]
    if not rows:
        return None
    rows.sort(key=lambda r: (seasons[r["season_id"]]["start_year"], r["season_id"]))
    return rows[-1]["team_id"]


def current_club_map(conn, stats_by_player: dict, seasons: dict, current_year: int) -> dict[str, str | None]:
    """Current club for every player, using the shared roster rule."""
    from pipelines.lib.current_club import current_club

    season_ids = (f"E{current_year}", f"U{current_year}")
    latest = {}
    for season_id in season_ids:
        latest[season_id] = conn.execute(
            "SELECT MAX(snapshot_date) FROM roster_snapshots WHERE season_id = ?",
            (season_id,),
        ).fetchone()[0]
    rosters: dict[str, list[tuple[str, str]]] = {}
    for season_id, snapshot_date in latest.items():
        if not snapshot_date:
            continue
        for row in conn.execute(
            """SELECT player_id, team_id, snapshot_date FROM roster_snapshots
               WHERE season_id = ? AND snapshot_date = ? AND active = 1""",
            (season_id, snapshot_date),
        ):
            rosters.setdefault(row["player_id"], []).append((row["team_id"], row["snapshot_date"]))
    player_ids = set(stats_by_player) | set(rosters)
    return {
        player_id: current_club(
            rosters.get(player_id, []),
            latest_team(player_id, stats_by_player, seasons),
            player_id=player_id,
        )
        for player_id in player_ids
    }
