"""Research-only, annual walk-forward comparison of exit earnings multiples."""

import argparse
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean, median, pstdev
from typing import Any

import numpy as np

Row = dict[str, Any]
METHODS = ("premium", "quality", "economic")
HORIZONS = (1, 3, 5, 7)
WINDOW = 10


def observation(raw: Row) -> Row:
    """Reject unseasoned annual statements, same-day disclosures and stale quotes."""
    trade = date.fromisoformat(raw["close"])
    anchor = date(raw["year"], 11, 14)
    filed = date.fromisoformat(raw["filed"])
    latest = date.fromisoformat(raw["latest"])
    if not (
        0 <= (anchor - trade).days <= 5
        and date.fromisoformat(raw["end"]) < filed <= latest < trade
        and (trade - filed).days <= 400
        and raw["accession"]
        and raw["report"]
        and raw["symbol"]
        and raw["group"]
    ):
        raise ValueError("invalid vintage or provenance")
    for key in ("price", "eps", "op", "sales", "netCash", "equity", "earnings", "fcf"):
        v = raw[key]
        if key not in ("price", "eps") and v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v):
            raise ValueError("invalid numeric input")
    if raw["price"] <= 0:
        raise ValueError("invalid close")
    if {"features", "capital", "nopat", "roic", "margin", "x", "ratio", "sector"} & raw.keys():
        raise ValueError("derived columns in raw panel")
    row: Row = dict(raw, pe=raw["price"] / raw["eps"] if raw["eps"] > 0 else None)
    if all(row[k] is not None for k in ("sales", "op", "equity", "netCash")) and row["sales"] > 0:
        capital = row["equity"] - row["netCash"]
        if capital > 0:
            nopat = row["op"] * 0.79
            row.update(
                capital=capital, nopat=nopat, roic=nopat / capital, margin=row["op"] / row["sales"]
            )
    return row


def features(history: list[Row]) -> list[float] | None:
    """Use consecutive fiscal years for changes. Clip ratios with small denominators."""
    r = history[-1]
    if "roic" not in r:
        return None
    past = [x for x in history[:-1] if "roic" in x and x["year"] >= r["year"] - 2]
    prev = past[-1] if past else None
    if (
        not prev
        or not 340 <= (date.fromisoformat(r["end"]) - date.fromisoformat(prev["end"])).days <= 380
    ):
        return None
    change = r["capital"] - prev["capital"]
    incremental = (r["nopat"] - prev["nopat"]) / change if change > 0.05 * prev["capital"] else None
    conversion = (
        r["fcf"] / r["earnings"] if r["fcf"] is not None and (r["earnings"] or 0) > 0 else None
    )
    ratios = [
        r["roic"],
        incremental or 0,
        r["sales"] / prev["sales"] - 1,
        r["margin"],
        pstdev([v["margin"] for v in [*past, r]]),
        r["netCash"] / r["sales"],
        1 if conversion is None else conversion,
        float(incremental is None),
        float(conversion is None),
    ]
    return [min(2.0, max(-2.0, x)) for x in ratios]


def economic(history: list[Row]) -> float | None:
    """Constant-growth operating value plus the equity bridge, in annual earnings units."""
    r = history[-1]
    if "roic" not in r or r["nopat"] <= 0 or (r["earnings"] or 0) <= 0:
        return None
    roic = median(x["roic"] for x in history if x["year"] >= r["year"] - 2 and "roic" in x)
    growth, wacc = 0.03, 0.09
    if roic <= growth:
        return None
    enterprise = r["nopat"] * (1 + growth) * (1 - growth / roic) / (wacc - growth)
    equity = enterprise + r["netCash"]
    return equity / r["earnings"] if equity > 0 else None


def relative(row: Row, peers: list[Row]) -> None:
    others = [p for p in peers if p["symbol"] != row["symbol"] and p["pe"]]
    if not row["pe"] or len(others) < 3:
        return
    row["sector"] = median(p["pe"] for p in others)
    row["ratio"] = row["pe"] / row["sector"]
    vectors = [p["features"] for p in others if p["features"]]
    if row["features"] and len(vectors) >= 3:
        row["x"] = np.subtract(row["features"], np.median(vectors, axis=0)).tolist()


def fit(past: list[Row]) -> Row | None:
    if len(past) < 30:
        return None
    x = np.array([p["x"] for p in past])
    y = np.log([p["ratio"] for p in past])
    center = x.mean(axis=0)
    scale = np.maximum(x.std(axis=0), 0.01)
    z = (x - center) / scale
    beta = np.linalg.solve(z.T @ z + 20 * np.eye(z.shape[1]), z.T @ (y - y.mean()))
    return dict(center=center, scale=scale, beta=beta, intercept=y.mean())


def estimates(history: list[Row], model: Row | None) -> Row:
    r = history[-1]
    paired = [x for x in history if "sector" in x]
    values: Row = dict(
        spot=r["pe"], own=median(x["pe"] for x in history if x["pe"]), economic=economic(history)
    )
    if len(paired) >= 3 and "sector" in r:
        anchor = median(x["sector"] for x in paired)
        values.update(sector=anchor, premium=anchor * median(x["ratio"] for x in paired))
        if model and "x" in r:
            z = (r["x"] - model["center"]) / model["scale"]
            values["quality"] = anchor * math.exp(model["intercept"] + z @ model["beta"])
    return {k: v for k, v in values.items() if v is not None}


def weights(settled: list[Row]) -> dict[str, float]:
    if len(settled) < 20:
        return dict.fromkeys(METHODS, 1 / 3)
    inverse = {
        k: 1 / max(1e-6, mean(abs(math.log(p["estimates"][k] / p["actual"])) for p in settled))
        for k in METHODS
    }
    return {k: v / sum(inverse.values()) for k, v in inverse.items()}


def forecasts(rows: list[Row], horizons: tuple[int, ...] = HORIZONS) -> list[Row]:
    """Generate every vintage before resolving its same-day exits."""
    by_year: dict[int, list[Row]] = defaultdict(list)
    for raw in rows:
        by_year[raw["year"]].append(observation(raw))
    history: dict[str, list[Row]] = defaultdict(list)
    train: list[Row] = []
    pending: dict[int, list[Row]] = defaultdict(list)
    settled: dict[int, list[Row]] = defaultdict(list)
    output = []
    for year in sorted(by_year):
        cohort = by_year[year]
        current = {r["symbol"]: r for r in cohort}
        if len(current) != len(cohort) or len({r["close"] for r in cohort}) != 1:
            raise ValueError("duplicate symbol or asynchronous closes")
        train = [r for r in train if r["year"] >= year - WINDOW]
        model = fit(train)
        mix = {h: weights(settled[h]) for h in horizons}
        groups: dict[str, list[Row]] = defaultdict(list)
        for s, r in current.items():
            groups[r["group"]].append(r)
            history[s] = [
                x for x in history[s] if x["year"] > year - WINDOW and x["group"] == r["group"]
            ] + [r]
            r["features"] = features(history[s])
        for s, r in current.items():
            if not r["pe"]:
                continue
            relative(r, groups[r["group"]])
            base = estimates(history[s], model)
            for h in horizons:
                vals = base.copy()
                if all(k in vals for k in METHODS):
                    vals["equal"] = mean(vals[k] for k in METHODS)
                    vals["blend"] = sum(mix[h][k] * vals[k] for k in METHODS)
                pred = dict(
                    symbol=s,
                    group=r["group"],
                    origin=year,
                    horizon=h,
                    exit=year + h,
                    pairs=sum("ratio" in p for p in history[s]),
                    training=len(train),
                    settled=len(settled[h]),
                    weights=mix[h],
                    estimates=vals,
                    status="pending",
                    actual=None,
                )
                pending[year + h].append(pred)
                output.append(pred)
        train.extend(r for r in cohort if "x" in r)
        for p in pending.pop(year, []):
            outcome = current.get(p["symbol"])
            if not outcome:
                continue
            p.update(actual=outcome["pe"], status="scored" if outcome["pe"] else "lossOrZero")
            if p["actual"] and "blend" in p["estimates"]:
                settled[p["horizon"]].append(p)
    for p in output:
        if p["exit"] <= max(by_year) and p["status"] == "pending":
            p["status"] = "unavailable"
    return output


def scores(predictions: list[Row]) -> Row:
    """All methods use identical, profitable exits for each horizon."""
    out: Row = {}
    for h in HORIZONS:
        common = [
            r
            for r in predictions
            if r["horizon"] == h and r["actual"] and "blend" in r["estimates"]
        ]
        if not common:
            continue
        result = {}
        for k in common[0]["estimates"]:
            errors = [r["estimates"][k] - r["actual"] for r in common]
            loss = [abs(math.log(r["estimates"][k] / r["actual"])) for r in common]
            result[k] = dict(mae=mean(map(abs, errors)), bias=mean(errors), meanAbsLog=mean(loss))
        out[str(h)] = dict(
            n=len(common), issuers=len({p["symbol"] for p in common}), metrics=result
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    data = json.loads(parser.parse_args().panel.read_text())
    predictions = forecasts(data)
    print(json.dumps(dict(scores=scores(predictions), forecasts=predictions), allow_nan=False))


if __name__ == "__main__":
    main()
