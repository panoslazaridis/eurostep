"""RSS item parse shared by the claims and contracts pulls."""
from __future__ import annotations

import xml.etree.ElementTree as ET


def rss_items(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    return [
        {
            "title": (item.findtext("title") or "").strip(),
            "link": (item.findtext("link") or "").strip(),
            "pub": (item.findtext("pubDate") or "").strip(),
        }
        for item in root.findall("./channel/item")
    ]
