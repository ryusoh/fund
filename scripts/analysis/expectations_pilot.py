"""Private expectations research. Formation consumes a single vintage, never returns."""

from collections import defaultdict
from datetime import date
from math import ceil, exp, isfinite, log, sqrt
from statistics import mean, median, stdev
from typing import Any

Row = dict[str, Any]
Weights = dict[str, float]
CORE = ("implied", "acceleration", "regime")
ALL = (*CORE, "variant", "revision")
BASIS = "USD-GAAP-diluted"


def number(value: Any) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("invalid input")
    return float(value)


def positive(value: Any) -> float:
    if number(value) <= 0:
        raise ValueError("positive input required")
    return float(value)


def _annual_estimate(row: Row, as_of: date) -> dict[str, float]:
    """Only compare estimates for the same fiscal target and share basis."""
    estimate = row.get("estimate")
    if not estimate or estimate.get("basis") != BASIS or not estimate.get("source"):
        return {}
    target = date.fromisoformat(estimate["target"])
    now = date.fromisoformat(estimate["published"])
    if not 0 < (as_of - now).days <= 30 or not 320 <= (target - as_of).days <= 410:
        return {}
    if not estimate.get("shareBasis") or estimate["shareBasis"] != row.get("shareBasis"):
        return {}
    consensus = positive(estimate["eps"])
    result: dict[str, float] = {}
    internal = row.get("fiscalForecast")
    if (
        internal
        and internal.get("source")
        and date.fromisoformat(internal["published"]) < as_of
        and all(internal.get(k) == estimate[k] for k in ("basis", "target", "shareBasis"))
    ):
        result["variant"] = number(internal["eps"]) / consensus - 1
    past = row.get("previous")
    if (
        past
        and past.get("source")
        and all(past.get(k) == estimate[k] for k in ("basis", "target", "shareBasis"))
    ):
        gap = (now - date.fromisoformat(past["published"])).days
        if 75 <= gap <= 105:
            result["revision"] = consensus / positive(past["eps"]) - 1
    return result


def _fundamentals(row: Row, day: date) -> Row:
    current, prior, older = row["reports"]
    end = date.fromisoformat(current["end"])
    if not 0 < (day - end).days <= 160:
        raise ValueError("stale financials")
    for lag, r in enumerate((current, prior, older)):
        period = date.fromisoformat(r["end"])
        if not (
            period < date.fromisoformat(r["filed"]) < day
            and r["accession"]
            and r["annual"]
            and abs((end - period).days - 365 * lag) <= 45
        ):
            raise ValueError("invalid filing vintage")
    sales, previous, initial = (positive(r["sales"]) for r in (current, prior, older))
    growth = sales / previous - 1
    last = previous / initial - 1
    margin = number(current["op"]) / sales
    baseline = number(prior["op"]) / previous
    change = margin - baseline
    projected = max(-0.4, min(0.6, (growth + last) / 2 + 0.5 * change / max(0.1, abs(baseline))))
    earnings = positive(current["eps"])
    pe = positive(row["price"]) / earnings
    ref = positive(row["reference"])
    if not 0 <= (day - date.fromisoformat(row["refDate"])).days <= 7:
        raise ValueError("stale reference")
    implied = 1.12 * (pe / ref) ** 0.2 - 1
    return dict(
        symbol=row["symbol"],
        group=row["group"],
        pe=pe,
        eps=earnings,
        salesChange=growth - last,
        marginChange=change,
        momentum=number(row["momentum"]),
        forecast=earnings * (1 + projected),
        required=implied,
        implied=projected - implied,
        reference=ref / pe - 1,
        referencePE=ref,
        **_annual_estimate(row, day),
    )


def ranks(rows: list[Row], key: str) -> Weights:
    """Percentiles with average ranks for ties."""
    groups: dict[float, list[str]] = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r["symbol"])
    out: Weights = {}
    for v in sorted(groups):
        tied = groups[v]
        percentile = (len(out) + len(tied) / 2) / len(rows)
        out.update(dict.fromkeys(tied, percentile))
    return out


def _combine(rows: list[Row], keys: tuple[str, ...], name: str) -> None:
    parts = [ranks(rows, k) for k in keys]
    for r in rows:
        r[name] = mean(x[r["symbol"]] for x in parts)


def form(rows: list[Row], market: Row) -> list[Row]:
    """Rank one investable universe at a common market close."""
    day = date.fromisoformat(market["signal"])
    if any(r["close"] != market["signal"] for r in rows) or len({r["symbol"] for r in rows}) != len(
        rows
    ):
        raise ValueError("duplicate or misaligned observations")
    rates, credit = number(market["rateDelta"]), number(market["credit"])
    regime = ((rates < 0) - (rates > 0) + (credit > 0) - (credit < 0)) / 2
    groups: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        groups[row["group"]].append(_fundamentals(row, day))
    eligible = []
    for group in groups.values():
        if len(group) < 3:
            continue
        for r in group:
            peer = median(x["pe"] for x in group if x is not r)
            duration = max(-1.0, min(1.0, log(r["pe"] / peer)))
            multiple = r["referencePE"] * exp(0.2 * regime * duration)
            r.update(sector=peer / r["pe"] - 1, regime=multiple / r["pe"] - 1, regimePE=multiple)
            eligible.append(r)
    _combine(eligible, ("salesChange", "marginChange"), "acceleration")
    _combine(eligible, CORE, "combined")
    complete = [r for r in eligible if all(k in r for k in ALL)]
    if len(complete) >= 5:
        _combine(complete, ALL, "full")
    return eligible


def select(rows: list[Row], signal: str, fraction: float = 0.2) -> list[str]:
    if not 0 < number(fraction) <= 1 or any(signal not in r for r in rows):
        raise ValueError("incomplete comparison or invalid fraction")
    ordered = sorted(rows, key=lambda r: (-r[signal], r["symbol"]))
    return [r["symbol"] for r in ordered[: ceil(len(ordered) * fraction)]]


def _drift(basket: Weights, relatives: Weights) -> tuple[Weights, float]:
    marked = {s: w * number(relatives.get(s)) for s, w in basket.items()}
    if any(value < 0 for value in marked.values()):
        raise ValueError("negative total-return relative")
    gross = sum(marked.values())
    return {s: v / gross for s, v in marked.items() if v > 0}, gross


def simulate(
    picks: list[list[str]],
    returns: list[Weights],
    bills: list[float],
    horizon: int,
    bps: float = 10,
) -> Row:
    """Roll overlapping baskets, net trades before applying costs, liquidate at the end."""
    if (
        horizon < 1
        or not 0 <= number(bps) < 10000
        or len(returns) != len(bills)
        or len(returns) != len(picks) + horizon - 1
        or len(returns) < 2
        or not picks
    ):
        raise ValueError("invalid simulation window or fee")
    cohorts: list[Weights] = []
    held: Weights = {}
    turnover = 0.0
    path = []
    drawdown = 0.0
    nav = peak = 1.0
    for i, relatives in enumerate(returns):
        if i >= horizon:
            cohorts.pop(0)
        if i < len(picks):
            names = picks[i]
            if not names or len(set(names)) != len(names):
                raise ValueError("invalid basket")
            cohorts.append(dict.fromkeys(names, 1 / len(names)))
        # Depleted cohorts retain their expiry slot but receive no new capital.
        active = sum(bool(basket) for basket in cohorts)
        target: Weights = defaultdict(float)
        for basket in cohorts:
            for s, w in basket.items():
                target[s] += w / active
        traded = sum(abs(target.get(s, 0) - held.get(s, 0)) for s in target.keys() | held.keys())
        if not target:
            # The surviving cohort has reached expiry. Liquidate to cash.
            turnover += traded / 2
            path.extend([-traded * bps / 10000] + [0.0] * (len(returns) - i - 1))
            nav *= 1 + path[i]
            drawdown = min(drawdown, nav / peak - 1)
            break
        held, gross = _drift(target, relatives)
        if gross == 0:
            turnover += traded / 2
            nav, drawdown = 0.0, -1.0
            path.extend([-1.0] + [0.0] * (len(returns) - i - 1))
            break
        cohorts = [_drift(c, relatives)[0] for c in cohorts]
        exit_trade = int(i == len(returns) - 1)
        turnover += (traded + exit_trade) / 2
        net = gross * (1 - traded * bps / 10000) * (1 - exit_trade * bps / 10000)
        if net <= 0:
            raise ValueError("fee exhausts portfolio")
        path.append(net - 1)
        nav *= net
        peak = max(peak, nav)
        drawdown = min(drawdown, nav / peak - 1)
    excess = [r - number(b) for r, b in zip(path, bills, strict=True)]
    vol = stdev(excess)
    return dict(
        cagr=nav ** (12 / len(path)) - 1,
        turnover=turnover * 12 / len(path),
        drawdown=drawdown,
        sharpe=mean(excess) * sqrt(12) / vol if vol else None,
        path=path,
    )


def rank_ic(rows: list[Row], key: str, outcome: str) -> float | None:
    """Cross-sectional Spearman correlation. Tied portfolios have no IC."""
    a, b = ranks(rows, key), ranks(rows, outcome)
    numerator = sum((a[s] - 0.5) * (b[s] - 0.5) for s in a)
    denominator = sqrt(
        sum((v - 0.5) ** 2 for v in a.values()) * sum((v - 0.5) ** 2 for v in b.values())
    )
    return numerator / denominator if denominator else None
