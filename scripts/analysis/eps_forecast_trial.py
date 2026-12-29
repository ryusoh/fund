"""Private two-year earnings trial. Inputs are December issuers and USD flows."""

from datetime import date
from statistics import mean, median

from scripts.analysis.valuation_consensus import Row, number


def _positive(value: float) -> float:
    if not number(value) or value <= 0:
        raise ValueError("positive base or estimate required")
    return value


def _margin(row: Row) -> float:
    return 100 * float(row["op"]) / _positive(row["sales"])


def _estimate(row: Row, base: float, cut: date) -> tuple[float, float | None]:
    vintage = date.fromisoformat(row["vintage"])
    if not 0 < (cut - vintage).days <= 30 or _positive(row["n"]) < 2:
        raise ValueError("stale, future or thin estimate")
    level = _positive(row["mean"])
    index = 100 * level / _positive(base)
    if row["prev"] is None:
        return index, None
    if not 75 <= (vintage - date.fromisoformat(row["prevdate"])).days <= 105:
        raise ValueError("invalid revision window")
    revision = level / _positive(row["prev"]) - 1
    return index, index * (1 + 0.5 * min(0.25, max(-0.25, revision)))


def _mechanical(case: Row, horizon: int) -> Row:
    previous, base = case["annual"][-2:]
    old, new = case["q"]
    growth = (
        mean([base["sales"] / _positive(previous["sales"]), new["sales"] / _positive(old["sales"])])
        - 1
    )
    sales = 100 * (1 + growth) * (1 + growth / 2 if horizon == 2 else 1)
    margin = _margin(base) + (_margin(new) - _margin(old)) / 2
    # Assume a constant conversion from operating income for each independent index.
    eps = sales * margin / _positive(_margin(base))
    return dict(sales=sales, margin=margin, gaap=eps, eps=eps)


def _validate(case: Row, horizon: int) -> None:
    cut = date.fromisoformat(case["cut"])
    if horizon not in (1, 2) or cut.year != case["y"]:
        raise ValueError("invalid year")
    base = case["annual"][-1]
    expected = [(cut.year - i, "FY") for i in (3, 2, 1)] + [(cut.year - i, "Q1") for i in (1, 0)]
    guidance = case["guidance"]
    facts = case["annual"] + case["q"]
    if [(r["year"], r["part"]) for r in facts] != expected:
        raise ValueError("incorrect operating periods")
    if any(date.fromisoformat(r["filed"]) >= cut for r in facts):
        raise ValueError("late filing")
    if guidance and date.fromisoformat(guidance["meta"]["date"]) >= cut:
        raise ValueError("late guidance")
    street = case["street"][horizon - 1]
    first = case["street"][0]
    if first["target"] != f"{cut.year}-12-31" or street["target"] != f"{cut.year+horizon-1}-12-31":
        raise ValueError("wrong fiscal target")
    anchor = first["eps"]
    _estimate(anchor, anchor["prior"], cut)
    if anchor.get("period") != "Current Year" or anchor["vintage"] <= base["filed"]:
        raise ValueError("invalid prior fiscal EPS")
    if street["eps"]["vintage"] != street["sales"]["vintage"]:
        raise ValueError("asynchronous estimates")
    period = "Current Year" if horizon == 1 else "Next Year"
    if any(street[field].get("period") != period for field in ("eps", "sales")):
        raise ValueError("wrong estimate period")


def benchmarks(case: Row, horizon: int) -> dict[str, Row]:
    """Issue B through E using pre-cutoff facts. Guidance sales are USD millions."""
    _validate(case, horizon)
    street = case["street"][horizon - 1]
    cut = date.fromisoformat(case["cut"])
    anchor = case["street"][0]["eps"]
    base = case["annual"][-1]
    guidance = case["guidance"]
    result: dict[str, Row] = {"B": {}, "C": {}, "D": {}, "E": _mechanical(case, horizon)}
    for key, denom in (("sales", base["sales"]), ("eps", anchor["prior"])):
        raw, tilted = _estimate(street[key], denom, cut)
        result["B"][key] = raw
        if tilted is not None:
            result["D"][key] = tilted
    for key, denom in (("sales", base["sales"] / 1e6), ("gaap", base["eps"])):
        if horizon == 1 and key in guidance:
            lo, hi = guidance[key]
            if not number(lo) or not number(hi) or lo > hi:
                raise ValueError("invalid guidance")
            result["C"][key] = 100 * mean([lo, hi]) / _positive(denom)
    return result


def analyst(values: list[float]) -> Row:
    """Decode one anonymous submission for A or F, preserving its raw interval."""
    sales, margin, gaap, low, eps, high = values
    if not all(map(number, values)) or not low <= eps <= high:
        raise ValueError("invalid analyst forecast")
    return dict(sales=sales, margin=margin, gaap=gaap, eps=eps, low=low, high=high)


def paired(rows: list[Row], metric: str, horizon: int, arm: str, reference: str) -> Row:
    """Each row has one issuer, horizon, forecasts by arm and like-basis actuals."""
    errors, controls, coverage = [], [], []
    seen = set()
    for row in rows:
        if row["horizon"] != horizon:
            continue
        if row["symbol"] in seen:
            raise ValueError("duplicate issuer within horizon")
        seen.add(row["symbol"])
        actual = row["actual"].get(metric)
        estimate = row["forecasts"].get(arm, {})
        baseline = row["forecasts"].get(reference, {})
        if actual is None or metric not in estimate or metric not in baseline:
            continue
        if not all(map(number, [actual, estimate[metric], baseline[metric]])):
            raise ValueError("invalid observation")
        errors.append(estimate[metric] - actual)
        controls.append(baseline[metric] - actual)
        if metric == "eps" and "low" in estimate:
            coverage.append(estimate["low"] <= actual <= estimate["high"])
    if not errors:
        return {"n": 0}
    changes = [abs(e) - abs(r) for e, r in zip(errors, controls, strict=True)]
    return dict(
        n=len(errors),
        mae=mean(map(abs, errors)),
        bias=mean(errors),
        median_ae=median(map(abs, errors)),
        baseline_mae=mean(map(abs, controls)),
        delta=mean(changes),
        wins=sum(c < 0 for c in changes),
        ties=changes.count(0),
        low_misses=sum(e < 0 for e in errors),
        high_misses=sum(e > 0 for e in errors),
        covered=sum(coverage),
        intervals=len(coverage),
    )
