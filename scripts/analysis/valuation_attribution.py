"""Reconcile annual per-share forecast misses and test persistent driver bias."""

from __future__ import annotations

import hashlib
import math
import statistics
from pathlib import Path
from typing import Any

Row = dict[str, Any]
TAX_INCLUSIVE_REVENUE = "RevenueFromContractWithCustomerIncludingAssessedTax"
MODEL = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
FIELDS = {"eps": "epsProxy", "cash": "ownerCashPerShare"}


def includes_tax(row: Row) -> bool:
    return bool(row.get("concepts", {}).get("revenue") == TAX_INCLUSIVE_REVENUE)


def _average(b: tuple[float, float], c: tuple[float, float]) -> float:
    # Across all six orders of replacing three factors, the other two are
    # both old twice, both new twice, and mixed once in each direction.
    return (2 * b[0] * c[0] + b[0] * c[1] + b[1] * c[0] + 2 * b[1] * c[1]) / 6


def explain(forecast: Row, target: Row, factor: float = 1.0) -> Row:
    """Forecast minus realized in the target filing's share units."""
    revenue = (target["revenue"], forecast["revenue"])
    inverse = (1 / target["shares"], 1 / (forecast["shares"] * factor))
    drivers = forecast["drivers"]
    result = {}
    for metric, field in FIELDS.items():
        margins = {"margin": 1} if metric == "eps" else {"cashMargin": 1, "sbcMargin": -1}
        if forecast[field] is None or any(target[k] is None for k in margins):
            continue
        margin = (
            sum(target[k] * sign for k, sign in margins.items()),
            sum(drivers[k] * sign for k, sign in margins.items()),
        )
        parts = {
            "revenue": (revenue[1] - revenue[0]) * _average(margin, inverse),
            "shares": (inverse[1] - inverse[0]) * _average(revenue, margin),
            **{
                k: sign * (drivers[k] - target[k]) * _average(revenue, inverse)
                for k, sign in margins.items()
            },
        }
        actual = revenue[0] * margin[0] * inverse[0]
        if metric == "eps":
            parts["proxyToReported"] = actual - target["eps"]
            actual = target["eps"]
        error = forecast[field] / factor - actual
        if not math.isclose(math.fsum(parts.values()), error, abs_tol=1e-9):
            raise ValueError("Unreconciled per-share error")
        scale = revenue[1] * inverse[1]
        result[metric] = {"error": error, "parts": parts, "scale": scale}
    return result


def adjust(forecast: Row, settled: list[Row]) -> Row:
    """Estimate bias by driver from prior paired outcomes in the same share basis."""
    result: Row = {"model": MODEL}
    scale = forecast["revenue"] / forecast["shares"]
    for metric, field in FIELDS.items():
        if forecast[field] is None:
            continue
        past = [p["attribution"][metric] for p in settled if metric in p["attribution"]]
        offsets = {}
        if len(past) >= 3:
            for key in past[0]["parts"]:
                values = [p["parts"][key] / p["scale"] for p in past]
                balance = sum((v > 1e-12) - (v < -1e-12) for v in values)
                offsets[key] = statistics.median(values) * abs(balance) / (len(past) + 4)
        # Limit the combined adjustment to five percent of forecast sales per share.
        bias = min(0.05, max(-0.05, math.fsum(offsets.values())))
        result[metric] = {
            "count": len(past),
            "offsets": offsets,
            "bias": bias,
            "estimate": forecast[field] - scale * bias,
        }
    return result


def comparison(rows: list[Row]) -> Row:
    """Compare only forecasts with an actual correction, on a common scale."""
    result = {}
    for metric in FIELDS:
        pairs = [
            (p["attribution"][metric], p["correction"][metric])
            for p in rows
            if metric in p["attribution"] and p["correction"][metric]["bias"] != 0
        ]
        if not pairs:
            continue
        errors = [p["error"] / p["scale"] for p, _ in pairs]
        differences = [abs(e - c["bias"]) - abs(e) for e, (_, c) in zip(errors, pairs, strict=True)]
        result[metric] = {
            "count": len(pairs),
            "meanAbsoluteErrorChange": statistics.mean(differences),
        }
    return result


def summary(issuers: Row) -> Row:
    """Keep raw annual counts separate from issuer-balanced correction results."""
    result = {}
    for metric in FIELDS:
        count = 0
        largest: dict[str, int] = {}
        changes = []
        for item in issuers.values():
            for point in item.get("resolved", []):
                record = point.get("attribution", {}).get(metric)
                if record:
                    count += 1
                    values = {k: abs(v) for k, v in record["parts"].items()}
                    leaders = [
                        k
                        for k, v in values.items()
                        if math.isclose(v, max(values.values()), abs_tol=1e-12)
                    ]
                    name = leaders[0] if len(leaders) == 1 else "tied"
                    largest[name] = largest.get(name, 0) + 1
            pair = item.get("correctionComparison", {}).get(metric)
            if pair:
                changes.append(pair["meanAbsoluteErrorChange"])
        result[metric] = {
            "annualObservations": count,
            "largestAbsolutePart": largest,
            "changedIssuers": len(changes),
            "lowerIssuerError": sum(x < 0 for x in changes),
            "higherIssuerError": sum(x > 0 for x in changes),
            "meanAbsoluteErrorChange": statistics.mean(changes) if changes else None,
        }
    return result
