"""Merge detected movements.

Window: 2 days, keyed on player plus resolved club ids. A departure and an
arrival at another club inside that window become one transfer. A later return
outside the window stays a separate move.
"""
from __future__ import annotations

import datetime as dt

from pipelines.lib.clubs import resolve_club

MERGE_WINDOW_DAYS = 2


def _day(value: str) -> dt.date:
    return dt.date.fromisoformat(value[:10])


def _close(a: str, b: str) -> bool:
    return abs((_day(a) - _day(b)).days) <= MERGE_WINDOW_DAYS


def _resolved(row: dict, index: dict[str, str]) -> dict:
    out = dict(row)
    if not out.get("from_team_id") and out.get("from_label"):
        out["from_team_id"] = resolve_club(out.get("from_label"), index, log_unknown=True)
    return out


def _drop_twins(rows: list[dict]) -> list[dict]:
    """Keep one row per player, type, and clubs inside the window: the earliest
    date, with any detail the other row had and this one lacks."""
    kept: list[dict] = []
    for row in sorted(rows, key=lambda r: (r["player_id"], r["date_detected"], r["movement_type"])):
        twin = next(
            (
                other
                for other in kept
                if other["player_id"] == row["player_id"]
                and other["movement_type"] == row["movement_type"]
                and other.get("from_team_id") == row.get("from_team_id")
                and other.get("to_team_id") == row.get("to_team_id")
                and _close(other["date_detected"], row["date_detected"])
            ),
            None,
        )
        if twin is None:
            kept.append(dict(row))
            continue
        for key, value in row.items():
            if twin.get(key) is None and value is not None:
                twin[key] = value
    return kept


def merge_movements(rows: list[dict], index: dict[str, str]) -> list[dict]:
    prepared = []
    for row in rows:
        item = _resolved(row, index)
        if (
            item.get("from_team_id")
            and item.get("to_team_id")
            and item["from_team_id"] == item["to_team_id"]
        ):
            continue
        if (
            item.get("movement_type") == "arrival"
            and item.get("from_team_id")
            and item.get("from_team_id") == item.get("to_team_id")
        ):
            continue
        prepared.append(item)

    merged = _drop_twins(prepared)

    used: set[int] = set()
    paired: list[dict] = []
    for i, row in enumerate(merged):
        if i in used:
            continue
        if row["movement_type"] != "departure" or not row.get("from_team_id"):
            continue
        partner = None
        partner_i = None
        for j, other in enumerate(merged):
            if j in used or j == i:
                continue
            if other["player_id"] != row["player_id"] or other["movement_type"] != "arrival":
                continue
            if not other.get("to_team_id") or other["to_team_id"] == row["from_team_id"]:
                continue
            if other.get("from_team_id") and other["from_team_id"] != row["from_team_id"]:
                continue
            if not _close(row["date_detected"], other["date_detected"]):
                continue
            partner = other
            partner_i = j
            break
        if partner is None or partner_i is None:
            continue
        used.add(i)
        used.add(partner_i)
        paired.append({
            **partner,
            "movement_type": "transfer",
            "from_team_id": row["from_team_id"],
            "to_team_id": partner["to_team_id"],
            "date_detected": min(row["date_detected"], partner["date_detected"]),
            "season_id": partner.get("season_id") or row.get("season_id"),
        })

    kept = [row for i, row in enumerate(merged) if i not in used]
    kept.extend(paired)
    # The feed repeats a departure and arrival that are already stored as one transfer.
    kept = _drop_twins(kept)
    kept.sort(key=lambda row: (row["date_detected"], row["player_id"], row["movement_type"]))
    return kept
