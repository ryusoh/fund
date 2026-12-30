"""Private coordinator for committed monitor observations. Never writes to GitHub."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

from scripts.analysis import monitor_warnings, research_followup, research_run, research_watch
from scripts.analysis import triage_brief as triage
from scripts.analysis.price_shocks import compute_latest_move, parse_price_series
from scripts.analysis.risk_alerts import reference_status, valuation_digest
from scripts.analysis.valuation_snapshot import digest

Row = dict[str, Any]
PENDING = ("WAITING_FOR_EVIDENCE", "PR_OPEN", "HUMAN_DECISION")
COMPLETE = ("RESEARCHED_NO_CHANGE", "VERIFIED_FIXED", "SUPERSEDED", "OWNER_REVIEWED")


def _journal() -> Path:
    if not os.environ.get("FUND_INBOX_DIR"):
        raise ValueError("Set FUND_INBOX_DIR to a durable private directory")
    folder = Path(os.environ["FUND_INBOX_DIR"]).resolve(strict=True)
    journal = folder / "research.sqlite"
    if (
        not folder.is_dir()
        or folder.is_relative_to(triage.ROOT.resolve())
        or folder.stat().st_mode & 0o077
        or journal.is_symlink()
        or (journal.exists() and journal.stat().st_mode & 0o077)
    ):
        raise ValueError("Require a private FUND_INBOX_DIR outside the checkout")
    return journal


def _read(rev: str, path: str) -> Row:
    value = json.loads(triage._git("show", f"{rev}:data/{path}.json"))
    if not isinstance(value, dict):
        raise ValueError("Invalid observation data")
    return value


def _publication(head: str) -> tuple[str, Row, dict[str, Row]]:
    """Use the published inputs even if a later thesis edit changed a ticker."""
    rev = triage._git("log", "-1", "--first-parent", "--format=%H", head, "--", triage._ALERTS_PATH)
    triage._snapshot(rev)
    report = _read(rev, "analysis/alerts")
    datetime.date.fromisoformat(report["asOf"])
    symbols = [r["symbol"] for r in _read(rev, "analysis/index")["tickers"]]
    configs = {sym: _read(rev, "analysis/" + sym) for sym in symbols}
    if not configs or report.get("priceBasis") not in {"snapshot", "fund_then_snapshot"}:
        raise ValueError("Unknown price basis")
    prices = {} if report["priceBasis"] == "snapshot" else _read(rev, "fund_data")
    holdings = _read(rev, "holdings_details")
    digest = valuation_digest(configs, prices, holdings)
    # Guarded sync fingerprints the fund map even when all issuers use dated marks.
    if (
        report["priceBasis"] == "snapshot"
        and all("refresh" in c for c in configs.values())
        and digest != report.get("valuationDigest")
    ):
        digest = valuation_digest(configs, _read(rev, "fund_data"), holdings)
    if digest != report.get("valuationDigest"):
        raise ValueError("Published valuation inputs do not match the alert digest")
    return rev, report, configs


def _verify_fix(task: Row, head: str, merge: str) -> str:
    rev, report, configs = _publication(head)
    ancestry = triage._git("rev-list", "--first-parent", rev).splitlines()
    if merge not in ancestry[1:] or task["commit"] not in ancestry[ancestry.index(merge) + 1 :]:
        raise ValueError("Need a subsequent publication after the merged fix")
    result = subprocess.run(
        [
            "gh",
            "pr",
            "view",
            str(task["pr"]),
            "--repo",
            "ryusoh/fund",
            "--json",
            "state,baseRefName,mergeCommit",
        ],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.returncode or json.loads(result.stdout) != {
        "state": "MERGED",
        "baseRefName": "main",
        "mergeCommit": {"oid": merge},
    }:
        raise ValueError("Unable to confirm PR merge into main")
    ids = set(task["alertIds"])
    if ids.intersection(a["id"] for a in report["alerts"]):
        raise ValueError("The monitored condition remains active")
    _check_coverage(task, rev, report, configs)
    return rev


def _check_shock(task: Row, rev: str, day: datetime.date) -> None:
    sym = task["ticker"]
    path = f"analysis/{sym}.history"
    original = _read(task["commit"], path)
    current = _read(rev, path)
    _, before = parse_price_series(original, Path(path))
    ticker, series = parse_price_series(current, Path(path))
    dates = [datetime.date.fromisoformat(stamp) for stamp, _ in series]
    move = compute_latest_move(series)
    if (
        ticker != sym
        or original.get("priceBasis") != current.get("priceBasis")
        or not before
        or len(series) != len(current["prices"])
        or dates != sorted(set(dates))
        or not move
        or move["zScore"] is None
        or move["isShock"]
        or dates[-1] < datetime.date.fromisoformat(before[-1][0])
        or not 0 <= (day - dates[-1]).days <= 7
    ):
        raise ValueError("Missing or unresolved price-shock observation")


def _check_coverage(task: Row, rev: str, report: Row, configs: dict[str, Row]) -> None:
    day = datetime.date.fromisoformat(report["asOf"])
    original = _read(task["commit"], "analysis/alerts")
    if (
        day < datetime.date.fromisoformat(original["asOf"])
        or report["priceBasis"] != original["priceBasis"]
    ):
        raise ValueError("Incomparable report date or price basis")
    sym = task["ticker"]
    if sym and sym not in configs:
        raise ValueError("Issuer no longer covered")
    if sym and any(
        a["id"] in (f"STALE_MARK:{sym}", f"INPUT_REVIEW:{sym}") for a in report["alerts"]
    ):
        raise ValueError("Issuer inputs need review")
    for aid in task["alertIds"]:
        if aid.startswith("PRICE_SHOCK:"):
            _check_shock(task, rev, day)
        if aid.startswith("PRED_OVERDUE:"):
            pid = aid.partition(":")[2]
            prediction: Row = next(
                (p for p in configs[sym].get("predictions", []) if p["id"] == pid), {}
            )
            if prediction.get("resolved") is not True or prediction.get("outcome") is None:
                raise ValueError("Prediction outcome missing")
        if aid.startswith("REFERENCE:"):
            if (
                reference_status(configs[sym], day.isoformat(), aid.split(":", 2)[2])
                == "unavailable"
            ):
                raise ValueError("Reference coverage missing")
        if aid.startswith("INSIDER_CLUSTER:"):
            info = configs[sym].get("market", {}).get("insiderActivity", {})
            if info.get("complete") is not True or info.get("asOf") != day.isoformat():
                raise ValueError("Insider coverage missing")
        if aid.startswith(("FILING:", "EDGAR_OUTAGE:")):
            flags = _read(rev, "analysis/event_flags")
            if (
                flags.get("edgarSkippedReason")
                or flags.get("errors")
                or not flags.get("edgarCheckedCount")
                or not str(flags.get("generatedAt")).startswith(day.isoformat())
            ):
                raise ValueError("Filing coverage missing")


def record(
    journal: Path,
    commit: str,
    scope: str,
    outcome: str,
    evidence: str,
    *,
    pr: int | None = None,
    merge: str = "",
) -> None:
    """Record a private evidence receipt against one exact assignment."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]+[.](?:md|json|txt)", evidence):
        raise ValueError("Use a private evidence filename")
    source = journal.parent / evidence
    if source.is_symlink() or not source.is_file() or not source.stat().st_size:
        raise ValueError("Evidence missing")
    if not journal.is_file():
        raise ValueError("Capture the inbox first")
    with closing(sqlite3.connect(journal)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT payload FROM tasks WHERE revision=? AND scope=? AND done=0", (commit, scope)
        ).fetchone()
        if not row or outcome not in PENDING + COMPLETE:
            raise ValueError("Unknown research assignment or outcome")
        task = json.loads(row[0])
        research_run.validate_receipt(source, commit, scope, task.get("ticker", ""))
        if task["kind"] == "human_review" and outcome not in ("HUMAN_DECISION", "OWNER_REVIEWED"):
            raise ValueError("Requires an owner decision")
        receipt: Row = dict(
            outcome=outcome,
            evidence=evidence,
            digest=hashlib.sha256(source.read_bytes()).hexdigest(),
        )
        if outcome == "PR_OPEN":
            if not pr or pr < 1 or task.get("pr", pr) != pr:
                raise ValueError("Require one matching PR")
            task["pr"] = pr
        if outcome == "VERIFIED_FIXED":
            if not task.get("pr") or not merge:
                raise ValueError("Record the PR and its actual merge revision first")
            head = triage._git("rev-parse", "HEAD")
            if db.execute("SELECT revision FROM cursor WHERE id=1").fetchone() != (head,):
                raise ValueError("Capture the latest revision before verification")
            receipt.update(merge=merge, verifiedAt=_verify_fix(task, head, merge))
        receipts = task.setdefault("receipts", [])
        if receipts and receipts[-1] == receipt:
            return
        receipts.append(receipt)
        task["outcome"] = outcome
        db.execute(
            "UPDATE tasks SET payload=?, done=? WHERE revision=? AND scope=?",
            (json.dumps(task), outcome in COMPLETE, commit, scope),
        )


def _rank(task: Row) -> int:
    if task.get("urgent") or task["kind"] == "human_review":
        return 0
    if task.get("pr") or task["kind"] in (
        "input_review",
        "pipeline_review",
        "source_review",
        "adjudication",
    ):
        return 1
    statuses = task.get("references", {}).values()
    if statuses and all(s == "adopted" for s in statuses) and task["kind"] == "reference_review":
        return 3
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    research_run.arguments(
        commands.add_parser("work", help="Resume private, dated research assignments")
    )
    commands.add_parser(
        "warnings",
        help="Read active WARNs at the last validated publication without opening the journal.",
    )
    research_followup.arguments(commands.add_parser("followup"))
    capture = commands.add_parser("capture")
    capture.add_argument("--backfill", action="store_true")
    update = commands.add_parser("record")
    update.add_argument("commit")
    update.add_argument("scope")
    update.add_argument("outcome", choices=PENDING + COMPLETE)
    update.add_argument("evidence")
    update.add_argument("--pr", type=int)
    update.add_argument("--merge", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "warnings":
            head = triage._git("rev-parse", "HEAD")
            rev, report, configs = _publication(head)
            print(
                json.dumps(
                    dict(
                        head=head,
                        publication=rev,
                        asOf=report["asOf"],
                        warnings=monitor_warnings.queue(report["alerts"]),
                        fingerprints={
                            a["id"]: digest(a) for a in report["alerts"] if a["severity"] == "WARN"
                        },
                        followupCandidates=research_watch.candidates(configs),
                    ),
                    indent=2,
                )
            )
            return 0
        journal = _journal()
        if args.command == "work":
            print(json.dumps(research_run.run(journal.parent, args), indent=2))
            return 0
        if args.command == "followup":
            rev, report, configs = _publication(triage._git("rev-parse", "HEAD"))
            print(
                json.dumps(
                    research_followup.execute(journal, rev, report, configs, _read, args), indent=2
                )
            )
            return 0
        if args.command == "capture":
            head = triage._git("rev-parse", "HEAD")
            rev, report, configs = _publication(head)
            if not journal.exists():
                journal.touch(mode=0o600, exist_ok=False)
            tasks = triage.capture_inbox(
                journal,
                os.environ.get("FUND_INBOX_BASE"),
                backfill=args.backfill,
                expected_head=head,
            )
            print(
                json.dumps(
                    dict(
                        head=head,
                        publication=rev,
                        asOf=report["asOf"],
                        tasks=sorted(tasks, key=_rank),
                        followups=research_followup.execute(journal, rev, report, configs, _read),
                    ),
                    indent=2,
                )
            )
        else:
            record(
                journal,
                args.commit,
                args.scope,
                args.outcome,
                args.evidence,
                pr=args.pr,
                merge=args.merge,
            )
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        KeyError,
        TypeError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
