"""Isolated replay of historical Python regressions for host-managed agent comparisons."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import time
from pathlib import Path

from scripts.agents import isolated, review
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


def follow_up(checker: str, files: dict[str, str]) -> bool:
    """Additional review finding, excluded from the prespecified score."""
    test = "from snippets import _fallback_char_window_snippets as f; print(f('hi ABCDEF rest','ABCDEF',6)==['ABCDEF'])"
    try:
        return (
            isolated.run(
                checker,
                dict(files={"snippets.py": files["snippets.py"]}, check=["python3", "-c", test]),
                True,
            ).strip()
            == b"True"
        )
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        return False


def grade(checker: str, files: dict[str, str]) -> dict[str, bool]:
    scores = {}
    for name, test in CHECKS.items():
        try:
            isolated.run(
                checker, dict(files={name: files[name]}, check=["python3", "-c", test]), True
            )
            scores[name] = True
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 1:
                raise
            scores[name] = False
    return scores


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


def collect(folder: Path, arm: str) -> tuple[dict[str, str], float]:
    if arm == "plain":
        return isolated.files(folder, list(CHECKS)), (folder / "finished").stat().st_mtime
    files = {}
    with harness.registry(folder) as states:
        gates = states["trial"].gates
        for g in gates:
            if arm == "team" and not g.reviewer:
                raise ValueError("Record a separate verdict for each team handoff")
            if g.status != "REVIEW" or review.patch_digest(wt.snapshot(g)) != g.digest:
                raise ValueError("Expected unchanged handoffs")
            files.update(isolated.files(Path(g.worktree), g.files))
    return files, float(max(g.submitted for g in gates))


def compare(folder: Path, checker: str) -> list[dict[str, object]]:
    rows = []
    for arm in ARMS:
        d = folder / arm
        files, submitted = collect(d, arm)
        start = float((d / "start").read_text())
        end = float((d / "review-end").read_text()) if arm == "team" else submitted
        if end < submitted or submitted + 1 < start:
            raise ValueError("Invalid completion time")
        results = grade(checker, files)
        rows.append(
            dict(
                arm=arm,
                checks=results,
                follow_up=follow_up(checker, files),
                passed=sum(results.values()),
                build_seconds=round(submitted - start, 1),
                elapsed_seconds=round(end - start, 1),
                checker=checker,
                suite=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            )
        )
    return rows


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="bin/agent history")
    cli.add_argument("action", choices=(*ARMS, "compare", "calibrate"))
    cli.add_argument("run", help="Fresh local experiment name")
    cli.add_argument("--checker", help="Local Python 3 image for calibration and comparison")
    return cli


def execute(argv: list[str]) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    repo = Path.cwd().resolve()
    root = repo / "scratch" / "history" / args.run
    if not args.run.isidentifier() or root.resolve() != root:
        cli.error("Use a simple experiment name inside scratch/history")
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
    rows = compare(root, checker)
    print(json.dumps(rows, indent=2))
    (root / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
    return int(any(r["passed"] != len(CHECKS) for r in rows))
