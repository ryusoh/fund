"""Reconcile PR reports from trusted default-branch code without running a PR checkout."""

from __future__ import annotations

import base64
import json
import os
import re
from collections import Counter
from typing import Any

from scripts.agents.pr_artifacts import ERRORS, REPO, require, run, snapshot, verification

Row = dict[str, Any]
ROOT = f"repos/{REPO}"
BOT = "github-actions[bot]"
THEME = "css/terminal/base.css"


def api(path: str, *args: str) -> Any:
    return json.loads(run("gh", "api", f"{ROOT}/{path}", *args))


def pages(path: str) -> list[Row]:
    rows = []
    for page in range(1, 101):
        batch = api(f"{path}?per_page=100&page={page}")
        rows.extend(batch)
        if len(batch) < 100:
            return rows
    raise ValueError("pagination limit")


def classify(path: str) -> str:
    if path.startswith(("tests/", "test/")):
        return "Tests"
    if (
        path.startswith((".github/", ".agents/", ".claude/", "scripts/agents/"))
        or path == "AGENTS.md"
    ):
        return "Automation"
    if path.startswith(
        (
            "data/",
            "scripts/twrr/",
            "scripts/analysis/",
            "scripts/portfolio/",
            "scripts/pnl/",
            "scripts/ratios/",
            "scripts/filings/",
            "scripts/data/",
            "js/transactions/",
        )
    ):
        return "Finance"
    if path.endswith((".css", ".html", ".js", ".mjs", ".ts", ".svg", ".png", ".webp")):
        return "Interface"
    return "Documentation" if path.endswith(".md") else "Other"


def structure(files: list[Row]) -> tuple[str, set[str]]:
    counts = Counter(classify(file["filename"]) for file in files)
    areas = set(counts) | {
        classify(file["previous_filename"]) for file in files if file.get("previous_filename")
    }
    if any(
        f.get(k, "").startswith("js/") for f in files for k in ("filename", "previous_filename")
    ):
        areas.add("Interface")
    diagram = ["```mermaid", "flowchart LR"]
    for area, count in sorted(counts.items()):
        diagram.append(f'    PR --> {area}["{area} ({count})"]')
    return "\n".join([*diagram, "```", "", "Changed files grouped by component."]), areas


def review_status(number: int, head: str) -> str:
    counts = Counter(r["state"] for r in pages(f"pulls/{number}/reviews") if r["commit_id"] == head)
    lines = ["GitHub review submissions on this commit"]
    for state in ("APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED"):
        if counts[state]:
            lines.append(f"- {state}: {counts[state]}")
    if len(lines) == 1:
        lines.append("- None recorded")
    for comment in reversed(pages(f"issues/{number}/comments")):
        if (
            comment["user"]["id"] != 199175422
            or comment["user"]["login"] != "chatgpt-codex-connector[bot]"
        ):
            continue
        match = re.search(r"<!-- codex-review-state:v1 (.+?) -->", comment["body"])
        if not match:
            continue
        state_data = json.loads(match[1])
        for key in ("code_review", "security_review"):
            item = state_data.get(key) or {}
            if item.get("commit_sha") == head:
                status = (
                    "completed" if item.get("status") == "completed" else "pending or unavailable"
                )
                if item.get("has_unresolved_findings") is True:
                    status += ", unresolved findings"
                elif item.get("has_any_findings") is False:
                    status += ", no findings reported"
                lines.append(f"- Codex {key.replace('_',' ')}: {status}")
        break
    return "\n".join([*lines, "", "Check live threads and approvals before merging."])


def ci_metrics(number: int, base: str, head: str) -> tuple[str, str]:
    runs = api(f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={head}&per_page=1")[
        "workflow_runs"
    ]
    if (
        runs
        and runs[0]["conclusion"] == "success"
        and runs[0]["head_repository"]["full_name"] == REPO
    ):
        job = runs[0]
        prefix = f"pr-metrics-v1-{number}-{base}-{job['run_attempt']}-"
        for artifact in api(f"actions/runs/{job['id']}/artifacts?per_page=100")["artifacts"]:
            match = re.fullmatch(
                prefix
                + r"(na|[0-9]{1,5})_(na|[0-9]{1,5})_(-?[0-9]{1,6})_(-?[0-9]{1,6})_(-?[0-9]{1,6})",
                artifact["name"],
            )
            if match and not artifact["expired"]:
                js, py, deposit, withdrawal, growth = match.groups()
                coverage = []
                for label, raw in (("JS", js), ("Python", py)):
                    require(raw == "na" or int(raw) <= 10000)
                    value = "no measured lines" if raw == "na" else f"{int(raw)/100:g}%"
                    coverage.append(f"- {label} diff coverage: {value}")
                cases = f"""Synthetic TWRR probe from CI, in basis points

| Case | Expected | Observed |
|---|---:|---:|
| Deposit 50 on 100 | 0 | {deposit} |
| Withdraw 50 from 150 | 0 | {withdrawal} |
| Growth from 100 to 110 | 1000 | {growth} |"""
                return "\n".join(coverage), cases
    return "- CI coverage unavailable or pending", "Synthetic TWRR results unavailable or pending."


def panel(sha: str, label: str) -> str:
    data = api(f"contents/{THEME}?ref={sha}")
    css = base64.b64decode(data["content"]).decode()
    colors = dict(re.findall(r"(--[a-z-]+):\s*(#[a-fA-F0-9]{6})\s*;", css))
    bg, fg, accent = (colors[key] for key in ("--bg-color", "--text-color", "--primary-color"))
    return f'<section style="background:{bg};color:{fg};padding:24px"><b>{label}</b><h2>Sample portfolio</h2><strong style="color:{accent}">100.00 &nbsp; +10%</strong><p>{bg} · {fg} · {accent}</p></section>'


def visual(base: str, head: str) -> str:
    return f"""<!doctype html><meta charset="utf-8"><title>Theme comparison</title>
<h1>Synthetic terminal palette</h1><p>Base {base} · Head {head}</p>
<div style="display:flex;flex-wrap:wrap">{panel(base,"Before")}{panel(head,"After")}</div>
<p>This fixture compares theme colors only. Check the affected pages at 390 and 1280 px, exercise controls and obtain human sign-off.</p>"""


def reconcile(pr: Row, merge: str = "") -> None:
    if (pr["head"].get("repo") or {}).get("full_name") != REPO:
        return
    number = int(pr["number"])
    head, base = pr["head"]["sha"], pr["base"]["sha"]
    url = f"https://github.com/{REPO}/pull/{number}"
    path = f"pulls/{number}"
    info = snapshot(url, head, merged=bool(merge))
    diagram, areas = structure(pages(f"{path}/files"))
    reports = {"architecture": diagram, "verification": verification(info, {})}
    try:
        coverage, finance = ci_metrics(number, base, head)
        reports["verification"] += "\n" + coverage
        if "Finance" in areas:
            reports["financial"] = finance
    except ERRORS:
        warn(number, "metrics")
    try:
        reports["review"] = review_status(number, head)
    except ERRORS:
        warn(number, "review")
    if "Interface" in areas:
        try:
            reports["visual"] = visual(base, head)
        except ERRORS:
            warn(number, "visual")
    publish_reports(path, number, head, base, reports, merge)


def publish_reports(
    path: str, number: int, head: str, base: str, reports: dict[str, str], merge: str
) -> None:
    existing = {
        a["name"]: a["body"]
        for a in api(f"{path}/artifacts?commit_oid={head}")
        if (a.get("creator") or {}).get("login") == BOT and a["commit_oid"] == head
    }
    for key, body in reports.items():
        name = f"automatic-{key}"
        kind = "embedded_html" if key == "visual" else "generic"
        if kind == "generic":
            body = f"# {key.title()}\n\nHead `{head}` · Base `{base}`\n\n{body}\n"
        if existing.get(name) == body:
            continue
        live = api(path)
        require(
            live["head"]["sha"] == head
            and live["base"]["sha"] == base
            and (merged_here(live, merge) if merge else live["state"] == "open")
        )
        try:
            api(
                f"{path}/artifacts/{name}",
                "-X",
                "PUT",
                "-f",
                f"type={kind}",
                "-f",
                f"commit_oid={head}",
                "-f",
                f"body={body}",
            )
            print(f"Published {name} for #{number} at {head}")
        except ERRORS:
            warn(number, key)


def warn(number: int, key: str) -> None:
    print(f"::warning::PR #{number} {key} unavailable. Will retry on reconciliation.")


def merged_here(pr: Row, merge: str) -> bool:
    return bool(
        pr.get("merged_at") and pr.get("merge_commit_sha") == merge and pr["base"]["ref"] == "main"
    )


def main() -> None:
    merge = os.environ["GITHUB_SHA"] if os.getenv("GITHUB_EVENT_NAME") == "push" else ""
    for pr in pages(f"commits/{merge}/pulls" if merge else "pulls"):
        if merge and not merged_here(pr, merge):
            continue
        try:
            reconcile(pr, merge)
        except ERRORS:
            warn(int(pr["number"]), "artifacts")


if __name__ == "__main__":
    main()
