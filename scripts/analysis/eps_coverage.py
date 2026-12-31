"""Dated private EPS targets. A pending year is never a forward registration."""

from datetime import date, timedelta
from pathlib import Path

from scripts.analysis import eps_gaap, eps_growth, eps_shadow
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.valuation_consensus import Row, eps_issue, number
from scripts.utils import strict_json


def alternative(root: Path, symbol: str) -> Row | None:
    """Freeze only annual EPS fields from a privately supplied secondary export."""
    path = root / ".agents/state/valuation_gaap" / f"{symbol}.json"
    try:
        raw = strict_json.loads(path.read_text())
        result = {
            key: raw[key]
            for key in ("symbol", "currency", "basis", "provider", "asOf", "source", "prior")
        }
        result["periods"] = {
            end: {"eps": row["eps"]} for end, row in raw["periods"].items() if "eps" in row
        }
        return result
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {"gap": "invalid secondary export"}


def _nine_months(facts: Row, end: date, today: date) -> Row:
    """Require one current nine-month diluted USD EPS observation in the Q3 10-Q."""
    tree = facts["facts"]["us-gaap"]
    observations = {
        (row["accn"], row["filed"], row["val"])
        for row in sec._concept_unit_entries(tree, "EarningsPerShareDiluted", ("USD/shares",))
        if row.get("form") == "10-Q"
        and row.get("fp") == "Q3"
        and row.get("start") == str(date(end.year, 1, 1))
        and row.get("end") == str(date(end.year, 9, 30))
        and row.get("accn")
        and number(row.get("val"))
        and end - timedelta(days=92) < date.fromisoformat(row["filed"]) <= end
        and 0 <= (today - date.fromisoformat(row["filed"])).days <= 120
    }
    if len(observations) != 1:
        raise ValueError("missing or ambiguous nine-month filing")
    accession, filed, eps = observations.pop()
    return dict(accession=accession, filed=filed, eps=eps, end=str(date(end.year, 9, 30)))


async def _pending_status(cik: str, symbol: str, base: Row, nine: Row, today: date) -> None:
    downloader = sec.SecDownloader(sec._resolve_workspace(None))
    try:
        data = await downloader.fetch_submissions(cik)
    finally:
        await downloader.close()
    if data["cik"] != cik or symbol not in data["tickers"] or data["fiscalYearEnd"] != "1231":
        raise ValueError("unconfirmed issuer or fiscal year")
    recent = data["filings"]["recent"]
    expected = {
        (r["accession"], r["filed"], r["end"], form) for r, form in ((nine, "10-Q"), (base, "10-K"))
    }
    for acc, stamp, report_end, form, items in zip(
        recent["accessionNumber"],
        recent["filingDate"],
        recent["reportDate"],
        recent["form"],
        recent["items"],
        strict=True,
    ):
        if date.fromisoformat(stamp) > today:
            raise ValueError("future SEC submission")
        expected.discard((acc, stamp, report_end, form))
        if stamp > nine["filed"] and (
            form.startswith(("10-K", "10-Q"))
            or (form.startswith("8-K") and ("2.02" in items or not items))
        ):
            raise ValueError("subsequent results or filing change")
    if expected:
        raise ValueError("unmatched SEC accession")


async def _pending(
    symbol: str, feed: Row, filings: list[Row], facts: Row, ends: list[str], today: date
) -> tuple[list[Row], Row]:
    """Cross-check the unreported full year without manufacturing an annual estimate."""
    end = date.fromisoformat(ends[0])
    if (end.month, end.day) != (12, 31) or not 0 <= (today - end).days <= 45:
        raise ValueError("outside the calendar-year results window")
    if issue := eps_gaap.chain_issue(feed, symbol, filings[-1], ends, 2, "exact"):
        raise ValueError(issue)
    splits = sec._split_events(symbol)
    quotes = []
    for stamp in ends[:2]:
        quote = eps_shadow._yahoo(feed, stamp, today)
        eps_shadow._apply_basis(quote, stamp, {}, splits, today)
        if "gap" in quote:
            raise ValueError(quote["gap"])
        quotes.append(dict(quote, end=stamp, provider="Yahoo Finance (GAAP)"))
    nine = _nine_months(facts, end, today)
    q = feed["quarter"]
    if (
        q.get("fiscalEnd") != ends[0]
        or q.get("currency") != "USD"
        or q.get("vendorMethodology") != "gaap"
        or eps_issue(q)
        or (q.get("analysts") or 0) < 5
        or not number(q.get("epsLow"))
        or not number(q.get("epsHigh"))
        or any(str(d) >= nine["filed"] and d <= today for d, _ in splits)
    ):
        raise ValueError("unverified Q4 estimate or share basis")
    implied = quotes[0]["benchmark"] - nine["eps"]
    if not q["epsLow"] <= implied <= q["epsHigh"]:
        raise ValueError("annual consensus inconsistent with Q4 range")
    cik = str(facts["cik"]).zfill(10)
    await _pending_status(cik, symbol, filings[-1], nine, today)
    return quotes, dict(cik=cik, nineMonths=nine, impliedQuarter=implied, checked=str(today))


def ads_check(symbol: str, feed: Row, facts: Row, today: date) -> Row:
    """Match the local 20-F independently of the USD operating history. Never convert FX."""
    row = feed.get("fy0", {})
    currency = row.get("currency")
    target = sec._parse_iso_day(row.get("fiscalEnd"))
    gap = {"gap": "unmatched ADS filing"}
    if not target or not number(row.get("yearAgoEps")):
        return gap
    observations = set()
    tree = facts.get("facts", {}).get("us-gaap", {})
    for fact in sec._concept_unit_entries(tree, "EarningsPerShareDiluted", (f"{currency}/shares",)):
        start, end, filed = (sec._parse_iso_day(fact.get(k)) for k in ("start", "end", "filed"))
        if (
            fact.get("form") == "20-F"
            and start
            and end
            and filed
            and 350 <= (end - start).days <= 380
            and 350 <= (target - end).days <= 380
            and 0 < (filed - end).days <= 180
            and 0 <= (today - filed).days <= 400
        ):
            if not fact.get("accn") or not number(fact.get("val")):
                return gap
            observations.add((start, end, str(filed), fact["accn"], fact["val"]))
    if len(observations) != 1:
        return gap
    _, _, stamp, accession, ordinary = observations.pop()
    ratio = sec._ordinary_per_ads(symbol, stamp)
    listed = ordinary * ratio
    return dict(
        gap=(
            "ADS prior mismatch"
            if abs(listed - row["yearAgoEps"]) > 0.005000001
            else "require USD listed-share history"
        ),
        currency=currency,
        ordinaryPerADS=ratio,
        filedPriorPerADS=listed,
        providerPrior=row["yearAgoEps"],
        accession=accession,
    )


async def monitor(
    symbol: str, feed: Row, rows: list[Row], facts: Row, today: date, config: Row
) -> Row:
    """Give the daily reviewer dated targets without touching the forecast archive."""
    if symbol in sec.ADS_RATIOS:
        return ads_check(symbol, feed, facts, today)
    filings = anchors._window(rows, today)[::-1]
    ends = eps_gaap.calendar(filings)
    prefs = config["model"]["preferences"]
    if (
        prefs.get("fiscalEnds", ends)[:5] != ends
        or config["symbol"] != symbol
        or config["market"]["currency"] != "USD"
    ):
        raise ValueError("unmatched registered fiscal calendar or listing")
    evidence: Row = {}
    if date.fromisoformat(ends[0]) <= today:
        quotes, evidence = await _pending(symbol, feed, filings, facts, ends, today)
    else:
        quotes = eps_shadow.benchmarks(
            symbol, {}, None, dict(ends=ends), today, gaap=feed, filings=filings
        )
        for quote in quotes:
            if "gap" in quote:
                return dict(gap=quote["directGaapGap"], quotes=quotes)
    plan = eps_growth.policy(quotes, filings, financial=anchors.financial(config, {}))
    if "gap" in plan:
        return plan
    levels = [r["benchmark"] for r in quotes] + [eps_growth.default(plan, h)[0] for h in (3, 4, 5)]
    return dict(
        status="pendingResults" if evidence else "forward",
        issued=str(today),
        calendar=ends,
        provider=quotes[0]["provider"],
        observed=quotes[0]["asOf"],
        analysts=[q["analysts"] for q in quotes],
        baseAccession=filings[-1]["accession"],
        interim=evidence,
        growth=plan,
        usdEps=dict(zip(ends, levels, strict=True)),
    )
