"""Movements, market board, and availability."""
from __future__ import annotations

from pipelines.export.helpers import (
    claim_entry,
    claim_sources,
    current_club_map,
    movement_entry,
    write_json,
)
from pipelines.lib.claim_parse import group_rumour_claims


def write_market(conn, out, teams, players, stats_by_player, seasons, player_index, current_year):
    clubs = current_club_map(conn, stats_by_player, seasons, current_year)

    def club_of(player_id: str):
        return clubs.get(player_id)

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
            """SELECT value_eur, valuation_date FROM valuations
               WHERE player_id = ? AND model_version = ?
                 AND valuation_date <= date(?, '-90 days')
               ORDER BY valuation_date DESC LIMIT 1""",
            (player_id, latest["model_version"], latest["date"]),
        ).fetchone()
        if not row or not row["value_eur"]:
            return None
        return {
            "pct": round(100 * (latest["value_eur"] - row["value_eur"]) / row["value_eur"], 1),
            "compared_to": row["valuation_date"],
        }

    values = []
    for p in (q for q in player_index if q["valuation"]):
        change = trend(p["id"], p["valuation"])
        values.append({
            **p,
            "change_90d_pct": None if change is None else change["pct"],
            "change_90d_date": None if change is None else change["compared_to"],
        })
    values.sort(key=lambda p: -p["valuation"]["value_eur"])
    movers = sorted(
        (p for p in values if p["change_90d_pct"] is not None),
        key=lambda p: p["change_90d_pct"],
    )
    # Rumour feed: one item per player and claim type, with that story's sources.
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

    club_rows = [{"team_id": team_id, "name": team["name"]} for team_id, team in teams.items()]
    trending_claims = []
    for rows in group_rumour_claims(trending_rows, club_rows):
        primary = rows[0]
        trending_claims.append(claim_entry(primary, claim_sources(rows), market=True))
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
            "team_id": club_of(r["player_id"]),
            "team": teams.get(club_of(r["player_id"]), {}).get("name"),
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

