"""Coordinate the private historical panel. Never read a live portfolio or write a forecast ledger."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from scripts.analysis.annual_plan import digest, require
from scripts.analysis.forecast_economics import evaluate as economics
from scripts.analysis.forecast_errors import cases, paired, summarize
from scripts.analysis.forecast_panel import PANEL, Panel, fingerprint, method
from scripts.analysis.forecast_regimes import evaluate
from scripts.analysis.forecast_shifts import evaluate as shifts
from scripts.analysis.forecast_walk import replay
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_scorecard import freeze
from scripts.utils.strict_json import loads


def _json(path: Path) -> Row:
    require(path.is_file() and not path.is_symlink(), "Missing or unsafe submission")
    value = loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError("Expected an object")
    return value


def _pins(tasks: dict[str, Row]) -> Row:
    return {
        k: dict(case=a["case"], rep=a["rep"], masked=a["masked"], sha256=fingerprint(a["task"]))
        for k, a in tasks.items()
    }


def prepare(root: Path, model: str, control: bool = False, sample: str = "primary") -> None:
    """Create one empty working directory per new analyst and withhold the key."""
    require(model.strip(), "Record the model environment and budget")
    instructions = "" if control else method()
    panel = Panel(sample)
    tasks = panel.tasks(instructions)
    root.mkdir(mode=0o700, parents=True)
    plan = dict(
        model=model,
        method=instructions,
        roster=_pins(tasks),
        prompt=(PANEL / "prompt.txt").read_text(),
        panel=digest(panel.statements_for_digest()),
    )
    if sample != "primary":
        plan["sample"] = sample
    freeze(root / "design.json", plan)
    for k, a in tasks.items():
        folder = root / k
        folder.mkdir(mode=0o700)
        (folder / "task.txt").write_text(a["task"])


def design(root: Path) -> Row:
    plan = _json(root / "design.json")
    panel = Panel(plan.get("sample", "primary"))
    require(plan["panel"] == digest(panel.statements_for_digest()), "Panel changed")
    require(plan["roster"] == _pins(panel.tasks(plan["method"])), "Assignment drift")
    return plan


def validate(data: Row, masked: bool) -> None:
    require(set(data) == {"basis", "recognition", "y1", "y2"}, "Unexpected forecast fields")
    require(
        type(data["recognition"]) is bool
        and isinstance(data["basis"], str)
        and data["basis"].strip(),
        "Invalid rationale or recognition",
    )
    for y in ("y1", "y2"):
        v = data[y]
        require(
            isinstance(v, list) and len(v) == (4 if masked else 6) and all(map(number, v)),
            "Invalid forecast vector",
        )
        require(
            v[0] > 0 and (masked or v[3] >= 0) and v[-2] <= v[1] <= v[-1],
            "Invalid levels or interval",
        )


def seal(root: Path, ids: Sequence[str]) -> None:
    plan = design(root)
    pin = digest(plan)
    for k in ids:
        require(k in plan["roster"], "Unknown worker")
        assignment = plan["roster"][k]
        folder = root / k
        require(
            not folder.is_symlink()
            and fingerprint((folder / "task.txt").read_text()) == assignment["sha256"],
            "Task changed",
        )
        answer = _json(folder / "forecast.json")
        validate(answer, assignment["masked"])
        freeze(root / "sealed" / (k + ".json"), dict(design=pin, worker=k, answer=answer))


def submissions(root: Path, plan: Row) -> Row:
    roster = plan["roster"]
    require(
        {p.name for p in (root / "sealed").iterdir()} == {k + ".json" for k in roster},
        "Need one sealed answer per assignment",
    )
    result: Row = {}
    pin = digest(plan)
    for k, a in roster.items():
        row = _json(root / "sealed" / (k + ".json"))
        require(row["design"] == pin and row["worker"] == k, "Mixed studies or assignment")
        validate(row["answer"], a["masked"])
        result[k] = row["answer"]
    return result


def lock(root: Path) -> None:
    plan = design(root)
    freeze(root / "lock.json", dict(design=digest(plan), answers=digest(submissions(root, plan))))


def locked(root: Path) -> tuple[Row, Row]:
    plan = design(root)
    answers = submissions(root, plan)
    require(
        _json(root / "lock.json") == dict(design=digest(plan), answers=digest(answers)),
        "Study changed after lock",
    )
    return plan, answers


def read_run(root: Path) -> tuple[Row, list[Row]]:
    plan, answers = locked(root)
    return plan, cases(plan, answers)


def compare(baseline: Path, candidate: Path) -> Row:
    left, old = read_run(baseline)
    right, new = read_run(candidate)
    require(left["method"] != right["method"], "Identical forecast methods")
    for key in ("panel", "prompt", "model"):
        require(left[key] == right[key], f"Incompatible {key}")
    return dict(control=digest(left), candidate=digest(right), **paired(old, new))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    setup = cmd.add_parser("prepare")
    setup.add_argument("--control", action="store_true")
    setup.add_argument("--model", required=True)
    setup.add_argument(
        "--sample", choices=("primary", "external", "unseen", "holdout"), default="primary"
    )
    collect = cmd.add_parser("seal")
    for p in (
        setup,
        collect,
        cmd.add_parser("lock"),
        cmd.add_parser("score"),
        cmd.add_parser("walk"),
        cmd.add_parser("regimes"),
        cmd.add_parser("economics"),
        cmd.add_parser("shifts"),
        cmd.add_parser("compare"),
    ):
        p.add_argument("root", type=Path)
    collect.add_argument("workers", nargs="+")
    cmd.choices["compare"].add_argument("candidate", type=Path)
    cmd.choices["regimes"].add_argument("external", type=Path)
    cmd.choices["economics"].add_argument("external", type=Path)
    cmd.choices["economics"].add_argument("unseen", type=Path)
    for sample in ("external", "unseen", "holdout"):
        cmd.choices["shifts"].add_argument(sample, type=Path)
    for op in ("score", "walk", "compare", "regimes", "economics", "shifts"):
        cmd.choices[op].add_argument("output", type=Path)
    args = parser.parse_args(argv)
    root = args.root
    if args.action == "prepare":
        prepare(root, args.model, args.control, args.sample)
    elif args.action == "seal":
        seal(root, args.workers)
    elif args.action == "lock":
        lock(root)
    elif args.action == "shifts":
        runs = {s: locked(getattr(args, s)) for s in ("external", "unseen", "holdout")}
        freeze(args.output, shifts(dict(primary=locked(root), **runs)))
    elif args.action == "economics":
        freeze(
            args.output,
            economics(
                dict(
                    primary=locked(root), external=locked(args.external), unseen=locked(args.unseen)
                )
            ),
        )
    elif args.action == "regimes":
        freeze(args.output, evaluate(locked(root), locked(args.external)))
    elif args.action == "walk":
        plan, answers = locked(root)
        require(plan.get("sample", "primary") == "primary", "Use regimes for external evaluation")
        freeze(
            args.output, dict(design=digest(plan), answers=digest(answers), **replay(plan, answers))
        )
    elif args.action == "score":
        plan, data = read_run(root)
        freeze(args.output, dict(design=digest(plan), cases=data, summary=summarize(data)))
    else:
        freeze(args.output, compare(root, args.candidate))


if __name__ == "__main__":
    main()
