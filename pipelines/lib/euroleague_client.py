"""Single access point for all Euroleague data feeds.

Combines the euroleague-api package (player season stats, standings) with
the raw api-live.euroleague.net v2 feeds the package does not wrap (games,
clubs, people/rosters). Every endpoint the pipelines touch goes through
this module, so a feed change is a one-file fix.

Honours EL_PROXY_URL so a datacenter-IP block on GitHub runners is a
one-secret fix rather than a redesign (see docs/spike-notes.md).
"""
from __future__ import annotations

import os
import time
from typing import Any

import requests

V2 = "https://api-live.euroleague.net/v2"
HEADERS = {
    "Accept": "application/json",
    # Browser-like UA — datacenter-friendly feeds sometimes 200 empty bodies
    # (or soft-block) on the short compatible token.
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
}


class FeedError(RuntimeError):
    pass


def _flatten(df) -> list[dict]:
    """pandas DataFrame -> plain list of dicts; keeps the rest of the
    pipeline pandas-free."""
    return df.to_dict(orient="records")


def pick(row: dict, *candidates: str) -> Any:
    for key in candidates:
        if key in row and row[key] is not None:
            return row[key]
    return None


class EuroleagueClient:
    def __init__(self, competition: str):
        if competition not in ("E", "U"):
            raise ValueError(f"competition must be 'E' or 'U', got {competition!r}")
        self.competition = competition
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        proxy = os.environ.get("EL_PROXY_URL")
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

    def season_id(self, year: int) -> str:
        return f"{self.competition}{year}"

    # -- raw v2 feeds ------------------------------------------------------

    # Feed rate-limits bursts (429 observed at ~2 req/s sustained).
    MIN_REQUEST_INTERVAL = 0.6
    _last_request = 0.0

    def _get(self, url: str, ok_missing: bool = False):
        last_status = None
        for attempt in range(5):
            wait = EuroleagueClient.MIN_REQUEST_INTERVAL - (time.monotonic() - EuroleagueClient._last_request)
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self.session.get(url, timeout=30)
            except requests.RequestException:
                if attempt == 4:
                    raise
                time.sleep(2**attempt)
                continue
            finally:
                EuroleagueClient._last_request = time.monotonic()
            if resp.status_code == 200:
                if not (resp.text or "").strip():
                    # Empty 200s show up under rate pressure; retry.
                    last_status = 200
                    time.sleep(2 ** attempt)
                    continue
                try:
                    return resp.json()
                except ValueError:
                    last_status = 200
                    time.sleep(2 ** attempt)
                    continue
            if resp.status_code in (400, 404) and ok_missing:
                return None
            last_status = resp.status_code
            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                time.sleep(max(float(retry_after) if retry_after else 0, 5 * (attempt + 1)))
            else:
                time.sleep(2**attempt)
        raise FeedError(f"HTTP {last_status} for {url}")

    def get_clubs(self, year: int) -> list[dict]:
        url = f"{V2}/competitions/{self.competition}/seasons/{self.season_id(year)}/clubs"
        payload = self._get(url, ok_missing=True)
        return payload.get("data", []) if payload else []

    def get_people(self, year: int, club_code: str) -> list[dict]:
        url = (
            f"{V2}/competitions/{self.competition}/seasons/"
            f"{self.season_id(year)}/clubs/{club_code}/people"
        )
        payload = self._get(url, ok_missing=True)
        return payload or []

    def get_games(self, year: int) -> list[dict]:
        url = f"{V2}/competitions/{self.competition}/seasons/{self.season_id(year)}/games"
        payload = self._get(url, ok_missing=True)
        return payload.get("data", []) if payload else []

    def get_game_stats(self, year: int, gamecode: int) -> dict | None:
        """Box score for one game (local/road players + team totals).

        Endpoint: /competitions/{E|U}/seasons/{id}/games/{gamecode}/stats
        Returns None when the game has no stats yet (upcoming / feed lag).
        """
        url = (
            f"{V2}/competitions/{self.competition}/seasons/"
            f"{self.season_id(year)}/games/{gamecode}/stats"
        )
        return self._get(url, ok_missing=True)

    # -- euroleague-api package endpoints ---------------------------------

    def get_player_season_stats(self, year: int) -> list[dict]:
        """Accumulated (total) traditional stats for one season.
        Returns [] when the season has no stats yet (pre-season)."""
        from euroleague_api.player_stats import PlayerStats

        try:
            df = PlayerStats(competition=self.competition).get_player_stats_single_season(
                endpoint="traditional", season=year, statistic_mode="Accumulated"
            )
        except Exception as exc:  # package raises on 404/empty seasons
            if _looks_like_missing(exc):
                return []
            raise
        return _flatten(df)

    def get_standings(self, year: int, round_number: int) -> list[dict]:
        from euroleague_api.standings import Standings

        try:
            df = Standings(competition=self.competition).get_standings(
                season=year, round_number=round_number
            )
        except Exception as exc:
            if _looks_like_missing(exc):
                return []
            raise
        return _flatten(df)


def _looks_like_missing(exc: Exception) -> bool:
    text = str(exc)
    return any(marker in text for marker in ("404", "400", "No data", "empty"))
