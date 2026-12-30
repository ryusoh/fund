"""Stream historical model inputs from the pinned first-parent tree, including removals."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from collections.abc import Iterator
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from scripts.agents import outcome_review
from scripts.analysis import valuation_inputs
from scripts.analysis.valuation_consensus import Row
from scripts.utils import strict_json

# The initial GOOG source lagged the published inputs until f80ae5127.
STALE_IMPORT = ("9a21c193a8a05cba91c8921edf8e738771fa5f9f", "GOOG")
PATHS = (
    "data/analysis/[A-Z]*.json",
    "data/analysis/[A-Z]*.evidence.jsonl",
    "valuation/assumptions/*.json",
    "valuation/evidence/*.jsonl",
    "docs/thesis/[A-Z]*.md",
)
SOURCE = re.compile(
    r"(?:data/analysis|valuation/assumptions|valuation/evidence|docs/thesis)/"
    r"([A-Z][A-Z0-9.-]*?)(\.evidence\.jsonl|\.jsonl|\.json|\.md)"
)


def _batch(root: Path, ids: list[str]) -> Iterator[str]:
    for start in range(0, len(ids), 64):
        group = ids[start : start + 64]
        data = BytesIO(
            subprocess.check_output(
                ["git", "cat-file", "--batch"],
                cwd=root,
                input=("\n".join(group) + "\n").encode(),
                timeout=60,
            )
        )
        for oid in group:
            key, kind, size = data.readline().split()
            value = data.read(int(size))
            if key.decode() != oid or kind != b"blob" or data.read(1) != b"\n":
                raise ValueError("invalid history blob")
            yield value.decode()


def revisions(root: Path, raw: str) -> Iterator[Row]:
    """One raw diff per commit. Read config blobs in bounded batches."""
    entries: list[Row] = []
    ids = []
    for line in raw.splitlines():
        if not line:
            continue
        if not line.startswith(":"):
            sha, stamp, author, reason = line.split("\t", 3)
            entries.append(
                dict(
                    revision=sha,
                    recorded=datetime.fromisoformat(stamp).astimezone(timezone.utc).isoformat(),
                    author=author,
                    reason=reason,
                    files=[],
                )
            )
            continue
        meta, path = line.split("\t")
        match = SOURCE.fullmatch(path)
        if not match or path.endswith(".history.json"):
            continue
        oid, op = meta.split()[-2:]
        if op != "D":
            ids.append(oid)
        entries[-1]["files"].append((match[1], path, op))
    blobs = _batch(root, ids)
    for entry in entries:
        files = entry.pop("files")
        entry["files"] = {(s, p): next(blobs) if op != "D" else None for s, p, op in files}
        yield entry


def config(text: str, symbol: str) -> Row:
    record: Row = strict_json.loads(text)
    if record["symbol"] != symbol:
        raise ValueError("issuer mismatch in assumption history")
    if "manual" in record:
        prefs = record["manual"]
        prefs["benchmark"] = {"value": prefs["benchmark"]}
        record["model"] = {"preferences": prefs}
        for case in record["scenarios"]:
            case.update(
                id=case["name"].lower(),
                growth={"epsCagr": case["epsCagr"]},
                valuation={"exitPe": case["exitPe"]},
            )
    if "derived" in record and "burnIn" in record.get("model", {}):
        return valuation_inputs.authored(record)
    return record


def inputs(root: Path, raw: str) -> Iterator[Row]:
    """Follow legacy publications until reviewed sources take ownership."""
    migrated = set()
    for entry in revisions(root, raw):
        files = entry.pop("files")
        for (s, path), body in sorted(files.items(), key=lambda f: not f[0][1].endswith(".md")):
            if path.endswith(".md"):
                yield dict(entry, symbol=s, kind="thesis", body=body, path=path)
            elif path.endswith(".jsonl"):
                if body:
                    yield dict(entry, symbol=s, kind="notes", body=body)
            elif path.startswith("valuation/"):
                migrated.add(s)
                if (entry["revision"], s) != STALE_IMPORT:
                    yield dict(entry, symbol=s, kind="config", body=body)
            elif s not in migrated and (s, f"valuation/assumptions/{s}.json") not in files:
                yield dict(entry, symbol=s, kind="config", body=body)


def _verified(symbol: str, before: Row, item: Row, stamp: str) -> bool:
    """Recheck the existing settlement contract. Legacy resolutions stay unscored."""
    try:
        prior = {"symbol": symbol, "predictions": [before]}
        expected = outcome_review.project(
            prior, prior, item["id"], {k: item[k] for k in outcome_review.ANSWER}
        )
        return bool(expected["predictions"] == [item] and item["resolved_date"] <= stamp[:10])
    except (KeyError, ValueError, TypeError):
        return False


def calls(db: sqlite3.Connection, entry: Row, cfg: Row, seen: dict[tuple[str, str], Row]) -> None:
    symbol = entry["symbol"]
    now = {p["id"]: p for p in cfg.get("predictions", [])}
    if len(now) != len(cfg.get("predictions", [])):
        raise ValueError("duplicate prediction")
    for key in sorted(now.keys() | {k for s, k in seen if s == symbol}):
        prior = seen.get((symbol, key), {})
        item = now.get(key, {})
        if item == prior:
            continue
        verified = bool(item.get("resolved") and _verified(symbol, prior, item, entry["recorded"]))
        db.execute(
            "INSERT INTO predictions VALUES(?,?,?,?,?,?)",
            (symbol, key, entry["revision"], entry["recorded"], json.dumps(item), verified),
        )
        seen[symbol, key] = item
