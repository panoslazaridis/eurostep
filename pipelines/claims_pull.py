"""Attributed roster / transfer rumours from sports RSS + Google News.

python -m pipelines.claims_pull

Flipped rules:
- Cast a wide net (leave / deny / pursuit / market / linked — not only joins)
- Name-first: rumour signal + known player name in the headline
- One attributed outlet + URL is enough to show
- Unresolved names and unattributed Google shells still dropped
"""
from __future__ import annotations

import datetime as dt
import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from urllib.parse import quote_plus, urlparse

from pipelines.lib import db, httputil
from pipelines.lib.claim_parse import claim_base_confidence, parse_claim_headline
from pipelines.lib.identity import normalize_name
from pipelines.lib.qa_gates import run_gates
from pipelines.lib.resolve import (
    build_active_surname_index,
    build_name_index,
    build_scan_phrases,
    resolve_player,
)

FEEDS = [
    "https://www.eurohoops.net/en/feed/",
    "https://www.eurohoops.net/feed/",
    "https://basketnews.com/rss.xml",
    "https://sportando.basketball/en/feed/",
    "https://basketballsphere.com/en/feed/",
    # Broad basketball rumour net — NOT EuroLeague-only (domestic moves matter)
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "(basketball) (rumour OR rumor OR rumored OR linked OR transfer OR "
            "signs OR signing OR leaving OR leave OR buyout OR talks OR "
            "negotiations OR pursuit OR \"looking for\" OR \"in the market\" OR "
            "deny OR denied OR offered) when:14d"
        )
        + "&hl=en&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "(EuroLeague OR EuroCup OR Olympiacos OR PAOK OR Panathinaikos OR "
            "\"Real Madrid\" OR Barcelona OR Fenerbahce OR Efes) "
            "(Dorsey OR transfer OR rumou* OR linked OR signs OR leaving OR "
            "negotiat* OR buyout OR \"looking for\") when:14d"
        )
        + "&hl=en&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:eurohoops.net (transfer OR rumou* OR linked OR signs OR "
            "leaving OR negotiat* OR deny OR Dorsey OR PAOK) when:14d"
        )
        + "&hl=en&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:basketnews.com (transfer OR rumou* OR linked OR signs OR "
            "leaving OR negotiat* OR market) when:14d"
        )
        + "&hl=en&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:sportando.basketball (transfer OR rumou* OR linked OR signs OR "
            "leaving OR negotiat*) when:14d"
        )
        + "&hl=en&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:basketballsphere.com (transfer OR rumou* OR Dorsey OR "
            "Olympiacos OR linked) when:14d"
        )
        + "&hl=en&gl=US&ceid=US:en"
    ),
]

HALF_LIFE_DAYS = 14.0
TRENDING_MIN_OUTLETS = 1
TRENDING_MIN_CONF = 8.0
FEED_WINDOW_DAYS = 21
FEED_PLAYER_CAP = 80


def _items(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    return [
        {
            "title": (item.findtext("title") or "").strip(),
            "link": (item.findtext("link") or "").strip(),
            "pub": (item.findtext("pubDate") or "").strip(),
        }
        for item in root.findall("./channel/item")
    ]


def _outlet(url: str, title: str) -> str:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    blob = f"{host} {title}".lower()
    mapping = (
        ("basketnews", "BasketNews"),
        ("eurohoops", "Eurohoops"),
        ("sportando", "Sportando"),
        ("basketballsphere", "Basketballsphere"),
        ("gazzetta", "Gazzetta"),
        ("sdna.gr", "SDNA"),
        ("sdna", "SDNA"),
        ("marca", "Marca"),
        ("gigantes", "Gigantes"),
        ("alphanews", "AlphaNews"),
        ("athletiko", "Athletiko"),
        ("hadisco", "HaDisco"),
        ("talkbasket", "TalkBasket"),
    )
    for needle, label in mapping:
        if needle in blob:
            return label
    if host and host not in {"news.google.com", "news.google.co.uk"}:
        label = host.split(".")[0]
        return label[:1].upper() + label[1:]
    return "press"


def _parse_pub(pub: str, fallback: str) -> str:
    if not pub:
        return fallback
    try:
        return dt.datetime.strptime(pub[:25], "%a, %d %b %Y %H:%M:%S").date().isoformat()
    except ValueError:
        return fallback


def _decay(published_at: str, today: dt.date) -> float:
    try:
        pub = dt.date.fromisoformat(published_at)
    except ValueError:
        return 0.5
    age = max(0, (today - pub).days)
    return 0.5 ** (age / HALF_LIFE_DAYS)


def main() -> None:
    today = dt.date.today()
    today_s = today.isoformat()
    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)
    index = build_name_index(conn)
    surname_index = build_active_surname_index(conn)
    phrases = build_scan_phrases(conn)
    # phrase → pid for direct attach when name-scan finds them
    phrase_to_pid = {p: pid for p, pid in phrases}

    written = skipped = 0
    seen_urls: set[str] = set()
    for i, feed in enumerate(FEEDS):
        # Gentle pacing for Google News (429s otherwise)
        if i and "news.google.com" in feed:
            time.sleep(1.5)
        try:
            xml = httputil.get(feed).text
        except Exception as exc:
            print(f"warn: feed failed {feed[:80]}: {exc}", file=sys.stderr)
            continue
        try:
            items = _items(xml)
        except ET.ParseError as exc:
            print(f"warn: bad XML {feed[:80]}: {exc}", file=sys.stderr)
            continue
        for item in items:
            title, url = item["title"], item["link"]
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            parsed = parse_claim_headline(title, phrases=phrases)
            if not parsed:
                skipped += 1
                continue
            # Prefer exact phrase hit from name-scan; fall back to resolver
            pid = phrase_to_pid.get(normalize_name(parsed.name))
            if not pid:
                pid = resolve_player(parsed.name, index, surname_index)
            if not pid:
                skipped += 1
                continue
            outlet = _outlet(url, title)
            if outlet == "press":
                skipped += 1
                continue
            published = _parse_pub(item["pub"], today_s)
            conf = claim_base_confidence(parsed.claim_type, outlet) * _decay(
                published, today
            )
            status = (
                "reported"
                if parsed.claim_type in ("agreement", "signing")
                else "rumour"
            )
            existing = conn.execute(
                "SELECT claim_id FROM claims WHERE player_id=? AND source_url=?",
                (pid, url),
            ).fetchone()
            if existing:
                conn.execute(
                    """UPDATE claims SET claim_type=?, summary=?, status=?,
                       source_outlet=?, published_at=?, confidence=?, language='en'
                       WHERE claim_id=?""",
                    (
                        parsed.claim_type,
                        parsed.summary,
                        status,
                        outlet,
                        published,
                        conf,
                        existing["claim_id"],
                    ),
                )
            else:
                conn.execute(
                    """INSERT INTO claims
                       (player_id, claim_type, summary, status, source_outlet,
                        source_url, published_at, ingested_at, language, confidence, trending)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'en', ?, 0)""",
                    (
                        pid,
                        parsed.claim_type,
                        parsed.summary,
                        status,
                        outlet,
                        url,
                        published,
                        today_s,
                        conf,
                    ),
                )
            written += 1

    conn.execute("UPDATE claims SET trending = 0")
    by_player: dict[str, list] = defaultdict(list)
    for row in conn.execute(
        f"""SELECT claim_id, player_id, source_outlet, confidence, published_at, source_url
           FROM claims
           WHERE published_at >= date(?, '-{FEED_WINDOW_DAYS} days')
             AND source_url IS NOT NULL AND source_url != ''
             AND source_outlet IS NOT NULL AND source_outlet != ''
             AND source_outlet != 'press'""",
        (today_s,),
    ):
        by_player[row["player_id"]].append(row)

    scores: list[tuple[float, str]] = []
    eligible_ids: set[int] = set()
    for pid, rows in by_player.items():
        outlets = {r["source_outlet"] for r in rows}
        if len(outlets) < TRENDING_MIN_OUTLETS:
            continue
        score = sum(float(r["confidence"]) for r in rows)
        if len(outlets) >= 2:
            score *= 1.35
        if score < TRENDING_MIN_CONF:
            continue
        scores.append((score, pid))
        eligible_ids.update(int(r["claim_id"]) for r in rows)

    scores.sort(reverse=True)
    top_players = {pid for _, pid in scores[:FEED_PLAYER_CAP]}
    for row in conn.execute("SELECT claim_id, player_id FROM claims"):
        if row["player_id"] in top_players and int(row["claim_id"]) in eligible_ids:
            conn.execute(
                "UPDATE claims SET trending = 1 WHERE claim_id = ?", (row["claim_id"],)
            )

    conn.commit()
    failures = run_gates(conn, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)
    conn.close()
    db.promote(scratch)
    print(
        f"ok: claims wrote/updated {written}, skipped {skipped}, "
        f"rumour-feed players {len(top_players)}"
    )


if __name__ == "__main__":
    main()
