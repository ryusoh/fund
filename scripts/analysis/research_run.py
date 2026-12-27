"""Coordinator-only research checkpoints, scoped to the private inbox directory.

Duplicate detection adapted from engine/duplicate_call_guard.py at
2115c86d5a9027bb51cbbc8a4d0175080732e4e6. Copyright 2026 Leo Liu.
Apache-2.0, see ../filings/LICENSE and ../filings/NOTICE. Fund changes: hash
complete results per assignment, exempt pending polls and emit warnings only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from scripts.analysis import research_notes
from scripts.analysis.research_review import field, require, review
from scripts.analysis.watchlist_news import _host, _replace
from scripts.utils.strict_json import loads

Row = dict[str, Any]
ANALYSTS = ("alpha", "downside", "filings", "web", "internal")
ROLES = (*ANALYSTS, "synthesis", "review")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _file(root: Path, name: str) -> Path:
    require(re.fullmatch(r"[A-Za-z0-9_-]+[.][A-Za-z0-9]+", name), "Use a private filename")
    path = root / name
    require(
        not path.is_symlink() and path.is_file() and path.stat().st_size,
        "Missing or unsafe research file",
    )
    return path


def _object(path: Path) -> Row:
    obj = loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    return obj


def _utc(s: str) -> dt.datetime:
    require("T" in s and s.endswith(("Z", "+00:00")), "Supply a UTC timestamp")
    return dt.datetime.fromisoformat(s)


def _source(root: Path, source: Row, cutoff: dt.datetime) -> Row:
    url = field(source, "url")
    _host(url)
    require(_utc(source["published"]) <= cutoff, "Source after cutoff")
    path = _file(root, source["file"])
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(file=path.name, url=url, published=source["published"], sha256=digest)


def _registration(root: Path, plan: Row) -> Row:
    registration = _object(_file(root, plan["registration"]))
    require(
        registration["symbol"] == plan["symbol"]
        and registration["observed"] == plan["as_of"]
        and registration["paths"]["agent"]
        and registration["snapshot"],
        "Wrong forecast registration",
    )
    revision = plan["revision"]
    require(re.fullmatch("[0-9a-f]{40}", revision), "Pin the thesis commit")
    thesis = f'docs/thesis/{plan["symbol"]}.md'
    rows = research_notes.search(revision, path=thesis, commitments=True, allow_missing=True)
    return dict(
        forecastDigest=_digest(registration),
        revision=revision,
        commitments=[r for r in rows if r["path"] == thesis],
    )


def _pins(plan: Row) -> Row:
    symbol = field(plan, "symbol")
    require(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol), "Invalid ticker")
    day = dt.date.fromisoformat(plan["as_of"])
    cutoff = _utc(plan["cutoff"])
    require(cutoff.date() <= day, "Evidence cutoff after decision date")
    roles = plan["roles"]
    require(set(roles) == set(ROLES), "Supply all research roles")
    workers = {field(spec, "worker").strip().casefold() for spec in roles.values()}
    require(len(workers) == len(roles), "Independent workers required")
    return dict(symbol=symbol, as_of=day.isoformat(), cutoff=cutoff.isoformat(), schema=1)


def _checkpoint(folder: Path, key: str) -> Row | None:
    path = folder / (key + ".json")
    require(not path.is_symlink(), "Unsafe checkpoint")
    if not path.exists():
        return None
    saved = _object(path)
    answer = saved["answer"]
    require(answer["key"] == key and saved["digest"] == _digest(answer), "Invalid checkpoint")
    return dict(answer)


def _load(root: Path, folder: Path, plan: Row) -> tuple[Row, Row]:
    pins = _pins(plan)
    packets: Row = {}
    results: Row = {}
    for role in ROLES:
        parents = {"synthesis": ANALYSTS, "review": ("synthesis",)}.get(role, ())
        if not all(r in results for r in parents):
            continue
        spec = plan["roles"][role]
        packet = dict(
            pins,
            role=role,
            worker=spec["worker"],
            question=field(spec, "question"),
            version=field(spec, "version"),
        )
        if role == "internal":
            if "registration" not in plan or not {"alpha", "downside"} <= results.keys():
                continue
            packet.update(_registration(root, plan))
            if "earningsCalls" in plan:
                from scripts.earnings_calls.reader import packet as call_packet

                packet["earningsCalls"] = call_packet(
                    plan["symbol"], plan["earningsCalls"], _utc(plan["cutoff"])
                )
        sources = spec["sources"]
        require(
            isinstance(sources, list) and (sources or role not in ANALYSTS[:4]),
            "Missing primary sources",
        )
        require(
            all(s["file"] != plan.get("registration") for s in sources),
            "Separate forecast from sources",
        )
        packet["sources"] = [_source(root, s, _utc(plan["cutoff"])) for s in sources]
        if parents:
            packet["inputs"] = {r: results[r] for r in parents}
        # Bind work to its originating assignment without revealing alert context.
        key = _digest([plan.get("assignment"), packet])
        packets[role] = dict(packet, key=key)
        answer = _checkpoint(folder, key)
        if answer:
            results[role] = answer
    return packets, results


def _observe(folder: Path, key: str, event: Row) -> Row:
    """Record result fingerprints only. Every call and every review can still run."""
    if event.get("pending") is True:
        return {"warning": False}
    signature = _digest([key, field(event, "tool"), event["arguments"], event["result"]])
    path = folder / (signature + ".seen")
    if path.exists():
        return {"warning": True, "reason": "Identical call and result for this assignment"}
    path.touch(mode=0o600, exist_ok=False)
    return {"warning": False}


def _submit(folder: Path, role: str, answer: Row, results: Row) -> Row:
    require(answer["complete"] is True, "Leave incomplete work pending")
    field(answer, "text")
    details = {}
    if role != "review":
        answer = {k: answer[k] for k in ("key", "text", "complete")}
    if role == "review":
        details = review(results["synthesis"]["text"], answer)
        require(
            not results.get("review", {}).get("objections") or "repairs" in details,
            "Revise the disputed draft before rechecking",
        )
    path = folder / (answer["key"] + ".json")
    _replace(path, json.dumps(dict(answer=answer, digest=_digest(answer)), allow_nan=False))
    return dict(saved=role, **details)


def _note(filename: str, plan: Row, packets: Row, results: Row) -> Row:
    require("review" in results, "Complete independent review first")
    details = review(results["synthesis"]["text"], results["review"])
    require("decision" in details, "Unresolved objections")
    return dict(
        _pins(plan),
        **details,
        format="fund.research.v1",
        results=results,
        plan=filename,
        assignment=plan.get("assignment"),
        sources={role: p["sources"] for role, p in packets.items()},
        revision=plan["revision"],
        forecastDigest=packets["internal"]["forecastDigest"],
    )


def _work(root: Path, folder: Path, args: argparse.Namespace) -> Row:
    plan = _object(_file(root, args.plan))
    packets, results = _load(root, folder, plan)
    if args.operation == "status":
        status = {
            r: "complete" if r in results else "ready" if r in packets else "blocked" for r in ROLES
        }
        if results.get("review", {}).get("objections"):
            status["review"] = "changes_requested"
        return status
    if args.operation == "note":
        note = _note(args.plan, plan, packets, results)
        name = f"research_{_digest(note)}.json"
        path = root / name
        if not path.exists():
            _replace(path, json.dumps(note, allow_nan=False, indent=2))
        require(_object(_file(root, name)) == note, "Conflicting evidence file")
        return dict(evidence=name, decision=note["decision"], overview=note["overview"])
    require(args.role in packets, "Role waiting for registration or dependencies")
    packet = packets[args.role]
    if args.operation == "packet":
        return dict(packet=packet, saved=results.get(args.role))
    answer = _object(_file(root, args.file))
    require(answer["key"] == packet["key"], "Stale or foreign assignment")
    if args.operation == "observe":
        return _observe(folder, packet["key"], answer)
    return _submit(folder, args.role, answer, results)


@contextmanager
def _locked(root: Path) -> Iterator[Path]:
    folder = root / ".research"
    folder.mkdir(mode=0o700, exist_ok=True)
    require(
        not folder.is_symlink() and not folder.stat().st_mode & 0o077, "Unsafe checkpoint directory"
    )
    lock = folder / "lock"
    require(not lock.is_symlink(), "Unsafe research lock")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield folder


def run(root: Path, args: argparse.Namespace) -> Row:
    with _locked(root) as folder:
        return _work(root, folder, args)


def validate_receipt(path: Path, commit: str, scope: str, ticker: str) -> None:
    """Replay generated notes at intake. Other private note formats keep their existing contract."""
    if not re.fullmatch(r"research_[0-9a-f]{64}[.]json", path.name):
        try:
            data = loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return
        require(
            not isinstance(data, dict) or data.get("format") != "fund.research.v1",
            "Renamed research receipt",
        )
        return
    root = path.parent
    with _locked(root) as folder:
        note = _object(path)
        require(
            note["symbol"] == ticker and note["assignment"] == dict(commit=commit, scope=scope),
            "Foreign research assignment",
        )
        plan = _object(_file(root, note["plan"]))
        packets, results = _load(root, folder, plan)
        expected = _note(note["plan"], plan, packets, results)
        require(
            note == expected and path.name == f"research_{_digest(note)}.json",
            "Stale research receipt",
        )


def arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("plan")
    ops = parser.add_subparsers(dest="operation", required=True)
    for action in ("status", "packet", "submit", "observe", "note"):
        sub = ops.add_parser(action)
        if action not in ("status", "note"):
            sub.add_argument("role", choices=ROLES)
        if action in ("submit", "observe"):
            sub.add_argument("file")
