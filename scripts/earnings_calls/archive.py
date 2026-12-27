"""Versioned local evidence. Only the first successful observation starts visibility."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / ".agents/state/earnings_calls"
Row = dict[str, Any]

# Latest reported fiscal periods at the 2026-12-27 portfolio snapshot.
LATEST = {
    "AEHR": "2027Q1",
    "ANET": "2026Q3",
    "AVGO": "2026Q4",
    "CBRS": "2026Q3",
    "CLS": "2026Q3",
    "GOOG": "2026Q3",
    "MRVL": "2027Q3",
    "NVDA": "2027Q3",
    "PDD": "2026Q3",
    "PLAB": "2026Q4",
    "TSM": "2026Q3",
}


def portfolio(root: Path = ROOT) -> list[str]:
    holdings = json.loads((root / "data/holdings_details.json").read_text())
    watch = json.loads((root / "data/analysis/watchlist.json").read_text())["tickers"]
    return sorted(set(holdings) | set(watch))


def periods(latest: str, count: int = 8) -> list[str]:
    if (
        not isinstance(latest, str)
        or not re.fullmatch(r"20[0-9]{2}Q[1-4]", latest)
        or not 1 <= count <= 80
    ):
        raise ValueError("Expected YYYYQ1..YYYYQ4 and 1..80 quarters")
    end = int(latest[:4]) * 4 + int(latest[-1])
    return [f"{i//4}Q{i%4+1}" for i in range(end - count, end)]


@contextmanager
def archive(*, write: bool = False) -> Iterator[sqlite3.Connection]:
    folder = Path(os.environ.get("FUND_CALLS_DIR", DEFAULT)).expanduser().absolute()
    if write:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "calls.sqlite"
    if folder.is_symlink() or folder.stat().st_mode & 0o077 or path.is_symlink():
        raise ValueError("Use a private earnings directory (0700)")
    if write:
        path.touch(mode=0o600, exist_ok=True)
    if path.stat().st_mode & 0o077:
        raise ValueError("Use a private archive (0600)")
    db = sqlite3.connect(path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True)
    try:
        db.row_factory = sqlite3.Row
        if write:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS files (sha TEXT PRIMARY KEY, content BLOB);
                CREATE TABLE IF NOT EXISTS calls (
                    id TEXT PRIMARY KEY, symbol TEXT, period TEXT, kind TEXT, url TEXT,
                    sha TEXT, observed TEXT, turns TEXT, parent TEXT, model TEXT
                );
                CREATE INDEX IF NOT EXISTS lookup ON calls(symbol, period, observed);
            """)
        yield db
    finally:
        db.close()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _identity(*fields: str) -> str:
    return digest(json.dumps(fields).encode())


def store(
    db: sqlite3.Connection,
    symbol: str,
    period: str,
    kind: str,
    url: str,
    data: bytes,
    turns: list[Row],
    *,
    parent: str = "",
    model: str = "",
) -> str:
    periods(period, 1)
    if not data or (not turns and kind != "audio"):
        raise ValueError("Empty call")
    sha = digest(data)
    body = json.dumps(turns, ensure_ascii=False, sort_keys=True)
    key = _identity(symbol, period, kind, url, sha, body, parent, model)
    now = dt.datetime.now(dt.UTC).isoformat()
    with db:
        db.execute("INSERT OR IGNORE INTO files VALUES (?,?)", (sha, data))
        db.execute(
            "INSERT OR IGNORE INTO calls VALUES (?,?,?,?,?,?,?,?,?,?)",
            (key, symbol, period, kind, url, sha, now, body, parent, model),
        )
    return key


def content(db: sqlite3.Connection, sha: str) -> bytes:
    row = db.execute("SELECT content FROM files WHERE sha=?", (sha,)).fetchone()
    if not row or digest(row[0]) != sha:
        raise ValueError("Missing or corrupt archive file")
    return bytes(row[0])


def records(db: sqlite3.Connection, symbol: str, period: str, cutoff: dt.datetime) -> list[Row]:
    rows = db.execute(
        """SELECT * FROM calls WHERE symbol=? AND period=? AND observed<=?
                       ORDER BY CASE kind WHEN 'issuer' THEN 1 WHEN 'third-party' THEN 2
                       WHEN 'machine' THEN 3 ELSE 4 END, observed DESC, id""",
        (symbol, period, cutoff.astimezone(dt.UTC).isoformat()),
    )
    result = []
    for row in rows:
        fields = ("symbol", "period", "kind", "url", "sha", "turns", "parent", "model")
        if row["id"] != _identity(*(row[key] for key in fields)):
            raise ValueError("Invalid call identity")
        result.append(dict(row))
    return result
