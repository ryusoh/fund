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
import math
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import requests

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.anki_prior import (
    DEFAULT_CACHE_PATH,
    DEFAULT_CONFIG_PATH,
    _centrality_percentiles,
    _default_anki_root,
    _pagerank_percentiles,
    build_bm25_index,
    classify_bucket,
    load_config,
    load_corpus,
    score_groups,
    score_groups_indexed,
    tokenize,
)
from scripts.filings.contracts.env_keys import SEC_USER_AGENT_ENV

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEEDS_PATH = ROOT / ".agents" / "state" / "anki_screener_seeds.json"
DEFAULT_SEC_TICKERS_CACHE = ROOT / ".agents" / "state" / "sec_company_tickers.json"
DEFAULT_UNIVERSE_PATH = ROOT / "data" / "analysis" / "screener_universe.json"
DEFAULT_HOLDINGS_PATH = ROOT / "data" / "holdings_details.json"
SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_CACHE_TTL_DAYS = 30.0
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")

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
GRAPH_SEED_SCORE_FLOOR = 8.0
WARM_GRAPH_SCORE_FLOOR = 35.0
DIRECT_MASS_SATURATION = 800.0
STUB_FLOOR = 0.5
STUB_FULL_WEIGHT_TOKENS = 20

SHARE_CLASS_CANONICAL: dict[str, str] = {
    "GOOGL": "GOOG",
    "BRK-A": "BRK-B",
    "FOXA": "FOX",
    "NWSA": "NWS",
}
OVERLAP_CORRELATED_THRESHOLD = 0.08
FIRST_PRINCIPLES_MIN_PR_PCT = 0.75
PEER_CENTROID_TOP_K = 10
PEER_CENTROID_MIN_PEERS = 2
DOMAIN_FALLBACK_TOP_K = 5
HOP1_MAX_NODES = 25
HOP2_MAX_NODES = 50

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


AliasMatcher = tuple[re.Pattern[str] | None, str | None, str | None]


def _compile_alias_patterns(local_config: dict[str, Any]) -> dict[str, list[AliasMatcher]]:
    raw_aliases = local_config.get("aliases")
    if not isinstance(raw_aliases, dict):
        return {}
    out: dict[str, list[AliasMatcher]] = {}
    for sym, terms in raw_aliases.items():
        if not isinstance(terms, list):
            continue
        matchers: list[AliasMatcher] = []
        for term in terms:
            if not isinstance(term, str):
                continue
            cleaned = term.strip()
            if len(cleaned) < 2:
                continue
            if cleaned.isascii():
                case_sensitive = len(cleaned) <= 4 and any(c.isupper() for c in cleaned)
                flags = 0 if case_sensitive else re.IGNORECASE
                pattern = re.compile(
                    rf"(?<![A-Za-z0-9]){re.escape(cleaned)}(?![A-Za-z0-9])",
                    flags,
                )
                if case_sensitive:
                    matchers.append((pattern, None, cleaned))
                else:
                    matchers.append((pattern, cleaned.lower(), None))
            else:
                matchers.append((None, cleaned.lower(), None))
        if matchers:
            out[str(sym).strip().upper()] = matchers
    return out


def _matches_any_alias(raw_text: str, lowered: str, matchers: list[AliasMatcher]) -> bool:
    for pattern, needle_lower, needle_exact in matchers:
        if pattern is None:
            if needle_lower is not None and needle_lower in lowered:
                return True
        elif needle_exact is not None:
            if needle_exact in raw_text and pattern.search(raw_text):
                return True
        elif needle_lower is not None and needle_lower in lowered and pattern.search(raw_text):
            return True
    return False


def _doc_matched_tickers(
    doc: dict[str, Any],
    known_tickers: set[str],
    aliases_by_sym: dict[str, list[AliasMatcher]],
    priority_tickers: set[str] | None = None,
) -> set[str]:
    text = f"{doc.get('text') or ''} {' '.join(doc.get('tags') or [])}"
    matched: set[str] = set()
    allowed_two_letter = (priority_tickers or set()) | set(aliases_by_sym)

    for match in EXPLICIT_TICKER_RE.finditer(text):
        candidate = next((g for g in match.groups() if g), "")
        sym = candidate.upper()
        if sym and sym not in FINANCIAL_ACRONYM_STOPLIST:
            matched.add(sym)

    for word in UPPER_WORD_RE.findall(text):
        if word in FINANCIAL_ACRONYM_STOPLIST or word not in known_tickers:
            continue
        if len(word) >= 3 or word in allowed_two_letter:
            matched.add(word)

    lowered = text.lower()
    for sym, matchers in aliases_by_sym.items():
        if sym in FINANCIAL_ACRONYM_STOPLIST:
            continue
        if _matches_any_alias(text, lowered, matchers):
            matched.add(sym)
    return matched


def _expand_degree_dampened_hop(
    frontier_weights: dict[str, float],
    visited: set[str],
    adjacency: dict[str, list[str]],
) -> dict[str, float]:
    """Accumulate symmetric degree-normalized edge mass (1 / sqrt(deg(u) * deg(v)))."""
    mass: dict[str, float] = defaultdict(float)
    for src, src_w in frontier_weights.items():
        nbs = adjacency.get(src, [])
        inv_src = 1.0 / math.sqrt(max(1, len(nbs)))
        for dst in nbs:
            if dst not in visited:
                inv_dst = 1.0 / math.sqrt(max(1, len(adjacency.get(dst, []))))
                mass[dst] += src_w * inv_src * inv_dst
    return mass


def _populate_direct_and_hop1(
    seed_guids: set[str],
    stats_map: dict[str, list[int]],
    percentiles: dict[str, float],
    adjacency: dict[str, list[str]],
) -> tuple[dict[str, float], dict[str, float]]:
    neighborhood: dict[str, float] = {}
    for guid in seed_guids:
        b_w = BUCKET_WEIGHTS.get(classify_bucket(stats_map.get(guid)), 0.1)
        c = float(percentiles.get(guid, 0.0))
        neighborhood[guid] = HOP_DECAY[0] * b_w * (0.25 + 0.75 * c)

    seed_mass = 1.0 / math.sqrt(max(1, len(seed_guids)))
    mass1 = _expand_degree_dampened_hop(
        {guid: seed_mass for guid in seed_guids}, set(neighborhood), adjacency
    )
    ranked1: list[tuple[float, float, str]] = []
    for node, mass in mass1.items():
        b_w = BUCKET_WEIGHTS.get(classify_bucket(stats_map.get(node)), 0.1)
        c = float(percentiles.get(node, 0.0))
        w = HOP_DECAY[1] * b_w * (0.25 + 0.75 * c) * min(1.0, mass * 2.0)
        ranked1.append((mass * b_w, w, node))
    ranked1.sort(reverse=True)

    hop1_nodes: dict[str, float] = {}
    for _, w, node in ranked1[:HOP1_MAX_NODES]:
        neighborhood[node] = w
        hop1_nodes[node] = w
    return neighborhood, hop1_nodes


def _populate_hop1_centroid(
    seed_guids: set[str],
    stats_map: dict[str, list[int]],
    percentiles: dict[str, float],
) -> tuple[dict[str, float], dict[str, float]]:
    c_scale = min(0.5, 1.0 / math.sqrt(max(1, len(seed_guids))))
    neighborhood: dict[str, float] = {}
    for guid in seed_guids:
        b_w = BUCKET_WEIGHTS.get(classify_bucket(stats_map.get(guid)), 0.1)
        c = float(percentiles.get(guid, 0.0))
        neighborhood[guid] = HOP_DECAY[1] * b_w * (0.25 + 0.75 * c) * c_scale
    return neighborhood, dict(neighborhood)


def _note_stub_weight(text: str) -> float:
    """Smooth monotonic weight in [STUB_FLOOR, 1.0] from unique non-stopword token count."""
    unique_tokens = len(set(tokenize(text)))
    return STUB_FLOOR + (1.0 - STUB_FLOOR) * min(1.0, unique_tokens / STUB_FULL_WEIGHT_TOKENS)


def _canonical_ticker_set(syms: set[str]) -> set[str]:
    return {SHARE_CLASS_CANONICAL.get(s, s) for s in syms}


def _direct_note_weight(
    guid: str,
    stats_map: dict[str, list[int]],
    stub_weights: dict[str, float] | None,
    mention_counts: dict[str, int] | None,
) -> float:
    bucket_w = BUCKET_WEIGHTS.get(classify_bucket(stats_map.get(guid)), 0.1)
    stub_w = float(stub_weights.get(guid, 1.0)) if stub_weights is not None else 1.0
    mentions = max(1, int(mention_counts.get(guid, 1))) if mention_counts is not None else 1
    return bucket_w * stub_w / math.sqrt(mentions)


def compute_node_neighborhood(
    seed_guids: set[str],
    corpus: dict[str, Any],
    percentiles: dict[str, float],
    *,
    seed_hop: int = 0,
    extra_hop1_guids: set[str] | None = None,
    stub_weights: dict[str, float] | None = None,
    mention_counts: dict[str, int] | None = None,
) -> tuple[dict[str, float], float, int]:
    """Bounded, degree-dampened centrality propagation across 0, 1, and 2 hops."""
    if not seed_guids and not extra_hop1_guids:
        return {}, 0.0, 0

    adjacency = corpus.get("adjacency") or {}
    stats_map = corpus.get("stats") or {}
    if seed_hop == 0:
        neighborhood, hop1_nodes = _populate_direct_and_hop1(
            seed_guids, stats_map, percentiles, adjacency
        )
        for guid in sorted(extra_hop1_guids or ()):
            if guid in neighborhood:
                continue
            b_w = BUCKET_WEIGHTS.get(classify_bucket(stats_map.get(guid)), 0.1)
            c = float(percentiles.get(guid, 0.0))
            w = HOP_DECAY[1] * b_w * (0.25 + 0.75 * c) * 0.5
            neighborhood[guid] = w
            hop1_nodes[guid] = w
    else:
        combined_hop1 = seed_guids | (extra_hop1_guids or set())
        neighborhood, hop1_nodes = _populate_hop1_centroid(combined_hop1, stats_map, percentiles)

    mass2 = _expand_degree_dampened_hop(hop1_nodes, set(neighborhood), adjacency)
    ranked2: list[tuple[float, float, str, str, float]] = []
    for node, mass in mass2.items():
        bucket = classify_bucket(stats_map.get(node))
        b_w = BUCKET_WEIGHTS.get(bucket, 0.1)
        c = float(percentiles.get(node, 0.0))
        w = HOP_DECAY[2] * b_w * (0.25 + 0.75 * c) * min(1.0, mass * 4.0)
        ranked2.append((mass * b_w * (0.25 + 0.75 * c), w, node, bucket, c))
    ranked2.sort(reverse=True)

    fp_hits = 0
    for _, w, node, bucket, c in ranked2[:HOP2_MAX_NODES]:
        neighborhood[node] = w
        if bucket == "consolidated" and c >= FIRST_PRINCIPLES_MIN_PR_PCT:
            fp_hits += 1

    hop_score = sum(w for g, w in neighborhood.items() if seed_hop != 0 or g not in seed_guids)
    direct_pts = 0.0
    if seed_hop == 0:
        direct_mass = sum(
            _direct_note_weight(g, stats_map, stub_weights, mention_counts) for g in seed_guids
        )
        direct_pts = 60.0 * min(1.0, math.log1p(direct_mass) / math.log1p(DIRECT_MASS_SATURATION))
    nb_pts = 30.0 * (1.0 - math.exp(-hop_score / 1.2))
    fp_pts = 10.0 * min(1.0, fp_hits / 20.0)
    graph_score = round(min(100.0, direct_pts + nb_pts + fp_pts), 1)
    return neighborhood, graph_score, fp_hits


def _cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    dot = sum(v * vec_b[k] for k, v in vec_a.items() if k in vec_b)
    return dot / (norm_a * norm_b)


def compute_holding_overlap(
    candidate_neighborhood: dict[str, float],
    holding_neighborhoods: dict[str, dict[str, float]],
    *,
    exclude_symbol: str | None = None,
) -> tuple[str, float, str | None]:
    """Compute L2-normalized cosine similarity against current holdings' graph neighborhoods."""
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
        score = _cosine_similarity(candidate_neighborhood, hold_nb)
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
    *,
    priority_tickers: set[str] | None = None,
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

    excluded_by_sym, verified_by_sym = _all_guid_overrides(local_config)
    stub_weights: dict[str, float] = {}
    mention_counts: dict[str, int] = {}

    for doc in docs:
        if not isinstance(doc, dict):
            continue
        guid = str(doc.get("guid") or "")
        syms = _doc_matched_tickers(
            doc, known_tickers, aliases_by_sym, priority_tickers=priority_tickers
        )
        for sym, v_guids in verified_by_sym.items():
            if guid in v_guids:
                syms.add(sym)
        if not syms:
            continue
        stub_weights[guid] = _note_stub_weight(str(doc.get("text") or ""))
        mention_counts[guid] = len(_canonical_ticker_set(syms))
        bucket = classify_bucket(stats_map.get(guid))
        pr_pct = float(percentiles.get(guid, 0.0))
        bucket_key = f"{bucket}Notes"
        for sym in syms:
            if guid in excluded_by_sym.get(sym, set()):
                continue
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
            seed_guids_by_sym[sym],
            corpus,
            centrality,
            stub_weights=stub_weights,
            mention_counts=mention_counts,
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


def _assign_dd_tier(graph_score: float) -> str:
    if graph_score >= WARM_GRAPH_SCORE_FLOOR:
        return "WARM"
    if graph_score >= GRAPH_SEED_SCORE_FLOOR:
        return "PARTIAL"
    return "COLD"


_COMPANY_NAME_STOPWORDS: frozenset[str] = frozenset(
    {
        "new",
        "inc",
        "corp",
        "corporation",
        "incorporated",
        "holding",
        "holdings",
        "ltd",
        "limited",
        "group",
        "plc",
        "n.v",
        "nv",
        "sa",
        "se",
        "ag",
        "co",
        "company",
        "class",
        "common",
        "stock",
        "shares",
        "adr",
        "ads",
        "york",
        "re",
        "reg",
        "registered",
        "taiwan",
        "china",
        "america",
        "american",
        "national",
        "united",
        "global",
        "international",
        "worldwide",
        "technology",
        "technologies",
        "semiconductor",
        "semiconductors",
        "manufacturing",
        "manufactur",
        "wholesale",
        "retail",
        "systems",
        "solutions",
        "services",
        "communications",
        "networks",
        "industries",
        "industrial",
        "energy",
        "financial",
        "resources",
        "health",
        "healthcare",
        "pharmaceutical",
        "pharmaceuticals",
        "therapeutics",
        "electronics",
        "materials",
        "motors",
        "automotive",
        "bank",
        "banking",
        "trust",
        "capital",
        "partners",
        "enterprises",
        "products",
        "brands",
        "labs",
        "laboratories",
        "software",
        "cloud",
        "digital",
        "media",
        "entertainment",
        "telecom",
        "telecommunications",
        "insurance",
        "properties",
        "realty",
        "coherent",
        "applied",
        "general",
        "standard",
        "first",
        "southern",
        "northern",
        "western",
        "eastern",
        "pacific",
        "atlantic",
        "central",
        "public",
        "state",
        "power",
        "electric",
        "gas",
        "oil",
        "mining",
        "metals",
        "chemical",
        "chemicals",
        "medical",
        "bio",
        "biosciences",
        "total",
        "world",
        "home",
        "research",
        "advanced",
        "micro",
        "devices",
        "shell",
        "union",
        "meta",
        "platforms",
        "apple",
        "target",
        "visa",
        "gamble",
        "depot",
    }
)


_LEGAL_ENTITY_SUFFIXES: frozenset[str] = frozenset(
    {
        "inc",
        "corp",
        "corporation",
        "incorporated",
        "ltd",
        "limited",
        "plc",
        "co",
        "company",
        "holdings",
        "holding",
        "group",
        "n.v",
        "nv",
        "sa",
        "se",
        "ag",
        "class",
        "common",
        "stock",
        "shares",
        "adr",
        "ads",
        "etf",
        "the",
        "wholesale",
        "platforms",
    }
)


def _name_ascii_needles(company_name: str | None) -> tuple[str, ...]:
    if not company_name:
        return ()
    core_ascii = [
        tok for tok in tokenize(company_name) if tok.isascii() and tok not in _LEGAL_ENTITY_SUFFIXES
    ]
    return tuple(core_ascii[:2])


def _company_name_matchers(
    company_name: str | None,
) -> tuple[re.Pattern[str] | None, list[str]]:
    if not company_name:
        return None, []
    core_ascii: list[str] = []
    cjk_tokens: list[str] = []
    for tok in tokenize(company_name):
        if tok.isascii():
            if tok not in _LEGAL_ENTITY_SUFFIXES:
                core_ascii.append(tok)
        elif len(tok) >= 2:
            cjk_tokens.append(tok)

    if len(core_ascii) >= 2:
        pair = core_ascii[:2]
        if any(
            t not in _COMPANY_NAME_STOPWORDS and t not in FINANCIAL_ACRONYM_STOPLIST for t in pair
        ):
            phrase = r"\s+".join(re.escape(t) for t in pair)
            ascii_re: re.Pattern[str] | None = re.compile(rf"(?<![a-z0-9]){phrase}(?![a-z0-9])")
        else:
            ascii_re = None
    elif len(core_ascii) == 1:
        tok = core_ascii[0]
        if (
            len(tok) >= 4
            and tok not in _COMPANY_NAME_STOPWORDS
            and tok not in FINANCIAL_ACRONYM_STOPLIST
        ):
            ascii_re = re.compile(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])")
        else:
            ascii_re = None
    else:
        ascii_re = None
    return ascii_re, cjk_tokens


_FINANCE_CONTEXT_RE = re.compile(
    r"(?<![a-z0-9])(?:pe|pb|ps|peg|roe|roa|roic|roce|fcf|ocf|ebitda|ebit|eps|dcf|wacc|ev|"
    r"cagr|moat|valuation|revenue|margin|margins|dividend|buyback|capex|opex|guidance|earnings|"
    r"ticker|equity|stock|shares|market\s+cap|balance\s+sheet)(?![a-z0-9])"
)
_FINANCE_CJK_TERMS: tuple[str, ...] = (
    "估值",
    "财报",
    "护城河",
    "市值",
    "股价",
    "市盈率",
    "自由现金流",
    "毛利率",
    "净利率",
    "现金流",
    "分红",
    "回购",
    "营收",
    "业绩",
    "竞争壁垒",
)


def _all_guid_overrides(
    local_config: dict[str, Any],
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    excluded: dict[str, set[str]] = {}
    verified: dict[str, set[str]] = {}
    for raw_map, target in (
        (local_config.get("excluded_guids"), excluded),
        (local_config.get("verified_guids"), verified),
    ):
        if not isinstance(raw_map, dict):
            continue
        for sym, guids in raw_map.items():
            if isinstance(guids, list):
                cleaned = {str(g).strip() for g in guids if str(g).strip()}
                if cleaned:
                    target[str(sym).strip().upper()] = cleaned
    return excluded, verified


def _compile_context_regex(context_terms: list[str] | None) -> re.Pattern[str] | None:
    if not context_terms:
        return None
    tokens: list[str] = []
    for term in context_terms:
        for tok in tokenize(term):
            if (
                tok.isascii()
                and len(tok) >= 4
                and tok not in _LEGAL_ENTITY_SUFFIXES
                and tok not in FINANCIAL_ACRONYM_STOPLIST
            ):
                tokens.append(tok)
    if not tokens:
        return None
    return re.compile(
        rf"(?<![a-z0-9])(?:{'|'.join(re.escape(t) for t in sorted(set(tokens)))})(?![a-z0-9])"
    )


def _has_finance_or_industry_context(lowered: str, industry_re: re.Pattern[str] | None) -> bool:
    if _FINANCE_CONTEXT_RE.search(lowered):
        return True
    if any(term in lowered for term in _FINANCE_CJK_TERMS):
        return True
    return bool(industry_re is not None and industry_re.search(lowered))


def _single_word_name_guard(
    company_name: str | None,
    docs: list[Any],
) -> tuple[re.Pattern[str] | None, bool]:
    """For single-token ASCII company names, require capitalization and corpus-checked context."""
    if not company_name:
        return None, False
    core_ascii = [
        tok for tok in tokenize(company_name) if tok.isascii() and tok not in _LEGAL_ENTITY_SUFFIXES
    ]
    if len(core_ascii) != 1:
        return None, False
    tok = core_ascii[0]
    if len(tok) < 4 or tok in _COMPANY_NAME_STOPWORDS or tok in FINANCIAL_ACRONYM_STOPLIST:
        return None, False
    cap_re = re.compile(
        rf"(?<![A-Za-z0-9]){re.escape(tok[0].upper())}"
        rf"(?:{re.escape(tok[1:])}|{re.escape(tok[1:].upper())})(?![A-Za-z0-9])"
    )
    low_re = re.compile(rf"(?<![A-Za-z0-9]){re.escape(tok)}(?![A-Za-z0-9])")
    cap_hits = 0
    low_hits = 0
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        text = str(doc.get("text") or "")
        if cap_re.search(text):
            cap_hits += 1
        if low_re.search(text):
            low_hits += 1
    return cap_re, (low_hits > 0 and low_hits * 4 >= cap_hits)


def _doc_matches_ticker(
    raw_text: str,
    lowered: str,
    sym: str,
    sym_pattern: re.Pattern[str],
    alias_matchers: list[AliasMatcher],
    name_ascii_re: re.Pattern[str] | None,
    name_cjk_terms: list[str],
    *,
    is_tracked_or_curated: bool = True,
    industry_re: re.Pattern[str] | None = None,
    name_cap_re: re.Pattern[str] | None = None,
    name_requires_context: bool = False,
    sym_needles: tuple[str, ...] = (),
    name_needles: tuple[str, ...] = (),
) -> bool:
    if name_cap_re is not None:
        name_hit = (
            (not name_needles or name_needles[0] in lowered)
            and bool(name_cap_re.search(raw_text))
            and (
                not name_requires_context or _has_finance_or_industry_context(lowered, industry_re)
            )
        )
    else:
        name_hit = (
            name_ascii_re is not None
            and (not name_needles or all(tok in lowered for tok in name_needles))
            and bool(name_ascii_re.search(lowered))
        )
    if (
        _matches_any_alias(raw_text, lowered, alias_matchers)
        or name_hit
        or any(term in lowered for term in name_cjk_terms)
    ):
        return True
    if sym_needles and not any(s in raw_text for s in sym_needles):
        return False
    if not sym_pattern.search(raw_text):
        return False
    if is_tracked_or_curated:
        return True
    explicit_hit = any(
        (next((g for g in m.groups() if g), "").upper() == sym)
        for m in EXPLICIT_TICKER_RE.finditer(raw_text)
    )
    if explicit_hit:
        return True
    if len(sym) <= 2:
        return False
    if len(sym) == 3:
        if industry_re is not None:
            return bool(industry_re.search(lowered))
        return _has_finance_or_industry_context(lowered, industry_re)
    return True


def _build_verified_by_guid(verified_by_sym: dict[str, set[str]]) -> dict[str, set[str]]:
    by_guid: dict[str, set[str]] = defaultdict(set)
    for sym, guids in verified_by_sym.items():
        for guid in guids:
            by_guid[guid].add(sym)
    return by_guid


def _doc_mention_count(
    doc: dict[str, Any],
    guid: str,
    known_tickers: set[str],
    aliases_by_sym: dict[str, list[AliasMatcher]],
    verified_by_guid: dict[str, set[str]],
) -> int:
    syms = _doc_matched_tickers(doc, known_tickers, aliases_by_sym)
    if guid in verified_by_guid:
        syms |= verified_by_guid[guid]
    return max(1, len(_canonical_ticker_set(syms)))


def build_corpus_search_index(
    corpus: dict[str, Any],
    local_config: dict[str, Any],
    *,
    known_tickers: set[str] | None = None,
) -> dict[str, Any]:
    """Precompute reusable text, regex, centrality, BM25, and note-weight structures."""
    docs = [d for d in (corpus.get("docs") or []) if isinstance(d, dict)]
    raw_texts = [f"{d.get('text') or ''} {' '.join(d.get('tags') or [])}" for d in docs]
    lower_texts = [t.lower() for t in raw_texts]
    pagerank_map = corpus.get("pagerank") or {}
    aliases_by_sym = _compile_alias_patterns(local_config)
    excluded_by_sym, verified_by_sym = _all_guid_overrides(local_config)
    verified_by_guid = _build_verified_by_guid(verified_by_sym)
    ticker_set = known_tickers if known_tickers is not None else set()
    stub_weights: dict[str, float] = {}
    mention_counts: dict[str, int] = {}
    for doc in docs:
        guid = str(doc.get("guid") or "")
        stub_weights[guid] = _note_stub_weight(str(doc.get("text") or ""))
        mention_counts[guid] = _doc_mention_count(
            doc, guid, ticker_set, aliases_by_sym, verified_by_guid
        )
    return {
        "docs": docs,
        "rawTexts": raw_texts,
        "lowerTexts": lower_texts,
        "bm25Index": build_bm25_index(docs),
        "percentiles": _pagerank_percentiles(pagerank_map),
        "centrality": _centrality_percentiles(pagerank_map, corpus.get("adjacency") or {}),
        "aliasesBySym": aliases_by_sym,
        "excludedBySym": excluded_by_sym,
        "verifiedBySym": verified_by_sym,
        "stubWeights": stub_weights,
        "mentionCounts": mention_counts,
        "singleWordGuards": {},
    }


def _resolve_single_word_guard(
    company_name: str | None,
    docs: list[Any],
    search_index: dict[str, Any] | None,
) -> tuple[re.Pattern[str] | None, bool]:
    if search_index is None:
        return _single_word_name_guard(company_name, docs)
    guards: dict[str | None, tuple[re.Pattern[str] | None, bool]] = search_index["singleWordGuards"]
    if company_name not in guards:
        guards[company_name] = _single_word_name_guard(company_name, docs)
    return guards[company_name]


def find_direct_ticker_guids(
    symbol: str,
    corpus: dict[str, Any],
    local_config: dict[str, Any],
    *,
    company_name: str | None = None,
    percentiles: dict[str, float] | None = None,
    is_tracked_or_curated: bool = True,
    context_terms: list[str] | None = None,
    search_index: dict[str, Any] | None = None,
) -> tuple[set[str], int, int, float]:
    """Return (direct_guids, total_notes, consolidated_notes, max_pagerank_pct) for one ticker."""
    sym = symbol.strip().upper()
    canonical_sym = SHARE_CLASS_CANONICAL.get(sym, sym)
    if search_index is not None:
        all_aliases = search_index["aliasesBySym"]
        excluded_by_sym = search_index["excludedBySym"]
        verified_by_sym = search_index["verifiedBySym"]
        docs = search_index["docs"]
        raw_texts = search_index["rawTexts"]
        lower_texts = search_index["lowerTexts"]
        pct_map = percentiles if percentiles is not None else search_index["percentiles"]
    else:
        all_aliases = _compile_alias_patterns(local_config)
        excluded_by_sym, verified_by_sym = _all_guid_overrides(local_config)
        docs = [d for d in (corpus.get("docs") or []) if isinstance(d, dict)]
        raw_texts = [f"{d.get('text') or ''} {' '.join(d.get('tags') or [])}" for d in docs]
        lower_texts = [t.lower() for t in raw_texts]
        pct_map = (
            percentiles
            if percentiles is not None
            else _pagerank_percentiles(corpus.get("pagerank") or {})
        )

    alias_terms = list(all_aliases.get(sym) or [])
    if canonical_sym != sym:
        alias_terms.extend(all_aliases.get(canonical_sym) or [])
    excluded = excluded_by_sym.get(sym, set()) | excluded_by_sym.get(canonical_sym, set())
    verified = verified_by_sym.get(sym, set()) | verified_by_sym.get(canonical_sym, set())
    has_alias_override = bool(alias_terms)
    name_ascii_re, name_cjk_terms = _company_name_matchers(company_name)
    name_needles = _name_ascii_needles(company_name)
    name_cap_re, name_requires_context = _resolve_single_word_guard(
        company_name, docs, search_index
    )
    industry_re = _compile_context_regex(context_terms)
    sym_needles = tuple(sorted({sym, canonical_sym}))
    sym_alts = "|".join(re.escape(s) for s in sym_needles)
    sym_pattern = re.compile(rf"(?<![A-Z0-9])(?:{sym_alts})(?![A-Z0-9])")
    stats_map = corpus.get("stats") or {}

    direct_guids: set[str] = set()
    consolidated_notes = 0
    max_pr = 0.0

    for doc, raw_text, lowered in zip(docs, raw_texts, lower_texts, strict=True):
        guid = str(doc.get("guid") or "")
        if guid in excluded:
            continue
        if guid not in verified and not _doc_matches_ticker(
            raw_text,
            lowered,
            sym,
            sym_pattern,
            alias_terms,
            name_ascii_re,
            name_cjk_terms,
            is_tracked_or_curated=is_tracked_or_curated or has_alias_override,
            industry_re=industry_re,
            name_cap_re=name_cap_re,
            name_requires_context=name_requires_context,
            sym_needles=sym_needles,
            name_needles=name_needles,
        ):
            continue
        direct_guids.add(guid)
        if classify_bucket(stats_map.get(guid)) == "consolidated":
            consolidated_notes += 1
        max_pr = max(max_pr, float(pct_map.get(guid, 0.0)))

    return direct_guids, len(direct_guids), consolidated_notes, max_pr


def build_peer_graph_centroid(
    peer_direct_guids: dict[str, set[str]],
    corpus: dict[str, Any],
    centrality: dict[str, float],
    *,
    top_k: int = PEER_CENTROID_TOP_K,
    min_peers: int = PEER_CENTROID_MIN_PEERS,
) -> set[str]:
    """Derive a deterministic domain hub centroid from bucket peers' 1-hop graph neighbors."""
    adjacency = corpus.get("adjacency") or {}
    stats_map = corpus.get("stats") or {}
    pagerank_map = corpus.get("pagerank") or {}
    valid_guids = {
        str(d.get("guid") or "") for d in (corpus.get("docs") or []) if isinstance(d, dict)
    }

    peer_counts: Counter[str] = Counter()
    for guids in peer_direct_guids.values():
        if not guids:
            continue
        reached = set(guids)
        for guid in guids:
            reached.update(adjacency.get(guid, []))
        for node in reached:
            if node in valid_guids and classify_bucket(stats_map.get(node)) in (
                "consolidated",
                "intermediate",
            ):
                peer_counts[node] += 1

    eligible = [guid for guid, count in peer_counts.items() if count >= min_peers]
    ranked = sorted(
        eligible,
        key=lambda g: (peer_counts[g], centrality.get(g, 0.0), float(pagerank_map.get(g, 0.0)), g),
        reverse=True,
    )
    return set(ranked[:top_k])


def _bm25_domain_fallback_guids(
    corpus: dict[str, Any],
    centrality: dict[str, float],
    terms: list[str],
    *,
    top_k: int = DOMAIN_FALLBACK_TOP_K,
    min_match: int | None = None,
    min_fraction: float | None = None,
    min_bm25: float = 0.0,
    docs: list[dict[str, Any]] | None = None,
    bm25_index: dict[str, Any] | None = None,
) -> set[str]:
    """Bounded BM25 fallback over yfinance industry/sector or summary technical terms."""
    cleaned = [t.strip() for t in terms if isinstance(t, str) and t.strip()]
    doc_list = (
        docs if docs is not None else [d for d in (corpus.get("docs") or []) if isinstance(d, dict)]
    )
    if not cleaned or not doc_list:
        return set()

    stats_map = corpus.get("stats") or {}
    group: dict[str, Any] = {"id": "domain", "kind": "domain", "text": " ".join(cleaned)}
    if min_match is not None:
        group["minMatch"] = min_match
    if min_fraction is not None:
        group["minFraction"] = min_fraction
    raw_scores = (
        score_groups_indexed(bm25_index, [group])[0]
        if bm25_index is not None
        else score_groups(doc_list, [group])[0]
    )
    scored: list[tuple[float, str]] = []
    for idx, bm25_score in raw_scores.items():
        if bm25_score < min_bm25:
            continue
        guid = str(doc_list[idx].get("guid") or "")
        if classify_bucket(stats_map.get(guid)) not in ("consolidated", "intermediate"):
            continue
        weight = bm25_score * (0.25 + 0.75 * centrality.get(guid, 0.0))
        scored.append((weight, guid))
    scored.sort(reverse=True)
    return {guid for _, guid in scored[:top_k]}


def score_ticker_competence(
    symbol: str,
    corpus: dict[str, Any] | None,
    local_config: dict[str, Any],
    *,
    peer_centroid_guids: set[str] | None = None,
    industry_terms: list[str] | None = None,
    domain_keywords: list[str] | None = None,
    summary_terms: list[str] | None = None,
    company_name: str | None = None,
    is_tracked_or_curated: bool = True,
    search_index: dict[str, Any] | None = None,
    known_tickers: set[str] | None = None,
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

    if search_index is not None:
        percentiles = search_index["percentiles"]
        centrality = search_index["centrality"]
        idx_docs: list[dict[str, Any]] | None = search_index["docs"]
        bm25_index: dict[str, Any] | None = search_index["bm25Index"]
    else:
        pagerank_map = corpus.get("pagerank") or {}
        percentiles = _pagerank_percentiles(pagerank_map)
        centrality = _centrality_percentiles(pagerank_map, corpus.get("adjacency") or {})
        idx_docs = None
        bm25_index = None
    direct_guids, total_notes, consolidated_notes, max_pr = find_direct_ticker_guids(
        symbol,
        corpus,
        local_config,
        company_name=company_name,
        percentiles=percentiles,
        is_tracked_or_curated=is_tracked_or_curated,
        context_terms=industry_terms,
        search_index=search_index,
    )

    fallback_terms = [*(industry_terms or []), *(domain_keywords or [])]
    bm25_guids = _bm25_domain_fallback_guids(
        corpus, centrality, fallback_terms, docs=idx_docs, bm25_index=bm25_index
    )
    if summary_terms:
        doc_count = len(idx_docs) if idx_docs is not None else len(corpus.get("docs") or ())
        bm25_floor = min(8.0, math.log(max(2, doc_count)))
        bm25_guids |= _bm25_domain_fallback_guids(
            corpus,
            centrality,
            summary_terms,
            min_match=1,
            min_fraction=0.0,
            min_bm25=bm25_floor,
            docs=idx_docs,
            bm25_index=bm25_index,
        )

    stub_weights: dict[str, float] | None = None
    mention_counts: dict[str, int] | None = None
    if direct_guids:
        seed_guids = direct_guids
        seed_hop = 0
        domain_hub_hits = len(bm25_guids)
        extra_hop1 = bm25_guids
        if search_index is not None:
            stub_weights = search_index.get("stubWeights")
            mention_counts = search_index.get("mentionCounts")
        else:
            aliases_by_sym = _compile_alias_patterns(local_config)
            _excl, verified_by_sym = _all_guid_overrides(local_config)
            verified_by_guid = _build_verified_by_guid(verified_by_sym)
            ticker_set = known_tickers if known_tickers is not None else set()
            stub_weights = {}
            mention_counts = {}
            for doc in corpus.get("docs") or ():
                if not isinstance(doc, dict):
                    continue
                guid = str(doc.get("guid") or "")
                if guid in direct_guids:
                    stub_weights[guid] = _note_stub_weight(str(doc.get("text") or ""))
                    mention_counts[guid] = _doc_mention_count(
                        doc, guid, ticker_set, aliases_by_sym, verified_by_guid
                    )
    elif peer_centroid_guids:
        seed_guids = set(peer_centroid_guids) | bm25_guids
        seed_hop = 1
        domain_hub_hits = len(seed_guids)
        extra_hop1 = None
    else:
        seed_guids = bm25_guids
        seed_hop = 1
        domain_hub_hits = len(seed_guids)
        extra_hop1 = None

    neighborhood, graph_score, fp_hits = compute_node_neighborhood(
        seed_guids,
        corpus,
        centrality,
        seed_hop=seed_hop,
        extra_hop1_guids=extra_hop1,
        stub_weights=stub_weights,
        mention_counts=mention_counts,
    )
    dd_tier = _assign_dd_tier(graph_score)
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


def refresh_sec_tickers_cache(
    sec_cache_path: Path = DEFAULT_SEC_TICKERS_CACHE,
    *,
    ttl_days: float = SEC_CACHE_TTL_DAYS,
    force: bool = False,
    now_utc: datetime.datetime | None = None,
) -> bool:
    """Auto-fetch and cache SEC company_tickers.json when SEC_USER_AGENT is set."""
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    if not force and sec_cache_path.is_file():
        mtime = datetime.datetime.fromtimestamp(
            sec_cache_path.stat().st_mtime, tz=datetime.timezone.utc
        )
        if (now - mtime).total_seconds() / 86400.0 <= ttl_days:
            return True

    user_agent = os.environ.get(SEC_USER_AGENT_ENV, "").strip()
    if not user_agent:
        return False

    try:
        resp = requests.get(
            SEC_COMPANY_TICKERS_URL,
            headers={"User-Agent": user_agent},
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict) or not payload:
            return False
        sec_cache_path.parent.mkdir(parents=True, exist_ok=True)
        sec_cache_path.write_text(json.dumps(payload), encoding="utf-8")
        return True
    except (requests.RequestException, ValueError, OSError):
        return False


def _diagnose_corpus_health(
    corpus: dict[str, Any], pct_map: dict[str, float], cent_map: dict[str, float]
) -> dict[str, int]:
    cjk_docs = 0
    ascii_docs = 0
    cjk_pr_ge75 = 0
    cjk_cent_ge75 = 0
    ascii_pr_ge75 = 0
    ascii_cent_ge75 = 0
    for doc in corpus.get("docs") or []:
        if not isinstance(doc, dict):
            continue
        guid = str(doc.get("guid") or "")
        is_cjk = bool(_CJK_CHAR_RE.search(str(doc.get("label") or "")))
        pr_hit = pct_map.get(guid, 0.0) >= FIRST_PRINCIPLES_MIN_PR_PCT
        cent_hit = cent_map.get(guid, 0.0) >= FIRST_PRINCIPLES_MIN_PR_PCT
        if is_cjk:
            cjk_docs += 1
            cjk_pr_ge75 += int(pr_hit)
            cjk_cent_ge75 += int(cent_hit)
        else:
            ascii_docs += 1
            ascii_pr_ge75 += int(pr_hit)
            ascii_cent_ge75 += int(cent_hit)
    return {
        "totalDocs": cjk_docs + ascii_docs,
        "cjkDocs": cjk_docs,
        "asciiDocs": ascii_docs,
        "cjkTopQuartilePr": cjk_pr_ge75,
        "cjkTopQuartileCentrality": cjk_cent_ge75,
        "asciiTopQuartilePr": ascii_pr_ge75,
        "asciiTopQuartileCentrality": ascii_cent_ge75,
    }


def _diagnose_holdings(
    holdings_path: Path,
    corpus: dict[str, Any],
    local_config: dict[str, Any],
    pct_map: dict[str, float],
    *,
    search_index: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, float]]]:
    raw = load_config(holdings_path)
    held_syms = sorted(str(k).upper() for k in raw)
    rows: list[dict[str, Any]] = []
    holding_nbs: dict[str, dict[str, float]] = {}
    for sym in held_syms:
        sym_only = find_direct_ticker_guids(sym, corpus, {}, percentiles=pct_map)[1]
        comp = score_ticker_competence(sym, corpus, local_config, search_index=search_index)
        nb = comp.get("neighborhood") or {}
        holding_nbs[sym] = nb
        rows.append(
            {
                "symbol": sym,
                "symbolOnlyNotes": sym_only,
                "withAliasNotes": comp["totalNotes"],
                "consolidatedNotes": comp["consolidatedNotes"],
                "ddTier": comp["ddTier"],
                "graphScore": comp["graphScore"],
                "firstPrinciplesHits": comp["firstPrinciplesHits"],
                "nbSize": len(nb),
            }
        )
    return rows, holding_nbs


def _diagnose_buckets(
    universe_path: Path,
    corpus: dict[str, Any],
    local_config: dict[str, Any],
    pct_map: dict[str, float],
    cent_map: dict[str, float],
    holding_nbs: dict[str, dict[str, float]],
    *,
    search_index: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    raw = load_config(universe_path)
    raw_buckets = raw.get("buckets")
    buckets: dict[str, Any] = raw_buckets if isinstance(raw_buckets, dict) else {}
    docs_by_guid = {
        str(d.get("guid") or ""): str(d.get("label") or "")
        for d in (corpus.get("docs") or [])
        if isinstance(d, dict)
    }
    summaries: list[dict[str, Any]] = []
    for bid, bdata in buckets.items():
        if not isinstance(bdata, dict):
            continue
        syms = [str(s).strip().upper() for s in (bdata.get("tickers") or []) if str(s).strip()]
        peer_direct = {
            sym: find_direct_ticker_guids(
                sym, corpus, local_config, percentiles=pct_map, search_index=search_index
            )[0]
            for sym in syms
        }
        centroid = build_peer_graph_centroid(peer_direct, corpus, cent_map)
        cjk_cnt = sum(1 for g in centroid if _CJK_CHAR_RE.search(docs_by_guid.get(g, "")))
        ticker_rows: list[dict[str, Any]] = []
        for sym in syms:
            comp = score_ticker_competence(
                sym,
                corpus,
                local_config,
                peer_centroid_guids=centroid or None,
                search_index=search_index,
            )
            ov_tag, max_ov, _ = compute_holding_overlap(
                comp.get("neighborhood") or {}, holding_nbs, exclude_symbol=sym
            )
            ticker_rows.append(
                {
                    "symbol": sym,
                    "directNotes": comp["totalNotes"],
                    "domainHubHits": comp["domainHubHits"],
                    "nbSize": len(comp.get("neighborhood") or {}),
                    "ddTier": comp["ddTier"],
                    "graphScore": comp["graphScore"],
                    "firstPrinciplesHits": comp["firstPrinciplesHits"],
                    "overlapTag": ov_tag,
                    "maxHoldingOverlap": max_ov,
                }
            )
        summaries.append(
            {
                "bucket": str(bid),
                "tickerCount": len(syms),
                "directTickerCount": sum(1 for g in peer_direct.values() if g),
                "centroidSize": len(centroid),
                "centroidCjkCount": cjk_cnt,
                "centroidAsciiCount": len(centroid) - cjk_cnt,
                "tickers": ticker_rows,
            }
        )
    return summaries


def run_anki_diagnostic(
    *,
    anki_root: Path | None = None,
    cache_path: Path | None = DEFAULT_CACHE_PATH,
    config_path: Path | None = DEFAULT_CONFIG_PATH,
    universe_path: Path = DEFAULT_UNIVERSE_PATH,
    holdings_path: Path = DEFAULT_HOLDINGS_PATH,
) -> dict[str, Any]:
    """Run privacy-safe aggregate diagnostics over local Anki graph & screener health."""
    root = anki_root or _default_anki_root()
    corpus = load_corpus(root, cache_path)
    if corpus is None:
        return {"available": False, "reason": f"Anki exports not found under {root}"}

    local_config = load_config(config_path)
    known_tickers = load_known_tickers()
    search_index = build_corpus_search_index(corpus, local_config, known_tickers=known_tickers)
    pct_map = search_index["percentiles"]
    cent_map = search_index["centrality"]
    holding_rows, holding_nbs = _diagnose_holdings(
        holdings_path, corpus, local_config, pct_map, search_index=search_index
    )
    return {
        "available": True,
        "corpusHealth": _diagnose_corpus_health(corpus, pct_map, cent_map),
        "holdings": holding_rows,
        "buckets": _diagnose_buckets(
            universe_path,
            corpus,
            local_config,
            pct_map,
            cent_map,
            holding_nbs,
            search_index=search_index,
        ),
    }


def format_anki_diagnostic(diag: dict[str, Any]) -> str:
    """Format privacy-safe Anki knowledge-graph diagnostic metrics for chat/terminal."""
    if not diag.get("available"):
        return f"=== Anki Graph Diagnostic: SKIPPED ({diag.get('reason')}) ===\n"
    ch = diag["corpusHealth"]
    lines = [
        f"=== Anki 金融 Graph Diagnostic ({ch['totalDocs']} docs: CJK={ch['cjkDocs']}, ASCII={ch['asciiDocs']}) ===",
        (
            f"Top-quartile centrality: CJK PR={ch['cjkTopQuartilePr']} -> Composite={ch['cjkTopQuartileCentrality']} | "
            f"ASCII PR={ch['asciiTopQuartilePr']} -> Composite={ch['asciiTopQuartileCentrality']}"
        ),
        "Holdings (alias sanity & bounded nb):",
    ]
    for h in diag.get("holdings") or []:
        lines.append(
            f"  {h['symbol']:<6} sym={h['symbolOnlyNotes']:>3} alias={h['withAliasNotes']:>4} "
            f"cons={h['consolidatedNotes']:>4} nb={h['nbSize']:>4} dd={h['ddTier']:<7} "
            f"graph={h['graphScore']:>6.2f} fp={h['firstPrinciplesHits']:>2}"
        )
    for b in diag.get("buckets") or []:
        lines.append(
            f"Bucket {b['bucket']} ({b['directTickerCount']}/{b['tickerCount']} direct | "
            f"centroid={b['centroidSize']}: CJK={b['centroidCjkCount']}, ASCII={b['centroidAsciiCount']}):"
        )
        for t in b.get("tickers") or []:
            lines.append(
                f"  {t['symbol']:<6} dir={t['directNotes']:>3} hub={t['domainHubHits']:>2} "
                f"nb={t['nbSize']:>3} dd={t['ddTier']:<7} graph={t['graphScore']:>5.2f} "
                f"fp={t['firstPrinciplesHits']:>2} {t['overlapTag']:<16} ({t['maxHoldingOverlap']:.3f})"
            )
    return "\n".join(lines) + "\n"


def load_or_build_anki_context(
    *,
    anki_root: Path | None = None,
    cache_path: Path | None = DEFAULT_CACHE_PATH,
    config_path: Path | None = DEFAULT_CONFIG_PATH,
    sec_cache_path: Path = DEFAULT_SEC_TICKERS_CACHE,
    seeds_out_path: Path = DEFAULT_SEEDS_PATH,
    extra_tickers: set[str] | list[str] | None = None,
    write_seeds: bool = True,
    refresh_sec: bool = False,
) -> dict[str, Any]:
    """Load Anki corpus fail-open and optionally persist gitignored ticker seeds."""
    root = anki_root or _default_anki_root()
    corpus = load_corpus(root, cache_path)
    local_config = load_config(config_path)
    if corpus is None:
        return {"available": False, "corpus": None, "localConfig": local_config, "seeds": {}}

    if refresh_sec:
        refresh_sec_tickers_cache(sec_cache_path)
    known = load_known_tickers(sec_cache_path, extra_tickers=extra_tickers)
    priority = {str(t).strip().upper() for t in (extra_tickers or []) if str(t).strip()}
    seeds = extract_anki_seeds(corpus, local_config, known, priority_tickers=priority)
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
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    parser.add_argument("--no-write", action="store_true", help="Do not write .agents/state/ file.")
    parser.add_argument("--out", type=Path, default=DEFAULT_SEEDS_PATH)
    parser.add_argument(
        "--diagnose", action="store_true", help="Run privacy-safe graph diagnostic."
    )
    parser.add_argument(
        "--refresh-sec", action="store_true", help="Refresh SEC company_tickers cache if stale."
    )
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--holdings", type=Path, default=DEFAULT_HOLDINGS_PATH)
    args = parser.parse_args(argv)

    if args.diagnose:
        diag = run_anki_diagnostic(universe_path=args.universe, holdings_path=args.holdings)
        if args.json:
            print(json.dumps(diag, indent=2, ensure_ascii=False))
        else:
            print(format_anki_diagnostic(diag), end="")
        return 0

    ctx = load_or_build_anki_context(
        seeds_out_path=args.out, write_seeds=not args.no_write, refresh_sec=args.refresh_sec
    )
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
