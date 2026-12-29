"""Replay ANET on physically truncated filing prefixes. Private, unsized output only."""

import csv
import json
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import mean, median

from scripts.analysis import anet_model as model
from scripts.analysis.annual_plan import digest, require
from scripts.analysis.economic_forecast import bridge
from scripts.analysis.operating_forecast import full_model
from scripts.analysis.valuation_consensus import Row

ROOT = Path(__file__).resolve().parents[2]
METHODS = ("pilot", "existing", "bridge", "trailing")
ARCHIVE = "24ae9ae857a9a47d7509815bf1afa19a8d1e5bd6"


def calibration(residuals: list[float], move: float) -> Row:
    """Origin-specific uncertainties in percentage points. Plus-one category counts."""
    n = len(residuals)
    if n < 4:
        return dict(n=n)
    projected = [move + r for r in residuals]
    categories = [int(x >= 2) - int(x <= -2) for x in projected]
    return dict(
        n=n,
        shift=median(residuals) * n / (n + 4),
        radius=sorted(map(abs, residuals))[ceil(0.8 * (n + 1)) - 1],
        probabilities=[(1 + categories.count(k)) / (n + 3) for k in (-1, 0, 1)],
    )


def issue(prefix: list[Row], previous: list[Row], h: int) -> Row:
    """No reference to a future row, prices, consensus or published model inputs."""
    origin = prefix[-1]
    p = model.packet(prefix[-20:], origin["filed"])
    latest = p["annual"][-1]
    estimate = model.operating(p)
    alt = bridge(p)
    require(alt["available"], "Missing economic control")
    trailing = dict(sales=[latest["revenue"]] * 2, profit=[latest["operating_income"]] * 2)
    methods = [estimate, full_model(p, None), alt, trailing]
    sales = {k: a["sales"][h - 1] for k, a in zip(METHODS, methods, strict=True)}
    margins = {
        k: 100 * a["profit"][h - 1] / sales[k] for k, a in zip(METHODS, methods, strict=True)
    }
    errors = []
    for old in previous:
        stop = old["index"] + 4 * h
        if old["horizon"] == h and stop < len(prefix):
            actual = model.annual(prefix[stop - 4 : stop])
            errors.append(
                100 * actual["operating_income"] / actual["revenue"] - old["margins"]["pilot"]
            )
    cal = calibration(errors, margins["pilot"] - margins["trailing"])
    eps = {
        k: a["profit"][h - 1] * latest["income"] / latest["operating_income"] / origin["shares"]
        for k, a in zip(METHODS, methods, strict=True)
    }
    marks = model.valuation(p, model.path(estimate))
    return dict(
        index=len(prefix),
        end=origin["end"],
        filed=origin["filed"],
        horizon=h,
        source=origin["accession"],
        inputs=digest(prefix[-20:]),
        sales=sales,
        margins=margins,
        calibration=cal,
        eps=eps,
        spot=marks[0]["value"],
        mark=marks[h]["value"],
    )


def forecast(rows: list[Row]) -> list[Row]:
    issued: list[Row] = []
    for i in range(20, len(rows) + 1):
        for h in (1, 2):
            issued.append(issue(rows[:i], issued, h))
    return issued


def resolve(rows: list[Row], issued: list[Row]) -> list[Row]:
    scores = []
    for item in issued:
        stop = item["index"] + 4 * item["horizon"]
        if stop > len(rows):
            continue
        target = rows[stop - 4 : stop]
        require(item["filed"] < target[0]["end"] < target[-1]["filed"], "Unblind target")
        a = model.annual(target)
        actual = 100 * a["operating_income"] / a["revenue"]
        errors = {k: v - actual for k, v in item["margins"].items()}
        sales = {k: 100 * (v / a["revenue"] - 1) for k, v in item["sales"].items()}
        s = dict(
            **item,
            actual=actual,
            actualSales=a["revenue"],
            settled=target[-1]["filed"],
            errors=errors,
            salesErrors=sales,
        )
        cal = item["calibration"]
        if "shift" in cal:
            change = actual - item["margins"]["trailing"]
            group = 1 + int(change >= 2) - int(change <= -2)
            s.update(
                adjusted=errors["pilot"] + cal["shift"],
                hit=abs(errors["pilot"]) <= cal["radius"],
                brier=sum((p - int(i == group)) ** 2 for i, p in enumerate(cal["probabilities"])),
            )
        scores.append(s)
    return scores


def summary(scores: list[Row]) -> Row:
    out: Row = {"n": len(scores)}
    for k in METHODS:
        errors = [r["errors"][k] for r in scores]
        out[k] = dict(
            mae=mean(map(abs, errors)),
            bias=mean(errors),
            epsMAE=mean(abs(r["eps"][k] - r["reportedEps"]) for r in scores),
            salesMAPE=mean(abs(r["salesErrors"][k]) for r in scores),
            pilotWins=sum(abs(r["errors"]["pilot"]) < abs(r["errors"][k]) for r in scores),
        )
    settled = [r for r in scores if "adjusted" in r]
    if settled:
        out["calibration"] = dict(
            n=len(settled),
            raw=mean(abs(r["errors"]["pilot"]) for r in settled),
            corrected=mean(abs(r["adjusted"]) for r in settled),
            coverage=mean(r["hit"] for r in settled),
            width=2 * mean(r["calibration"]["radius"] for r in settled),
            brier=mean(r["brier"] for r in settled),
        )
    return out


MARKET = model.PANEL.with_name("anet-market.csv")


def market(path: Path = MARKET) -> Row:
    """Pinned raw closes and filing-dated trailing EPS from c968e09bd."""
    raw = path.read_bytes()
    require(
        sha256(raw).hexdigest()
        == "9a2a7d115a4a1892875df7ee28c42e0f81c460f5eac3b66e39577bbd0465e8d7",
        "Unexpected ANET observations",
    )
    points = list(csv.DictReader(raw.decode().splitlines()))
    return dict(
        eps={r["date"]: float(r["filedEps"]) for r in points if r["filedEps"]},
        closes={r["date"]: float(r["weekClose"]) for r in points if r["weekClose"]},
    )


def archived(issued: list[Row], history: Row) -> Row:
    """Nov 15, 2025 snapshot. First sync at least ten days past the Q3 filing."""
    old = next(f for f in issued if f["filed"] == "2025-11-05" and f["horizon"] == 1)
    eps = history["eps"]
    quotes = history["closes"]
    require(
        round(eps[old["filed"]], 2) == 2.63 and quotes["2025-11-14"] == 131.37, "Unmatched snapshot"
    )
    # Scenario probability, constant annual EPS growth and year-five exit multiple.
    states = [(0.4, 0.28, 38), (0.5, 0.18, 28), (0.1, 0.08, 20)]
    projected = sum(w * 2.63 * (1 + g) for w, g, _ in states)
    ray = sum(w * 131.37 * ((2.63 * (1 + g) ** 5 * m) / 131.37) ** 0.2 for w, g, m in states)
    return dict(
        revision=ARCHIVE,
        origin="2025-11-15",
        reported=eps["2026-11-04"],
        pilot=old["eps"]["pilot"],
        existing=projected,
        ray=ray,
        mark=old["mark"],
        close=quotes["2026-11-13"],
    )


def sensitivities(p: Row, levels: list[Row], quote: float) -> list[Row]:
    tests = []
    for discount in (8, 9, 10, 11, 12):
        for reinvest in (15, 25, 40):
            rate, roic = discount / 100, reinvest / 100
            marks = model.valuation(p, levels, rate, roic)
            exit_value = marks[-1]["value"]
            tests.append(
                dict(
                    rate=discount,
                    roic=reinvest,
                    multiple=model.terminal_factor(rate, model.GROWTH, roic),
                    implied=model.reverse(p, levels, quote, 0.12, rate, roic),
                    values=[m["value"] for m in marks],
                    entry=exit_value / 1.12**7,
                    benchmark=exit_value / 1.065**7,
                )
            )
    return tests


def evaluate(rows: list[Row], history: Row) -> Row:
    issued = forecast(rows)
    scores = resolve(rows, issued)
    results = {}
    eps = history["eps"]
    for s in scores:
        s["reportedEps"] = eps[s["settled"]]
    for h in (1, 2):
        group = [s for s in scores if s["horizon"] == h]
        results[str(h)] = dict(
            all=summary(group),
            december=summary([r for r in group if r["end"].endswith("12-31")]),
            recent=summary(group[-(len(group) // 2) :]),
        )
    last = rows[-1]
    p = model.packet(rows[-20:], last["filed"])
    levels = model.path(model.operating(p))
    quote = history["closes"]["2026-12-28"]
    require(quote == 234.69 and last["end"] == "2026-09-30", "ANET snapshot mismatch")
    return dict(
        tests=sensitivities(p, levels, quote),
        issued=issued,
        scores=scores,
        results=results,
        archive=archived(issued, history),
        asOf="2026-12-28",
        filed=last["filed"],
        price=quote,
        marks=model.valuation(p, levels),
        shares=last["shares"],
        implied=model.reverse(p, levels, quote, 0.12),
        prices=[list(pair) for pair in history["closes"].items()],
    )


def write_report(report: Row, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(report, allow_nan=False).replace("<", r"\u003c")
    template = Path(__file__).with_name("anet_pilot.html").read_text()
    (directory / "study.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (directory / "index.html").write_text(template.replace("PILOT_DATA", raw))


def main() -> None:
    directory = ROOT / "scratch/anet-pilot"
    history = market()
    report = evaluate(model.quarters(), history)
    write_report(report, directory)
    print("ANET research only", directory / "index.html")
    print(json.dumps(report["results"], indent=2))


if __name__ == "__main__":
    main()
