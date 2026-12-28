"""Score a balanced historical panel in the units available to each blinded worker."""

from __future__ import annotations

from collections import defaultdict
from statistics import mean, median

from scripts.analysis.annual_plan import require
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.valuation_consensus import Row


def _error(pred: float, actual: float) -> float:
    require(actual > 0, "Percentage errors require positive realized values")
    return (pred / actual - 1) * 100


def _measures(vector: list[float], masked: bool) -> Row:
    revenue, profit = vector[:2]
    result = dict(profit=profit, sales=revenue, low=vector[-2], high=vector[-1])
    if not masked:
        cfo, capex = vector[2:4]
        result.update(margin=100 * profit / revenue, cfo=cfo, capex=capex, fcf=cfo - capex)
    return result


def _controls(panel: Panel, key: str, h: int, masked: bool) -> Row:
    base = panel.statement(key)
    target = panel.statement(key, h)
    scale = int(base['revenue']) / 100
    unit = int(base['operating_income']) / 100 if masked else scale
    actual = _measures(
        [
            int(target['revenue']) / scale,
            int(target['operating_income']) / unit,
            int(target['cash_from_operations']) / scale,
            int(target['capex']) / scale,
            0,
            0,
        ],
        masked,
    )
    packet = panel.packet(key, masked)
    if masked:
        flat = 100
        sales = packet["revenue"]["annual_index"]
    else:
        flat = packet["annual"][-1]["operating_income"]
        sales = [r["revenue"] for r in packet["annual"]]
    trend = flat * (sales[-1] / sales[-4]) ** (h / 3)
    del actual["low"], actual["high"]
    return dict(
        actual=actual,
        flatError=_error(flat, actual["profit"]),
        trendError=_error(trend, actual["profit"]),
        unit=unit,
        start=int(base["operating_income"]),
        end=target["end"],
        filed=target["filed"],
        source=target['link'],
    )


def _case(panel: Panel, key: str, h: int, masked: bool, answers: list[Row]) -> Row:
    controls = _controls(panel, key, h, masked)
    actual = controls["actual"]
    votes = [_measures(a[f'y{h}'], masked) for a in answers]
    mid = {k: median(r[k] for r in votes) for k in votes[0]}
    errors = {
        k: mid[k] - actual[k] if k in ('margin', 'fcf') else _error(mid[k], actual[k])
        for k in actual
    }
    profit = actual['profit']
    clean = [v['profit'] for a, v in zip(answers, votes, strict=True) if not a['recognition']]
    return dict(
        case=key,
        horizon=h,
        masked=masked,
        **controls,
        estimate=mid,
        forecastGrowth=_error(mid["profit"] * controls["unit"], controls["start"]),
        realizedGrowth=_error(profit * controls["unit"], controls["start"]),
        errors=errors,
        cleanError=_error(median(clean), profit) if clean else None,
        recognized=len(votes) - len(clean),
        individual=[_error(v['profit'], profit) for v in votes],
        covered=sum(v['low'] <= profit <= v['high'] for v in votes),
    )


def cases(plan: Row, answers: Row) -> list[Row]:
    panel = Panel(plan.get("sample", "primary"))
    groups: dict[tuple[bool, str], list[Row]] = defaultdict(list)
    for k, a in plan["roster"].items():
        groups[a["masked"], a["case"]].append(answers[k])
    return [
        _case(panel, key, h, masked, groups[masked, key])
        for masked, key in sorted(groups)
        for h in (1, 2)
        if int(key.split("-")[1]) + h <= 2025
    ]


def _stats(errors: list[float]) -> Row:
    return dict(
        below=sum(x < 0 for x in errors),
        mean=mean(errors),
        median=median(errors),
        meanAbsolute=mean(map(abs, errors)),
        medianAbsolute=median(map(abs, errors)),
        withinFive=sum(abs(x) <= 5 for x in errors),
    )


def _summary(rows: list[Row]) -> Row:
    profits = [e for r in rows for e in r["individual"]]
    clean = [r["cleanError"] for r in rows if r["cleanError"] is not None]
    return dict(
        origins=len(rows),
        votes=len(profits),
        metrics={k: _stats([r["errors"][k] for r in rows]) for k in rows[0]["errors"]},
        individual=_stats(profits),
        unrecognized=_stats(clean) if clean else None,
        recognized=sum(r["recognized"] for r in rows),
        coverage=sum(r["covered"] for r in rows) / len(profits),
        flat=_stats([r['flatError'] for r in rows]),
        trend=_stats([r['trendError'] for r in rows]),
    )


def summarize(data: list[Row]) -> list[Row]:
    result = []
    for masked in (False, True):
        for h in (1, 2):
            rows = [r for r in data if r["masked"] == masked and r["horizon"] == h]
            groups = {
                "all": rows,
                "excluding NVDA": [r for r in rows if not r["case"].startswith("NVDA-")],
            }
            for r in rows:
                groups.setdefault(r['case'].split('-')[0], []).append(r)
                direction = "growth" if r["realizedGrowth"] > 0 else "flat or decline"
                groups.setdefault(direction, []).append(r)
            for group, subset in groups.items():
                result.append(dict(masked=masked, horizon=h, group=group, **_summary(subset)))
    return result


def paired(old: list[Row], new: list[Row]) -> Row:
    changes = []
    for a, b in zip(old, new, strict=True):
        require(
            all(a[k] == b[k] for k in ('case', 'horizon', 'masked', 'actual', 'unit', 'filed')),
            "Unmatched evidence",
        )
        left, right = (item['errors']['profit'] for item in (a, b))
        changes.append(
            dict(
                case=a['case'],
                masked=a['masked'],
                horizon=a['horizon'],
                before=left,
                after=right,
                change=right - left,
                absoluteChange=abs(right) - abs(left),
            )
        )
    return dict(before=summarize(old), after=summarize(new), pairs=changes)
