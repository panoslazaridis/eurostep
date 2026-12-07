"""Rewrites one pipeline's row in HEALTH.md. Called by workflows only when
that run actually changed data, so the dates mean "last data change", not
"last run" (run status lives in the Actions UI)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

HEALTH_PATH = Path(__file__).resolve().parents[2] / "HEALTH.md"
PIPELINES = (
    "euroleague",
    "rosters",
    "nba",
    "valuation",
    "injuries",
    "contracts",
    "claims",
    "wikidata",
)

TEMPLATE = """# Pipeline health

Last **data change** per pipeline (a quiet day with no changes does not
update these — check the Actions tab for run status).

| Pipeline | Last data change |
|---|---|
| euroleague | never |
| rosters | never |
| nba | never |
| valuation | never |
| injuries | never |
| contracts | never |
| claims | never |
| wikidata | never |
"""


def update(pipeline: str, date_str: str) -> None:
    if pipeline not in PIPELINES:
        raise SystemExit(f"unknown pipeline {pipeline!r}, expected one of {PIPELINES}")
    text = HEALTH_PATH.read_text() if HEALTH_PATH.exists() else TEMPLATE
    new_text = re.sub(
        rf"^\| {re.escape(pipeline)} \| .* \|$",
        f"| {pipeline} | {date_str} |",
        text,
        flags=re.MULTILINE,
    )
    HEALTH_PATH.write_text(new_text)


if __name__ == "__main__":
    update(sys.argv[1], sys.argv[2])
