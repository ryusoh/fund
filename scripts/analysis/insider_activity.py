"""SEC EDGAR Form 4 and Form 144 insider activity aggregator.

Parses Form 4 XML filings (filtering open-market purchases ``P`` and sales ``S``,
excluding awards/grants/tax withholdings) and Form 144 XML notices of proposed
sales (tracked separately because Form 144 reflects intent rather than executed
trades). Summarizes 90-day and 365-day flows and detects 90-day multi-insider
cluster buying. Live EDGAR fetches are strictly fail-open when
``SEC_USER_AGENT`` is unset or for non-reporting tickers such as ``VT``.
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
    text = raw.strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass
    parts = text[:10].split("/")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        try:
            return date(int(parts[2]), int(parts[0]), int(parts[1]))
        except ValueError:
            return None
    return None


def _child_text_any_ns(elem: ET.Element, *path: str) -> str:
    cur: ET.Element | None = elem
    for tag in path:
        if cur is None:
            return ""
        cur = cur.find(f"{{*}}{tag}")
    return (cur.text or "").strip() if cur is not None and cur.text else ""


_PLAN = re.compile(r"employee (?:stock |share )?purchase plan|\bESPP\b", re.IGNORECASE)


def _plan_transaction(tx: ET.Element, plan_notes: set[str]) -> bool:
    """Identify the transaction's plan, ignoring disclosures about remaining holdings."""
    for field in tx:
        if field.tag in {"postTransactionAmounts", "ownershipNature"}:
            continue
        if _PLAN.search(" ".join(field.itertext())):
            return True
        if any(ref.get("id") in plan_notes for ref in field.iter("footnoteId")):
            return True
    return False


def parse_form4_xml(xml_text: str) -> list[dict[str, Any]]:
    """Parse open-market P/S transactions from a Form 4 XML document."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        return []
    if _UNSAFE_XML_RE.search(xml_text):
        raise ValueError("Rejected unsafe XML containing DOCTYPE or ENTITY declaration")

    # Safe: _UNSAFE_XML_RE rejects DOCTYPE and ENTITY declarations above.
    root = ET.fromstring(xml_text)  # nosec B314
    if root.tag != "ownershipDocument":
        raise ValueError("Expected a Form 4 ownership document")
    reporter = _child_text(root, "reportingOwner", "reportingOwnerId", "rptOwnerName") or "UNKNOWN"
    reporter_cik = _child_text(root, "reportingOwner", "reportingOwnerId", "rptOwnerCik")

    plan_notes = {
        note.attrib["id"]
        for note in root.findall(".//footnote")
        if note.get("id") and _PLAN.search(" ".join(note.itertext()))
    }
    transactions: list[dict[str, Any]] = []
    for tx in root.findall(".//nonDerivativeTransaction"):
        code = _child_text(tx, "transactionCoding", "transactionCode").upper()
        if code not in OPEN_MARKET_CODES or _plan_transaction(tx, plan_notes):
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
                "reporterCik": reporter_cik,
                "reporterName": reporter,
                "security": _child_text(tx, "securityTitle", "value"),
                "transactionDate": tx_date_str[:10],
                "transactionCode": code,
                "shares": round(shares, 4),
                "pricePerShare": round(price, 4) if price is not None else None,
            }
        )
    return transactions


def parse_form144_xml(xml_text: str, *, filing_date: str = "") -> list[dict[str, Any]]:
    """Parse proposed-sale notices from a Form 144 XML document."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        return []
    if _UNSAFE_XML_RE.search(xml_text):
        raise ValueError("Rejected unsafe XML containing DOCTYPE or ENTITY declaration")

    # Safe: _UNSAFE_XML_RE rejects DOCTYPE and ENTITY declarations above.
    root = ET.fromstring(xml_text)  # nosec B314
    if root.tag.split("}")[-1] != "edgarSubmission":
        raise ValueError("Expected a Form 144 submission")
    reporter = (
        _child_text_any_ns(
            root,
            "formData",
            "issuerInfo",
            "nameOfPersonForWhoseAccountTheSecuritiesAreToBeSold",
        )
        or "UNKNOWN"
    )
    relationship = _child_text_any_ns(
        root, "formData", "issuerInfo", "relationshipsToIssuer", "relationshipToIssuer"
    )
    raw_notice_date = (
        _child_text_any_ns(root, "formData", "noticeSignature", "noticeDate") or filing_date
    )
    notice_day = _parse_iso_day(raw_notice_date)
    if notice_day is None:
        return []

    notices: list[dict[str, Any]] = []
    for sec in root.findall(".//{*}securitiesInformation"):
        shares = _parse_positive_float(_child_text_any_ns(sec, "noOfUnitsSold"))
        if shares is None:
            continue
        market_value = _parse_positive_float(_child_text_any_ns(sec, "aggregateMarketValue"))
        approx_day = _parse_iso_day(_child_text_any_ns(sec, "approxSaleDate"))
        notices.append(
            {
                "reporterName": reporter,
                "relationship": relationship,
                "noticeDate": (approx_day or notice_day).isoformat(),
                "shares": round(shares, 4),
                "marketValue": round(market_value, 2) if market_value is not None else 0.0,
            }
        )
    return notices


def summarize_form4_transactions(
    transactions: list[dict[str, Any]],
    *,
    as_of: date | None = None,
    form144_notices: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Summarize 90-day and 365-day Form 4 open-market activity and Form 144 notices."""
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
        cik = str(tx.get("reporterCik") or "").strip().lstrip("0")
        name = " ".join(str(tx.get("reporterName") or "").casefold().split())
        reporter = f"cik:{cik}" if cik.isdecimal() else name

        if tx_day >= cutoff_365:
            if code == "P":
                buys_365 += 1
            else:
                sells_365 += 1
            net_365 += signed_shares

        if tx_day >= cutoff_90:
            if code == "P":
                buys_90 += 1
                if reporter and reporter != "unknown":
                    buy_reporters_90.add(reporter)
            else:
                sells_90 += 1
            net_90 += signed_shares

    f144_count_90 = 0
    f144_shares_90 = 0.0
    f144_value_90 = 0.0
    f144_count_365 = 0
    f144_shares_365 = 0.0
    f144_value_365 = 0.0

    for notice in form144_notices or []:
        if not isinstance(notice, dict):
            continue
        n_day = _parse_iso_day(str(notice.get("noticeDate") or ""))
        n_shares = _parse_positive_float(str(notice.get("shares") or ""))
        if n_day is None or n_shares is None or n_day > ref_day:
            continue
        n_value = _parse_positive_float(str(notice.get("marketValue") or "")) or 0.0
        if n_day >= cutoff_365:
            f144_count_365 += 1
            f144_shares_365 += n_shares
            f144_value_365 += n_value
        if n_day >= cutoff_90:
            f144_count_90 += 1
            f144_shares_90 += n_shares
            f144_value_90 += n_value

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
        "form144Count90d": f144_count_90,
        "form144Shares90d": round(f144_shares_90, 2),
        "form144Value90d": round(f144_value_90, 2),
        "form144Count365d": f144_count_365,
        "form144Shares365d": round(f144_shares_365, 2),
        "form144Value365d": round(f144_value_365, 2),
    }


def _raw_form4_doc(primary_doc: str) -> str:
    if "/" in primary_doc:
        prefix, rest = primary_doc.split("/", 1)
        if prefix.lower().startswith("xsl") and rest:
            return rest
    return primary_doc


async def _submission_pages(
    downloader: SecDownloader, cik10: str, cutoff: date, as_of: date
) -> list[dict[str, Any]]:
    """Include historical index pages when EDGAR rolled part of the window off recent."""
    filings = (await downloader.fetch_submissions(cik10))["filings"]
    pages = [filings["recent"]]
    for archive in filings.get("files", []):
        first = date.fromisoformat(archive["filingFrom"])
        last = date.fromisoformat(archive["filingTo"])
        if first > last:
            raise ValueError("Invalid SEC filing interval")
        if last < cutoff or first > as_of:
            continue
        name = archive["name"]
        if not re.fullmatch(rf"CIK{re.escape(cik10)}-submissions-[0-9]+[.]json", name):
            raise ValueError("Unexpected SEC submissions file")
        page = await downloader.fetch_json(f"https://data.sec.gov/submissions/{name}")
        if len(page["form"]) != archive["filingCount"]:
            raise ValueError("Incomplete SEC history")
        pages.append(page)
    return pages


def _window_documents(
    pages: list[dict[str, Any]], cutoff: date, as_of: date
) -> dict[str, tuple[str, date, str]]:
    """Index every eligible filing by accession before downloading any XML."""
    documents: dict[str, tuple[str, date, str]] = {}
    for page in pages:
        columns = [
            page[key] for key in ("form", "filingDate", "accessionNumber", "primaryDocument")
        ]
        if not all(isinstance(col, list) and col for col in columns):
            raise ValueError("Incomplete SEC submissions")
        for form, filed, accession, doc in zip(*columns, strict=True):
            if not isinstance(form, str) or not form.strip():
                raise ValueError("Missing SEC form type")
            form = form.strip().upper()
            if form not in {"4", "144"}:
                continue
            day = date.fromisoformat(filed)
            if not cutoff <= day <= as_of:
                continue
            key = accession.replace("-", "")
            raw = _raw_form4_doc(doc.strip())
            if not re.fullmatch("[0-9]+", key) or not re.fullmatch(
                r"[a-zA-Z0-9_.-]+[.]xml", raw, re.IGNORECASE
            ):
                raise ValueError("Invalid insider filing reference")
            entry = (form, day, raw)
            if documents.setdefault(key, entry) != entry:
                raise ValueError("Conflicting insider accession")
    return documents


async def _fetch_recent_insider_filings(
    ticker: str, workspace: Path, *, days: int, as_of: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    downloader = SecDownloader(workspace)
    cutoff = as_of - timedelta(days=days)
    all_tx: list[dict[str, Any]] = []
    all_144: list[dict[str, Any]] = []
    try:
        normalized = downloader.normalize_ticker(ticker)
        cik, _name, cik10 = await downloader.resolve_company(normalized)
        pages = await _submission_pages(downloader, cik10, cutoff, as_of)
        documents = _window_documents(pages, cutoff, as_of)
        # Keep requests serial under the shared SEC throttle. A partial window
        # must never be returned to the caller as a complete observation.
        for accession, (form, filed, doc) in documents.items():
            url = f"{EDGAR_ARCHIVES_BASE}/{int(cik)}/{accession}/{doc}"
            xml = (await downloader.fetch_file_bytes(url)).decode("utf-8")
            if not xml.strip():
                raise ValueError("Empty insider filing")
            if form == "4":
                all_tx.extend(parse_form4_xml(xml))
            else:
                notices = parse_form144_xml(xml, filing_date=filed.isoformat())
                if not notices:
                    raise ValueError("Missing Form 144 notice")
                all_144.extend(notices)
    finally:
        await downloader.close()
    return all_tx, all_144


def fetch_insider_activity(
    ticker: str,
    *,
    days: int = 365,
    as_of: date | None = None,
    workspace: Path | None = None,
) -> dict[str, Any] | None:
    """Fail-open SEC Form 4 and Form 144 insider activity summary for one ticker."""
    sym = ticker.strip().upper()
    if not sym or sym in EDGAR_SKIP_TICKERS:
        return None
    if not os.environ.get(SEC_USER_AGENT_ENV, "").strip():
        return None
    ref_day = as_of or date.today()
    try:
        ws = _resolve_workspace(workspace)
        txs, notices_144 = asyncio.run(
            _fetch_recent_insider_filings(sym, ws, days=max(days, 90), as_of=ref_day)
        )
    except Exception:  # noqa: BLE001 — fail-open for offline/CI resilience
        return None
    from scripts.analysis.xbrl_fundamentals import ADS_RATIOS

    ratio = 5.0 if sym == "TSM" else ADS_RATIOS.get(sym)
    for tx in txs:
        title = (tx.get("security") or "").lower()
        if ratio and ("depositary" in title or "ads" in title or "adr" in title):
            tx["shares"] *= ratio
        elif ratio and "ordinary" not in title and "common" not in title:
            return None
    return dict(
        summarize_form4_transactions(txs, as_of=ref_day, form144_notices=notices_144), complete=True
    )


def format_markdown(ticker: str, summary: dict[str, Any]) -> str:
    """Render Form 4 and Form 144 insider-activity summary as concise Markdown."""
    cluster = "YES" if summary.get("clusterBuySignal") else "no"
    out = (
        f"### {ticker.upper()} Insider Activity (as of {summary['asOf']})\n\n"
        f"- **Form 4 (90d):** {summary['buys90d']} buy(s), {summary['sells90d']} sell(s), "
        f"net `{summary['netShares90d']:+,.0f}` shares, cluster buys={summary['clusterBuys90d']} (`{cluster}`)\n"
        f"- **Form 4 (365d):** {summary['buys365d']} buy(s), {summary['sells365d']} sell(s), "
        f"net `{summary['netShares365d']:+,.0f}` shares\n"
    )
    if summary.get("form144Count365d", 0) or summary.get("form144Count90d", 0):
        out += (
            f"- **Form 144 notices (intent only):** "
            f"90d {summary.get('form144Count90d', 0)} (`{summary.get('form144Shares90d', 0):,.0f}` sh, "
            f"${summary.get('form144Value90d', 0):,.0f}) | "
            f"365d {summary.get('form144Count365d', 0)} (`{summary.get('form144Shares365d', 0):,.0f}` sh, "
            f"${summary.get('form144Value365d', 0):,.0f})\n"
        )
    return out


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
