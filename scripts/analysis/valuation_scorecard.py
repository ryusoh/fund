"""Append-only private forecasts with paired, horizon-specific forecast errors."""

import json
from datetime import date
from pathlib import Path
from statistics import mean

from scripts.analysis.valuation_consensus import Row, number


def freeze(path: Path, record: Row) -> None:
    payload = json.dumps(record, sort_keys=True, allow_nan=False, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as output:
        output.write(payload + "\n")


def parent_cash(record: Row) -> bool:
    """Filing cash controls are consolidated, unlike ownership-adjusted plans."""
    return bool(record.get("underwriting", {}).get("plan", {}).get("cashBasis") == "parent")


def settle(forecast: Row, statement: Row, observed: date) -> list[Row]:
    """Use first annual filings on the original share basis, scaling errors by sales."""
    end = statement["end"]
    if end not in forecast["ends"]:
        return []
    if not forecast["observed"] < end < statement["filed"] <= observed.isoformat():
        return []
    horizon = forecast["ends"].index(end) + 1
    sales = statement["revenue"]
    if not number(sales) or sales <= 0:
        raise ValueError("invalid realized revenue")
    metrics = {"revenue": sales}
    if not parent_cash(forecast) and number(statement.get("cashMargin")):
        metrics["fcf"] = sales * statement["cashMargin"]
    result = []
    for metric, actual in metrics.items():
        errors = {}
        for model, path in forecast["paths"].items():
            value = path[horizon - 1].get(metric)
            if number(value):
                errors[model] = (value - actual) / sales
        result.append(
            dict(
                symbol=forecast["symbol"],
                end=end,
                horizon=horizon,
                metric=metric,
                errors=errors,
                actual=actual,
                filed=statement["filed"],
                accession=statement["accession"],
                observed=observed.isoformat(),
            )
        )
    return result


def weights(scores: list[Row], today: date, horizon: int, metric: str, control: str) -> Row:
    """Fit a convex minimum squared-error blend shrunk toward equal weighting."""
    pairs: dict[tuple[str, str], tuple[float, float]] = {}
    for row in scores:
        if (
            row["observed"] >= today.isoformat()
            or row["horizon"] != horizon
            or row["metric"] != metric
        ):
            continue
        errors = row["errors"]
        if control in errors and "agent" in errors:
            pairs.setdefault((row["symbol"], row["end"]), (errors["agent"], errors[control]))
    n = len(pairs)
    issuers = len({sym for sym, _ in pairs})
    report: Row = dict(pairs=n, issuers=issuers, agentWeight=None, control=control)
    if not pairs:
        return report
    report.update(
        agentMAE=mean(abs(a) for a, b in pairs.values()),
        controlMAE=mean(abs(b) for a, b in pairs.values()),
    )
    denominator = sum((a - b) ** 2 for a, b in pairs.values())
    if n >= 10 and issuers >= 3 and denominator > 0:
        fitted = sum(b * (b - a) for a, b in pairs.values()) / denominator
        report["agentWeight"] = (n * max(0, min(fitted, 1)) + 5) / (n + 10)
    return report


def score_archive(root: Path, issuers: Row, today: date) -> Row:
    """Freeze each newly observed first filing once, retaining prior scores."""
    for path in sorted(root.glob("*/*/forecast.json")):
        forecast = json.loads(path.read_text())
        for statement in issuers.get(forecast["symbol"], {}).get("statements", []):
            output = path.parent / f"score-{date.fromisoformat(statement['end'])}.json"
            if output.exists():
                continue
            scores = settle(forecast, statement, today)
            if scores:
                freeze(output, dict(forecast=forecast["observed"], scores=scores))
    results = [json.loads(p.read_text()) for p in root.glob("*/*/score-*.json")]
    history = [
        row for record in sorted(results, key=lambda x: x["forecast"]) for row in record["scores"]
    ]
    return {
        f"{m}.{i}.{k}": weights(history, today, i, m, k)
        for m in ("revenue", "fcf")
        for i in range(1, 6)
        for k in ("history", "consensus")
    }


def apply_weights(paths: Row, fit: Row) -> Row:
    """Register prospective blends only where the paired fit is identified."""
    result = {}
    for control in ("history", "consensus"):
        if control not in paths:
            continue
        blended: list[Row] = []
        for i, (base, agent) in enumerate(zip(paths[control], paths["agent"], strict=True), 1):
            row = {}
            for metric in ("fcf", "revenue"):
                weight = fit.get(f"{metric}.{i}.{control}", {}).get("agentWeight")
                if weight is not None and metric in base:
                    row[metric] = weight * agent[metric] + (1 - weight) * base[metric]
            blended.append(row)
        if any(blended):
            result[f"blend_{control}"] = blended
    return result


def registration_blends(record: Row) -> Row:
    """Keep only comparable controls for registration and independent replay."""
    fit = record.get("calibration", {})
    if parent_cash(record):
        fit = {k: v for k, v in fit.items() if k.startswith("revenue.")}
    return apply_weights(record["paths"], fit)
