"""SEC EDGAR XBRL fundamentals: point-in-time TTM EPS, owner earnings & multiple bands.

Extracts filing-date-stamped TTM diluted EPS, annual
FCF / SBC-adjusted FCF / diluted share-count drift, 0-100 fundamental stability
scores, and historical P/E distribution bands from SEC EDGAR ``companyfacts``
JSON. Live fetches are strictly fail-open when ``SEC_USER_AGENT`` is unset or
the ticker is a non-reporting instrument (e.g. ETFs such as ``VT``).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import math
import os
import re
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any, NamedTuple

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.kelly_math import is_finite_number
from scripts.analysis.research_conditions import CashPeriod
from scripts.filings.contracts.env_keys import SEC_USER_AGENT_ENV
from scripts.filings.fins.downloaders.sec_downloader import SecDownloader

EDGAR_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
EDGAR_SKIP_TICKERS: frozenset[str] = frozenset({"VT"})

ANNUAL_FORMS: frozenset[str] = frozenset({"10-K", "20-F"})
QUARTERLY_FORMS: frozenset[str] = frozenset({"10-K", "10-Q", "20-F"})

EPS_CONCEPTS: tuple[str, ...] = ("EarningsPerShareDiluted", "EarningsPerShareBasic")
REVENUE_CONCEPTS: tuple[str, ...] = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
)
NET_INCOME_CONCEPTS: tuple[str, ...] = ("NetIncomeLoss",)
OCF_CONCEPTS: tuple[str, ...] = ("NetCashProvidedByUsedInOperatingActivities",)
CAPEX_CONCEPTS: tuple[str, ...] = (
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
    "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
)
SBC_CONCEPTS: tuple[str, ...] = (
    "ShareBasedCompensation",
    "AllocatedShareBasedCompensationExpense",
)
SHARES_CONCEPTS: tuple[str, ...] = ("WeightedAverageNumberOfDilutedSharesOutstanding",)


def _parse_iso_day(raw: Any) -> date | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _to_finite(raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    val = float(raw)
    return val if math.isfinite(val) else None


def _resolve_workspace(override: Path | None = None) -> Path:
    if override is not None:
        override.mkdir(parents=True, exist_ok=True)
        return override
    env_path = os.environ.get("FILINGS_WORKSPACE")
    if env_path:
        path = Path(env_path)
        path.mkdir(parents=True, exist_ok=True)
        return path
    default_cache = Path.home() / ".cache" / "filings"
    default_cache.mkdir(parents=True, exist_ok=True)
    return default_cache


def _fact_entries(
    companyfacts: dict[str, Any],
    concepts: tuple[str, ...],
    unit_keys: tuple[str, ...],
) -> list[dict[str, Any]]:
    us_gaap = (companyfacts.get("facts") or {}).get("us-gaap") or {}
    if not isinstance(us_gaap, dict):
        return []
    for concept in concepts:
        block = us_gaap.get(concept)
        if not isinstance(block, dict):
            continue
        units = block.get("units") or {}
        if not isinstance(units, dict):
            continue
        for unit_key in unit_keys:
            entries = units.get(unit_key)
            if isinstance(entries, list) and entries:
                return [item for item in entries if isinstance(item, dict)]
    return []


def _parse_period_entries(
    entries: list[dict[str, Any]],
    *,
    allowed_forms: frozenset[str],
    min_days: int,
    max_days: int,
    key_by_start_end: bool = False,
) -> list[dict[str, Any]]:
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for item in entries:
        form = str(item.get("form") or "").strip().upper()
        if form not in allowed_forms:
            continue
        start_d = _parse_iso_day(item.get("start"))
        end_d = _parse_iso_day(item.get("end"))
        filed_d = _parse_iso_day(item.get("filed"))
        val = _to_finite(item.get("val"))
        if start_d is None or end_d is None or filed_d is None or val is None:
            continue
        span_days = (end_d - start_d).days
        if not (min_days <= span_days <= max_days):
            continue
        start_key = start_d.isoformat()
        end_key = end_d.isoformat()
        filed_key = filed_d.isoformat()
        key = (start_key, end_key) if key_by_start_end else ("", end_key)
        prev = by_key.get(key)
        if prev is None:
            by_key[key] = {
                "start": start_key,
                "end": end_key,
                "filed": filed_key,
                "_latestFiled": filed_key,
                "origVal": val,
                "origForm": form,
                "val": val,
                "form": form,
                "_startDate": start_d,
                "_endDate": end_d,
                "_spanDays": span_days,
            }
            continue
        # Preserve earliest filing date/value for PIT timing, and latest value for split-adjusted consistency.
        if filed_key < prev["filed"]:
            prev["filed"] = filed_key
            prev["origVal"] = val
            prev["origForm"] = form
        if filed_key >= prev["_latestFiled"]:
            prev["_latestFiled"] = filed_key
            prev["val"] = val
            prev["form"] = form
    return sorted(by_key.values(), key=lambda row: (row["end"], row["_spanDays"]))


def _dedup_by_filed(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_filed: dict[str, dict[str, Any]] = {}
    for pt in points:
        filed_key = pt["d"]
        prev = by_filed.get(filed_key)
        if prev is None or pt["end"] >= prev["end"]:
            by_filed[filed_key] = pt
    return sorted(by_filed.values(), key=lambda row: row["d"])


SPLITS_PATH = Path(__file__).resolve().parents[2] / "data" / "split_history.csv"


# First split-adjusted trading dates for issuer EPS outside the portfolio ledger.
# https://www.sec.gov/Archives/edgar/data/1288776/000128877614000040/goog10-qq12014.htm
# https://abc.xyz/investor/faqs-and-general-information/default.aspx
# https://investors.broadcom.com/static-files/e90fe911-25c9-47eb-afbe-8e763b71eb64
_ALPHABET_SPLITS = ((date(2014, 4, 3), 2.0), (date(2022, 7, 18), 20.0))
_ISSUER_SPLITS = {
    "GOOG": _ALPHABET_SPLITS,
    "GOOGL": _ALPHABET_SPLITS,
    "AVGO": ((date(2024, 7, 15), 10.0),),
    # https://www.sec.gov/Archives/edgar/data/1018724/000110465922065872/tm2215904d1_8k.htm
    "AMZN": ((date(2022, 6, 6), 20.0),),
    # https://investor.salesforce.com/news/news-details/2013/Salesforcecom-Announces-Four-for-One-Stock-Split/default.aspx
    "CRM": ((date(2013, 4, 18), 4.0),),
    # https://www.sec.gov/Archives/edgar/data/707549/000070754924000123/lrcx-20241002.htm
    "LRCX": ((date(2024, 10, 3), 10.0),),
    # https://www.sec.gov/Archives/edgar/data/1065280/000106528015000027/a991pressreleaseforstocksp.htm
    # https://ir.netflix.net/investor-news-and-events/financial-releases/press-release-details/2025/Netflix-Announces-Ten-For-One-Stock-Split/default.aspx
    "NFLX": ((date(2015, 7, 15), 7.0), (date(2025, 11, 17), 10.0)),
    # TJX lists payment dates. Use the following trading sessions.
    # https://investor.tjx.com/investors/tjx-stock/stock-split-history
    "TJX": ((date(2012, 2, 3), 2.0), (date(2018, 11, 7), 2.0)),
    # https://www.up.com/cs/groups/public/%40uprr/%40investor/documents/investordocuments/pdf_up_invest_split-letter.pdf
    # https://stockanalysis.com/stocks/unp/statistics/
    "UNP": ((date(2014, 6, 9), 2.0),),
}


def _split_events(symbol: str) -> list[tuple[date, float]]:
    """Only documented corporate actions can change the original EPS share basis."""
    events: dict[date, float] = {}
    with SPLITS_PATH.open(encoding="utf-8", newline="") as handle:
        for item in csv.DictReader(handle):
            if item["Symbol"].strip().upper() != symbol:
                continue
            effective = date.fromisoformat(item["Split Date"])
            multiplier = float(item["Split Multiplier"])
            if not math.isfinite(multiplier) or multiplier <= 0 or effective in events:
                raise ValueError(f"Invalid split ledger for {symbol} on {effective}")
            if effective <= date.today():
                events[effective] = multiplier
    for effective, multiplier in _ISSUER_SPLITS.get(symbol, ()):
        if effective <= date.today() and events.setdefault(effective, multiplier) != multiplier:
            raise ValueError(f"Conflicting split for {symbol} on {effective}")
    return sorted(events.items())


# Ordinary shares per US depositary share for the US-GAAP 20-F feeds.
# The CNY/USD reporting currency is independent of the traded share unit.
ADS_RATIOS = {
    # https://www.sec.gov/Archives/edgar/data/1737806/000110465926050727/pdd-20251231x20f.htm
    "PDD": 4.0,
    # https://www.sec.gov/Archives/edgar/data/1549802/000119312524099869/d573654d20f.htm
    "JD": 2.0,
    # https://www.sec.gov/Archives/edgar/data/1791706/000110465926041705/R1.htm
    "LI": 2.0,
    # https://www.sec.gov/Archives/edgar/data/1810997/000119312526117623/d270013dex991.htm
    "XPEV": 2.0,
    # https://www.sec.gov/Archives/edgar/data/1577552/000095017024063767/baba-ex2_18.htm
    "BABA": 8.0,
    # https://www.sec.gov/Archives/edgar/data/1329099/000119312521062361/d215876d6k.htm
    "BIDU": 8.0,
}


def _ordinary_per_ads(symbol: str, filed: str) -> float:
    """BABA and BIDU subdivided ordinary shares while keeping each ADS intact."""
    if symbol == "BABA" and filed < "2019-07-30":
        return 1.0
    if symbol == "BIDU" and filed < "2021-03-01":
        return 0.1
    return ADS_RATIOS.get(symbol, 1.0)


def _apply_split_adjustments(
    rows: list[dict[str, Any]], split_events: list[tuple[date, float]], symbol: str = ""
) -> None:
    """Normalize first-filed values only, without backdating later accounting revisions."""
    for row in rows:
        filed = date.fromisoformat(row["filed"])
        factor = math.prod(
            multiplier for effective, multiplier in split_events if filed < effective
        )
        ratio = _ordinary_per_ads(symbol, row["filed"]) if row["origForm"] == "20-F" else 1.0
        row["val"] = row["origVal"] * ratio / factor
        row["form"] = row["origForm"]


def _build_ytd_ttm_eps(
    annuals: list[dict[str, Any]], ytd_rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_end: dict[str, dict[str, Any]] = {}
    for ann in annuals:
        by_end[ann["end"]] = {
            "d": ann["filed"],
            "v": round(float(ann["val"]), 4),
            "end": ann["end"],
            "form": ann["form"],
        }

    for curr in ytd_rows:
        ann_prev = next(
            (
                ann
                for ann in reversed(annuals)
                if abs((curr["_startDate"] - ann["_endDate"]).days - 1) <= 5
            ),
            None,
        )
        if ann_prev is None:
            continue
        ytd_prev = next(
            (
                row
                for row in ytd_rows
                if abs((row["_startDate"] - ann_prev["_startDate"]).days) <= 5
                and abs(row["_spanDays"] - curr["_spanDays"]) <= 10
            ),
            None,
        )
        if ytd_prev is None:
            continue
        ttm_val = float(ann_prev["val"]) + float(curr["val"]) - float(ytd_prev["val"])
        by_end[curr["end"]] = {
            "d": max(curr["filed"], ann_prev["filed"], ytd_prev["filed"]),
            "v": round(ttm_val, 4),
            "end": curr["end"],
            "form": curr["form"],
        }
    return list(by_end.values())


def _build_quarterly_ttm_eps(quarters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for idx in range(3, len(quarters)):
        window = quarters[idx - 3 : idx + 1]
        total_span = (window[-1]["_endDate"] - window[0]["_startDate"]).days
        if total_span > 385:
            continue
        ttm_val = sum(float(q["val"]) for q in window)
        filed_date = max(str(q["filed"]) for q in window)
        points.append(
            {
                "d": filed_date,
                "v": round(ttm_val, 4),
                "end": window[-1]["end"],
                "form": window[-1]["form"],
            }
        )
    return points


def extract_pit_ttm_eps(
    companyfacts: dict[str, Any],
    *,
    split_events: list[tuple[date, float]] | None = None,
    symbol: str = "",
) -> list[dict[str, Any]]:
    """Build split-adjusted, filing-date-stamped TTM diluted EPS from companyfacts."""
    entries = _fact_entries(companyfacts, EPS_CONCEPTS, ("USD/shares",))
    if not entries:
        return []

    annuals = _parse_period_entries(entries, allowed_forms=ANNUAL_FORMS, min_days=350, max_days=380)
    ytd_rows = _parse_period_entries(
        entries,
        allowed_forms=QUARTERLY_FORMS,
        min_days=75,
        max_days=290,
        key_by_start_end=True,
    )
    quarters = _parse_period_entries(
        entries, allowed_forms=QUARTERLY_FORMS, min_days=75, max_days=105
    )

    split_events = split_events or []
    for rows in (annuals, ytd_rows, quarters):
        _apply_split_adjustments(rows, split_events, symbol)

    merged_by_end: dict[str, dict[str, Any]] = {}
    for pt in _build_quarterly_ttm_eps(quarters):
        merged_by_end[pt["end"]] = pt
    for pt in _build_ytd_ttm_eps(annuals, ytd_rows):
        merged_by_end[pt["end"]] = pt

    return _dedup_by_filed(list(merged_by_end.values()))


def _stability_score(values: list[float]) -> float | None:
    if len(values) < 3:
        return None
    mean_val = statistics.mean(values)
    if abs(mean_val) <= 1e-9:
        return None
    stdev_val = statistics.stdev(values)
    raw_score = 100.0 * (1.0 - (stdev_val / abs(mean_val)))
    return round(max(0.0, min(100.0, raw_score)), 1)


def _concept_unit_entries(
    us_gaap: dict[str, Any], concept: str, unit_keys: tuple[str, ...]
) -> list[dict[str, Any]]:
    block = us_gaap.get(concept)
    if not isinstance(block, dict):
        return []
    units = block.get("units") or {}
    if not isinstance(units, dict):
        return []
    for unit_key in unit_keys:
        entries = units.get(unit_key)
        if isinstance(entries, list) and entries:
            return [item for item in entries if isinstance(item, dict)]
    return []


def _extract_period_series_merged(
    companyfacts: dict[str, Any],
    concepts: tuple[str, ...],
    unit_keys: tuple[str, ...],
    *,
    allowed_forms: frozenset[str],
    min_days: int,
    max_days: int,
    key_by_start_end: bool = False,
) -> list[dict[str, Any]]:
    us_gaap = (companyfacts.get("facts") or {}).get("us-gaap") or {}
    if not isinstance(us_gaap, dict):
        return []
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for concept in concepts:
        entries = _concept_unit_entries(us_gaap, concept, unit_keys)
        if not entries:
            continue
        parsed = _parse_period_entries(
            entries,
            allowed_forms=allowed_forms,
            min_days=min_days,
            max_days=max_days,
            key_by_start_end=key_by_start_end,
        )
        for row in parsed:
            key = (row["start"], row["end"]) if key_by_start_end else ("", row["end"])
            merged.setdefault(key, row)
    return sorted(merged.values(), key=lambda row: (row["end"], row["_spanDays"]))


def _extract_annual_series(
    companyfacts: dict[str, Any],
    concepts: tuple[str, ...],
    unit_keys: tuple[str, ...],
) -> list[dict[str, Any]]:
    parsed = _extract_period_series_merged(
        companyfacts,
        concepts,
        unit_keys,
        allowed_forms=ANNUAL_FORMS,
        min_days=350,
        max_days=380,
    )
    return parsed[-10:]


def _build_ytd_ttm_flow_map(
    annuals: list[dict[str, Any]],
    ytd_rows: list[dict[str, Any]],
    *,
    abs_value: bool = False,
) -> dict[str, float]:
    def _norm(val: Any) -> float:
        num = float(val)
        return abs(num) if abs_value else num

    by_end: dict[str, float] = {ann["end"]: _norm(ann["val"]) for ann in annuals}
    for curr in ytd_rows:
        ann_prev = next(
            (
                ann
                for ann in reversed(annuals)
                if abs((curr["_startDate"] - ann["_endDate"]).days - 1) <= 5
            ),
            None,
        )
        if ann_prev is None:
            continue
        ytd_prev = next(
            (
                row
                for row in ytd_rows
                if abs((row["_startDate"] - ann_prev["_startDate"]).days) <= 5
                and abs(row["_spanDays"] - curr["_spanDays"]) <= 10
            ),
            None,
        )
        if ytd_prev is None:
            continue
        by_end[curr["end"]] = _norm(ann_prev["val"]) + _norm(curr["val"]) - _norm(ytd_prev["val"])
    return by_end


def _traded_shares(
    row: dict[str, Any], symbol: str, splits: list[tuple[date, float]] | None
) -> float:
    """Share-count series use the last reported comparative, unlike first-filed EPS."""
    shares = float(row["val"])
    if symbol in ADS_RATIOS and row["form"] == "20-F":
        shares /= _ordinary_per_ads(symbol, row["_latestFiled"])
    if splits:
        filed = date.fromisoformat(row["_latestFiled"])
        shares *= math.prod(factor for day, factor in splits if filed < day)
    return shares


def _extract_latest_shares_map(
    companyfacts: dict[str, Any], symbol: str = "", splits: list[tuple[date, float]] | None = None
) -> dict[str, float]:
    rows = _extract_period_series_merged(
        companyfacts,
        SHARES_CONCEPTS,
        ("shares",),
        allowed_forms=QUARTERLY_FORMS,
        min_days=75,
        max_days=380,
        key_by_start_end=True,
    )
    by_end: dict[str, tuple[int, float]] = {}
    for row in rows:
        end_key = str(row["end"])
        span = int(row["_spanDays"])
        val = _traded_shares(row, symbol, splits)
        prev = by_end.get(end_key)
        if prev is None or span > prev[0]:
            by_end[end_key] = (span, val)
    return {end_key: val for end_key, (_span, val) in by_end.items()}


def _extract_ttm_flow_map(
    companyfacts: dict[str, Any],
    concepts: tuple[str, ...],
    annuals: list[dict[str, Any]],
    *,
    abs_value: bool = False,
) -> dict[str, float]:
    ytd_rows = _extract_period_series_merged(
        companyfacts,
        concepts,
        ("USD",),
        allowed_forms=QUARTERLY_FORMS,
        min_days=75,
        max_days=290,
        key_by_start_end=True,
    )
    return _build_ytd_ttm_flow_map(annuals, ytd_rows, abs_value=abs_value)


def _rescale_share_unit_outlier(val: float, median_val: float) -> float:
    """Normalize 1,000x / 1,000,000x XBRL unit-scale typos against the series median."""
    if val <= 0 or median_val <= 0:
        return val
    for factor in (1e3, 1e6):
        if 0.5 <= (val * factor) / median_val <= 2.0:
            return val * factor
        if 0.5 <= (val / factor) / median_val <= 2.0:
            return val / factor
    return val


def _compute_share_cagr_3y(
    shares_series: list[dict[str, Any]],
    symbol: str = "",
    splits: list[tuple[date, float]] | None = None,
) -> float | None:
    if len(shares_series) < 2:
        return None
    subset = shares_series[-4:]
    raw_vals = [_traded_shares(row, symbol, splits) for row in subset]
    if len(raw_vals) >= 3:
        median_val = statistics.median(raw_vals)
        start_val = _rescale_share_unit_outlier(raw_vals[0], median_val)
        end_val = _rescale_share_unit_outlier(raw_vals[-1], median_val)
    else:
        start_val = raw_vals[0]
        end_val = raw_vals[-1]
    if start_val <= 0 or end_val <= 0:
        return None
    years = max(1, len(subset) - 1)
    return round(float((end_val / start_val) ** (1.0 / years) - 1.0), 4)


def extract_annual_fundamentals(
    companyfacts: dict[str, Any],
    *,
    symbol: str = "",
    split_events: list[tuple[date, float]] | None = None,
) -> dict[str, Any]:
    """Extract TTM FCF / SBC-adjusted FCF / FCF conversion, annual stability, and dilution."""
    rev_rows = _extract_annual_series(companyfacts, REVENUE_CONCEPTS, ("USD",))
    ni_rows = _extract_annual_series(companyfacts, NET_INCOME_CONCEPTS, ("USD",))
    ocf_rows = _extract_annual_series(companyfacts, OCF_CONCEPTS, ("USD",))
    capex_rows = _extract_annual_series(companyfacts, CAPEX_CONCEPTS, ("USD",))
    sbc_rows = _extract_annual_series(companyfacts, SBC_CONCEPTS, ("USD",))
    shares_rows = _extract_annual_series(companyfacts, SHARES_CONCEPTS, ("shares",))

    ocf_by_end = {row["end"]: row["val"] for row in ocf_rows}
    capex_by_end = {row["end"]: abs(row["val"]) for row in capex_rows}
    fcf_ends = sorted(set(ocf_by_end) & set(capex_by_end))
    latest_annual_end = max(
        (r["end"] for r in ocf_rows + rev_rows + ni_rows + shares_rows), default=""
    )
    fcf_values = (
        [ocf_by_end[end] - capex_by_end[end] for end in fcf_ends]
        if fcf_ends and fcf_ends[-1] == latest_annual_end
        else []
    )

    ocf_ttm = _extract_ttm_flow_map(companyfacts, OCF_CONCEPTS, ocf_rows)
    capex_ttm = _extract_ttm_flow_map(companyfacts, CAPEX_CONCEPTS, capex_rows, abs_value=True)
    sbc_ttm = _extract_ttm_flow_map(companyfacts, SBC_CONCEPTS, sbc_rows, abs_value=True)
    ni_ttm = _extract_ttm_flow_map(companyfacts, NET_INCOME_CONCEPTS, ni_rows)
    shares_map = _extract_latest_shares_map(companyfacts, symbol, split_events)

    ttm_fcf_ends = sorted(set(ocf_ttm) & set(capex_ttm))
    latest_reporting_end = max([latest_annual_end, *ocf_ttm])
    fcf_per_share: float | None = None
    sbc_adj_fcf_per_share: float | None = None
    fcf_conversion: float | None = None
    # The EPS unit check still needs the share count when CapEx is missing.
    ttm_shares = shares_map.get(latest_reporting_end)

    if ttm_fcf_ends and ttm_fcf_ends[-1] == latest_reporting_end:
        latest_end = ttm_fcf_ends[-1]
        latest_fcf = ocf_ttm[latest_end] - capex_ttm[latest_end]
        if ttm_shares is not None and ttm_shares > 0:
            fcf_per_share = round(latest_fcf / ttm_shares, 4)
            if latest_end in sbc_ttm:
                sbc_adj_fcf_per_share = round((latest_fcf - sbc_ttm[latest_end]) / ttm_shares, 4)
        latest_ni = ni_ttm.get(latest_end)
        if latest_ni is not None and latest_ni > 0:
            fcf_conversion = round(latest_fcf / latest_ni, 4)

    return {
        "fcfPerShare": fcf_per_share,
        "sbcAdjustedFcfPerShare": sbc_adj_fcf_per_share,
        "fcfConversion": fcf_conversion,
        "ttmShares": ttm_shares,
        "netShareChange3y": _compute_share_cagr_3y(shares_rows, symbol, split_events),
        "fundamentalStability": {
            "revenue": _stability_score([row["val"] for row in rev_rows]),
            "netIncome": _stability_score([row["val"] for row in ni_rows]),
            "fcf": _stability_score(fcf_values),
        },
    }


def _quantile(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def compute_historical_multiples(
    prices: list[dict[str, Any]], pit_eps: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Compute historical P/E quantiles by joining price closes to step-held PIT EPS."""
    eps_points = sorted(
        (
            (str(item["d"])[:10], float(item["v"]))
            for item in pit_eps
            if isinstance(item, dict)
            and isinstance(item.get("d"), str)
            and _to_finite(item.get("v")) is not None
        ),
        key=lambda pair: pair[0],
    )
    price_points = sorted(
        (
            (str(item["d"])[:10], float(item["c"]))
            for item in prices
            if isinstance(item, dict)
            and isinstance(item.get("d"), str)
            and _to_finite(item.get("c")) is not None
            and float(item["c"]) > 0
        ),
        key=lambda pair: pair[0],
    )
    if not eps_points or not price_points:
        return None

    pe_series: list[float] = []
    eps_idx = 0
    current_eps: float | None = None
    for p_date, close in price_points:
        while eps_idx < len(eps_points) and eps_points[eps_idx][0] <= p_date:
            current_eps = eps_points[eps_idx][1]
            eps_idx += 1
        if current_eps is not None and current_eps > 0:
            pe_series.append(close / current_eps)

    if len(pe_series) < 4 or current_eps is None or current_eps <= 0:
        return None

    latest_pe = pe_series[-1]
    sorted_pe = sorted(pe_series)
    rank_count = sum(1 for val in sorted_pe if val <= latest_pe)
    return {
        "peMedian": round(_quantile(sorted_pe, 0.50), 2),
        "peP25": round(_quantile(sorted_pe, 0.25), 2),
        "peP75": round(_quantile(sorted_pe, 0.75), 2),
        "peP90": round(_quantile(sorted_pe, 0.90), 2),
        "sampleCount": len(sorted_pe),
        "currentPePercentile": round(rank_count / len(sorted_pe), 3),
    }


def _parse_dated_series(rows: list[dict[str, Any]], value_key: str) -> list[tuple[date, float]]:
    parsed: list[tuple[date, float]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        day = _parse_iso_day(item.get("d"))
        val = _to_finite(item.get(value_key))
        if day is not None and val is not None and (value_key == "v" or val > 0):
            parsed.append((day, val))
    parsed.sort(key=lambda pair: pair[0])
    return parsed


def compute_pit_pe_reference_bands(
    prices: list[dict[str, Any]],
    pit_eps: list[dict[str, Any]],
    target_dates: list[str] | None = None,
    *,
    lookback_days: int = 1825,
    min_samples: int = 26,
    min_pe: float = 3.0,
    max_pe: float = 200.0,
) -> list[dict[str, Any]]:
    """Compute strictly backward-looking rolling/expanding P/E reference bands."""
    eps_points = _parse_dated_series(pit_eps, "v")
    price_points = _parse_dated_series(prices, "c")
    if not eps_points or not price_points:
        return []

    target_set: set[date] | None = None
    if target_dates is not None:
        target_set = {parsed for raw in target_dates if (parsed := _parse_iso_day(raw)) is not None}

    observations: list[tuple[date, float, float]] = []
    eps_idx = 0
    current_eps: float | None = None
    for p_date, close in price_points:
        while eps_idx < len(eps_points) and eps_points[eps_idx][0] <= p_date:
            current_eps = eps_points[eps_idx][1]
            eps_idx += 1
        if current_eps is None or current_eps <= 0:
            continue
        pe = close / current_eps
        if min_pe <= pe <= max_pe:
            observations.append((p_date, current_eps, pe))

    bands: list[dict[str, Any]] = []
    for idx, (p_date, curr_eps, _pe) in enumerate(observations):
        if target_set is not None and p_date not in target_set:
            continue
        window_pes = [
            observations[j][2]
            for j in range(idx + 1)
            if (p_date - observations[j][0]).days <= lookback_days
        ]
        if len(window_pes) < min_samples:
            continue
        window_pes.sort()
        p25 = _quantile(window_pes, 0.25)
        med = _quantile(window_pes, 0.50)
        p75 = _quantile(window_pes, 0.75)
        bands.append(
            {
                "d": p_date.isoformat(),
                "p25": round(p25 * curr_eps, 4),
                "median": round(med * curr_eps, 4),
                "p75": round(p75 * curr_eps, 4),
            }
        )
    return bands


async def _fetch_companyfacts(ticker: str, workspace: Path) -> dict[str, Any]:
    downloader = SecDownloader(workspace)
    try:
        normalized = downloader.normalize_ticker(ticker)
        _cik, _name, cik10 = await downloader.resolve_company(normalized)
        return await downloader.fetch_json(EDGAR_COMPANYFACTS_URL.format(cik10=cik10))
    finally:
        await downloader.close()


def _usable_ads_eps(facts: dict[str, Any], points: list[dict[str, Any]]) -> bool:
    """Reject discontinued EPS tags and conflicting currency columns in the same filing."""
    if not points:
        return False
    for concepts, unit in ((OCF_CONCEPTS, "USD"), (SHARES_CONCEPTS, "shares")):
        annual = _extract_annual_series(facts, concepts, (unit,))
        if annual and annual[-1]["end"] > points[-1]["end"]:
            return False

    # Some 20-F USD tags repeat the CNY amount, even reversing the loss sign.
    selected = {(pt["d"], pt["end"]) for pt in points}
    for concept in EPS_CONCEPTS:
        dollars = _fact_entries(facts, (concept,), ("USD/shares",))
        if dollars:
            break

    def key(row: dict[str, Any]) -> tuple[Any, ...]:
        return (row.get("accn"), row.get("start"), row.get("end"), row.get("filed"))

    cny = {
        key(r): _to_finite(r.get("val")) for r in _fact_entries(facts, (concept,), ("CNY/shares",))
    }
    for row in dollars:
        if (row.get("filed"), row.get("end")) not in selected:
            continue
        local = cny.get(key(row))
        usd = _to_finite(row.get("val"))
        if local and usd and (local * usd < 0 or local == usd):
            return False
    return True


class _Period(NamedTuple):
    start: date
    end: date
    filed: date
    accession: str
    form: str


_FLOW_CONCEPTS = {
    "revenue": REVENUE_CONCEPTS,
    "operatingIncome": ("OperatingIncomeLoss",),
    "netIncome": NET_INCOME_CONCEPTS,
    "operatingCashFlow": OCF_CONCEPTS,
    "capex": CAPEX_CONCEPTS,
}
_Cells = dict[_Period, dict[str, set[float | None]]]


def _statement_period(fact: dict[str, Any], through: date) -> _Period | None:
    form, accn = fact.get("form"), fact.get("accn")
    if (
        not isinstance(form, str)
        or form not in QUARTERLY_FORMS
        or not isinstance(accn, str)
        or not accn
    ):
        return None
    start, end, filed = (_parse_iso_day(fact.get(k)) for k in ("start", "end", "filed"))
    if not (start and end and filed and start < end <= filed <= through):
        return None
    days = (end - start).days + 1
    if form in ANNUAL_FORMS:
        if not 350 <= days <= 380:
            return None
    elif not any(abs(days - 91 * q) <= 10 for q in (1, 2, 3)):
        return None
    return _Period(start, end, filed, accn, form)


def _statement_cells(companyfacts: dict[str, Any], through: date) -> _Cells:
    """Keep conflicting values visible and never join different filing accessions."""
    gaap = (companyfacts.get("facts") or {}).get("us-gaap") or {}
    cells: _Cells = {}
    concepts = [c for group in _FLOW_CONCEPTS.values() for c in group]
    for concept in (*concepts, *SHARES_CONCEPTS):
        units = ("shares",) if concept in SHARES_CONCEPTS else ("USD", "CNY")
        for unit in units:
            key = concept if unit != "CNY" else "CNY:" + concept
            for fact in _concept_unit_entries(gaap, concept, (unit,)):
                period = _statement_period(fact, through)
                if period:
                    cells.setdefault(period, {}).setdefault(key, set()).add(
                        _to_finite(fact.get("val"))
                    )
    return cells


def _lookthrough_periods(cells: _Cells, through: date) -> list[_Period]:
    """Use the latest FY or bridge FY and consecutive YTDs from one 10-Q."""
    if not cells:
        return []
    latest = max(p.end for p in cells)
    candidates = [p for p in cells if p.end == latest]
    if len({p.accession for p in candidates}) != 1:
        return []
    current = min(candidates, key=lambda p: p.start)
    if (through - current.filed).days > (400 if current.form == "20-F" else 135):
        return []
    if (current.filed - current.end).days > 180:
        return []
    if current.form in ANNUAL_FORMS:
        return [current]
    annuals = [
        p
        for p in cells
        if p.form == "10-K" and (current.start - p.end).days == 1 and p.filed < current.filed
    ]
    if len(annuals) != 1:
        return []
    annual = annuals[0]
    prior = [
        p
        for p in cells
        if p.start == annual.start
        and p.accession == current.accession
        and p.filed == current.filed
        and p.form == "10-Q"
        and abs((current.end - p.end).days - 365) <= 8
    ]
    return [current, annual, prior[0]] if len(prior) == 1 else []


def _lookthrough_flow(
    cells: _Cells, periods: list[_Period], concepts: tuple[str, ...]
) -> float | None:
    """A flow needs the same USD concept on all legs, with one value per leg."""
    concept = next((c for c in concepts if all(c in cells[p] for p in periods)), None)
    if not concept:
        return None
    amounts: list[float] = []
    for period in periods:
        values = cells[period][concept]
        usd = next(iter(values)) if len(values) == 1 else None
        if usd is None:
            return None
        # A repeated local amount or a reversed sign is not a reliable USD translation.
        local = cells[period].get("CNY:" + concept, set())
        if any(v and (v == usd or v * usd <= 0) for v in local):
            return None
        amounts.append(abs(usd) if concepts == CAPEX_CONCEPTS else usd)
    return _to_finite(amounts[0] if len(amounts) == 1 else amounts[0] + amounts[1] - amounts[2])


def extract_lookthrough(
    companyfacts: dict[str, Any],
    *,
    symbol: str,
    through: date,
    split_events: list[tuple[date, float]],
) -> dict[str, Any] | None:
    """LTM flows and the latest reported YTD/FY diluted count on the traded basis."""
    cells = _statement_cells(companyfacts, through)
    periods = _lookthrough_periods(cells, through)
    if not periods:
        return None
    current = periods[0]
    if (current.form == "20-F") != (symbol in ADS_RATIOS):
        return None
    shares = cells[current].get(SHARES_CONCEPTS[0], set())
    reported = next(iter(shares)) if len(shares) == 1 else None
    if reported is None or reported <= 0:
        return None
    diluted = _traded_shares(
        {"val": reported, "form": current.form, "_latestFiled": current.filed.isoformat()},
        symbol,
        [(d, m) for d, m in split_events if d <= through],
    )
    flows = {
        key: _lookthrough_flow(cells, periods, concepts) for key, concepts in _FLOW_CONCEPTS.items()
    }
    capex, ocf = flows.pop("capex"), flows["operatingCashFlow"]
    if not any(v is not None for v in flows.values()) or not math.isfinite(diluted) or diluted <= 0:
        return None
    flows["freeCashFlow"] = (
        _to_finite(ocf - capex) if ocf is not None and capex is not None and capex >= 0 else None
    )
    start = current.start if len(periods) == 1 else periods[-1].end + timedelta(days=1)
    return {
        "currency": "USD",
        "periodStart": start.isoformat(),
        "periodEnd": current.end.isoformat(),
        "filed": current.filed.isoformat(),
        "dilutedShares": diluted,
        **flows,
    }


CASH_TAGS = {
    "ocf": OCF_CONCEPTS[0],
    "ppe": CAPEX_CONCEPTS[0],
    "withholding": "PaymentsRelatedToTaxWithholdingForShareBasedCompensation",
}


def cash_facts(period_def: CashPeriod, facts: dict[str, Any], today: date) -> dict[str, Any]:
    """Use only USD flows from the same fiscal YTD period and SEC accession."""
    cik, start, end, _ = period_def
    if str(facts.get("cik")) != str(cik):
        return {}
    base: dict[str, Any] = dict(cik=cik, yearEnd=end, annual=False)
    groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    blocks = facts.get("facts")
    gaap = blocks.get("us-gaap") if isinstance(blocks, dict) else None
    if not isinstance(gaap, dict) or not gaap:
        return {}
    for key, tag in CASH_TAGS.items():
        for row in _concept_unit_entries(gaap, tag, ("USD",)):
            filed, period = _parse_iso_day(row.get("filed")), _parse_iso_day(row.get("end"))
            form = row.get("form")
            if not (
                row.get("start") == start
                and filed
                and period
                and str(filed) == row["filed"]
                and str(period) == row["end"]
                and start < str(period) <= end
                and period <= filed <= today
                and form in ("10-Q", "10-K", "10-K/A", "10-Q/A")
            ):
                continue
            group = groups.setdefault((str(period), str(filed), str(row.get("accn")), form), {})
            value = row.get("val")
            if not is_finite_number(value) or abs(value) > 2**53 or (key != "ocf" and value < 0):
                value = None
            group[key] = value if group.get(key, value) == value else None
    if not groups:
        return base
    period_end, stamp, accession, form = latest = max(groups)
    if (
        not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession)
        or sum(k[:2] == latest[:2] for k in groups) != 1
    ):
        return {}
    values = groups[latest]
    base.update(
        start=start,
        end=period_end,
        filed=stamp,
        accession=accession,
        annual=form in ("10-K", "10-K/A") and period_end == end,
        form=form,
        **values,
    )
    for metric in ("fcf", "ownerFcf"):
        if (amount := research_flow(values, metric)) is not None:
            base[metric] = amount
    return base


def research_flow(data: dict[str, Any], metric: str) -> float | None:
    ocf, ppe = data.get("ocf"), data.get("ppe")
    tax = data.get("withholding") if metric == "ownerFcf" else 0
    if (
        is_finite_number(ocf)
        and is_finite_number(ppe)
        and ppe >= 0
        and is_finite_number(tax)
        and tax >= 0
    ):
        return ocf - ppe - tax
    return None


def fetch_xbrl_fundamentals(
    ticker: str, *, workspace: Path | None = None, research_periods: list[CashPeriod] | None = None
) -> dict[str, Any] | None:
    """Fail-open SEC EDGAR XBRL fundamentals bundle for one ticker."""
    sym = ticker.strip().upper()
    if not sym or sym in EDGAR_SKIP_TICKERS:
        return None
    if not os.environ.get(SEC_USER_AGENT_ENV, "").strip():
        logging.warning("Skipping XBRL fundamentals for %s: %s not set.", sym, SEC_USER_AGENT_ENV)
        return None
    try:
        ws = _resolve_workspace(workspace)
        companyfacts = asyncio.run(_fetch_companyfacts(sym, ws))
    except Exception:  # noqa: BLE001 — strictly fail-open for offline/CI resilience
        return None

    if not isinstance(companyfacts, dict):
        return None
    splits = _split_events(sym)
    pit_eps = extract_pit_ttm_eps(companyfacts, split_events=splits, symbol=sym)
    if sym in ADS_RATIOS and not _usable_ads_eps(companyfacts, pit_eps):
        logging.warning("No reliable USD earnings per ADS for %s.", sym)
        pit_eps = []
    annuals = extract_annual_fundamentals(companyfacts, symbol=sym, split_events=splits)
    if sym not in ADS_RATIOS or pit_eps:
        annuals["lookthrough"] = extract_lookthrough(
            companyfacts, symbol=sym, through=date.today(), split_events=splits
        )
    from scripts.analysis.valuation_drivers import statements

    if research_periods:
        annuals["researchCash"] = {
            period.end: cash_facts(period, companyfacts, date.today())
            for period in research_periods
        }

    annuals["firstFilings"] = (
        statements(companyfacts, date.today(), splits) if sym not in ADS_RATIOS else []
    )
    return {
        "symbol": sym,
        "pitEps": pit_eps,
        **annuals,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True, type=str, help="Ticker symbol (e.g. NVDA).")
    parser.add_argument("--workspace", type=Path, default=None, help="Optional filings workspace.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for SEC XBRL fundamentals inspection."""
    args = _build_parser().parse_args(argv)
    sym = args.ticker.strip().upper()
    bundle = fetch_xbrl_fundamentals(sym, workspace=args.workspace)
    if bundle is None:
        if not os.environ.get(SEC_USER_AGENT_ENV, "").strip():
            msg = f"Skipped {sym}: {SEC_USER_AGENT_ENV} not configured."
        else:
            msg = f"No XBRL fundamentals available for {sym}."
        if args.json:
            print(json.dumps({"symbol": sym, "available": False, "reason": msg}, indent=2))
        else:
            print(msg)
        return 0

    if args.json:
        print(json.dumps(bundle, indent=2))
    else:
        stab = bundle.get("fundamentalStability") or {}
        print(
            f"{sym} XBRL: pitEps={len(bundle.get('pitEps') or [])} pts, "
            f"fcfPerShare={bundle.get('fcfPerShare')}, "
            f"sbcAdjFcfPerShare={bundle.get('sbcAdjustedFcfPerShare')}, "
            f"fcfConversion={bundle.get('fcfConversion')}, "
            f"netShareChange3y={bundle.get('netShareChange3y')}, "
            f"stability={stab}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
