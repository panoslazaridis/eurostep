"""Current club.

One current roster wins. Several current rosters use the newest snapshot date.
A remaining tie keeps the stats club. No current roster keeps the stats club.
"""
from __future__ import annotations

import sys


def current_club(
    roster_clubs: list[tuple[str, str]],
    stats_club: str | None,
    *,
    player_id: str | None = None,
) -> str | None:
    if not roster_clubs:
        return stats_club
    clubs = {team_id for team_id, _date in roster_clubs}
    if len(clubs) == 1:
        return next(iter(clubs))
    newest = max(date for _team_id, date in roster_clubs)
    leaders = {team_id for team_id, date in roster_clubs if date == newest}
    if len(leaders) == 1:
        return next(iter(leaders))
    print(
        f"current club conflict: {player_id or '?'} "
        f"rosters {sorted(leaders)} on {newest}; keeping stats club {stats_club}",
        file=sys.stderr,
    )
    return stats_club
