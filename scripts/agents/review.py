"""Independent patch replay, risk routing and bounded review decisions."""

from __future__ import annotations

import argparse
import hashlib
import shlex
import subprocess
import tempfile
import time
from pathlib import Path

from scripts.agents import isolated
from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem

MAX_REPAIRS = 2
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
    if path in POLICY or path.startswith(CRITICAL):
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


def pages(paths: list[str]) -> list[str]:
    result = set()
    for p in paths:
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


def capture(tree: Path, route: str, port: int, dest: Path) -> None:
    subprocess.run(
        [
            "node",
            "scripts/screenshot.mjs",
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
        isolated.verify(tree, g.files, g.checker, shlex.split(g.verification))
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
            for route in routes:
                for label, cwd in (("before", Path(temp) / "base"), ("after", tree)):
                    if not cwd.exists():
                        wt.git(tree, "worktree", "add", "--quiet", "--detach", str(cwd), g.base)
                        (cwd / "node_modules").symlink_to(
                            Path(g.worktree) / "node_modules", target_is_directory=True
                        )
                    filename = f"{g.digest}-{route.strip('/') or 'home'}-{label}.png"
                    capture(cwd, route, g.port, wt.patch_path(repo, g).parent / filename)
                    g.screenshots.append(filename)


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
    g.session = getattr(args, "session", "")
    if not args.reviewer.strip() or args.reviewer.strip().casefold() == g.owner.strip().casefold():
        raise ValueError("Worker cannot review itself")
    if g.reviewer:
        raise ValueError("Review already recorded")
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
    if g.risk < 0 or not g.changed or g.risk != max(map(risk, g.changed)):
        raise ValueError("Current risk assessment required")
    if g.reviewer_image and not g.session:
        raise ValueError("Missing isolated review")
    if g.risk >= 2 and not g.reviewer:
        raise ValueError("Independent review required")
    if (g.risk == 3 or g.screenshots or g.tag == "visual") and not g.approval:
        raise ValueError("Explicit human approval required")


def brief(g: GateItem) -> str:
    return (
        f"Review {g.digest} independently against base {g.base}. "
        f"Test {g.acceptance} in {g.worktree}. Verify {g.changed}. "
        "Give a pass or repair verdict with observations and reproduction steps. "
        "Do not modify the assignment or accept the builder's summary as evidence."
    )
