"""Munger Quality & Fat-Pitch Deterministic Screener (scripts/analysis/screener.py).

Screens the curated circle-of-competence universe (data/analysis/screener_universe.json)
plus optional Anki 金融-deck seeds (gitignored .agents/state/anki_screener_seeds.json)
on deterministic QMJ quality, valuation, and inversion disqualifiers, ranking low-DD-effort
WARM candidates highest within each valuation bucket.

Outputs go strictly to stdout and gitignored .agents/state/screener_candidates.json
(never modifies data/analysis/watchlist.json or any git-tracked file).
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yfinance as yf  # type: ignore[import-untyped]
except Exception:
    yf = None

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.anki_prior import (
    DEFAULT_CACHE_PATH as DEFAULT_ANKI_CACHE_PATH,
)
from scripts.analysis.anki_prior import (
    DEFAULT_CONFIG_PATH as DEFAULT_ANKI_CONFIG_PATH,
)
from scripts.analysis.anki_prior import (
    _centrality_percentiles,
    _pagerank_percentiles,
)
from scripts.analysis.anki_screener_seed import (
    SHARE_CLASS_CANONICAL,
    build_corpus_search_index,
    build_peer_graph_centroid,
    compute_holding_overlap,
    find_direct_ticker_guids,
    load_known_tickers,
    load_or_build_anki_context,
    score_ticker_competence,
)
from scripts.analysis.sync_configs import load_watchlist
from scripts.analysis.yahoo_csv import import_yahoo_csv
from scripts.utils.yf_cache import configure_yfinance_cache

if yf is not None:
    configure_yfinance_cache(yf)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
DEFAULT_UNIVERSE_PATH = DEFAULT_ANALYSIS_DIR / "screener_universe.json"
DEFAULT_HOLDINGS_PATH = DEFAULT_ROOT_DATA_DIR / "holdings_details.json"
DEFAULT_WATCHLIST_PATH = DEFAULT_ANALYSIS_DIR / "watchlist.json"
DEFAULT_CACHE_PATH = ROOT / ".agents" / "state" / "screener_cache.json"
DEFAULT_MARKET_CACHE_PATH = ROOT / ".agents" / "state" / "screener_market_cache.json"
DEFAULT_OUT_PATH = ROOT / ".agents" / "state" / "screener_candidates.json"
DEFAULT_PUBLIC_OUT_PATH = DEFAULT_ANALYSIS_DIR / "screener_public.json"
DEFAULT_COMPETENCE_PATH = DEFAULT_ANALYSIS_DIR / "anki_competence.json"
DEFAULT_CACHE_TTL_HOURS = 24.0
DEFAULT_MARKET_CACHE_TTL_HOURS = 168.0
DEFAULT_MARKET_LIMIT = 50

BUCKET_RANK: dict[str, int] = {
    "FAT_PITCH": 4,
    "QUALITY_WATCH": 3,
    "PASS": 2,
    "REJECT": 1,
}
DD_TIER_RANK: dict[str, int] = {
    "WARM": 3,
    "PARTIAL": 2,
    "COLD": 1,
    "N/A": 0,
}


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    num = float(value)
    return num if math.isfinite(num) else None


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _linear_score(value: float | None, worst: float, best: float, max_pts: float) -> float:
    if value is None:
        return max_pts * 0.4  # neutral fallback when vendor omits a single metric
    if best > worst:
        frac = (value - worst) / (best - worst)
    else:
        frac = (worst - value) / (worst - best)
    return _clamp(frac, 0.0, 1.0) * max_pts


def _load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def extract_metrics(symbol: str, raw_info: dict[str, Any]) -> dict[str, Any]:
    """Normalize raw yfinance info dictionary into deterministic screening metrics."""
    price = _finite(raw_info.get("currentPrice")) or _finite(raw_info.get("regularMarketPrice"))
    high_52w = _finite(raw_info.get("fiftyTwoWeekHigh"))
    avg_vol = _finite(raw_info.get("averageVolume"))
    ev = _finite(raw_info.get("enterpriseValue"))
    ebitda = _finite(raw_info.get("ebitda"))
    debt = _finite(raw_info.get("totalDebt"))
    cash = _finite(raw_info.get("totalCash"))
    ocf = _finite(raw_info.get("operatingCashflow"))
    fcf = _finite(raw_info.get("freeCashflow"))
    rev = _finite(raw_info.get("totalRevenue"))

    avg_dollar_vol = (avg_vol * price) if (avg_vol is not None and price is not None) else None
    net_debt = (debt - cash) if (debt is not None and cash is not None) else None
    net_debt_ebitda = (
        (net_debt / ebitda)
        if (net_debt is not None and ebitda is not None and ebitda > 0)
        else None
    )
    fcf_margin = (fcf / rev) if (fcf is not None and rev is not None and rev > 0) else None
    fcf_to_ocf = (fcf / ocf) if (fcf is not None and ocf is not None and ocf > 0) else None
    price_cur = str(raw_info.get("currency") or "").strip().upper()
    fin_cur = str(raw_info.get("financialCurrency") or "").strip().upper()
    fx_mismatch = bool(price_cur and fin_cur and price_cur != fin_cur)
    fcf_yield = (
        None
        if fx_mismatch
        else ((fcf / ev) if (fcf is not None and ev is not None and ev > 0) else None)
    )
    ev_ebitda = None if fx_mismatch else _finite(raw_info.get("enterpriseToEbitda"))
    drawdown_52w = (
        (price / high_52w) - 1.0
        if (price is not None and high_52w is not None and high_52w > 0)
        else None
    )

    return {
        "symbol": symbol.upper(),
        "shortName": str(raw_info.get("shortName") or raw_info.get("longName") or symbol.upper()),
        "fxMismatch": fx_mismatch,
        "price": price,
        "fiftyTwoWeekHigh": high_52w,
        "averageVolume": avg_vol,
        "avgDollarVolume": avg_dollar_vol,
        "marketCap": _finite(raw_info.get("marketCap")),
        "enterpriseValue": ev,
        "ebitda": ebitda,
        "totalDebt": debt,
        "totalCash": cash,
        "netDebt": net_debt,
        "netDebtToEbitda": net_debt_ebitda,
        "operatingCashflow": ocf,
        "freeCashflow": fcf,
        "operatingMargins": _finite(raw_info.get("operatingMargins")),
        "grossMargins": _finite(raw_info.get("grossMargins")),
        "returnOnEquity": _finite(raw_info.get("returnOnEquity")),
        "fcfMargin": fcf_margin,
        "fcfToOcf": fcf_to_ocf,
        "fcfYield": fcf_yield,
        "forwardPE": _finite(raw_info.get("forwardPE")),
        "trailingPE": _finite(raw_info.get("trailingPE")),
        "enterpriseToEbitda": ev_ebitda,
        "revenueGrowth": _finite(raw_info.get("revenueGrowth")),
        "drawdownFrom52wHigh": drawdown_52w,
    }


def check_inversion_disqualifiers(metrics: dict[str, Any]) -> list[str]:
    """Return Munger hard-inversion disqualifier codes."""
    flags: list[str] = []
    ocf = metrics.get("operatingCashflow")
    if ocf is not None and ocf <= 0:
        flags.append("NEG_OCF")
    nd_ebitda = metrics.get("netDebtToEbitda")
    if nd_ebitda is not None and nd_ebitda > 3.5:
        flags.append("HIGH_LEVERAGE")
    adv = metrics.get("avgDollarVolume")
    if adv is not None and adv < 5_000_000.0:
        flags.append("ILLIQUID")
    fwd_pe = metrics.get("forwardPE")
    rev_g = metrics.get("revenueGrowth")
    if fwd_pe is not None and fwd_pe > 45.0 and rev_g is not None and rev_g < 0.15:
        flags.append("RICH_SLOW_GROWTH")
    return flags


def _score_balance_sheet(metrics: dict[str, Any]) -> float:
    net_debt = metrics.get("netDebt")
    if net_debt is not None and net_debt <= 0:
        return 25.0
    nd_ebitda = metrics.get("netDebtToEbitda")
    if nd_ebitda is None:
        return 10.0
    if nd_ebitda <= 1.0:
        return 20.0
    if nd_ebitda <= 2.0:
        return 14.0
    if nd_ebitda <= 3.5:
        return 7.0
    return 0.0


def score_quality(metrics: dict[str, Any]) -> float:
    """Compute 0-100 Quality Score across the 4 QMJ pillars (25 pts each)."""
    profitability = _linear_score(metrics.get("operatingMargins"), 0.0, 0.25, 12.5) + _linear_score(
        metrics.get("returnOnEquity"), 0.0, 0.25, 12.5
    )
    cash_conversion = _linear_score(metrics.get("fcfMargin"), 0.0, 0.20, 12.5) + _linear_score(
        metrics.get("fcfToOcf"), 0.0, 0.80, 12.5
    )
    safety = _score_balance_sheet(metrics)
    rev_g = metrics.get("revenueGrowth")
    if rev_g is None:
        growth = 10.0
    elif rev_g >= 0:
        growth = 10.0 + _linear_score(rev_g, 0.0, 0.20, 15.0)
    else:
        growth = _linear_score(rev_g, -0.15, 0.0, 10.0)
    return round(profitability + cash_conversion + safety + growth, 1)


def score_valuation(metrics: dict[str, Any]) -> float:
    """Compute 0-100 Valuation / Fat-Pitch Score across multiples, FCF yield, and drawdown."""
    fwd_pe_pts = _linear_score(metrics.get("forwardPE"), 40.0, 15.0, 25.0)
    ev_ebitda_pts = _linear_score(metrics.get("enterpriseToEbitda"), 30.0, 10.0, 25.0)
    fcf_yield_pts = _linear_score(metrics.get("fcfYield"), 0.0, 0.06, 25.0)
    dd = metrics.get("drawdownFrom52wHigh")
    drawdown_pts = _linear_score(dd, 0.0, -0.30, 25.0) if dd is not None else 5.0
    return round(fwd_pe_pts + ev_ebitda_pts + fcf_yield_pts + drawdown_pts, 1)


def classify_candidate(quality: float, valuation: float, disqualifiers: list[str]) -> str:
    """Assign candidate bucket while enforcing hard inversion disqualifiers."""
    if disqualifiers:
        return "REJECT"
    if quality >= 65.0 and valuation >= 60.0:
        return "FAT_PITCH"
    if quality >= 65.0:
        return "QUALITY_WATCH"
    return "PASS"


def _load_universe(
    universe_path: Path,
    bucket_filter: str | None,
    cli_tickers: str | None,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    raw = _load_json(universe_path)
    raw_buckets = raw.get("buckets") if isinstance(raw, dict) else None
    buckets: dict[str, Any] = raw_buckets if isinstance(raw_buckets, dict) else {}
    entries: dict[str, dict[str, Any]] = {}
    all_keywords: list[str] = []

    if cli_tickers:
        for raw_sym in cli_tickers.split(","):
            sym = raw_sym.strip().upper()
            if sym:
                entries[sym] = {"symbol": sym, "source": "cli", "bucket": "cli", "keywords": []}
        return entries, all_keywords

    for bid, bdata in buckets.items():
        if bucket_filter and bid != bucket_filter:
            continue
        if not isinstance(bdata, dict):
            continue
        kws = [str(k) for k in (bdata.get("keywords") or []) if isinstance(k, str)]
        all_keywords.extend(kws)
        for raw_sym in bdata.get("tickers") or []:
            sym = str(raw_sym).strip().upper()
            if not sym:
                continue
            entries[sym] = {
                "symbol": sym,
                "source": "curated",
                "bucket": str(bid),
                "keywords": kws,
            }
    return entries, all_keywords


def _load_cache(cache_path: Path) -> dict[str, Any]:
    raw = _load_json(cache_path)
    return raw if isinstance(raw, dict) else {}


def _timestamp(value: Any) -> datetime.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.datetime.fromisoformat(value)
        if stamp.tzinfo is not None:
            return stamp.astimezone(datetime.timezone.utc)
    except (ValueError, OverflowError):
        return None
    return None


def _is_fresh(entry: Any, now_utc: datetime.datetime, ttl_hours: float) -> bool:
    if not isinstance(entry, dict) or not isinstance(entry.get("info"), dict):
        return False
    fetched = _timestamp(entry.get("fetchedAt"))
    if fetched is None:
        return False
    age_hours = (now_utc - fetched).total_seconds() / 3600.0
    return 0 <= age_hours <= ttl_hours


def _fetch_yfinance_info(symbol: str) -> dict[str, Any]:
    if yf is None:
        raise RuntimeError("yfinance is not installed")
    info = yf.Ticker(symbol).info
    if not isinstance(info, dict) or not info:
        raise RuntimeError(f"empty yfinance info for {symbol}")
    return info


def _resolve_info_map(
    symbols: list[str],
    cache_path: Path,
    *,
    ttl_hours: float,
    refresh: bool,
    offline: bool,
    now_utc: datetime.datetime | None,
    timestamps: dict[str, str] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    started = now_utc or datetime.datetime.now(datetime.timezone.utc)
    cache = _load_cache(cache_path)
    infos: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []
    cache_dirty = False

    for sym in symbols:
        cached_entry = cache.get(sym)
        if (
            not refresh
            and isinstance(cached_entry, dict)
            and _is_fresh(cached_entry, started, ttl_hours)
        ):
            infos[sym] = cached_entry["info"]
            continue
        if offline:
            if isinstance(cached_entry, dict) and isinstance(cached_entry.get("info"), dict):
                infos[sym] = cached_entry["info"]
            else:
                errors.append({"symbol": sym, "error": "missing cached snapshot in offline mode"})
            continue
        try:
            info = _fetch_yfinance_info(sym)
        except Exception as exc:
            errors.append({"symbol": sym, "error": str(exc)})
            if isinstance(cached_entry, dict) and isinstance(cached_entry.get("info"), dict):
                infos[sym] = cached_entry["info"]
            continue
        infos[sym] = info
        fetched = now_utc or datetime.datetime.now(datetime.timezone.utc)
        cache[sym] = {"fetchedAt": fetched.isoformat(), "info": info}
        cache_dirty = True

    if cache_dirty:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=2) + "\n", encoding="utf-8")
    if timestamps is not None:
        for sym in infos:
            stamp = _timestamp(cache[sym].get("fetchedAt"))
            if stamp is not None:
                timestamps[sym] = stamp.isoformat()
    return infos, errors


def _is_otc_foreign_ordinary(symbol: str) -> bool:
    return len(symbol) == 5 and symbol.isalpha() and symbol.endswith("F")


def _canonical_symbol(symbol: str) -> str:
    return SHARE_CLASS_CANONICAL.get(symbol, symbol)


def _merge_market_entries(entries: dict[str, dict[str, Any]], market_tickers: list[str]) -> None:
    by_canonical: dict[str, str] = {_canonical_symbol(sym): sym for sym in entries}
    for sym in market_tickers:
        if sym in entries:
            if entries[sym]["source"] == "curated":
                entries[sym]["source"] = "cur+mkt"
            continue
        canonical = _canonical_symbol(sym)
        if canonical in by_canonical:
            existing = by_canonical[canonical]
            if entries[existing]["source"] == "curated":
                entries[existing]["source"] = "cur+mkt"
            elif entries[existing]["source"] == "market" and sym == canonical:
                del entries[existing]
                entries[sym] = {
                    "symbol": sym,
                    "source": "market",
                    "bucket": "market_screen",
                    "keywords": [],
                }
                by_canonical[canonical] = sym
            continue
        entries[sym] = {
            "symbol": sym,
            "source": "market",
            "bucket": "market_screen",
            "keywords": [],
        }
        by_canonical[canonical] = sym


def fetch_market_screen_tickers(
    cache_path: Path = DEFAULT_MARKET_CACHE_PATH,
    *,
    limit: int = DEFAULT_MARKET_LIMIT,
    ttl_hours: float = DEFAULT_MARKET_CACHE_TTL_HOURS,
    refresh: bool = False,
    offline: bool = False,
    now_utc: datetime.datetime | None = None,
) -> tuple[list[str], list[dict[str, str]]]:
    """Fetch or replay cached market-wide Munger pre-screen equities via yfinance.screen()."""
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    cached = _load_cache(cache_path)
    raw_tickers = cached.get("tickers")
    cached_syms = (
        [
            sym
            for s in raw_tickers
            if (sym := str(s).strip().upper()) and not _is_otc_foreign_ordinary(sym)
        ][:limit]
        if isinstance(raw_tickers, list)
        else []
    )

    if (
        not refresh
        and cached_syms
        and _is_fresh({"fetchedAt": cached.get("fetchedAt"), "info": {}}, now, ttl_hours)
    ):
        return cached_syms, []

    if offline:
        if cached_syms:
            return cached_syms, []
        return [], [
            {"symbol": "MARKET_SCREEN", "error": "missing market screen cache in offline mode"}
        ]

    if yf is None or not hasattr(yf, "screen") or not hasattr(yf, "EquityQuery"):
        if cached_syms:
            return cached_syms, [
                {"symbol": "MARKET_SCREEN", "error": "yfinance.screen unavailable"}
            ]
        return [], [{"symbol": "MARKET_SCREEN", "error": "yfinance.screen unavailable"}]

    try:
        query = yf.EquityQuery(
            "and",
            [
                yf.EquityQuery("eq", ["region", "us"]),
                yf.EquityQuery("gt", ["intradaymarketcap", 5_000_000_000]),
                yf.EquityQuery("gt", ["avgdailyvol3m", 500_000]),
                yf.EquityQuery("gt", ["returnonequity.lasttwelvemonths", 15]),
                yf.EquityQuery("gt", ["cashfromoperations.lasttwelvemonths", 0]),
                yf.EquityQuery("lt", ["netdebtebitda.lasttwelvemonths", 3.5]),
                yf.EquityQuery("btwn", ["peratio.lasttwelvemonths", 5, 30]),
            ],
        )
        result = yf.screen(
            query, size=min(limit * 2, 100), sortField="intradaymarketcap", sortAsc=False
        )
        quotes = result.get("quotes") if isinstance(result, dict) else []
        symbols = [
            sym
            for q in (quotes or [])
            if isinstance(q, dict)
            and q.get("symbol")
            and (sym := str(q["symbol"]).strip().upper())
            and not _is_otc_foreign_ordinary(sym)
        ][:limit]
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({"fetchedAt": now.isoformat(), "tickers": symbols}, indent=2) + "\n",
            encoding="utf-8",
        )
        return symbols, []
    except Exception as exc:
        err = [{"symbol": "MARKET_SCREEN", "error": str(exc)}]
        return (cached_syms, err) if cached_syms else ([], err)


_TECH_TERM_RE = re.compile(r"\b(?:[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+|[A-Z0-9][A-Za-z0-9]{1,7})\b")
_TECH_TERM_IGNORE: frozenset[str] = frozenset(
    {
        "USA",
        "UK",
        "EU",
        "CEO",
        "CFO",
        "NYSE",
        "NASDAQ",
        "SEC",
        "PLC",
        "LLC",
        "INC",
        "CORP",
        "LTD",
        "THE",
        "AND",
        "FOR",
    }
)


def _extract_summary_tech_terms(info: dict[str, Any]) -> list[str]:
    """Extract structural technical acronyms and hyphenated compounds from longBusinessSummary."""
    summary = info.get("longBusinessSummary")
    if not isinstance(summary, str) or not summary.strip():
        return []
    terms = {
        tok
        for tok in _TECH_TERM_RE.findall(summary)
        if not tok.isdigit()
        and tok.upper() not in _TECH_TERM_IGNORE
        and ("-" in tok or sum(1 for ch in tok if ch.isupper() or ch.isdigit()) >= 2)
    }
    return sorted(terms)


def _extract_industry_terms(info: dict[str, Any]) -> list[str]:
    terms: list[str] = []
    for key in ("industry", "sector"):
        val = info.get(key)
        if isinstance(val, str) and val.strip():
            terms.append(val.strip())
    return terms


def _build_group_centroids(
    grouped_syms: dict[str, list[str]],
    direct_by_sym: dict[str, set[str]],
    corpus: dict[str, Any],
    centrality: dict[str, float],
) -> dict[str, set[str]]:
    centroids: dict[str, set[str]] = {}
    for group_id, syms in grouped_syms.items():
        peer_direct = {sym: direct_by_sym.get(sym, set()) for sym in syms}
        centroid = build_peer_graph_centroid(peer_direct, corpus, centrality)
        if centroid:
            centroids[group_id] = centroid
    return centroids


def _build_bucket_and_industry_centroids(
    entries: dict[str, dict[str, Any]],
    infos: dict[str, dict[str, Any]],
    anki_ctx: dict[str, Any],
    *,
    search_index: dict[str, Any] | None = None,
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    corpus = anki_ctx.get("corpus")
    if not (anki_ctx.get("available") and isinstance(corpus, dict)):
        return {}, {}

    local_config = anki_ctx.get("localConfig") or {}
    if search_index is not None:
        percentiles = search_index["percentiles"]
        centrality = search_index["centrality"]
    else:
        pagerank_map = corpus.get("pagerank") or {}
        percentiles = _pagerank_percentiles(pagerank_map)
        centrality = _centrality_percentiles(pagerank_map, corpus.get("adjacency") or {})

    direct_by_sym = {
        sym: find_direct_ticker_guids(
            sym,
            corpus,
            local_config,
            company_name=(infos.get(sym) or {}).get("shortName"),
            percentiles=percentiles,
            search_index=search_index,
        )[0]
        for sym in entries
    }

    bucket_syms: dict[str, list[str]] = {}
    industry_syms: dict[str, list[str]] = {}
    for sym, meta in entries.items():
        bucket_id = str(meta.get("bucket") or "")
        if bucket_id not in ("", "cli", "anki_seed", "market_screen"):
            bucket_syms.setdefault(bucket_id, []).append(sym)
        ind = str((infos.get(sym) or {}).get("industry") or "").strip().lower()
        if ind:
            industry_syms.setdefault(ind, []).append(sym)

    return (
        _build_group_centroids(bucket_syms, direct_by_sym, corpus, centrality),
        _build_group_centroids(industry_syms, direct_by_sym, corpus, centrality),
    )


def _load_competence_snapshot(path: Path | None) -> dict[str, dict[str, Any]]:
    """Load committed per-ticker Anki competence scores (graphScore, ddTier)."""
    if path is None or not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    scores_raw = raw.get("scores")
    if not isinstance(scores_raw, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for sym, entry in scores_raw.items():
        if not isinstance(entry, dict):
            continue
        gs = _finite(entry.get("graphScore"))
        if gs is None:
            continue
        dd_tier = str(entry.get("ddTier") or "N/A")
        out[str(sym).upper()] = {"graphScore": round(gs, 1), "ddTier": dd_tier}
    return out


def build_anki_competence_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract per-ticker graphScore and ddTier for non-Anki-only symbols."""
    scores: dict[str, dict[str, Any]] = {}
    for item in payload.get("candidates") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("source") or "") == "anki":
            continue
        sym = str(item.get("symbol") or "").upper()
        if not sym:
            continue
        gs = _finite(item.get("graphScore"))
        scores[sym] = {
            "graphScore": round(gs if gs is not None else 0.0, 1),
            "ddTier": str(item.get("ddTier") or "N/A"),
        }
    return {
        "schemaVersion": "1.0.0",
        "generatedAt": payload.get("generatedAt"),
        "scores": dict(sorted(scores.items())),
    }


def build_public_screener_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip private Anki note/tag fields and Anki-only seeds for safe public git tracking."""
    public_candidates: list[dict[str, Any]] = []
    for item in payload.get("candidates") or []:
        if not isinstance(item, dict):
            continue
        raw_source = str(item.get("source") or "")
        if raw_source == "anki":
            continue
        public_source = "curated" if raw_source == "both" else raw_source
        gs = _finite(item.get("graphScore"))
        public_candidates.append(
            {
                "symbol": item["symbol"],
                "name": item["name"],
                "source": public_source,
                "marketFetchedAt": item.get("marketFetchedAt"),
                "themeBucket": item["themeBucket"],
                "trackingStatus": item["trackingStatus"],
                "screenBucket": item["screenBucket"],
                "ddTier": str(item.get("ddTier") or "N/A"),
                "graphScore": round(gs if gs is not None else 0.0, 1),
                "qualityScore": item["qualityScore"],
                "valuationScore": item["valuationScore"],
                "valuationInputs": item.get("valuationInputs"),
                "compositeScore": item["compositeScore"],
                "disqualifiers": list(item.get("disqualifiers") or []),
                "metrics": dict(item.get("metrics") or {}),
            }
        )
    public_candidates.sort(
        key=lambda c: (
            -BUCKET_RANK.get(c["screenBucket"], 0),
            -DD_TIER_RANK.get(c["ddTier"], 0),
            -float(c["compositeScore"]),
            -float(c["graphScore"]),
            str(c["symbol"]),
        )
    )
    return {
        "schemaVersion": "1.0.0",
        "generatedAt": payload.get("generatedAt"),
        "candidateCount": len(public_candidates),
        "candidates": public_candidates,
    }


def run_screener(
    *,
    universe_path: Path = DEFAULT_UNIVERSE_PATH,
    holdings_path: Path = DEFAULT_HOLDINGS_PATH,
    watchlist_path: Path = DEFAULT_WATCHLIST_PATH,
    cache_path: Path = DEFAULT_CACHE_PATH,
    market_cache_path: Path = DEFAULT_MARKET_CACHE_PATH,
    out_path: Path | None = DEFAULT_OUT_PATH,
    public_out_path: Path | None = None,
    competence_in_path: Path | None = DEFAULT_COMPETENCE_PATH,
    competence_out_path: Path | None = None,
    bucket: str | None = None,
    cli_tickers: str | None = None,
    include_market: bool = False,
    market_limit: int = DEFAULT_MARKET_LIMIT,
    ttl_hours: float = DEFAULT_CACHE_TTL_HOURS,
    refresh: bool = False,
    offline: bool = False,
    use_anki: bool = True,
    anki_root: Path | None = None,
    now_utc: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Screen curated + optional Anki + optional market candidates cleanly."""
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    entries, _ = _load_universe(universe_path, bucket, cli_tickers)

    holdings_raw = _load_json(holdings_path)
    held_syms = {str(k).upper() for k in holdings_raw} if isinstance(holdings_raw, dict) else set()
    watch_syms = {s.upper() for s in load_watchlist(watchlist_path)}
    held_canonical = {_canonical_symbol(s) for s in held_syms}
    watch_canonical = {_canonical_symbol(s) for s in watch_syms}

    market_errors: list[dict[str, str]] = []
    if include_market and not cli_tickers and not bucket:
        market_tickers, market_errors = fetch_market_screen_tickers(
            market_cache_path,
            limit=market_limit,
            refresh=refresh,
            offline=offline,
            now_utc=now,
        )
        _merge_market_entries(entries, market_tickers)

    anki_ctx: dict[str, Any] = {"available": False, "corpus": None, "localConfig": {}, "seeds": {}}
    if use_anki:
        extra = set(entries) | held_syms | watch_syms
        anki_ctx = load_or_build_anki_context(
            anki_root=anki_root,
            cache_path=None if anki_root is not None else DEFAULT_ANKI_CACHE_PATH,
            config_path=None if anki_root is not None else DEFAULT_ANKI_CONFIG_PATH,
            extra_tickers=extra,
            write_seeds=(out_path is not None and anki_root is None),
            refresh_sec=(not offline),
        )
        if not cli_tickers and not bucket:
            for sym in anki_ctx.get("seeds") or {}:
                if sym in entries:
                    if entries[sym]["source"] == "curated":
                        entries[sym]["source"] = "both"
                else:
                    entries[sym] = {
                        "symbol": sym,
                        "source": "anki",
                        "bucket": "anki_seed",
                        "keywords": [],
                    }

    timestamps: dict[str, str] = {}
    infos, errors = _resolve_info_map(
        sorted(entries),
        cache_path,
        ttl_hours=ttl_hours,
        refresh=refresh,
        offline=offline,
        now_utc=now_utc,
        timestamps=timestamps,
    )
    errors = [*market_errors, *errors]

    search_index: dict[str, Any] | None = None
    holding_neighborhoods: dict[str, dict[str, float]] = {}
    if anki_ctx.get("available"):
        corpus = anki_ctx.get("corpus")
        if isinstance(corpus, dict):
            search_index = build_corpus_search_index(
                corpus,
                anki_ctx.get("localConfig") or {},
                known_tickers=load_known_tickers(),
            )
        for hsym in sorted(held_syms):
            h_comp = score_ticker_competence(
                hsym,
                corpus,
                anki_ctx.get("localConfig") or {},
                search_index=search_index,
            )
            holding_neighborhoods[hsym] = h_comp.get("neighborhood") or {}

    bucket_centroids, industry_centroids = _build_bucket_and_industry_centroids(
        entries, infos, anki_ctx, search_index=search_index
    )
    competence_fallback = (
        {} if anki_ctx.get("available") else _load_competence_snapshot(competence_in_path)
    )

    candidates: list[dict[str, Any]] = []
    for sym, meta in sorted(entries.items()):
        info = infos.get(sym)
        if not info:
            continue
        metrics = extract_metrics(sym, info)
        disqualifiers = check_inversion_disqualifiers(metrics)
        quality = score_quality(metrics)
        valuation = score_valuation(metrics)
        screen_bucket = classify_candidate(quality, valuation, disqualifiers)
        composite = round(0.55 * quality + 0.45 * valuation, 1)

        canonical = _canonical_symbol(sym)
        if sym in held_syms or canonical in held_canonical:
            tracking = "HELD"
        elif sym in watch_syms or canonical in watch_canonical:
            tracking = "WATCHLIST"
        else:
            tracking = "NEW"

        industry_key = str(info.get("industry") or "").strip().lower()
        centroid = bucket_centroids.get(meta["bucket"]) or industry_centroids.get(industry_key)
        is_tracked = meta.get("source") != "market" or tracking != "NEW"
        competence = score_ticker_competence(
            sym,
            anki_ctx.get("corpus"),
            anki_ctx.get("localConfig") or {},
            peer_centroid_guids=centroid,
            industry_terms=_extract_industry_terms(info),
            domain_keywords=meta.get("keywords") or None,
            summary_terms=_extract_summary_tech_terms(info),
            company_name=metrics.get("shortName"),
            is_tracked_or_curated=is_tracked,
            search_index=search_index,
        )
        if not anki_ctx.get("available") and sym in competence_fallback:
            competence["graphScore"] = competence_fallback[sym]["graphScore"]
            competence["ddTier"] = competence_fallback[sym]["ddTier"]
        overlap_tag, max_overlap, _overlap_sym = (
            compute_holding_overlap(
                competence.get("neighborhood") or {},
                holding_neighborhoods,
                exclude_symbol=sym,
            )
            if anki_ctx.get("available")
            else ("N/A", 0.0, None)
        )

        candidates.append(
            {
                "symbol": sym,
                "name": metrics["shortName"],
                "marketFetchedAt": timestamps.get(sym),
                "source": meta["source"],
                "themeBucket": meta["bucket"],
                "trackingStatus": tracking,
                "screenBucket": screen_bucket,
                "qualityScore": quality,
                "valuationScore": valuation,
                "valuationInputs": [
                    key
                    for key in (
                        "forwardPE",
                        "enterpriseToEbitda",
                        "fcfYield",
                        "drawdownFrom52wHigh",
                    )
                    if metrics.get(key) is not None
                ],
                "compositeScore": composite,
                "disqualifiers": disqualifiers,
                "ddTier": competence["ddTier"],
                "ankiNotes": competence["totalNotes"],
                "ankiConsolidated": competence["consolidatedNotes"],
                "domainHubHits": competence["domainHubHits"],
                "graphScore": competence["graphScore"],
                "firstPrinciplesHits": competence["firstPrinciplesHits"],
                "overlapTag": overlap_tag,
                "maxHoldingOverlap": max_overlap,
                "metrics": {
                    "price": metrics["price"],
                    "forwardPE": metrics["forwardPE"],
                    "enterpriseToEbitda": metrics["enterpriseToEbitda"],
                    "fcfYield": (
                        round(metrics["fcfYield"], 4) if metrics["fcfYield"] is not None else None
                    ),
                    "operatingMargins": metrics["operatingMargins"],
                    "revenueGrowth": metrics["revenueGrowth"],
                    "drawdownFrom52wHigh": (
                        round(metrics["drawdownFrom52wHigh"], 4)
                        if metrics["drawdownFrom52wHigh"] is not None
                        else None
                    ),
                },
            }
        )

    candidates.sort(
        key=lambda c: (
            -BUCKET_RANK.get(c["screenBucket"], 0),
            -DD_TIER_RANK.get(c["ddTier"], 0),
            -float(c["compositeScore"]),
            -float(c["graphScore"]),
            c["symbol"],
        )
    )

    payload = {
        "generatedAt": (now_utc or datetime.datetime.now(datetime.timezone.utc)).isoformat(),
        "ankiAvailable": bool(anki_ctx.get("available")),
        "candidateCount": len(candidates),
        "errorCount": len(errors),
        "errors": errors,
        "candidates": candidates,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if public_out_path is not None:
        public_payload = build_public_screener_payload(payload)
        public_out_path.parent.mkdir(parents=True, exist_ok=True)
        public_out_path.write_text(
            json.dumps(public_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    resolved_competence_out = competence_out_path
    if (
        resolved_competence_out is None
        and out_path is not None
        and anki_root is None
        and anki_ctx.get("available")
        and not cli_tickers
        and not bucket
    ):
        resolved_competence_out = DEFAULT_COMPETENCE_PATH
    if resolved_competence_out is not None and anki_ctx.get("available"):
        comp_payload = build_anki_competence_payload(payload)
        resolved_competence_out.parent.mkdir(parents=True, exist_ok=True)
        resolved_competence_out.write_text(
            json.dumps(comp_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return payload


def _fmt_num(val: float | None, fmt: str) -> str:
    return format(val, fmt) if val is not None else "n/a"


def format_screener_table(payload: dict[str, Any]) -> str:
    """Format a compact ranked table for terminal/chat review."""
    anki_flag = "enabled" if payload.get("ankiAvailable") else "unavailable"
    lines = [
        f"=== Munger Quality & Fat-Pitch Screener (Anki DD prior: {anki_flag}) ===",
        (
            f"{'SYM':<7} {'BUCKET':<14} {'DD':<8} {'STAT':<9} {'SRC':<7} "
            f"{'QUAL':>5} {'VAL':>5} {'COMP':>5} {'GRAPH':>5} {'OVERLAP':<15} "
            f"{'FWD_PE':>7} {'FCF_Y':>6} {'DD_52W':>7} FLAGS"
        ),
    ]
    for c in payload.get("candidates") or []:
        m = c.get("metrics") or {}
        flags = ",".join(c.get("disqualifiers") or []) or "-"
        lines.append(
            f"{c['symbol']:<7} {c['screenBucket']:<14} {c['ddTier']:<8} "
            f"{c['trackingStatus']:<9} {c['source']:<7} "
            f"{c['qualityScore']:>5.1f} {c['valuationScore']:>5.1f} {c['compositeScore']:>5.1f} "
            f"{float(c.get('graphScore') or 0.0):>5.1f} {str(c.get('overlapTag') or 'N/A'):<15} "
            f"{_fmt_num(m.get('forwardPE'), '.1f'):>7} "
            f"{_fmt_num(m.get('fcfYield'), '.1%'):>6} "
            f"{_fmt_num(m.get('drawdownFrom52wHigh'), '+.1%'):>7} {flags}"
        )
    if payload.get("errors"):
        lines.append(f"Warnings: {len(payload['errors'])} ticker fetch(es) failed or skipped.")
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--bucket", type=str, default=None, help="Filter curated theme bucket.")
    parser.add_argument("--tickers", type=str, default=None, help="Comma-separated ticker list.")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument(
        "--yahoo-csv",
        type=Path,
        default=None,
        metavar="PATH",
        help="Import Yahoo-compatible stock-info CSV into --cache before screening.",
    )
    parser.add_argument("--market-cache", type=Path, default=DEFAULT_MARKET_CACHE_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH)
    parser.add_argument(
        "--public-out",
        type=Path,
        default=None,
        help="Write public JSON (zero raw Anki note/tag fields) to PATH.",
    )
    parser.add_argument(
        "--competence-in",
        type=Path,
        default=DEFAULT_COMPETENCE_PATH,
        help="Fallback per-ticker Anki competence snapshot when --no-anki is set.",
    )
    parser.add_argument(
        "--competence-out",
        type=Path,
        default=None,
        help="Write derived per-ticker graphScore/ddTier snapshot to PATH.",
    )
    parser.add_argument("--ttl-hours", type=float, default=DEFAULT_CACHE_TTL_HOURS)
    parser.add_argument(
        "--market",
        action="store_true",
        help="Include market-wide Munger financial pre-screen via yfinance.screen().",
    )
    parser.add_argument("--market-limit", type=int, default=DEFAULT_MARKET_LIMIT)
    parser.add_argument("--refresh", action="store_true", help="Ignore cache TTL and fetch live.")
    parser.add_argument("--offline", action="store_true", help="Use cached snapshots only.")
    parser.add_argument("--no-anki", action="store_true", help="Disable Anki seeding & DD scoring.")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.yahoo_csv is not None:
        try:
            import_yahoo_csv(args.yahoo_csv, args.cache)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    payload = run_screener(
        universe_path=args.universe,
        cache_path=args.cache,
        market_cache_path=args.market_cache,
        out_path=args.out,
        public_out_path=args.public_out,
        competence_in_path=args.competence_in,
        competence_out_path=args.competence_out,
        bucket=args.bucket,
        cli_tickers=args.tickers,
        include_market=args.market,
        market_limit=args.market_limit,
        ttl_hours=args.ttl_hours,
        refresh=args.refresh,
        offline=args.offline,
        use_anki=not args.no_anki,
    )
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(format_screener_table(payload), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
