"""Parse public injury-report articles into GDPR-minimal status rows.

We extract ONLY: player name + availability status.
We deliberately discard body parts, diagnoses, surgery notes, and timelines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Conjunction lists: "A and B are ruled out", "A, B and C are ruled out"
_NAME = r"[A-Z][A-Za-zÀ-ÖØ-öø-ÿ''\-]+(?:\s+[A-Z][A-Za-zÀ-ÖØ-öø-ÿ''\-]+)+"
_NAME_LIST = rf"{_NAME}(?:(?:,\s*{_NAME})*(?:\s+and\s+{_NAME})?|\s+and\s+{_NAME})?"

OUT_PATTERNS = [
    re.compile(rf"(?P<names>{_NAME_LIST})\s+are\s+ruled\s+out\b", re.I),
    re.compile(rf"(?P<names>{_NAME})\s+(?:has\s+been\s+|is\s+|was\s+)?ruled\s+out\b", re.I),
    re.compile(rf"(?P<names>{_NAME})\s+will\s+be\s+out\b", re.I),
    re.compile(rf"(?P<names>{_NAME})\s+is\s+out\b", re.I),
]

AVAILABLE_PATTERNS = [
    re.compile(rf"(?P<names>{_NAME})\s+(?:is|are)\s+(?:listed\s+as\s+)?available\b", re.I),
    re.compile(rf"(?P<names>{_NAME})\s+is\s+back\s+available\b", re.I),
    # "X has been ruled out … but he is listed as available"
    re.compile(
        rf"(?P<names>{_NAME})\s+has\s+been\s+ruled\s+out.{{0,100}}?"
        rf"\bis\s+(?:listed\s+as\s+)?available\b",
        re.I,
    ),
]

QUESTIONABLE_PATTERNS = [
    re.compile(rf"(?P<names>{_NAME})\s+(?:is|are)\s+questionable\b", re.I),
    re.compile(rf"(?P<names>{_NAME})\s+(?:is|are)\s+a\s+game[- ]time\s+decision\b", re.I),
]

ROUND_RE = re.compile(r"\bRound\s+(\d+)\b", re.I)


@dataclass(frozen=True)
class ParsedStatus:
    name: str
    status: str  # out | available | questionable


def _split_names(blob: str) -> list[str]:
    blob = blob.replace("&#8217;", "'").replace("&amp;", "&")
    blob = re.sub(r"\s+", " ", blob).strip()
    # "A, B and C" / "A and B"
    parts = re.split(r"\s+and\s+|,\s*", blob)
    return [p.strip(" .") for p in parts if p.strip()]


def parse_injury_text(text: str) -> tuple[list[ParsedStatus], int | None]:
    """Return (statuses, round_number_if_found). Later rules win for same name."""
    round_n = None
    m = ROUND_RE.search(text)
    if m:
        round_n = int(m.group(1))

    by_name: dict[str, str] = {}
    for status, patterns in (
        ("out", OUT_PATTERNS),
        ("questionable", QUESTIONABLE_PATTERNS),
        ("available", AVAILABLE_PATTERNS),
    ):
        for pat in patterns:
            for match in pat.finditer(text):
                for name in _split_names(match.group("names")):
                    # Skip team-level / non-person phrasing
                    if name.lower().startswith(("the ", "its ", "a ")):
                        continue
                    by_name[name] = status

    return [ParsedStatus(name=n, status=s) for n, s in by_name.items()], round_n


def strip_html(html: str) -> str:
    html = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", html)
    html = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", html)
    html = re.sub(r"(?is)<!--.*?-->", " ", html)
    text = re.sub(r"(?s)<[^>]+>", "\n", html)
    text = (
        text.replace("&#8217;", "'")
        .replace("&#8220;", '"')
        .replace("&#8221;", '"')
        .replace("&amp;", "&")
        .replace("&nbsp;", " ")
    )
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{2,}", "\n", text))
