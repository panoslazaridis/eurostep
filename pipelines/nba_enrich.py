"""Pipeline C — NBA career enrichment (weekly).

python -m pipelines.nba_enrich

Attaches NBA career seasons to EL/EC players. Allowed to fail indefinitely
without affecting anything else: network trouble aborts quietly with exit 0
and the next weekly run retries.

Cost control:
- Candidate names come from nba_api's static player list (no network), so
  players whose name never appears in NBA history resolve to 'no_match'
  for free. Only name collisions cost requests (birth-date confirmation).
- 1 request / 2 seconds with exponential backoff; NBA_PROXY_URL honoured.
- A finished career is fetched once and never again; only players whose
  latest NBA season is recent get refreshed.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import time

from pipelines.lib import db
from pipelines.lib.identity import load_overrides, match_nba, normalize_name
from pipelines.lib.qa_gates import run_gates

RATE_LIMIT_SECONDS = 2.0
MAX_CONSECUTIVE_FAILURES = 3
REFRESH_IF_ACTIVE_SINCE_YEARS = 2

_last_call = 0.0


def throttled(fn, *args, **kwargs):
    global _last_call
    for attempt in range(3):
        wait = RATE_LIMIT_SECONDS - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            result = fn(*args, **kwargs)
            _last_call = time.monotonic()
            return result
        except Exception:
            _last_call = time.monotonic()
            if attempt == 2:
                raise
            time.sleep(2 ** (attempt + 2))


def nba_proxy() -> str | None:
    return os.environ.get("NBA_PROXY_URL") or None


def candidate_ids_by_name(full_name: str) -> list[dict]:
    """Static-list lookup — no network, no rate limit."""
    from nba_api.stats.static import players as static_players

    target = normalize_name(full_name)
    return [
        {"person_id": p["id"], "name": p["full_name"]}
        for p in static_players.get_players()
        if normalize_name(p["full_name"]) == target
    ]


def fetch_birth_date(person_id: int) -> str | None:
    from nba_api.stats.endpoints import commonplayerinfo

    info = throttled(
        commonplayerinfo.CommonPlayerInfo, player_id=person_id, proxy=nba_proxy(), timeout=30
    )
    rows = info.get_normalized_dict()["CommonPlayerInfo"]
    if not rows:
        return None
    birth = rows[0].get("BIRTHDATE") or ""
    return birth[:10] or None


def fetch_career(conn, player_id: str, person_id: int) -> int:
    """Fetch per-season NBA totals and upsert. Returns rows written."""
    from nba_api.stats.endpoints import playercareerstats

    career = throttled(
        playercareerstats.PlayerCareerStats, player_id=person_id, proxy=nba_proxy(), timeout=30
    )
    rows = career.get_normalized_dict()["SeasonTotalsRegularSeason"]
    for row in rows:
        start_year = int(row["SEASON_ID"][:4])
        season_id = f"N{start_year}"
        db.upsert(conn, "seasons", ["season_id"], {
            "season_id": season_id,
            "competition": "N",
            "start_year": start_year,
            "label": f"{start_year}-{str(start_year + 1)[2:]}",
        })
        fgm, fga = row.get("FGM") or 0, row.get("FGA") or 0
        fg3m, fg3a = row.get("FG3M") or 0, row.get("FG3A") or 0
        db.upsert(conn, "player_season_stats", ["player_id", "season_id", "source"], {
            "player_id": player_id,
            "season_id": season_id,
            "team_id": row.get("TEAM_ABBREVIATION"),
            "source": "nba",
            "games": row.get("GP"),
            "games_started": row.get("GS"),
            "minutes": row.get("MIN"),
            "pts": row.get("PTS"),
            "fg2m": fgm - fg3m,
            "fg2a": fga - fg3a,
            "fg3m": fg3m,
            "fg3a": fg3a,
            "ftm": row.get("FTM"),
            "fta": row.get("FTA"),
            "orb": row.get("OREB"),
            "drb": row.get("DREB"),
            "reb": row.get("REB"),
            "ast": row.get("AST"),
            "stl": row.get("STL"),
            "blk": row.get("BLK"),
            "tov": row.get("TOV"),
            "pf": row.get("PF"),
            "pir": None,  # PIR is a Euroleague stat; never faked for NBA rows
        })
        # NBA teams are labels only (no team pages); keep names resolvable
        abbrev = row.get("TEAM_ABBREVIATION")
        if abbrev:
            db.upsert(conn, "teams", ["team_id"], {
                "team_id": abbrev,
                "name": abbrev,
                "short_code": abbrev,
            })
    return len(rows)


def latest_nba_year(conn, player_id: str) -> int | None:
    row = conn.execute(
        """SELECT MAX(s.start_year) FROM player_season_stats pss
           JOIN seasons s ON s.season_id = pss.season_id
           WHERE pss.player_id = ? AND pss.source = 'nba'""",
        (player_id,),
    ).fetchone()
    return row[0]


def main() -> None:
    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)

    overrides, blocklist = load_overrides()
    consecutive_failures = 0
    attempted = matched = refreshed = 0

    players = conn.execute(
        """SELECT player_id, full_name, birth_date, nba_person_id, nba_match_status
           FROM players ORDER BY player_id"""
    ).fetchall()

    try:
        # Pass 1 — everything that needs no network: overrides, blocklist,
        # and static-list misses. Even a total NBA.com block can't stop this.
        needs_network: list[tuple] = []
        for player in players:
            player_id = player["player_id"]

            if player_id in blocklist:
                if player["nba_match_status"] != "blocked":
                    conn.execute(
                        "UPDATE players SET nba_match_status='blocked', nba_person_id=NULL"
                        " WHERE player_id=?", (player_id,))
                continue

            if player_id in overrides:
                person_id = overrides[player_id]
                if person_id and player["nba_person_id"] != person_id:
                    conn.execute(
                        "UPDATE players SET nba_match_status='matched', nba_person_id=?"
                        " WHERE player_id=?", (person_id, player_id))
                    needs_network.append(("fetch_career", player, person_id, None))
                continue

            status = player["nba_match_status"]
            if status == "matched":
                # refresh only recently-active NBA careers
                last_year = latest_nba_year(conn, player_id)
                if last_year and dt.date.today().year - last_year <= REFRESH_IF_ACTIVE_SINCE_YEARS:
                    needs_network.append(("fetch_career", player, player["nba_person_id"], None))
                continue
            if status != "unattempted":
                continue  # no_match / ambiguous are final until overridden

            candidates = candidate_ids_by_name(player["full_name"])
            if not candidates:
                conn.execute(
                    "UPDATE players SET nba_match_status='no_match' WHERE player_id=?",
                    (player_id,))
                continue
            needs_network.append(("resolve", player, None, candidates))

        conn.commit()
        print(f"pass 1 done: {len(needs_network)} players need NBA.com lookups")

        # Pass 2 — network. Timeouts skip the player (retried next week);
        # only a sustained failure streak aborts the whole pass.
        for action, player, person_id, candidates in needs_network:
            player_id = player["player_id"]
            try:
                if action == "fetch_career":
                    fetch_career(conn, player_id, person_id)
                    refreshed += 1
                    consecutive_failures = 0
                    continue

                attempted += 1
                for c in candidates:
                    c["birth_date"] = fetch_birth_date(c["person_id"])
                consecutive_failures = 0
            except Exception as exc:
                consecutive_failures += 1
                print(f"warn: NBA lookup failed for {player_id}: {exc}", file=sys.stderr)
                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    raise
                continue

            result, person_id = match_nba(
                player["full_name"], player["birth_date"], candidates)
            conn.execute(
                "UPDATE players SET nba_match_status=?, nba_person_id=? WHERE player_id=?",
                (result, person_id, player_id))
            if result == "matched" and person_id:
                fetch_career(conn, player_id, person_id)
                matched += 1
            elif result == "ambiguous":
                print(f"note: ambiguous NBA match for {player_id} "
                      f"({player['full_name']}) — add to overrides", file=sys.stderr)

        _finish(conn, scratch)
        print(f"ok: nba enrichment — {attempted} lookups, {matched} matched, {refreshed} refreshed")
    except Exception as exc:
        # Allowed to fail indefinitely: abort quietly, keep whatever valid
        # progress was made (upserts are idempotent; each career write is
        # self-contained), retry next week. Exit 0 — nobody gets paged.
        print(f"nba enrichment aborted (will retry next run): {exc}", file=sys.stderr)
        _finish(conn, scratch)


def _finish(conn, scratch) -> None:
    """Commit and promote — but never past a failing QA gate."""
    conn.commit()
    failures = run_gates(conn, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        conn.close()
        sys.exit(1)
    conn.close()
    db.promote(scratch)


if __name__ == "__main__":
    main()
