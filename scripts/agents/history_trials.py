"""Isolated replay of historical Python regressions for host-managed agent comparisons."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import subprocess
import time
from pathlib import Path
from secrets import token_hex

from scripts.agents import isolated, review, trial_metrics
from scripts.agents import task_harness as harness
from scripts.agents import worktrees as wt

SCAN = "7b9851b007e527fb029b7b543d2d7da9ae0ac2a3"
FILINGS = "1f3d8912acc7eeae7560ccb4bf97bde563389111"
TASKS = [
    'Exclude per-ticker .history.json files from tracked_tickers. Preserve ordinary symbols including dots, ordering, skip list and missing-directory behavior.',
    'Reject non-finite numeric values in _coerce_value_for_type for number schemas, including strings. Preserve the error structure, valid numeric behavior and unrelated types.',
    'Fix query truncation and fallback character windows: respect max_chars even when snapping to word boundaries. Keep a fitting query intact when truncating. Fallback should return no snippets for oversized queries or nonpositive limits. Preserve normalization and case-insensitive matching.',
]

CHECKS = {
    'scan.py': '''from scan import tracked_tickers as f
from pathlib import Path
from secrets import token_hex
d=Path("symbols")
assert f(d)==[]
d.mkdir()
for n in ["AAA.json","BRK.B.json","ZXY.history.json","XYZ.history.json","index.json","theme_timeline.json","watchlist.json","event_flags.json","notes.txt","A.history.extra.json"]:
    (d/n).touch()
assert f(d)==["A.history.extra","AAA","BRK.B"]
assert f(d/"AAA.json")==[]
''',
    'numbers_case.py': '''from numbers_case import ArgumentValidator
v=ArgumentValidator()
def check(x,t="number"):return v._coerce_value_for_type(x,{"type":t},"$.amount")
for z in [True,False,float("nan"),float("-inf"),float("inf"),"1e9999","nan","  -Infinity ",None,{}, ""]:
    assert check(z)==(False,None,[{"path":"$.amount","reason":"type_mismatch","expected":"number"}])
for z in [0,-42,10**400,3.2,-2e-280]:
    assert check(z)==(True,z,[])
for z in [" 3.01 ", "1e-5", "-23.2", "0"]:
    assert check(z)==(True,float(z),[])
assert check("true","boolean")== (True,True,[])
assert check("13","integer")== (True,13,[])
''',
    'snippets.py': '''from snippets import _truncate_around_query as f,_fallback_char_window_snippets as g
for prefix in ("","beginning ","longer start "*8):
    for query in ("X", "ABc.D", "long phrase", "abc++"):
        s=prefix+query+" ending"*10
        for n in (len(query),len(query)+1,20):
            result=f(s,query.upper(),n)
            assert len(result)<=n and query in result
            assert all(len(p)<=n for p in g(s,query.upper(),n))
        for n in (-1,0,len(query)-1):
            assert g(s,query,n)==[]
assert f("  abc    def  ","",7)=="abc def"
assert f("hello there","none",5)=="hello"
assert g("Keyword starts here","keyword",12)
assert g("a"*20+" QUERY "+"b"*25,"query",18)
''',
}


def sources(repo: Path, fixed: bool) -> dict[str, str]:
    suffix = "" if fixed else "^"

    def extract(sha: str, path: str, *names: str) -> str:
        src = wt.git(repo, "show", sha + suffix + ":scripts/" + path + ".py").decode()
        defs = {
            n.name: ast.get_source_segment(src, n)
            for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.FunctionDef)
        }
        return "\n\n".join(defs[n] or "" for n in names) + "\n"

    engine = "filings/engine/"
    return {
        "scan.py": 'from pathlib import Path\nSKIP_FILES={"index.json", "theme_timeline.json", "watchlist.json", "event_flags.json"}\n'
        + extract(SCAN, "analysis/event_scanner", "tracked_tickers"),
        "numbers_case.py": "from typing import Any, Dict, List\n"
        + ("import math\n" if fixed else "")
        + "class ArgumentValidator:\n    SCHEMA_MAX_STRING_LENGTH = 10000\n    "
        + extract(FILINGS, engine + "argument_validator", "_coerce_value_for_type"),
        "snippets.py": "import re\n"
        + extract(FILINGS, engine + "processors/text_utils", "normalize_whitespace")
        + "_normalize_whitespace = normalize_whitespace\n"
        + extract(
            FILINGS,
            engine + "processors/search_utils",
            "_truncate_around_query",
            "_fallback_char_window_snippets",
            "_snap_to_word_boundary_left",
            "_snap_to_word_boundary_right",
        ),
    }


def _completed(checker: str, name: str, source: str, test: str) -> bool:
    """Require a final receipt, even if an imported module exits successfully."""
    receipt = "checks-complete-" + token_hex(16)
    script = test + f"\nprint('\\n{receipt}')\n"
    # Ignore image-level PYTHONOPTIMIZE so the checks actually run.
    job = dict(files={name: source}, check=["python3", "-E", "-c", script])
    try:
        output = isolated.run(checker, job, True)
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        return False
    return output.endswith(f"\n{receipt}\n".encode())


def follow_up(checker: str, files: dict[str, str]) -> bool:
    """Additional review finding, excluded from the prespecified score."""
    test = "from snippets import _fallback_char_window_snippets as f; assert f('hi ABCDEF rest','ABCDEF',6)==['ABCDEF']"
    return _completed(checker, "snippets.py", files["snippets.py"], test)


def grade(checker: str, files: dict[str, str]) -> dict[str, bool]:
    return {name: _completed(checker, name, files[name], test) for name, test in CHECKS.items()}


ARMS = ("plain", "solo", "team")


def prepare(repo: Path, folder: Path, arm: str) -> None:
    """Create a fresh fixture repository independent of the developer's index."""
    initial = sources(repo, False)
    folder.mkdir(parents=True, exist_ok=False)
    plan = "Edit only the listed standalone Python extracts. Preserve interfaces. Test examples in memory. No external services or other files.\n\n"
    for i, ((name, code), goal) in enumerate(zip(initial.items(), TASKS, strict=True), 1):
        (folder / name).write_text(code)
        plan += f"### Work Order {i}: {name}\n- **Files:** {name}\n- **Change:** {goal}\n- **Accept:** {goal}\n- **Verify:** python3 -m py_compile {name}\n\n"
    (folder / "plan.md").write_text(plan.rstrip() + "\n")
    (folder / ".gitignore").write_text("__pycache__/\n")
    wt.git(folder, "init", "-q", "-b", "main")
    wt.git(folder, "add", "plan.md", ".gitignore", *initial)
    tree = wt.git(folder, "write-tree").decode().strip()
    base = (
        wt.git(
            folder,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit-tree",
            tree,
            "-m",
            "Historical inputs",
        )
        .decode()
        .strip()
    )
    wt.git(folder, "update-ref", "refs/heads/main", base)
    (folder / "start").write_text(str(time.time()))
    if arm != "plain" and harness.main(
        ["--repo", str(folder), "dispatch", "trial", "plan.md", "--limit", "3"]
    ):
        raise ValueError("Dispatch failed")
    print(folder)


def collect(folder: Path, arm: str) -> tuple[dict[str, str], float, dict[str, tuple[int, int]]]:
    if arm == "plain":
        return isolated.files(folder, list(CHECKS)), (folder / "finished").stat().st_mtime, {}
    files = {}
    attempts = {}
    with harness.registry(folder) as states:
        gates = states["trial"].gates
        for g in gates:
            if arm == "team" and not g.reviewer:
                raise ValueError("Record a separate verdict for each team handoff")
            if g.status != "REVIEW" or review.patch_digest(wt.snapshot(g)) != g.digest:
                raise ValueError("Expected unchanged handoffs")
            files.update(isolated.files(Path(g.worktree), g.files))
            attempts[g.files[0]] = (g.repairs, g.failures)
    return files, float(max(g.submitted for g in gates)), attempts


def compare(
    folder: Path, checker: str, model: str | None = None, costs: list[float] | None = None
) -> list[trial_metrics.Row]:
    rows: list[trial_metrics.Row] = []
    submissions = []
    suite = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for i, arm in enumerate(ARMS):
        d = folder / arm
        files, submitted, counts = collect(d, arm)
        if set(files) != set(CHECKS) or (arm != "plain" and set(counts) != set(CHECKS)):
            raise ValueError("Incomplete historical submission")
        start = float((d / "start").read_text())
        end = float((d / "review-end").read_text()) if arm == "team" else submitted
        if (
            not all(map(math.isfinite, (start, submitted, end)))
            or end < submitted
            or submitted + 1 <= start
        ):
            raise ValueError("Invalid completion time")
        cost = costs[i] if costs is not None else None
        if cost is not None and not 0 <= cost < math.inf:
            raise ValueError("Invalid trial cost")
        submissions.append(files)
        rows.append(
            dict(
                run=folder.name,
                arm=arm,
                model=model,
                checker=checker,
                suite=suite,
                cost_usd=cost,
                submission=hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
                started=start,
                submitted=submitted,
                finished=end,
                build_seconds=round(max(0.0, submitted - start), 1),
                elapsed_seconds=round(max(0.0, end - start), 1),
                attempts=(
                    None
                    if arm == "plain"
                    else {
                        name: dict(
                            repairs=counts[name][0],
                            failed_checks=counts[name][1],
                        )
                        for name in CHECKS
                    }
                ),
            )
        )
    trial_metrics.freeze(folder / "submissions.json", rows)
    for row, files in zip(rows, submissions, strict=True):
        results = grade(checker, files)
        row.update(
            checks=results, passed=sum(results.values()), follow_up=follow_up(checker, files)
        )
    trial_metrics.freeze(folder / "results.json", rows)
    return rows


def experiment(repo: Path, name: str) -> Path:
    root = repo / "scratch" / "history" / name
    if not name.isidentifier() or root.resolve() != root:
        raise ValueError("Use a simple experiment name inside scratch/history")
    return root


def _archive(repo: Path, folder: Path) -> Path | None:
    if not (repo / ".git").exists():
        return None
    return wt.common(repo) / "fund-agents" / "history" / folder.name


def _scores(repo: Path, name: str) -> list[trial_metrics.Row]:
    folder = experiment(repo, name)
    shared = _archive(repo, folder)
    if shared is None or not shared.exists():
        return trial_metrics.load(folder)
    saved = trial_metrics.load(shared)
    if folder.exists() and trial_metrics.load(folder) != saved:
        raise ValueError("Local and archived results conflict. Use a fresh experiment identifier.")
    return saved


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="bin/agent history")
    cli.add_argument("action", choices=(*ARMS, "compare", "calibrate", "summarize"))
    cli.add_argument("run", help="Fresh local experiment name")
    cli.add_argument("--checker", help="Local Python 3 image for calibration and comparison")
    cli.add_argument("--model", help="Host model and configuration identifier for comparison")
    cli.add_argument("--cost-usd", nargs=3, type=float, metavar=("PLAIN", "SOLO", "TEAM"))
    cli.add_argument("--include", nargs="+", help="Additional matched experiment names")
    return cli


@isolated.grading()
def execute(argv: list[str]) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    repo = Path.cwd().resolve()
    try:
        root = experiment(repo, args.run)
    except ValueError as exc:
        cli.error(str(exc))
    if args.action != "compare" and (args.model or args.cost_usd):
        cli.error("Only compare records a model and costs")
    if args.action != "summarize" and args.include:
        cli.error("Only summarize accepts additional runs")
    if args.action == "summarize":
        groups = [_scores(repo, name) for name in [args.run, *(args.include or [])]]
        print(json.dumps(trial_metrics.report(groups, ARMS, list(CHECKS)), indent=2))
        return 0
    if args.action in ARMS:
        prepare(repo, root / args.action, args.action)
        return 0
    if not args.checker:
        cli.error("--checker required")
    checker = isolated.identity(args.checker)
    if args.action == "calibrate":
        old, fixed = (grade(checker, sources(repo, version)) for version in (False, True))
        print(json.dumps(dict(old=old, fixed=fixed)))
        return int(any(old.values()) or not all(fixed.values()))
    rows = compare(root, checker, args.model, args.cost_usd)
    shared = _archive(repo, root)
    if shared is not None:
        trial_metrics.retain(shared, rows)
    print(json.dumps(rows, indent=2))
    return int(any(r["passed"] != len(CHECKS) for r in rows))
