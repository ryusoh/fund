"""Anki 金融-deck Circle-of-Competence Seeding & DD-Effort Scoring.

Reads the local ~/dev/anki corpus via scripts.analysis.anki_prior, extracts
high-precision ticker seeds into gitignored .agents/state/anki_screener_seeds.json,
and scores candidate familiarity (WARM / PARTIAL / COLD) so low-DD-effort fat
pitches rank highest. Fails open when Anki exports are absent; never writes
private card data into git-tracked files.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.anki_prior import (
    DEFAULT_CACHE_PATH,
    DEFAULT_CONFIG_PATH,
    _centrality_percentiles,
    _default_anki_root,
    _pagerank_percentiles,
    classify_bucket,
    load_config,
    load_corpus,
    tokenize,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEEDS_PATH = ROOT / ".agents" / "state" / "anki_screener_seeds.json"
DEFAULT_SEC_TICKERS_CACHE = ROOT / ".agents" / "state" / "sec_company_tickers.json"

FINANCIAL_ACRONYM_STOPLIST: frozenset[str] = frozenset(
    {
        "AI",
        "EV",
        "PE",
        "PB",
        "PS",
        "PEG",
        "ROE",
        "ROA",
        "ROI",
        "ROIC",
        "ROCE",
        "GDP",
        "CPI",
        "PPI",
        "PMI",
        "IPO",
        "ETF",
        "ETN",
        "REIT",
        "ADR",
        "USD",
        "CNY",
        "RMB",
        "HKD",
        "EUR",
        "JPY",
        "GBP",
        "CEO",
        "CFO",
        "CTO",
        "COO",
        "CIO",
        "SEC",
        "FED",
        "FOMC",
        "ECB",
        "BOJ",
        "PBOC",
        "IMF",
        "WTO",
        "GPU",
        "CPU",
        "TPU",
        "DPU",
        "XPU",
        "NPU",
        "ASIC",
        "FPGA",
        "HBM",
        "DRAM",
        "NAND",
        "OEM",
        "ODM",
        "SAAS",
        "PAAS",
        "IAAS",
        "ARR",
        "MRR",
        "NRR",
        "GMV",
        "MAU",
        "DAU",
        "TAM",
        "SAM",
        "SOM",
        "CAGR",
        "WACC",
        "CAPM",
        "IRR",
        "NPV",
        "EBIT",
        "EBITDA",
        "QMJ",
        "BAB",
        "SMB",
        "HML",
        "UMD",
        "MOM",
        "YTD",
        "QTD",
        "MTD",
        "YOY",
        "QOQ",
        "TTM",
        "NTM",
        "LTM",
        "GAAP",
        "LBO",
        "MBO",
        "ESG",
        "CSR",
        "API",
        "SDK",
        "TCP",
        "UDP",
        "BGP",
        "DNS",
        "TLS",
        "HTTP",
        "LLM",
        "AGI",
        "ML",
        "NLP",
        "RAG",
        "CPO",
        "LPO",
        "DSP",
        "UEC",
        "PCI",
        "PCIE",
        "NVL",
        "FEP",
        "EIG",
        "ADV",
        "FSRS",
        "NOS",
        "OCS",
        "SOC",
        "BOM",
        "ASP",
        "CAPEX",
        "OPEX",
        "OCF",
        "FCF",
        "EPS",
        "DPS",
        "BPS",
        "NAV",
        "AUM",
        "NIM",
        "LTV",
        "CAC",
        "ARPU",
        "RPO",
        "DRIP",
        "OFX",
        "CSV",
        "JSON",
        "HTML",
        "CSS",
        "SQL",
        "USA",
        "US",
        "UK",
        "EU",
        "CN",
        "HK",
        "JP",
        "KR",
        "TW",
        "IT",
        "PC",
        "TV",
        "VR",
        "AR",
        "XR",
        "OS",
        "IP",
        "PR",
        "IR",
        "HR",
        "RD",
        "QA",
        "UI",
        "UX",
        "CI",
        "CD",
        "DB",
        "VM",
        "IO",
        "FS",
        "FX",
        "FY",
        "DCF",
        "DDM",
        "MRA",
        "R&D",
        "SG&A",
        "COGS",
        "D&A",
        "WC",
        "NWC",
        "VAR",
        "CVAR",
        "SD",
        "OLS",
        "HAC",
    }
)

EXPLICIT_TICKER_RE = re.compile(
    r"(?:"
    r"\$([A-Z]{1,5}(?:-[A-Z])?)(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])(?:NYSE|NASDAQ|AMEX)\s*[:：]\s*([A-Z]{1,5}(?:-[A-Z])?)(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])(\d{4}\.HK|\d{6}\.(?:SS|SZ))(?![A-Za-z0-9])"
    r")"
)
UPPER_WORD_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,5}(?:-[A-Z])?)(?![A-Za-z0-9])")

MIN_SEED_NOTES = 2
MIN_SEED_CONSOLIDATED = 1
MIN_SEED_PAGERANK_PCT = 0.75
GRAPH_SEED_SCORE_FLOOR = 0.75
OVERLAP_CORRELATED_THRESHOLD = 0.25
FIRST_PRINCIPLES_MIN_PR_PCT = 0.75

BUCKET_WEIGHTS: dict[str, float] = {
    "consolidated": 1.0,
    "intermediate": 0.5,
    "fragile": 0.2,
    "unreviewed": 0.1,
}
HOP_DECAY: dict[int, float] = {0: 1.0, 1: 0.5, 2: 0.25}


def load_known_tickers(
    sec_cache_path: Path = DEFAULT_SEC_TICKERS_CACHE,
    extra_tickers: set[str] | list[str] | None = None,
) -> set[str]:
    """Load known ticker whitelist from optional SEC cache + extra curated tickers."""
    known: set[str] = {str(t).strip().upper() for t in (extra_tickers or []) if str(t).strip()}
    if sec_cache_path.is_file():
        try:
            raw = json.loads(sec_cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = None
        if isinstance(raw, dict):
            for entry in raw.values():
                if isinstance(entry, dict) and entry.get("ticker"):
                    known.add(str(entry["ticker"]).strip().upper())
        elif isinstance(raw, list):
            for item in raw:
                if isinstance(item, str) and item.strip():
                    known.add(item.strip().upper())
    return {t for t in known if t and t not in FINANCIAL_ACRONYM_STOPLIST}


def _compile_alias_patterns(local_config: dict[str, Any]) -> dict[str, list[str]]:
    raw_aliases = local_config.get("aliases")
    if not isinstance(raw_aliases, dict):
        return {}
    out: dict[str, list[str]] = {}
    for sym, terms in raw_aliases.items():
        if not isinstance(terms, list):
            continue
        cleaned = [
            str(t).strip().lower() for t in terms if isinstance(t, str) and len(t.strip()) >= 2
        ]
        if cleaned:
            out[str(sym).strip().upper()] = cleaned
    return out


def _doc_matched_tickers(
    doc: dict[str, Any],
    known_tickers: set[str],
    aliases_by_sym: dict[str, list[str]],
) -> set[str]:
    text = f"{doc.get('text') or ''} {' '.join(doc.get('tags') or [])}"
    matched: set[str] = set()

    for match in EXPLICIT_TICKER_RE.finditer(text):
        candidate = next((g for g in match.groups() if g), "")
        sym = candidate.upper()
        if sym and sym not in FINANCIAL_ACRONYM_STOPLIST:
            matched.add(sym)

    for word in UPPER_WORD_RE.findall(text):
        if word in known_tickers and word not in FINANCIAL_ACRONYM_STOPLIST:
            matched.add(word)

    lowered = text.lower()
    for sym, alias_list in aliases_by_sym.items():
        if sym in FINANCIAL_ACRONYM_STOPLIST:
            continue
        if any(alias in lowered for alias in alias_list):
            matched.add(sym)
    return matched


def compute_node_neighborhood(
    seed_guids: set[str],
    corpus: dict[str, Any],
    percentiles: dict[str, float],
) -> tuple[dict[str, float], float, int]:
    """Propagate PageRank-weighted competence across 0, 1, and 2 hops."""
    if not seed_guids:
        return {}, 0.0, 0

    adjacency = corpus.get("adjacency") or {}
    stats_map = corpus.get("stats") or {}
    min_hop: dict[str, int] = {g: 0 for g in seed_guids}
    frontier = set(seed_guids)
    for hop in (1, 2):
        next_frontier: set[str] = set()
        for guid in frontier:
            for neighbor in adjacency.get(guid, []):
                if neighbor not in min_hop:
                    min_hop[neighbor] = hop
                    next_frontier.add(neighbor)
        frontier = next_frontier

    neighborhood: dict[str, float] = {}
    fp_hits = 0
    for guid, hop in min_hop.items():
        bucket = classify_bucket(stats_map.get(guid))
        pr_pct = float(percentiles.get(guid, 0.0))
        weight = HOP_DECAY[hop] * BUCKET_WEIGHTS.get(bucket, 0.1) * (0.25 + 0.75 * pr_pct)
        neighborhood[guid] = weight
        if hop == 2 and bucket == "consolidated" and pr_pct >= FIRST_PRINCIPLES_MIN_PR_PCT:
            fp_hits += 1

    graph_score = round(sum(w for g, w in neighborhood.items() if g not in seed_guids), 3)
    return neighborhood, graph_score, fp_hits


def compute_holding_overlap(
    candidate_neighborhood: dict[str, float],
    holding_neighborhoods: dict[str, dict[str, float]],
    *,
    exclude_symbol: str | None = None,
) -> tuple[str, float, str | None]:
    """Compute weighted Jaccard overlap against current holdings' graph neighborhoods."""
    if not candidate_neighborhood:
        return "N/A", 0.0, None

    best_sym: str | None = None
    best_score = 0.0
    comparable = False
    for hold_sym, hold_nb in sorted(holding_neighborhoods.items()):
        if exclude_symbol and hold_sym == exclude_symbol:
            continue
        if not hold_nb:
            continue
        comparable = True
        keys = set(candidate_neighborhood) | set(hold_nb)
        num = sum(min(candidate_neighborhood.get(k, 0.0), hold_nb.get(k, 0.0)) for k in keys)
        den = sum(max(candidate_neighborhood.get(k, 0.0), hold_nb.get(k, 0.0)) for k in keys)
        score = (num / den) if den > 0 else 0.0
        if score > best_score:
            best_score = score
            best_sym = hold_sym

    if not comparable:
        return "N/A", 0.0, None
    rounded = round(best_score, 3)
    if best_sym is not None and best_score >= OVERLAP_CORRELATED_THRESHOLD:
        return f"CORRELATED:{best_sym}", rounded, best_sym
    return "ORTHOGONAL", rounded, None


def extract_anki_seeds(
    corpus: dict[str, Any],
    local_config: dict[str, Any],
    known_tickers: set[str],
) -> dict[str, dict[str, Any]]:
    """Extract Circle-of-Competence ticker seeds from the Anki 金融 corpus."""
    docs = corpus.get("docs") or []
    stats_map = corpus.get("stats") or {}
    percentiles = _pagerank_percentiles(corpus.get("pagerank") or {})
    centrality = _centrality_percentiles(
        corpus.get("pagerank") or {}, corpus.get("adjacency") or {}
    )
    aliases_by_sym = _compile_alias_patterns(local_config)
    seed_guids_by_sym: dict[str, set[str]] = defaultdict(set)

    tallies: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "totalNotes": 0,
            "consolidatedNotes": 0,
            "intermediateNotes": 0,
            "fragileNotes": 0,
            "unreviewedNotes": 0,
            "maxPagerankPct": 0.0,
        }
    )

    for doc in docs:
        if not isinstance(doc, dict):
            continue
        syms = _doc_matched_tickers(doc, known_tickers, aliases_by_sym)
        if not syms:
            continue
        guid = str(doc.get("guid") or "")
        bucket = classify_bucket(stats_map.get(guid))
        pr_pct = float(percentiles.get(guid, 0.0))
        bucket_key = f"{bucket}Notes"
        for sym in syms:
            seed_guids_by_sym[sym].add(guid)
            row = tallies[sym]
            row["totalNotes"] += 1
            if bucket_key in row:
                row[bucket_key] += 1
            if pr_pct > row["maxPagerankPct"]:
                row["maxPagerankPct"] = pr_pct

    seeds: dict[str, dict[str, Any]] = {}
    for sym, row in sorted(tallies.items()):
        pr_pct = round(float(row["maxPagerankPct"]), 4)
        _nb, graph_score, fp_hits = compute_node_neighborhood(
            seed_guids_by_sym[sym], corpus, centrality
        )
        qualifies = (
            row["totalNotes"] >= MIN_SEED_NOTES
            or row["consolidatedNotes"] >= MIN_SEED_CONSOLIDATED
            or pr_pct >= MIN_SEED_PAGERANK_PCT
            or graph_score >= GRAPH_SEED_SCORE_FLOOR
        )
        if not qualifies:
            continue
        seeds[sym] = {
            "symbol": sym,
            "totalNotes": int(row["totalNotes"]),
            "consolidatedNotes": int(row["consolidatedNotes"]),
            "intermediateNotes": int(row["intermediateNotes"]),
            "fragileNotes": int(row["fragileNotes"]),
            "maxPagerankPct": pr_pct,
            "graphScore": graph_score,
            "firstPrinciplesHits": fp_hits,
        }
    return seeds


def _assign_dd_tier(
    total_notes: int,
    consolidated_notes: int,
    max_pagerank_pct: float,
    domain_hub_hits: int,
    graph_score: float,
) -> str:
    if (
        consolidated_notes >= 2
        or (consolidated_notes >= 1 and max_pagerank_pct >= 0.75)
        or (total_notes >= 1 and graph_score >= 1.5)
    ):
        return "WARM"
    if total_notes >= 1 or domain_hub_hits >= 2 or graph_score >= GRAPH_SEED_SCORE_FLOOR:
        return "PARTIAL"
    return "COLD"


def score_ticker_competence(
    symbol: str,
    corpus: dict[str, Any] | None,
    local_config: dict[str, Any],
    *,
    domain_keywords: list[str] | None = None,
    company_name: str | None = None,
) -> dict[str, Any]:
    """Score Circle-of-Competence DD effort (WARM / PARTIAL / COLD) for one ticker."""
    if not corpus:
        return {
            "available": False,
            "ddTier": "N/A",
            "totalNotes": 0,
            "consolidatedNotes": 0,
            "domainHubHits": 0,
            "maxPagerankPct": 0.0,
            "graphScore": 0.0,
            "firstPrinciplesHits": 0,
            "neighborhood": {},
        }

    sym = symbol.strip().upper()
    aliases_by_sym = _compile_alias_patterns(local_config)
    extra_terms = list(aliases_by_sym.get(sym) or [])
    if company_name:
        extra_terms.extend(
            t for t in tokenize(company_name) if len(t) >= 3 or (len(t) == 2 and not t.isascii())
        )

    sym_pattern = re.compile(rf"(?<![A-Z0-9]){re.escape(sym)}(?![A-Z0-9])")
    kw_tokens = {t.lower() for kw in (domain_keywords or []) for t in tokenize(kw)}

    stats_map = corpus.get("stats") or {}
    pagerank_map = corpus.get("pagerank") or {}
    percentiles = _pagerank_percentiles(pagerank_map)
    centrality = _centrality_percentiles(pagerank_map, corpus.get("adjacency") or {})

    total_notes = 0
    consolidated_notes = 0
    domain_hub_hits = 0
    max_pr = 0.0
    direct_guids: set[str] = set()
    domain_guids: set[str] = set()

    for doc in corpus.get("docs") or []:
        if not isinstance(doc, dict):
            continue
        raw_text = f"{doc.get('text') or ''} {' '.join(doc.get('tags') or [])}"
        lowered = raw_text.lower()
        direct_hit = bool(sym_pattern.search(raw_text)) or any(t in lowered for t in extra_terms)
        guid = str(doc.get("guid") or "")
        bucket = classify_bucket(stats_map.get(guid))
        pr_pct = float(percentiles.get(guid, 0.0))

        if direct_hit:
            total_notes += 1
            direct_guids.add(guid)
            if bucket == "consolidated":
                consolidated_notes += 1
            if pr_pct > max_pr:
                max_pr = pr_pct
        elif kw_tokens and bucket in ("consolidated", "intermediate"):
            doc_tokens = set(tokenize(lowered))
            if len(doc_tokens & kw_tokens) >= 2:
                domain_hub_hits += 1
                domain_guids.add(guid)

    neighborhood, graph_score, fp_hits = compute_node_neighborhood(
        direct_guids | domain_guids, corpus, centrality
    )
    dd_tier = _assign_dd_tier(total_notes, consolidated_notes, max_pr, domain_hub_hits, graph_score)
    return {
        "available": True,
        "ddTier": dd_tier,
        "totalNotes": total_notes,
        "consolidatedNotes": consolidated_notes,
        "domainHubHits": domain_hub_hits,
        "maxPagerankPct": round(max_pr, 4),
        "graphScore": graph_score,
        "firstPrinciplesHits": fp_hits,
        "neighborhood": neighborhood,
    }


def load_or_build_anki_context(
    *,
    anki_root: Path | None = None,
    cache_path: Path | None = DEFAULT_CACHE_PATH,
    config_path: Path | None = DEFAULT_CONFIG_PATH,
    sec_cache_path: Path = DEFAULT_SEC_TICKERS_CACHE,
    seeds_out_path: Path = DEFAULT_SEEDS_PATH,
    extra_tickers: set[str] | list[str] | None = None,
    write_seeds: bool = True,
) -> dict[str, Any]:
    """Load Anki corpus fail-open and optionally persist gitignored ticker seeds."""
    root = anki_root or _default_anki_root()
    corpus = load_corpus(root, cache_path)
    local_config = load_config(config_path)
    if corpus is None:
        return {"available": False, "corpus": None, "localConfig": local_config, "seeds": {}}

    known = load_known_tickers(sec_cache_path, extra_tickers=extra_tickers)
    seeds = extract_anki_seeds(corpus, local_config, known)
    if write_seeds:
        seeds_out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "seedCount": len(seeds),
            "seeds": seeds,
        }
        seeds_out_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return {"available": True, "corpus": corpus, "localConfig": local_config, "seeds": seeds}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print seed payload as JSON.")
    parser.add_argument("--no-write", action="store_true", help="Do not write .agents/state/ file.")
    parser.add_argument("--out", type=Path, default=DEFAULT_SEEDS_PATH)
    args = parser.parse_args(argv)

    ctx = load_or_build_anki_context(seeds_out_path=args.out, write_seeds=not args.no_write)
    if not ctx["available"]:
        print("Anki exports unavailable; failed open with 0 seeds.")
        return 0

    seeds = ctx["seeds"]
    if args.json:
        print(json.dumps({"seedCount": len(seeds), "seeds": seeds}, indent=2, ensure_ascii=False))
        return 0

    print(f"Extracted {len(seeds)} Anki Circle-of-Competence ticker seed(s):")
    for sym, row in seeds.items():
        print(
            f"- {sym}: notes={row['totalNotes']} "
            f"(consolidated={row['consolidatedNotes']}, maxPR={row['maxPagerankPct']:.0%})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
