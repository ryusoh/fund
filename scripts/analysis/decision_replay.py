"""Reconstruct a separate research series from frozen, dated share-basis inputs."""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from typing import Any

Row = dict[str, Any]
DAY = timedelta(days=1)
WEEK = 7 * DAY
START = date(2021, 5, 5)
RATES = {"strongBuy": 0.17, "buy": 0.12, "fair": 0.065, "sell": 0.04}


def _positive(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _quote(panel: Row, day: date) -> Row | None:
    for q in reversed(panel["quotes"]):
        stamp = date.fromisoformat(q["observed"])
        released = date.fromisoformat(q["committed"])
        if not day - WEEK <= stamp <= released < day:
            continue
        if any(q["observed"] <= d <= str(day) for d in panel["splits"]):
            continue
        first, second = map(date.fromisoformat, q["ends"])
        if (
            day < first <= day + 380 * DAY
            and 350 <= (second - first).days <= 380
            and _positive(q["second"])
            and _positive(q["analysts"])
            and math.isfinite(q["first"])
        ):
            return dict(q)
    return None


def _fade(eps: float, growth: float, years: float) -> float:
    """Fade annual EPS growth to 3% in three steps, then finish the exact horizon."""
    growth = max(-0.15, min(0.30, growth))
    for weight in (2 / 3, 1 / 3, 0):
        eps *= 1.03 + weight * (growth - 0.03)
    return float(eps * 1.03 ** (years - 3))


def _earnings(panel: Row, day: date) -> Row | None:
    quote = _quote(panel, day)
    history = [r for r in panel["eps"] if r["d"] < str(day)]
    if not quote or quote["analysts"] < 5:
        if history and _positive(history[-1]["v"]):
            latest = date.fromisoformat(history[-1]["d"])
            limit = 400 if panel["symbol"] == "PDD" else 180
            if (day - latest).days <= limit:
                eps = history[-1]["v"]
                growth = 0.03
                for row in reversed(history[:-1]):
                    lag = (latest - date.fromisoformat(row["d"])).days
                    if 320 <= lag <= 410 and _positive(row["v"]):
                        growth = eps / row["v"] - 1
                        break
                return dict(
                    source="filed", vintage=str(latest), base=eps, terminal=_fade(eps, growth, 5)
                )
    if not quote:
        return None
    first, second = quote["first"], quote["second"]
    growth = second / first - 1 if first > 0 else 0.03
    years = 5 - (date.fromisoformat(quote["ends"][1]) - day).days / 365.2425
    return dict(
        source="consensus" if quote["analysts"] >= 5 else "thin",
        vintage=quote["observed"],
        revision=quote["commit"],
        base=quote["prior"],
        terminal=_fade(second, growth, years),
    )


def _multiple(samples: list[tuple[date, float]], day: date) -> float:
    prior = [v for d, v in samples if 0 < (day - d).days <= 1095]
    if len(prior) < 12:
        return 20.0
    return (20 + max(8, min(45, median(prior)))) / 2


def _value(panel: Row, day: date, price: float, ratios: dict[str, list]) -> Row | None:
    payouts = [
        v for d, v in panel["dividends"].items() if day - 365 * DAY <= date.fromisoformat(d) < day
    ]
    row: Row | None
    if panel["symbol"] == "VT":
        if not _positive(sum(payouts)):
            return None
        row = dict(
            source="fund", vintage=str(day), base=sum(payouts), terminal=sum(payouts) * 1.04**5
        )
    else:
        row = _earnings(panel, day)
        if not row:
            return None
    samples = ratios.setdefault(row["source"], [])
    if row["source"] == "fund":
        prior = [v for d, v in samples if (day - d).days <= 1095]
        multiple = median(prior) if len(prior) >= 12 else 50.0
    else:
        multiple = _multiple(samples, day)
    if _positive(row["base"]):
        samples.append((day, price / row["base"]))
    # Five flat annual cash distributions, with no reinvestment or excess cash credit.
    total = row["terminal"] * multiple + 5 * sum(payouts)
    bands = {k: round(total / (1 + rate) ** 5, 4) for k, rate in RATES.items()}
    return dict(row, multiple=multiple, **bands)


def reconstruct(panel: Row) -> tuple[Row, list[Row]]:
    """Publish chart levels only. Keep model inputs and attribution in the private study."""
    prices = {date.fromisoformat(d): p for d, p in panel["prices"].items()}
    if not prices or not all(map(_positive, prices.values())):
        raise ValueError("invalid raw closes")
    weeks = {}
    for day, price in sorted(prices.items()):
        weeks[day - day.weekday() * DAY] = (str(day), round(price, 6))
    stop = max(prices)
    plan = []
    ratios: dict[str, list] = {}
    signal = START
    while signal <= stop:
        close = next((signal - i * DAY for i in range(4) if signal - i * DAY in prices), None)
        if close and (row := _value(panel, signal, prices[close], ratios)):
            plan.append(dict(row, d=str(signal), close=str(close), price=prices[close]))
        signal += WEEK
    rows = [{k: row[k] for k in ("d", "source", *RATES)} for row in plan]
    series = dict(
        symbol=panel["symbol"],
        asOf=str(stop),
        anchor=prices[stop],
        weeks=[
            list(pair)
            for monday, pair in weeks.items()
            if START - WEEK <= monday and monday + 5 * DAY <= stop
        ],
        rows=rows,
    )
    return series, plan


def publish(archive: Path, folder: Path) -> None:
    """Match the frozen archive to the dashboard's verified close before writing."""
    from scripts.utils import strict_json

    output = folder / "replay"
    pending = {}
    for path in sorted(folder.glob("*.history.json")):
        history = strict_json.loads(path.read_text())
        symbol = path.name.split(".")[0]
        panel = strict_json.loads((archive / f"{symbol}.json").read_text())
        series, _ = reconstruct(panel)
        closes = {r["d"]: r["c"] for r in history["daily"]["bars"]}
        if (
            history["symbol"] != symbol
            or panel["symbol"] != symbol
            or history["priceBasis"] != "rawClose"
            or history["priceBasisVerified"] is not True
            or not math.isclose(closes.get(series["asOf"], 0), series["anchor"], rel_tol=1e-5)
        ):
            raise ValueError(f"unmatched share basis for {symbol}")
        pending[output / f"{symbol}.json"] = json.dumps(
            series, allow_nan=False, separators=(",", ":")
        )
    output.mkdir(exist_ok=True)
    for path, content in pending.items():
        path.write_text(content + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--folder", type=Path, default=Path("data/analysis"))
    args = parser.parse_args()
    publish(args.archive, args.folder)
