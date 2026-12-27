from __future__ import annotations

import argparse
import copy
import json
import logging
import math
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, cast

from scripts.utils.yf_cache import configure_yfinance_cache

try:
    import yfinance as yf

    configure_yfinance_cache(yf)
except Exception as e:
    logging.warning(f"Error: {e}")
    yf = None

from scripts.analysis import burn_in, rate_sensitivity
from scripts.analysis import valuation_freshness as freshness
from scripts.analysis import valuation_snapshot as snapshot
from scripts.analysis.constants import NON_TICKER_ANALYSIS_FILES
from scripts.analysis.insider_activity import fetch_insider_activity
from scripts.analysis.kelly_math import (
    _resolve_balance_adjustments,
    compute_residual_volatility,
    solve_gh7_kelly,
)
from scripts.analysis.kelly_math import (
    is_finite_number as _is_finite_number,
)
from scripts.analysis.valuation_inputs import (
    compose,
    event_plans,
    evidence_dir,
    publish_events,
    source_path,
    write_json,
)
from scripts.analysis.xbrl_fundamentals import (
    ADS_RATIOS,
    compute_historical_multiples,
    compute_pit_pe_reference_bands,
    fetch_xbrl_fundamentals,
)

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ANALYSIS_DIR = DATA_DIR / "analysis"
_DEFAULT_ANALYSIS_DIR = ANALYSIS_DIR
INDEX_FILE = ANALYSIS_DIR / "index.json"
FUND_FILE = DATA_DIR / "fund_data.json"
HOLDINGS_FILE = DATA_DIR / "holdings_details.json"
FX_FILE = DATA_DIR / "fx_data.json"
WATCHLIST_FILE = ANALYSIS_DIR / "watchlist.json"
HISTORICAL_PRICES_FILE = DATA_DIR / "historical_prices.json"
EPS_CACHE_FILE = DATA_DIR / "checkpoints" / "fetched_eps_cache.json"

# Tickers where financial data is reported in local currency but trades in USD
# These are typically Chinese ADRs incorporated offshore but operating in China
CURRENCY_CONVERSION_TICKERS = {
    'PDD': 'CNY',  # Pinduoduo
    'BABA': 'CNY',  # Alibaba
    'JD': 'CNY',  # JD.com
    'BIDU': 'CNY',  # Baidu
    'NIO': 'CNY',  # NIO
    'XPEV': 'CNY',  # XPeng
    'LI': 'CNY',  # Li Auto
}

MARKET_FIELD_MAP = {
    "price": "regularMarketPrice",
    "eps": "trailingEps",
    "forwardEps": "forwardEps",
    "pe": "trailingPE",
    "forwardPe": "forwardPE",
    "pegRatio": "pegRatio",
    "beta": "beta",
    "marketCap": "marketCap",
    "enterpriseValue": "enterpriseValue",
    "ebitda": "ebitda",
    "dividendYield": "dividendYield",
    "currency": "currency",
    "fiftyDayAverage": "fiftyDayAverage",
    "twoHundredDayAverage": "twoHundredDayAverage",
    "averageVolume": "averageVolume",
    "averageDailyVolume10Day": "averageDailyVolume10Day",
}

MARKET_EXTRA_KEYS = [
    "fiftyTwoWeekHigh",
    "fiftyTwoWeekLow",
    "marketDataUpdatedAt",
    "enterpriseFx",
    "evToEbitda",
    "nextEarningsDate",
    "consensusEpsCagr2y",
    "fcfPerShare",
    "sbcAdjustedFcfPerShare",
    "fcfConversion",
    "netShareChange3y",
    "fundamentalStability",
    "lookthrough",
    "historicalMultiples",
    "insiderActivity",
    "consensus",
]
VALID_PREFERRED_METRICS = frozenset({"pe", "pfcf", "ev_ebitda", "pb_roe", "p_affo"})

SCHEMA_VERSION = "1.1.0"
MODEL_VERSION = "1.0.0"
ENGINE_DEFAULT = {
    "type": "fermat-pascal-kelly",
    "useMonteCarlo": False,
    "paths": 10000,
    "useBayesianUpdate": False,
}
PREFERENCE_DEFAULTS = {
    "horizon": 5,
    "benchmark": {"type": "annualReturn", "value": 0.065, "name": "SP500_expected"},
    "kellyScale": 0.5,
    "targetCagr": 0.12,
}
CONSTRAINT_DEFAULTS = {"minWeight": 0.0, "maxWeight": 0.05}

DEFAULT_SCENARIOS = [
    {
        "id": "bull",
        "name": "Bull",
        "prob": 0.35,
        "growth": {"epsCagr": 0.18, "epsCagrSigma": 0.04},
        "valuation": {"exitPe": 30, "exitPeSigma": 3.5},
        "notes": None,
    },
    {
        "id": "base",
        "name": "Base",
        "prob": 0.45,
        "growth": {"epsCagr": 0.12, "epsCagrSigma": 0.03},
        "valuation": {"exitPe": 22, "exitPeSigma": 2.5},
        "notes": None,
    },
    {
        "id": "bear",
        "name": "Bear",
        "prob": 0.20,
        "growth": {"epsCagr": 0.03, "epsCagrSigma": 0.03},
        "valuation": {"exitPe": 16, "exitPeSigma": 2.0},
        "notes": None,
    },
]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open('r', encoding='utf-8') as fh:
        return cast(Dict[str, Any], json.load(fh))


def load_watchlist(path: Path = WATCHLIST_FILE) -> list[str]:
    """Load watchlist symbols tracked in the analysis lab without a current position.

    Watchlist configs (`data/analysis/<TICKER>.json` for symbols in
    `watchlist.json`) are normalized and indexed like holdings but are exempt
    from the orphan-config deletion and carry no `position.shares`.
    """
    if not path.exists():
        return []
    tickers = load_json(path).get("tickers", [])
    return sorted({str(t).strip().upper() for t in tickers if str(t).strip()})


def save_json(path: Path, payload: dict) -> None:
    write_json(path, payload)


def maybe_round(value: Any) -> Any:
    if isinstance(value, (int, float)):
        if abs(value) >= 1_000_000:
            return float(f"{value:.2f}")
        return float(f"{value:.4f}")
    return value


def normalize_dividend_yield(value: Any, source_unit: str = 'percentage-points') -> Any:
    """Normalize a source yield into the repository's percentage-point schema."""
    if source_unit not in {'percentage-points', 'fraction'}:
        raise ValueError(f"Unsupported dividend yield unit: {source_unit}")
    if not _is_finite_number(value):
        return value
    normalized = float(value) * (100.0 if source_unit == 'fraction' else 1.0)
    return maybe_round(normalized)


def derive_market_eps(market: Dict[str, Any], market_metadata: Dict[str, Any]) -> bool:
    """Fill an omitted source EPS from positive price and P/E, preserving fresh EPS."""
    if 'eps' in market_metadata:
        return False
    price = market_metadata.get('price')
    pe = market_metadata.get('pe')
    if not _is_finite_number(price) or not _is_finite_number(pe) or price <= 0 or pe <= 0:
        return False
    derived_eps = maybe_round(price / pe)
    if market.get('eps') == derived_eps:
        return False
    market['eps'] = derived_eps
    return True


def load_fx_rates() -> Dict[str, float]:
    """Load FX rates from fx_data.json. Returns rates where base is USD."""
    try:
        fx_data = load_json(FX_FILE)
        rates = fx_data.get('rates', {})
        # Ensure USD is always 1.0
        rates['USD'] = 1.0
        return cast(Dict[str, float], rates)
    except Exception as e:
        logging.warning(f"Error: {e}")
        return {'USD': 1.0}


def convert_financial_currency(
    value: Any, from_currency: str, to_currency: str, fx_rates: Dict[str, float]
) -> Any:
    """
    Convert a financial value from one currency to another.

    Args:
        value: The numeric value to convert
        from_currency: The source currency (e.g., 'CNY')
        to_currency: The target currency (e.g., 'USD')
        fx_rates: FX rates with USD as base (e.g., {'CNY': 7.2, 'USD': 1.0})

    Returns:
        Converted value or None if the currency pair is unavailable

    Note:
        fx_rates are quoted as USD/base, so CNY=7.2 means 1 USD = 7.2 CNY
        To convert CNY to USD: divide by the CNY rate
    """
    if not isinstance(value, (int, float)) or value is None:
        return value

    from_curr = from_currency.upper()
    to_curr = to_currency.upper()

    if from_curr == to_curr:
        return value

    # If converting to USD, divide by the FX rate
    if to_curr == 'USD' and from_curr in fx_rates:
        rate = fx_rates.get(from_curr, 1.0)
        if rate and rate > 0:
            return value / rate

    # If converting from USD, multiply by the FX rate
    if from_curr == 'USD' and to_curr in fx_rates:
        rate = fx_rates.get(to_curr, 1.0)
        if rate and rate > 0:
            return value * rate

    return None


def normalize_benchmark(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": value.get("type", "annualReturn"),
            "value": float(value.get("value", 0) or 0),
            "name": value.get("name", "Benchmark"),
        }
    if isinstance(value, (int, float)):
        return {"type": "annualReturn", "value": float(value), "name": "custom"}
    benchmark = PREFERENCE_DEFAULTS["benchmark"]
    if isinstance(benchmark, dict):
        return {
            "type": benchmark.get("type", "annualReturn"),
            "value": float(benchmark.get("value", 0) or 0),
            "name": benchmark.get("name", "Benchmark"),
        }
    return {"type": "annualReturn", "value": 0.065, "name": "SP500_expected"}


def slugify(name: Any) -> str:
    name_str = str(name) if name is not None else "scenario"
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in name_str).strip("-") or "scenario"


def _safe_df_row(df: Any, period: str) -> dict[str, Any]:
    """Extract a single period row from a yfinance DataFrame, failing open."""
    if df is None:
        return {}
    try:
        if getattr(df, 'empty', True):
            return {}
        if hasattr(df, 'index') and period in df.index:
            row = df.loc[period]
            if hasattr(row, 'to_dict'):
                return dict(row.to_dict())
            if isinstance(row, dict):
                return dict(row)
    except Exception:
        return {}
    return {}


def _to_finite_opt(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _to_int_opt(value: Any) -> int | None:
    num = _to_finite_opt(value)
    return int(round(num)) if num is not None else None


def _convert_consensus_amount(
    value: float | None,
    from_currency: str,
    to_currency: str,
    fx_rates_cache: dict[str, dict[str, float]],
) -> float | None:
    if value is None:
        return None
    src = from_currency.upper()
    dst = to_currency.upper()
    if src == dst:
        return maybe_round(value)  # type: ignore[no-any-return]
    if "rates" not in fx_rates_cache:
        fx_rates_cache["rates"] = load_fx_rates()
    converted = convert_financial_currency(value, src, dst, fx_rates_cache["rates"])
    if isinstance(converted, (int, float)) and math.isfinite(float(converted)):
        return maybe_round(float(converted))  # type: ignore[no-any-return]
    return None


def _validated_period(row: dict[str, Any]) -> dict[str, Any]:
    """Discard contradictory EPS snapshots without losing independent sales estimates."""
    mean, low, high, count = (
        _to_finite_opt(row.get(k)) for k in ("epsAvg", "epsLow", "epsHigh", "analysts")
    )
    invalid = (
        (count is not None and count <= 0)
        or (low is not None and high is not None and low > high)
        or (mean is not None and low is not None and mean < low)
        or (mean is not None and high is not None and mean > high)
    )
    if invalid:
        return {k: v for k, v in row.items() if k in ("revAvg", "revAnalysts", "revGrowth")}
    return row


def _validate_cached_consensus(market: dict[str, Any]) -> bool:
    consensus = market.get("consensus")
    if not isinstance(consensus, dict):
        return False
    changed = False
    for key in ("fy0", "fy1"):
        row = consensus.get(key)
        if isinstance(row, dict) and (valid := _validated_period(row)) != row:
            consensus[key] = valid
            changed = True
    return changed


def _cached_earnings_trend(ticker: Any) -> list[Any]:
    """yfinance projects endDate out of the table. Reuse only the same default response."""
    cache = getattr(getattr(ticker, "_analysis", None), "_earnings_trend", None)
    module = cache.get(None) if isinstance(cache, dict) else None
    trend = module.get("trend") if isinstance(module, dict) else None
    return trend if isinstance(trend, list) else []


def _earnings_end(earn: dict[str, Any], period: str, trend: list[Any]) -> str | None:
    raw = earn.get("endDate")
    if raw is None:
        matches = [r for r in trend if isinstance(r, dict) and r.get("period") == period]
        if len(matches) != 1:
            return None
        estimate = matches[0].get("earningsEstimate")
        if not isinstance(estimate, dict):
            return None
        avg = estimate.get("avg")
        if (
            not isinstance(avg, dict)
            or _to_finite_opt(avg.get("raw")) is None
            or _to_finite_opt(avg["raw"]) != _to_finite_opt(earn.get("avg"))
            or not earn.get("currency")
            or estimate.get("earningsCurrency") != earn["currency"]
        ):
            return None
        raw = matches[0].get("endDate")
    end = _parse_iso_date(raw)
    return str(end) if end and str(end) == str(raw) else None


def _build_consensus_period(
    period: str,
    tables: dict[str, Any],
    trading_currency: str,
    fallback_currency: str | None,
    fx_rates_cache: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Build normalized FY0/FY+1 consensus summary from yfinance tables."""
    earn = _safe_df_row(tables.get("earnings_estimate"), period)
    rev = _safe_df_row(tables.get("revenue_estimate"), period)
    trend = _safe_df_row(tables.get("eps_trend"), period)
    revs = _safe_df_row(tables.get("eps_revisions"), period)

    out: dict[str, Any] = {}
    earn_curr = str(earn.get("currency") or fallback_currency or trading_currency).strip().upper()
    eps_avg = _convert_consensus_amount(
        _to_finite_opt(earn.get("avg")), earn_curr, trading_currency, fx_rates_cache
    )
    eps_low = _convert_consensus_amount(
        _to_finite_opt(earn.get("low")), earn_curr, trading_currency, fx_rates_cache
    )
    eps_high = _convert_consensus_amount(
        _to_finite_opt(earn.get("high")), earn_curr, trading_currency, fx_rates_cache
    )
    methodology = earn.get("methodology")
    if isinstance(methodology, str) and methodology in ("gaap", "normalized"):
        out["vendorMethodology"] = methodology
    fiscal_end = _earnings_end(earn, period, tables.get("earnings_trend", []))
    if fiscal_end:
        out["fiscalEnd"] = str(fiscal_end)
    if "methodology" in earn or (fiscal_end and earn.get("endDate") is None):
        out.setdefault("vendorMethodology", "unverified")
    if eps_avg is not None:
        out["epsAvg"] = eps_avg
    if eps_low is not None:
        out["epsLow"] = eps_low
    if eps_high is not None:
        out["epsHigh"] = eps_high
    if eps_avg is not None and abs(eps_avg) > 1e-6 and eps_low is not None and eps_high is not None:
        out["epsDispersionPct"] = maybe_round((eps_high - eps_low) / abs(eps_avg))
    if (analysts := _to_int_opt(earn.get("numberOfAnalysts"))) is not None:
        out["analysts"] = analysts
    if (eps_growth := _to_finite_opt(earn.get("growth"))) is not None:
        out["epsGrowth"] = maybe_round(eps_growth)

    cur_trend = _to_finite_opt(trend.get("current"))
    for label, col in (("rev30dPct", "30daysAgo"), ("rev90dPct", "90daysAgo")):
        prior = _to_finite_opt(trend.get(col))
        if cur_trend is not None and prior is not None and abs(prior) > 1e-6:
            out[label] = maybe_round((cur_trend / prior) - 1.0)

    for key, col in (
        ("up30d", "upLast30days"),
        ("down30d", "downLast30days"),
        ("up7d", "upLast7days"),
        ("down7d", "downLast7Days"),
    ):
        if (cnt := _to_int_opt(revs.get(col))) is not None:
            out[key] = cnt

    rev_curr = str(rev.get("currency") or fallback_currency or trading_currency).strip().upper()
    rev_avg = _convert_consensus_amount(
        _to_finite_opt(rev.get("avg")), rev_curr, trading_currency, fx_rates_cache
    )
    if rev_avg is not None:
        out["revAvg"] = rev_avg
    if (rev_growth := _to_finite_opt(rev.get("growth"))) is not None:
        out["revGrowth"] = maybe_round(rev_growth)
    if (rev_analysts := _to_int_opt(rev.get("numberOfAnalysts"))) is not None:
        out["revAnalysts"] = rev_analysts
    return _validated_period(out)


def _extract_yfinance_price_target(
    info: dict[str, Any] | None,
    trading_currency: str,
    fx_rates_cache: dict[str, dict[str, float]],
) -> dict[str, Any] | None:
    """Extract read-only 12m Street price target summary from yfinance info."""
    if not isinstance(info, dict):
        return None
    analysts = _to_int_opt(info.get("numberOfAnalystOpinions"))
    if analysts is None or analysts < 3:
        return None
    src_curr = str(info.get("currency") or trading_currency).strip().upper()
    mean = _convert_consensus_amount(
        _to_finite_opt(info.get("targetMeanPrice")), src_curr, trading_currency, fx_rates_cache
    )
    if mean is None or mean <= 0:
        return None
    low = _convert_consensus_amount(
        _to_finite_opt(info.get("targetLowPrice")), src_curr, trading_currency, fx_rates_cache
    )
    median = _convert_consensus_amount(
        _to_finite_opt(info.get("targetMedianPrice")), src_curr, trading_currency, fx_rates_cache
    )
    high = _convert_consensus_amount(
        _to_finite_opt(info.get("targetHighPrice")), src_curr, trading_currency, fx_rates_cache
    )
    payload: dict[str, Any] = {
        "mean": round(mean, 2),
        "analysts": analysts,
        "currency": trading_currency.upper(),
    }
    if low is not None and low > 0:
        payload["low"] = round(low, 2)
    if median is not None and median > 0:
        payload["median"] = round(median, 2)
    if high is not None and high > 0:
        payload["high"] = round(high, 2)
    return payload


def _extract_yfinance_consensus(
    ticker: Any,
    trading_currency: str,
    fallback_currency: str | None = None,
    *,
    info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch FY0/FY+1 consensus EPS, revenue, revision trends, and read-only 12m PT."""
    tables: dict[str, Any] = {}
    for attr in ("earnings_estimate", "revenue_estimate", "eps_trend", "eps_revisions"):
        try:
            tables[attr] = getattr(ticker, attr, None)
        except Exception:
            tables[attr] = None

    fx_rates_cache: dict[str, dict[str, float]] = {}
    tables["earnings_trend"] = _cached_earnings_trend(ticker)
    consensus: dict[str, Any] = {}
    for yf_period, out_key in (("0y", "fy0"), ("+1y", "fy1")):
        entry = _build_consensus_period(
            yf_period, tables, trading_currency, fallback_currency, fx_rates_cache
        )
        if entry:
            consensus[out_key] = entry
    price_target = _extract_yfinance_price_target(info, trading_currency, fx_rates_cache)
    if price_target:
        consensus["priceTarget"] = price_target
    return consensus


def _next_earnings_date(info: dict[str, Any]) -> str | None:
    today = datetime.now(timezone.utc).date()
    for field in ("earningsTimestamp", "earningsTimestampStart"):
        ts = _to_positive_float(info.get(field))
        if ts is None:
            continue
        try:
            day = datetime.fromtimestamp(ts, tz=timezone.utc).date()
        except (OSError, OverflowError, ValueError):
            continue
        if day >= today:
            return day.isoformat()
    return None


def _twd_per_usd(session: date) -> float | None:
    """Require a unique close from the same session as the USD quote."""
    try:
        fx = yf.Ticker("TWD=X")
        frame = fx.history(period="5d", interval="1d", auto_adjust=False)
        meta = fx.history_metadata
        if (meta.get("symbol"), meta.get("currency"), meta.get("instrumentType")) != (
            "TWD=X",
            "TWD",
            "CURRENCY",
        ):
            return None
        rates = frame.loc[frame.index.date == session, "Close"]
        return _to_positive_float(rates.iloc[0]) if len(rates) == 1 else None
    except Exception:
        logging.warning("No comparable TWD close for %s", session)
        return None


def _tsm_enterprise(info: dict[str, Any], market: dict[str, Any]) -> None:
    """Use aggregate USD market cap and TWD financials. No per-share conversion."""
    if market.get("currency") != "USD" or info.get("financialCurrency") != "TWD":
        return
    epoch = _to_positive_float(market.get("quoteEpoch"))
    quarter = _to_positive_float(info.get("mostRecentQuarter"))
    if not epoch or epoch > 253402300799 or not quarter or not 0 <= epoch - quarter <= 135 * 86400:
        return
    shares = _to_positive_float(info.get("sharesOutstanding"))
    price = _to_positive_float(market.get("price"))
    cap = _to_positive_float(market.get("marketCap"))
    if not shares or not price or not cap or not math.isclose(price * shares, cap, rel_tol=0.02):
        return
    cash = _to_finite_opt(info.get("totalCash"))
    debt = _to_finite_opt(info.get("totalDebt"))
    ebitda = _to_positive_float(info.get("ebitda"))
    if cash is None or cash < 0 or debt is None or debt < 0 or not ebitda:
        return
    session = datetime.fromtimestamp(epoch, freshness.NY).date()
    rate = _twd_per_usd(session)
    if not rate:
        return
    ev = cap + (debt - cash) / rate
    if not _to_positive_float(ev) or not _to_positive_float(ebitda / rate):
        return
    market.update(
        enterpriseValue=ev,
        ebitda=ebitda / rate,
        enterpriseFx=dict(
            date=str(session),
            symbol="TWD=X",
            twdPerUsd=rate,
            quarterEnd=datetime.fromtimestamp(quarter, timezone.utc).date().isoformat(),
            cashTwd=cash,
            debtTwd=debt,
            ebitdaTwd=ebitda,
        ),
    )


def fetch_market_metadata(
    symbol: str, dividend_yield_unit: str = 'percentage-points'
) -> Dict[str, Any]:  # type: ignore[no-any-return]
    if yf is None:
        return {}
    try:
        ticker = yf.Ticker(symbol)
        # Explicitly cast to Dict[str, Any] to help mypy
        info = cast(Dict[str, Any], ticker.info or {})
        fast = cast(Dict[str, Any], getattr(ticker, 'fast_info', {}) or {})
    except Exception as e:
        logging.warning(f"Error: {e}")
        return {}

    result_metadata: Dict[str, Any] = {}  # Changed variable name
    for target, source in MARKET_FIELD_MAP.items():
        current_value: Any
        if target == 'price':
            current_value = fast.get('last_price')
            if current_value is None:
                current_value = info.get(source)
        else:
            current_value = info.get(source)
            if target == 'dividendYield':
                current_value = normalize_dividend_yield(current_value, dividend_yield_unit)

        if current_value not in (None, 'None'):
            result_metadata[target] = current_value  # Assigned to new variable

    # Handle fiftyTwoWeekHigh
    fifty_two_week_high = fast.get('year_high')
    if fifty_two_week_high is None:
        fifty_two_week_high = info.get('fiftyTwoWeekHigh')
    if fifty_two_week_high not in (None, 'None'):
        result_metadata['fiftyTwoWeekHigh'] = fifty_two_week_high  # Assigned to new variable

    # Handle fiftyTwoWeekLow
    fifty_two_week_low = fast.get('year_low')
    if fifty_two_week_low is None:
        fifty_two_week_low = info.get('fiftyTwoWeekLow')
    if fifty_two_week_low not in (None, 'None'):
        result_metadata['fiftyTwoWeekLow'] = fifty_two_week_low  # Assigned to new variable

    if _to_positive_float(result_metadata.get('price')) is not None and (
        _to_finite_opt(result_metadata.get('eps')) is not None
        or _to_positive_float(result_metadata.get('pe')) is not None
    ):
        result_metadata['marketDataUpdatedAt'] = datetime.now(timezone.utc).isoformat()

    if info.get("regularMarketTime"):
        result_metadata["quoteEpoch"] = info["regularMarketTime"]
    if info.get("lastSplitDate"):
        result_metadata["splitEpoch"] = info["lastSplitDate"]
    earnings_day = _next_earnings_date(info)
    if earnings_day:
        result_metadata["nextEarningsDate"] = earnings_day

    eps_val = result_metadata.get('eps')
    fwd_eps_val = result_metadata.get('forwardEps')
    if (
        _is_finite_number(eps_val)
        and float(eps_val) > 0
        and _is_finite_number(fwd_eps_val)
        and float(fwd_eps_val) > 0
    ):
        result_metadata['consensusEpsCagr2y'] = round(
            (float(fwd_eps_val) / float(eps_val)) - 1.0, 4
        )
    if hasattr(ticker, "history"):
        try:
            history = ticker.history(period='1y', interval='1d', auto_adjust=True)
            closes = history['Close'].pct_change(fill_method=None).dropna()
            if len(closes) > 1:
                result_metadata["volatilityThrough"] = str(closes.index[-1].date())
                if (
                    "dividendYield" not in result_metadata
                    and freshness.recent(
                        result_metadata["volatilityThrough"], datetime.now(timezone.utc).date(), 7
                    )
                    and len(closes) >= 245
                    and "Dividends" in history
                    and (history["Dividends"] == 0).all()
                ):
                    result_metadata["dividendYield"] = 0.0
                result_metadata["volatilitySamples"] = len(closes)
                result_metadata["volatility"], result_metadata["volatilityMethod"] = (
                    freshness.volatility(closes.tolist())
                )
        except Exception as e:
            logging.warning(f"Failed to calculate volatility for {ticker}: {e}")

    # Apply currency conversion for tickers that report in local currency
    # but trade in USD (e.g., Chinese ADRs)
    # Note: yfinance reports market cap and enterprise value in USD (derived from stock price),
    # but financial metrics like EBITDA are in the company's reporting currency (CNY for Chinese firms)
    symbol_upper = symbol.upper()
    if symbol_upper in CURRENCY_CONVERSION_TICKERS:
        local_currency = CURRENCY_CONVERSION_TICKERS[symbol_upper]
        fx_rates = load_fx_rates()
        trading_currency = result_metadata.get('currency', 'USD')

        # Convert only income statement metrics from local currency to trading currency
        # DO NOT convert market cap or enterprise value - they are already in USD
        if trading_currency == 'USD' and local_currency == 'CNY':
            # Convert EBITDA from CNY to USD
            # This is the key metric that affects EV/EBITDA ratio
            if 'ebitda' in result_metadata:
                result_metadata['ebitda'] = convert_financial_currency(
                    result_metadata['ebitda'], local_currency, trading_currency, fx_rates
                )

            # Recalculate Enterprise Value because yfinance often mixes USD market cap and CNY cash/debt
            market_cap = result_metadata.get('marketCap')
            total_cash = info.get('totalCash')
            total_debt = info.get('totalDebt')
            result_metadata.pop("enterpriseValue", None)
            if market_cap is not None:
                cash_usd = convert_financial_currency(
                    total_cash, local_currency, trading_currency, fx_rates
                )
                debt_usd = convert_financial_currency(
                    total_debt, local_currency, trading_currency, fx_rates
                )
                if _is_finite_number(cash_usd) and _is_finite_number(debt_usd):
                    result_metadata["enterpriseValue"] = market_cap + debt_usd - cash_usd

    trading_curr_str = str(result_metadata.get('currency') or 'USD').strip().upper()
    consensus_payload = _extract_yfinance_consensus(
        ticker,
        trading_curr_str,
        fallback_currency=CURRENCY_CONVERSION_TICKERS.get(symbol_upper),
        info=info if isinstance(info, dict) else None,
    )
    reporting = info.get("financialCurrency")
    if symbol_upper == "TSM" or (
        reporting
        and reporting != trading_curr_str
        and symbol_upper not in CURRENCY_CONVERSION_TICKERS
    ):
        for key in ("enterpriseValue", "ebitda"):
            result_metadata.pop(key, None)
        for period in ("fy0", "fy1"):
            consensus_payload.get(period, {}).pop("revAvg", None)
    if symbol_upper == "TSM":
        _tsm_enterprise(info, result_metadata)
    if consensus_payload:
        result_metadata['consensus'] = consensus_payload

    return result_metadata  # Returned new variable


def _normalize_belief_state(belief_state: dict[str, Any]) -> dict[str, Any]:
    known_keys = {
        'probability',
        'confidence',
        'evidence_for',
        'evidence_against',
        'open_questions',
        'as_of',
        'thesis_intact_probability',
    }
    normalized: dict[str, Any] = {
        'probability': float(
            belief_state['probability'] if belief_state.get('probability') is not None else 0.5
        ),
        'confidence': float(
            belief_state['confidence'] if belief_state.get('confidence') is not None else 0.5
        ),
        'evidence_for': list(belief_state.get('evidence_for', [])),
        'evidence_against': list(belief_state.get('evidence_against', [])),
        'open_questions': list(belief_state.get('open_questions', [])),
        **({"as_of": belief_state["as_of"]} if "as_of" in belief_state else {}),
    }
    if (
        'thesis_intact_probability' in belief_state
        and belief_state['thesis_intact_probability'] is not None
    ):
        normalized['thesis_intact_probability'] = float(belief_state['thesis_intact_probability'])
    for key, value in belief_state.items():
        if key not in known_keys and value is not None:
            normalized[key] = value
    return normalized


def ensure_structure(symbol: str, config: dict) -> dict:
    config = dict(config)
    config['symbol'] = symbol
    config.setdefault('name', symbol)

    meta = config.get('meta')
    if not isinstance(meta, dict):
        meta = {}
    metrics_time = config.pop('metricsUpdatedAt', None)
    meta.setdefault('schemaVersion', SCHEMA_VERSION)
    meta.setdefault('asOf', metrics_time or datetime.now(timezone.utc).isoformat())
    meta.setdefault('timezone', meta.get('timezone', 'UTC'))
    meta.setdefault('source', meta.get('source', 'analysis-sync'))
    config['meta'] = meta

    model = config.get('model')
    if not isinstance(model, dict):
        model = {}
    engine = model.get('engine')
    if not isinstance(engine, dict):
        engine = {}
    for key, value in ENGINE_DEFAULT.items():
        engine.setdefault(key, value)
    preferences = model.get('preferences')
    if not isinstance(preferences, dict):
        preferences = {}
    legacy_manual = config.pop('manual', {}) or {}
    preferences['horizon'] = preferences.get(
        'horizon', legacy_manual.get('horizon', PREFERENCE_DEFAULTS['horizon'])
    )
    preferences['kellyScale'] = preferences.get(
        'kellyScale', legacy_manual.get('kellyScale', PREFERENCE_DEFAULTS['kellyScale'])
    )
    preferences['targetCagr'] = preferences.get(
        'targetCagr', legacy_manual.get('targetCagr', PREFERENCE_DEFAULTS['targetCagr'])
    )
    preferences['benchmark'] = normalize_benchmark(
        preferences.get('benchmark', legacy_manual.get('benchmark'))
    )
    overrides = preferences.get('overrides')
    if not isinstance(overrides, dict):
        overrides = {}
    for field in ('price', 'eps', 'volatility'):
        if field in legacy_manual and legacy_manual[field] not in (None, ''):
            overrides.setdefault(field, legacy_manual[field])
    norm_overrides: dict[str, Any] = {}
    for key, value in overrides.items():
        if (
            key in ('epsAsOf', 'epsBasis', 'priceAsOf', 'volatilityAsOf', 'baseEnd')
            and isinstance(value, str)
            and value.strip()
        ):
            norm_overrides[key] = value.strip()
        elif key == 'epsBridge' and isinstance(value, list):
            norm_overrides[key] = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            norm_overrides[key] = float(value)
    overrides = norm_overrides
    preferences['overrides'] = overrides
    raw_pref_metric = preferences.get('preferredMetric')
    if (
        isinstance(raw_pref_metric, str)
        and raw_pref_metric.strip().lower() in VALID_PREFERRED_METRICS
    ):
        preferences['preferredMetric'] = raw_pref_metric.strip().lower()
    elif 'preferredMetric' in preferences:
        preferences.pop('preferredMetric', None)
    model['preferences'] = preferences
    model['engine'] = engine
    model.setdefault('version', MODEL_VERSION)
    config['model'] = model

    market = config.get('market')
    if not isinstance(market, dict):
        market = {}
    for key in list(MARKET_FIELD_MAP.keys()) + MARKET_EXTRA_KEYS:
        if key in config and key not in market:
            market[key] = config.pop(key)
    config['market'] = market

    risk = config.get('risk')
    if not isinstance(risk, dict):
        risk = {}
    if 'volatility' not in risk and 'volatility' in market:
        risk['volatility'] = market.get('volatility')
        market.pop('volatility', None)
    if 'volatility' in risk:
        try:
            risk['volatility'] = float(risk['volatility'])
        except (TypeError, ValueError):
            risk['volatility'] = None
    risk.setdefault('estimateSource', 'historical')
    risk.setdefault('correlations', None)
    config['risk'] = risk

    position = config.get('position')
    if not isinstance(position, dict):
        position = {}
    shares_value = config.pop('shares', None)
    if shares_value is None:
        shares_value = legacy_manual.get('shares')
    if shares_value is not None:
        try:
            position['shares'] = float(shares_value)
        except (TypeError, ValueError) as e:
            logging.warning(f"Failed to parse shares: {e}")
    position.setdefault('currentWeight', None)
    position.setdefault('targetWeight', None)
    position.setdefault('maxKellyWeight', None)
    position.setdefault('portfolioId', None)
    position.setdefault('constraints', dict(CONSTRAINT_DEFAULTS))
    config['position'] = position

    scenarios = config.get('scenarios')
    if not isinstance(scenarios, list) or not scenarios:
        scenarios = DEFAULT_SCENARIOS
    normalized = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            continue
        name_raw = scenario.get('name', scenario.get('id', 'Scenario'))
        name = str(name_raw) if name_raw is not None else 'Scenario'
        id_raw = scenario.get('id')
        scenario_id = slugify(name) if id_raw is None else str(id_raw)
        prob_raw = scenario.get('prob', 0)
        prob = 0.0
        if prob_raw is not None and prob_raw != "":
            if isinstance(prob_raw, (int, float, str)):
                try:
                    prob = float(prob_raw)
                except (TypeError, ValueError):
                    prob = 0.0

        growth_raw = scenario.get('growth')
        eps_cagr_raw = (
            growth_raw.get('epsCagr')
            if isinstance(growth_raw, dict) and 'epsCagr' in growth_raw
            else scenario.get('epsCagr', 0)
        )
        eps_cagr = 0.0
        if eps_cagr_raw is not None and eps_cagr_raw != "":
            if isinstance(eps_cagr_raw, (int, float, str)):
                try:
                    eps_cagr = float(eps_cagr_raw)
                except (TypeError, ValueError):
                    eps_cagr = 0.0

        eps_cagr_sigma_raw = (
            growth_raw.get('epsCagrSigma')
            if isinstance(growth_raw, dict) and 'epsCagrSigma' in growth_raw
            else scenario.get('epsCagrSigma')
        )
        eps_cagr_sigma = None
        if eps_cagr_sigma_raw is not None and eps_cagr_sigma_raw != "":
            if isinstance(eps_cagr_sigma_raw, (int, float, str)):
                try:
                    eps_cagr_sigma = float(eps_cagr_sigma_raw)
                except (TypeError, ValueError):
                    eps_cagr_sigma = None

        valuation_raw = scenario.get('valuation')
        exit_pe_raw = (
            valuation_raw.get('exitPe')
            if isinstance(valuation_raw, dict) and 'exitPe' in valuation_raw
            else scenario.get('exitPe', 1)
        )
        exit_pe = 1.0
        if exit_pe_raw is not None and exit_pe_raw != "":
            if isinstance(exit_pe_raw, (int, float, str)):
                try:
                    exit_pe = float(exit_pe_raw)
                except (TypeError, ValueError):
                    exit_pe = 1.0

        exit_pe_sigma_raw = (
            valuation_raw.get('exitPeSigma')
            if isinstance(valuation_raw, dict) and 'exitPeSigma' in valuation_raw
            else scenario.get('exitPeSigma')
        )
        exit_pe_sigma = None
        if exit_pe_sigma_raw is not None and exit_pe_sigma_raw != "":
            if isinstance(exit_pe_sigma_raw, (int, float, str)):
                try:
                    exit_pe_sigma = float(exit_pe_sigma_raw)
                except (TypeError, ValueError):
                    exit_pe_sigma = None

        notes = scenario.get('notes')

        growth_entry: dict[str, Any] = {
            **(growth_raw if isinstance(growth_raw, dict) else {}),
            'epsCagr': eps_cagr,
            'epsCagrSigma': eps_cagr_sigma,
        }
        if isinstance(growth_raw, dict):
            for opt_key in ('nearTermCagr', 'nearTermYears', 'nearTermCagrSigma'):
                opt_val = growth_raw.get(opt_key)
                if _is_finite_number(opt_val):
                    growth_entry[opt_key] = float(opt_val)

            if 'interimEps' in growth_raw:
                growth_entry['interimEps'] = growth_raw['interimEps']

        entry: dict[str, Any] = {
            **scenario,
            'id': scenario_id,
            'name': name,
            'prob': prob,
            'macroState': scenario.get('macroState'),
            'growth': growth_entry,
            'valuation': {
                **(valuation_raw if isinstance(valuation_raw, dict) else {}),
                'exitPe': exit_pe,
                'exitPeSigma': exit_pe_sigma,
            },
            'notes': notes,
        }
        if isinstance(valuation_raw, dict) and 'exitCashPerShare' in valuation_raw:
            entry['valuation']['exitCashPerShare'] = valuation_raw['exitCashPerShare']
        if scenario.get('drivers') is not None:
            entry['drivers'] = scenario['drivers']
        normalized.append(entry)
    config['scenarios'] = normalized

    derived = config.get('derived')
    if not isinstance(derived, dict):
        derived = {}
    kelly = derived.get('kelly')
    if not isinstance(kelly, dict):
        kelly = {'fullKelly': None, 'scaledKelly': None}
    else:
        kelly = {'fullKelly': kelly.get('fullKelly'), 'scaledKelly': kelly.get('scaledKelly')}
    config['derived'] = {
        **derived,
        'expectedCagr': derived.get('expectedCagr'),
        'expectedMultiple': derived.get('expectedMultiple'),
        'fairValueRange': derived.get('fairValueRange'),
        'kelly': kelly,
    }

    if 'industry_thesis' in config and config['industry_thesis'] is not None:
        config['industry_thesis'] = str(config['industry_thesis'])

    belief_state = config.get('belief_state')
    if isinstance(belief_state, dict):
        config['belief_state'] = _normalize_belief_state(belief_state)

    if 'predictions' in config and isinstance(config['predictions'], list):
        config['predictions'] = config['predictions']

    if 'decision_journal' in config and isinstance(config['decision_journal'], list):
        config['decision_journal'] = config['decision_journal']

    return config


def _resolve_scenario_terminal_eps(
    eps_value: float, growth: dict[str, Any], cagr: float, horizon_value: float
) -> float | None:
    near_cagr = growth.get('nearTermCagr')
    near_years = growth.get('nearTermYears')
    if (
        _is_finite_number(near_cagr)
        and _is_finite_number(near_years)
        and 0.0 < float(near_years) < horizon_value
    ):
        if 1.0 + float(near_cagr) <= 0:
            return None
        ny = float(near_years)
        return float(
            eps_value
            * ((1.0 + float(near_cagr)) ** ny)
            * ((1.0 + float(cagr)) ** (horizon_value - ny))
        )
    return float(eps_value * (1.0 + float(cagr)) ** horizon_value)


def _pick_override_or_market(overrides: dict[str, Any], key: str, fallback: Any) -> Any:
    raw = overrides.get(key)
    if raw is not None and raw != '':
        return raw
    return fallback


def _is_retired_scenario(scenario: dict[str, Any]) -> bool:
    return str(scenario.get('name') or '').strip().upper().startswith('RETIRED')


def _compute_scenario_metrics(
    config: dict,
) -> tuple[float, float, list[tuple[float, float]]] | None:
    """Return unrounded expected wealth and annualized total-return states."""
    model = config.get('model', {})
    preferences = model.get('preferences', {}) if isinstance(model, dict) else {}
    market = config.get('market', {})
    if not isinstance(preferences, dict) or not isinstance(market, dict):
        return None
    overrides = preferences.get('overrides', {})
    if not isinstance(overrides, dict):
        return None

    price = _pick_override_or_market(overrides, 'price', market.get('price'))
    eps = _pick_override_or_market(overrides, 'eps', market.get('eps'))
    horizon = preferences.get('horizon')
    if not _is_finite_number(price) or price <= 0:
        return None
    if not _is_finite_number(eps) or eps <= 0:
        return None
    if not _is_finite_number(horizon) or horizon <= 0:
        return None
    price_value = float(price)
    eps_value = float(eps)
    horizon_value = float(horizon)

    raw_dividend = market.get('dividendYield', 0.0)
    if raw_dividend is None or raw_dividend == '':
        raw_dividend = 0.0
    if not _is_finite_number(raw_dividend):
        return None
    dividend_rate = min(0.25, max(0.0, float(raw_dividend) / 100.0))

    bal_adj = _resolve_balance_adjustments(preferences, market, horizon_value)
    if bal_adj is None:
        return None
    dilution_factor, cash_credit = bal_adj

    scenarios = config.get('scenarios') or []
    active_scenarios = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            return None
        if not _is_retired_scenario(scenario):
            active_scenarios.append(scenario)
    if not active_scenarios:
        return None

    expected_multiple = 0.0
    probability_total = 0.0
    scenario_returns: list[tuple[float, float]] = []
    for scenario in active_scenarios:
        growth = scenario.get('growth', {})
        valuation = scenario.get('valuation', {})
        if not isinstance(growth, dict) or not isinstance(valuation, dict):
            return None
        cagr = (
            growth.get('epsCagr') if growth.get('epsCagr') is not None else scenario.get('epsCagr')
        )
        exit_pe = (
            valuation.get('exitPe')
            if valuation.get('exitPe') is not None
            else scenario.get('exitPe')
        )
        probability = scenario.get('prob')
        if not _is_finite_number(cagr) or 1 + float(cagr) <= 0:
            return None
        if not _is_finite_number(exit_pe) or float(exit_pe) <= 0:
            return None
        if not _is_finite_number(probability) or not 0 <= float(probability) <= 1:
            return None
        prob_val = float(probability)
        terminal_eps = _resolve_scenario_terminal_eps(eps_value, growth, float(cagr), horizon_value)
        if terminal_eps is None:
            return None
        terminal_eps /= dilution_factor
        # A dated scenario balance replaces any current market cash credit.
        cash = valuation.get('exitCashPerShare', cash_credit)
        if not _is_finite_number(cash):
            return None
        terminal_price = terminal_eps * float(exit_pe) + cash
        if not math.isfinite(terminal_price) or terminal_price <= 0:
            return None
        multiple = terminal_price / price_value * (1 + dividend_rate) ** horizon_value
        if not math.isfinite(multiple) or multiple <= 0:
            return None
        expected_multiple += prob_val * multiple
        probability_total += prob_val
        scenario_returns.append((prob_val, multiple ** (1 / horizon_value) - 1))

    if not math.isclose(probability_total, 1.0, rel_tol=0.0, abs_tol=1e-9):
        return None
    expected_cagr = expected_multiple ** (1 / horizon_value) - 1
    return expected_multiple, expected_cagr, scenario_returns


def recompute_derived(config: dict, stages: snapshot.Stages | None = None) -> bool:
    """Recompute Mean-wealth CAGR, expected multiple, and live GH-7 Kelly.

    Scenario terminal values include reinvested dividends. fairValueRange and
    judgment fields pass through unchanged. Returns True when a value changed.
    """
    derived = config.get('derived')
    if not isinstance(derived, dict):
        derived = {}
    changed = burn_in.rebuild(config)
    state = freshness.eligibility(config)
    if stages is not None:
        stages.eligibility = state.value
        market_fields = ("price", "eps", "netCashPerShare", "volatility", "dividendYield")
        market_inputs = {k: config["market"][k] for k in market_fields if k in config["market"]}
        if stages.unchanged(
            "valuation",
            [
                state.value,
                config["model"],
                snapshot.scenario_inputs(config),
                config["risk"],
                market_inputs,
            ],
        ):
            return changed
    metrics = _compute_scenario_metrics(config) if state.standard else None
    if metrics is None:
        expected_multiple = None
        expected_cagr = None
        scenario_returns = None
    else:
        expected_multiple, expected_cagr, scenario_returns = metrics

    model = config.get('model', {})
    preferences = model.get('preferences', {}) if isinstance(model, dict) else {}
    if not isinstance(preferences, dict):
        preferences = {}
    overrides = preferences.get('overrides', {})
    risk = config.get('risk', {})
    market = config.get('market', {})
    if not isinstance(risk, dict):
        risk = {}
    if not isinstance(market, dict):
        market = {}
    if not isinstance(overrides, dict):
        overrides = {}
    sigma = None
    for candidate in (
        overrides.get('volatility'),
        risk.get('volatility'),
        market.get('volatility'),
    ):
        if candidate is None or candidate == '':
            continue
        sigma = candidate
        break
    risk_free_rate = preferences.get('riskFreeRate', 0.04)
    kelly_scale = preferences.get('kellyScale', PREFERENCE_DEFAULTS['kellyScale'])

    full_kelly = None
    scaled_kelly = None
    if scenario_returns is not None and state == freshness.Eligibility.SIZABLE:
        resid_sigma = compute_residual_volatility(sigma, scenario_returns)
        solved = solve_gh7_kelly(scenario_returns, resid_sigma, risk_free_rate)
        if solved is not None and _is_finite_number(kelly_scale) and kelly_scale >= 0:
            full_kelly = round(solved, 4)
            scaled_kelly = round(solved * kelly_scale, 4)
    kelly = {'fullKelly': full_kelly, 'scaledKelly': scaled_kelly}

    if overrides.get('epsBasis') == 'taxedOperating':
        changed |= market.pop('consensusEpsCagr2y', None) is not None
    rounded_multiple = round(expected_multiple, 4) if expected_multiple is not None else None
    rounded_cagr = round(expected_cagr, 4) if expected_cagr is not None else None
    for key, value in (('expectedCagr', rounded_cagr), ('expectedMultiple', rounded_multiple)):
        if key not in derived or derived[key] != value:
            derived[key] = value
            changed = True
    if derived.get('kelly') != kelly:
        derived['kelly'] = kelly
        changed = True
    config['derived'] = derived
    return changed


def _parse_iso_date(raw: Any) -> date | None:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if hasattr(raw, 'strftime'):
        try:
            return date.fromisoformat(raw.strftime('%Y-%m-%d'))
        except (TypeError, ValueError):
            return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except (TypeError, ValueError):
        return None


def _to_positive_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric) or numeric <= 0:
        return None
    return numeric


def _extract_weekly_prices_from_history(history: Any) -> list[dict[str, Any]]:
    if history is None:
        return []
    try:
        close_series = history['Close']
    except (KeyError, TypeError, IndexError):
        return []
    if not hasattr(close_series, 'items'):
        return []
    by_date: dict[str, float] = {}
    for idx, raw_close in close_series.items():
        parsed_date = _parse_iso_date(idx)
        numeric_close = _to_positive_float(raw_close)
        if parsed_date is not None and numeric_close is not None:
            by_date[parsed_date.isoformat()] = maybe_round(numeric_close)
    return [{"d": day, "c": by_date[day]} for day in sorted(by_date)]


def _load_legacy_weekly_prices_window(
    symbol: str, *, lookback_days: int = 730
) -> list[dict[str, Any]]:
    if not HISTORICAL_PRICES_FILE.exists():
        return []
    try:
        payload = load_json(HISTORICAL_PRICES_FILE)
    except Exception as e:
        logging.warning(f"Failed to read legacy historical prices: {e}")
        return []
    raw_series = payload.get(symbol) or payload.get(symbol.upper())
    if not isinstance(raw_series, dict):
        return []
    parsed_points: list[tuple[date, float]] = []
    for raw_day, raw_close in raw_series.items():
        parsed_date = _parse_iso_date(raw_day)
        numeric_close = _to_positive_float(raw_close)
        if parsed_date is not None and numeric_close is not None:
            parsed_points.append((parsed_date, numeric_close))
    if not parsed_points:
        return []
    parsed_points.sort(key=lambda item: item[0])
    cutoff = parsed_points[-1][0] - timedelta(days=lookback_days)
    weekly: dict[tuple[int, int], tuple[str, float]] = {}
    for parsed_date, numeric_close in parsed_points:
        if parsed_date < cutoff:
            continue
        iso = parsed_date.isocalendar()
        weekly[(iso.year, iso.week)] = (parsed_date.isoformat(), maybe_round(numeric_close))
    return [{"d": day, "c": close} for day, close in sorted(weekly.values(), key=lambda x: x[0])]


def _load_legacy_weekly_prices(symbol: str) -> list[dict[str, Any]]:
    return _load_legacy_weekly_prices_window(symbol, lookback_days=730)


def _build_extended_weekly_prices(
    symbol: str, recent_prices: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for pt in _load_legacy_weekly_prices_window(symbol, lookback_days=1825):
        merged[pt["d"]] = pt
    for pt in recent_prices:
        if isinstance(pt, dict) and isinstance(pt.get("d"), str):
            merged[pt["d"]] = pt
    return [merged[day] for day in sorted(merged)]


def _load_cached_eps(symbol: str) -> list[dict[str, Any]]:
    if not EPS_CACHE_FILE.exists():
        return []
    try:
        payload = load_json(EPS_CACHE_FILE)
    except Exception as e:
        logging.warning(f"Failed to read cached EPS file: {e}")
        return []
    entry = payload.get(symbol) or payload.get(symbol.upper())
    points = entry.get('points') if isinstance(entry, dict) else None
    if not isinstance(points, dict):
        return []
    by_date: dict[str, float] = {}
    for raw_day, raw_eps in points.items():
        parsed_date = _parse_iso_date(raw_day)
        numeric_eps = _to_finite_opt(raw_eps)
        if parsed_date is not None and numeric_eps is not None:
            by_date[parsed_date.isoformat()] = maybe_round(numeric_eps)
    return [{"d": day, "v": by_date[day]} for day in sorted(by_date)]


def _load_existing_history(symbol: str) -> dict[str, Any] | None:
    path = ANALYSIS_DIR / f"{symbol.upper()}.history.json"
    if not path.exists():
        return None
    try:
        payload = load_json(path)
        return payload if isinstance(payload, dict) else None
    except Exception as e:
        logging.warning(f"Failed to read existing history for {symbol}: {e}")
        return None


def _is_gate1_broken(config: dict[str, Any]) -> bool:
    belief = config.get('belief_state')
    if isinstance(belief, dict):
        tip = belief.get('thesis_intact_probability')
        if _is_finite_number(tip) and float(tip) < 0.15:
            return True
    journal = config.get('decision_journal')
    if isinstance(journal, list) and journal:
        entries = [
            (str(item.get('date') or ''), idx, item)
            for idx, item in enumerate(journal)
            if isinstance(item, dict)
        ]
        if entries:
            entries.sort(key=lambda row: (row[0], row[1]))
            action = str(entries[-1][2].get('action') or '').strip().upper()
            if action in {'CLOSE_LONG', 'EXIT'}:
                return True
    return False


def _normalize_config_for_bands(raw: dict[str, Any], symbol: str | None = None) -> dict[str, Any]:
    sym = str(raw.get('symbol') or symbol or '').strip().upper() or 'TICKER'
    normalized = ensure_structure(sym, copy.deepcopy(raw))
    market = normalized.get('market')
    if isinstance(market, dict) and not _is_finite_number(market.get('eps')):
        derive_market_eps(market, {"price": market.get("price"), "pe": market.get("pe")})
    return normalized


def _renormalize_legacy_scenario_probs(normalized: dict[str, Any]) -> None:
    scenarios = normalized.get('scenarios')
    if not isinstance(scenarios, list):
        return
    active = [
        sc
        for sc in scenarios
        if isinstance(sc, dict) and not str(sc.get('name', '')).startswith('RETIRED')
    ]
    if not active:
        return
    prob_sum = sum(float(sc.get('prob') or 0.0) for sc in active)
    if 0.85 <= prob_sum <= 1.15 and not math.isclose(prob_sum, 1.0, rel_tol=0.0, abs_tol=1e-9):
        for sc in active:
            sc['prob'] = float(sc.get('prob') or 0.0) / prob_sum


def compute_iso_cagr_bands_from_config(
    config: dict[str, Any],
    *,
    symbol: str | None = None,
    normalize_legacy_probs: bool = False,
) -> dict[str, float] | None:
    """Compute today's iso-CAGR bands (strongBuy, buy, fair, sell) and effective EPS."""
    if not isinstance(config, dict):
        return None
    normalized = _normalize_config_for_bands(config, symbol)
    if _is_gate1_broken(normalized):
        return None
    if normalize_legacy_probs:
        _renormalize_legacy_scenario_probs(normalized)
    metrics = _compute_scenario_metrics(normalized)
    if metrics is None:
        return None

    expected_multiple, _, _ = metrics
    prefs = normalized['model']['preferences']
    overrides = prefs.get('overrides', {})
    market = normalized['market']
    price = overrides.get('price', market.get('price'))
    eps = overrides.get('eps', market.get('eps'))
    horizon = prefs.get('horizon')
    target = prefs.get('targetCagr', PREFERENCE_DEFAULTS['targetCagr'])
    bench_raw = prefs.get('benchmark')
    bench = bench_raw.get('value', 0.065) if isinstance(bench_raw, dict) else bench_raw
    rf = prefs.get('riskFreeRate', 0.04)

    if not all(_is_finite_number(v) for v in (price, eps, horizon, target, bench, rf)):
        return None
    horizon_val = float(horizon)
    target_val = float(target)
    bench_val = float(bench)
    rf_val = float(rf)
    strong_val = target_val + 0.05
    if horizon_val <= 0 or any(1.0 + r <= 0 for r in (target_val, bench_val, rf_val, strong_val)):
        return None

    ettv = expected_multiple * float(price)
    if not math.isfinite(ettv) or ettv <= 0:
        return None
    return {
        "strongBuy": round(ettv / (1.0 + strong_val) ** horizon_val, 4),
        "buy": round(ettv / (1.0 + target_val) ** horizon_val, 4),
        "fair": round(ettv / (1.0 + bench_val) ** horizon_val, 4),
        "sell": round(ettv / (1.0 + rf_val) ** horizon_val, 4),
        "eps": round(float(eps), 4),
    }


def _parse_valuation_entry(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    day_val = _parse_iso_date(raw.get("d"))
    if day_val is None:
        return None
    bands: dict[str, Any] = {"d": day_val.isoformat()}
    for key in ("strongBuy", "buy", "fair", "sell"):
        num = _to_positive_float(raw.get(key))
        if num is None:
            return None
        bands[key] = maybe_round(num)
    eps_num = _to_positive_float(raw.get("eps"))
    if eps_num is not None:
        bands["eps"] = maybe_round(eps_num)
    return bands


def _load_existing_valuation_history(
    existing_history: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    by_date: dict[str, dict[str, Any]] = {}
    if not isinstance(existing_history, dict):
        return by_date
    raw_list = existing_history.get("valuationHistory")
    if not isinstance(raw_list, list):
        return by_date
    for item in raw_list:
        parsed = _parse_valuation_entry(item)
        if parsed is not None:
            by_date[parsed["d"]] = parsed
    return by_date


def _extract_git_valuation_history(symbol: str) -> dict[str, dict[str, Any]]:
    by_date: dict[str, dict[str, Any]] = {}
    rel_path = f"data/analysis/{symbol.upper()}.json"
    try:
        log_proc = subprocess.run(
            ["git", "log", "--format=%H %cd", "--date=short", "--", rel_path],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except Exception:
        return by_date
    if log_proc.returncode != 0 or not log_proc.stdout.strip():
        return by_date

    sha_by_date: dict[str, str] = {}
    for line in log_proc.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) != 2:
            continue
        sha, day_str = parts
        if _parse_iso_date(day_str) is not None and day_str not in sha_by_date:
            sha_by_date[day_str] = sha

    for day_str in sorted(sha_by_date):
        sha = sha_by_date[day_str]
        try:
            show_proc = subprocess.run(
                ["git", "show", f"{sha}:{rel_path}"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if show_proc.returncode != 0:
                continue
            cfg = json.loads(show_proc.stdout)
        except Exception:
            continue
        bands = compute_iso_cagr_bands_from_config(cfg, symbol=symbol, normalize_legacy_probs=True)
        if bands is not None:
            by_date[day_str] = {"d": day_str, **bands}
    return by_date


def _bands_materially_changed(prev: dict[str, Any], curr: dict[str, Any]) -> bool:
    for key in ("strongBuy", "buy", "fair", "sell"):
        prev_val = float(prev[key])
        curr_val = float(curr[key])
        diff = abs(curr_val - prev_val)
        if diff >= 0.05 and (diff / max(prev_val, 1e-9)) >= 0.005:
            return True
    return False


def _compact_valuation_history(by_date: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if not by_date:
        return []
    ordered = [by_date[day] for day in sorted(by_date)]
    if len(ordered) <= 2:
        return ordered
    compacted: list[dict[str, Any]] = [ordered[0]]
    for entry in ordered[1:-1]:
        if _bands_materially_changed(compacted[-1], entry):
            compacted.append(entry)
    if ordered[-1]["d"] != compacted[-1]["d"]:
        compacted.append(ordered[-1])
    return compacted


def _apply_valuation_restatements(
    by_date: dict[str, dict[str, Any]],
    current_config: dict[str, Any] | None,
    symbol: str,
) -> None:
    if not isinstance(current_config, dict) or not by_date:
        return
    raw_rules = current_config.get("valuation_restatements")
    if not isinstance(raw_rules, list) or not raw_rules:
        return
    live_bands = compute_iso_cagr_bands_from_config(current_config, symbol=symbol)
    if live_bands is None:
        return
    live_eps = float(live_bands.get("eps") or 0.0)

    windows: list[tuple[str, str]] = []
    for rule in raw_rules:
        if not isinstance(rule, dict):
            continue
        start_d = _parse_iso_date(rule.get("from"))
        end_d = _parse_iso_date(rule.get("to"))
        if start_d is not None and end_d is not None and start_d <= end_d:
            windows.append((start_d.isoformat(), end_d.isoformat()))
    if not windows:
        return

    for day_str, entry in by_date.items():
        if not any(start_s <= day_str <= end_s for start_s, end_s in windows):
            continue
        entry_eps = _to_positive_float(entry.get("eps"))
        scale = (entry_eps / live_eps) if (entry_eps is not None and live_eps > 0.0) else 1.0
        for key in ("strongBuy", "buy", "fair", "sell"):
            entry[key] = maybe_round(float(live_bands[key]) * scale)


def build_valuation_history(
    symbol: str,
    current_config: dict[str, Any] | None = None,
    *,
    existing_history: dict[str, Any] | None = None,
    include_git: bool = True,
    restated: bool = False,
) -> list[dict[str, Any]]:
    """Merge existing PIT bands, git thesis history, and the live config snapshot."""
    by_date = _load_existing_valuation_history(existing_history)
    if include_git and not (existing_history or {}).get("valuationHistoryFrozen"):
        # Older generated histories can include retrospective corrections. Discard
        # those windows before reconstruction, including on shallow checkouts.
        for rule in (current_config or {}).get("valuation_restatements") or []:
            if isinstance(rule, dict):
                start, end = str(rule.get("from")), str(rule.get("to"))
                by_date = {k: v for k, v in by_date.items() if not start <= k <= end}
        by_date = {**_extract_git_valuation_history(symbol), **by_date}
    if isinstance(current_config, dict):
        as_of = _parse_iso_date((current_config.get("meta") or {}).get("asOf"))
        day_str = (as_of or datetime.now(timezone.utc).date()).isoformat()
        if day_str not in by_date and freshness.eligibility(current_config).standard:
            bands = compute_iso_cagr_bands_from_config(current_config, symbol=symbol)
            if bands is not None:
                by_date[day_str] = {"d": day_str, **bands}
    if restated:
        _apply_valuation_restatements(by_date, current_config, symbol)
    return [by_date[d] for d in sorted(by_date)]


def build_ticker_history(
    symbol: str,
    ticker: Any = None,
    *,
    xbrl_eps: list[dict[str, Any]] | None = None,
    existing_history: dict[str, Any] | None = None,
    valuation_history: list[dict[str, Any]] | None = None,
    stages: snapshot.Stages | None = None,
) -> Dict[str, Any]:
    """Build compact 2Y weekly close + TTM EPS + PIT valuation history."""
    symbol_upper = symbol.upper()
    prices: list[dict[str, Any]] = []
    price_basis = "legacyClose"
    price_basis_verified = False

    if ticker is None and yf is not None:
        try:
            ticker = yf.Ticker(symbol_upper)
        except Exception as e:
            logging.warning(f"Failed to create yfinance Ticker for {symbol_upper}: {e}")

    if ticker is not None and hasattr(ticker, "history"):
        try:
            raw_hist = ticker.history(period='2y', interval='1wk', auto_adjust=False)
            prices = _extract_weekly_prices_from_history(raw_hist)
            if prices:
                price_basis = "rawClose"
                price_basis_verified = True
        except Exception as e:
            logging.warning(f"Failed to fetch weekly history for {symbol_upper}: {e}")

    if not prices:
        prices = _load_legacy_weekly_prices(symbol_upper)

    pit_eps: list[dict[str, Any]] = []
    if isinstance(xbrl_eps, list):
        for item in xbrl_eps:
            if not isinstance(item, dict):
                continue
            day_str = _parse_iso_date(item.get("d"))
            eps_num = _to_finite_opt(item.get("v"))
            if day_str is not None and eps_num is not None:
                pit_eps.append({"d": day_str.isoformat(), "v": maybe_round(eps_num)})

    # Pre-conversion SEC histories stored USD per ordinary share, even when certified.
    ads = symbol_upper in ADS_RATIOS
    cached_ads = (existing_history or {}).get("xbrlShareBasis") == "USD/ADS"
    if (ads and not cached_ads) or xbrl_eps == []:
        existing_history = None
    if pit_eps:
        eps_series = pit_eps
        eps_certified = True
    elif (
        isinstance(existing_history, dict)
        and existing_history.get("epsPointInTimeCertified") is True
        and isinstance(existing_history.get("eps"), list)
        and existing_history["eps"]
    ):
        eps_series = list(existing_history["eps"])
        eps_certified = True
    else:
        eps_series = _load_cached_eps(symbol_upper)
        eps_certified = False

    if pit_eps:
        extended_prices = _build_extended_weekly_prices(symbol_upper, prices)
        dates = [pt["d"] for pt in prices]
        if (
            stages
            and stages.unchanged("peBands", [extended_prices, pit_eps, dates])
            and existing_history
        ):
            pe_ref_history = existing_history["peReferenceHistory"]
        else:
            pe_ref_history = compute_pit_pe_reference_bands(
                extended_prices,
                pit_eps,
                target_dates=dates,
            )
    elif isinstance(existing_history, dict) and isinstance(
        existing_history.get("peReferenceHistory"), list
    ):
        pe_ref_history = list(existing_history["peReferenceHistory"])
    else:
        pe_ref_history = []

    return {
        "symbol": symbol_upper,
        "asOf": datetime.now(timezone.utc).isoformat(),
        "priceBasis": price_basis,
        "priceBasisVerified": price_basis_verified,
        "epsPointInTimeCertified": eps_certified,
        **({"xbrlShareBasis": "USD/ADS"} if ads and (cached_ads or xbrl_eps is not None) else {}),
        "prices": prices,
        "eps": eps_series,
        "valuationHistoryFrozen": True,
        "valuationHistory": valuation_history if valuation_history is not None else [],
        "peReferenceHistory": pe_ref_history,
    }


def _share_units_match(market: dict[str, Any], count: Any) -> bool | None:
    """Return None when the reported share basis cannot be checked against market units."""
    shares = _to_positive_float(count)
    cap = _to_positive_float(market.get("marketCap"))
    price = _to_positive_float(market.get("price"))
    if shares is None or cap is None or price is None:
        return None
    return 0.67 <= shares * price / cap <= 1.5


def _apply_xbrl_fundamentals(
    market: dict[str, Any],
    prices: list[dict[str, Any]],
    xbrl_bundle: dict[str, Any] | None,
    stages: snapshot.Stages | None = None,
) -> bool:
    """Publish only current, unit-checked ownership data alongside the valuation inputs."""
    bundle = xbrl_bundle if isinstance(xbrl_bundle, dict) else {}
    share_unit_mismatch = _share_units_match(market, bundle.get("ttmShares")) is False
    report = bundle.get("lookthrough")
    if (
        isinstance(report, dict)
        and report.get("currency") == market.get("currency") == "USD"
        # Cash flow can lag the latest disclosure, leaving ttmShares on a prior period.
        and _share_units_match(market, report.get("dilutedShares"))
    ):
        changed = market.get("lookthrough") != report
        market["lookthrough"] = report
    else:
        changed = "lookthrough" in market
        market.pop("lookthrough", None)
    if not isinstance(xbrl_bundle, dict):
        return changed

    for key in ("fcfPerShare", "sbcAdjustedFcfPerShare", "fcfConversion", "netShareChange3y"):
        if share_unit_mismatch and key in ("fcfPerShare", "sbcAdjustedFcfPerShare"):
            if key in market:
                del market[key]
                changed = True
            continue
        val = xbrl_bundle.get(key)
        if _is_finite_number(val):
            rounded = maybe_round(float(val))
            if market.get(key) != rounded:
                market[key] = rounded
                changed = True
        elif key != "netShareChange3y" and key in xbrl_bundle and key in market:
            del market[key]
            changed = True

    stability = xbrl_bundle.get("fundamentalStability")
    if isinstance(stability, dict) and any(v is not None for v in stability.values()):
        if market.get("fundamentalStability") != stability:
            market["fundamentalStability"] = stability
            changed = True

    if "pitEps" not in xbrl_bundle and not share_unit_mismatch:
        return changed
    points = [] if share_unit_mismatch else xbrl_bundle.get("pitEps") or []
    latest = _to_finite_opt(points[-1].get("v")) if points else None
    if (
        stages
        and stages.unchanged("multiples", [prices, points])
        and market.get("historicalMultiples")
    ):
        return changed
    hist_mults = compute_historical_multiples(prices, points) if latest and latest > 0 else None
    if hist_mults is None:
        return market.pop("historicalMultiples", None) is not None or changed
    if market.get("historicalMultiples") != hist_mults:
        market["historicalMultiples"] = hist_mults
        changed = True

    return changed


def _remove_orphans(tracked_symbols: list[str]) -> None:
    for path in ANALYSIS_DIR.glob('*.json'):
        if path.name in NON_TICKER_ANALYSIS_FILES:
            continue
        if path.name.endswith('.history.json'):
            history_symbol = path.name[: -len('.history.json')]
            if history_symbol not in tracked_symbols:
                path.unlink()
            continue
        if path.stem not in tracked_symbols:
            path.unlink()


def _sync_rates(
    config: dict, report: dict, auto: bool, stages: snapshot.Stages | None = None
) -> bool:
    derived = config.setdefault("derived", {})
    if stages and not (auto and config["symbol"] == "ANET"):
        # ANET's curve fetches independent annual, monthly and peer observations.
        market = dict(config["market"])
        market["marketDataUpdatedAt"] = (market.get("marketDataUpdatedAt") or "")[:10]
        if market.get("consensus"):
            market["consensus"] = {k: v for k, v in market["consensus"].items() if k != "asOf"}
        evidence = evidence_dir(ANALYSIS_DIR) / f"{config['symbol']}.jsonl"
        base = {k: v for k, v in report.items() if k != "symbols"}
        fields = (
            "symbol",
            "model",
            "position",
            "risk",
            "belief_state",
            "decision_journal",
            "predictions",
        )
        if stages.unchanged(
            "rates",
            [
                base,
                auto,
                snapshot.fingerprint(evidence) if auto else None,
                freshness.eligibility(config).value,
                config["refresh"].get("matchedGrowth"),
                market,
                snapshot.scenario_inputs(config),
                {k: config.get(k) for k in fields},
            ],
        ):
            if "symbols" in report:
                row = {k: v for k, v in derived["rateSensitivity"].items() if k not in base}
                row.update(
                    {
                        k: derived[k]
                        for k in ("fundamental", "marketAdjusted")
                        if derived[k] is not None
                    }
                )
                report["symbols"][config["symbol"]] = row
            return False
    updates = rate_sensitivity.snapshot(config, report, ANALYSIS_DIR if auto else None)
    if all(derived.get(k) == v for k, v in updates.items()):
        return False
    derived.update(updates)
    return True


def main() -> None:
    # parse_known_args (not parse_args): direct main() callers in tests run
    # under pytest's argv, which must not abort the sync.
    parser = argparse.ArgumentParser(
        description="Normalize data/analysis/*.json configs, refresh market blocks, "
        "and delete configs outside holdings ∪ watchlist."
    )
    parser.add_argument(
        "--ticker",
        help="Scope the market-data refresh and file rewrite to a single tracked "
        "ticker; other configs are read (for index/timeline rebuilds) but never "
        "modified. Use after a single-ticker thesis update to avoid dirtying "
        "unrelated configs with incidental market refreshes.",
    )
    parser.add_argument(
        "--rates-only",
        action="store_true",
        help="Refresh rates on existing snapshots without refreshing market data or history",
    )
    parser.add_argument(
        "--guarded",
        action="store_true",
        help="Track source clocks and enforce per-output freshness",
    )
    parser.add_argument(
        "--full-rebuild", action="store_true", help="Ignore cached computation keys"
    )
    parser.add_argument("--rates-csv", type=Path, help="Official Treasury CSV in percent units")
    parser.add_argument("--rate-summary", type=Path, help="Append a Markdown rate report")
    parser.add_argument(
        "-auto",
        "--auto",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Adopt validated estimates in the market case (default)",
    )
    args = parser.parse_known_args()[0]
    scoped = args.ticker.upper() if args.ticker else None
    if not FUND_FILE.exists():
        raise SystemExit(f"Missing fund data file: {FUND_FILE}")
    if not HOLDINGS_FILE.exists():
        raise SystemExit(f"Missing holdings file: {HOLDINGS_FILE}")

    if source_path(INDEX_FILE) != INDEX_FILE:
        args.guarded = True
    publishing = args.guarded and not scoped and not args.rates_only
    captured = snapshot.inputs(ANALYSIS_DIR) if publishing else {}
    previous = snapshot.read_manifest(ANALYSIS_DIR) if publishing and not args.full_rebuild else {}
    entries: dict[str, dict] = {}
    pending: dict[Path, dict] = {}
    fund_prices = load_json(FUND_FILE)
    holdings = load_json(HOLDINGS_FILE)
    holding_symbols = sorted(holdings.keys())
    watchlist_symbols = load_watchlist(WATCHLIST_FILE)
    tracked_symbols = sorted(set(holding_symbols) | set(watchlist_symbols))

    if scoped and scoped not in tracked_symbols:
        raise SystemExit(f"--ticker {scoped} is not in holdings ∪ watchlist {tracked_symbols}")

    report = rate_sensitivity.start_report(datetime.now(timezone.utc).date(), args.rates_csv)
    updated = 0
    configs_cache: Dict[str, dict] = {}

    for symbol in tracked_symbols:
        config_path = ANALYSIS_DIR / f"{symbol}.json"
        if args.rates_only:
            if config_path.exists() and (not scoped or symbol == scoped):
                config = load_json(config_path)
                if config.get("symbol") != symbol:
                    raise ValueError(f"Symbol mismatch in {config_path}")
                if compose(config_path, config) != config:
                    raise ValueError(f"{symbol} assumptions changed. Run a ticker sync first.")
                if _sync_rates(config, report, args.auto):
                    save_json(config_path, config)
                    updated += 1
            continue
        if scoped and symbol != scoped:
            # Scoped mode: read-only for other tickers — no default-config
            # creation, no market refresh, no rewrite.
            if config_path.exists():
                configs_cache[symbol] = ensure_structure(symbol, load_json(config_path))
            continue
        if not config_path.exists() and source_path(config_path) == config_path:
            raw_config: dict[str, Any] = {
                'symbol': symbol,
                'name': symbol,
                'meta': {
                    'schemaVersion': SCHEMA_VERSION,
                    'asOf': datetime.now(timezone.utc).isoformat(),
                    'timezone': 'UTC',
                    'source': 'analysis-sync',
                },
                'model': {
                    'version': MODEL_VERSION,
                    'engine': dict(ENGINE_DEFAULT),
                    'preferences': dict(PREFERENCE_DEFAULTS),
                },
                'market': {},
                'risk': {'estimateSource': 'historical', 'correlations': None},
                'position': {
                    'currentWeight': None,
                    'targetWeight': None,
                    'maxKellyWeight': None,
                    'portfolioId': None,
                    'constraints': dict(CONSTRAINT_DEFAULTS),
                },
                'scenarios': DEFAULT_SCENARIOS,
                'derived': {
                    'expectedCagr': None,
                    'expectedMultiple': None,
                    'fairValueRange': None,
                    'kelly': {'fullKelly': None, 'scaledKelly': None},
                },
            }
        else:
            raw_config = load_json(config_path) if config_path.exists() else {}
        existing_history = _load_existing_history(symbol)
        stages = (
            snapshot.Stages(
                snapshot.previous_keys(previous, captured["engine"], raw_config, existing_history)
            )
            if publishing
            else None
        )
        original = copy.deepcopy(raw_config)
        raw_config = compose(config_path, raw_config)
        prior_keys = (
            set(raw_config.get("model", {}).get("preferences", {}).get("overrides") or {})
            if args.guarded or "refresh" in raw_config
            else set()
        )
        config = ensure_structure(symbol, raw_config)
        if prior_keys - set(config["model"]["preferences"]["overrides"]):
            raise ValueError(
                f"{symbol} has unsupported override metadata. Register the field before sync."
            )
        preferences = config['model']['preferences']
        overrides = preferences.get('overrides', {})
        market = config['market']
        changed = config != original

        previous_earnings = market.get("nextEarningsDate")
        price_override = overrides.get('price')
        price = fund_prices.get(symbol)
        guarded = args.guarded or "refresh" in config
        try:
            market_metadata = fetch_market_metadata(symbol)
        except Exception:
            logging.exception("Market refresh failed for %s", symbol)
            market_metadata = {}
        if (
            guarded
            and symbol in CURRENCY_CONVERSION_TICKERS
            and not freshness.recent(
                load_json(FX_FILE).get("last_updated") if FX_FILE.exists() else None,
                datetime.now(timezone.utc).date(),
                3,
            )
        ):
            for field in ("enterpriseValue", "ebitda", "consensus"):
                market_metadata.pop(field, None)

        if price_override not in (None, 0):
            manual_price = maybe_round(float(price_override))
            if overrides.get('price') != manual_price:
                overrides['price'] = manual_price
                changed = True
        elif price is not None:
            market_price = maybe_round(float(price))
            if market.get('price') != market_price:
                market['price'] = market_price
                changed = True

        if (
            market_metadata.get("marketDataUpdatedAt")
            and not market_metadata.get("consensus")
            and isinstance(market.get("consensus"), dict)
        ):
            market["consensus"].setdefault("asOf", market.get("marketDataUpdatedAt"))
        for key, value in market_metadata.items():
            if key in (
                "splitEpoch",
                "quoteEpoch",
                "volatilityThrough",
                "volatilitySamples",
                "volatilityMethod",
            ):
                continue
            if value in (None, 'None'):
                continue
            normalized = maybe_round(value)
            if key == 'volatility':
                risk = config['risk']
                if risk.get('volatility') != normalized:
                    risk['volatility'] = normalized
                    changed = True
            else:
                if market.get(key) != normalized:
                    market[key] = normalized
                    changed = True

        if _validate_cached_consensus(market):
            changed = True

        if "nextEarningsDate" in market:
            next_day = _parse_iso_date(market["nextEarningsDate"])
            if next_day is None or next_day < datetime.now(timezone.utc).date():
                del market["nextEarningsDate"]
                changed = True

        if derive_market_eps(market, market_metadata):
            changed = True

        eff_eps = (
            overrides.get('eps')
            if _is_finite_number(overrides.get('eps')) and float(overrides['eps']) > 0
            else market.get('eps')
        )
        fwd_eps = market.get('forwardEps')
        if (
            overrides.get('epsBasis') != 'taxedOperating'
            and _is_finite_number(eff_eps)
            and float(eff_eps) > 0
            and _is_finite_number(fwd_eps)
            and float(fwd_eps) > 0
        ):
            norm_cons = round((float(fwd_eps) / float(eff_eps)) - 1.0, 4)
            if market.get('consensusEpsCagr2y') != norm_cons:
                market['consensusEpsCagr2y'] = norm_cons
                changed = True

        ev = market.get('enterpriseValue')
        ebitda = market.get('ebitda')
        if isinstance(ev, (int, float)) and isinstance(ebitda, (int, float)) and abs(ebitda) > 1e-6:
            ratio = maybe_round(ev / ebitda)
            if market.get('evToEbitda') != ratio:
                market['evToEbitda'] = ratio
                changed = True

        if guarded:
            freshness.record(
                config,
                market_metadata,
                set(MARKET_FIELD_MAP)
                | {"consensus", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "enterpriseFx"},
                datetime.now(timezone.utc),
                previous_earnings,
            )
            changed = True
        shares_value = holdings.get(symbol, {}).get('shares') if symbol in holdings else 0
        if shares_value is not None:
            try:
                shares = float(shares_value)
                position = config['position']
                if position.get('shares') != shares:
                    position['shares'] = shares
                    changed = True
            except ValueError as e:
                logging.warning(f"Failed to update shares for {symbol}: {e}")

        xbrl_bundle = fetch_xbrl_fundamentals(symbol)
        share_mismatch = (
            xbrl_bundle is not None
            and _share_units_match(market, xbrl_bundle.get("ttmShares")) is False
        )
        xbrl_eps = [] if share_mismatch else (xbrl_bundle or {}).get("pitEps")
        insider_summary = fetch_insider_activity(symbol)
        if isinstance(insider_summary, dict) and market.get("insiderActivity") != insider_summary:
            market["insiderActivity"] = insider_summary
            changed = True

        if guarded:
            from scripts.analysis.valuation_refresh import prepare

            prepare(config, ANALYSIS_DIR, datetime.now(timezone.utc).date())
        if recompute_derived(config, stages):
            changed = True

        if changed:
            config["meta"]["asOf"] = datetime.now(timezone.utc).isoformat()
        valuation_history = build_valuation_history(
            symbol,
            config,
            existing_history=existing_history,
            include_git=(ANALYSIS_DIR == _DEFAULT_ANALYSIS_DIR),
        )
        history_payload = build_ticker_history(
            symbol,
            xbrl_eps=xbrl_eps,
            existing_history=existing_history,
            valuation_history=valuation_history,
            stages=stages,
        )
        if guarded and history_payload.get("priceBasisVerified") and yf is not None:
            from scripts.analysis.daily_bars import attach

            attach(history_payload, yf.Ticker)
        if config.get("valuation_restatements"):
            history_payload["restatedValuationHistory"] = build_valuation_history(
                symbol, config, existing_history=history_payload, include_git=False, restated=True
            )
        if (
            symbol in ADS_RATIOS
            and xbrl_bundle is None
            and history_payload.get("xbrlShareBasis") != "USD/ADS"
        ):
            # An offline run must not preserve ordinary-share multiples or cash flows.
            xbrl_bundle = {"pitEps": [], "fcfPerShare": None, "sbcAdjustedFcfPerShare": None}
        if guarded:
            market.pop("fundamentalStability", None)
        if _apply_xbrl_fundamentals(
            market, history_payload.get("prices") or [], xbrl_bundle, stages
        ):
            changed = True

        if guarded:
            freshness.filings(
                config,
                xbrl_bundle,
                insider_summary,
                datetime.now(timezone.utc).date(),
                share_mismatch=share_mismatch,
            )
            from scripts.analysis.valuation_refresh import estimate

            estimate(
                config,
                history_payload,
                (xbrl_bundle or {}).get("firstFilings"),
                stages=stages,
                previous=original.get("refresh", {}).get("estimates"),
            )
        if changed:
            config['meta']['asOf'] = datetime.now(timezone.utc).isoformat()
        if _sync_rates(config, report, args.auto, stages) or changed:
            pending[config_path] = config
            updated += 1
        configs_cache[symbol] = config
        if (
            existing_history
            and dict(history_payload, asOf=existing_history.get("asOf")) == existing_history
        ):
            history_payload = existing_history
        else:
            pending[ANALYSIS_DIR / f"{symbol}.history.json"] = history_payload
        if stages:
            entries[symbol] = snapshot.entry(config, history_payload, stages)

    print(f"Updated {updated} analysis config(s)")

    if args.rate_summary:
        with args.rate_summary.open("a", encoding="utf-8") as output:
            print(rate_sensitivity.summary(report), file=output)
    if args.rates_only:
        return

    index_payload = {
        'tickers': [
            {
                'symbol': symbol,
                'name': configs_cache.get(symbol, {}).get('name', symbol),
                'path': f"../data/analysis/{symbol}.json",
                'historyPath': f"../data/analysis/{symbol}.history.json",
            }
            for symbol in tracked_symbols
        ]
    }
    plans = event_plans(ANALYSIS_DIR, {scoped} if scoped else set(tracked_symbols))
    if publishing and snapshot.inputs(ANALYSIS_DIR) != captured:
        raise ValueError("Valuation inputs changed during sync")
    if source_path(INDEX_FILE) != INDEX_FILE:
        publish_events(ANALYSIS_DIR, plans, scoped)
    _remove_orphans(tracked_symbols)
    for path, payload in pending.items():
        save_json(path, payload)
    save_json(INDEX_FILE, index_payload)
    if publishing:
        snapshot.publish(ANALYSIS_DIR, captured, index_payload, entries)
    if args.rate_summary and args.guarded and not scoped:
        from scripts.analysis.valuation_refresh import review_summary

        with args.rate_summary.open("a", encoding="utf-8") as output:
            print(review_summary(ANALYSIS_DIR), file=output)


if __name__ == "__main__":
    main()
