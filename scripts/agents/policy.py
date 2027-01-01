"""Evidence-based host routing. Approval and release policy live in review and release."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from scripts.agents import guide_context, review
from scripts.agents.registry import States

Row = dict[str, Any]
MIN_COMMITS = 3


def queue(states: States) -> list[Row]:
    """Group digest-pinned decisions by what still needs attention."""
    waiting = []
    for task in states.values():
        for gate in task.gates:
            if gate.status != "REVIEW":
                continue
            try:
                review.ready(gate)
            except ValueError as exc:
                waiting.append(
                    dict(
                        task=task.task_id,
                        number=gate.number,
                        digest=gate.digest,
                        risk=gate.risk,
                        reason=str(exc),
                        submitted=gate.submitted,
                    )
                )
    return sorted(waiting, key=lambda row: (row["reason"], row["submitted"]))


def profiles(rows: list[Row], risk: int, harness: str) -> list[Row]:
    """Compare cumulative assignment effort per distinct, fully attributed commit.

    Seconds sum worker durations, including concurrent work. They measure
    resource use rather than the wall time from dispatch to merge.
    """
    parts = Counter(row["commit"] for row in rows if row["commit"])
    groups: dict[tuple[str, str, str], list[Row]] = defaultdict(list)
    for row in rows:
        if row["risk"] != risk or row["harness"] != harness:
            continue
        key = (row["model"], row["reasoning"], row["strategy"])
        if (
            all(key)
            and key[2] in ("solo", "team")
            and row["status"] in ("DONE", "SKIPPED", "FAILED")
        ):
            groups[key].append(row)
    results = []
    for (model, reasoning, strategy), samples in groups.items():
        if any(
            r["status"] == "FAILED"
            or r.get("reversal")
            or r["outcome"] != "clean"
            or not r["commit"]
            or r["elapsed"] is None
            or r["minutes"] is None
            or r["cost"] is None
            for r in samples
        ):
            continue
        # Exclude partial credit for work shared across profiles, risks or harnesses.
        counts = Counter(r["commit"] for r in samples)
        complete = {sha for sha, count in counts.items() if count == parts[sha]}
        n = len(complete)
        if n < MIN_COMMITS:
            continue
        samples = [r for r in samples if r["commit"] in complete]
        results.append(
            dict(
                model=model,
                reasoning=reasoning,
                strategy=strategy,
                samples=n,
                assignments=len(samples),
                mean_cost=sum(r["cost"] for r in samples) / n,
                mean_review_minutes=sum(r["minutes"] for r in samples) / n,
                mean_seconds=sum(r["elapsed"] for r in samples) / n,
                repairs=sum(r["repairs"] + r["failures"] for r in samples) / n,
            )
        )
    return sorted(
        results,
        key=lambda r: (r["repairs"], r["mean_review_minutes"], r["mean_cost"], r["mean_seconds"]),
    )


def route(rows: list[Row], paths: list[str], harness: str, limit: int) -> Row:
    if limit < 1:
        raise ValueError("Positive dispatch limit required")
    risk = max(map(review.risk, paths))
    options = profiles(rows, risk, harness)
    chosen = options[0] if options else None
    visual = bool(review.pages(paths))
    regressions = sum(
        1
        for r in rows
        if r["risk"] == risk
        and r["harness"] == harness
        and (r.get("reversal") or r["outcome"] in ("defect", "reverted"))
    )
    references = {
        ".agents/rules/python-backend.md": (
            "scripts/",
            "tests/python/",
            "schemas/",
            "bin/",
            "pyproject.toml",
            "mypy.ini",
        ),
        ".agents/rules/frontend-js.md": ("js/", "tests/js/", "worker/", "package"),
        ".agents/rules/git-and-prs.md": ("docs/", ".agents/", ".github/", "AGENTS.md"),
        "docs/agents/feedback.md": ("scripts/agents/", "tests/python/test_agent"),
    }
    guides = [name for name, roots in references.items() if any(p.startswith(roots) for p in paths)]
    if visual:
        guides.append(".agents/rules/visual-ui.md")
    from scripts.agents.financial_context import DECISIONS, describe

    finance = describe(paths)
    topics = guide_context.topics(paths)
    guides.extend(info["guide"].partition("#")[0] for info in topics.values())
    if finance:
        guides.extend([DECISIONS, "docs/agents/subsystem-landmines.md"])
        guides.extend(str(info["guide"]).split("#")[0] for info in finance.values())
    return dict(
        **({"topics": topics} if topics else {}),
        **({"finance": finance} if finance else {}),
        risk=risk,
        guides=list(dict.fromkeys(guides)),
        independent_review=risk >= 2,
        recommend_extra_review=bool(regressions),
        observed_regressions=regressions,
        human_approval=review.enrollment_blocker(paths) is not None,
        enrollment_blocker=review.enrollment_blocker(paths),
        visual=visual,
        profile=chosen,
        eligible=options,
        limit=min(limit, 4) if chosen and chosen["strategy"] == "team" else 1,
        reason="Measured clean deliveries" if chosen else "Insufficient comparable outcomes",
    )
