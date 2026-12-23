"""Classify transfer / roster rumour headlines.

Approach (flipped): detect a rumour *signal* in the headline, then attach
any known player name that appears in the text. We do not require a tidy
"Player joins Club" template — leaving, denials, pursuits, and "club
looking for" stories with a named player all count.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pipelines.lib.identity import normalize_name
from pipelines.lib.injury_parse import _NAME

# Any of these makes the headline rumour-eligible (case-insensitive).
RUMOUR_SIGNAL = re.compile(
    r"\b("
    r"rumou?rs?|rumou?red|linked(?:\s+with|\s+to)?|interest(?:ed)?|"
    r"targeting|target|pursuit|pursuing|negotiat(?:e|es|ing|ions)?|"
    r"talks?|deal|buyout|transfer|sign(?:s|ing|ed)?|ink(?:s|ed)?|"
    r"join(?:s|ed|ing)?|leave(?:s|ing)?|left\b|depart(?:s|ed|ure)?|"
    r"lands?|brings? back|brought back|frontrunners?|in the race|"
    r"part(?:ing)?\s+ways|release(?:d|s)?|waiv(?:e|ed|es)|"
    r"close to|nearing|advanced talks|agreement|agrees?|"
    r"offered(?:\s+to)?|on the radar|destinations?|"
    r"looking for|in the market|shopping for|add(?:ing)? a player|"
    r"strengthen|shortage|out of (?:the )?plans|not in (?:the )?rotation|"
    r"inactive|sidelined from the team|future at|move to|heading to|"
    r"set to (?:join|sign|leave)|will (?:join|sign|leave)|"
    r"den(?:y|ies|ied|ial)|no negotiations|reports? suggest|"
    r"according to|exclusive|scoop"
    r")\b",
    re.I,
)

# Skip pure game / medical noise even if a player is named.
_SKIP = re.compile(
    r"\b("
    r"injury report|injury concern|injury|injured|hamstring|ankle|strain|"
    r"concussion|sidelines|sidelined|box score|recap|final score|highlights|fantasy|"
    r"preview|power ranking|standings|mvp ladder|quarter[ -]?final|"
    r"photo gallery|watch live|starting five|misses .{0,40} win|"
    r"ruled out|sidelined \d|monster game|exclusive nba club"
    r")\b",
    re.I,
)

_UNCLEAR = re.compile(
    r"\b("
    r"hope to sign|hopes to sign|breaks silence|comments on|"
    r"reveals how close|feeling sad|recommended|shares advice|"
    r"no official .{0,40} offer|is another signing necessary|"
    r"best deal|addresses the possibility|announces suspension|"
    r"hypothetical|landing spots|potential .{0,20} destinations"
    r")\b",
    re.I,
)

_BUSINESS_SKIP = re.compile(
    r"\b(NBA Europe|EuroLeague TV|media rights|salary cap rules|"
    r"RedBird|media deal|ownership)\b",
    re.I,
)

# Legacy template patterns (still useful when they fire).
INTEREST = re.compile(
    rf"(?P<name>{_NAME}).{{0,80}}?\b(?i:linked with|linked to|interest from|"
    rf"targeted by|potential target|draws interest|offered to|on the radar of|"
    rf"rumou?red to|rumou?red for|being linked|transfer rumou?rs?)\b"
)
TALKS = re.compile(
    rf"(?P<name>{_NAME}).{{0,60}}?\b(?i:in talks|negotiat|close to(?:\s+signing)?|"
    rf"nearing(?:\s+a\s+deal)?|near(?:ing)?\s+deal|advanced talks)\b"
)
AGREEMENT = re.compile(
    rf"(?P<name>{_NAME}).{{0,50}}?\b(?i:agrees?(?:\s+to)?|handshake|"
    rf"verbal agreement|reaches? agreement|deal agreed)\b"
)
SIGNING = re.compile(
    rf"(?P<name>{_NAME})\s+(?i:signs?(?:\s+with)?|inks?(?:\s+with)?|joins?|joined|"
    rf"set to (?:join|sign)|will (?:join|sign)|has signed)\b"
)
DEPARTURE = re.compile(
    rf"(?P<name>{_NAME}).{{0,60}}?\b(?i:leaves?|leaving|left|depart(?:s|ed|ure)?|"
    rf"part(?:ing)? ways|out of (?:the )?plans|not in (?:the )?rotation|"
    rf"future at|buyout)\b"
)
CLUB_LINK = re.compile(
    rf"\b(?i:linked with|targeting|interested in|wants?|after|chases?|chasing|"
    rf"pursuit of|negotiations? with .{0,40}? for)\s+(?P<name>{_NAME})\b"
)
CLUB_SIGNS = re.compile(
    rf"\b(?i:signs?|inks?|lands?|adds?|acquires?)\s+(?P<name>{_NAME})\b"
)
BRINGS_BACK = re.compile(
    rf"\b(?i:brings? back|rebrings?|re-signs?|returns?)\s+(?P<name>{_NAME})\b"
)
DESTINATIONS = re.compile(
    rf"\b(?i:hypothetical|possible|potential)?\s*(?P<name>{_NAME})\s+(?i:destinations?)\b"
)
DENIAL = re.compile(
    rf"\b(?i:den(?:y|ies|ied)|no negotiations).{{0,80}}?(?P<name>{_NAME})"
    rf"|(?P<name2>{_NAME}).{{0,60}}?\b(?i:transfer rumou?rs?|den(?:y|ies|ied))\b"
)
FOR_PLAYER = re.compile(
    rf"\b(?i:for|regarding|about)\s+(?P<name>{_NAME})\b"
)
TO_CLUB = re.compile(
    rf"(?P<name>{_NAME})\s+(?i:to|towards?|from)\s+[A-Z]"
)

_CLUBISH = {
    "euroleague",
    "eurocup",
    "real madrid",
    "fc barcelona",
    "panathinaikos",
    "olympiacos",
    "paok",
    "former lakers",
    "nba return",
}


@dataclass(frozen=True)
class ParsedClaim:
    name: str
    claim_type: str  # interest | talks | agreement | signing | departure | denial
    summary: str


def _clean_title(title: str) -> str:
    raw = (
        title.replace("&#8217;", "'")
        .replace("&amp;", "&")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .strip()
    )
    clean = re.sub(r"\s+[-–|]\s+[A-Za-z].*$", "", raw).strip()
    clean = re.sub(r"\s*\(.*Google News.*\)$", "", clean, flags=re.I).strip()
    if len(clean) > 200:
        clean = clean[:197] + "…"
    return clean


def classify_rumour_type(text: str) -> str:
    t = text.lower()
    if re.search(
        r"\b(den(?:y|ies|ied)|no negotiations|categorically deny|shuts? down|dismisses)\b",
        t,
    ):
        return "denial"
    if re.search(r"\b(agrees?|agreement|handshake|deal agreed)\b", t):
        return "agreement"
    if re.search(
        r"\b(signs?|inks?|joins?|joined|lands?|acquires?|brings? back|set to join)\b", t
    ):
        return "signing"
    if re.search(
        r"\b(leaves?|leaving|left|depart(?:s|ed|ing|ure)?|part(?:ing)? ways|buyout|release[sd]?|"
        r"out of (?:the )?plans|not in (?:the )?rotation|future at)\b",
        t,
    ):
        return "departure"
    if re.search(r"\b(talks?|negotiat|close to|nearing|advanced talks)\b", t):
        return "talks"
    return "interest"


def find_known_players(
    text: str, phrases: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """Longest-first scan: [(display_name_guess, player_id), ...].

    `phrases` is [(normalized_full_name, player_id), ...] sorted longest first.
    """
    hay = f" {normalize_name(text)} "
    hits: list[tuple[str, str]] = []
    used_spans: list[tuple[int, int]] = []
    for phrase, pid in phrases:
        if not phrase or " " not in phrase:
            continue
        needle = f" {phrase} "
        start = 0
        while True:
            idx = hay.find(needle, start)
            if idx < 0:
                break
            end = idx + len(needle)
            if any(not (end <= a or idx >= b) for a, b in used_spans):
                start = idx + 1
                continue
            used_spans.append((idx, end))
            # Reconstruct a display-ish name from the phrase
            display = " ".join(p[:1].upper() + p[1:] for p in phrase.split())
            hits.append((display, pid))
            break
    return hits


@dataclass(frozen=True)
class PlayerClaim:
    name: str
    player_id: str
    claim_type: str
    summary: str


def _clause_for(text: str, display_name: str) -> str:
    """Keep the clause that names this player, so a second player is judged on
    the words about them."""
    parts = re.split(r"\s*(?:,|;|\band\b|\bamid\b)\s*", text)
    named = [part for part in parts if normalize_name(display_name) in normalize_name(part) or display_name.lower() in part.lower()]
    if named:
        return " ".join(named)
    # Fall back to a window around the surname.
    surname = display_name.split()[-1]
    match = re.search(rf".{{0,48}}{re.escape(surname)}.{{0,48}}", text, re.I)
    return match.group(0) if match else text


def parse_claim_headlines(
    title: str,
    phrases: list[tuple[str, str]] | None = None,
) -> list[PlayerClaim]:
    """Return one claim per player the headline actually makes a claim about."""
    clean = _clean_title(title)
    if _UNCLEAR.search(clean) or _BUSINESS_SKIP.search(clean):
        return []
    if not phrases or not RUMOUR_SIGNAL.search(clean):
        return []
    hits = find_known_players(clean, phrases)
    claims = []
    for display, pid in hits:
        clause = clean if len(hits) == 1 else _clause_for(clean, display)
        if _SKIP.search(clause) or not RUMOUR_SIGNAL.search(clause):
            continue
        claims.append(
            PlayerClaim(
                name=display,
                player_id=pid,
                claim_type=classify_rumour_type(clause),
                summary=clean,
            )
        )
    return claims


def parse_claim_headline(
    title: str,
    phrases: list[tuple[str, str]] | None = None,
) -> ParsedClaim | None:
    """Return a claim when the headline is rumour-like and names a player.

    If `phrases` (known players) is provided, prefer name-scan over regex.
    """
    found = parse_claim_headlines(title, phrases)
    if found:
        first = found[0]
        return ParsedClaim(name=first.name, claim_type=first.claim_type, summary=first.summary)

    clean = _clean_title(title)
    if _SKIP.search(clean) or _UNCLEAR.search(clean):
        return None
    # Ownership / league-business stories even when they mention a person
    if _BUSINESS_SKIP.search(clean):
        return None
    if re.search(r"\b(transfer market|rosters?, signings and rumors)\b", clean, re.I):
        # Roundups are noisy unless we can pin a specific player via scan
        if not phrases:
            return None

    has_signal = bool(RUMOUR_SIGNAL.search(clean))
    if not has_signal and phrases:
        # No keyword — still allow tight "Player to Club" / denial templates below
        pass
    elif not has_signal:
        return None

    # --- Template path (works without phrase index) ---
    for claim_type, pat in (
        ("denial", DENIAL),
        ("agreement", AGREEMENT),
        ("signing", SIGNING),
        ("signing", CLUB_SIGNS),
        ("signing", BRINGS_BACK),
        ("departure", DEPARTURE),
        ("talks", TALKS),
        ("interest", INTEREST),
        ("interest", CLUB_LINK),
        ("interest", DESTINATIONS),
        ("interest", FOR_PLAYER),
        ("interest", TO_CLUB),
    ):
        m = pat.search(clean)
        if not m:
            continue
        name = (m.groupdict().get("name") or m.groupdict().get("name2") or "").strip()
        if len(name.split()) < 2:
            continue
        if name.lower() in _CLUBISH:
            continue
        return ParsedClaim(
            name=name,
            claim_type=claim_type if claim_type != "denial" else classify_rumour_type(clean),
            summary=clean,
        )
    return None


def club_key_words(name: str | None) -> list[str]:
    from pipelines.lib.clubs import club_key
    return [word for word in club_key(name).split() if len(word) >= 5]


def row_words(text: str) -> list[str]:
    from pipelines.lib.clubs import club_key
    return club_key(text).split()


def _mentioned_clubs(text: str, clubs: list[dict], index: dict[str, str]) -> set[str]:
    """Clubs named in the headline.

    A unique alias phrase counts. So does a set of two or more name words that
    belongs to only one club, which catches 'Hapoel Tel Aviv' when the official
    name inserts a sponsor.
    """
    from pipelines.lib.clubs import club_key

    hay_words = set(club_key(text).split())
    hay = f" {' '.join(club_key(text).split())} "
    found: set[str] = set()
    for phrase, team_id in index.items():
        words = phrase.split()
        if len(words) < 2 and len(phrase) < 5:
            continue
        if f" {phrase} " in hay:
            found.add(team_id)
    token_sets = {
        club["team_id"]: {word for word in club_key(club.get("name")).split() if len(word) >= 3 or word in {"tel"}}
        for club in clubs
    }
    for team_id, tokens in token_sets.items():
        shared = hay_words & tokens
        if len(shared) < 2:
            continue
        owners = [other for other, other_tokens in token_sets.items() if shared <= other_tokens]
        if owners == [team_id]:
            found.add(team_id)
    return found


def group_rumour_claims(rows: list[dict], clubs: list[dict]) -> list[list[dict]]:
    """Group stories about the same move.

    Same player, and club mentions that meet through a shared club. A leave
    and a later signing at another club stay separate when no headline names
    both clubs.
    """
    from pipelines.lib.clubs import build_alias_index

    index = build_alias_index(clubs)
    parent = list(range(len(rows)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    clubs_of = [_mentioned_clubs(row.get("summary") or "", clubs, index) for row in rows]
    token_owners: dict[str, set[str]] = {}
    for club in clubs:
        for word in club_key_words(club.get("name")):
            token_owners.setdefault(word, set()).add(club["team_id"])
    by_player_idx: dict[str, list[int]] = {}
    for i, row in enumerate(rows):
        by_player_idx.setdefault(row["player_id"], []).append(i)
    for indexes in by_player_idx.values():
        known = set().union(*(clubs_of[i] for i in indexes)) if indexes else set()
        for i in indexes:
            words = set((row_words(rows[i].get("summary") or "")))
            for word, owners in token_owners.items():
                if word in words and len(owners) > 1 and len(owners & known) == 1:
                    clubs_of[i] |= owners & known
    for i, row in enumerate(rows):
        for j in range(i):
            if rows[j]["player_id"] != row["player_id"]:
                continue
            left, right = clubs_of[j], clubs_of[i]
            if left and right and left & right:
                union(i, j)
    # A headline that names no club joins the player's only club group.
    by_player: dict[str, list[int]] = {}
    for i, row in enumerate(rows):
        by_player.setdefault(row["player_id"], []).append(i)
    for indexes in by_player.values():
        club_roots = {find(i) for i in indexes if clubs_of[i]}
        if len(club_roots) != 1:
            continue
        root = next(iter(club_roots))
        for i in indexes:
            if not clubs_of[i]:
                union(root, i)
    grouped: dict[int, list[dict]] = {}
    for i, row in enumerate(rows):
        grouped.setdefault(find(i), []).append(row)
    return list(grouped.values())


def claim_base_confidence(claim_type: str, outlet: str) -> float:
    tier = {
        "BasketNews": 40.0,
        "Eurohoops": 35.0,
        "Sportando": 32.0,
        "Basketballsphere": 28.0,
        "SDNA": 28.0,
        "Gazzetta": 26.0,
    }.get(outlet, 22.0)
    bump = {
        "agreement": 15.0,
        "signing": 18.0,
        "talks": 10.0,
        "departure": 8.0,
        "denial": 6.0,
        "interest": 4.0,
    }.get(claim_type, 0.0)
    return min(100.0, tier + bump)
