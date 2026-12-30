"""Private walk-forward P/E pilot. Input features are prepared at each December cutoff."""

import argparse
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean, median
from typing import Any

import numpy as np

Row = dict[str, Any]
Key = tuple[str, int, int]
ARMS = "ABCDE"
HORIZONS = (1, 3, 5, 7)


def _check(r: Row) -> None:
    close = date.fromisoformat(r["close"])
    if not 1 <= (date(r["year"], 12, 15) - close).days <= 6:
        raise ValueError("missing or stale December close")
    filed = date.fromisoformat(r["filed"])
    end = date.fromisoformat(r["end"])
    if not (end < filed < close and (close - end).days <= 560 and r["accession"]):
        raise ValueError("invalid earnings clock")
    _check_inputs(r, close)


def _check_inputs(r: Row, close: date) -> None:
    if not r["macro"] or (close - date.fromisoformat(r["macro"])).days > 7:
        raise ValueError("stale macro")
    if any(r[k] is not None for k in ("sales", "quality", "persistence")) and not r["account"]:
        raise ValueError("undated accounts")
    if not all(
        math.isfinite(r[k])
        for k in ("rate", "inflation", "sales", "quality", "persistence", "epsGrowth")
        if r[k] is not None
    ):
        raise ValueError("nonfinite input")
    for field in ("account", "macro"):
        if r.get(field) and date.fromisoformat(r[field]) >= close:
            raise ValueError("late input")
    _check_multiple(r)


def _check_multiple(r: Row) -> None:
    if r["panel"] not in ("tracked", "cohort", "reserve"):
        raise ValueError("unknown panel")
    if not math.isfinite(r["eps"]) or not 0 < r["price"] < math.inf:
        raise ValueError("bad price or earnings")
    if r["eps"] > 0:
        if not math.isclose(r["price"] / r["eps"], r["pe"]):
            raise ValueError("inconsistent multiple")
    elif r["pe"] is not None:
        raise ValueError("loss has a multiple")
    for field in ("weekly", "short", "normal"):
        if r[field] is not None and not 3 <= r[field] <= 200:
            raise ValueError("invalid clipped reference")
    if r["weekly"] is not None and (r["count"] < 26 or r["normal"] is None):
        raise ValueError("thin reference")


def _features(r: Row, h: int, market: float | None) -> Row:
    """Fade transient EPS growth faster than sales, and excess returns toward history."""
    x: Row = {}
    if r["sales"] is not None and r["epsGrowth"] is not None:
        sales, earnings = (min(0.6, max(-0.4, r[k])) for k in ("sales", "epsGrowth"))
        g = 0.04 + (sales - 0.04) * 0.85**h + (earnings - sales) * 0.5**h
        x["C"] = [g, math.log(r["weekly"])]
    if r["quality"] is not None and r["persistence"] is not None:
        q = r["persistence"]
        x["D"] = [q + (r["quality"] - q) * 0.65**h, math.log(r["weekly"])]
    if market is not None and r["rate"] is not None and r["inflation"] is not None:
        x["E"] = [r["rate"], r["inflation"], math.log(market)]
    return x


def _fit(rows: list[Row], arm: str) -> Row:
    usable = [r for r in rows if arm in r["features"]]
    if len(usable) < 30 or len({r["year"] for r in usable}) < 2:
        return {}
    a = np.array([r["features"][arm] for r in usable], dtype=float)
    y = np.array([math.log(r["actual"] / r["weekly"]) for r in usable])
    center = a.mean(axis=0)
    scale = np.maximum(a.std(axis=0), 0.01)
    z = (a - center) / scale
    beta = np.linalg.solve(z.T @ z + 30 * np.eye(z.shape[1]), z.T @ (y - y.mean()))
    return dict(beta=beta, center=center, scale=scale, offset=y.mean())


def _calibrate(rows: list[Row]) -> Row:
    if len(rows) < 30:
        return {}
    pairs = [(math.log(r["normal"] / r["spot"]), math.log(r["actual"] / r["spot"])) for r in rows]
    slope = sum(x * y for x, y in pairs) / max(1e-9, sum(x * x for x, _ in pairs))
    w = {k: 1 / max(1e-6, mean(abs(math.log(r[k] / r["actual"])) for r in rows)) for k in ARMS}
    return dict(
        rate=min(1.0, max(0.0, slope)),
        weights={k: v / sum(w.values()) for k, v in w.items()},
        models={k: _fit(rows, k) for k in "CDE"},
    )


def _issue(r: Row, h: int, market: float | None, fit: Row, n: int) -> Row:
    base = r["weekly"]
    values: Row = dict(
        symbol=r["symbol"],
        year=r["year"],
        h=h,
        panel=r["panel"],
        sector=r["sector"],
        spot=r["pe"],
        weekly=base,
        normal=r["normal"],
        training=n,
        features=_features(r, h, market),
        fallback="",
        close=r["close"],
    )
    values["A"] = median(v for v in (r["short"], base, r["normal"]) if v is not None)
    values["B"] = base
    if fit:
        values["B"] = r["pe"] * (r["normal"] / r["pe"]) ** fit["rate"]
    else:
        values["fallback"] += "B"
    for k in "CDE":
        model = fit.get("models", {}).get(k)
        if not model or k not in values["features"]:
            values[k] = base
            values["fallback"] += k
            continue
        z = (np.array(values["features"][k]) - model["center"]) / model["scale"]
        delta = float(z @ model["beta"] + model["offset"])
        values[k] = base * math.exp(max(-1, min(1, delta)))
    if not fit:
        values["fallback"] += "F"
    values["F"] = sum(fit["weights"][k] * values[k] for k in ARMS) if fit else base
    return values


def _settle(row: Row, exit_row: Row | None) -> None:
    if exit_row is None:
        row["status"] = "missing"
    elif exit_row.get("lastBreak", "") > row["close"]:
        row["status"] = "corporate action"
    elif exit_row["pe"] is None:
        row["status"] = "loss or zero"
    else:
        row.update(status="scored", actual=exit_row["pe"])


def _agents(entries: list[Row]) -> dict[Key, Row]:
    result: dict[Key, Row] = {}
    for a in entries:
        key = (a["symbol"], a["year"], a["h"])
        if key in result or not 0 < a["bear"] <= a["reconstruction"] <= a["bull"] < math.inf:
            raise ValueError("duplicate or invalid discretionary forecast")
        if not 0 < a["G"] < math.inf or not a["reason"] or not a["challenge"]:
            raise ValueError("invalid challenge")
        result[key] = a
    return result


def walk(rows: list[Row], agents: list[Row]) -> list[Row]:
    """Issue before same-year settlement. The reserve never enters calibration."""
    panel: dict[int, dict[str, Row]] = defaultdict(dict)
    groups: dict[str, str] = {}
    for r in rows:
        _check(r)
        s = r["symbol"]
        if s in panel[r["year"]] or groups.setdefault(s, r["panel"]) != r["panel"]:
            raise ValueError("duplicate or migrating issuer")
        panel[r["year"]][s] = r
    return _walk(panel, _agents(agents))


def _walk(panel: dict[int, dict[str, Row]], overlay: dict[Key, Row]) -> list[Row]:
    pending: dict[int, list[Row]] = defaultdict(list)
    training: dict[int, list[Row]] = defaultdict(list)
    results = []
    for year in range(2012, max(panel) + 1):
        vintage = panel.get(year, {})
        eligible = [r for r in vintage.values() if r["weekly"] and 3 <= (r["pe"] or 0) <= 200]
        peers = [r["pe"] for r in eligible if r["panel"] == "cohort"]
        market = median(peers) if peers else None
        for h in HORIZONS:
            fit = _calibrate(training[h])
            for r in eligible:
                p = _issue(r, h, market, fit, len(training[h]))
                a = overlay.pop((r["symbol"], year, h), None)
                if a:
                    if not math.isclose(a["reference"], r["weekly"], abs_tol=0.000051):
                        raise ValueError("wrong blind reference")
                    p.update(
                        G=a["G"],
                        reconstruction=a["reconstruction"],
                        bear=a["bear"],
                        bull=a["bull"],
                    )
                p.update(status="pending", actual=None)
                results.append(p)
                pending[year + h].append(p)
        for p in pending.pop(year, []):
            _settle(p, vintage.get(p["symbol"]))
            if p["panel"] == "cohort" and p["actual"]:
                training[p["h"]].append(p)
    if overlay:
        raise ValueError("unmatched blind forecast")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    parser.add_argument("--agents", type=Path)
    args = parser.parse_args()
    agents = json.loads(args.agents.read_text()) if args.agents else []
    print(json.dumps(walk(json.loads(args.panel.read_text()), agents), allow_nan=False))


if __name__ == "__main__":
    main()
