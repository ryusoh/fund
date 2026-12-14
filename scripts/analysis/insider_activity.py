"""SEC EDGAR Form 4 insider open-market activity aggregator.

Parses Form 4 XML filings (filtering open-market purchases ``P`` and sales ``S``,
excluding awards/grants/tax withholdings), summarizes 90-day and 365-day net
share flows, and detects 90-day multi-insider cluster buying. Live EDGAR fetches
are strictly fail-open when ``SEC_USER_AGENT`` is unset or for non-reporting
tickers such as ``VT``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

# DOCTYPE/ENTITY declarations are rejected in parse_form4_xml before parsing.
from xml.etree import ElementTree as ET  # nosec B405

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.filings.contracts.env_keys import SEC_USER_AGENT_ENV
from scripts.filings.fins.downloaders.sec_downloader import SecDownloader

EDGAR_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"
EDGAR_SKIP_TICKERS: frozenset[str] = frozenset({"VT"})
OPEN_MARKET_CODES: frozenset[str] = frozenset({"P", "S"})
_UNSAFE_XML_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_MAX_FORM4_FETCH = 25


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


def _child_text(elem: ET.Element, *path: str) -> str:
    cur: ET.Element | None = elem
    for tag in path:
        if cur is None:
            return ""
        cur = cur.find(tag)
    return (cur.text or "").strip() if cur is not None and cur.text else ""


def _parse_positive_float(raw: str) -> float | None:
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError:
        return None
    return val if math.isfinite(val) and val > 0 else None


def _parse_iso_day(raw: str) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def parse_form4_xml(xml_text: str) -> list[dict[str, Any]]:
    """Parse open-market P/S transactions from a Form 4 XML document."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        return []
    if _UNSAFE_XML_RE.search(xml_text):
        raise ValueError("Rejected unsafe XML containing DOCTYPE or ENTITY declaration")

    # Safe: _UNSAFE_XML_RE rejects DOCTYPE and ENTITY declarations above.
    root = ET.fromstring(xml_text)  # nosec B314
    reporter = _child_text(root, "reportingOwner", "reportingOwnerId", "rptOwnerName") or "UNKNOWN"

    transactions: list[dict[str, Any]] = []
    for tx in root.findall(".//nonDerivativeTransaction"):
        code = _child_text(tx, "transactionCoding", "transactionCode").upper()
        if code not in OPEN_MARKET_CODES:
            continue
        tx_date_str = _child_text(tx, "transactionDate", "value")
        if _parse_iso_day(tx_date_str) is None:
            continue
        shares = _parse_positive_float(
            _child_text(tx, "transactionAmounts", "transactionShares", "value")
        )
        if shares is None:
            continue
        price = _parse_positive_float(
            _child_text(tx, "transactionAmounts", "transactionPricePerShare", "value")
        )
        transactions.append(
            {
                "reporterName": reporter,
                "transactionDate": tx_date_str[:10],
                "transactionCode": code,
                "shares": round(shares, 4),
                "pricePerShare": round(price, 4) if price is not None else None,
            }
        )
    return transactions


def summarize_form4_transactions(
    transactions: list[dict[str, Any]], *, as_of: date | None = None
) -> dict[str, Any]:
    """Summarize 90-day and 365-day open-market Form 4 buys, sells, and cluster buys."""
    ref_day = as_of or date.today()
    cutoff_90 = ref_day - timedelta(days=90)
    cutoff_365 = ref_day - timedelta(days=365)

    buys_90 = 0
    sells_90 = 0
    net_90 = 0.0
    buys_365 = 0
    sells_365 = 0
    net_365 = 0.0
    buy_reporters_90: set[str] = set()

    for tx in transactions:
        if not isinstance(tx, dict):
            continue
        code = str(tx.get("transactionCode") or "").upper()
        if code not in OPEN_MARKET_CODES:
            continue
        tx_day = _parse_iso_day(str(tx.get("transactionDate") or ""))
        shares = _parse_positive_float(str(tx.get("shares") or ""))
        if tx_day is None or shares is None or tx_day > ref_day:
            continue
        signed_shares = shares if code == "P" else -shares
        reporter = str(tx.get("reporterName") or "").strip() or "UNKNOWN"

        if tx_day >= cutoff_365:
            if code == "P":
                buys_365 += 1
            else:
                sells_365 += 1
            net_365 += signed_shares

        if tx_day >= cutoff_90:
            if code == "P":
                buys_90 += 1
                buy_reporters_90.add(reporter)
            else:
                sells_90 += 1
            net_90 += signed_shares

    cluster_count = len(buy_reporters_90)
    return {
        "asOf": ref_day.isoformat(),
        "buys90d": buys_90,
        "sells90d": sells_90,
        "netShares90d": round(net_90, 2),
        "clusterBuys90d": cluster_count,
        "clusterBuySignal": cluster_count >= 2,
        "buys365d": buys_365,
        "sells365d": sells_365,
        "netShares365d": round(net_365, 2),
    }


def _raw_form4_doc(primary_doc: str) -> str:
    if "/" in primary_doc:
        prefix, rest = primary_doc.split("/", 1)
        if prefix.lower().startswith("xsl") and rest:
            return rest
    return primary_doc


async def _fetch_recent_form4_transactions(
    ticker: str, workspace: Path, *, days: int, as_of: date
) -> list[dict[str, Any]]:
    downloader = SecDownloader(workspace)
    cutoff = as_of - timedelta(days=days)
    all_tx: list[dict[str, Any]] = []
    try:
        normalized = downloader.normalize_ticker(ticker)
        cik, _name, cik10 = await downloader.resolve_company(normalized)
        submissions = await downloader.fetch_submissions(cik10)
        recent = (submissions.get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        dates = recent.get("filingDate") or []
        accessions = recent.get("accessionNumber") or []
        docs = recent.get("primaryDocument") or []

        fetched = 0
        for form, fdate_str, acc, doc in zip(forms, dates, accessions, docs, strict=False):
            if str(form).strip().upper() != "4":
                continue
            fdate = _parse_iso_day(str(fdate_str or ""))
            if fdate is None or fdate < cutoff:
                continue
            raw_doc = _raw_form4_doc(str(doc or "").strip())
            if not raw_doc.lower().endswith(".xml"):
                continue
            acc_clean = str(acc).replace("-", "")
            url = f"{EDGAR_ARCHIVES_BASE}/{int(cik)}/{acc_clean}/{raw_doc}"
            try:
                raw_bytes = await downloader.fetch_file_bytes(url)
                all_tx.extend(parse_form4_xml(raw_bytes.decode("utf-8", errors="replace")))
            except Exception:  # noqa: BLE001 — skip malformed individual XMLs
                continue
            fetched += 1
            if fetched >= _MAX_FORM4_FETCH:
                break
    finally:
        await downloader.close()
    return all_tx


def fetch_insider_activity(
    ticker: str,
    *,
    days: int = 365,
    as_of: date | None = None,
    workspace: Path | None = None,
) -> dict[str, Any] | None:
    """Fail-open SEC Form 4 insider open-market summary for one ticker."""
    sym = ticker.strip().upper()
    if not sym or sym in EDGAR_SKIP_TICKERS:
        return None
    if not os.environ.get(SEC_USER_AGENT_ENV, "").strip():
        return None
    ref_day = as_of or date.today()
    try:
        ws = _resolve_workspace(workspace)
        txs = asyncio.run(
            _fetch_recent_form4_transactions(sym, ws, days=max(days, 90), as_of=ref_day)
        )
    except Exception:  # noqa: BLE001 — fail-open for offline/CI resilience
        return None
    return summarize_form4_transactions(txs, as_of=ref_day)


def format_markdown(ticker: str, summary: dict[str, Any]) -> str:
    """Render Form 4 insider-activity summary as concise Markdown."""
    cluster = "YES" if summary.get("clusterBuySignal") else "no"
    return (
        f"### {ticker.upper()} Form 4 Open-Market Insider Activity (as of {summary['asOf']})\n\n"
        f"- **90d:** {summary['buys90d']} buy(s), {summary['sells90d']} sell(s), "
        f"net `{summary['netShares90d']:+,.0f}` shares, cluster buys={summary['clusterBuys90d']} (`{cluster}`)\n"
        f"- **365d:** {summary['buys365d']} buy(s), {summary['sells365d']} sell(s), "
        f"net `{summary['netShares365d']:+,.0f}` shares\n"
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True, type=str, help="Ticker symbol (e.g. NVDA).")
    parser.add_argument(
        "--days", type=int, default=365, help="Lookback window in days (default: 365)."
    )
    parser.add_argument("--workspace", type=Path, default=None, help="Optional filings workspace.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Form 4 insider activity."""
    args = _build_parser().parse_args(argv)
    sym = args.ticker.strip().upper()
    summary = fetch_insider_activity(sym, days=args.days, workspace=args.workspace)
    if summary is None:
        msg = (
            f"Skipped {sym}: {SEC_USER_AGENT_ENV} not configured."
            if not os.environ.get(SEC_USER_AGENT_ENV, "").strip()
            else f"No Form 4 insider activity available for {sym}."
        )
        if args.json:
            print(json.dumps({"symbol": sym, "available": False, "reason": msg}, indent=2))
        else:
            print(msg)
        return 0

    if args.json:
        print(json.dumps({"symbol": sym, **summary}, indent=2))
    else:
        print(format_markdown(sym, summary), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
