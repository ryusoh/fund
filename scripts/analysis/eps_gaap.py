"""Capture the explicit Yahoo GAAP series separately from default analyst estimates."""

from calendar import monthrange
from datetime import date, datetime, timedelta, timezone

from scripts.analysis.valuation_consensus import Row, number
from scripts.utils.yf_cache import configure_yfinance_cache

MODULE = "earningsTrendGaap"


def _period(trend: list[Row], table: Row, period: str) -> Row:
    matches = [r for r in trend if r.get("period") == period]
    if len(matches) != 1:
        return {"gap": "missing or duplicate GAAP period"}
    row = matches[0]
    raw = row.get("earningsEstimate") or {}
    values = table.get(period, {})
    if values.get("methodology") != "gaap" or values.get("currency") != raw.get("earningsCurrency"):
        return {"gap": "unverified GAAP series"}
    result = dict(
        fiscalEnd=row.get("endDate"), currency=values["currency"], vendorMethodology="gaap"
    )
    for key, field in (
        ("avg", "epsAvg"),
        ("low", "epsLow"),
        ("high", "epsHigh"),
        ("numberOfAnalysts", "analysts"),
        ("yearAgoEps", "yearAgoEps"),
    ):
        value = (raw.get(key) or {}).get("raw")
        if not number(value) or value != values.get(key):
            return {"gap": f"missing or inconsistent GAAP {key}"}
        result[field] = value
    return result


def capture(symbol: str) -> Row:
    """Take both annual observations from one explicit module request."""
    import yfinance as yf

    try:
        configure_yfinance_cache(yf)
        ticker = yf.Ticker(symbol)
        table = ticker.get_earnings_estimate(methodology="gaap").to_dict("index")
        # defaultMethodology describes the unsuffixed feed, even on a GAAP request.
        # Confirm the requested module's raw dates and numbers against the typed table.
        trend = ticker._analysis._earnings_trend["gaap"]["trend"]
        return dict(
            symbol=symbol,
            asOf=datetime.now(timezone.utc).isoformat(),
            module=MODULE,
            quarter=_period(trend, table, "0q"),
            fy0=_period(trend, table, "0y"),
            fy1=_period(trend, table, "+1y"),
        )
    except Exception as error:
        return {"gap": f"GAAP estimates unavailable ({type(error).__name__})"}


def _base_issue(base: Row, observed: date) -> str | None:
    if (
        not base.get("accession")
        or base.get("concepts", {}).get("eps") != "EarningsPerShareDiluted"
        or base.get("comparativeMismatch")
        or not number(base.get("eps"))
        or not number(base.get("shares"))
        or base["shares"] <= 0
    ):
        return "unverified diluted EPS filing"
    filed = date.fromisoformat(base["filed"])
    if not date.fromisoformat(base["end"]) < filed <= observed or (observed - filed).days > 400:
        return "unmatched filing vintage"
    return None


def _month_end(year: int, month: int) -> date:
    return date(year, month, monthrange(year, month)[1])


def _weekly(label: date, weekday: int, rule: str) -> date:
    days = (label.weekday() - weekday) % 7
    if rule == "nearest" and days > 3:
        days -= 7
    return label - timedelta(days=days)


def calendar_rule(filings: list[Row]) -> str:
    """Require four filed year ends to uniquely identify a recurring weekday convention."""
    if len(filings) < 4:
        return "exact"
    dates = [date.fromisoformat(row["end"]) for row in filings[-4:]]
    if any((b - a).days not in (364, 371) for a, b in zip(dates, dates[1:], strict=False)):
        return "exact"
    last = dates[-1]
    anchor = last - timedelta(days=last.day) if last.day <= 3 else _month_end(last.year, last.month)
    matches = [
        rule
        for rule in ("last", "nearest")
        if all(
            _weekly(_month_end(anchor.year - i, anchor.month), last.weekday(), rule) == end
            for i, end in enumerate(reversed(dates))
        )
    ]
    return matches[0] if len(matches) == 1 else "exact"


def _matches(label: date, end: date, base: date, horizon: int, rule: str) -> bool:
    if rule == "exact":
        return label == end
    anchor = base - timedelta(days=base.day) if base.day <= 3 else base
    nominal = _month_end(anchor.year + horizon, anchor.month)
    return label in (nominal, end) and end == _weekly(nominal, base.weekday(), rule)


def verify(
    feed: Row, symbol: str, base: Row, ends: list[str], horizon: int, today: date, rule: str
) -> str | None:
    """Only still-open fiscal years may become forward benchmarks."""
    issue = chain_issue(feed, symbol, base, ends, horizon, rule)
    if not issue and date.fromisoformat(ends[0]) <= today:
        return "unmatched forward GAAP fiscal end"
    return issue


def chain_issue(
    feed: Row, symbol: str, base: Row, ends: list[str], horizon: int, rule: str
) -> str | None:
    """Check the annual series against the filing, independent of forecast eligibility."""
    if "gap" in feed:
        return str(feed["gap"])
    if feed.get("symbol") != symbol or feed.get("module") != MODULE:
        return "unmatched GAAP source"
    try:
        clock = datetime.fromisoformat(feed["asOf"])
        if clock.tzinfo is None:
            return "missing GAAP timezone"
        observed = clock.astimezone(timezone.utc).date()
        if gap := _base_issue(base, observed):
            return gap
        origin = previous = date.fromisoformat(base["end"])
        prior = base["eps"]
        for i in range(horizon):
            row = feed[f"fy{i}"]
            if "gap" in row:
                return str(row["gap"])
            if row.get("currency") != "USD" or row.get("vendorMethodology") != "gaap":
                return "unmatched GAAP currency or methodology"
            if not all(number(row.get(k)) for k in ("epsLow", "epsHigh", "epsAvg")):
                return "incomplete GAAP range"
            label = date.fromisoformat(row["fiscalEnd"])
            end = date.fromisoformat(ends[i])
            if (
                not _matches(label, end, origin, i + 1, rule)
                or not 350 <= (end - previous).days <= 380
            ):
                return "unmatched forward GAAP fiscal end"
            if (
                not number(row.get("yearAgoEps"))
                or not number(prior)
                or abs(row["yearAgoEps"] - prior) > (0.005000001 if i == 0 else 1e-8)
            ):
                return (
                    "GAAP prior does not match diluted filing"
                    if i == 0
                    else "unmatched GAAP FY1 estimate"
                )
            previous, prior = end, row["epsAvg"]
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        return "incomplete GAAP evidence"
    return None


def calendar(filings: list[Row]) -> list[str]:
    """Project the private monitor calendar only from recurring filed ends."""
    dates = [date.fromisoformat(r["end"]) for r in filings[-4:]]
    last = dates[-1]
    rule = calendar_rule(filings)
    if rule != "exact":
        anchor = last - timedelta(days=last.day) if last.day <= 3 else last
        return [
            str(_weekly(_month_end(anchor.year + i, anchor.month), last.weekday(), rule))
            for i in range(1, 6)
        ]
    if len(dates) < 2 or any(
        d != _month_end(last.year - i, last.month) for i, d in enumerate(reversed(dates))
    ):
        raise ValueError("unconfirmed recurring fiscal calendar")
    return [str(_month_end(last.year + i, last.month)) for i in range(1, 6)]
