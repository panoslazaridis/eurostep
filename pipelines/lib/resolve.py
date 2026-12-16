"""Resolve free-text person names to EuroLeague player_ids.

No human review: unresolved or ambiguous names are dropped (never guessed).
Exact full-name match first; unique surname among current EL/EC roster players
is an allowed fallback (still unique → never pick among multiples).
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


def build_scan_phrases(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Longest-first (normalized_full_name, player_id) for unique names only.

    Prefer players seen on EL/EC rosters or season stats so fringe DB noise
    does not hijack common surnames in headlines.
    """
    rows = conn.execute(
        """SELECT p.player_id, p.full_name
           FROM players p
           WHERE EXISTS (
             SELECT 1 FROM player_season_stats pss
             JOIN seasons s ON s.season_id = pss.season_id
             WHERE pss.player_id = p.player_id AND s.competition IN ('E', 'U')
           )
           OR EXISTS (
             SELECT 1 FROM roster_snapshots rs WHERE rs.player_id = p.player_id
           )"""
    )
    by_key: dict[str, list[str]] = {}
    for row in rows:
        key = normalize_name(row["full_name"])
        if " " not in key:
            continue
        by_key.setdefault(key, []).append(row["player_id"])
    phrases = [(k, ids[0]) for k, ids in by_key.items() if len(ids) == 1]
    phrases.sort(key=lambda x: (-len(x[0]), x[0]))
    return phrases


def build_active_surname_index(
    conn: sqlite3.Connection,
) -> dict[str, list[tuple[str, str]]]:
    """surname → [(player_id, normalized_full_name), ...] for EL/EC-known players."""
    idx: dict[str, list[tuple[str, str]]] = {}
    players = conn.execute(
        """SELECT DISTINCT p.player_id, p.full_name
           FROM players p
           WHERE EXISTS (
             SELECT 1 FROM player_season_stats pss
             JOIN seasons s ON s.season_id = pss.season_id
             WHERE pss.player_id = p.player_id AND s.competition IN ('E', 'U')
           )
           OR EXISTS (
             SELECT 1 FROM roster_snapshots rs WHERE rs.player_id = p.player_id
           )"""
    )
    for p in players:
        key = normalize_name(p["full_name"])
        parts = key.split()
        if len(parts) < 2:
            continue
        surname = parts[-1]
        idx.setdefault(surname, []).append((p["player_id"], key))
    return idx


def resolve_player(
    name: str,
    index: dict[str, list[str]],
    surname_index: dict[str, list[tuple[str, str]]] | None = None,
) -> str | None:
    """Exact normalised match; else unique surname with matching first token."""
    key = normalize_name(name)
    if not key:
        return None
    hits = index.get(key, [])
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return None
    if surname_index is None:
        return None
    parts = key.split()
    if len(parts) < 2:
        return None
    first, surname = parts[0], parts[-1]
    # Apostrophe names normalize to "d angelo russell" — join single-letter
    # leading tokens so we don't treat "d" as a match for "daron".
    if len(first) == 1 and len(parts) >= 3:
        first = first + parts[1]
        # still compare against DB forms like "dangelo russell" if present
    candidates = [
        pid
        for pid, full in surname_index.get(surname, [])
        if full.split()[0] == first
    ]
    # "aj slaughter" vs DB "a j slaughter"
    if not candidates and len(parts) == 2 and len(first) <= 2:
        compact = first + surname
        candidates = [
            pid
            for pid, full in surname_index.get(surname, [])
            if full.replace(" ", "") == compact
            or "".join(full.split()[:2]) == first
        ]
    candidates = list(dict.fromkeys(candidates))
    if len(candidates) == 1:
        return candidates[0]
    return None


def resolve_many(names: list[str], index: dict[str, list[str]]) -> dict[str, str]:
    out = {}
    for name in names:
        pid = resolve_player(name, index)
        if pid:
            out[name] = pid
    return out
