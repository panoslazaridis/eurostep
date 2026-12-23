"""People-feed bio upsert.

Callers keep their current name fallback. The EuroLeague pull preserves an
existing full name when the feed omits one. The roster pull writes the person
code in that case.
"""
from __future__ import annotations

from pipelines.lib import db


def _date_part(value: str | None) -> str | None:
    return value[:10] if value else None


def upsert_player_bio(conn, entry: dict, *, keep_existing_name: bool) -> str | None:
    if entry.get("type") != "J":
        return None
    person = entry.get("person") or {}
    code = person.get("code")
    if not code:
        return None
    if keep_existing_name:
        existing = conn.execute(
            "SELECT full_name FROM players WHERE player_id = ?", (code,)
        ).fetchone()
        full_name = person.get("name") or (existing and existing["full_name"]) or code
    else:
        full_name = person.get("name") or code
    db.upsert(conn, "players", ["player_id"], {
        "player_id": code,
        "full_name": full_name,
        "birth_date": _date_part(person.get("birthDate")),
        "country": (person.get("country") or {}).get("name"),
        "birth_country": (person.get("birthCountry") or {}).get("name"),
        "position": entry.get("positionName"),
        "height_cm": person.get("height") or None,
    })
    return code
