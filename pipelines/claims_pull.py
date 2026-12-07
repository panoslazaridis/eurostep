"""Attributed transfer claims from English press RSS / Google News.

python -m pipelines.claims_pull

Rules (no human review):
- Headline + URL only (no article body)
- English feeds only
- Unresolved player names dropped
- Trending requires two independent outlets (two-source gate)
"""
from __future__ import annotations

import datetime as dt
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from urllib.parse import quote_plus, urlparse

from pipelines.lib import db, httputil
from pipelines.lib.claim_parse import claim_base_confidence, parse_claim_headline
from pipelines.lib.qa_gates import run_gates
from pipelines.lib.resolve import build_name_index, resolve_player

FEEDS = [
    "https://www.eurohoops.net/en/feed/",
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:eurohoops.net (linked OR interest OR signs OR agrees OR "
            "offered OR target OR talks) (EuroLeague OR EuroCup) when:14d"
        )
        + "&hl=en-US&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:basketnews.com (linked OR interest OR signs OR agrees OR "
            "offered OR target OR talks) (EuroLeague OR EuroCup) when:14d"
        )
        + "&hl=en-US&gl=US&ceid=US:en"
    ),
]

HALF_LIFE_DAYS = 7.0
TRENDING_MIN_OUTLETS = 2
TRENDING_MIN_CONF = 20.0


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
    host = urlparse(url).netloc.lower()
    if "basketnews" in host or "BasketNews" in title:
        return "BasketNews"
    if "eurohoops" in host or "Eurohoops" in title:
        return "Eurohoops"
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

    written = skipped = 0
    seen_urls: set[str] = set()
    for feed in FEEDS:
        try:
            xml = httputil.get(feed).text
        except Exception as exc:
            print(f"warn: feed failed {feed}: {exc}", file=sys.stderr)
            continue
        try:
            items = _items(xml)
        except ET.ParseError as exc:
            print(f"warn: bad XML {feed}: {exc}", file=sys.stderr)
            continue
        for item in items:
            title, url = item["title"], item["link"]
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            parsed = parse_claim_headline(title)
            if not parsed:
                continue
            pid = resolve_player(parsed.name, index)
            if not pid:
                skipped += 1
                continue
            outlet = _outlet(url, title)
            published = _parse_pub(item["pub"], today_s)
            conf = claim_base_confidence(parsed.claim_type, outlet) * _decay(
                published, today
            )
            status = "reported" if parsed.claim_type in ("agreement", "signing") else "rumour"
            # Upsert by unique (player_id, source_url)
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

    # Two-source trending gate: ≥2 distinct outlets, decayed conf sum ≥ floor
    conn.execute("UPDATE claims SET trending = 0")
    by_player: dict[str, list] = defaultdict(list)
    for row in conn.execute(
        """SELECT claim_id, player_id, source_outlet, confidence, published_at
           FROM claims WHERE published_at >= date(?, '-14 days')""",
        (today_s,),
    ):
        by_player[row["player_id"]].append(row)

    trending_ids: list[int] = []
    scores: list[tuple[float, str]] = []
    for pid, rows in by_player.items():
        outlets = {r["source_outlet"] for r in rows if r["source_outlet"] != "press"}
        if len(outlets) < TRENDING_MIN_OUTLETS:
            continue
        score = sum(float(r["confidence"]) for r in rows)
        if score < TRENDING_MIN_CONF:
            continue
        scores.append((score, pid))
        trending_ids.extend(int(r["claim_id"]) for r in rows)

    scores.sort(reverse=True)
    top_players = {pid for _, pid in scores[:10]}
    for row in conn.execute("SELECT claim_id, player_id FROM claims"):
        if row["player_id"] in top_players and int(row["claim_id"]) in set(trending_ids):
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
        f"ok: claims wrote/updated {written}, unresolved dropped {skipped}, "
        f"trending players {len(top_players)}"
    )


if __name__ == "__main__":
    main()
