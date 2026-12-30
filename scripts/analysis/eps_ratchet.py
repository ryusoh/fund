"""Register and compare private FY3–5 EPS challengers. No production writes."""

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

PIN = {
    "core.csv": "f5fdc88f69bcbe3da0c0098f68b1b15af1060eac6cac600023a3f99f23242d69",
    "core-outcomes.csv": "6b8ebd84033013f47ad632aebdc3e4af928ca2d9d364d04c46b8daff0a983bf0",
    "used.json": "45d03fa9329a185d48ebd45b3bc6cda1c46070f2026508d8e5b09deb18bd25ea",
}
CONTROLS = ("bounded", "cap30")
MINIMUM = {"tracked": (10, 5), "independent": (20, 10)}
MATERIAL = 0.02
EPS = 1e-9
TOLERANCE = 0.01
GUARD = 0.02
BURDENS = ("llm_calls", "manual_steps", "feeds", "tuned_parameters", "ticker_edits")
POLICY = {
    "version": 4,
    "registration": "Include operations.json for every new study. Audit operational tradeoffs before any promotion.",
    "operational_counts": BURDENS,
    "simplification": "Separate review route. Identical rerun.csv, zero LLM calls and manual steps, cut a burden >=25% without adding another. Count scored coverage even for ties.",
    "relative_mae_budget_vs_bounded": TOLERANCE,
    "diagnostics": ["issuer omissions", "95% issuer interval", "one-sided 95% budget bound"],
    "guard_vs_bounded_by_horizon_tech_diverse_and_vs_cap30_pooled": GUARD,
    "scope": "FY3–5 EPS, FY2 = 100. Review only.",
    "champion": "bounded consensus, FY2/FY1 growth clipped to [-15%, 30%]",
    "simpler": "cap30, expansion-only override capped at 30%",
    "original": "Beat bounded on tracked pooled, issuer-weighted, tech and diverse. No worse tracked horizon.",
    "new": "Beat bounded on unused issuers and cap30 on tracked and unused issuers, pooled and issuer-weighted.",
    "minimum_decisions_and_issuers": MINIMUM,
    "material_relative_change_vs_each_control": MATERIAL,
    "bank": "Use the latest private EPS ratchet bank with receipts and scores. Never restart the registry.",
    "procedure": "docs/operations/valuation-research.md#eps-growth-ratchet",
}


def _freeze(path, value):
    path.parent.mkdir(exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pinned(bank, name):
    path = bank / name
    if _sha(path) != PIN[name]:
        raise ValueError(f"changed benchmark file {name}")
    return path


def _rows(path):
    out = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = tuple(row[k] for k in ("panel", "symbol", "signal", "h", "target"))
            if key in out:
                raise ValueError("duplicate fiscal key")
            out[key] = row
    return out


def _number(row, field):
    value = float(row[field])
    if not math.isfinite(value):
        raise ValueError(f"nonfinite {field}")
    return value


def _check_path(first, row):
    if any(first[k] != row[k] for k in ("quote", "fy2")):
        raise ValueError("mixed fiscal vintage")
    for name in CONTROLS:
        expected = 100 * (float(first[name]) / 100) ** (int(row["h"]) - 2)
        if not math.isclose(float(row[name]), expected):
            raise ValueError("inconsistent benchmark path")


def _cohort(rows):
    companies = {}
    origins = defaultdict(dict)
    for (panel, symbol, signal, h, target), row in rows.items():
        cik = int(row["cik"])
        if panel != "independent" or cik <= 0 or not symbol or symbol != symbol.strip().upper():
            raise ValueError("invalid independent issuer")
        if companies.setdefault(symbol, cik) != cik:
            raise ValueError("changed issuer")
        start = date.fromisoformat(row["fy2"])
        step = int(h) - 2
        gap = (date.fromisoformat(target) - start).days
        if (
            not date.fromisoformat(row["quote"]) < date.fromisoformat(signal) < start
            or abs(gap - 365 * step) > 15
        ):
            raise ValueError("fiscal clock mismatch")
        series = origins[symbol, signal]
        if h not in ("3", "4", "5") or h in series:
            raise ValueError("duplicate or invalid horizon")
        series[h] = row
        if (
            not 100 * 0.85**step - EPS
            <= _number(row, "bounded")
            <= _number(row, "cap30")
            <= 100 * 1.30**step + EPS
        ):
            raise ValueError("invalid benchmark levels")
    if not rows or any(len(v) != 3 for v in origins.values()):
        raise ValueError("need three horizons per independent decision")
    for series in origins.values():
        for h in ("4", "5"):
            _check_path(series["3"], series[h])
    if len(set(companies.values())) != len(companies):
        raise ValueError("duplicate issuer")
    return {"symbols": sorted(companies), "ciks": sorted(companies.values())}


def _admit(bank, receipt, record):
    folder = receipt.parent
    folder.mkdir(exist_ok=True)
    lock = folder / ".reserving"
    lock.mkdir()
    try:
        for path in [_pinned(bank, "used.json"), *folder.glob("*.json")]:
            old = json.loads(path.read_text())
            if any(set(old[k]).intersection(record[k]) for k in ("symbols", "ciks")):
                raise ValueError("previously used holdout issuer")
        _freeze(receipt, record)
    finally:
        lock.rmdir()


def _burden(card):
    counts = []
    for field in BURDENS:
        value = card.get(field)
        if type(value) is not int or value < 0:
            raise ValueError(f"invalid operational count {field}")
        counts.append(value)
    return counts


def _operations(study, predictions):
    card = json.loads((study / "operations.json").read_text())
    for field in ("evidence", "maintenance", "onboarding", "failure_modes"):
        if not isinstance(card.get(field), str) or not card[field].strip():
            raise ValueError(f"missing operational evidence {field}")
    before = _burden(card["bounded"])
    after = _burden(card["candidate"])
    changes = list(zip(before, after, strict=True))
    replay = study / "rerun.csv"
    return dict(
        evidence=_sha(study / "operations.json"),
        counts={k: card[k] for k in ("bounded", "candidate")},
        identical_replay=replay.exists() and _sha(replay) == predictions,
        automated=after[0] == after[1] == 0,
        no_added_burden=all(b <= a for a, b in changes),
        simpler=any(a > 0 and b <= 0.75 * a for a, b in changes),
    )


def _within(rows, control, limit):
    if not rows:
        return False
    baseline = mean(abs(float(r[control]) - r["actual"]) for r in rows)
    return _compare(rows, control)["gain"] + limit * baseline >= -EPS


def _safety(rows):
    import numpy as np

    groups = defaultdict(list)
    for r in rows:
        error = abs(float(r["bounded"]) - r["actual"])
        groups[r["symbol"]].append((error, abs(r["candidate"] - r["actual"])))
    # Resample whole issuers. A positive slack means candidate loss is within the budget.
    sums = np.array([np.sum(groups[s], axis=0) for s in sorted(groups)])
    count = len(sums)
    draws = np.random.default_rng(3089).multinomial(count, [1 / count] * count, size=10000)
    slack = sums[:, 0] * (1 + TOLERANCE) - sums[:, 1]
    sizes = np.array([len(groups[s]) for s in sorted(groups)])
    return dict(
        lower_slack=float(np.quantile((draws @ slack) / (draws @ sizes), 0.05)),
        issuer_slack=float(np.mean(slack / sizes)),
        pooled_slack=float(slack.sum() / sizes.sum()),
    )


def _review(panels, result, operations, version=4):
    safety = {p: _safety(panels[p]) for p in MINIMUM}
    tests = {
        k: operations[k] for k in ("identical_replay", "automated", "no_added_burden", "simpler")
    }
    tests["accuracy_budget"] = all(
        min(s["issuer_slack"], s["pooled_slack"], s["lower_slack"] if version == 3 else 0) >= -EPS
        for s in safety.values()
    )
    for panel, (n, m) in MINIMUM.items():
        rows = panels[panel]
        decisions = {(r["symbol"], r["signal"]) for r in rows}
        tests[panel + "_coverage"] = len(decisions) >= n and len({s for s, _ in decisions}) >= m
        tests[panel + "_horizons"] = all(
            _within([r for r in rows if r["h"] == h], "bounded", GUARD) for h in "345"
        )
        tests[panel + "_cap30"] = _within(rows, "cap30", GUARD)
    tests["other_samples"] = all(_within(panels[p], "bounded", GUARD) for p in ("tech", "diverse"))
    if version == 4:
        checks = dict(result["tests"])
        result = dict(
            result,
            tests=checks,
            diagnostics={
                "robust_to_any_one_removal": checks.pop("robust_to_any_one_removal"),
                "lower_95_positive": checks.pop("lower_95_positive"),
                "lower_budget_bound": all(s["lower_slack"] >= -EPS for s in safety.values()),
            },
        )
    routes = dict(accuracy=all(result["tests"].values()), simplification=all(tests.values()))
    return dict(
        result,
        version=version,
        routes=routes,
        operational_tests=tests,
        safety=safety,
        decision="eligible for independent review" if any(routes.values()) else "retain bounded",
    )


def _register(bank, study, register):
    core = _rows(_pinned(bank, "core.csv"))
    extra = _rows(study / "independent.csv")
    companies = _cohort(extra)
    refs = core | extra
    calls = _rows(study / "predictions.csv")
    if calls.keys() != refs.keys():
        raise ValueError("forecast coverage mismatch")
    for key, r in refs.items():
        if any(r[k] != calls[key][k] for k in ("quote", "fy2")):
            raise ValueError("vintage drift")
        r["candidate"] = _number(calls[key], "prediction")
    record = dict(
        companies,
        reference=_sha(study / "independent.csv"),
        predictions=_sha(study / "predictions.csv"),
    )
    receipt = bank / "receipts" / (record["predictions"] + ".json")
    if register or (study / "operations.json").exists():
        record["operations"] = _operations(study, record["predictions"])
    if register:
        record["version"] = POLICY["version"]
        _admit(bank, receipt, record)
    else:
        saved = json.loads(receipt.read_text())
        if saved.get("version") == 4:
            record["version"] = 4
        if saved != record:
            raise ValueError("registration mismatch")
    return refs, record


def _settle(bank, study, refs):
    core = _rows(_pinned(bank, "core-outcomes.csv"))
    extra = _rows(study / "outcomes.csv")
    if set(extra) != {k for k in refs if k[0] == "independent"} or set(core) | set(extra) != set(
        refs
    ):
        raise ValueError("outcome coverage mismatch")
    results = defaultdict(list)
    for key, row in (core | extra).items():
        if not row["provider"] and not row["label_date"]:
            continue
        lag = (date.fromisoformat(row["label_date"]) - date.fromisoformat(row["target"])).days
        if not 90 <= lag <= 180 or row["label_date"] > "2026-12-29":
            raise ValueError("invalid outcome clock")
        results[key[0]].append(dict(refs[key], actual=_number(row, "provider")))
    return results


def _compare(rows, control):
    grouped = defaultdict(list)
    changed = set()
    for r in rows:
        base = float(r[control])
        grouped[r["symbol"]].append(abs(base - r["actual"]) - abs(r["candidate"] - r["actual"]))
        if abs(base - r["candidate"]) >= MATERIAL * base - EPS:
            changed.add((r["symbol"], r["signal"]))
    return dict(
        n=len(rows),
        gain=mean(d for a in grouped.values() for d in a),
        issuer_gain=mean(mean(a) for a in grouped.values()),
        decisions=len(changed),
        issuers=len({s for s, _ in changed}),
    )


def _uncertainty(rows):
    import numpy as np

    names = sorted({r["symbol"] for r in rows})
    totals = []
    counts = []
    for s in names:
        company = [r for r in rows if r["symbol"] == s]
        totals.append(
            sum(
                abs(float(r["bounded"]) - r["actual"]) - abs(r["candidate"] - r["actual"])
                for r in company
            )
        )
        counts.append(len(company))
    draws = np.random.default_rng(3089).multinomial(
        len(names), [1 / len(names)] * len(names), size=10000
    )
    interval = np.quantile((draws @ totals) / (draws @ counts), [0.025, 0.975])
    leave = min((sum(totals) - v) / (len(rows) - n) for v, n in zip(totals, counts, strict=True))
    return interval.tolist(), leave


def _wins(stat):
    return min(stat["gain"], stat["issuer_gain"]) > EPS


def verdict(panels):
    if not panels.get("independent"):
        raise ValueError("no independent outcomes")
    stats = {panel: {k: _compare(rows, k) for k in CONTROLS} for panel, rows in panels.items()}
    watch = panels["tracked"]
    interval, leave = _uncertainty(watch)
    horizons = [_compare([r for r in watch if r["h"] == h], "bounded")["gain"] for h in "345"]
    t = stats["tracked"]["bounded"]
    tests = dict(
        pooled=t["gain"] > EPS,
        issuer_weighted=t["issuer_gain"] > EPS,
        robust_to_any_one_removal=leave > EPS,
        no_worse_horizon=min(horizons) >= -EPS,
        lower_95_positive=interval[0] > EPS,
        technology=stats["tech"]["bounded"]["gain"] > EPS,
        diversified=stats["diverse"]["bounded"]["gain"] > EPS,
        independent=_wins(stats["independent"]["bounded"]),
        material=all(
            stats[p][k]["decisions"] >= n and stats[p][k]["issuers"] >= m
            for p, (n, m) in MINIMUM.items()
            for k in CONTROLS
        ),
        simpler=all(_wins(stats[p]["cap30"]) for p in MINIMUM),
    )
    return dict(
        version=2,
        decision="eligible for independent review" if all(tests.values()) else "retain bounded",
        tests=tests,
        panels=stats,
        tracked_interval=interval,
        min_leave=leave,
        horizons=horizons,
    )


def run(action, bank, study):
    refs, registration = _register(bank, study, action == "register")
    if action == "register":
        return registration
    panels = _settle(bank, study, refs)
    result = verdict(panels)
    if "operations" in registration:
        result = _review(panels, result, registration["operations"], registration.get("version", 3))
    report = dict(result, registration=registration, outcomes=_sha(study / "outcomes.csv"))
    outcome = bank / "scores" / (registration["predictions"] + ".json")
    if not outcome.exists():
        _freeze(outcome, report)
    elif json.loads(outcome.read_text()) != report:
        raise ValueError("changed settlement")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("policy", "register", "score"), nargs="?", default="policy"
    )
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--study", type=Path)
    args = parser.parse_args(argv)
    if args.action != "policy" and (not args.bank or not args.study):
        parser.error("supply --bank and --study")
    result = POLICY if args.action == "policy" else run(args.action, args.bank, args.study)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
