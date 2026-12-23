"""Club identity.

A label resolves only through an alias list built from club codes and official
names. A phrase is an alias only when it belongs to exactly one club. Names
that do not resolve are left unresolved and logged. There is no fuzzy match.
"""
from __future__ import annotations

import re
import sys


def club_key(text: str | None) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return " ".join(cleaned.split())


def _phrases(name: str) -> list[str]:
    words = club_key(name).split()
    out = []
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            out.append(" ".join(words[start:end]))
    return out


def build_alias_index(clubs: list[dict]) -> dict[str, str]:
    """Map each unambiguous alias to one club id."""
    owners: dict[str, set[str]] = {}
    for club in clubs:
        team_id = club["team_id"]
        keys = {club_key(team_id), club_key(club.get("name"))}
        keys.update(_phrases(club.get("name") or ""))
        for key in keys:
            if not key:
                continue
            owners.setdefault(key, set()).add(team_id)
    return {key: next(iter(ids)) for key, ids in owners.items() if len(ids) == 1}


def resolve_club(label: str | None, index: dict[str, str], *, log_unknown: bool = False) -> str | None:
    key = club_key(label)
    if not key or key in {"--", "-"}:
        return None
    found = index.get(key)
    if found is None and log_unknown:
        print(f"unknown club: {label}", file=sys.stderr)
    return found


def same_club(
    last_team: str | None,
    club_name: str | None,
    club_code: str,
    index: dict[str, str] | None = None,
) -> bool:
    if index is None:
        index = build_alias_index([{"team_id": club_code, "name": club_name or club_code}])
    return resolve_club(last_team, index) == club_code
