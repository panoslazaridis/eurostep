"""Shared HTTP helpers for news / Wikidata pulls."""
from __future__ import annotations

import os
import time

import requests

HEADERS = {
    "User-Agent": "BasketIndex/0.1 (+https://github.com/panoslazaridis/eurostep; research bot; contact via repo)",
    "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
}

_last = 0.0
MIN_INTERVAL = 0.8


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    proxy = os.environ.get("EL_PROXY_URL") or os.environ.get("HTTP_PROXY")
    if proxy:
        s.proxies = {"http": proxy, "https": proxy}
    return s


def get(url: str, *, timeout: int = 30, ok_statuses: tuple[int, ...] = (200,)) -> requests.Response:
    global _last
    wait = MIN_INTERVAL - (time.monotonic() - _last)
    if wait > 0:
        time.sleep(wait)
    s = session()
    resp = s.get(url, timeout=timeout)
    _last = time.monotonic()
    if resp.status_code not in ok_statuses:
        raise RuntimeError(f"GET {url} -> {resp.status_code}")
    return resp
