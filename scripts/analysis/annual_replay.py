"""Offline candidate only. Require the frozen main snapshot and its exact assumptions key."""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from datetime import date
from pathlib import Path

from scripts.analysis import annual_plan, scenario_checkpoints, valuation_inputs, verify_thesis
from scripts.analysis.annual_plan import require
from scripts.analysis.research_challenge import live_value
from scripts.analysis.valuation_consensus import Row
from scripts.analysis.valuation_scorecard import freeze
from scripts.utils.strict_json import loads


def _summary(cfg: Row) -> Row:
    value = live_value(cfg)
    require(value, "No standard valuation")
    return dict(
        value=value,
        base=next(s["growth"] for s in cfg["scenarios"] if s["id"] == "base"),
        checkpoints={
            r["id"]: r["modeled_value"]
            for r in cfg["predictions"]
            if r["id"].startswith("checkpoint:")
            and r["id"].endswith(":base")
            and "modeled_value" in r
        },
        guide=verify_thesis.check_base_under_guide(cfg),
    )


def candidate(cfg: Row, plan: Row, as_of: date) -> Row:
    """Recompile only the requested paths, preserving registered and resolved predictions."""
    result = deepcopy(cfg)
    p = result["model"]["preferences"]
    require(plan["parent"] == annual_plan.assumptions_key(cfg), "Different parent")
    require(
        all(not s.get("name", "").upper().startswith("RETIRED") for s in cfg["scenarios"]),
        "Retired valuation",
    )
    p["annualPlan"] = plan
    annual_plan.strip(result)
    annual_plan.project(result)
    annual_plan.verify(result, cfg)
    proposals = scenario_checkpoints.build_checkpoints(result, as_of, refresh=True)
    pending = {item["id"]: item for item in proposals}
    require(bool(pending), "No open annual projections")
    kept = []
    for item in result["predictions"]:
        if item["id"] in pending:
            require(
                not item.get("resolved") and item["id"] not in cfg.get("forecastOrigins", {}),
                "Registered forecast is immutable",
            )
        else:
            kept.append(item)
    result["predictions"] = kept + [dict(item, registered_date=str(as_of)) for item in proposals]
    check = verify_thesis.check_checkpoint_scenario_parity(result)
    require(check["status"] == "PASS", check["detail"])
    return result


def replay(path: Path, plan: Row, as_of: date, output: Path) -> Row:
    require(
        not (valuation_inputs.valuation_dir(path.parent) / "events" / path.name).exists(),
        "Use the event tree",
    )
    prior = loads(path.read_text())
    require(valuation_inputs.compose(path, deepcopy(prior)) == prior, "Out-of-sync assumptions")
    result = candidate(prior, plan, as_of)
    before = _summary(prior)
    after = _summary(result)
    source = output / "valuation" / "assumptions" / path.name
    freeze(source, valuation_inputs.authored(result))
    round_trip = valuation_inputs.compose(output / "data" / "analysis" / path.name, deepcopy(prior))
    require(round_trip == result, "Candidate does not round trip")
    report = dict(
        symbol=prior["symbol"],
        asOf=str(as_of),
        mode="shadow",
        parent=plan["parent"],
        snapshot=annual_plan.digest(prior),
        plan=annual_plan.digest(plan),
        before=before,
        after=after,
        change=after["value"]["fair"] - before["value"]["fair"],
    )
    freeze(output / "reports" / path.name, report)
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args(argv)
    if not args.plan:
        print(annual_plan.assumptions_key(loads(args.snapshot.read_text())))
        return
    require(args.output and args.as_of, "Specify a private output and decision date")
    require(
        not args.output.resolve().is_relative_to(args.snapshot.resolve().parent.parent.parent),
        "Use a private directory outside the checkout",
    )
    result = replay(args.snapshot, loads(args.plan.read_text()), args.as_of, args.output)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
