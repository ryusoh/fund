"""Private monthly probability ledger and month-end Git replay. No live writes."""

from __future__ import annotations

import argparse
import calendar
import json
import re
import subprocess
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from statistics import mean
from typing import Callable

from scripts.analysis import valuation_outcomes as market
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_distribution import _utc
from scripts.analysis.valuation_replay import ROOT, _hash
from scripts.analysis.valuation_snapshot import digest, read_manifest
from scripts.diagnostics import probability_model as model
from scripts.diagnostics.probability_model import Row
from scripts.utils import strict_json

STATE = ROOT / ".agents/state/probability_shadow" / model.VERSION
DAY = timedelta(days=1)
Clock = Callable[[], datetime]


def _symbols(index: Row) -> list[str]:
    names = [item["symbol"] for item in index["tickers"]]
    if len(names) != len(set(names)) or not all(re.fullmatch(r"[A-Z0-9.-]+", s) for s in names):
        raise ValueError("Invalid or duplicate ticker")
    return sorted(names)


def _publication(folder: Path) -> tuple[Row, Row, str]:
    """Match the exact published config and history bytes by their canonical hashes."""
    record = read_manifest(folder)
    index = strict_json.loads((folder / "index.json").read_text())
    if digest(index) != record["index"] or _symbols(index) != sorted(record["tickers"]):
        raise ValueError("Changed valuation index")
    configs, histories = {}, {}
    for symbol, item in record["tickers"].items():
        cfg = strict_json.loads((folder / f"{symbol}.json").read_text())
        history = strict_json.loads((folder / f"{symbol}.history.json").read_text())
        if digest(cfg) != item["config"] or digest(history) != item["history"]:
            raise ValueError(f"Unpublished change for {symbol}")
        configs[symbol], histories[symbol] = cfg, history
    return configs, histories, digest(record)


def _version(price_only: bool, tail_months: int | None) -> str:
    if tail_months is None:
        return model.PRICE_VERSION if price_only else model.VERSION
    if tail_months not in model.TAIL_SCALES:
        raise ValueError("Unsupported volatility-tail horizon")
    return f"{model.TAIL_VERSION}-{tail_months}"


def _build(
    configs: Row,
    histories: Row,
    archive: Row,
    now: datetime,
    origin: str,
    *,
    proxy: bool = False,
    price_only: bool = False,
    tail_months: int | None = None,
) -> Row:
    version = _version(price_only, tail_months)
    if tail_months is not None and (proxy or now.date() <= model.TAIL_AS_OF):
        raise ValueError("Volatility-tail forecasts require a prospective origin")
    panel, excluded = {}, {}
    for symbol, cfg in configs.items():
        try:
            panel[symbol] = model.prepare(
                symbol, cfg, histories.get(symbol), archive.get(symbol, {}), now
            )
        except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError) as exc:
            excluded[symbol] = str(exc)
    start = market._session(now.date() + DAY)
    rows = {}
    for symbol in panel:
        row = (
            model.price_forecast(symbol, panel, tail_months=tail_months)
            if price_only or tail_months is not None
            else model.forecast(symbol, panel, proxy=proxy)
        )
        months = 3 if proxy else row["months"]
        end = market._session(market.anniversary(start, months))
        rows[symbol] = dict(**row, start=str(start), end=str(end), scoredMonths=months)
    return dict(
        version=version,
        origin=origin,
        asOf=now.isoformat(),
        proxy=proxy,
        rows=rows,
        excluded=excluded,
        caseOrder=list(model.CASES),
        seed=model.SEED,
        paths=model.PATHS,
        trainingEnds=[str(d) for d in model.dates(now.date())],
    )


def _result(symbol: str, row: Row, provider: market.Provider) -> Row:
    start, end = (date.fromisoformat(row[k]) for k in ("start", "end"))
    prices = market._read(provider, symbol, start, end)
    levels = market._pair(prices, start, end)
    if levels is None:
        raise ValueError(f"Missing scheduled adjusted close for {symbol}")
    realized = (levels[1] / levels[0]) ** (12 / row["scoredMonths"]) - 1
    score = model.price_score if "priceFactors" in row else model.score
    return dict(levels=levels, **score(row, realized))


def _frozen(
    plan: Row, state: Path, symbol: str, row: Row, clock: Clock, provider: market.Provider
) -> Row:
    path = state / "scores" / f"{plan['digest']}-{symbol}.json"
    if not path.exists():
        result = _result(symbol, row, provider)
        _save(
            path,
            dict(plan=plan["digest"], symbol=symbol, observed=_utc(clock).isoformat(), **result),
        )
    saved: Row = _read(path)["snapshot"]
    observed = datetime.fromisoformat(saved["observed"])
    if (
        saved["plan"] != plan["digest"]
        or saved["symbol"] != symbol
        or observed > clock()
        or str(observed.date()) <= row["end"]
    ):
        raise ValueError("Wrong or future settlement")
    return saved


def _evaluate(plan: Row, today: date, settle: Callable[[str, Row], Row]) -> Row:
    report = {k: v for k, v in plan.items() if k != "rows"}
    rows = {}
    for symbol, row in plan["rows"].items():
        item = rows[symbol] = {
            k: v for k, v in row.items() if k not in ("returns", "priceFactors", "tailGross")
        }
        if row["end"] >= str(today):
            item["status"] = "pending"
            continue
        try:
            item.update(settle(symbol, row), status="scored")
        except ValueError as exc:
            item.update(status="gap", reason=str(exc))
    return dict(**report, rows=rows)


def _average(rows: list[Row]) -> Row:
    models = dict(rows[0]["scores"])
    if "continuous" in rows[0]:
        models["continuous"] = rows[0]["continuous"]
    return {
        name: {
            metric: mean(
                (r["continuous"] if name == "continuous" else r["scores"][name])[metric]
                for r in rows
            )
            for metric in metrics
        }
        for name, metrics in models.items()
    }


def _disjoint(periods: dict[str, list[Row]]) -> list[Row]:
    selected = []
    last = ""
    for start, group in sorted(periods.items()):
        if start <= last or any(r["status"] != "scored" for r in group):
            continue
        last = group[0]["end"]
        selected.append(dict(start=start, end=last, count=len(group), scores=_average(group)))
    return selected


def _period_mean(selected: list[Row]) -> Row | None:
    if not selected:
        return None
    return {
        arm: {k: mean(p["scores"][arm][k] for p in selected) for k in metrics}
        for arm, metrics in selected[0]["scores"].items()
    }


def _summary(plans: list[Row]) -> Row:
    """Equal weight per disjoint period, with all paired rows separately available."""
    cohorts: dict[int, dict[str, list[Row]]] = defaultdict(lambda: defaultdict(list))
    seen = set()
    for plan in sorted(plans, key=lambda p: p["asOf"]):
        for symbol, row in plan["rows"].items():
            # A holiday can give successive monthly registrations the very same entry.
            key = (row["scoredMonths"], row["start"], symbol)
            if key in seen:
                continue
            seen.add(key)
            cohorts[row["scoredMonths"]][row["start"]].append({**row, "symbol": symbol})
    report = {}
    for months, periods in sorted(cohorts.items()):
        rows = [r for group in periods.values() for r in group]
        scored = [r for r in rows if r["status"] == "scored"]
        selected = _disjoint(periods)
        alternatives = [
            _disjoint({start: rows for start, rows in periods.items() if start >= first})
            for first in sorted(periods)
            if selected and selected[0]["start"] < first <= selected[0]["end"]
        ]
        report[str(months)] = dict(
            scored=len(scored),
            pending=sum(r["status"] == "pending" for r in rows),
            gaps=sum(r["status"] == "gap" for r in rows),
            issuers=sorted({r["symbol"] for r in scored}),
            byIssuer={
                s: _average([r for r in scored if r["symbol"] == s])
                for s in sorted({r["symbol"] for r in scored})
            },
            allPairs=_average(scored) if scored else None,
            disjoint=selected,
            disjointMean=_period_mean(selected),
            laterStarts=[
                dict(start=alt[0]["start"], windows=len(alt), scores=_period_mean(alt))
                for alt in alternatives
                if alt
            ],
        )
    return report


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def _origins(today: date) -> list[tuple[str, datetime]]:
    log = _git("log", "--first-parent", "--format=%H %ct", "HEAD", "--", "data/analysis")
    months: dict[str, tuple[str, datetime]] = {}
    for line in log.splitlines():
        rev, epoch = line.split()
        stamp = datetime.fromtimestamp(int(epoch), timezone.utc)
        if stamp.date() < today.replace(day=1):
            last = calendar.monthrange(stamp.year, stamp.month)[1]
            cutoff = stamp.replace(day=last, hour=23, minute=59, second=59, microsecond=999999)
            months.setdefault(stamp.strftime("%Y-%m"), (rev, cutoff))
    return sorted(months.values(), key=lambda p: p[1])


def _archive(rev: str) -> tuple[Row, Row, Row]:
    def load(name: str) -> Row:
        value: Row = strict_json.loads(_git("show", f"{rev}:data/{name}.json"))
        return value

    symbols = _symbols(load("analysis/index"))
    configs = {s: load(f"analysis/{s}") for s in symbols}
    files = _git("ls-tree", "--name-only", f"{rev}:data/analysis").splitlines()
    histories = {s: load(f"analysis/{s}.history") for s in symbols if f"{s}.history.json" in files}
    histories = {s: h for s, h in histories.items() if "daily" in h}
    return configs, histories, load("historical_prices") if len(histories) < len(symbols) else {}


def replay(today: date) -> Row:
    """Reconstruct inputs solely from the origin tree, using later levels only at settlement."""
    levels = strict_json.loads(_git("show", "HEAD:data/historical_prices.json"))

    def adjusted(symbol: str, start: date, end: date) -> dict[date, float]:
        if symbol.endswith("X"):
            raise ValueError("Unverified adjusted basis")
        series = levels[symbol]
        return {d: series[str(d)] for d in (start, end)}

    def settle(symbol: str, row: Row) -> Row:
        return _result(symbol, row, adjusted)

    plans: list[Row] = []
    proxies: list[Row] = []
    for revision, stamp in _origins(today):
        inputs = _archive(revision)
        for output, short in ((plans, False), (proxies, True)):
            plan = _build(*inputs, stamp, revision, proxy=short)
            output.append(_evaluate(plan, today, settle))
    return dict(
        researchOnly=True,
        asOf=str(today),
        adjustedLevelsDigest=_hash(levels),
        reconstructed=dict(summary=_summary(plans), origins=plans),
        threeMonthProxy=dict(summary=_summary(proxies), origins=proxies),
    )


def run(
    folder: Path,
    state: Path,
    clock: Clock,
    provider: market.Provider = market.adjusted,
    *,
    price_only: bool = False,
    tail_months: int | None = None,
) -> Row:
    now = _utc(clock)
    path = state / "plans" / f"{now:%Y-%m}.json"
    excluded = {}
    if not path.exists():
        configs, histories, revision = _publication(folder)
        snapshot = _build(
            configs, histories, {}, now, revision, price_only=price_only, tail_months=tail_months
        )
        excluded = snapshot["excluded"]
        registered = _utc(clock)
        if registered.date() != now.date():
            raise ValueError("UTC day changed during registration")
        if snapshot["rows"]:
            _save(path, dict(**snapshot, registeredAt=registered.isoformat()))
    plans = []
    for file in sorted((state / "plans").glob("*.json")):
        record = _read(file)
        frozen = record["snapshot"]
        stamp = datetime.fromisoformat(frozen["registeredAt"])
        if (
            stamp > clock()
            or stamp.strftime("%Y-%m") != file.stem
            or frozen["version"] != _version(price_only, tail_months)
            or frozen["proxy"]
        ):
            raise ValueError("Invalid probability registration")
        plans.append(
            _evaluate(
                frozen,
                now.date(),
                partial(_frozen, record, state, clock=clock, provider=provider),
            )
        )
    report = dict(
        researchOnly=True,
        asOf=now.isoformat(),
        summary=_summary(plans),
        plans=plans,
        registered=path.exists(),
        excluded=excluded,
    )
    _save(state / "latest.json", report, replace=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="Replay completed archive months")
    args = parser.parse_args()
    if args.replay:
        report = replay(datetime.now(timezone.utc).date())
        _save(STATE / "replay.json", report, replace=True)
    else:
        folder = ROOT / "data/analysis"
        report = run(folder, STATE, lambda: datetime.now(timezone.utc))
        report["priceBenchmarks"] = run(
            folder,
            STATE.parent / model.PRICE_VERSION,
            lambda: datetime.now(timezone.utc),
            price_only=True,
        )
        report["volatilityTail"] = {
            str(months): run(
                folder,
                STATE.parent / model.TAIL_VERSION / str(months),
                lambda: datetime.now(timezone.utc),
                tail_months=months,
            )
            for months in model.TAIL_SCALES
        }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
