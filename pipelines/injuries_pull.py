"""Pull GDPR-minimal player availability from public injury-report articles.

python -m pipelines.injuries_pull

Sources: Eurohoops relays of EuroLeague round injury reports (discovered via
Google News RSS). We store status only — never medical detail.

No human review: unresolved player names are dropped.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from urllib.parse import quote_plus

from pipelines.lib import db, httputil
from pipelines.lib.injury_parse import parse_injury_text, strip_html
from pipelines.lib.qa_gates import run_gates
from pipelines.lib.resolve import build_name_index, resolve_player
from pipelines.euroleague_pull import current_season_year

SEARCH = "https://www.eurohoops.net/en/?s=" + quote_plus("EuroLeague injury report")
OUTLET = "Eurohoops"
HREF_RE = re.compile(
    r'href="(https://www\.eurohoops\.net/en/euroleague/\d+/[^"]*injury[^"]*)"',
    re.I,
)


def discover_report_urls() -> list[tuple[str, str]]:
    """Return [(url, title)] for Eurohoops injury-report articles via site search."""
    try:
        html = httputil.get(SEARCH).text
    except Exception as exc:
        print(f"injury discovery failed: {exc}", file=sys.stderr)
        return []
    found: list[tuple[str, str]] = []
    seen = set()
    for url in HREF_RE.findall(html):
        if url in seen:
            continue
        seen.add(url)
        slug = url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
        found.append((url, slug))
    return found[:5]


def main() -> None:
    today = dt.date.today().isoformat()
    year = current_season_year()
    season_id = f"E{year}"

    urls = discover_report_urls()
    if not urls:
        print("ok: no injury-report articles discovered (site unchanged)")
        return

    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)
    index = build_name_index(conn)

    written = skipped = 0
    for url, title in urls:
        try:
            html = httputil.get(url).text
        except Exception as exc:
            print(f"warn: fetch failed {url}: {exc}", file=sys.stderr)
            continue
        text = strip_html(html)
        rows, round_n = parse_injury_text(text)
        for row in rows:
            pid = resolve_player(row.name, index)
            if not pid:
                skipped += 1
                continue
            db.upsert(
                conn,
                "injury_status",
                ["player_id", "as_of"],
                {
                    "player_id": pid,
                    "as_of": today,
                    "season_id": season_id,
                    "round": round_n,
                    "status": row.status,
                    "provenance": "reported",  # Eurohoops relay; not raw league HTML
                    "source_url": url,
                    "source_outlet": OUTLET,
                },
            )
            written += 1
        print(f"{url}: {len(rows)} parsed, title={title[:60]!r}")

    conn.commit()
    failures = run_gates(conn, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)
    conn.close()
    db.promote(scratch)
    print(f"ok: injury_status wrote {written} (dropped unresolved {skipped})")


if __name__ == "__main__":
    main()
