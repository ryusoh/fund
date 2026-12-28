"""Inspect static imports in scripts/analysis without executing the financial pipeline."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import NamedTuple


class Edge(NamedTuple):
    source: str
    target: str
    deferred: bool


# Only these historical function-local imports may close a dependency loop.
BACK_EDGES = {
    ("valuation_outcomes", "sync_configs"),
    ("belief_gap", "exit_pe_history"),
    ("valuation_anchors", "underwriting_review"),
    ("valuation_cycle", "screener"),
    ("research_challenge", "valuation_anchors"),
    ("valuation_freshness", "valuation_outcomes"),
    ("xbrl_fundamentals", "valuation_drivers"),
}
CORE = {"kelly_math", "scenario_math", "burn_in"}
PURE_IMPORTS = {"math", "copy", "__future__", "typing", "scripts.analysis.kelly_math"}


def imports(tree: ast.AST, deferred: bool = False) -> Iterator[tuple[str, bool]]:
    """Resolve both qualified imports and same-package aliases, including inside functions."""
    if isinstance(tree, ast.Import):
        for alias in tree.names:
            yield alias.name, deferred
    elif isinstance(tree, ast.ImportFrom):
        prefix = {1: "scripts.analysis.", 2: "scripts."}.get(tree.level, "")
        module = (prefix + (tree.module or "")).rstrip(".")
        if module in ("scripts", "scripts.analysis"):
            for alias in tree.names:
                yield f"{module}.{alias.name}", deferred
        else:
            yield module, deferred
    else:
        inside = deferred or isinstance(tree, (ast.FunctionDef, ast.AsyncFunctionDef))
        for child in ast.iter_child_nodes(tree):
            yield from imports(child, inside)


def scan(repo: Path) -> tuple[list[str], list[Edge], list[str]]:
    files = sorted((repo / "scripts/analysis").glob("*.py"))
    names = [path.stem for path in files if path.stem != "__init__"]
    edges: set[Edge] = set()
    errors = []
    for file in files:
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        if file.stem in CORE:
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"open", "input", "__import__"}
                ):
                    errors.append(
                        f"{file.stem}:{node.lineno} calls {node.func.id} inside the pure math boundary"
                    )
        for module, deferred in imports(tree):
            if file.stem in CORE and module not in PURE_IMPORTS:
                errors.append(f"{file.stem} imports {module} outside the pure math boundary")
            if module.startswith("scripts.analysis."):
                target = module.split(".")[2]
                edges.add(Edge(file.stem, target, deferred))
    return names, sorted(edges), errors


def violations(edges: list[Edge]) -> list[str]:
    errors = []
    graph: TopologicalSorter[str] = TopologicalSorter()
    for src, dst, deferred in edges:
        if dst == "sync_configs" and src not in {
            "screener",
            "valuation_outcomes",
            "valuation_risk",
        }:
            errors.append(
                f"{src} depends on the sync entry point. Import pure calculations directly."
            )
        if not (deferred and (src, dst) in BACK_EDGES):
            graph.add(src, dst)
    try:
        graph.prepare()
    except CycleError as exc:
        errors.append("Import cycle: " + " -> ".join(exc.args[1]))
    return errors


def report(repo: Path, paths: list[str]) -> dict:
    names, edges, errors = scan(repo)
    from scripts.agents.financial_context import describe

    focus = set()
    unmatched = []
    for path in paths:
        module = Path(path).stem.removeprefix("test_")
        if module in names and path.startswith(("scripts/analysis/", "tests/python/")):
            focus.add(module)
        else:
            unmatched.append(path)
    for domain in describe(unmatched).values():
        focus.update(Path(owner).stem for owner in domain["owners"] if owner.endswith(".py"))
    selected = [e for e in edges if not paths or focus.intersection(e[:2])]
    return dict(
        scope="scripts/analysis/*.py (static imports, source imports target)",
        modules=[n for n in names if not paths or n in focus],
        imports=[e._asdict() for e in selected],
        violations=errors + violations(edges),
    )


def diagram(result: dict) -> str:
    lines = ["flowchart LR"]
    for edge in result["imports"]:
        arrow = "-.->" if edge["deferred"] else "-->"
        lines.append(f"    {edge['source']} {arrow} {edge['target']}")
    return "\n".join(lines)
