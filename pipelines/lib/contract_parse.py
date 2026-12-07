"""High-confidence contract end-year extraction from headlines.

No salaries. No human review: weak / ambiguous lines are dropped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pipelines.lib.injury_parse import _NAME

# Player-first: "Rodrigue Beaubois signs with Paris until 2028"
PLAYER_SIGNS = re.compile(
    rf"(?P<name>{_NAME})\s+"
    rf"(?:signs?(?:\s+\w+){{0,4}}\s+with|extends?(?:\s+\w+){{0,3}}\s+with|"
    rf"inks?(?:\s+\w+){{0,3}}\s+with)\s+"
    rf".{{0,40}}?"
    rf"(?:until|through|till)\s+(?P<year>20[2-3]\d)\b",
    re.I,
)

# Club-first: "Paris signs Rodrigue Beaubois until 2028"
CLUB_SIGNS = re.compile(
    rf"(?:signs?|inks?|extends?)\s+(?:veteran\s+|guard\s+|forward\s+|center\s+|big\s+)?"
    rf"(?P<name>{_NAME})\s+"
    rf"(?:until|through|till)\s+(?P<year>20[2-3]\d)\b",
    re.I,
)

# Season form: "... until the 2027-28 season"
SEASON = re.compile(
    rf"(?P<name>{_NAME}).{{0,50}}?(?:until|through).{{0,25}}?"
    rf"(?P<y1>20[2-3]\d)[-/](?P<y2>\d{{2}})\b",
    re.I,
)

_BAD = re.compile(
    r"^(EuroLeague|EuroCup|NBA|Paris|Real Madrid|Barcelona|Olympiacos|"
    r"Panathinaikos|Fenerbahce|Anadolu|Efes|Zalgiris|ASVEL|Dubai|"
    r"Basketball|Club|Team|Besiktas|Maccabi|Partizan|Virtus)\b",
    re.I,
)


@dataclass(frozen=True)
class ParsedContract:
    name: str
    end_year: int
    confidence: float


def parse_contract_headline(title: str) -> ParsedContract | None:
    title = (
        title.replace("&#8217;", "'")
        .replace("&amp;", "&")
        .replace("–", "-")
        .strip()
    )
    title = re.sub(r"\s+[-–|]\s+[A-Za-z].*$", "", title).strip()

    for pat, conf in ((PLAYER_SIGNS, 0.9), (CLUB_SIGNS, 0.88), (SEASON, 0.85)):
        m = pat.search(title)
        if not m:
            continue
        name = m.group("name").strip()
        if _BAD.match(name):
            continue
        if "year" in m.groupdict() and m.group("year"):
            year = int(m.group("year"))
        else:
            y1 = int(m.group("y1"))
            year = y1 + 1
        if year < 2024 or year > 2035:
            continue
        return ParsedContract(name=name, end_year=year, confidence=conf)
    return None
