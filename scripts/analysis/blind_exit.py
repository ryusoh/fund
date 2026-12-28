"""Collect two independent exit estimates and a price-blind decision in private files."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import shutil
from datetime import date
from pathlib import Path

from scripts.analysis import exit_review as e
from scripts.analysis import underwriting as u
from scripts.analysis.valuation_anchors import _source_ok, _text
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_scorecard import freeze
from scripts.utils import strict_json

FAMILIES = ("rates", "terminal")
ROLES = ("one", "two", "judge")
COMMON = """Use only the supplied dated evidence. Work independently in this directory.
No prior forecasts, quotes, historical multiples, target prices or other agents' work.
Do not calculate a valuation. Do not include names, role IDs, price or value in your output.
Separate observations, estimates and missing evidence. Rates and growth are decimals.
The transition starts after seven explicit operating years. Each evidence note is an
object with exactly source (HTTPS document URL), date (ISO), locator (passage),
reason (quantified derivation) and falsifier (measurable reversal criterion).
Use six or more words each for reason and falsifier. Write complete JSON atomically.
"""
ANALYST = """Estimate one operating discount curve and one funded terminal path.
Derive the risk-free rate, equity premium, operating beta, financing adjustments and fades.
Use the supplied calibration schema for rates if available. If inputs are missing use a
single illustrative numeric operating rate, label assumptions and identify missing inputs.
Do not invent data. Estimate duration, incremental returns and growth from replacement
cycles, competitive entry, margins and reinvestment. Explain what funds growth.
Save estimate.json with exactly rates, cases, rateNote, terminalNote. The two notes are
separate evidence notes. Keep each note specific to that family. Cases is an object
keyed bear, base, bull. Each has stages (list of objects with integer years, growth,
roic) and terminal (object with growth and roic). Use one or more stages with equal
total years across scenarios. Terminal growth must be nonnegative and below both
the operating rate and terminal roic. Use only those fields. No other output files.
"""
JUDGE = """Before seeing any candidate, derive independent held-out tests for the
operating discount rate and terminal path. Save tests.json once as a JSON array.
Each test adds metric, low, high and basis (observed, proxy or assumption) to an
evidence note. Explain both inclusive bounds and their limits. Assumptions cannot
break ties. Include rate7 or matureRate plus base.years (total transition years),
base.growth and base.roic (perpetual). Use separate observations from fitted inputs.
Wait for packet.json. Never change the tests. Compare X and Y separately within
rates and terminal. Labels are independently shuffled. Assess quantitative fit and
source quality. Flag overlap with fitted inputs. Respect distinguishing evidence.
If unresolved, give your best conditional pick for each family with uncertainty.
Save decision.json with exactly packet (copy the packet hash), rates and terminal.
Each family contains pick ("X" or "Y"), reason (compare both), falsifier and
independent (boolean, false for overlap with the calibration evidence or a leak).
Use six or more words for each reason and falsifier. No new estimates or pricing.
"""


def read(path: Path) -> Row:
    return dict(strict_json.loads(path.read_text()))


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def manifest(path: Path) -> Row:
    files = list(path.iterdir())
    u.need(
        bool(files) and all(p.is_file() and not p.is_symlink() for p in files), "use regular files"
    )
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def identities(names: list[str]) -> set[str]:
    u.need(all(_text(n) for n in names), "missing agent IDs")
    return {n.strip().casefold() for n in names}


def prepare(root: Path, sources: Path, header: Row) -> None:
    """Only copy a curated, flat directory of primary sources into each assignment."""
    u.need(
        len(identities(header["agents"])) == len(header["agents"]) == 3,
        "require three distinct agents",
    )
    files = manifest(sources)
    root.mkdir(mode=0o700, parents=True)
    freeze(root / "header.json", dict(header, sources=files))
    for role in ROLES:
        work = root / role
        shutil.copytree(sources, work / "sources")
        task = JUDGE if role == "judge" else ANALYST
        title = "{symbol} as of {asOf}, base fiscal year {baseYear}.\n".format(**header)
        (work / "task.txt").write_text(title + COMMON + task)


def check_sources(root: Path, locked: Row) -> None:
    u.need(all(manifest(root / k / "sources") == locked["sources"] for k in ROLES), "source drift")
    u.need(
        strict_json.loads((root / "judge/tests.json").read_text()) == locked["tests"],
        "changed tests",
    )


def lock(root: Path) -> None:
    """Snapshot controls before releasing any analyst output."""
    header = read(root / "header.json")
    u.need(
        not any((root / k / "estimate.json").exists() for k in ROLES[:2]), "estimates precede lock"
    )
    judge = root / "judge"
    tests = strict_json.loads((judge / "tests.json").read_text())
    _controls(tests, date.fromisoformat(header["asOf"]))
    u.need(not (judge / "packet.json").exists(), "already revealed")
    freeze(root / "lock.json", dict(header, tests=tests))


def _controls(tests: list[Row], day: date) -> None:
    metrics = {r["metric"] for r in tests}
    u.need(bool(metrics & {"rate7", "matureRate"}), "missing rate control")
    u.need({"base.years", "base.roic", "base.growth"} <= metrics, "missing terminal controls")
    for row in tests:
        u.need(
            set(row)
            == {
                "metric",
                "low",
                "high",
                "basis",
                "source",
                "date",
                "locator",
                "reason",
                "falsifier",
            },
            "unexpected test",
        )
        neutral = {row["metric"]: 0.0}
        e._test(row, neutral, neutral, day)


def _note(note: Row, day: date) -> None:
    u.need(set(note) == {"source", "date", "locator", "reason", "falsifier"}, "unexpected note")
    u.need(_source_ok(note, day), "invalid analyst source")
    u.need(_text(note["reason"], 6) and _text(note["falsifier"], 6), "missing analysis")


def _candidate(item: Row, header: Row) -> Row:
    u.need(set(item) == {"rates", "cases", "rateNote", "terminalNote"}, "unexpected estimate")
    for key in ("rateNote", "terminalNote"):
        _note(item[key], date.fromisoformat(header["asOf"]))
    cases = item["cases"]
    u.need(set(cases) == set(u.CASES), "missing case")
    for c in cases.values():
        u.need(set(c) == {"stages", "terminal"}, "unexpected case")
        u.need(set(c["terminal"]) == {"growth", "roic"}, "unexpected terminal")
        for s in c["stages"]:
            u.need(set(s) == {"growth", "roic", "years"}, "unexpected stage")
        u.extend([dict(year=0, shares=1, nopatPS=1)], c)
    years = {sum(s["years"] for s in c["stages"]) for c in cases.values()}
    u.need(len(years) == 1 and min(years) > 0, "inconsistent transition")
    spec = item["rates"]
    n = 7 + min(years)
    curve = [u.amount(spec, 1e-12)] * n if number(spec) else u.rates(spec, header["baseYear"], n)
    for case in cases.values():
        u.residual(dict(nopatPS=1), case["terminal"], curve[-1])
    return dict(
        rates=dict(rate7=curve[6], matureRate=curve[-1], note=item["rateNote"]),
        terminal=dict(cases=cases, note=item["terminalNote"]),
    )


def packet(record: Row) -> Row:
    """Only release anonymous assumptions, evidence and tests. No prices or identities."""
    locked = record["lock"]
    _controls(locked["tests"], date.fromisoformat(locked["asOf"]))
    views = [_candidate(item, locked) for item in record["estimates"]]
    u.need(len(views) == 2, "require two estimates")
    data: Row = dict(tests=locked["tests"], commitment=digest(record))
    for family in FAMILIES:
        order = record["order"][family]
        u.need(order in ("AB", "BA"), "invalid order")
        data[family] = {k: views["AB".index(i)][family] for k, i in zip("XY", order, strict=True)}
    return dict(data, packet=digest(data))


def reveal(root: Path) -> None:
    locked = read(root / "lock.json")
    check_sources(root, locked)
    estimates = [read(root / k / "estimate.json") for k in ROLES[:2]]
    order = {k: secrets.choice(("AB", "BA")) for k in FAMILIES}
    record = dict(lock=locked, estimates=estimates, order=order)
    public = packet(record)
    u.need(not (root / "judge/decision.json").exists(), "decision precedes packet")
    freeze(root / "record.json", record)
    freeze(root / "judge/packet.json", public)


def decision(record: Row, vote: Row) -> str:
    u.need(set(vote) == {"packet", *FAMILIES}, "unexpected decision")
    u.need(vote["packet"] == packet(record)["packet"], "wrong packet")
    pair = ""
    for family in FAMILIES:
        row = vote[family]
        u.need(set(row) == {"pick", "independent", "reason", "falsifier"}, "unexpected vote")
        u.need(type(row["independent"]) is bool, "check evidence independence")
        u.need(_text(row["reason"], 6) and _text(row["falsifier"], 6), "missing comparison")
        u.need(row["pick"] in ("X", "Y"), "invalid pick")
        pair += record["order"][family]["XY".index(row["pick"])]
    return pair


def build(record: Row, vote: Row) -> Row:
    pair = decision(record, vote)
    a, b = record["estimates"]
    trial = dict(
        rates=b["rates"],
        cases=b["cases"],
        tests=record["lock"]["tests"],
        blind=dict(record=record, vote=vote, selection=pair),
    )
    return dict(rates=a["rates"], cases=a["cases"], exitReview=trial)


def seal(root: Path) -> None:
    record = read(root / "record.json")
    judge = root / "judge"
    u.need(read(root / "lock.json") == record["lock"], "changed lock")
    u.need(read(judge / "packet.json") == packet(record), "changed packet")
    check_sources(root, record["lock"])
    for k, item in zip(ROLES[:2], record["estimates"], strict=True):
        u.need(read(root / k / "estimate.json") == item, "changed estimate")
    freeze(root / "blind-exit.json", build(record, read(judge / "decision.json")))


def attach(plan: Row, bundle: Row) -> None:
    blind = bundle["exitReview"]["blind"]
    locked = blind["record"]["lock"]
    u.need(all(plan[k] == locked[k] for k in ("symbol", "asOf", "baseYear")), "wrong blind vintage")
    u.need(digest(build(blind["record"], blind["vote"])) == digest(bundle), "changed bundle")
    plan.update(rates=bundle["rates"], exitReview=bundle["exitReview"])
    for k in u.CASES:
        plan["cases"][k].update(bundle["cases"][k])


def audit(first: Row, reviewed: Row) -> Row:
    """Replay before approval, including a provisional pick when controls are inconclusive."""
    report = e.replay(first, reviewed)
    try:
        blind = first["exitReview"]["blind"]
        record, vote = blind["record"], blind["vote"]
        locked = record["lock"]
        names = identities(locked["agents"])
        u.need(len(names) == len(locked["agents"]) == 3, "require distinct analysts and reviewer")
        u.need(not names & identities([first["author"], reviewed["author"]]), "role overlap")
        u.need(locked["sources"], "missing source manifest")
        for key in ("symbol", "asOf", "baseYear"):
            u.need(first[key] == reviewed[key] == locked[key], "wrong blind vintage")
        bundle = build(record, vote)
        actual = dict(rates=first["rates"], cases=e.terminal(first), exitReview=first["exitReview"])
        u.need(digest(bundle) == digest(actual), "changed blind input or decision")
        report["agents"] = sorted(names)
        pair = report["selection"] = blind["selection"]
        selected = e.alternative(first, pair)
        for i, family in enumerate(FAMILIES):
            if not vote[family]["independent"]:
                report["holds"].append(f"check independent evidence for {family}")
            if report["choice"][i] not in ("?", "=", pair[i]):
                report["holds"].append(f"reviewer conflicts with {family} evidence")
        u.need(
            selected["rates"] == reviewed["rates"] and e.terminal(selected) == e.terminal(reviewed),
            "reviewed inputs differ from blind selection",
        )
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError) as exc:
        report["holds"].append(f"missing or invalid blind exit review: {exc}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="step", required=True)
    start = modes.add_parser("prepare")
    start.add_argument("root", type=Path)
    start.add_argument("sources", type=Path)
    start.add_argument("symbol")
    start.add_argument("asOf")
    start.add_argument("baseYear", type=int)
    start.add_argument("agents", nargs=3)
    steps = {"lock": lock, "reveal": reveal, "seal": seal}
    for key in steps:
        modes.add_parser(key).add_argument("root", type=Path)
    join = modes.add_parser("attach")
    join.add_argument("proposal", type=Path)
    join.add_argument("bundle", type=Path)
    join.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.step == "prepare":
        header = {k: vars(args)[k] for k in ("symbol", "asOf", "baseYear", "agents")}
        prepare(args.root, args.sources, header)
    elif args.step == "attach":
        data = read(args.proposal)
        attach(data["underwriting"], read(args.bundle))
        freeze(args.output, data)
    else:
        steps[args.step](args.root)


if __name__ == "__main__":
    main()
