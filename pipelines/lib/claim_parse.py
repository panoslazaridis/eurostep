"""Classify transfer-rumour headlines and extract a player name when obvious.

English only. No article body. Auto-drop weak lines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pipelines.lib.injury_parse import _NAME

INTEREST = re.compile(
    rf"(?P<name>{_NAME}).{{0,60}}?\b(?:linked with|linked to|interest from|targeted by|"
    rf"potential target|draws interest|offered to)\b",
    re.I,
)
TALKS = re.compile(
    rf"(?P<name>{_NAME}).{{0,40}}?\b(?:in talks|negotiat|close to|nearing)\b",
    re.I,
)
AGREEMENT = re.compile(
    rf"(?P<name>{_NAME}).{{0,40}}?\b(?:agrees?(?:\s+to)?|handshake|verbal agreement)\b",
    re.I,
)
SIGNING = re.compile(
    rf"(?P<name>{_NAME})\s+(?:signs?(?:\s+with)?|inks?(?:\s+with)?|joins?|joined)\b",
    re.I,
)

# Skip pure game reports / injury medical pieces for the rumour feed
_SKIP = re.compile(
    r"\b(injury report|box score|recap|final score|highlights|fantasy)\b",
    re.I,
)


@dataclass(frozen=True)
class ParsedClaim:
    name: str
    claim_type: str  # interest | talks | agreement | signing
    summary: str


def parse_claim_headline(title: str) -> ParsedClaim | None:
    raw = title.replace("&#8217;", "'").replace("&amp;", "&").strip()
    clean = re.sub(r"\s+[-–|]\s+[A-Za-z].*$", "", raw).strip()
    if _SKIP.search(clean):
        return None
    if len(clean) > 180:
        clean = clean[:177] + "…"

    for claim_type, pat in (
        ("agreement", AGREEMENT),
        ("signing", SIGNING),
        ("talks", TALKS),
        ("interest", INTEREST),
    ):
        m = pat.search(clean)
        if m:
            name = m.group("name").strip()
            if len(name.split()) < 2:
                return None
            return ParsedClaim(name=name, claim_type=claim_type, summary=clean)
    return None


def claim_base_confidence(claim_type: str, outlet: str) -> float:
    tier = {
        "BasketNews": 40.0,
        "Eurohoops": 35.0,
    }.get(outlet, 20.0)
    bump = {"agreement": 15.0, "signing": 20.0, "talks": 8.0, "interest": 0.0}.get(
        claim_type, 0.0
    )
    return min(100.0, tier + bump)
