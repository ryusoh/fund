"""Validate point-in-time annual analyst exports for private valuation research."""

import json
import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

Row = dict[str, Any]
METRICS = ("revenue", "eps", "fcf", "capex", "ocf", "operatingMargin")
BASIS = "OCF-capex;absolute;diluted-GAAP-EPS"


def number(value: Any) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


def eps_issue(period: Row) -> str | None:
    """Reject impossible estimates even if the other fiscal year has ample coverage."""
    avg = period.get("epsAvg")
    n = period.get("analysts")
    low, high = period.get("epsLow"), period.get("epsHigh")
    if n is not None and (not number(n) or n < 1 or int(n) != n):
        return "invalid EPS analyst count"
    if not number(avg):
        return "invalid EPS mean"
    if low is not None and (not number(low) or low > avg):
        return "EPS mean below range"
    if high is not None and (not number(high) or high < avg):
        return "EPS mean above range"
    return None


def read_export(source: str) -> Row:
    """Read a private JSON export from a file or an HTTPS feed."""
    if source.startswith("https://"):
        response = requests.get(source, timeout=20, allow_redirects=False)
        if response.status_code != 200:
            raise ValueError(f"estimate feed HTTP {response.status_code}")
        data = response.json()
    else:
        data = json.loads(Path(source).read_text())
    if not isinstance(data, dict):
        raise ValueError("expected an annual estimates object")
    return data


def _estimate(metric: str, row: Row) -> Row:
    mean, low, high = (row.get(k, float("nan")) for k in ("mean", "low", "high"))
    count = row.get("analysts")
    if type(count) is not int or count < 1:
        raise ValueError("invalid coverage")
    if not all(map(number, (low, mean, high))) or not low <= mean <= high:
        raise ValueError("invalid estimate range")
    if (metric == "revenue" and low <= 0) or (metric == "capex" and low < 0):
        raise ValueError("invalid revenue or capex sign")
    prior = row.get("mean90dAgo")
    if prior is not None and not number(prior):
        raise ValueError("invalid revision history")
    return dict(
        mean=mean,
        low=low,
        high=high,
        analysts=count,
        spread=high - low,
        revision90d=mean - prior if prior is not None else None,
    )


def _period(row: Row, end: str, issues: list[str]) -> Row:
    estimates: Row = {}
    for key in METRICS:
        item = row.get(key)
        if not isinstance(item, dict):
            issues.append(f"{end} {key} missing")
            continue
        try:
            estimates[key] = _estimate(key, item)
        except ValueError as exc:
            issues.append(f"{end} {key} {exc}")
            continue
        if estimates[key]["analysts"] < 5:
            issues.append(f"{end} {key} thin coverage")
    if {"ocf", "capex", "fcf"} <= estimates.keys():
        implied = estimates["ocf"]["mean"] - estimates["capex"]["mean"]
        reported = estimates["fcf"]["mean"]
        if abs(implied - reported) > 0.1 * max(abs(implied), abs(reported)):
            issues.append(f"{end} fcf inconsistent with ocf less capex")
            del estimates["fcf"]
    return estimates


def validate_export(data: Row, symbol: str, currency: str, ends: list[str], today: date) -> Row:
    """Match exact forward fiscal ends. Never fill absent forecasts."""
    for key, expected in dict(symbol=symbol, currency=currency, basis=BASIS).items():
        if data.get(key) != expected:
            raise ValueError(f"unmatched {key}")
    if not isinstance(data.get("provider"), str) or not data["provider"].strip():
        raise ValueError("missing provider")
    as_of = date.fromisoformat(str(data.get("asOf")))
    if not 0 <= (today - as_of).days <= 45:
        raise ValueError("stale or future consensus")
    dates = [date.fromisoformat(end) for end in ends]
    if (
        len(dates) != 5
        or dates[0] <= today
        or any(not 350 <= (b - a).days <= 380 for a, b in zip(dates, dates[1:], strict=False))
    ):
        raise ValueError("expected five consecutive forward fiscal years")
    rows = data.get("periods")
    if not isinstance(rows, dict) or not rows.keys() <= set(ends):
        raise ValueError("unexpected fiscal period")
    issues: list[str] = []
    periods = {}
    for end in ends:
        row = rows.get(end, {})
        if not isinstance(row, dict):
            raise ValueError("invalid fiscal row")
        periods[end] = _period(row, end, issues)
    return dict(provider=data["provider"], asOf=as_of.isoformat(), periods=periods, issues=issues)


def _amount(cell: str) -> float | None:
    units = {"T": 1e12, "B": 1e9, "M": 1e6, "K": 1e3}
    if cell[-1:] not in units:
        return None
    try:
        value = float(cell[:-1].replace(",", "")) * units[cell[-1]]
    except ValueError:
        return None
    return value if number(value) else None


def public_forecast(symbol: str, ends: list[str], today: date) -> Row:
    """Collect visible projections only. No metric-specific coverage is assumed."""

    if not re.fullmatch("[A-Z]{1,6}", symbol):
        raise ValueError("unsupported US ticker")
    source = f"https://stockanalysis.com/stocks/{symbol.lower()}/forecast/"
    page = requests.get(source, timeout=15, allow_redirects=False)
    if page.status_code != 200:
        raise ValueError(f"public forecast HTTP {page.status_code}")
    soup = BeautifulSoup(page.content, "html.parser")
    if (
        not soup.title
        or f"({symbol})" not in soup.title.text
        or "USD" not in soup.get_text(" ", strip=True).split("Financial Forecast")[0]
    ):
        raise ValueError("unverified ticker or currency")
    tables = [
        t for t in soup.select("table") if "Free Cash Flow" in t.text and "Fiscal Year" in t.text
    ]
    if len(tables) != 1:
        raise ValueError("missing annual forecast table")
    rows = {}
    for tr in tables[0].select("tr"):
        cells = [x.get_text(strip=True) for x in tr.select("th,td")]
        if cells:
            rows[cells[0]] = cells[1:]
    periods = {}
    for i, period in enumerate(rows.get("Fiscal Year", [])):
        if not period.endswith("E"):
            continue
        end = datetime.strptime(rows["Period Ending"][i], "%b %d, %Y").date().isoformat()
        if end not in ends:
            continue
        values = {
            field: _amount(rows[key][i])
            for field, key in (
                ("fcf", "Free Cash Flow"),
                ("revenue", "Revenue"),
                ("ebit", "Operating Income"),
            )
            if key in rows
        }
        periods[end] = {k: v for k, v in values.items() if v is not None}
    return dict(
        source=source,
        observed=today.isoformat(),
        periods=periods,
        limitation="Provider vintage, FCF definition and metric coverage unverified",
    )


def revenue_proxy(consensus: Row, history: Row) -> list[Row]:
    """Check both Yahoo sales growth bases before modeling cash conversion."""
    sales = history["base"]["revenue"]
    rates = history["assumptions"]
    path = []
    for i, year in enumerate(history["path"]):
        source = "historical growth"
        if i < 2:
            estimate = consensus.get(f"fy{i}") or {}
            amount = estimate.get("revAvg")
            count = estimate.get("revAnalysts")
            growth = estimate.get("revGrowth")
            if not (
                amount is not None
                and number(amount)
                and amount > 0
                and type(count) is int
                and count >= 5
                and number(growth)
            ):
                return []
            if abs(amount / sales - 1 - growth) > 0.02:
                return []
            sales = amount
            source = f"Yahoo FY{i} sales"
        else:
            sales *= 1 + rates["growth"]
        path.append(
            dict(
                revenue=sales,
                shares=year["shares"],
                fcf=sales * rates["cashMargin"],
                salesSource=source,
            )
        )
    return path


def public_annual(root: Path, symbol: str, ends: list[str], today: date) -> Row | None:
    """Read a dated public research extract with fiscal-year labels only."""
    for path in sorted((root / "public").glob("????-??-??.json"), reverse=True):
        if not 0 <= (today - date.fromisoformat(path.stem)).days <= 7:
            continue
        item = read_export(str(path)).get(symbol)
        if item is None:
            continue
        if (
            item.get("symbol") != symbol
            or item.get("currency") != "USD"
            or item.get("observed") != path.stem
            or not str(item.get("source")).startswith("https://")
        ):
            raise ValueError("invalid public record")
        values = []
        for end in ends:
            row = item["years"].get(end[:4], {})
            if not all(number(v) for v in row.values()) or set(row) - {
                "fcf",
                "revenue",
                "ocf",
                "ebit",
            }:
                raise ValueError("invalid public metric")
            values.append(row)
        return dict(source=item["source"], observed=path.stem, rows=values)
    return None
