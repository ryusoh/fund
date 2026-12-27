"""Bounded public IR discovery and explicit fallback ingestion."""

from __future__ import annotations

import datetime as dt
import re
import sqlite3
from collections.abc import Iterator
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from pypdf.errors import PyPdfError

from scripts.analysis.watchlist_news import _host

from . import snapshots
from .archive import records, store
from .transcript import parse

IR = {
    "AEHR": "www.aehr.com/investor-relations/",
    "ANET": "investors.arista.com/Events/Events/default.aspx",
    "AVGO": "investors.broadcom.com/financial-information/quarterly-results",
    "CBRS": "investors.cerebras.ai/",
    "CLS": "corporate.celestica.com/events-and-presentations",
    "GOOG": "abc.xyz/investor/",
    "MRVL": "investor.marvell.com/news-events/events",
    "NVDA": "investor.nvidia.com/financial-info/quarterly-results/default.aspx",
    "PDD": "investor.pddholdings.com/investor-events",
    "PLAB": "photronicsinc.gcs-web.com/events-presentations",
    "TSM": "investor.tsmc.com/english/quarterly-results",
}
# Only these issuer-specific CDN tenants are trusted as publisher locations.
CDN = {"NVDA": "s201.q4cdn.com/141608511/", "ANET": "s21.q4cdn.com/861911615/"}
DIRECT = {
    (
        "NVDA",
        "2027Q3",
    ): "https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf",
    (
        "NVDA",
        "2027Q2",
    ): "https://s201.q4cdn.com/141608511/files/content_files/TRANSCRIPT_-NVIDIA-Corp-NVDA-US-Q2-2027-Earnings-Call-26-August-2026-5_00-PM-ET.pdf",
    (
        "TSM",
        "2026Q3",
    ): "https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/eba4fac72873bf546b669bd2b5d973df5c93215d/TSMC%203Q26%20Transcript.pdf",
    (
        "TSM",
        "2025Q4",
    ): "https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-01/51d09df96cd89ac19d65af39032b038dc2896a24/TSMC%204Q25%20Transcript.pdf",
}
MEDIA = re.compile(r"[.](?:mp3|mp4|wav|m4a|webm|ogg)$", re.I)


def issuer(symbol: str, url: str) -> bool:
    host = _host(url)
    if host == IR[symbol].split("/")[0]:
        return True
    path = unquote(urlsplit(url).path)
    return (
        symbol in CDN
        and (host + path).startswith(CDN[symbol])
        and ".." not in path
        and "%" not in path
        and "\\" not in path
    )


def download(url: str, *, media: bool = False) -> bytes:
    limit = (256 if media else 24) * 1024**2
    with requests.get(
        url,
        stream=True,
        timeout=(5, 30),
        allow_redirects=False,
        headers={"Accept-Encoding": "identity"},
    ) as response:
        if response.status_code != 200:
            raise ValueError(f"HTTP {response.status_code}")
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError("Call file too large")
    return bytes(data)


def _labels(label: str) -> set[str]:
    text = re.sub(r"[\s/_-]+", " ", unquote(label).upper())
    for n, ordinal in enumerate(("FIRST", "SECOND", "THIRD", "FOURTH"), 1):
        text = text.replace(ordinal + " QUARTER", f"Q{n}")
    matches = re.findall(
        r"(?:(?:Q([1-4])|([1-4])Q) ?(?:FY|FISCAL)? ?(20\d\d|\d\d)|" r"(20\d\d) ?Q([1-4]))(?!\d)",
        text,
    )
    return {
        ("20" + (year or year2)[-2:]) + "Q" + (q or q2 or q3) for q, q2, year, year2, q3 in matches
    }


def links(symbol: str, page: str, html: bytes, scope: str = "") -> Iterator[tuple[str, str, str]]:
    """Follow one level of call detail pages. Reject conflicting period labels."""
    if not html:
        return
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("a[href], audio[src], video[src], source[src]")[:500]:
        try:
            url = urldefrag(urljoin(page, str(tag.get("href") or tag.get("src"))))[0]
            if not issuer(symbol, url):
                continue
        except ValueError:
            continue
        title, path = tag.get_text(" ", strip=True), unquote(urlsplit(url).path)
        label = title + " " + path
        if re.search(
            r"\blatest\b|investor.day|analyst.day|fireside|technology.conference", label, re.I
        ):
            continue
        if not scope and not re.search(
            r"earnings|financial.results|quarterly.results", label, re.I
        ):
            continue
        found = _labels(title) | _labels(path) | ({scope} if scope else set())
        if len(found) != 1:
            continue
        period = found.pop()
        if MEDIA.search(urlsplit(url).path):
            yield period, "audio", url
        elif re.search("transcript", label, re.I):
            yield period, "issuer", url
        elif not scope:
            yield period, "event", url


def validate_audio(data: bytes) -> None:
    if len(data) < 12 or not (
        (data.startswith(b"RIFF") and data[8:12] == b"WAVE")
        or data.startswith((b"ID3", b"OggS", b"\x1aE\xdf\xa3"))
        or data[4:8] == b"ftyp"
        or (len(data) > 1 and data[0] == 255 and data[1] & 224 == 224)
    ):
        raise ValueError("Invalid recording")


class Backfill:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.cache: dict[str, bytes] = {}
        self.errors: dict[str, str] = {}

    def fetch(self, url: str, media: bool = False) -> bytes:
        if url in self.errors:
            return b""
        if url in self.cache:
            return self.cache[url]
        try:
            data = download(url, media=media)
            if not media and (url.startswith(snapshots.BASE) or len(data) < 1_000_000):
                self.cache[url] = data
            if not data:
                raise ValueError("Empty response")
            return data
        except (requests.RequestException, ValueError) as exc:
            self.errors[url] = str(exc)[:300]
            return b""

    def ingest(self, symbol: str, period: str, kind: str, url: str, data: bytes) -> bool:
        if not data:
            return False
        try:
            if kind == "audio":
                validate_audio(data)
                turns = []
            else:
                turns = (
                    snapshots.extract(url, data, symbol, period)
                    if url in snapshots.candidates(symbol, period)
                    else parse(data)
                )
                if not turns:
                    return False
                text = " ".join(t["text"] for t in turns)
                if len(text) < 5000 or not any(t["section"] == "qa" for t in turns):
                    raise ValueError("Short transcript or Q&A not found")
            store(self.db, symbol, period, kind, url, data, turns)
            return True
        except (ValueError, KeyError, IndexError, TypeError, PyPdfError) as exc:
            self.errors[f"{symbol}/{period} {url}"] = str(exc)[:200]
            return False

    def official(self, symbol: str, window: list[str]) -> None:
        home = "https://" + IR[symbol]
        pages = [(home, "")]
        if symbol == "TSM":
            pages.extend((f"{home}/{p[:4]}/q{p[-1]}", p) for p in window)
        assets = {(p, "issuer", u) for (s, p), u in DIRECT.items() if s == symbol and p in window}
        for url, scope in pages:
            for p, kind, target in links(symbol, url, self.fetch(url), scope):
                if p not in window:
                    continue
                if kind == "event":
                    if len(pages) < 32 and (target, p) not in pages:
                        pages.append((target, p))
                else:
                    assets.add((p, kind, target))
        for period, kind, url in sorted(assets)[:64]:
            if any(p != period and target == url for p, _, target in assets):
                self.errors[url] = "Cross-quarter asset"
                continue
            self.ingest(symbol, period, kind, url, self.fetch(url, kind == "audio"))

    def secondary_links(self, symbol: str) -> dict[str, str]:
        base = f"https://stockanalysis.com/stocks/{symbol.lower()}/transcripts/"
        page = self.fetch(base)
        if not page:
            return {}
        result = {}
        for tag in BeautifulSoup(page, "html.parser").select("a[href]"):
            try:
                url = urljoin(base, str(tag["href"]))
            except ValueError:
                continue
            match = re.fullmatch(re.escape(base) + r"\d+-q([1-4])-(20\d\d)/", url)
            if match:
                result[match[2] + "Q" + match[1]] = url
        return result

    def fill(self, symbol: str, window: list[str], *, secondary: bool) -> None:
        if symbol in IR:
            self.official(symbol, window)
        if not secondary:
            return
        live = self.secondary_links(symbol)
        if symbol == "AEHR":
            live.setdefault(
                "2027Q1",
                "https://www.fool.com/earnings/call-transcripts/2026/11/03/aehr-test-systems-aehr-q1-2027-earnings-call-transcript/",
            )
        if symbol == "CBRS":
            live.setdefault(
                "2026Q3",
                "https://finance.yahoo.com/quote/CBRS/earnings/CBRS-Q3-2026-earnings_call-731670.html",
            )
        for p in window:
            rows = records(self.db, symbol, p, dt.datetime.now(dt.UTC))
            if any(r["kind"] in ("issuer", "third-party") for r in rows):
                continue
            for url in ([live[p]] if p in live else []) + snapshots.candidates(symbol, p):
                if self.ingest(symbol, p, "third-party", url, self.fetch(url)):
                    break
