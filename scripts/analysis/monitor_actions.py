"""Join public, reviewed action receipts to #822. Never read or mutate the private inbox."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

REPO = "ryusoh/fund"
ISSUE = f"https://github.com/{REPO}/issues/822"
LEDGER = Path("docs/operations/monitor-actions.md")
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


def load(path: Path) -> dict[tuple[str, str], Receipt]:
    """Each new review appends a row. Preserve older observations in the public file."""
    latest: dict[tuple[str, str], Receipt] = {}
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
    if not latest:
        raise ValueError("Empty action ledger")
    return latest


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
    published = delivery(after["body"], report, receipts, active)
    queued = unmatched(report.get("pendingActions", []), items)
    print(
        json.dumps(
            dict(
                comments=issue["comments"],
                actions=items,
                undelivered=queued,
                reportDelivery=published,
            ),
            indent=2,
        )
    )


def delivery(body: str, report: Row, receipts: list[Receipt], active: set[str]) -> str:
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
    lines = _section(receipts, sorted(waiting), day, active)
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
    digest = token("\n".join(lines[16:]))
    return [*lines[:16], "", f"<!-- monitor-action-overflow: {digest} -->"]


def _section(rows: list[Receipt], queue: list[str], today: date, active: set[str]) -> list[str]:
    lines = [
        "### Comment actions",
        "",
        "",
        "",
        "| Comment UTC | Trigger | Research status | Checked UTC | Evidence or next step | Next UTC |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    entries = []
    for key in queue:
        batch, aid = key.split("/", 1)
        entries.append(
            f"| `{batch}` | `{aid}` | `QUEUED` | — | Match transition to comment | Next pass |"
        )
    for row in sorted(
        rows, key=lambda r: (r.status(active) in TERMINAL, r.checked, r.comment), reverse=False
    ):
        status = row.status(active)
        due = row.due
        if status == "RECHECK":
            due = "Next pass"
        elif due != "-" and due <= str(today):
            due += " **DUE**"
        entries.append(
            f"| [{row.posted}]({ISSUE}#issuecomment-{row.comment}) | `{row.trigger}` | `{status}` | {row.checked} | {row.summary} · {row.link()} | {due} |"
        )
    lines[2] = (
        f"**{len(entries)} actions** · {len(queue)} queued · "
        f"{sum(r.status(active) in OPEN for r in rows)} open. "
        "Warnings and holds are separate. "
        f"[Full action history](https://github.com/{REPO}/blob/main/{LEDGER})"
    )
    return lines + entries


def progress(
    path: Path,
    previous: list[str],
    transitions: list[Row],
    stamp: str,
    today: date,
    active: set[str],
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
    return remaining, marker, _section(receipts, remaining, today, active)


if __name__ == "__main__":
    inventory()
