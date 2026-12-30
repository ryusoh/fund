"""Research-only terminal price distributions from paired EPS and P/E histories."""

import argparse
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median
from typing import Any

from scripts.analysis.eps_growth import bounded
from scripts.analysis.valuation_consensus import number

Row = dict[str, Any]
HORIZONS = (2, 3, 4, 5)
MIN_PEERS = 20
MAX_PEERS = 40


def _check_market(r: Row) -> date:
    close, filed, end = (date.fromisoformat(r[k]) for k in ("close", "filed", "end"))
    if r["form"] not in ("10-K", "10-Q", "20-F") or not r["accession"]:
        raise ValueError("unverified filing")
    age = 560 if r["form"] == "20-F" else 210
    if not end < filed < close or (close - end).days > age or (close - filed).days > 425:
        raise ValueError("invalid earnings clock")
    if not number(r["price"]) or r["price"] <= 0 or not number(r["eps"]):
        raise ValueError("invalid price or EPS")
    if r["lastBreak"] and date.fromisoformat(r["lastBreak"]) >= end:
        raise ValueError("unreconciled corporate action")
    if r["weekly"] is not None and (
        not number(r["weekly"])
        or not 3 <= r["weekly"] <= 200
        or type(r["count"]) is not int
        or r["count"] < 26
    ):
        raise ValueError("invalid weekly median")
    if r["sales"] is not None or r["quality"] is not None:
        if not r["account"] or date.fromisoformat(r["account"]) >= close:
            raise ValueError("undated or late accounts")
    return close


def _anchor(r: Row) -> float:
    close = _check_market(r)
    if r["eps"] <= 0 or not r["weekly"] or not 3 <= r["price"] / r["eps"] <= 200:
        raise ValueError("ineligible multiple")
    end, filed, quote, first, second = (
        date.fromisoformat(r[k]) for k in ("previousEnd", "previousFiling", "quote", "fy1", "fy2")
    )
    if not end < filed < quote < close < first or (close - quote).days > 10:
        raise ValueError("invalid consensus clock")
    if (
        (first - close).days > 380
        or not 350 <= (first - end).days <= 380
        or not 350 <= (second - first).days <= 380
    ):
        raise ValueError("fiscal periods differ")
    if r["lastBreak"] >= r["previousEnd"] or r["h"] not in HORIZONS:
        raise ValueError("unmatched units or horizon")
    if any(not number(r[k]) or r[k] <= 0 for k in ("provider0", "annual0", "n")):
        raise ValueError("invalid bridge or coverage")
    g = bounded(r["e1"], r["e2"])
    return float(r["annual0"] * (r["e2"] / r["provider0"]) * (1 + g) ** (r["h"] - 2))


def _features(r: Row) -> tuple[float, ...]:
    spot = r["price"] / r["eps"]
    # Fixed scales avoid fitting on later forecasts. Missing inputs get their own indicator.
    out = [math.log(spot), math.log(spot / r["weekly"])]
    for k in ("sales", "epsGrowth", "quality"):
        x = r[k]
        if x is not None and not number(x):
            raise ValueError("nonfinite peer feature")
        out.extend((min(0.6, max(-0.4, x)) / 0.25 if x is not None else 0.0, float(x is None)))
    return tuple(out)


def history(rows: list[Row]) -> dict[int, list[Row]]:
    """Construct annual pairs. Eligibility for each signal is checked again by settlement date."""
    index: dict[tuple[str, int], Row] = {}
    for r in rows:
        day = _check_market(r)
        key = (r["symbol"], day.year)
        if (
            key in index
            or r["panel"] != "cohort"
            or not 1 <= (date(day.year, 12, 15) - day).days <= 6
        ):
            raise ValueError("invalid calibration membership or vintage")
        index[key] = r
    pairs: dict[int, list[Row]] = defaultdict(list)
    for (symbol, year), start in index.items():
        if (
            start["eps"] <= 0
            or not start["weekly"]
            or not 3 <= start["price"] / start["eps"] <= 200
        ):
            continue
        for h in range(1, max(HORIZONS) + 1):
            end = index.get((symbol, year + h))
            if not end or end["eps"] <= 0 or end["lastBreak"] > start["close"]:
                continue
            pairs[h].append(
                dict(
                    symbol=symbol,
                    sector=start["sector"],
                    features=_features(start),
                    settled=end["close"],
                    origin=start["close"],
                    earnings=math.log(end["eps"] / start["eps"]),
                    multiple=math.log(end["price"] / end["eps"] / start["weekly"]),
                )
            )
    return pairs


def _nearest(r: Row, pairs: list[Row]) -> list[Row]:
    x = _features(r)
    best: dict[str, tuple[float, str, Row]] = {}
    for p in pairs:
        s = p["symbol"]
        if s == r["symbol"] or p["settled"] >= r["close"]:
            continue
        distance = math.dist(x, p["features"]) ** 2 + float(p["sector"] != r["sector"])
        candidate = (distance, p["origin"], p)
        if s not in best or candidate[:2] < best[s][:2]:
            best[s] = candidate
    keys = sorted(best, key=lambda s: (best[s][0], s))[:MAX_PEERS]
    return [best[s][2] for s in keys]


def _band(prices: list[float]) -> list[float]:
    # Empirical inverse CDF keeps the tails invariant under sample replication.
    ordered = sorted(prices)
    return [
        ordered[math.ceil(len(prices) / 10) - 1],
        median(ordered),
        ordered[math.ceil(9 * len(prices) / 10) - 1],
    ]


def _slope(x: list[float], y: list[float]) -> float:
    mean = sum(x) / len(x)
    variance = sum((v - mean) ** 2 for v in x)
    if variance < 1e-10:
        return 0.0
    slope = sum((v - mean) * w for v, w in zip(x, y, strict=True)) / variance
    return max(-1.0, min(1.0, slope))


def forecast(r: Row, library: dict[int, list[Row]]) -> Row:
    """Compare the observed pairing with all re-pairings of the same marginals."""
    eps = _anchor(r)
    multiple = r["weekly"]
    spot = r["price"] / r["eps"]
    base = eps * multiple
    # FY1 may end within days of the decision. Match to the nearest annual peer span.
    days_to_fy2 = (date.fromisoformat(r["fy2"]) - date.fromisoformat(r["close"])).days
    span = round(days_to_fy2 / 365.25) + r["h"] - 2
    peers = _nearest(r, library.get(span, []))
    result = dict(
        id=r["id"],
        anchor=eps,
        peerYears=span,
        weekly=base,
        spot=eps * spot,
        mix=eps * math.sqrt(spot * multiple),
        peers=[(p["symbol"], p["origin"], p["settled"]) for p in peers],
    )
    if len(peers) < MIN_PEERS:
        return dict(
            **result,
            fallback=True,
            paired=base,
            independent=base,
            epsOnly=base,
            peOnly=base,
            response=base,
        )
    x = [p["earnings"] for p in peers]
    y = [p["multiple"] for p in peers]
    e = [math.sqrt(eps * r["eps"] * math.exp(v)) for v in x]
    m = [multiple * math.exp(v / 2) for v in y]
    joint = _band([a * b for a, b in zip(e, m, strict=True)])
    independent = _band([a * b for a in e for b in m])
    shift = _slope(x, y) * (math.log(eps / r["eps"]) - median(x))
    return dict(
        **result,
        fallback=False,
        paired=joint[1],
        independent=independent[1],
        jointBand=joint,
        independentBand=independent,
        epsOnly=median(e) * multiple,
        peOnly=eps * median(m),
        response=base * math.exp(min(math.log(2), max(-math.log(2), shift))),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("signals", type=Path)
    args = parser.parse_args()
    pairs = history(json.loads(args.library.read_text()))
    signals = json.loads(args.signals.read_text())
    if len({r["id"] for r in signals}) != len(signals):
        raise ValueError("duplicate signal")
    print(json.dumps([forecast(r, pairs) for r in signals], allow_nan=False))


if __name__ == "__main__":
    main()
