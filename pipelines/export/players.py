"""Player JSON and the player index."""
from __future__ import annotations

from pipelines.export.helpers import (
    claim_entry,
    claim_sources,
    latest_team,
    latest_valuation,
    movement_entry,
    season_stat_entry,
    write_json,
)


def write_players(conn, out, seasons, teams, players, stats_by_player):
    # --- players ---------------------------------------------------------
    def sort_key(entry):
        return (entry["start_year"], entry["competition"], entry["season_id"])

    def club_of(player_id: str):
        return latest_team(player_id, stats_by_player, seasons)

    player_index = []
    for player_id, player in players.items():
        stat_entries = sorted(
            (season_stat_entry(r, seasons, teams) for r in stats_by_player.get(player_id, [])),
            key=sort_key,
        )
        team_id = club_of(player_id)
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
            player_claims.append(claim_entry(r, sources, market=False))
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
    return player_index
