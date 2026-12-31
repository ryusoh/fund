"""Paired quarterly shocks for a private comparison on unchanged scenario payoffs."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np

from scripts.analysis import valuation_outcomes as market
from scripts.analysis.daily_bars import completed_closes
from scripts.analysis.kelly_math import _resolve_balance_adjustments, is_finite_number
from scripts.analysis.parameter_proposals import _macro_family
from scripts.analysis.scenario_math import is_retired_scenario
from scripts.analysis.valuation_distribution import _crps
from scripts.analysis.valuation_replay import _hash, _scenario_inputs
from scripts.utils.market_sessions import session_on_or_before

Row = dict[str, Any]
CASES = ("bear", "base", "bull")
FIXED = [0.25, 0.55, 0.20]
QUARTERS = 8
PATHS = 10_000
SEED = 20261231
PRIOR = 4
VERSION = "paired-quarters-v1"
PRICE_VERSION = "fixed-price-v1"
PRICE_RATES = {"price065": 0.065, "price12": 0.12}
TAIL_VERSION = "volatility-tail-v1"
TAIL_AS_OF = date(2026, 11, 30)
# Frozen positive-outcome fits by horizon and ascending quarterly volatility third.
TAIL_SCALES = {
    60: (2.948137342886811, 1.7629998419613808, 1.0850681835885745),
    72: (2.9068174227601133, 1.5831027695056823, 1.0),
    84: (2.848694317979538, 1.5401842329953415, 1.0),
}


def dates(day: date) -> list[date]:
    """Nine aligned completed month ends, including no part of the origin month."""
    first = day.replace(day=1)
    return [
        session_on_or_before(market.anniversary(first, -3 * i) - timedelta(days=1))
        for i in reversed(range(QUARTERS + 1))
    ]


def _reported(history: Row, ends: list[date]) -> list[float]:
    if history.get("epsPointInTimeCertified") is not True:
        return []
    points: dict[date, float] = {}
    for item in history["eps"]:
        day = date.fromisoformat(item["d"])
        if day in points or not is_finite_number(item["v"]):
            raise ValueError("Ambiguous earnings history")
        points[day] = item["v"]
    result = []
    for end in ends:
        last = max((d for d in points if d < end), default=None)
        if last is None or (end - last).days > 150 or points[last] <= 0:
            return []
        result.append(points[last])
    return result


def _series(symbol: str, history: Row | None, archive: Row, now: datetime, reported: bool) -> Row:
    ends = dates(now.date())
    eps: list[float] = []
    if history is None:
        if symbol.endswith("X"):
            raise ValueError("Unverified adjusted basis")
        # Before daily bars were published, only the archived total-return series existed.
        prices = [archive.get(str(d)) for d in ends]
        source = "archived adjusted"
    else:
        if (
            history["symbol"] != symbol
            or datetime.fromisoformat(history["asOf"]) > now
            or history.get("priceBasis") != "rawClose"
            or history.get("priceBasisVerified") is not True
        ):
            raise ValueError("Unverified or future history")
        closes = completed_closes(history, symbol, now.date() - timedelta(days=1))
        prices = [closes.get(d) for d in ends]
        if reported and symbol != "VT":
            eps = _reported(history, ends)
        source = "paired EPS and P/E" if eps else "price only"
    if not all(is_finite_number(x) and x > 0 for x in prices):
        raise ValueError("Missing quarter endpoint")
    changes = np.diff(np.log(np.asarray(prices, dtype=float)))
    if np.std(changes) < 1e-8:
        raise ValueError("Flat price history")
    # Direct returns carry the entire shock when P/E is undefined.
    persistent = np.diff(np.log(eps)) if eps else changes
    return dict(source=source, moves=changes, earnings=persistent, revaluation=changes - persistent)


def _cash_share(cfg: Row, case: Row, base: float, years: float) -> float:
    prefs, quote = cfg["model"]["preferences"], cfg["market"]
    adjustments = _resolve_balance_adjustments(prefs, quote, years)
    if adjustments is None:
        raise ValueError("Invalid balance adjustment")
    cash = case["valuation"].get("exitCashPerShare", adjustments[1])
    gross = 1 + min(0.25, max(0, (quote.get("dividendYield") or 0) / 100))
    share = cash / quote["price"] * (gross / (1 + base)) ** years
    if not 0 <= share < 1:
        raise ValueError("Unsupported terminal cash")
    return float(share)


def prepare(symbol: str, cfg: Row, history: Row | None, archive: Row, now: datetime) -> Row:
    active = [s for s in cfg["scenarios"] if not is_retired_scenario(s)]
    if not active:
        raise ValueError("Retired scenarios")
    if cfg.get("refresh", {}).get("eventHold"):
        raise ValueError("Event hold")
    if cfg["symbol"] != symbol or datetime.fromisoformat(cfg["meta"]["asOf"]) > now:
        raise ValueError("Wrong symbol or future config")
    stamp, months, _, pairs = _scenario_inputs(cfg, now)
    cases = {s["id"]: s for s in active}
    if len(active) != 3 or cases.keys() != set(CASES) or months % 3:
        raise ValueError("Require three active cases and whole quarters")
    returns = {s["id"]: x for s, (_, x) in zip(active, pairs, strict=True)}
    states = [returns[k] for k in CASES]
    if not -1 < states[0] < states[1] < states[2]:
        raise ValueError("Unordered scenario returns")
    prefs = cfg["model"]["preferences"]
    benchmark, target = prefs["benchmark"]["value"], prefs["targetCagr"]
    if not all(is_finite_number(x) and x > -1 for x in (benchmark, target)):
        raise ValueError("Invalid return thresholds")
    reported = prefs.get("overrides", {}).get("epsBasis", "reported") == "reported"
    return dict(
        symbol=symbol,
        configDigest=_hash(cfg),
        quoteAt=stamp.isoformat(),
        family=_macro_family(cases["base"].get("macroState")),
        months=months,
        benchmark=benchmark,
        target=target,
        states=states,
        agent=[cases[k]["prob"] for k in CASES],
        cashShare=_cash_share(cfg, cases["base"], states[1], months / 12),
        dividend=min(0.25, max(0, (cfg["market"].get("dividendYield") or 0) / 100)),
        **_series(symbol, history, archive, now, reported),
    )


def _pool(symbol: str, panel: Row) -> list[str]:
    if symbol == "VT":
        return []
    row = panel[symbol]
    peers = sorted(
        s for s, p in panel.items() if s not in (symbol, "VT") and p["source"] == row["source"]
    )
    family = row["family"]
    return [s for s in peers if family and panel[s]["family"] == family] or peers


def _shocks(panel: Row, names: list[str], quarters: np.ndarray) -> tuple[np.ndarray, float]:
    """Empirical Bayes posterior predictive with four prior quarters of peer mass."""
    rng = np.random.default_rng(int(_hash({"symbol": names[0], "seed": SEED})[:16], 16))
    weight = QUARTERS / (QUARTERS + PRIOR) if len(names) > 1 else 1.0
    donors = np.zeros_like(quarters)
    if len(names) > 1:
        donors = np.where(
            rng.random(quarters.shape) < weight, 0, rng.integers(1, len(names), quarters.shape)
        )
    risks = np.array([np.std(panel[name]["moves"]) for name in names])

    def centered(key: str) -> np.ndarray:
        group = np.array([panel[name][key] for name in names])
        return np.asarray((group - group.mean(axis=1, keepdims=True)) * (risks[0] / risks[:, None]))

    # Pair each earnings surprise with the same issuer and quarter's rerating.
    age = np.arange(quarters.shape[1] - 1, -1, -1)
    growth, rerating = centered("earnings"), centered("revaluation")
    decay = 2.0 ** (-age / 4)
    shocks = growth[donors, quarters] + rerating[donors, quarters] * decay
    # Normalize analytically. A few sampled extremes must not shift the whole distribution.
    probabilities = np.full(len(names), (1 - weight) / max(1, len(names) - 1))
    probabilities[0] = weight
    means = [probabilities @ np.exp(growth + rerating * d).mean(axis=1) for d in decay]
    return np.exp(shocks.sum(axis=1) - np.log(means).sum()), weight


def _mass(samples: np.ndarray, boundaries: list[float]) -> list[float]:
    low, high = boundaries
    bear, bull = int((samples < low).sum()), int((samples > high).sum())
    return [bear / len(samples), (len(samples) - bear - bull) / len(samples), bull / len(samples)]


def forecast(symbol: str, panel: Row, *, proxy: bool = False) -> Row:
    row = panel[symbol]
    months = 3 if proxy else row["months"]
    years = months / 12
    # Each simulated path shares the same sequence of observed economic quarters.
    quarters = np.random.default_rng(SEED).integers(QUARTERS, size=(months // 3, PATHS)).T
    peers = _pool(symbol, panel)
    factors, own = _shocks(panel, [symbol, *peers], quarters)
    states = row["states"]
    edges = [math.sqrt((1 + a) * (1 + b)) - 1 for a, b in zip(states, states[1:], strict=False)]
    cash = 0.0 if proxy else row["cashShare"]
    # Preserve the base wealth anchor and leave the dated cash component unshocked.
    wealth = (1 + states[1]) ** years * (cash + (1 - cash) * factors)
    samples = np.sort(wealth ** (1 / years) - 1)
    empirical = np.exp(row["moves"][quarters].sum(axis=1) / years)
    if row["source"] != "archived adjusted":
        empirical *= 1 + row["dividend"]
    weights = dict(
        agent=row["agent"],
        fixed=FIXED,
        empirical=_mass(empirical - 1, edges),
        shadow=_mass(samples, edges),
    )
    return dict(
        **{
            k: row[k]
            for k in (
                "configDigest",
                "quoteAt",
                "family",
                "source",
                "states",
                "months",
                "benchmark",
                "target",
            )
        },
        boundaries=edges,
        peers=peers,
        ownWeight=own,
        probabilities=weights,
        returns=samples.tolist(),
        distribution=dict(
            q10=float(samples[PATHS // 10]),
            median=float(samples[PATHS // 2]),
            q90=float(samples[9 * PATHS // 10]),
            pLoss=float(np.mean(samples < 0)),
            pHalfCapitalLoss=float(np.mean(wealth <= 0.5)),
            pBeatBenchmark=float(np.mean(samples > row["benchmark"])),
            pBeatTarget=float(np.mean(samples > row["target"])),
            lossDepth=float(-samples[samples < 0].mean()) if samples[0] < 0 else None,
            expectedWealth=(1 + states[1]) ** years,
            sampleMeanWealth=float(wealth.mean()),
        ),
    )


def _stretch(gross: np.ndarray, years: float, scale: float) -> np.ndarray:
    """Widen the lower quartile and restore its terminal wealth above Q75."""
    n = gross.size
    q10, q25 = gross[n // 10], gross[n // 4]
    result = gross.copy()
    low = gross[: n // 4]
    result[: n // 4] = low * (np.maximum(low, q10) / q25) ** (scale - 1)
    removed = (low**years - result[: n // 4] ** years).sum()
    if removed > 0:
        high = gross[3 * n // 4 :] ** years
        excess = high - high[0]
        if excess.sum() <= 0:
            raise ValueError("No upside dispersion for tail adjustment")
        result[3 * n // 4 :] = (high + excess * (removed / excess.sum())) ** (1 / years)
    return result


def _price_case(gross: np.ndarray, rate: float, months: int) -> Row:
    n = gross.size
    return dict(
        annualRate=rate,
        expectedWealth=(1 + rate) ** (months / 12),
        q10=float(gross[n // 10] - 1),
        median=float(gross[n // 2] - 1),
        q90=float(gross[9 * n // 10] - 1),
        pLoss=float(np.mean(gross < 1)),
    )


def _add_tail(result: Row, symbol: str, panel: Row, unit: np.ndarray) -> None:
    months = result["months"]
    # Average rank for ties. Every eligible name participates before any outcomes arrive.
    risks = {s: float(np.std(row["moves"])) for s, row in panel.items()}
    sd = risks[symbol]
    rank = sum(v < sd for v in risks.values()) + (1 + sum(v == sd for v in risks.values())) / 2
    group = math.ceil(3 * rank / len(risks))
    scale = TAIL_SCALES[months][group - 1]
    rate = result["benchmarks"]["price12"]["annualRate"]
    gross = _stretch(unit * (1 + rate), months / 12, scale)
    result["benchmarks"]["volTail"] = _price_case(gross, rate, months)
    result["tailGross"] = gross.tolist()
    result["calibration"] = dict(
        asOf=str(TAIL_AS_OF),
        quarterlyVolatility=sd,
        rank=rank,
        population=len(risks),
        tercile=group,
        scale=scale,
        configuredMonths=panel[symbol]["months"],
    )
    for key, case in result["benchmarks"].items():
        draws = gross if key == "volTail" else unit * (1 + case["annualRate"])
        case["pSevere"] = float(np.mean(draws <= 0.2 ** (12 / months)))


def price_forecast(symbol: str, panel: Row, *, tail_months: int | None = None) -> Row:
    """Use the same sampled price shocks for all arms at the requested horizon."""
    row = panel[symbol]
    months = row["months"] if tail_months is None else tail_months
    peers = sorted(k for k in panel if k not in (symbol, "VT")) if symbol != "VT" else []
    names = [symbol, *peers]
    prices = {}
    for name in names:
        moves = panel[name]["moves"]
        prices[name] = dict(moves=moves, earnings=moves, revaluation=np.zeros_like(moves))
    quarters = np.random.default_rng(SEED).integers(QUARTERS, size=(months // 3, PATHS)).T
    factors, own = _shocks(prices, names, quarters)
    unit = np.sort(factors ** (12 / months))
    result = dict(
        months=months,
        configDigest=row["configDigest"],
        quoteAt=row["quoteAt"],
        peers=peers,
        ownWeight=own,
        priceFactors=unit.tolist(),
        meanWealthRatio=float(factors.mean()),
        benchmarks={
            key: _price_case(unit * (1 + rate), rate, months) for key, rate in PRICE_RATES.items()
        },
    )
    if tail_months is not None:
        _add_tail(result, symbol, panel, unit)
    return result


def _continuous(xs: np.ndarray, p_loss: float, realized: float) -> Row:
    """Empirical CRPS in linear time for sorted samples."""
    spread = np.sum((2 * np.arange(xs.size) + 1 - xs.size) * xs) / xs.size**2
    return dict(
        crps=float(np.mean(abs(xs - realized)) - spread),
        lossBrier=(p_loss - (realized < 0)) ** 2,
    )


def price_score(row: Row, realized: float) -> Row:
    """Use the frozen rates and common annualized factors for both scores."""
    unit = np.asarray(row["priceFactors"])
    scores = {}
    for key, case in row["benchmarks"].items():
        xs = (
            np.asarray(row["tailGross"]) if key == "volTail" else unit * (1 + case["annualRate"])
        ) - 1
        lo, hi = case["q10"], case["q90"]
        scores[key] = dict(
            **_continuous(xs, case["pLoss"], realized),
            pLoss=case["pLoss"],
            loss=int(realized < 0),
            coverage=int(lo <= realized <= hi),
            intervalScore=hi - lo + 10 * max(0, lo - realized, realized - hi),
        )
        if "tailGross" in row:
            severe = int(1 + realized <= 0.2 ** (12 / row["months"]))
            scores[key].update(
                breach=int(realized < lo),
                pin10=0.9 * max(0, lo - realized) + 0.1 * max(0, realized - lo),
                pSevere=case["pSevere"],
                severe=severe,
                severeBrier=(case["pSevere"] - severe) ** 2,
            )
    return dict(realized=realized, scores=scores)


def score(row: Row, realized: float) -> Row:
    """Compare mass alone on identical supports, and the full simulated CDF separately."""
    lo, hi = row["boundaries"]
    actual = 0 if realized < lo else 2 if realized > hi else 1
    results = {}
    for name, weights in row["probabilities"].items():
        loss = sum(p for p, x in zip(weights, row["states"], strict=True) if x < 0)
        results[name] = dict(
            brier=sum((p - (i == actual)) ** 2 for i, p in enumerate(weights)),
            crps=_crps(row["states"], weights, realized),
            lossBrier=(loss - (realized < 0)) ** 2,
        )
    xs = np.asarray(row["returns"])
    return dict(
        outcome=CASES[actual],
        realized=realized,
        scores=results,
        continuous=_continuous(xs, row["distribution"]["pLoss"], realized),
    )
