"""Local, self-contained review evidence. No browser scripts or remote assets."""

from __future__ import annotations

import base64
import json
import math
import os
import statistics
import tempfile
from datetime import timedelta
from html import escape
from pathlib import Path
from typing import Any

from scripts.agents import worktrees as wt
from scripts.agents.guide_context import affected_sections
from scripts.agents.review import needs_human, risk
from scripts.agents.work_orders import GateItem, TaskState

STYLE = """
:root{color-scheme:dark;font:16px/1.55 system-ui;background:#080c13;color:#e8edf4}
body{max-width:970px;margin:auto;padding:clamp(18px,5vw,64px);overflow-wrap:anywhere}
header,section,details{border-top:1px solid #323c4a;padding:16px 0}
header{display:flex;justify-content:space-between;gap:8px;align-items:center}
strong,dt{font:600 13px/1.5 ui-monospace,monospace;letter-spacing:.08em;color:#f0b90b}
h1{font-size:clamp(26px,4vw,38px);letter-spacing:-.03em;margin:14px 0}
h2{font-size:19px;margin:6px 0}p,dd{color:#c4cfdf;margin:4px 0 12px}
code,pre{font:14px/1.6 ui-monospace,monospace;color:#badbff;white-space:pre-wrap}
dl,.images{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:12px}
dl div{background:#111a26;padding:16px;border-radius:8px}dd{margin:6px 0 0}
img{width:100%;display:block}figure{margin:0}figcaption{padding:8px 0}
summary{cursor:pointer;color:#82c4ff}table{border-collapse:collapse;width:100%;text-align:left}
td,th{padding:10px;border-bottom:1px solid #293444;white-space:nowrap}
th{position:sticky;top:0;background:#111a26}tbody th{left:0}
[role=region]{overflow:auto;max-height:65vh}
"""


def page(
    title: str, content: str, path: Path, *, refresh: bool = False, evidence: str = ""
) -> Path:
    reload = '<meta http-equiv="refresh" content="3">' if refresh else ""
    receipt = f'<meta name="fund-check" content="{escape(evidence)}">' if evidence else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">{receipt}{reload}
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>{escape(title)}</title><style>{STYLE}</style><body><main>
<header><strong>FUND / ENGINEERING</strong>Local evidence</header>
<h1>{escape(title)}</h1>{content}</main></body></html>"""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        f.write(html)
    os.replace(f.name, path)
    return path


def cards(values: dict[str, str]) -> str:
    return (
        "<dl>"
        + "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in values.items())
        + "</dl>"
    )


def runtime_summary(image: Path) -> str:
    try:
        data = json.loads(image.with_suffix(".json").read_bytes())
        labels = [
            f"Local failures {data['localFailures']}",
            f"Console errors {data['consoleErrors']}",
            f"Exceptions {data['exceptions']}",
            f"Elapsed {data['elapsedMs']} ms",
        ]
        for key, label in (("firstPaintMs", "First paint"), ("domReadyMs", "DOM ready")):
            if key in data:
                labels.append(f"{label} {data[key]} ms")
        return escape(" · ".join(labels))
    except (OSError, ValueError, TypeError, KeyError):
        return "Runtime evidence unavailable"


def report(repo: Path, g: GateItem) -> Path:
    path = wt.patch_path(repo, g)
    photos = []
    for name in g.screenshots:
        data = base64.b64encode((path.parent / name).read_bytes()).decode()
        caption = escape(Path(name).name[len(g.digest) + 1 : -4].replace("-", " · "))
        photos.append(
            f'<figure><figcaption>{caption}</figcaption><img alt="{caption}" src="data:image/png;base64,{data}"><p>{runtime_summary(path.parent / name)}</p></figure>'
        )
    action = (
        "Human review required"
        if needs_human(g.changed) or photos or g.tag in {"visual", "design"}
        else "Review evidence"
    )
    body = cards(
        {"Status": g.status, "Risk": f"R{g.risk} · {action}", "Repair rounds": str(g.repairs)}
    )
    body += "<section><h2>Expected outcome</h2>" + "".join(
        f"<p>{escape(a)}</p>" for a in g.acceptance
    )
    body += f"""</section><section><h2>Verified patch</h2><code>{escape(g.evidence)}</code>
<p>Repeated the check on a clean replay and checked whitespace against {escape(g.base[:12])}.</p>
<p>Full integration gate tracked separately.</p><code>{escape(g.digest)}</code></section>"""
    body += cards(
        {
            "Reviewer": g.reviewer or "No separate verdict",
            "Findings": g.verdict or "None recorded",
            "Human approval": g.approval or "None recorded",
        }
    )
    if g.protected:
        body += "<p>Protected checks: " + escape(", ".join(g.protected)) + "</p>"
    if g.review:
        body += cards(
            {
                "Counterexample": g.review["counterexample"],
                "Observed": g.review.get("observed", "Missing observation"),
                "Unchecked": g.review["unchecked"],
                "Hardest to undo": g.review["rollback"],
                "Decisions": g.review["decisions"],
            }
        )
    for finding in g.findings:
        body += cards(
            {
                "Location": f'{finding["file"]} · line {finding["line"]}',
                "Finding": f'{finding["severity"]} · {finding["category"]}',
                "Problem": finding["problem"],
                "Expected": finding["expected"],
                "Regression test": finding["regression_test"],
                "Opened": finding["opened"],
                "Resolved": finding["resolved"] or "Open",
            }
        )
    if g.builder_image:
        body += cards(
            {
                "Builder image": g.builder_image,
                "Check image": g.checker,
                "Reviewer image": g.reviewer_image,
                "Review session": g.session or "Pending",
            }
        )
    if photos:
        body += (
            '<section><h2>Visual comparison</h2><div class="images">'
            + "".join(photos)
            + '</div></section>'
        )
    body += guide_review(g.changed)
    body += f'<section><h2>Changed paths</h2><pre>{escape(chr(10).join(g.changed))}</pre></section>'
    body += f'<details><summary>Inspect patch</summary><pre>{escape(path.read_text(errors="replace"))}</pre></details>'
    return page(g.title, body, path.with_suffix(".html"))


def _duration(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value <= timedelta.max.total_seconds()


def _p90(seconds: list[float]) -> str:
    """Nearest-rank 90th percentile across at least ten timed runs."""
    if len(seconds) < 10:
        return "—"
    rank = math.ceil(0.9 * len(seconds))
    return f"{sorted(seconds)[rank - 1]:.1f} s"


def _gate_row(name: str, runs: list[dict[str, Any]]) -> str:
    timed = [
        run
        for run in runs
        if _duration(run.get("wait_seconds")) and _duration(run.get("run_seconds"))
    ]
    wait_times = [r["wait_seconds"] for r in timed]
    runtimes = [r["run_seconds"] for r in timed]
    elapsed = [r["wait_seconds"] + r["run_seconds"] for r in timed]
    queued = [wait for wait in wait_times if wait > 0]
    waits = f"{statistics.median(queued):.1f} s" if queued else "—"
    total = f"{sum(queued) / 60:.1f} min" if timed else "—"
    runtime = f"{statistics.median(runtimes):.1f} s" if timed else "—"
    count = f"{len(queued)}/{len(timed)}" if timed else "—"
    return (
        f'<tr><th scope="row">{escape(name)}</th><td>{len(timed)}/{len(runs)}</td>'
        f"<td>{count}</td><td>{waits}</td><td>{total}</td><td>{runtime}</td>"
        f"<td>{_p90(wait_times)}</td><td>{_p90(runtimes)}</td><td>{_p90(elapsed)}</td></tr>"
    )


def gate_timing(history: list[dict[str, Any]]) -> str:
    """Group deduplicated observations without displaying free-form gate labels."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for event in history:
        if event["kind"] == "gate":
            name = event["gate"]
            if name not in ("precommit", "precommit-fix", "test", "verify"):
                name = "Other"
            groups.setdefault(name, []).append(event)
    if not groups:
        return ""
    rows = "".join(_gate_row(name, groups[name]) for name in sorted(groups))
    return f"""<h2>Local gate timing</h2>
<p>All recorded passes and failures across worktrees. Only runs with both timings
count toward queue and runtime statistics. Total wait adds up time across callers,
including overlapping waits. P90 requires ten timed runs per gate and includes
zero waits. End-to-end time adds the wait and runtime for each run.</p>
<div tabindex="0" role="region" aria-label="Local gate timing"><table>
<thead><tr><th scope="col">Gate</th><th scope="col">Timed / runs</th>
<th scope="col">Queued / timed</th><th scope="col">Median if queued</th>
<th scope="col">Total wait</th><th scope="col">Median runtime</th>
<th scope="col">P90 wait</th><th scope="col">P90 runtime</th>
<th scope="col">P90 end-to-end</th></tr></thead>
<tbody>{rows}</tbody></table></div>"""


def effectiveness(feedback: dict[str, Any]) -> str:
    def rate(value: float | None) -> str:
        return f"{value:.1%}" if value is not None else "Unmeasured"

    body = "<h2>Delivery quality by harness and risk</h2>"
    rows = []
    for group in feedback.get("by_harness", []):
        name = group["harness"]
        label = f"R{group['risk']} · {name[:12]}" if name else "Mixed or unattributed"
        rows.append(
            f'<tr><th scope="row">{escape(label)}</th>'
            f"<td>{group['observed']} / {group['commits']}</td>"
            f"<td>{rate(group['first_pass_rate'])}</td>"
            f"<td>{rate(group['defect_rate'])}</td><td>{group['reverted']}</td></tr>"
        )
    if rows:
        body += (
            """<p>Rates use observed outcomes only. Compare similar work at the same risk.</p>
<div role="region" tabindex="0" aria-label="Delivery quality"><table>
<thead><tr><th>Harness</th><th>Observed / delivered</th><th>Clean first pass</th>
<th>Defect rate</th><th>Reverted</th></tr></thead><tbody>"""
            + "".join(rows)
            + "</tbody></table></div>"
        )
    else:
        body += "<p>No linked deliveries in this checkout.</p>"
    return body


def dashboard(repo: Path, states: dict[str, TaskState], feedback: dict[str, Any]) -> Path:
    jobs = [(t.task_id, g) for t in states.values() for g in t.gates]
    done = [g for _, g in jobs if g.status == "DONE"]
    observed = [g for _, g in jobs if g.outcome]
    first = sum(not g.repairs and not g.failures for g in done)

    def mean(values: list[float]) -> str:
        return f"{sum(values)/len(values):.2f} (n={len(values)})" if values else "Unmeasured"

    summary = cards(
        {
            "Accepted": str(len(done)),
            "Accepted without repairs": f"{first}/{len(done)}" if done else "Unmeasured",
            "Mean delivery minutes": mean(
                [(g.finished - g.started) / 60 for g in done if g.finished and g.started]
            ),
            "Mean review minutes": mean([g.minutes for g in observed if g.minutes is not None]),
            "Mean cost (USD)": mean([g.cost for g in observed if g.cost is not None]),
            "Delivered assignments": str(feedback["delivered"]),
            "Outcome unknown": str(feedback["unknown"]),
            "Gate failures / runs": f"{feedback['gate_failures']} / {feedback['gate_runs']}",
            "Observed outcomes": str(len(observed)),
            "Regressions / reverts": f"{sum(g.outcome=='defect' for g in observed)} / {sum(g.outcome=='reverted' for g in observed)}",
            "False positives": str(sum(g.false_positives for g in observed)),
            "Repair rounds": str(sum(g.repairs for _, g in jobs)),
            "Blocked claims": str(sum(g.collisions for _, g in jobs)),
        }
    )
    from scripts.agents.registry import events as journal
    from scripts.agents.registry import pauses

    history = journal(repo)
    from scripts.agents import progress

    active = [
        r for r in progress.routes(states, pauses(repo)) if r["status"] not in {"DONE", "SKIPPED"}
    ]
    summary = (
        "<h2>Open assignments</h2>"
        + progress.render(active)
        + "<h2>Delivery history</h2>"
        + summary
    )
    summary += effectiveness(feedback)
    summary += gate_timing(history)
    log = wt.common(repo) / "fund-agents" / "events.jsonl"
    if log.exists():
        events = [dict(e, kind=e["operation"]) for e in history if e["kind"] == "offline"]
        trials = [e for e in events if e["kind"] == "trial"]
        summary += "<h2>Offline execution</h2>" + cards(
            {
                "Model calls (including fixtures)": str(
                    sum(e["kind"] in {"builder", "reviewer"} for e in events)
                ),
                "Paused runs": str(sum(e["kind"] == "intervention" for e in events)),
                "Benchmark trials (all images)": str(len(trials)),
                "Failed trials": str(sum(not e["passed"] for e in trials)),
            }
        )
        runs: dict[str, list[dict[str, Any]]] = {}
        for trial in trials:
            runs.setdefault(trial["run_id"], []).append(trial)
        for uid, group in list(runs.items())[-10:]:
            missed = sorted({item["case"] for item in group if not item["passed"]})
            summary += cards(
                {
                    "Trial run": uid,
                    "Image": group[0]["image"],
                    "Passed": f"{sum(item['passed'] for item in group)}/{len(group)}",
                    "Missed cases": ", ".join(missed) or "None",
                }
            )
    due = {(item["task"], item["number"]): item for item in feedback.get("followups", [])}
    summary += f"<h2>Inspections due ({len(due)})</h2>"
    candidates = []
    for row in feedback["regression_candidates"]:
        task, number = row["task"], row["number"]
        lines = [f"{task}/{number} · {row['outcome'] or 'outcome unknown'}"]
        if row["repairs"]:
            lines.append(f"Repair rounds {row['repairs']}")
        if row["commit"]:
            lines.append(f"Delivered {row['commit']}")
        elif digest := states[task].gate(number).digest:
            lines.append(f"Patch {digest}")
        if row["reversal"]:
            lines.append(f"Exact inverse {row['reversal']}")
        if inspection := due.pop((task, number), None):
            lines.append(f"Inspection due · {inspection['reason']}")
        candidates.append("\n".join(lines))
    for item in due.values():
        label = f"{item['task']}/{item['number']} · {item['commit']} · {item['reason']}"
        summary += f"<p>{escape(label)}</p>"
    if candidates:
        summary += (
            "<h2>Regression cases to capture</h2><pre>" + escape("\n\n".join(candidates)) + "</pre>"
        )
    rows = "".join(
        f'<tr><th scope="row">{escape(name)} / {g.number}</th><td>{escape(g.status)}</td><td>{escape(g.owner)}</td><td>{g.failures}</td><td>{g.repairs}</td></tr>'
        for name, g in jobs
    )
    return page(
        "Agent performance",
        summary
        + f"""<div tabindex="0" role="region" aria-label="Assignments">
<table><thead><tr><th scope="col">Assignment</th><th scope="col">State</th><th scope="col">Owner</th>
<th scope="col">Failed checks</th><th scope="col">Repairs</th></tr></thead><tbody>{rows}</tbody></table></div>""",
        wt.common(repo) / "fund-agents" / "dashboard.html",
    )


def guide_review(paths: list[str]) -> str:
    sections = affected_sections(paths)
    if not sections:
        return ""
    rows = []
    for section in sections:
        label = "Updated" if section.partition("#")[0] in paths else "Review"
        rows.append(f"<li>{label} <code>{escape(section)}</code></li>")
    return (
        "<section><h2>Related documentation</h2>"
        "<p>Check changed contracts against the tests. Explain unchanged guidance in the handoff.</p>"
        f"<ul>{''.join(rows)}</ul></section>"
    )


def local_report(repo: Path, result: int, fingerprint: str) -> Path:
    paths = wt.git(repo, "diff", "--no-renames", "--name-only", "-z", "HEAD") + wt.git(
        repo, "ls-files", "--others", "--exclude-standard", "-z"
    )
    changed = sorted(set(paths.decode().split("\0")) - {""})
    level = max(map(risk, changed), default=-1)
    body = cards(
        {
            "Full gate": "Failed" if result else "Passed",
            "Local risk": f"R{level}" if changed else "Clean checkout",
            "Changed paths": str(len(changed)),
        }
    )
    body += f"""<section><h2>Integration check</h2><code>make precommit-fix · exit {result}</code>
<p>Base {wt.ref(repo,'HEAD')[:12]} · Final working tree</p><code>{escape(fingerprint)}</code>
<p>This report covers the local gate. Independent review and approval are separate.</p></section>
<section><h2>Local changes</h2><pre>{escape(chr(10).join(changed))}</pre></section>"""
    body += guide_review(changed)
    return page(
        "Integration review",
        body,
        repo / "scratch" / "agent-review.html",
        evidence=f"{fingerprint} gate {'FAIL' if result else 'PASS'}",
    )
