"""Copy birth country from the people feed. Does not write movements.

python -m pipelines.birth_country_pull
"""
from __future__ import annotations

from pipelines.euroleague_pull import current_season_year
from pipelines.lib import db
from pipelines.lib.euroleague_client import EuroleagueClient


def main() -> None:
    conn = db.connect()
    db.migrate(conn)
    year = current_season_year()
    updated = 0
    for competition in ("E", "U"):
        client = EuroleagueClient(competition)
        season_id = f"{competition}{year}"
        clubs = [
            row["team_id"]
            for row in conn.execute(
                "SELECT team_id FROM team_seasons WHERE season_id = ?", (season_id,)
            )
        ]
        for club in clubs:
            for entry in client.get_people(year, club):
                if entry.get("type") != "J":
                    continue
                person = entry.get("person") or {}
                code = person.get("code")
                birth = (person.get("birthCountry") or {}).get("name")
                if not code or not birth:
                    continue
                cur = conn.execute(
                    "UPDATE players SET birth_country = ? WHERE player_id = ?",
                    (birth, code),
                )
                updated += cur.rowcount
    conn.commit()
    conn.close()
    print(f"ok: birth country updated on {updated} player rows")


if __name__ == "__main__":
    main()
