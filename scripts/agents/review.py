"""Independent patch replay, risk routing and bounded review decisions."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shlex
import subprocess
import tempfile
import time
from pathlib import Path

from scripts.agents import findings, isolated
from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem

MAX_REPAIRS = 2
# These modules can fix values supplied to existing renderers. Any change
# to presentation or public behavior still needs the owner's decision.
DATA_LOGIC = {
    "js/services/dataService.js",
    "js/transactions/calculations.js",
    "js/transactions/dataLoader.js",
    "js/transactions/realtimeData.js",
    "js/transactions/sessionReturns.js",
    "js/transactions/seriesTransport.js",
}
CRITICAL = (
    ".agents/",
    ".claude/",
    ".codex/",
    ".github/",
    ".husky/",
    "bin/",
    "worker/",
    "data/",
    "schemas/",
    "scripts/agents/",
    "scripts/analysis/",
    "scripts/portfolio/",
    "scripts/twrr/",
    "scripts/ratios/",
    "js/pages/analysis/",
    "js/transactions/",
    "docs/agents/",
    "docs/thesis/",
    "requirements",
    "package",
    "pnpm-lock",
    ".pre-commit",
)
POLICY = {
    "AGENTS.md",
    "CLAUDE.md",
    "Makefile",
    "docs/agentic-harness-architecture.md",
    "scripts/sync_commands.py",
    "sw.js",
    "_headers",
    "pyproject.toml",
    "CNAME",
}


def risk(path: str) -> int:
    if path in POLICY or path in DATA_LOGIC or path.startswith(CRITICAL):
        return 3
    if path.startswith("docs/") and path.endswith(".md"):
        return 0 if path == "docs/README.md" else 1
    if path.startswith(("css/", "tests/")) and path.endswith((".css", ".test.js", ".py")):
        return 1
    if path.startswith("scripts/") or any(
        word in path.lower()
        for word in (
            "kelly",
            "portfolio",
            "valuation",
            "accounting",
            "twrr",
            "return",
            "price",
            "currency",
            "holdings",
            "pnl",
        )
    ):
        return 3
    return 2


# Keep merge decisions and every module loaded by the write job under human control.
PROTECTED = POLICY | {
    "scripts/__init__.py",
    "scripts/agents/__init__.py",
    "scripts/agents/auto_merge.py",
    "scripts/agents/merge_evidence.py",
    "scripts/agents/pr_maintenance.py",
    "scripts/agents/dependency_merge.py",
    "scripts/agents/test_counts.py",
    "tests/python/test_pr_maintenance.py",
    "tests/python/test_merge_evidence.py",
    "tests/python/test_dependency_merge.py",
    "tests/python/test_check_bot_pr_hygiene.py",
    "scripts/agents/codex_approval.py",
    "tests/python/test_codex_approval.py",
    "scripts/agents/financial_review.py",
    "scripts/agents/financial_clearance.py",
    "scripts/agents/research_handoff.py",
    "scripts/utils/__init__.py",
    "scripts/utils/strict_json.py",
    "tests/python/test_financial_review.py",
    "scripts/agents/outcome_review.py",
    "tests/python/test_outcome_review.py",
    "tests/python/test_prediction_settlements.py",
    "scripts/agents/isolated.py",
    "scripts/agents/findings.py",
    "scripts/agents/lifecycle.py",
    "scripts/agents/merge_sweep.py",
    "scripts/agents/release.py",
    "scripts/agents/review.py",
    "scripts/agents/work_orders.py",
    "scripts/agents/worktrees.py",
    "scripts/agents/policy.py",
    "scripts/agents/task_harness.py",
    "scripts/agents/ci_gate.py",
    "scripts/agents/local_gate.py",
    "scripts/agents/gate_guard.py",
    "scripts/agents/check_bot_pr_hygiene.py",
    "scripts/agents/check_commit_message.py",
    "scripts/agents/coverage_rank.py",
    "scripts/agents/validate_data_schemas.py",
    "scripts/agents/coordinator.py",
    "scripts/agents/registry.py",
    "scripts/agents/retire.py",
    "scripts/frontend/prepare_historical_price_shards.py",
    "scripts/figures/validate_frontend_figures.py",
    "tests/python/test_agent_auto_merge.py",
    "tests/python/test_merge_sweep.py",
    "tests/python/test_review_policy.py",
    "tests/python/test_agent_policy.py",
    "tests/python/test_ci_gate.py",
    "tests/python/test_ci_parity.py",
    "scripts/agents/validate_harness.py",
    "scripts/agents/deploy_check.py",
    "scripts/figures/generate_deploy_figures.py",
    "scripts/frontend/prepare_frontend_data.py",
}


def skill_markdown(path: str) -> bool:
    """Only skill instructions, Markdown references and generated commands."""
    slug = r"[a-z0-9]+(?:-[a-z0-9]+)*"
    reference = r"[a-z0-9]+(?:[.-][a-z0-9]+)*"
    return bool(
        re.fullmatch(rf"\.agents/skills/{slug}/(?:SKILL\.md|references/{reference}\.md)", path)
        or re.fullmatch(rf"\.claude/commands/{slug}\.md", path)
    )


def nonvisual(path: str) -> bool:
    """Upper bound for enrollment. The coordinator checks public UI effects and approval semantics."""
    if path in PROTECTED or path.startswith(("docs/agents/", "docs/thesis/")):
        return False
    return (
        skill_markdown(path)
        or (path.startswith("docs/") and path.endswith(".md"))
        or (path.startswith(("scripts/", "tests/python/")) and path.endswith(".py"))
        or (path.startswith("tests/js/") and path.endswith(".test.js"))
        or path in DATA_LOGIC
        or path in {"js/utils/date.js", "js/utils/logger.js", "README.md", "DESIGN.md"}
    )


def needs_human(paths: list[str]) -> bool:
    for path in paths:
        if (
            path.startswith(".claude/commands/")
            and f".agents/skills/{Path(path).stem}/SKILL.md" not in paths
        ):
            return True
    return bool(pages(paths)) or any(
        p in PROTECTED
        or p.startswith("assets/")
        or p.lower().endswith(
            (
                ".html",
                ".css",
                ".svg",
                ".png",
                ".jpg",
                ".jpeg",
                ".webp",
                ".avif",
                ".gif",
                ".ico",
                ".mp4",
                ".ttf",
                ".eot",
                ".woff",
                ".woff2",
            )
        )
        or (risk(p) == 3 and not nonvisual(p))
        for p in paths
    )


def enrollment_blocker(paths: list[str]) -> str | None:
    """Common publication policy. Local worker integration can precede publication."""
    if not paths:
        return "missing changed paths"
    if not all(map(nonvisual, paths)):
        return "file outside the nonvisual allowlist"
    if needs_human(paths):
        return "generated command without its source"
    return None


def pages(paths: list[str]) -> list[str]:
    result = set()
    for p in paths:
        if nonvisual(p):
            continue
        if not p.startswith(("css/", "js/", "calendar/", "position/", "terminal/", "index.html")):
            continue
        if p.endswith((".html", ".js", ".css")):
            route = next(
                (r for r in ("calendar", "position", "terminal") if r in Path(p).parts), None
            )
            if route:
                result.add(f"/{route}/")
            elif "analysis" in Path(p).parts or p.startswith(("js/transactions/", "js/charts/")):
                result.add("/terminal/")
            elif p == "index.html":
                result.add("/")
            else:
                result.update(("/", "/terminal/", "/calendar/", "/position/"))
    return sorted(result)


def agreed_check(g: GateItem, command: list[str]) -> None:
    """Plans supply expectations only. The agent must supply an explicit argument vector."""
    if not g.acceptance or not all(s.strip() for s in g.acceptance):
        raise ValueError("Missing acceptance criteria")
    if not command or command != shlex.split(g.verification):
        raise ValueError("Supply the exact registered Verify command after --check")
    if command[0] in ("true", "echo", ":") or command[:2] == ["git", "diff"]:
        raise ValueError("Use a behavioral or repository check")


def runtime_files(tree: Path) -> set[Path]:
    runtime = tree / "scratch/runtime"
    if runtime.is_symlink() or runtime.parent.is_symlink():
        return set()
    return set(runtime.glob("screenshot-*.json"))


def save_runtime(files: set[Path], route: str, dest: Path) -> None:
    """Keep only numeric diagnostics for one fresh, matching screenshot."""
    if len(files) != 1:
        return
    source = next(iter(files))
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 131072:
        return
    try:
        record = json.loads(source.read_bytes())
        if (
            record["tool"] != "screenshot"
            or record["route"] != route
            or record["failed"] is not False
        ):
            return
        values = {
            key: record[key]
            for key in ("localFailures", "consoleErrors", "exceptions", "elapsedMs")
        }
        if any(type(n) is not int or n < 0 for n in values.values()):
            return
        timing = record["timing"]
        if timing is not None:
            for key in ("firstPaintMs", "domReadyMs"):
                n = timing[key]
                if n is not None and type(n) in (float, int) and 0 <= n < math.inf:
                    values[key] = n
    except (ValueError, TypeError, KeyError, RecursionError):
        return
    with tempfile.NamedTemporaryFile(mode="w", dir=dest.parent, delete=False) as output:
        json.dump(values, output)
    Path(output.name).replace(dest.with_suffix(".json"))


def capture(tree: Path, route: str, port: int, dest: Path) -> None:
    before = runtime_files(tree)
    script = "scripts/browser/screenshot.mjs"
    if not (tree / script).is_file():
        # The before checkout can predate the browser directory.
        script = "scripts/screenshot.mjs"
    subprocess.run(
        [
            "node",
            script,
            route,
            "--port",
            str(port),
            "--out",
            str(dest),
            "--wait",
            "2500",
        ],
        cwd=tree,
        stdout=2,
        timeout=90,
        check=True,
    )
    if not dest.is_file() or not dest.stat().st_size:
        raise ValueError("Missing visual evidence")
    save_runtime(runtime_files(tree) - before, route, dest)


def patch_digest(patch: bytes) -> str:
    return hashlib.sha256(patch).hexdigest()


def replay(repo: Path, g: GateItem, patch: bytes) -> None:
    """Apply to an independent index at the assigned base, with no worker-only files."""
    g.digest = patch_digest(patch)
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp) / "review"
        wt.git(repo, "clone", "--quiet", "--shared", "--no-checkout", str(repo), str(tree))
        wt.git(tree, "checkout", "--quiet", "--detach", g.base)
        wt.git(tree, "apply", "--index", patch=patch)
        wt.git(tree, "diff", "--cached", "--check")
        if wt.git(tree, "diff", "--cached", *wt.DIFF, g.base) != patch:
            raise ValueError("Replayed patch differs from handoff")
        raw = wt.git(tree, "diff", "--cached", "--name-only", "--no-renames", "-z")
        g.changed = raw.decode().strip("\0").split("\0")
        g.risk = max(map(risk, g.changed))
        for directory in ("venv", "node_modules"):
            source = Path(g.worktree) / directory
            if source.is_dir():
                (tree / directory).symlink_to(source, target_is_directory=True)
        untracked = ("ls-files", "--others", "--exclude-standard", "-z")
        before = wt.git(tree, *untracked)
        isolated.verify(tree, g.files + g.protected, g.checker, shlex.split(g.verification))
        if (
            wt.git(tree, *untracked) != before
            or wt.git(tree, "diff", *wt.DIFF, g.base) != patch
            or wt.git(tree, "diff", "--cached", *wt.DIFF, g.base) != patch
        ):
            raise ValueError("Verification changed replayed files")
        routes = pages(g.changed)
        g.screenshots = []
        if routes and g.checker:
            raise ValueError("Browser checks require a supervised visual handoff")
        if routes:
            visual_dir = Path(tempfile.mkdtemp(prefix="visual-", dir=wt.patch_path(repo, g).parent))
            for route in routes:
                for label, cwd in (("before", Path(temp) / "base"), ("after", tree)):
                    if not cwd.exists():
                        wt.git(tree, "worktree", "add", "--quiet", "--detach", str(cwd), g.base)
                        (cwd / "node_modules").symlink_to(
                            Path(g.worktree) / "node_modules", target_is_directory=True
                        )
                    filename = f"{g.digest}-{route.strip('/') or 'home'}-{label}.png"
                    capture(cwd, route, g.port, visual_dir / filename)
                    g.screenshots.append(f'{visual_dir.name}/{filename}')


def decide(repo: Path, g: GateItem, args: argparse.Namespace) -> None:
    if args.digest != g.digest or repo == Path(g.worktree) or not args.reason.strip():
        raise ValueError("Use an independent checkout, current digest and evidence")
    patch = wt.patch_path(repo, g).read_bytes()
    if hashlib.sha256(patch).hexdigest() != g.digest or wt.snapshot(g) != patch:
        raise ValueError("Review requires the unchanged submitted patch")
    if args.command == "approve":
        if not g.reviewer:
            raise ValueError("Independent review required first")
        g.approval = args.reason
        return
    if g.reviewer_image and not getattr(args, "session", ""):
        raise ValueError("Managed assignment requires an isolated verdict")
    if not args.reviewer.strip() or args.reviewer.strip().casefold() == g.owner.strip().casefold():
        raise ValueError("Worker cannot review itself")
    if g.reviewer:
        raise ValueError("Review already recorded")
    summary = findings.review_summary(
        getattr(args, "review", None), required=bool(g.protected) and args.result == "pass"
    )
    if hasattr(args, "findings") or args.result == "pass":
        findings.record(g, patch, args.result, getattr(args, "findings", []))
    g.review = summary
    g.session = getattr(args, "session", "")
    g.reviewer = args.reviewer
    g.verdict = args.reason
    if args.result == "repair":
        g.notes = args.reason
        if g.repairs >= MAX_REPAIRS:
            g.status = "ESCALATED"
        else:
            g.repairs += 1
            g.status = "IN_PROGRESS"
            g.expires = int(time.time()) + 3600
    print(g.status)


def ready(g: GateItem) -> None:
    if findings.pending(g):
        raise ValueError("Open review findings require re-review")
    if g.risk < 0 or not g.changed or g.risk != max(map(risk, g.changed)):
        raise ValueError("Current risk assessment required")
    if g.reviewer_image and not g.session:
        raise ValueError("Missing isolated review")
    if g.protected:
        findings.review_summary(g.review, required=True)
    if (g.risk >= 2 or g.protected) and not g.reviewer:
        raise ValueError("Independent review required")
    if (
        needs_human(g.changed) or g.screenshots or g.tag in {"visual", "design"}
    ) and not g.approval:
        raise ValueError("Explicit human approval required")


def brief(g: GateItem) -> str:
    # Merge jobs import risk rules from this module but never build local handoff briefs.
    from scripts.agents.review_history import prior_regressions

    return (
        f"Review {g.digest} independently against base {g.base}. "
        f"Test {g.acceptance} in {g.worktree}. Verify {g.changed}. "
        f"Protected inputs: {g.protected}. "
        "Give a pass or repair verdict with observations and reproduction steps. "
        + findings.REVIEW_FORMAT
        + "Do not modify the assignment or accept the builder's summary as evidence."
        + findings.reminder(g)
        + prior_regressions(g)
    )
