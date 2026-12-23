"""Data QA gates. A pipeline promotes its scratch DB only if every gate
passes; otherwise it exits non-zero and nothing is committed.

Club-count ranges come from observed reality (see docs/spike-notes.md):
EuroLeague has run 18-20 clubs, EuroCup 20 historically but 32 in 2026-27.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

CLUB_COUNT_RANGES = {"E": (16, 24), "U": (16, 36)}
MAX_MINUTES_PER_GAME = 48.0
MAX_MOVEMENTS_PER_DAY = 50

# Pipelines only ever upsert, so a shrinking table means feed truncation or
# a corrupted scratch copy — never legitimate data.
MONOTONIC_TABLES = (
    "players", "teams", "seasons", "team_seasons",
    "player_season_stats", "games", "game_boxscores",
    "roster_snapshots",
)
# movements may shrink when a corrected detector removes fake or duplicate rows.


@dataclass
class GateFailure:
    gate: str
    detail: str


def gate_club_counts(conn: sqlite3.Connection, season_ids: list[str]) -> list[GateFailure]:
    failures = []
    for season_id in season_ids:
        competition = season_id[0]
        lo, hi = CLUB_COUNT_RANGES[competition]
        count = conn.execute(
            "SELECT COUNT(*) FROM team_seasons WHERE season_id = ?", (season_id,)
        ).fetchone()[0]
        if count == 0:
            continue  # season not started / not pulled — nothing to validate
        if not lo <= count <= hi:
            failures.append(
                GateFailure("club_counts", f"{season_id} has {count} clubs, expected {lo}-{hi}")
            )
    return failures


def gate_minutes(conn: sqlite3.Connection) -> list[GateFailure]:
    rows = conn.execute(
        """SELECT player_id, season_id, minutes / games AS mpg
           FROM player_season_stats
           WHERE source = 'euroleague' AND games > 0 AND minutes / games > ?""",
        (MAX_MINUTES_PER_GAME,),
    ).fetchall()
    return [
        GateFailure("minutes", f"{r['player_id']} {r['season_id']}: {r['mpg']:.1f} min/game")
        for r in rows
    ]


def gate_movement_explosion(conn: sqlite3.Connection, date_detected: str) -> list[GateFailure]:
    count = conn.execute(
        "SELECT COUNT(*) FROM movements WHERE date_detected = ?", (date_detected,)
    ).fetchone()[0]
    if count >= MAX_MOVEMENTS_PER_DAY:
        return [
            GateFailure(
                "movement_explosion",
                f"{count} movements detected on {date_detected} (limit {MAX_MOVEMENTS_PER_DAY}) — "
                "likely a feed format change, refusing to publish",
            )
        ]
    return []


def gate_row_counts_nondecreasing(
    conn: sqlite3.Connection, baseline_path: Path
) -> list[GateFailure]:
    """Compare the scratch DB against the live (last promoted) DB: no core
    table may lose rows. Skipped on first run when no baseline exists."""
    if not baseline_path.exists():
        return []
    failures = []
    baseline = sqlite3.connect(f"file:{baseline_path}?mode=ro", uri=True)
    try:
        for table in MONOTONIC_TABLES:
            try:
                before = baseline.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.OperationalError:
                continue  # table not in the baseline yet (schema addition)
            after = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if after < before:
                failures.append(
                    GateFailure(
                        "row_counts",
                        f"{table} shrank from {before} to {after} rows — "
                        "likely feed truncation, refusing to publish",
                    )
                )
    finally:
        baseline.close()
    return failures


def run_gates(
    conn: sqlite3.Connection,
    season_ids: list[str] | None = None,
    movement_date: str | None = None,
    baseline_path: Path | None = None,
) -> list[GateFailure]:
    failures: list[GateFailure] = []
    if season_ids:
        failures += gate_club_counts(conn, season_ids)
    failures += gate_minutes(conn)
    if movement_date:
        failures += gate_movement_explosion(conn, movement_date)
    if baseline_path is not None:
        failures += gate_row_counts_nondecreasing(conn, baseline_path)
    return failures
