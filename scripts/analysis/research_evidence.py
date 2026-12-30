"""Shared checks for dated, attributable private research evidence."""

import re
from datetime import date
from urllib.parse import urlparse

from scripts.analysis.valuation_consensus import Row


def text(value: object, words: int = 1) -> bool:
    return isinstance(value, str) and len(value.split()) >= words


def source_ok(item: Row, as_of: date) -> bool:
    link = item.get("source")
    if not isinstance(link, str) or re.search(r"\s", link):
        return False
    try:
        url = urlparse(link)
        if url.port == 0 or url.netloc.endswith(":"):
            return False
        when = date.fromisoformat(item["date"])
    except (KeyError, ValueError, TypeError):
        return False
    return (
        url.scheme == "https"
        and bool(url.hostname and url.path.strip("/"))
        and when <= as_of
        and text(item.get("locator"))
    )
