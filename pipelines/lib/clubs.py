"""Club-name helpers used by roster movement detection.

The matching rules are unchanged. Phase 3 owns club identity fixes.
"""
from __future__ import annotations

import re


def norm_club(text: str | None) -> str:
    if not text:
        return ""
    t = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    # Drop common legal / city noise for same-club re-registration checks.
    for noise in (
        " bc",
        " basketball",
        " club",
        " sk",
        " kk",
        " piraeus",
        " istanbul",
        " athens",
        " milano",
        " munich",
    ):
        t = t.replace(noise.strip(), " ")
    return " ".join(t.split())


def same_club(last_team: str | None, club_name: str | None, club_code: str) -> bool:
    lt = norm_club(last_team)
    if not lt or lt in {"", "--", "-"}:
        return False
    if lt == norm_club(club_code):
        return True
    cn = norm_club(club_name)
    if cn and (lt in cn or cn in lt):
        return True
    # Shared tokens (e.g. "olympiacos" vs "olympiacos piraeus")
    lt_toks = set(lt.split())
    cn_toks = set(cn.split())
    return bool(lt_toks & cn_toks) and len(lt_toks & cn_toks) >= 1
