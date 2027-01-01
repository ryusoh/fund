"""Join public, reviewed action receipts to #822. Never read or mutate the private inbox."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import asdict, astuple, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts.analysis import monitor_reviews

REPO = "ryusoh/fund"
ISSUE = f"https://github.com/{REPO}/issues/822"
LEDGER = Path("docs/operations/monitor-actions.md")
ARCHIVE = Path("data/analysis/monitor-history")
ZONES = (":DEEP_VALUE", ":OVERVALUED")
TERMINAL = {"REVIEWED", "SUPERSEDED", "NO_CHANGE", "RECOVERED", "VERIFIED_FIXED"}
OPEN = {"RESEARCHING", "WAITING", "PR_OPEN", "VERIFYING", "OWNER", "RECHECK"}
TOKEN = r"[0-9a-f]{16}"
TRIGGER = r"[a-zA-Z0-9_.:+-]{1,160}"
Row = dict[str, Any]


def triage(aid: str) -> bool:
    return aid.startswith(("FILING:", "PRED_OVERDUE:", "GATE1:")) or (
        aid.startswith("ZONE:") and aid.endswith(ZONES)
    )


def token(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Receipt:
    comment: str
    posted: str
    revision: str
    batch: str
    trigger: str
    checked: str
    result: str
    evidence: str
    due: str
    summary: str

    def validate(self) -> None:
        fields = (
            (r"[1-9]\d{0,19}", self.comment),
            (r"\d{4}-\d{2}-\d{2}", self.checked),
            (r"\d{4}-\d{2}-\d{2}", self.posted),
            (r"\d{4}-\d{2}-\d{2}|-", self.due),
            (TOKEN, self.revision),
            (f"{TOKEN}|-", self.batch),
            (TRIGGER, self.trigger),
            (r"[A-Za-z0-9 ,.()%/+_-]{1,140}", self.summary),
            (r"#\d+(@[a-f0-9]{9,40})?|[a-f0-9]{9,40}|run/\d+", self.evidence),
        )
        if not all(re.fullmatch(pattern, value) for pattern, value in fields):
            raise ValueError("Invalid public action metadata")
        checked = date.fromisoformat(self.checked)
        if date.fromisoformat(self.posted) > checked:
            raise ValueError("Review predates comment")
        if self.result in OPEN:
            if date.fromisoformat(self.due) <= checked:
                raise ValueError("Open action needs a later review")
        elif self.result not in TERMINAL or self.due != "-":
            raise ValueError("Unknown action result or unexpected due date")
        if self.trigger.startswith("GATE1:") and self.result in {
            "NO_CHANGE",
            "VERIFIED_FIXED",
            "RECOVERED",
        }:
            raise ValueError("Gate 1 requires an owner decision")
        if self.result == "VERIFIED_FIXED" and "@" not in self.evidence:
            raise ValueError("Missing fix PR and subsequent publication")
        if self.result in {"PR_OPEN", "VERIFYING"} and not self.evidence.startswith("#"):
            raise ValueError("Missing PR")
        if self.result == "RECOVERED" and not self.evidence.startswith("run/"):
            raise ValueError("Missing recovery run")

    def status(self, active: set[str]) -> str:
        if self.result == "VERIFIED_FIXED" and self.trigger in active:
            return "RECHECK"
        return self.result

    def link(self) -> str:
        ref, _, publication = self.evidence.partition("@")
        if ref.startswith("run/"):
            return f"[run](https://github.com/{REPO}/actions/runs/{ref[4:]})"
        return f"{ref} {publication}".strip()


def history(path: Path) -> list[Receipt]:
    """Each new review appends a row. Preserve older observations in the public file."""
    latest: dict[tuple[str, str], Receipt] = {}
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*(Comment|-|:)", line):
            continue
        fields = [item.strip() for item in line.strip("|").split("|")]
        if len(fields) != 10:
            raise ValueError("Incomplete action receipt")
        receipt = Receipt(*fields)
        receipt.validate()
        key = receipt.comment, receipt.trigger
        if key in latest and latest[key].checked > receipt.checked:
            raise ValueError("Out of order action review")
        latest[key] = receipt
        records.append(receipt)
    if not latest:
        raise ValueError("Empty action ledger")
    return records


def load(path: Path) -> dict[tuple[str, str], Receipt]:
    return {(r.comment, r.trigger): r for r in history(path)}


def archive(path: Path, directory: Path, *, write: bool = False) -> bool:
    """Index every public receipt by UTC review month. Never drop or replace prior rows."""
    months: dict[str, list[str]] = {}
    for row in history(path):
        months.setdefault(row.checked[:7], []).append(
            f"- {row.checked} [`{row.trigger}`]({ISSUE}#issuecomment-{row.comment}) · `{row.result}` · {row.summary} "
            f"Evidence {row.evidence} · Next {row.due} · Posted {row.posted} · Revision `{row.revision}` · Batch `{row.batch}`"
        )
    changes = {}
    for month, lines in months.items():
        target = directory / f"{month}.md"
        content = "\n".join([f"# Monitor reviews for {month}", "", *lines, ""])
        old = target.read_text(encoding="utf-8") if target.exists() else ""
        if not content.startswith(old):
            raise ValueError("Published monitor history changed")
        if old != content:
            changes[target] = content
    if any(p.stem not in months for p in directory.glob("????-??.md")):
        raise ValueError("Missing monitor history month")
    if write:
        directory.mkdir(parents=True, exist_ok=True)
        for target, content in changes.items():
            target.write_text(content, encoding="utf-8")
    return not changes or write


def issuer(trigger: str) -> str:
    family, _, key = trigger.partition(":")
    if family == "PRED_OVERDUE":
        return key.split("-")[0].upper()
    return key.split(":")[0] or family


def _coverage_gap(events: Row, ticker: str, today: date, expected: int) -> bool:
    try:
        stamp = datetime.fromisoformat(str(events.get("generatedAt")))
    except ValueError:
        return True
    count = events.get("edgarCheckedCount")
    errors = events.get("errors")
    return (
        stamp.tzinfo is None
        or stamp.astimezone(timezone.utc).date() != today
        or not isinstance(events.get("flags"), list)
        or bool(events.get("edgarSkippedReason"))
        or type(count) is not int
        or count < max(1, expected)
        or not isinstance(errors, list)
        or any(
            not isinstance(error, dict)
            or not error.get("ticker")
            or str(error["ticker"]).upper() == ticker
            for error in errors
        )
    )


def watch_signals(
    path: Path, previous: Row, alerts: list[Row], events: Row, today: date, *, expected: int = 1
) -> Row:
    """Latch evidence changes across publications until a fresh review supersedes them."""
    if not path.is_file():
        return {}
    signals: Row = {}
    by_id = {a["id"]: a for a in alerts}
    baselines = {s["occurrence"]: s for s in previous.values() if "occurrence" in s}
    for r in load(path).values():
        if r.result != "WAITING":
            continue
        alert = by_id.get(r.trigger, {})
        ticker = alert.get("ticker") or issuer(r.trigger)
        relevant = [
            f
            for f in events.get("flags") or []
            if isinstance(f, dict) and f.get("ticker") == ticker
        ]
        events_seen = sorted(
            (f["kind"], str(f.get("date") or ""), str(f.get("url", "")), str(f.get("form", "")))
            for f in relevant
            if f.get("kind") in {"filing", "news", "earnings"}
            or (f.get("kind") == "earnings_upcoming" and f.get("date") == str(today))
        )
        # Exclude price noise and the daily increment in prediction age.
        claim = (
            alert.get("predictionDigest") or str(alert.get("detail", "")).partition("overdue): ")[2]
        )
        condition = token(json.dumps([ticker, alert.get("severity"), claim]))
        key = token(json.dumps(astuple(r)))
        # Carry evidence across reviews of this occurrence, but latch only for this receipt.
        occurrence = token(json.dumps([r.comment, r.trigger]))
        prior_review = previous.get(key, {})
        baseline = baselines.get(occurrence, {})
        known = set(baseline.get("events", []))
        current = {token(json.dumps(event)) for event in events_seen}
        # Dates cannot establish that a morning review covered a later same-day filing.
        unseen = (
            not current.issubset(known)
            if baseline
            else any(not event[1] or event[1] >= r.checked for event in events_seen)
        )
        changed = (
            prior_review.get("changed", False)
            or _coverage_gap(events, ticker, today, expected)
            or unseen
            or any(event[1] > r.checked for event in events_seen)
            or prior_review.get("condition", condition) != condition
        )
        signals[key] = dict(
            occurrence=occurrence,
            condition=condition,
            changed=changed,
            events=sorted(known | current),
        )
        if re.fullmatch("[A-Z0-9.-]{1,20}", ticker):
            signals[key]["issuer"] = ticker
    return signals


def observed(row: Receipt, active: set[str], signals: Row) -> str:
    if signals.get(token(json.dumps(astuple(row))), {}).get("changed"):
        return "RECHECK"
    return row.status(active)


def follow_up(item: Row) -> str:
    """Daily source scans continue even while a full investigation sleeps."""
    status = item["status"]
    if status in TERMINAL:
        return "ARCHIVE"
    if status == "WAITING" and not item["due"]:
        return "WATCH"
    return {"OWNER": "OWNER", "PR_OPEN": "TRACK_PR", "VERIFYING": "VERIFY"}.get(status, "RESEARCH")


def _tasks(comment: Row) -> tuple[str, list[str]]:
    body = comment["body"]
    # No command, URL or free-form comment text is eligible for execution or publication.
    tasks = [f"ITEM:{i+1}" for i, _ in enumerate(re.findall(r"(?m)^\s*[-*+] \[[ xX]\]", body))]
    if comment["user"]["id"] != 41898282:
        return "-", tasks or ["COMMENT"]
    if body.startswith("### `CRITICAL` Pipeline Failure"):
        return "-", ["PIPELINE"]
    markers = re.findall(rf"(?m)^<!-- monitor-actions: ({TOKEN}) -->\s*$", body)
    for line in body.splitlines():
        if line.startswith("- **Triggers:**"):
            tasks.extend(x for x in re.findall(rf"`({TRIGGER})`", line) if triage(x))
    expected = body.count("— next:")
    if expected and (expected > len(tasks) or len(markers) > 1):
        tasks.append("COMMENT")
    if not tasks and (markers or not body.startswith("### Monitor Transition")):
        tasks.append("COMMENT")
    return markers[0] if len(markers) == 1 else "-", sorted(set(tasks))


def reconcile(
    comments: list[Row], receipts: list[Receipt], today: date, active: set[str] | None = None
) -> list[Row]:
    """Reconcile all pages by comment and trigger, including edits, deletions and repeats."""
    pending = {(r.comment, r.trigger): r for r in receipts}
    seen: dict[str, str] = {}
    result = []
    for comment in comments:
        cid = str(int(comment["id"]))
        revision = token(comment["body"].replace("\r\n", "\n"))
        if cid in seen:
            if seen[cid] != revision:
                raise ValueError("Comment changed while reading pages")
            continue
        seen[cid] = revision
        batch, tasks = _tasks(comment)
        for trigger in tasks:
            row = pending.pop((cid, trigger), None)
            state = "UNASSESSED"
            if row:
                state = row.status(active or set())
                if (row.revision, row.batch) != (revision, batch):
                    state = "RECHECK"
            result.append(
                dict(
                    comment=cid,
                    posted=comment["created_at"][:10],
                    revision=revision,
                    batch=batch,
                    trigger=trigger,
                    status=state,
                    due=bool(row and row.due != "-" and row.due <= str(today)),
                    previous=asdict(row) if row else None,
                )
            )
    for row in pending.values():
        result.append(dict(previous=asdict(row), status="SOURCE_MISSING"))
    return result


def inventory() -> None:
    """Read-only daily coordinator entry point. Reject incomplete or inconsistent paging."""
    url = f"repos/{REPO}/issues/822"

    def read(endpoint: str) -> Any:
        return json.loads(subprocess.check_output(["gh", "api", endpoint], timeout=60))

    issue = read(url)
    comments = []
    for page in range(1, issue["comments"] // 100 + 2):
        rows = read(f"{url}/comments?per_page=100&page={page}")
        comments.extend(rows)
        if len(rows) < 100:
            break
    after = read(url)
    if (
        len({c["id"] for c in comments}) != issue["comments"]
        or after["comments"] != issue["comments"]
        or after["updated_at"] != issue["updated_at"]
    ):
        raise ValueError("Incomplete #822 inventory")
    today = datetime.now(timezone.utc).date()
    # The sync can publish a transition and fail before delivering its comment.
    report = json.loads(Path("data/analysis/alerts.json").read_text(encoding="utf-8"))
    active = {r["id"] for r in report["alerts"]}
    receipts = list(load(LEDGER).values())
    items = reconcile(comments, receipts, today, active)
    for item in items:
        if item["status"] == "WAITING":
            item["status"] = observed(
                Receipt(**item["previous"]), active, report.get("actionWatch", {})
            )
        item["followUp"] = follow_up(item)
    fixes = monitor_reviews.verified(
        monitor_reviews.load(Path("valuation")), active, date.fromisoformat(report["asOf"])
    )
    published = delivery(after["body"], report, receipts, active, len(fixes))
    queued = unmatched(report.get("pendingActions", []), items)
    print(
        json.dumps(
            dict(
                comments=issue["comments"],
                actions=items,
                undelivered=queued,
                reportDelivery=published,
                archiveCurrent=archive(LEDGER, ARCHIVE),
            ),
            indent=2,
        )
    )


def delivery(
    body: str, report: Row, receipts: list[Receipt], active: set[str], fixes: int = 0
) -> str:
    """Check the actual rolling issue independently of comment delivery and PR state."""
    day = date.fromisoformat(report["asOf"])
    heading = f"# Portfolio & Pipeline Monitor (`{day}`)"
    text = body.replace("\r\n", "\n")
    if not text.startswith(heading + "\n") or text.count("\n### Comment actions\n") != 1:
        return "RECHECK"
    # A ledger PR can already be on main while the issue still has placeholders.
    waiting = set(report.get("pendingActions", []))
    if waiting.intersection(f"{r.batch}/{r.trigger}" for r in receipts):
        return "AWAITING_SYNC"
    lines = _section(receipts, sorted(waiting), day, active, report.get("actionWatch", {}), fixes)
    actual = text.split("\n### Comment actions\n", 1)[1].split("\n---\n", 1)[0].strip()
    if actual == "\n".join(lines[1:]).strip():
        return "MATCH"
    if len(lines) > 16 and actual == "\n".join(compact(lines)[1:]).strip():
        return "COMPACT"
    return "RECHECK"


def unmatched(queue: list[str], items: list[Row]) -> list[str]:
    posted = {f"{r['batch']}/{r['trigger']}" for r in items if "batch" in r}
    return sorted(set(queue) - posted)


def compact(lines: list[str]) -> list[str]:
    # Include omitted rows so delivery can detect edits beyond the preview.
    end = next((i for i, line in enumerate(lines[6:16], 6) if not line), 16)
    digest = token("\n".join(lines[end:]))
    return [*lines[:end], "", f"<!-- monitor-action-overflow: {digest} -->"]


def _open_lines(groups: dict[tuple[str, str], list[Receipt]], today: date) -> list[str]:
    entries = []
    for (ticker, status), batch in sorted(
        groups.items(),
        key=lambda pair: (pair[0][1] == "WAITING", min(r.due for r in pair[1]), pair[0]),
    ):

        row = max(batch, key=lambda r: (r.checked, int(r.comment)))
        due = min(r.due for r in batch)
        if status == "RECHECK":
            due = "Next pass"
        elif due <= str(today):
            due += " **DUE**"
        kinds = {r.trigger.split(":")[0] for r in batch}
        event = "Results or filing" if kinds & {"ZONE", "PRED_OVERDUE"} else "Review"
        note = f"{row.summary} · {row.link()}"
        if status == "WAITING":
            scope = (
                " + ".join(sorted(kinds))
                .replace("PRED_OVERDUE", "predictions")
                .replace("ZONE", "valuation")
            )
            note = f"{scope} · {event} · {note}"
        entries.append(
            f"| [{ticker}]({ISSUE}#issuecomment-{row.comment}) | {len(batch)} | `{status}` | {note} | {due} |"
        )
    return entries


def _section(
    rows: list[Receipt],
    queue: list[str],
    today: date,
    active: set[str],
    signals: Row | None = None,
    fixes: int = 0,
) -> list[str]:
    grouped: dict[tuple[str, str], list[Receipt]] = {}
    recent = []
    closed = 0
    audit = []
    for row in rows:
        state = observed(row, active, signals or {})
        audit.append((astuple(row), state))
        if state in TERMINAL:
            closed += 1
            if 0 <= (today - date.fromisoformat(row.checked)).days < 7:
                recent.append(row)
        else:
            signal = (signals or {}).get(token(json.dumps(astuple(row))), {})
            symbol = signal.get("issuer", issuer(row.trigger))
            grouped.setdefault((symbol, state), []).append(row)
    entries = [
        f"| `{key}` | 1 | `QUEUED` | Match transition to comment | Next pass |" for key in queue
    ]
    entries.extend(_open_lines(grouped, today))
    lines = [
        "### Comment actions",
        "",
        f"**{len(rows)+len(queue)} actions** · {len(rows)-closed} open · {len(queue)} queued · {closed} completed. "
        f"[Full action history](https://github.com/{REPO}/blob/main/{LEDGER}) · [Monthly archive](https://github.com/{REPO}/tree/main/{ARCHIVE})",
        "",
        "| Issuer or batch | Items | Status | Latest finding or next step | Next UTC |",
        "| --- | --- | --- | --- | --- |",
        *entries[:10],
    ]
    if len(entries) > 10:
        lines.extend(
            [
                "",
                f"<details><summary>More open actions · {len(entries)-10} rows</summary>",
                "",
                *lines[4:6],
                *entries[10:],
                "",
                "</details>",
            ]
        )
    if recent and fixes < 10:
        lines.extend(
            ["", "<details><summary>Recent outcomes · last 7 days · up to 10</summary>", ""]
        )
        for row in sorted(recent, key=lambda r: (r.checked, int(r.comment)), reverse=True)[
            : 10 - fixes
        ]:
            lines.append(
                f"- {row.checked} [`{row.trigger}`]({ISSUE}#issuecomment-{row.comment}) · `{row.result}` · {row.summary} · {row.link()}"
            )
        lines.extend(["", "</details>"])
    # Bind even hidden and grouped receipts to the issue readback.
    lines.extend(["", f"<!-- action-index: {token(json.dumps(audit))} -->"])
    return lines


def progress(
    path: Path,
    previous: list[str],
    transitions: list[Row],
    stamp: str,
    today: date,
    active: set[str],
    signals: Row | None = None,
    fixes: int = 0,
) -> tuple[list[str], str, list[str]]:
    """Persist new prompts through quiet syncs and even after their alert disappears."""
    batch = token(stamp)
    queued = {
        f"{batch}/{a['id']}"
        for a in transitions
        if a.get("ticker") and triage(a["id"]) and re.fullmatch(TRIGGER, a["id"])
    }
    marker = f"<!-- monitor-actions: {batch} -->" if queued else ""
    queue = set(queued)
    if isinstance(previous, list):
        queue.update(
            k for k in previous if isinstance(k, str) and re.fullmatch(rf"{TOKEN}/{TRIGGER}", k)
        )
    try:
        receipts = list(load(path).values())
    except (ValueError, OSError):
        return (
            sorted(queue),
            marker,
            ["### Comment actions", "", "Action history unavailable. Reconciliation required."],
        )
    queue.difference_update(f"{r.batch}/{r.trigger}" for r in receipts)
    remaining = sorted(queue)
    return remaining, marker, _section(receipts, remaining, today, active, signals, fixes)


if __name__ == "__main__":
    inventory()
