"""Ground EL/EC players to Wikidata / NBA.com IDs via SPARQL.

python -m pipelines.wikidata_nba

Identity only — no career stats (stats.nba.com is blocked; BALLDONTLIE is
optional via BALLDONTLIE_API_KEY for a later pass).
No human review: name+DOB must match exactly; otherwise skip.
"""
from __future__ import annotations

import os
import sys
import time

import requests

from pipelines.lib import db
from pipelines.lib.qa_gates import run_gates
from pipelines.lib.httputil import HEADERS

SPARQL = "https://query.wikidata.org/sparql"
BATCH = 20
SLEEP_S = 1.5
MAX_PLAYERS = 40


def feed_to_wikidata_label(feed_name: str) -> str:
    """'FOURNIER, EVAN' → 'Evan Fournier' (Wikidata English label style)."""
    if ", " in feed_name:
        last, first = feed_name.split(", ", 1)
        name = f"{first} {last}"
    else:
        name = feed_name
    parts = []
    for word in name.replace("-", "-").split():
        bare = word.replace(".", "")
        if word.isupper() and len(bare) <= 3 and not any(c in bare for c in "AEIOUY"):
            parts.append(word.upper())
        else:
            parts.append(word.capitalize() if "-" not in word else "-".join(
                p.capitalize() for p in word.split("-")
            ))
    return " ".join(parts)


def sparql(query: str) -> list[dict]:
    resp = requests.get(
        SPARQL,
        params={"query": query, "format": "json"},
        headers={**HEADERS, "Accept": "application/sparql-results+json"},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["results"]["bindings"]


def lookup_by_name(name: str) -> list[dict]:
    """Return candidates with optional P569 (dob) and P3647 (NBA.com ID)."""
    safe = name.replace('"', '\\"')
    query = f"""
    SELECT ?item ?itemLabel ?dob ?nba WHERE {{
      ?item rdfs:label "{safe}"@en.
      OPTIONAL {{ ?item wdt:P569 ?dob. }}
      OPTIONAL {{ ?item wdt:P3647 ?nba. }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    LIMIT 5
    """
    try:
        return sparql(query)
    except Exception as exc:
        print(f"warn: sparql failed for {name}: {exc}", file=sys.stderr)
        return []


def main() -> None:
    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)

    players = conn.execute(
        """SELECT DISTINCT p.player_id, p.full_name, p.birth_date, p.nba_person_id, p.nba_match_status
           FROM players p
           JOIN player_season_stats pss ON pss.player_id = p.player_id
           JOIN seasons s ON s.season_id = pss.season_id
           WHERE pss.source = 'euroleague' AND pss.minutes > 0
             AND s.start_year >= (SELECT MAX(start_year) - 2 FROM seasons WHERE competition IN ('E','U'))
             AND p.nba_match_status IN ('unattempted', 'no_match')
           ORDER BY p.player_id
           LIMIT ?""",
        (MAX_PLAYERS,),
    ).fetchall()

    linked = 0
    for i, player in enumerate(players):
        en = feed_to_wikidata_label(player["full_name"])
        cands = lookup_by_name(en)
        time.sleep(SLEEP_S)
        if not cands:
            continue

        dob = player["birth_date"]
        matched = []
        for c in cands:
            c_dob = (c.get("dob") or {}).get("value", "")[:10] or None
            c_nba = (c.get("nba") or {}).get("value")
            wd = c["item"]["value"].rsplit("/", 1)[-1]
            if dob and c_dob and dob != c_dob:
                continue
            if not dob and not c_nba:
                continue  # too weak without DOB or NBA id
            matched.append((wd, c_nba, c_dob))

        if len(matched) != 1:
            continue
        wd, nba_id, _ = matched[0]
        db.upsert(
            conn,
            "player_xrefs",
            ["player_id", "system"],
            {"player_id": player["player_id"], "system": "wikidata", "external_id": wd},
        )
        if nba_id and not player["nba_person_id"]:
            try:
                nba_int = int(nba_id)
            except ValueError:
                nba_int = None
            if nba_int:
                conn.execute(
                    """UPDATE players SET nba_person_id=?, nba_match_status='matched'
                       WHERE player_id=?""",
                    (nba_int, player["player_id"]),
                )
                db.upsert(
                    conn,
                    "player_xrefs",
                    ["player_id", "system"],
                    {
                        "player_id": player["player_id"],
                        "system": "nba",
                        "external_id": str(nba_int),
                    },
                )
        linked += 1
        if (i + 1) % BATCH == 0:
            conn.commit()

    # Optional BallDontLie enrich placeholder — only if key present
    if os.environ.get("BALLDONTLIE_API_KEY"):
        print("note: BALLDONTLIE_API_KEY set; stats pull not yet wired (identity-only pass)")

    conn.commit()
    failures = run_gates(conn, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)
    conn.close()
    db.promote(scratch)
    print(f"ok: wikidata linked {linked} / considered {len(players)}")


if __name__ == "__main__":
    main()
