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

    prepared.sort(key=lambda row: (row["player_id"], row["date_detected"], row["movement_type"]))
    merged: list[dict] = []
    for row in prepared:
        twin = next(
            (
                kept
                for kept in merged
                if kept["player_id"] == row["player_id"]
                and kept["movement_type"] == row["movement_type"]
                and kept.get("from_team_id") == row.get("from_team_id")
                and kept.get("to_team_id") == row.get("to_team_id")
                and _close(kept["date_detected"], row["date_detected"])
            ),
            None,
        )
        if twin is None:
            merged.append(row)
            continue
        if row["date_detected"] < twin["date_detected"]:
            twin["date_detected"] = row["date_detected"]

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
    kept.sort(key=lambda row: (row["date_detected"], row["player_id"], row["movement_type"]))
    return kept
