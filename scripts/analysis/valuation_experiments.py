"""Read-only return tests on one live forecast. No position or policy changes."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

from scripts.analysis import belief_gap as gap
from scripts.analysis import exit_pe_history
from scripts.analysis.burn_in import operating_pe
from scripts.analysis.exit_pe_history import digest as snapshot_digest
from scripts.analysis.research_challenge import probability_estimate
from scripts.analysis.underwriting import CASES, amount, need
from scripts.analysis.valuation_consensus import Row
from scripts.analysis.valuation_inputs import valuation_dir
from scripts.utils import strict_json


def _matched_base(config: Row, base: Row, test: Row, inputs: Row) -> float:
    """Replace one exit entirely, with earnings, interest and net cash on the same basis."""
    eps, cash, pe = base["terminalEps"], base["cashTotalValue"], base["exitPe"]
    factor = (1 + inputs["divRate"]) ** inputs["horizon"]
    operating = (
        config["model"]["preferences"].get("overrides", {}).get("epsBasis") == "taxedOperating"
    )
    if set(test) == {"durationYears"}:
        scenario = next(s for s in config["scenarios"] if s["id"] == "base")
        plan = scenario["drivers"]["burnIn"]
        years = test["durationYears"]
        need(
            type(years) is int and 0 <= years <= 100 and plan.get("nwcRecoveryM") is None,
            "invalid duration or liquidation floor",
        )
        fade = plan["fade"]
        need(
            operating and math.isclose(pe, operating_pe(fade), abs_tol=5e-7, rel_tol=0),
            "duration test requires a matching operating exit",
        )
        if years != fade["years"]:
            pe = round(operating_pe(dict(fade, years=years)), 6)
    else:
        need(
            set(test) == {"parentNetCashPS", "reservePS", "afterTaxInterestPS", "operatingPe"},
            "supply attributable net cash, reserve, interest and operating P/E",
        )
        need(
            not operating,
            "operating earnings already exclude interest",
        )
        eps = amount(eps - amount(test["afterTaxInterestPS"]), 1e-12)
        cash = (amount(test["parentNetCashPS"]) - amount(test["reservePS"])) * factor
        pe = amount(test["operatingPe"], 1e-12)
    return amount(eps * pe * factor + cash, 1e-12)


def replay(config: Row, packet: Row, as_of: date) -> Row:
    """Each experiment starts from the same baseline. Never stack changes implicitly."""
    need(
        set(packet)
        == {"symbol", "marketDataUpdatedAt", "snapshotDigest", "probabilities", "matched"}
        and isinstance(packet["probabilities"], list)
        and isinstance(packet["matched"], list)
        and packet["symbol"] == config["symbol"]
        and packet["snapshotDigest"] == snapshot_digest(config)
        and date.fromisoformat(packet["marketDataUpdatedAt"][:10]) <= as_of
        and packet["marketDataUpdatedAt"] == config["market"]["marketDataUpdatedAt"],
        "mismatched experiment snapshot",
    )
    cutoff = date.fromisoformat(packet["marketDataUpdatedAt"][:10])
    overrides = config["model"]["preferences"].get("overrides", {})
    if overrides.get("eps") not in (None, ""):
        reviewed = gap._parse_iso_day(overrides.get("epsAsOf"))
        need(
            reviewed is not None and reviewed <= cutoff,
            "earnings override needs a date by the snapshot cutoff",
        )
    price, source = gap._resolve_effective_price(config, {}, snapshot_only=True)
    need(
        source == "config_snapshot" and overrides.get("price") in (None, ""),
        "experiments require a snapshot quote without price overrides",
    )
    inputs = gap._extract_model_inputs(config, price)
    blocked, _ = gap._evaluate_gate1(
        config, gap._latest_journal_entry(config.get("decision_journal")), inputs["eps"]
    )
    need(
        not blocked
        and gap.permitted(config, "valuation")
        and not config.get("refresh", {}).get("eventHold"),
        "valuation unavailable",
    )
    rows = gap._build_scenario_outcomes(
        config, inputs["eps"], inputs["price"], inputs["horizon"], inputs["divRate"]
    )
    need(
        bool(rows) and len(rows or []) == 3 and {o["id"] for o in rows or []} == set(CASES),
        "need three priced cases",
    )
    outcomes = {o["id"]: o for o in rows or []}
    exits = {k: r["terminalTotalValue"] for k, r in outcomes.items()}
    weights = {k: r["prob"] for k, r in outcomes.items()}
    reference = gap.return_tests(weights, exits, inputs)
    tests = []
    names: set[str] = set()
    for item in packet["probabilities"]:
        mix = probability_estimate(item, cutoff, config["symbol"])
        name = item["author"].strip().casefold()
        need(name not in names, "duplicate probability analyst")
        names.add(name)
        tests.append(dict(weights=mix, **gap.return_tests(mix, exits, inputs)))
    need(bool(tests) and bool(packet["matched"]), "need probability and matched tests")
    for test in packet["matched"]:
        alt = _matched_base(config, outcomes["base"], test, inputs)
        tests.append(dict(change=test, **gap.return_tests(weights, dict(exits, base=alt), inputs)))
    for row in tests:
        row["fairDelta"] = row["fair"] - reference["fair"]
    return dict(reference=reference, researchHold=inputs["researchHold"], tests=tests)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True, type=str.upper)
    parser.add_argument("--experiment", required=True, type=Path)
    parser.add_argument("--data-dir", type=Path, default=gap.DEFAULT_DATA_DIR)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args(argv)
    try:
        configs, prices, holdings = gap.load_analysis_universe(args.data_dir)
        sym = args.ticker
        config = configs[sym]
        report = gap.analyze_ticker_gap(
            sym, configs, prices, holdings, snapshot_only=True, as_of=args.as_of
        )
        need(bool(report.get("valuation")), "valuation unavailable")
        report["snapshotDigest"] = snapshot_digest(config)
        report["experiment"] = replay(
            config,
            strict_json.loads(args.experiment.read_text()),
            date.fromisoformat(report["asOf"]),
        )
        report["exitPeAudit"] = exit_pe_history.audit(
            config, sym, valuation_dir(args.data_dir) / "pe-history"
        )
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, ArithmeticError, KeyError, AttributeError) as exc:
        sys.stderr.write(f"Invalid experiment: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
