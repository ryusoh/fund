"""Search committed thesis and dossier text and review quarterly claim trackers.

Adapted from engine/processors/markdown_processor.py at 2115c86d5a9027bb51cbbc8a4d0175080732e4e6.
Copyright 2026 Leo Liu. Apache-2.0, see ../filings/LICENSE and ../filings/NOTICE.
Fund changes: stream original lines, resolve Git blobs, preserve escaped pipes,
reject ambiguous rows and return review candidates for both tracker layouts.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
Row = dict[str, Any]
TRACKER = "management claim tracker"
COLUMNS = [
    "Quarter / Event",
    "Operating Question",
    "Management Claim & Conditions",
    "Subsequent Actions & Verified Outcome",
    "Delta",
]


def _cells(line: str) -> list[str]:
    text = line.strip().removeprefix("|")
    # Backslashes escape the following character in pairs. Only an unescaped pipe splits cells.
    cells: list[str] = []
    current: list[str] = []
    for token in re.findall(r"\\.|.", text):
        if token == "|":
            cells.append("".join(current).strip())
            current.clear()
        else:
            current.append("|" if token == r"\|" else token)
    if current:
        cells.append("".join(current).strip())
    return cells


def _commitment(headers: list[str], cells: list[str]) -> Row:
    if headers == COLUMNS:
        period, question, claim, outcome, delta = cells
        return dict(
            period=period,
            question=question,
            claim=claim,
            outcome=outcome,
            delta=delta,
            nextTest=f"Check the next dated issuer disclosure on {question}.",
        )
    if (
        len(headers) >= 4
        and headers[0] == "Claim"
        and headers[-1] == "Next test"
        and all(re.fullmatch(r"Q[1-4] \d{4}", h) for h in headers[1:-1])
        and headers[1:-1] == sorted(headers[1:-1], key=lambda h: (h[3:], h[1]))
    ):
        return dict(
            period=headers[1],
            question=cells[0],
            claim=cells[1],
            outcome=f"{headers[-2]}: {cells[-2]}",
            nextTest=cells[-1],
        )
    return {}


def _table_row(headers: list[str], width: int, line: str, tracker: bool) -> Row:
    cells = _cells(line)
    row: Row = dict(headers=headers, tracker=tracker)
    if not (len(cells) == len(headers) == len(set(headers)) == width and all(headers)):
        return dict(row, gap="Ambiguous table columns")
    row["cells"] = cells
    if tracker:
        candidate = _commitment(headers, cells)
        if not candidate or not all(cells):
            return dict(row, gap="Unsupported or incomplete management claim")
        row["commitment"] = candidate
    return row


def _starts_table(lines: list[str], i: int) -> bool:
    if "|" not in lines[i] or i + 1 >= len(lines):
        return False
    rule = _cells(lines[i + 1])
    return len(rule) > 1 and all(re.fullmatch(r":?-{3,}:?", cell) for cell in rule)


def parse(text: str) -> Iterator[Row]:
    """Yield searchable source lines. Fences cannot create headings or commitments."""
    lines = text.splitlines()
    heading = fence = ""
    tracker = False
    i = 0
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        i += 1
        if fence:
            if stripped.startswith(fence) and not stripped.strip(fence[0]):
                fence = ""
            continue
        if start := re.match(r"`{3,}|~{3,}", stripped):
            fence = start.group()
            continue
        if match := re.match(r"^ {0,3}#{1,6}\s+(.+)$", raw):
            heading = match[1].strip()
            tracker = TRACKER in heading.casefold()
        if stripped.casefold().startswith(f"**{TRACKER}**"):
            tracker = True
        if stripped:
            yield dict(heading=heading, line=i, raw=raw)
        if not _starts_table(lines, i - 1):
            continue
        headers = _cells(raw)
        width = len(_cells(lines[i]))
        header_line = i
        i += 1
        while i < len(lines) and "|" in lines[i] and not re.match(r"^ {0,3}#", lines[i]):
            row = _table_row(headers, width, lines[i], tracker or headers == COLUMNS)
            yield dict(row, heading=heading, line=i + 1, raw=lines[i], headerLine=header_line)
            i += 1
        tracker = False


def _git(*args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(ROOT), *args], timeout=15, stderr=subprocess.PIPE
        ).decode("utf-8")
    except subprocess.CalledProcessError as exc:
        raise ValueError("Cannot read the requested research revision") from exc


def search(
    revision: str,
    *,
    path: str | None = None,
    section: str = "",
    query: str = "",
    commitments: bool = False,
    allow_missing: bool = False,
) -> list[Row]:
    """Restrict reads to regular Markdown blobs under the two research roots."""
    pin = _git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").strip()
    tree = _git("ls-tree", "-rz", pin, "--", "docs/thesis/", "docs/research/tickers/")
    files = {}
    for entry in tree.split("\0"):
        if entry.endswith(".md") and entry.startswith("100"):
            meta, name = entry.split("\t", 1)
            files[name] = meta.split()[2]
    if path is not None and path not in files and not allow_missing:
        raise ValueError("Choose a committed thesis or ticker dossier")
    hits = []
    for name, blob in files.items():
        if path is not None and path != name:
            continue
        for row in parse(_git("cat-file", "blob", blob)):
            if commitments and not row.get("tracker"):
                continue
            if section.casefold() not in row["heading"].casefold():
                continue
            if any(query.casefold() in s.casefold() for s in (row["raw"], *row.get("cells", []))):
                hits.append(dict(row, path=name, revision=pin))
    return hits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--path")
    parser.add_argument("--section", default="")
    parser.add_argument("--query", default="")
    parser.add_argument("--commitments", action="store_true")
    try:
        print(json.dumps(search(**vars(parser.parse_args(argv))), ensure_ascii=False, indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
