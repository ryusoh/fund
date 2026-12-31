"""Mandatory private exit multiple and terminal price comparisons. No production writes."""

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

from scripts.analysis.eps_ratchet import GUARD, MATERIAL, MINIMUM, TOLERANCE, _burden

PIN = {
    "pe-benchmark.csv": "915722ec2489e54a7fbf278e7024a6584dfd3834b9e2e4631db381fe5ec9ac5f",
    "price-benchmark.csv": "2e84aca39d68148960e5830d22e28e3e9735c78f00d7335c0f9cbf20357c7b27",
    "used.json": "753851ff00a3b36de8f2cdb6edec717b6d8d5a3c40c1e0aadb228ebeac7aa319",
    "tracked.json": "83cfa251e9f3b55fb493fdfdf59d159a2621007c136b448e430b2808e15f0a32",
}
CONTROLS = ("weekly", "spot", "shadow")
POLICY = {
    "version": 2,
    "incumbent": "Supply incumbent.csv with kind,id,signal,incumbent,source,revision for every forecast. Use an archive or date-correct production_replay with its full Git SHA. Compare operating burden against incumbent.",
    "diagnostics": "Weekly, spot, shadow and reconstructed agent forecasts are reported separately. Version 1 receipts retain their original rules.",
    "pe": "Five-calendar-year positive exit P/E. Weekly, spot, ensemble F.",
    "price": "FY5 closing price after filing, before dividends. Bounded EPS with weekly or spot, independent recombination.",
    "procedure": "docs/operations/valuation-research.md#exit-pe-and-terminal-price-ratchets",
    "required": "Register all applicable targets together before opening outcomes. Score and check using the latest private bank, including ledger.json. Never reset it.",
    "accuracy": "Beat the registered production incumbent on tracked and fresh pooled and equal-issuer log errors and in historical tech and diverse panels.",
    "minimum_decisions_and_issuers": MINIMUM,
    "material_relative_change": MATERIAL,
    "simplification": "Reproducible automation with a 25% burden reduction and no increases. Stay within 1% of incumbent on tracked and fresh and 2% on historical tech and diverse panels.",
    "authority": "A pass permits independent review only. Preserve the benchmark until separately approved.",
}


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path):
    return json.loads(path.read_text())


def _rows(path, kind=None):
    rows = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = (kind or row["kind"], row["id"])
            if key in rows or key[0] not in ("pe", "price"):
                raise ValueError("duplicate or unknown target")
            rows[key] = row
    return rows


def _positive(value):
    x = float(value)
    if not math.isfinite(x) or x <= 0:
        raise ValueError("need a positive finite level")
    return x


def _issuer_ids(bank, study):
    issuers = _read(study / "issuers.json")
    used = _read(bank / "used.json")
    for symbol, cik in issuers.items():
        if not symbol or symbol != symbol.strip().upper() or type(cik) is not int or cik <= 0:
            raise ValueError("invalid issuer")
    if not issuers or len(set(issuers.values())) != len(issuers):
        raise ValueError("empty or duplicate issuer")
    if set(issuers) & set(used["symbols"]) or set(issuers.values()) & set(used["ciks"]):
        raise ValueError("issuer overlaps development")
    return issuers


def _validate(key, row, fresh, tracked):
    kind, name = key
    symbol = row["symbol"]
    signal, target = (date.fromisoformat(row[field]) for field in ("signal", "target"))
    if name != f"{symbol}-{signal.year}-12-5" or not row["sector"].strip():
        raise ValueError("invalid December decision")
    if not 1 <= (date(signal.year, 12, 15) - signal).days <= 6:
        raise ValueError("stale signal")
    if kind == "pe":
        if not 1 <= (date(signal.year + 5, 12, 15) - target).days <= 6:
            raise ValueError("invalid calendar horizon")
    elif not 1430 <= (target - signal).days <= 1860:
        raise ValueError("invalid fiscal horizon")
    if symbol in fresh:
        row["panel"] = "independent"
    elif symbol in tracked:
        row["panel"] = "tracked"
    else:
        raise ValueError("unreserved issuer")
    for control in CONTROLS:
        _positive(row[control])


def _incumbents(study, refs):
    path = study / "incumbent.csv"
    if not path.is_file():
        raise ValueError("missing incumbent.csv")
    levels = _rows(path)
    if levels.keys() != refs.keys():
        raise ValueError("incumbent coverage mismatch")
    for key, row in levels.items():
        ref = refs[key]
        if row.get("source") not in ("archive", "production_replay") or not re.fullmatch(
            "[0-9a-f]{40}", row.get("revision") or ""
        ):
            raise ValueError("invalid incumbent provenance")
        signal = date.fromisoformat(row.get("signal") or "")
        if (
            key[1] != f"{ref['symbol']}-{signal.year}-12-5"
            or not 1 <= (date(signal.year, 12, 15) - signal).days <= 6
            or ref.get("signal", str(signal)) != str(signal)
        ):
            raise ValueError("incumbent vintage mismatch")
        ref["incumbent"] = _positive(row.get("incumbent") or "")
        ref["incumbent_source"] = row["source"]


def _operations(study, version):
    card = _read(study / "operations.json")
    for field in ("evidence", "maintenance", "onboarding", "failure_modes"):
        if not isinstance(card.get(field), str) or not card[field].strip():
            raise ValueError("missing operating evidence")
    reference = "shadow" if version == 1 else "incumbent"
    before, after = (_burden(card.get(k, {})) for k in (reference, "candidate"))
    changes = list(zip(before, after, strict=True))
    replay = study / "rerun.csv"
    return {
        "automated": after[0] == after[1] == 0,
        "no_increase": all(b <= a for a, b in changes),
        "simpler": any(a and b <= 0.75 * a for a, b in changes),
        "identical": replay.exists() and _digest(replay) == _digest(study / "predictions.csv"),
    }


def _prepare(bank, study, version):
    for name, digest in PIN.items():
        if _digest(bank / name) != digest:
            raise ValueError(f"changed benchmark {name}")
    if not (study / "design.md").read_text().strip():
        raise ValueError("missing study design")
    fresh = _issuer_ids(bank, study)
    tracked = _read(bank / "tracked.json")
    extra = _rows(study / "independent.csv")
    calls = _rows(study / "predictions.csv")
    kinds = sorted({k for k, _ in calls})
    core = {}
    for kind in kinds:
        core.update(_rows(bank / f"{kind}-benchmark.csv", kind))
    for key, row in extra.items():
        _validate(key, row, fresh, tracked)
    if not kinds or set(kinds) != {k[0] for k, r in extra.items() if r["panel"] == "independent"}:
        raise ValueError("need independent predictions for every target")
    if core.keys() & extra.keys() or calls.keys() != core.keys() | extra.keys():
        raise ValueError("forecast coverage mismatch")
    refs = core | extra
    for key, r in refs.items():
        r["candidate"] = _positive(calls[key]["prediction"])
    files = ("design.md", "issuers.json", "independent.csv", "predictions.csv", "operations.json")
    if version == 2:
        _incumbents(study, refs)
        files += ("incumbent.csv",)
    receipt = dict(
        version=version,
        kinds=kinds,
        issuers=fresh,
        operations=_operations(study, version),
        hashes={f: _digest(study / f) for f in files},
    )
    return refs, extra, receipt


def _join(study, extra):
    labels = _rows(study / "outcomes.csv")
    if labels.keys() != extra.keys():
        raise ValueError("outcome coverage mismatch")
    for key, row in extra.items():
        label = labels[key]
        if label["gap"].strip():
            if label["actual"] or label["date"]:
                raise ValueError("ambiguous gap")
            row["actual"] = None
            continue
        delta = (date.fromisoformat(label["date"]) - date.fromisoformat(row["target"])).days
        if not (delta == 0 if key[0] == "pe" else 0 < delta <= 190):
            raise ValueError("outcome clock mismatch")
        row["actual"] = _positive(label["actual"])


def _stats(rows, control):
    groups = defaultdict(list)
    changed = []
    for row in rows:
        candidate, reference = row["candidate"], _positive(row[control])
        actual = math.log(_positive(row["actual"]))
        baseline = abs(math.log(reference) - actual)
        groups[row["symbol"]].append((baseline, abs(math.log(candidate) - actual)))
        if abs(candidate / reference - 1) >= MATERIAL - 1e-12:
            changed.append(row["symbol"])

    def errors(index):
        return dict(
            pooled=mean(pair[index] for group in groups.values() for pair in group),
            issuer=mean(mean(pair[index] for pair in group) for group in groups.values()),
        )

    return dict(
        n=len(rows),
        issuers=len(groups),
        changed=len(changed),
        changed_issuers=len(set(changed)),
        reference=errors(0),
        candidate=errors(1),
    )


def _compare(rows, control):
    tests = {}
    for panel in ("all", "tracked", "independent", "tech", "diverse"):
        sample = [r for r in rows if panel in ("all", r["panel"], r["slice"])]
        if not sample:
            tests[panel] = dict(accuracy=False, simplification=False, n=0)
            continue
        stat = _stats(sample, control)
        n, m = MINIMUM.get(panel, (0, 0))
        limit = TOLERANCE if n and control in ("shadow", "incumbent") else GUARD
        a, b = stat["candidate"], stat["reference"]
        metrics = ("pooled", "issuer") if n else ("pooled",)
        stat["accuracy"] = (
            stat["changed"] >= n
            and stat["changed_issuers"] >= m
            and all(a[k] < b[k] for k in metrics)
        )
        stat["simplification"] = (
            stat["n"] >= n
            and stat["issuers"] >= m
            and all(a[k] <= (1 + limit) * b[k] for k in metrics)
        )
        tests[panel] = stat
    return tests


def _report(refs, receipt):
    results = {}
    for kind in receipt["kinds"]:
        rows = [r for (k, _), r in refs.items() if k == kind and r["actual"] is not None]
        for row in rows:
            row["slice"] = ""
            if row["panel"] not in MINIMUM:
                row["slice"] = "tech" if row["sector"] == "technology" else "diverse"
        comparisons = {c: _compare(rows, c) for c in CONTROLS}
        hurdles = CONTROLS
        if receipt["version"] == 2:
            comparisons["incumbent"] = _compare(rows, "incumbent")
            hurdles = ("incumbent",)
        tests = [t for c in hurdles for p, t in comparisons[c].items() if p != "all"]
        proxy = [r for r in rows if r.get("proxy")]
        results[kind] = dict(
            accuracy=all(t["accuracy"] for t in tests),
            simplification=all(receipt["operations"].values())
            and all(t["simplification"] for t in tests),
            comparisons=comparisons,
            proxy=_stats(proxy, "proxy") if proxy else None,
            gaps=sum(k == kind and r["actual"] is None for (k, _), r in refs.items()),
        )
        if receipt["version"] == 2:
            results[kind]["incumbent_sources"] = dict(Counter(r["incumbent_source"] for r in rows))
    return dict(
        results=results,
        eligible=all(r["accuracy"] or r["simplification"] for r in results.values()),
    )


def _reserve(ledger, key, receipt):
    if key in ledger:
        raise ValueError("previously reserved submission")
    fresh = receipt["issuers"]
    for entry in ledger.values():
        old = entry["receipt"]["issuers"]
        if fresh.keys() & old.keys() or set(fresh.values()) & set(old.values()):
            raise ValueError("previously reserved issuer")
    ledger[key] = {"receipt": receipt}


def run(action, bank, study):
    path = bank / "ledger.json"
    lock = bank / ".registering"
    lock.mkdir()
    try:
        ledger = _read(path)
        key = _digest(study / "predictions.csv")
        entry = ledger.get(key, {})
        version = (
            POLICY["version"] if action == "register" else entry.get("receipt", {}).get("version")
        )
        if version not in (1, 2):
            raise ValueError("unregistered or unknown policy version")
        refs, extra, receipt = _prepare(bank, study, version)
        if key != receipt["hashes"]["predictions.csv"]:
            raise ValueError("predictions changed during registration")
        if action == "register":
            _reserve(ledger, key, receipt)
            result = dict(registered=key, targets=receipt["kinds"], forecasts=len(refs))
        else:
            if entry.get("receipt") != receipt:
                raise ValueError("unregistered or changed submission")
            _join(study, extra)
            result = dict(
                _report(refs, receipt), predictions=key, labels=_digest(study / "outcomes.csv")
            )
            if entry.get("score") != result:
                if action != "score" or "score" in entry:
                    raise ValueError("unscored or changed settlement")
                entry["score"] = result
            else:
                return result
        temp = lock / "next"
        temp.write_text(json.dumps(ledger, sort_keys=True, indent=2, allow_nan=False) + "\n")
        temp.replace(path)
        return result
    finally:
        (lock / "next").unlink(missing_ok=True)
        lock.rmdir()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("register", "score", "check"))
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--study", type=Path)
    args = parser.parse_args(argv)
    if args.action and not (args.bank and args.study):
        parser.error("provide --bank and --study")
    result = run(args.action, args.bank, args.study) if args.action else POLICY
    print(json.dumps(result, indent=2, allow_nan=False))
    if args.action == "check" and not result["eligible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
