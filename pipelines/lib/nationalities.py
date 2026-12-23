"""Nationalities from a Wikidata item.

Only citizenship claims (P27) are nationalities. EuroLeague Country and birth
country are stored separately and are not relabelled as nationality.
"""
from __future__ import annotations


def nationalities_from_wikidata(entity: dict, labels: dict[str, str]) -> list[str]:
    names: list[str] = []
    for claim in entity.get("claims", {}).get("P27", []):
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        qid = value.get("id")
        label = labels.get(qid or "")
        if label and label not in names:
            names.append(label)
    return names
