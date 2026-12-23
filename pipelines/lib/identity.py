"""EL/EC <-> NBA identity resolution.

Match rule: normalised name AND birth date must both agree. Anything
ambiguous or unmatched lands in data/overrides/nba_matches.json for a
one-line manual fix — the only manual touchpoint in the system.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

OVERRIDES_PATH = Path(__file__).resolve().parents[2] / "data" / "overrides" / "nba_matches.json"


def normalize_name(name: str) -> str:
    """'MIROTIĆ, NIKOLA' -> 'nikola mirotic'; 'Nikola Mirotić' -> same."""
    if "," in name:
        last, _, first = name.partition(",")
        name = f"{first.strip()} {last.strip()}"
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_name = decomposed.encode("ascii", "ignore").decode()
    cleaned = "".join(c if c.isalnum() or c.isspace() else " " for c in ascii_name)
    parts = cleaned.lower().split()
    collapsed: list[str] = []
    initials: list[str] = []
    for part in parts:
        if len(part) == 1:
            initials.append(part)
            continue
        if initials:
            collapsed.append("".join(initials))
            initials = []
        collapsed.append(part)
    if initials:
        collapsed.append("".join(initials))
    return " ".join(collapsed)


def load_overrides() -> tuple[dict[str, int | None], set[str]]:
    """Returns (player_id -> nba_person_id or None-to-block, blocklist)."""
    if not OVERRIDES_PATH.exists():
        return {}, set()
    data = json.loads(OVERRIDES_PATH.read_text())
    overrides = data.get("overrides", {})
    blocklist = set(data.get("blocklist", []))
    return overrides, blocklist


def load_nba_pedigree_minutes() -> dict[str, float]:
    """Optional career-minute floors used by the valuation adapter when
    live NBA stats have not been written yet (stats.nba.com outages)."""
    if not OVERRIDES_PATH.exists():
        return {}
    data = json.loads(OVERRIDES_PATH.read_text())
    return {str(k): float(v) for k, v in (data.get("pedigree_minutes") or {}).items()}


def match_nba(
    full_name: str,
    birth_date: str | None,
    nba_candidates: list[dict],
) -> tuple[str, int | None]:
    """Match one EL/EC player against NBA candidates.

    nba_candidates: [{'person_id': int, 'name': str, 'birth_date': 'YYYY-MM-DD'}]
    Returns (status, nba_person_id): status in
    'matched' | 'no_match' | 'ambiguous'.
    """
    if not birth_date:
        return "no_match", None
    target = normalize_name(full_name)
    hits = [
        c for c in nba_candidates
        if normalize_name(c["name"]) == target and c.get("birth_date") == birth_date
    ]
    if len(hits) == 1:
        return "matched", hits[0]["person_id"]
    if len(hits) > 1:
        return "ambiguous", None
    return "no_match", None
