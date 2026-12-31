"""Replay research-only draft inputs against pinned main. Never approve or release a hold."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from scripts.agents.financial_review import TESTS
from scripts.analysis import valuation_inputs
from scripts.analysis.verify_thesis import verify_universe
from scripts.utils import strict_json

INPUTS = (
    "data/analysis",
    "data/fund_data.json",
    "data/holdings_details.json",
    "valuation",
    "docs",
)
SUFFIX = {
    "data/analysis": ".json",
    "valuation/assumptions": ".json",
    "valuation/pe-history": ".json",
    "valuation/evidence": ".jsonl",
    "docs/thesis": ".md",
}


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True, timeout=90).strip()


def changes(parent: str, head: str, cwd: Path | None = None) -> dict[str, set[str]]:
    raw = git("diff-tree", "--no-renames", "-r", "--raw", "-z", parent, head, cwd=cwd)
    entries = raw.removesuffix("\0").split("\0")
    paths: dict[str, set[str]] = {}
    for metadata, name in zip(entries[::2], entries[1::2], strict=True):
        old, new, _, _, status = metadata.split()
        if name in TESTS.values() and (old, new, status) == (":100644", "100644", "M"):
            continue
        path = Path(name)
        folder = str(path.parent)
        if not (
            (old, new, status) in {(":100644", "100644", "M"), (":000000", "100644", "A")}
            and SUFFIX.get(folder) == path.suffix
            and re.fullmatch("[A-Z][A-Z0-9.-]{0,14}", path.stem)
        ):
            raise ValueError("unsupported draft")
        paths.setdefault(path.stem, set()).add(folder)
    if not paths or any(
        ("data/analysis" in p) != ("valuation/assumptions" in p) for p in paths.values()
    ):
        raise ValueError("missing projection or authored input")
    return paths


def check_projection(root: Path, symbol: str) -> None:
    path = root / "data/analysis" / f"{symbol}.json"
    config = strict_json.loads(path.read_text())
    composed = valuation_inputs.compose(path, config)
    if valuation_inputs.authored(config) != valuation_inputs.authored(composed):
        raise ValueError("stale projection")


def diagnostic(root: Path, base: str, symbol: str) -> dict[str, Any]:
    report = verify_universe(
        analysis_dir=root / "data/analysis",
        root_data_dir=root / "data",
        repo_root=root,
        ticker=symbol,
        base_ref=base,
    )
    if report["mode"] != "git-diff" or report["resolvedBaseRef"] != base:
        raise ValueError("missing baseline")
    (row,) = report["tickers"]
    if not row["found"] or row["ticker"] != symbol:
        raise ValueError("missing ticker")
    return dict(
        ticker=symbol, requests=sorted(row["researchRequests"]), failures=row["hardFailures"]
    )


def replay(base: str, head: str) -> dict[str, Any]:
    if not all(re.fullmatch("[a-f0-9]{40}", sha) for sha in (base, head)):
        raise ValueError("full commit IDs required")
    if git("rev-parse", "HEAD") != base or git("rev-parse", head + "^{commit}") != head:
        raise ValueError("stale base or head")
    tip, parent = git("rev-list", "--parents", "-1", head).split()
    if tip != head or git("merge-base", base, head) != parent:
        raise ValueError("expected a single unmerged draft commit")
    paths = changes(parent, head)
    # No PR checkout, imports or workers. Only project data in a disposable local clone.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git("clone", "--quiet", "--shared", "--no-checkout", ".", tmp)
        tree = git("merge-tree", "--write-tree", base, head, cwd=root)
        if git("rev-parse", "HEAD", cwd=root) != base or changes(base, tree, root) != paths:
            raise ValueError("changed integration paths or baseline")
        git("restore", "--source", tree, "--worktree", "--", *INPUTS, cwd=root)
        for symbol, folders in paths.items():
            if "data/analysis" in folders:
                check_projection(root, symbol)
        rows = [diagnostic(root, base, symbol) for symbol in sorted(paths)]
    return dict(base=base, head=head, diagnostic=True, tickers=rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head")
    args = parser.parse_args(argv)
    try:
        result = replay(args.base, args.head)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        print(
            "Incomplete research handoff. Preserve the draft and inspect locally.", file=sys.stderr
        )
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
