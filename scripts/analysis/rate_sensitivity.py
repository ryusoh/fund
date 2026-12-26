"""Daily rate scenarios for the weekday analysis sync and terminal."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from scripts.analysis import auto_references as refs
from scripts.analysis import belief_gap as model
from scripts.analysis import burn_in

Row = dict[str, Any]
MAX_AGE = timedelta(days=4)
SHOCKS = (-100, -50, -25, 25, 50, 100)
TENORS = {"cash": "3 Mo", "ten": "10 Yr", "twenty": "20 Yr"}
SOURCE = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve"
    "&field_tdr_date_value={year}&page&_format=csv"
)


def observations(text: str, today: date) -> list[Row]:
    """Use complete, same-date Treasury par yields. CSV units are percent."""
    result = []
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        try:
            day = datetime.strptime(row["Date"], "%m/%d/%Y").date()
            values = {key: float(row[col]) / 100 for key, col in TENORS.items()}
        except (ValueError, KeyError, TypeError):
            continue
        if day <= today and all(-0.05 <= value <= 0.30 for value in values.values()):
            result.append({"date": day.isoformat(), **values})
    return result


def load_rates(today: date, source: Path | None) -> Row:
    if source:
        rows = observations(source.read_text(), today)
    else:
        rows = []
        for year in sorted({today.year, (today - timedelta(days=10)).year}, reverse=True):
            try:
                response = requests.get(SOURCE.format(year=year), timeout=15)
                response.raise_for_status()
            except requests.RequestException:
                continue
            rows.extend(observations(response.text, today))
            if len(rows) >= 2:
                break
    by_day = {row["date"]: row for row in rows}
    dates = sorted(by_day, reverse=True)
    if not dates or today - date.fromisoformat(dates[0]) > MAX_AGE:
        raise ValueError("No fresh complete Treasury observation")
    current = by_day[dates[0]]
    current["source"] = "CSV" if source else SOURCE.format(year=dates[0][:4])
    if len(dates) > 1:
        previous = by_day[dates[1]]
        current["previousDate"] = previous["date"]
        current["changeBp"] = {k: round((current[k] - previous[k]) * 10000, 2) for k in TENORS}
    return current


# Manual reference inputs from ANET #959, sections 4 and 5.2 (fcb2e6dff).
# FY2033 net cash per share, mature ROIC and growth stages. Scenario
# probabilities and total exit values always come from the approved config.
ANET = {
    "bull": (97.53, 0.5841, (0.12, 0.08, 0.058, 0.047, 0.036)),
    "base": (83.06, 0.5703, (0.095, 0.065, 0.0505, 0.036, 0.036)),
    "bear": (44.74, 0.4451, (0.04, 0.035, 0.035, 0.035, 0.035)),
}
REFERENCE_TEN = 0.0496


def operating_multiple(
    ten: float, bp: float, roic: float, growth: tuple[float, ...], curve: Row | None = None
) -> float:
    """FY2033 EV/NOPAT under the supplied discount curve."""
    curve = curve or refs.REFERENCE
    pv = 0.0
    discount = nopat = 1.0
    for j in range(8, 28):  # FY2034–53 relative to FY2026
        w = min(j / 10, 1)
        beta = curve["startBeta"] + (curve["beta"] - curve["startBeta"]) * min(j / 17, 1)
        erp = curve["startErp"] * (1 - w) + curve["erp"] * w
        rate = ten * (1 - w) + curve["rf"] * w + beta * erp + bp / 10000
        discount /= 1 + rate
        g = growth[(j - 8) // 5]
        nopat *= 1 + g
        pv += discount * nopat * (1 - g / (1.30 if j <= 17 else roic))
    g = growth[-1]
    if rate <= g:
        raise ValueError("Invalid perpetuity spread")
    return pv + discount * nopat * (1 + g) * (1 - g / roic) / (rate - g)


def exits(
    outcomes: list[Row], ten: float, bp: float, price: float, curve: Row | None = None
) -> list[Row]:
    adjusted = []
    for scenario in outcomes:
        cash, roic, growth = ANET[scenario["id"]]
        operations = scenario["terminalTotalValue"] - cash
        base = operating_multiple(REFERENCE_TEN, 0, roic, growth)
        value = cash + operations * operating_multiple(ten, bp, roic, growth, curve) / base
        multiple = value / price
        adjusted.append(
            dict(
                prob=scenario["prob"],
                terminalTotalValue=value,
                multiple=multiple,
                totalReturnCagr=multiple ** (1 / 7) - 1,
            )
        )
    return adjusted


def breakeven(
    outcomes: list[Row], ten: float, inputs: Row, curve: Row | None = None
) -> float | None:
    """Parallel shift from today's operating curve to fair = price, in bp."""

    def above(bp: float) -> bool:
        values = exits(outcomes, ten, bp, inputs["price"], curve)
        expected = sum(v["prob"] * v["terminalTotalValue"] for v in values)
        return bool(expected / (1 + inputs["benchmark"]) ** 7 > inputs["price"])

    if not above(-300) or above(300):
        return None
    return round(model._bisect(-300, 300, 25, above), 1)


def metrics(outcomes: list[Row], inputs: Row) -> Row:
    result = model._compute_valuation_summary(outcomes, inputs)
    kelly = result["scaledKelly"]
    return dict(
        fair=round(result["bands"]["fair"], 2),
        cagr=round(result["expectedCagr"], 6),
        kelly=None if kelly is None else round(kelly, 6),
    )


def burn_in_shifted(config: Row, bp: float, daily: Row) -> Row:
    """Shift operating fade required return, cash yield and benchmark together."""
    shifted = deepcopy(config)
    delta = bp / 10000
    shifted["model"]["burnIn"]["yield"] = max(
        0.0, float(shifted["model"]["burnIn"]["yield"]) + delta
    )
    for scen in shifted.get("scenarios") or []:
        fade = model._dict(model._dict(scen, "drivers"), "burnIn").get("fade")
        if isinstance(fade, dict) and "required" in fade:
            fade["required"] = float(fade["required"]) + delta
    burn_in.rebuild(shifted)
    outcomes = model._build_scenario_outcomes(
        shifted, daily["eps"], daily["price"], daily["horizon"], daily["divRate"]
    )
    if not outcomes:
        raise ValueError("Invalid shifted burn-in scenarios")
    return metrics(
        outcomes,
        dict(
            daily,
            benchmark=daily["benchmark"] + delta,
            riskFreeRate=max(0.0, daily["riskFreeRate"] + delta),
        ),
    )


def burn_in_curve(config: Row, ten: float, daily: Row) -> Row:
    """Parallel rate shocks coupling burn-in fade discount rate, cash yield and benchmark."""

    def above(bp: float) -> bool:
        return bool(burn_in_shifted(config, bp, daily)["fair"] > daily["price"])

    break_even: float | None = None
    try:
        if above(-300) and not above(300):
            break_even = round(model._bisect(-300, 300, 25, above), 1)
    except ValueError:
        break_even = None
    return {
        "referenceTen": ten,
        "breakEvenBp": break_even,
        "parallel": [dict(bp=bp, **burn_in_shifted(config, bp, daily)) for bp in SHOCKS],
    }


def curve_report(outcomes: list[Row], ten: float, daily: Row, curve: Row | None = None) -> Row:
    def shifted(bp: float) -> Row:
        return metrics(exits(outcomes, ten, bp, daily["price"], curve), daily)

    return {
        "referenceTen": REFERENCE_TEN,
        "breakEvenBp": breakeven(outcomes, ten, daily, curve),
        "parallel": [dict(bp=bp, **shifted(bp)) for bp in SHOCKS],
    }


def compatible_curve(outcomes: list[Row]) -> bool:
    return (
        len(outcomes) == len(ANET)
        and {o["id"] for o in outcomes} == ANET.keys()
        and all(
            o["terminalTotalValue"] > ANET[o["id"]][0]
            and o["cashTotalValue"] == 0
            and o["dilutionFactor"] == 1
            for o in outcomes
        )
    )


def ticker(config: Row, rates: Row, today: date, data: Path | None = None) -> Row:
    from scripts.analysis.valuation_freshness import permitted

    if not permitted(config, "valuation") or config.get("refresh", {}).get("eventHold"):
        return {"error": "Expired inputs or event hold"}
    market = config["market"]
    stamp = date.fromisoformat((market.get("marketDataUpdatedAt") or "0001-01-01")[:10])
    price, source = model._resolve_effective_price(config, {}, True)
    if price is None or source != "config_snapshot" or not timedelta(0) <= today - stamp <= MAX_AGE:
        return {"error": "Missing, overridden or stale price"}
    inputs = model._extract_model_inputs(config, price)
    journal = model._latest_journal_entry(config.get("decision_journal"))
    broken, _ = model._evaluate_gate1(config, journal, inputs["eps"])
    if broken:
        return {"error": "Thesis gate closed"}
    if market.get("currency") != "USD":
        return {"error": "USD model required"}
    horizon = inputs["horizon"]
    outcomes = model._build_scenario_outcomes(
        config, inputs["eps"], price, horizon, inputs["divRate"]
    )
    if not outcomes:
        return {"error": "Invalid scenarios"}
    base = metrics(outcomes, inputs)
    daily = dict(inputs, riskFreeRate=rates["cash"]) if rates else None
    benchmark = inputs["benchmark"]
    shares = model._dict(config, "position").get("shares")
    result: Row = dict(
        held=model._to_positive_finite(shares) is not None,
        price=price,
        priceDate=stamp.isoformat(),
        horizon=horizon,
        cash=inputs["riskFreeRate"],
        benchmark=benchmark,
        fundamental=base,
    )
    result["benchmarkStress"] = [
        dict(bp=bp, fair=metrics(outcomes, dict(inputs, benchmark=benchmark + bp / 10000))["fair"])
        for bp in SHOCKS
    ]
    if daily is None:
        return result
    auto: Row = {"alerts": {}}
    operating = config["symbol"] == "ANET" and horizon == 7
    if operating and not compatible_curve(outcomes):
        return dict(result, error="Incompatible operating curve")
    if data is not None:
        rates_only = exits(outcomes, rates["ten"], 0, price) if operating else outcomes
        result["ratesOnly"] = metrics(rates_only, daily)
        outcomes = refs.scenario_outcomes(config, inputs, outcomes, data, today, auto)
        result["auto"] = auto
    if operating:
        if not compatible_curve(outcomes):
            return dict(result, error="Incompatible operating curve")
        curve = (
            refs.curve_inputs(config, today, data.parent / "historical_prices.json", auto)
            if data
            else None
        )
        if curve and curve["rf"] + curve["erp"] * curve["beta"] <= 0.036 + 0.03:
            auto["alerts"]["spread"] = "Invalid stressed perpetuity spread, using thesis curve"
            auto["curve"] = refs.REFERENCE
            curve = None
        result["curve"] = curve_report(outcomes, rates["ten"], daily, curve)
        outcomes = exits(outcomes, rates["ten"], 0, price, curve)
    elif "burnIn" in model._dict(config, "model") and "ten" in rates:
        result["curve"] = burn_in_curve(config, rates["ten"], daily)
    result["marketAdjusted"] = metrics(outcomes, daily)
    return result


def start_report(today: date, source: Path | None) -> Row:
    report: Row = {"asOf": today.isoformat(), "maxAgeDays": MAX_AGE.days}
    try:
        rates = load_rates(today, source)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Rate refresh unavailable ({type(exc).__name__})", file=sys.stderr)
        return dict(report, error="Treasury data unavailable or stale")
    return dict(report, rates=rates, symbols={})


def snapshot(config: Row, report: Row, data: Path | None = None) -> Row:
    """Return the derived fields and collect the same values for the run summary."""
    try:
        row = ticker(config, report.get("rates", {}), date.fromisoformat(report["asOf"]), data)
    except (KeyError, TypeError, ValueError, ArithmeticError):
        row = {"error": "Invalid ticker snapshot"}
    if "symbols" in report:
        report["symbols"][config["symbol"]] = row
    sensitivity = {k: v for k, v in report.items() if k != "symbols"}
    sensitivity.update({k: v for k, v in row.items() if k not in ("fundamental", "marketAdjusted")})
    return {
        "fundamental": row.get("fundamental"),
        "marketAdjusted": row.get("marketAdjusted"),
        "rateSensitivity": sensitivity,
    }


def build(today: date, source: Path | None, data: Path) -> Row:
    report = start_report(today, source)
    if "error" in report:
        return report
    for entry in json.loads((data / "index.json").read_text())["tickers"]:
        symbol = entry["symbol"]
        try:
            config = json.loads((data / f"{symbol}.json").read_text())
            if config["symbol"] != symbol:
                raise ValueError("Symbol mismatch")
            snapshot(config, report, data)
        except (KeyError, TypeError, ValueError, OSError, ArithmeticError):
            report["symbols"][symbol] = {"error": "Invalid ticker snapshot"}
    return report


def summary(report: Row) -> str:
    if "error" in report:
        return f"## Rate monitor unavailable — {report['error']}"
    rates = report["rates"]
    lines = [
        f"## Treasury yields · {rates['date']}",
        f"3m {rates['cash']:.2%} · 10y {rates['ten']:.2%} · 20y {rates['twenty']:.2%}",
        "",
        "Benchmark shocks use fixed thesis exits in USD. Market Kelly includes automatic estimates and 3m cash before caps.",
        "",
        "|Ticker|−100 bp|−50 bp|−25 bp|Fair|+25 bp|+50 bp|+100 bp|Market Kelly|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if "changeBp" in rates:
        delta = rates["changeBp"]
        lines.insert(
            2,
            f"\nChange since {rates['previousDate']} in bp · 3m {delta['cash']:+g} · 10y {delta['ten']:+g} · 20y {delta['twenty']:+g}",
        )
    excluded = []
    # Stable ordering keeps the analysis index order within each group.
    for symbol, row in sorted(report["symbols"].items(), key=lambda item: not item[1].get("held")):
        if "error" in row:
            excluded.append(f"- **{symbol}** · {row['error']}")
            continue
        prices = [f"{v['fair']:.2f}" for v in row["benchmarkStress"]]
        prices.insert(3, f"{row['fundamental']['fair']:.2f}")
        kelly = row["marketAdjusted"]["kelly"]
        size = "n/a" if kelly is None else f"{kelly:.2%}"
        lines.append(f"|{symbol}|{'|'.join(prices)}|{size}|")
    if excluded:
        lines.extend(["", *excluded])
    curve = report["symbols"].get("ANET", {}).get("curve")
    if curve:
        snapshot = report["symbols"]["ANET"]
        shift = curve["breakEvenBp"]
        label = "outside ±300 bp" if shift is None else f"{shift:+.1f} bp"
        lines.extend(
            [
                "",
                "### ANET · FY2033 research curve (#959)",
                f"Price ${snapshot['price']:.2f} on {snapshot['priceDate']} · Benchmark {snapshot['benchmark']:.2%}",
                "",
                f"Reference ${snapshot['fundamental']['fair']:.2f} · Market ${snapshot['marketAdjusted']['fair']:.2f} · Break-even {label}",
                "",
                "Parallel shocks to the operating curve, including the perpetuity.",
                "",
                "|bp|Fair (USD)|CAGR|Scaled Kelly|",
                "|---:|---:|---:|---:|",
            ]
        )
        for point in [dict(snapshot["marketAdjusted"], bp=0), *curve["parallel"]]:
            size = "n/a" if point["kelly"] is None else f"{point['kelly']:.2%}"
            lines.append(f"|{point['bp']:+}|{point['fair']:.2f}|{point['cagr']:.2%}|{size}|")
    alerts = [
        f"- **{sym}** · {msg}"
        for sym, row in report["symbols"].items()
        for msg in row.get("auto", {}).get("alerts", {}).values()
    ]
    if alerts:
        lines.extend(["", "### Automatic valuation alerts", *alerts])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Dated Treasury CSV in official percent units")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    report = build(datetime.now(timezone.utc).date(), args.csv, model.DEFAULT_DATA_DIR)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.summary:
        args.summary.write_text(summary(report) + "\n")
    if args.output:
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
