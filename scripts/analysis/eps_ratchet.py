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
# Reconstructed continuation. The v2–4 pins above remain exclusively for replay.
CONTINUATION = "ac79c749032d1803255ef979c90545d6fecd2a2f15a2bb9f4b93982f7f883f97"
CONTROLS = ("bounded", "cap30")
MINIMUM = {"tracked": (10, 5), "independent": (20, 10)}
MATERIAL = 0.02
EPS = 1e-9
TOLERANCE = 0.01
GUARD = 0.02
BURDENS = ("llm_calls", "manual_steps", "feeds", "tuned_parameters", "ticker_edits")
POLICY = {
    "version": 5,
    "evidence": "Pool disjoint independent waves of the identical frozen implementation and core predictions. Count core once. Report the newest wave separately.",
    "incumbent": "50% reinvestment blend. Future challengers must also clear this comparator.",
    "migration": "Run baseline --bank <private continuation> to verify the pinned four-wave reconstruction and reproduce the cumulative decision.",
    "registration": "Include model.py, operations.json and the reinvestment comparator for every new study. Audit operational tradeoffs before any promotion.",
    "operational_counts": BURDENS,
    "simplification": "Separate review route. Identical rerun.csv, zero LLM calls and manual steps, cut a burden >=25% without adding another. Count scored coverage even for ties.",
    "relative_mae_budget_vs_bounded": TOLERANCE,
    "diagnostics": ["issuer omissions", "95% issuer interval", "one-sided 95% budget bound"],
    "guard_vs_bounded_by_horizon_tech_diverse_and_vs_cap30_pooled": GUARD,
    "scope": "FY3–5 EPS, FY2 = 100. Review only.",
    "fallback": "bounded consensus, FY2/FY1 growth clipped to [-15%, 30%]",
    "simpler": "cap30, expansion-only override capped at 30%",
    "original": "Beat bounded on tracked pooled, issuer-weighted, tech and diverse. No worse tracked horizon.",
    "new": "Beat bounded on cumulative independent issuers and cap30 on tracked and unused issuers, pooled and issuer-weighted.",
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


def _continuation(bank):
    path = bank / "continuation.json"
    if _sha(path) != CONTINUATION:
        raise ValueError("changed continuation")
    return json.loads(path.read_text())


def _pinned(bank, name):
    path = bank / name
    pins = _continuation(bank)["files"] if (bank / "continuation.json").exists() else PIN
    if _sha(path) != pins[name]:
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


def _identity(study, core):
    # Include the implementation and every core call, independent of row order.
    calls = [(key, core[key]["candidate"]) for key in sorted(core)]
    encoded = json.dumps(calls, allow_nan=False).encode()
    return {"model": _sha(study / "model.py"), "calls": hashlib.sha256(encoded).hexdigest()}


def _sealed_digest(bank, name):
    path = bank / "scores" / name
    seal = bank / "seals" / name
    if path.name != name or not seal.exists():
        raise ValueError("unsealed prior score")
    digest = _sha(path)
    if json.loads(seal.read_text()) != digest:
        raise ValueError("changed prior score")
    return digest


def _receipt(bank, path):
    old = json.loads(path.read_text())
    seal = bank / "registrations" / path.name
    if old.get("version") == 5 or seal.exists():
        if not seal.exists() or json.loads(seal.read_text()) != _sha(path):
            raise ValueError("changed registration")
    return old


def _previous(bank, record):
    previous = {}
    for seal in (bank / "registrations").glob("*.json"):
        if not (bank / "receipts" / seal.name).exists():
            raise ValueError("missing earlier registration")
    for path in sorted((bank / "receipts").glob("*.json")):
        old = _receipt(bank, path)
        score = bank / "scores" / path.name
        if old.get("version") == 5 and score.exists():
            digest = _sealed_digest(bank, path.name)
            if json.loads(score.read_text())["registration"] != old:
                raise ValueError("changed earlier registration")
            if old["identity"] == record["identity"]:
                previous[path.name] = digest
        elif old.get("identity") == record["identity"]:
            raise ValueError("settle earlier wave before registering another")
    return previous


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
        record["previous"] = _previous(bank, record)
        _freeze(receipt, record)
        _freeze(bank / "registrations" / receipt.name, _sha(receipt))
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


def _operations(study, predictions, reference="bounded"):
    card = json.loads((study / "operations.json").read_text())
    for field in ("evidence", "maintenance", "onboarding", "failure_modes"):
        if not isinstance(card.get(field), str) or not card[field].strip():
            raise ValueError(f"missing operational evidence {field}")
    before = _burden(card[reference])
    after = _burden(card["candidate"])
    changes = list(zip(before, after, strict=True))
    replay = study / "rerun.csv"
    return dict(
        evidence=_sha(study / "operations.json"),
        counts={k: card[k] for k in (reference, "candidate")},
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
    if version >= 4:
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
    saved = None if register else _receipt(bank, receipt)
    version = POLICY["version"] if register else saved.get("version")
    if register or (study / "operations.json").exists():
        reference = "reinvestment" if version == 5 else "bounded"
        record["operations"] = _operations(study, record["predictions"], reference)
    if version == 5:
        manifest = _continuation(bank)
        for r in refs.values():
            if _number(r, "reinvestment") <= 0:
                raise ValueError("invalid incumbent path")
        identity = _identity(study, core)
        if identity["model"] == manifest["model"]:
            if any(
                not math.isclose(float(r["reinvestment"]), r["candidate"], rel_tol=1e-12)
                for r in refs.values()
            ):
                raise ValueError("inconsistent incumbent replay")
            record["checkpoint"] = CONTINUATION
        record.update(version=5, identity=identity)
        if register:
            _admit(bank, receipt, record)
        else:
            record["previous"] = saved["previous"]
    elif version == 4:
        record["version"] = 4
    if saved is not None and saved != record:
        raise ValueError("registration mismatch")
    return refs, record


def _settle(bank, study, refs):
    core = _rows(_pinned(bank, "core-outcomes.csv"))
    extra = _rows(study / "outcomes.csv")
    if set(extra) != {k for k in refs if k[0] == "independent"} or set(core) | set(extra) != set(
        refs
    ):
        raise ValueError("outcome coverage mismatch")
    return _labels(refs, core | extra)


def _labels(refs, observations):
    results = defaultdict(list)
    for key, row in observations.items():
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


def _checkpoint(bank):
    """Replay sealed forecasts without manufacturing retrospective registrations."""
    evidence = _rows(_pinned(bank, "evidence.csv"))
    _cohort(evidence)
    core = _rows(_pinned(bank, "core.csv"))
    refs = core | evidence
    for r in refs.values():
        r["candidate"] = _number(r, "reinvestment")
    labels = _rows(_pinned(bank, "core-outcomes.csv")) | evidence
    if refs.keys() != labels.keys():
        raise ValueError("outcome coverage mismatch")
    return _labels(refs, labels)


def baseline(bank):
    manifest = _continuation(bank)
    panels = _checkpoint(bank)
    waves = defaultdict(list)
    for row in panels["independent"]:
        waves[row["wave"]].append(row)
    result = _review(panels, verdict(panels), manifest["operations"], 5)
    return dict(
        result,
        provenance=manifest["provenance"],
        locks=manifest["locks"],
        waves={k: {m: _compare(t, m) for m in CONTROLS} for k, t in waves.items()},
    )


def _pool(bank, record, panels):
    # Every score stores its own wave only. Pin the predecessor set at registration
    # so a later score cannot change an earlier receipt's result.
    latest = list(panels["independent"])
    if not latest:
        raise ValueError("no independent outcomes")
    cards = [record["operations"]]
    historical = 0
    if "checkpoint" in record:
        cards.append(_continuation(bank)["operations"])
        original = _checkpoint(bank)["independent"]
        panels["independent"].extend(original)
        historical = len({r["wave"] for r in original})
    symbols, ciks = set(record["symbols"]), set(record["ciks"])
    for name, digest in sorted(record["previous"].items()):
        path = bank / "scores" / name
        if _sealed_digest(bank, name) != digest:
            raise ValueError("changed prior score")
        score = json.loads(path.read_text())
        old = score["registration"]
        if (
            old["identity"] != record["identity"]
            or symbols.intersection(old["symbols"])
            or ciks.intersection(old["ciks"])
        ):
            raise ValueError("incompatible or overlapping wave")
        cards.append(old["operations"])
        symbols.update(old["symbols"])
        ciks.update(old["ciks"])
        panels["independent"].extend(score["wave"])
    return dict(
        cumulative_operations={
            key: all(card[key] for card in cards)
            for key in ("identical_replay", "automated", "no_added_burden", "simpler")
        },
        wave=latest,
        latest={k: _compare(latest, k) for k in (*CONTROLS, "reinvestment")},
        wave_count=historical + 1 + len(record["previous"]),
    )


def _incumbent(panels, result, operations):
    # Use the same two routes for the incremental comparison against the promoted path.
    matched = {p: [dict(r, bounded=r["reinvestment"]) for r in rows] for p, rows in panels.items()}
    comparison = _review(matched, verdict(matched), operations, 5)
    for p, rows in panels.items():
        result["panels"][p]["reinvestment"] = _compare(rows, "reinvestment")
    routes = {key: passed and comparison["routes"][key] for key, passed in result["routes"].items()}
    return dict(
        result,
        routes=routes,
        incumbent=comparison,
        decision=(
            "eligible for independent review" if any(routes.values()) else "retain reinvestment"
        ),
    )


def run(action, bank, study):
    refs, registration = _register(bank, study, action == "register")
    if action == "register":
        return registration
    panels = _settle(bank, study, refs)
    cumulative = registration.get("version") == 5
    evidence = _pool(bank, registration, panels) if cumulative else {}
    result = verdict(panels)
    if "operations" in registration:
        operations = evidence.get("cumulative_operations", registration["operations"])
        result = _review(panels, result, operations, registration.get("version", 3))
        if cumulative and "checkpoint" not in registration:
            result = _incumbent(panels, result, operations)
    report = dict(
        result, **evidence, registration=registration, outcomes=_sha(study / "outcomes.csv")
    )
    outcome = bank / "scores" / (registration["predictions"] + ".json")
    if not outcome.exists():
        _freeze(outcome, report)
        if cumulative:
            _freeze(bank / "seals" / outcome.name, _sha(outcome))
    elif json.loads(outcome.read_text()) != report:
        raise ValueError("changed settlement")
    elif cumulative:
        _sealed_digest(bank, outcome.name)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("policy", "baseline", "register", "score"), nargs="?", default="policy"
    )
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--study", type=Path)
    args = parser.parse_args(argv)
    result = POLICY
    if args.action == "baseline":
        if not args.bank:
            parser.error("supply --bank")
        result = baseline(args.bank)
    elif args.action != "policy":
        if not args.bank or not args.study:
            parser.error("supply --bank and --study")
        result = run(args.action, args.bank, args.study)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
