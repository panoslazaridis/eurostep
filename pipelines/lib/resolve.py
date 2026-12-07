"""Resolve free-text person names to EuroLeague player_ids.

No human review: unresolved or ambiguous names are dropped (never guessed).
"""
from __future__ import annotations

import sqlite3

from pipelines.lib.identity import normalize_name


def build_name_index(conn: sqlite3.Connection) -> dict[str, list[str]]:
    idx: dict[str, list[str]] = {}
    for row in conn.execute("SELECT player_id, full_name FROM players"):
        key = normalize_name(row["full_name"])
        idx.setdefault(key, []).append(row["player_id"])
    return idx


def resolve_player(name: str, index: dict[str, list[str]]) -> str | None:
    """Exact normalised match only. Ambiguous → None."""
    key = normalize_name(name)
    if not key:
        return None
    hits = index.get(key, [])
    if len(hits) == 1:
        return hits[0]
    return None


def resolve_many(names: list[str], index: dict[str, list[str]]) -> dict[str, str]:
    out = {}
    for name in names:
        pid = resolve_player(name, index)
        if pid:
            out[name] = pid
    return out
