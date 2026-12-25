"""Read-only rate scenarios for the weekday analysis sync and terminal."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from scripts.analysis import belief_gap as model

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
# Probability, FY2033 operating value and net cash per share, mature ROIC,
# four five-year NOPAT growth stages and perpetual growth. Independent of live P/Es.
ANET = (
    (0.20, 500.77, 97.53, 0.5841, (0.12, 0.08, 0.058, 0.047, 0.036)),
    (0.60, 317.87, 83.06, 0.5703, (0.095, 0.065, 0.0505, 0.036, 0.036)),
    (0.20, 80.17, 44.74, 0.4451, (0.04, 0.035, 0.035, 0.035, 0.035)),
)
REFERENCE_TEN = 0.0496


def operating_multiple(ten: float, bp: float, roic: float, growth: tuple[float, ...]) -> float:
    """FY2033 EV/NOPAT. Only the starting Treasury follows the market."""
    pv = 0.0
    discount = nopat = 1.0
    for j in range(8, 28):  # FY2034–53 relative to FY2026
        w = min(j / 10, 1)
        beta = 1.68 - 0.48 * min(j / 17, 1)
        erp = 0.0462 * (1 - w) + 0.05158 * w
        rate = ten * (1 - w) + 0.0288 * w + beta * erp + bp / 10000
        discount /= 1 + rate
        g = growth[(j - 8) // 5]
        nopat *= 1 + g
        pv += discount * nopat * (1 - g / (1.30 if j <= 17 else roic))
    g = growth[-1]
    if rate <= g:
        raise ValueError("Invalid perpetuity spread")
    return pv + discount * nopat * (1 + g) * (1 - g / roic) / (rate - g)


def exits(ten: float, bp: float, price: float) -> list[Row]:
    outcomes = []
    for prob, operations, cash, roic, growth in ANET:
        base = operating_multiple(REFERENCE_TEN, 0, roic, growth)
        value = cash + operations * operating_multiple(ten, bp, roic, growth) / base
        multiple = value / price
        outcomes.append(
            dict(
                prob=prob,
                terminalTotalValue=value,
                multiple=multiple,
                totalReturnCagr=multiple ** (1 / 7) - 1,
            )
        )
    return outcomes


def breakeven(ten: float, inputs: Row) -> float | None:
    """Parallel shift from today's operating curve to fair = price, in bp."""

    def above(bp: float) -> bool:
        values = exits(ten, bp, inputs["price"])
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


def curve_report(rates: Row, inputs: Row) -> Row:
    price = inputs["price"]
    ten = rates["ten"]
    daily = dict(inputs, riskFreeRate=rates["cash"])
    return {
        "referenceTen": REFERENCE_TEN,
        "reference": metrics(exits(REFERENCE_TEN, 0, price), inputs),
        "market": metrics(exits(ten, 0, price), daily),
        "breakEvenBp": breakeven(ten, inputs),
        "parallel": [dict(bp=bp, **metrics(exits(ten, bp, price), daily)) for bp in SHOCKS],
    }


def ticker(config: Row, rates: Row, today: date) -> Row:
    market = config["market"]
    stamp = date.fromisoformat(market["marketDataUpdatedAt"][:10])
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
    daily = metrics(outcomes, dict(inputs, riskFreeRate=rates["cash"]))
    benchmark = inputs["benchmark"]
    shares = model._dict(config, "position").get("shares")
    result: Row = dict(
        held=model._to_positive_finite(shares) is not None,
        price=price,
        priceDate=stamp.isoformat(),
        horizon=horizon,
        cash=inputs["riskFreeRate"],
        benchmark=benchmark,
        base=base,
        dailyKelly=daily["kelly"],
    )
    result["benchmarkStress"] = [
        dict(bp=bp, fair=metrics(outcomes, dict(inputs, benchmark=benchmark + bp / 10000))["fair"])
        for bp in SHOCKS
    ]
    if config["symbol"] == "ANET" and horizon == 7:
        result["curve"] = curve_report(rates, inputs)
    return result


def build(today: date, source: Path | None, data: Path) -> Row:
    report: Row = {"asOf": today.isoformat(), "maxAgeDays": MAX_AGE.days}
    try:
        rates = load_rates(today, source)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Rate refresh unavailable ({type(exc).__name__})", file=sys.stderr)
        return dict(report, error="Treasury data unavailable or stale")
    symbols = {}
    for entry in json.loads((data / "index.json").read_text())["tickers"]:
        symbol = entry["symbol"]
        try:
            config = json.loads((data / f"{symbol}.json").read_text())
            if config["symbol"] != symbol:
                raise ValueError("Symbol mismatch")
            symbols[symbol] = ticker(config, rates, today)
        except (KeyError, TypeError, ValueError, OSError, ArithmeticError):
            symbols[symbol] = {"error": "Invalid ticker snapshot"}
    return dict(report, rates=rates, symbols=symbols)


def summary(report: Row) -> str:
    if "error" in report:
        return f"## Rate monitor unavailable — {report['error']}"
    rates = report["rates"]
    lines = [
        f"## Treasury yields · {rates['date']}",
        f"3m {rates['cash']:.2%} · 10y {rates['ten']:.2%} · 20y {rates['twenty']:.2%}",
        "",
        "Fixed exits, benchmark sensitivity in USD. Scaled Kelly uses the 3m yield before portfolio limits. Policy stays unchanged.",
        "",
        "|Ticker|−100 bp|−50 bp|−25 bp|Fair|+25 bp|+50 bp|+100 bp|Kelly|",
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
        prices.insert(3, f"{row['base']['fair']:.2f}")
        kelly = row["dailyKelly"]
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
                f"Reference ${curve['reference']['fair']:.2f} · Market ${curve['market']['fair']:.2f} · Break-even {label}",
                "",
                "Parallel shocks to the operating curve, including the perpetuity.",
                "",
                "|bp|Fair (USD)|CAGR|Scaled Kelly|",
                "|---:|---:|---:|---:|",
            ]
        )
        for point in [dict(curve["market"], bp=0), *curve["parallel"]]:
            size = "n/a" if point["kelly"] is None else f"{point['kelly']:.2%}"
            lines.append(f"|{point['bp']:+}|{point['fair']:.2f}|{point['cagr']:.2%}|{size}|")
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
