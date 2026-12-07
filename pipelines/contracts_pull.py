"""High-confidence contract end years from public headlines.

python -m pipelines.contracts_pull

No salaries. No human review — unresolved or weak headlines are dropped.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

from pipelines.lib import db, httputil
from pipelines.lib.contract_parse import parse_contract_headline
from pipelines.lib.qa_gates import run_gates
from pipelines.lib.resolve import build_name_index, resolve_player

FEEDS = [
    "https://www.eurohoops.net/en/feed/",
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:eurohoops.net (signs OR extends OR agrees OR inks) "
            "(until OR through) when:30d"
        )
        + "&hl=en-US&gl=US&ceid=US:en"
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus(
            "site:basketnews.com (signs OR extends OR agrees) "
            "(until OR through OR contract) EuroLeague when:30d"
        )
        + "&hl=en-US&gl=US&ceid=US:en"
    ),
]


def _items(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    out = []
    for item in root.findall("./channel/item"):
        out.append({
            "title": (item.findtext("title") or "").strip(),
            "link": (item.findtext("link") or "").strip(),
            "pub": (item.findtext("pubDate") or "").strip(),
        })
    return out


def _outlet(url: str, title: str) -> str:
    if "basketnews" in url.lower() or "BasketNews" in title:
        return "BasketNews"
    if "eurohoops" in url.lower() or "Eurohoops" in title:
        return "Eurohoops"
    return "press"


def main() -> None:
    today = dt.date.today().isoformat()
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
            parsed = parse_contract_headline(title)
            if not parsed:
                continue
            pid = resolve_player(parsed.name, index)
            if not pid:
                skipped += 1
                continue
            announced = today
            # Try RFC2822 date → ISO
            if item["pub"]:
                try:
                    announced = dt.datetime.strptime(
                        item["pub"][:25], "%a, %d %b %Y %H:%M:%S"
                    ).date().isoformat()
                except ValueError:
                    pass
            db.upsert(
                conn,
                "contracts",
                ["player_id", "contract_end_year", "source_url"],
                {
                    "player_id": pid,
                    "contract_end_year": parsed.end_year,
                    "announced_on": announced,
                    "provenance": "reported",
                    "source_url": url,
                    "source_outlet": _outlet(url, title),
                    "confidence": parsed.confidence,
                },
            )
            written += 1

    conn.commit()
    failures = run_gates(conn, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)
    conn.close()
    db.promote(scratch)
    print(f"ok: contracts wrote {written} (dropped unresolved {skipped})")


if __name__ == "__main__":
    main()
