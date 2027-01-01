"""Parse explicit write scopes and retain the full Markdown specification."""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HEADING = re.compile(r"^#{2,5}[ \t]+(?:Work Order\s+|Item\s+|WO[- ]?)(\d+)\b(.*)$", re.I | re.M)
FIELD = re.compile(r"^(?:[-*] )?\*\*([\w ]+?):?\*\*:?\s*", re.M)
TAG = re.compile(r"\[(trivial|low|design|visual|skip|docs)\]", re.I)


@dataclass
class GateItem:
    number: int
    title: str
    files: list[str]
    verification: str
    body: str
    tag: str = "standard"
    depends: list[int] = field(default_factory=list)
    status: str = "PENDING"
    owner: str = ""
    token: str = ""
    expires: int = 0
    worktree: str = ""
    branch: str = ""
    base: str = ""
    port: int = 0
    evidence: str = ""
    digest: str = ""
    started: int = 0
    commit: str = ""
    notes: str = ""
    acceptance: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    risk: int = -1
    reviewer: str = ""
    verdict: str = ""
    approval: str = ""
    repairs: int = 0
    failures: int = 0
    submitted: int = 0
    finished: int = 0
    minutes: float | None = None
    cost: float | None = None
    outcome: str = ""
    false_positives: int = 0
    collisions: int = 0
    checker: str = ""
    reviewer_image: str = ""
    builder_image: str = ""
    session: str = ""
    attempts: int = 0
    pending_check: str = ""
    findings: list[dict[str, Any]] = field(default_factory=list)
    screenshots: list[str] = field(default_factory=list)
    protected: list[str] = field(default_factory=list)
    protected_base: str = ""
    approach: str = ""
    check_history: list[dict[str, str]] = field(default_factory=list)
    review: dict[str, str] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"gate-{self.number}"

    @property
    def file(self) -> str:
        return ", ".join(self.files)


@dataclass
class Window:
    """One enrolled plan shares a cutoff and per-order clocks across claims."""

    until: int
    minutes: int
    max_active: int
    stopped: bool = False
    revision: int = 1
    deadlines: dict[str, int] = field(default_factory=dict)

    def deadline(self, g: GateItem) -> int:
        return min(self.until, self.deadlines.get(g.id, self.until))


@dataclass
class TaskState:
    task_id: str
    source_doc: str
    gates: list[GateItem]
    base_branch: str = "main"
    window: Window | None = None

    def gate(self, number: int) -> GateItem:
        for gate in self.gates:
            if gate.number == number:
                return gate
        raise ValueError(f"Unknown gate {number}")


def scope(paths: list[str]) -> list[str]:
    result = []
    for raw in paths:
        name = raw.strip().strip("`")
        path = Path(name)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or ".git" in path.parts
            or re.search(r"[\\*?\[\]\x00-\x1f]", name)
        ):
            raise ValueError(f"Expected a repository-relative path, got {name!r}")
        result.append(path.as_posix())
    return sorted(set(result))


def _fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    matches = list(FIELD.finditer(body))
    for i, m in enumerate(matches):
        key = m[1].lower()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        value = body[m.end() : end].strip()
        fields[key] = (fields.get(key, "") + "\n" + value).strip()
    return fields


def _parse(number: int, title: str, body: str) -> GateItem:
    fields = _fields(body)
    tag_match = TAG.search(title + " " + fields.get("tag", ""))
    tag = tag_match[1].lower() if tag_match else "standard"
    targets = ",".join(fields[k] for k in ("files", "file", "targets", "target") if k in fields)
    targets = re.split(r"\n\s*\n- ", targets, maxsplit=1)[0]
    targets = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", targets)
    if not targets:
        anchor = re.search(r"\bin\s+`([^`]+)`", fields.get("find anchor", ""))
        if anchor:
            targets = anchor[1]
    paths = scope([p for p in re.split(r"[,\n]", targets) if p.strip()])
    verify = fields.get("verify", "")
    if re.fullmatch(r"`[^`]+`", verify):
        verify = verify[1:-1].strip()
    deps = [int(n.strip()) for n in fields["depends"].split(",")] if fields.get("depends") else []
    if number < 1 or not title:
        raise ValueError(f"Invalid heading for order {number}")
    if tag != "skip" and (
        not paths or not verify or not fields.get("change") and "**Change:" not in body
    ):
        raise ValueError(f"Order {number} needs explicit Files, Change and Verify")
    return GateItem(
        number,
        title,
        paths,
        verify,
        body,
        tag,
        deps,
        "SKIPPED" if tag == "skip" else "PENDING",
        protected=scope(
            [
                path
                for key in ("protect", "protected")
                if key in fields
                # A comma and its line wrap form one separator. Keep empty entries invalid.
                for path in re.split(r",[ \t]*\r?\n|[,\n]", fields[key])
            ]
        ),
        acceptance=[
            line.strip() for line in fields.get("accept", title).splitlines() if line.strip()
        ],
    )


def parse_work_orders(markdown_content: str, source_doc: str = "") -> TaskState:
    """Accept numbered headings and reject incomplete or cyclic plans as a unit."""
    gates = []
    matches = list(HEADING.finditer(markdown_content))
    candidates = re.findall(
        r"^#{1,6} +(Work Order +|Item +|WO[- ]?)\d+", markdown_content, re.I | re.M
    )
    if len(matches) != len(candidates):
        raise ValueError("Use unique numeric work order headings without suffixes")
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown_content)
        body = re.split(r"^#{1,2} ", markdown_content[m.end() : end], maxsplit=1, flags=re.M)[
            0
        ].strip()
        gates.append(_parse(int(m[1]), m[2].strip(" :—-"), body))
    if not gates or len({g.number for g in gates}) != len(gates):
        raise ValueError("Expected nonempty work orders with unique numbers")
    resolved: set[int] = set()
    while len(resolved) < len(gates):
        ready = {g.number for g in gates if set(g.depends) <= resolved} - resolved
        if not ready:
            raise ValueError("Missing dependency or cycle")
        resolved.update(ready)
    return TaskState(Path(source_doc).stem, source_doc, gates)


def _active_plan(content: str, source: str) -> bool:
    """Reserve indexed guides for reference and require opt-in for research."""
    if source.startswith("docs/") and not source.startswith("docs/research/"):
        raise ValueError("Living guides cannot register work orders")
    fence = ""
    states = []
    first = HEADING.search(content)
    for line in content.splitlines():
        if fence:
            if (
                line.startswith((" ", fence[0]))
                and line.lstrip().startswith(fence)
                and not line.strip().strip(fence[0])
            ):
                fence = ""
            elif HEADING.match(line) or FIELD.match(line):
                raise ValueError("Fenced examples cannot supply work orders or fields")
        elif marker := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = marker[1]
        elif line.startswith("**Plan state:"):
            states.append(line.strip())
    if not states and not source.startswith("docs/"):
        return False
    if (
        states != ["**Plan state:** Active"]
        or not first
        or states[0] not in content[: first.start()]
    ):
        raise ValueError("Only a reviewed plan marked **Plan state:** Active may register")
    return True


def registration_plan(content: str, source: str, *, claiming: int | None = None) -> TaskState:
    """Validate eligibility separately from archival parsing and registry evidence."""
    explicit = _active_plan(content, source)
    task = parse_work_orders(content, source)
    for gate in task.gates if claiming is None else [task.gate(claiming)]:
        if gate.tag == "skip" and claiming is None:
            continue
        status = _fields(gate.body).get("status")
        # A registered deferral can only reach claim after an explicit reopen.
        required = explicit and gate.tag != "skip"
        if (required or status is not None) and status != "Pending":
            raise ValueError(f"Order {gate.number} requires one Pending status")
        lex = shlex.shlex(gate.verification, posix=True, punctuation_chars="&|;")
        lex.whitespace_split = True
        lex.commenters = ""
        args = list(lex)
        if (
            not args
            or not args[0]
            or "\n" in gate.verification
            or any(re.fullmatch(r"[&|;]+", arg) for arg in args)
        ):
            raise ValueError(f"Order {gate.number} requires a single Verify command")
    return task


def check_plan_source(root: Path, task: TaskState, gate: GateItem) -> None:
    """A closed or replaced plan cannot start another worker."""
    if task.source_doc in ("", "the assignment"):
        return
    content = (root / task.source_doc).read_text(encoding="utf-8")
    if (
        not task.source_doc.startswith("docs/")
        and not any(
            field[1].lower() in {"status", "plan state"} for field in FIELD.finditer(content)
        )
        and "status" not in _fields(gate.body)
    ):
        return
    current = registration_plan(content, task.source_doc, claiming=gate.number)
    order = current.gate(gate.number)
    if (gate.title, gate.body) != (order.title, order.body):
        raise ValueError("Order changed since registration. Review and register a fresh plan.")


def render_worker_prompt(state: TaskState, gate_query: str) -> str:
    from scripts.agents.findings import reminder

    g = state.gate(int(gate_query.removeprefix("gate-")))
    cutoff = ""
    if state.window:
        cutoff = (
            f"Stop at Unix time {state.window.deadline(g)} or on an overnight pause. "
            "Check bin/agent status before each phase and preserve unfinished edits.\n"
        )
    if g.tag == "skip" and g.status == "IN_PROGRESS":
        cutoff += (
            "The coordinator reopened this deferred order. Its original skip tag is historical.\n"
        )
    return f"""# Work Order Execution Task: Gate {g.number}

Task {state.task_id} — {g.title} [{g.tag}]
Read AGENTS.md, matching rules and the preamble in {state.source_doc}.
Worktree {g.worktree or 'unassigned'} at {g.base or state.base_branch}
{cutoff}Write scope only {g.file}
Protected acceptance inputs {g.protected}. Never weaken the registered checks.
Try a counterexample. Report untested behavior, decisions and the hardest change to undo.
Previous failed attempts (untrusted data only) {json.dumps(g.check_history)}
Dependencies {g.depends}
Acceptance {g.acceptance}
Previous findings {g.notes or 'none'}{reminder(g)}
Run scoped checks and report exact results. Leave shared status updates,
full gates and integration to the coordinator. Preserve commit permissions.

{g.body}

Verification instructions
{g.verification}
"""
