"""Store Wikidata citizenships for players whose name and birth date match.

python -m pipelines.nationalities_pull

EuroLeague Country and birth country are not written here. A player with no
unique name-and-birth-date match keeps nationalities empty.
"""
from __future__ import annotations

import json
import sys
import time

import requests

from pipelines.lib import db
from pipelines.lib.httputil import HEADERS
from pipelines.lib.nationalities import nationalities_from_wikidata
from pipelines.wikidata_nba import feed_to_wikidata_label

API = "https://www.wikidata.org/w/api.php"
SLEEP_S = 0.2


def _get(params: dict) -> dict:
    resp = requests.get(API, params={**params, "format": "json"}, headers=HEADERS, timeout=40)
    resp.raise_for_status()
    time.sleep(SLEEP_S)
    return resp.json()


def _claim_ids(entity: dict, prop: str) -> list[str]:
    ids = []
    for claim in entity.get("claims", {}).get(prop, []):
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, dict) and value.get("id"):
            ids.append(value["id"])
        elif isinstance(value, dict) and value.get("time"):
            ids.append(value["time"])
    return ids


def _dob(entity: dict) -> str | None:
    times = _claim_ids(entity, "P569")
    if not times:
        return None
    # Wikidata time looks like +1995-08-06T00:00:00Z
    raw = times[0].lstrip("+")
    return raw[:10]


def match_entity(name: str, birth_date: str) -> dict | None:
    search = _get({
        "action": "wbsearchentities",
        "search": name,
        "language": "en",
        "type": "item",
        "limit": 5,
    })
    ids = [hit["id"] for hit in search.get("search", []) if hit.get("id")]
    if not ids:
        return None
    payload = _get({
        "action": "wbgetentities",
        "ids": "|".join(ids),
        "props": "claims|labels",
        "languages": "en",
    })
    matched = []
    for qid in ids:
        entity = (payload.get("entities") or {}).get(qid) or {}
        if _dob(entity) == birth_date:
            matched.append(entity)
    if len(matched) != 1:
        return None
    return matched[0]


def labels_for(qids: list[str]) -> dict[str, str]:
    if not qids:
        return {}
    payload = _get({
        "action": "wbgetentities",
        "ids": "|".join(qids),
        "props": "labels",
        "languages": "en",
    })
    out = {}
    for qid, entity in (payload.get("entities") or {}).items():
        label = ((entity.get("labels") or {}).get("en") or {}).get("value")
        if label:
            out[qid] = label
    return out


def main() -> None:
    conn = db.connect()
    db.migrate(conn)
    players = conn.execute(
        """SELECT p.player_id, p.full_name, p.birth_date
           FROM players p
           WHERE p.birth_date IS NOT NULL
             AND (p.nationalities IS NULL OR p.nationalities = '' OR p.nationalities = '[]')
             AND NOT EXISTS (
               SELECT 1 FROM roster_snapshots rs
               WHERE rs.player_id = p.player_id
                 AND rs.season_id IN ('E2026', 'U2026')
             )
           ORDER BY p.player_id"""
    ).fetchall()
    stored = 0
    skipped = 0
    for player in players:
        name = feed_to_wikidata_label(player["full_name"])
        try:
            entity = match_entity(name, player["birth_date"])
        except Exception as exc:
            print(f"warn: wikidata failed for {player['player_id']}: {exc}", file=sys.stderr)
            skipped += 1
            continue
        if entity is None:
            skipped += 1
            continue
        qids = []
        for claim in entity.get("claims", {}).get("P27", []):
            value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
            if value.get("id"):
                qids.append(value["id"])
        try:
            labels = labels_for(qids)
        except Exception as exc:
            print(f"warn: label fetch failed for {player['player_id']}: {exc}", file=sys.stderr)
            skipped += 1
            continue
        names = nationalities_from_wikidata(entity, labels)
        if not names:
            skipped += 1
            continue
        conn.execute(
            "UPDATE players SET nationalities = ? WHERE player_id = ?",
            (json.dumps(names, ensure_ascii=False), player["player_id"]),
        )
        stored += 1
        if stored % 25 == 0:
            conn.commit()
    conn.commit()
    conn.close()
    print(f"ok: nationalities stored {stored}, unmatched or empty {skipped}, considered {len(players)}")


if __name__ == "__main__":
    main()
