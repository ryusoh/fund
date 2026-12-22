"""Offline 金融-deck prior brief for FEP gap audits.

Read-only CLI that retrieves first-principles priors for one ticker from the
local ~/dev/anki exports (staged note fields, PageRank graph, review stats) and
classifies each by structural centrality and review consolidation. Output is
meant for chat or gitignored .agents/state/ only: card text, tags, counts and
guids stay out of git-tracked files. Fails open (exit 0, ``available: false``)
when the Anki exports are absent.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import math
import os
import re
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "analysis"
DEFAULT_CACHE_PATH = ROOT / ".agents" / "state" / "anki_prior_cache.json.gz"
DEFAULT_CONFIG_PATH = ROOT / ".agents" / "state" / "anki_prior_config.json"
DEFAULT_EXCERPT_CHARS = 600

DECK_NAME = "金融"
FIELD_SEP = "\x1f"
LABEL_MAX_CHARS = 100
BM25_K1 = 1.5
BM25_B = 0.75
MIN_TERM_MATCH = 2
MIN_MATCH_FRACTION = 0.3
CONSOLIDATED_IVL_DAYS = 180
CONSOLIDATED_MIN_REPS = 3
FRAGILE_IVL_DAYS = 90
FRAGILE_MAX_REPS = 2
SEED_HITS_FOR_BLANKET = 3
FIRST_PRINCIPLES_MIN_PR_PCT = 0.75

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_ML_SPECIAL_TOKEN_RE = re.compile(r"\[(?:CLS|SEP|PAD|MASK|UNK|BOS|EOS)\]")
_ASCII_RE = re.compile(r"[a-z0-9][a-z0-9_+.-]*[a-z0-9]|[a-z0-9]")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]+")
_STOPWORDS = frozenset(
    "the and for are with that this from have has was were will would can could "
    "not but its their than then also into over under more most such what which "
    "how why does did via per vs corp corporation inc ltd limited holdings group "
    "company plc is of to in on by as at an or be it".split()
)


def _default_anki_root() -> Path:
    env_root = os.environ.get("ANKI_REPO_ROOT")
    return Path(env_root) if env_root else Path.home() / "dev" / "anki"


def _read_json_gz(path: Path) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def _load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _plain_text(raw: str) -> str:
    return " ".join(html.unescape(_HTML_TAG_RE.sub(" ", raw)).split())


def tokenize(text: str) -> list[str]:
    """ASCII word tokens plus CJK bigrams (isolated CJK characters as unigrams)."""
    special_tokens = _ML_SPECIAL_TOKEN_RE.findall(text)
    cleaned = _ML_SPECIAL_TOKEN_RE.sub(" ", text)
    if special_tokens:
        for tok in {t[1:-1] for t in special_tokens}:
            cleaned = re.sub(rf"\b{re.escape(tok)}\b", " ", cleaned)
    lowered = cleaned.lower()
    tokens = [
        t
        for t in _ASCII_RE.findall(lowered)
        if t not in _STOPWORDS and len(t) > 1 and not t.isdigit()
    ]
    for run in _CJK_RUN_RE.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def _source_paths(anki_root: Path) -> dict[str, Path]:
    return {
        "notes": anki_root / "data" / "cloudflare" / "collection" / "notes.json.gz",
        "anki_notes": anki_root / "data" / "anki" / "notes.json.gz",
        "cards": anki_root / "data" / "anki" / "cards.json.gz",
        "graph": anki_root / "graph" / "graph_data.json",
    }


def _cache_key(paths: dict[str, Path]) -> str:
    parts = ["v4"]
    for name in sorted(paths):
        path = paths[name]
        if path.is_file():
            stat = path.stat()
            parts.append(f"{name}:{stat.st_mtime_ns}:{stat.st_size}")
        else:
            parts.append(f"{name}:missing")
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _load_deck_docs(notes_path: Path) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for note in _read_json_gz(notes_path):
        if note.get("deck") != DECK_NAME:
            continue
        fields = str(note.get("flds") or "").split(FIELD_SEP)
        text = _plain_text(" ".join(fields))
        docs.append(
            {
                "guid": note["guid"],
                "label": _plain_text(fields[0])[:LABEL_MAX_CHARS],
                "tags": str(note.get("tags") or "").split(),
                "text": text,
            }
        )
    return docs


def _node_attr(node: dict[str, Any], long_key: str, short_key: str) -> Any:
    return node.get(long_key) if long_key in node else node.get(short_key)


def _graph_pagerank(nodes: list[dict[str, Any]], deck_guids: set[str]) -> dict[str, float]:
    pagerank: dict[str, float] = {}
    for node in nodes:
        nid = node.get("id")
        if nid in deck_guids and _node_attr(node, "deck", "d") == DECK_NAME:
            pagerank[nid] = float(_node_attr(node, "pagerank", "p") or 0.0)
    return pagerank


def _graph_adjacency(
    links: list[dict[str, Any]], pagerank: dict[str, float]
) -> dict[str, list[str]]:
    adjacency: dict[str, set[str]] = defaultdict(set)
    for link in links:
        src, tgt = _node_attr(link, "source", "s"), _node_attr(link, "target", "t")
        if src in pagerank and tgt in pagerank and src != tgt:
            adjacency[src].add(tgt)
            adjacency[tgt].add(src)
    return {k: sorted(v) for k, v in adjacency.items()}


def _load_graph(
    graph_path: Path, deck_guids: set[str]
) -> tuple[dict[str, float], dict[str, list[str]]]:
    if not graph_path.is_file():
        return {}, {}
    data = json.loads(graph_path.read_text(encoding="utf-8"))
    pagerank = _graph_pagerank(data.get("nodes", []), deck_guids)
    return pagerank, _graph_adjacency(data.get("links", []), pagerank)


def _load_note_ids(anki_notes_path: Path, deck_guids: set[str]) -> dict[str, int]:
    """Map deck note guid -> Anki note id."""
    if not anki_notes_path.is_file():
        return {}
    note_ids: dict[str, int] = {}
    for note in _read_json_gz(anki_notes_path):
        guid = note.get("guid")
        nid = note.get("id")
        if guid in deck_guids and nid is not None:
            note_ids[guid] = int(nid)
    return note_ids


def _reviewed_cards_by_guid(
    cards_path: Path, note_ids: dict[str, int]
) -> dict[str, list[dict[str, Any]]]:
    nid_to_guid = {nid: guid for guid, nid in note_ids.items()}
    per_note: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for card in _read_json_gz(cards_path):
        guid = nid_to_guid.get(card.get("nid"))
        if guid is not None and int(card.get("reps") or 0) > 0:
            per_note[guid].append(card)
    return per_note


def _load_review_stats(cards_path: Path, note_ids: dict[str, int]) -> dict[str, list[int]]:
    """Per-guid [min reps, total lapses, min ivl] across reviewed cards."""
    if not (note_ids and cards_path.is_file()):
        return {}
    return {
        guid: [
            min(int(c["reps"]) for c in cards),
            sum(int(c.get("lapses") or 0) for c in cards),
            min(int(c.get("ivl") or 0) for c in cards),
        ]
        for guid, cards in _reviewed_cards_by_guid(cards_path, note_ids).items()
    }


def _build_corpus(paths: dict[str, Path]) -> dict[str, Any]:
    docs = _load_deck_docs(paths["notes"])
    guids = {d["guid"] for d in docs}
    pagerank, adjacency = _load_graph(paths["graph"], guids)
    note_ids = _load_note_ids(paths["anki_notes"], guids)
    return {
        "docs": docs,
        "pagerank": pagerank,
        "adjacency": adjacency,
        "noteIds": note_ids,
        "stats": _load_review_stats(paths["cards"], note_ids),
    }


def _read_cache(cache_path: Path, key: str) -> dict[str, Any] | None:
    if not cache_path.is_file():
        return None
    try:
        cached = _read_json_gz(cache_path)
    except (OSError, ValueError, EOFError):
        return None
    if isinstance(cached, dict) and cached.get("key") == key:
        corpus = cached.get("corpus")
        return corpus if isinstance(corpus, dict) else None
    return None


def _write_cache(cache_path: Path, key: str, corpus: dict[str, Any]) -> None:
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(cache_path, "wt", encoding="utf-8") as handle:
            json.dump({"key": key, "corpus": corpus}, handle, ensure_ascii=False)
    except OSError:
        return


def load_corpus(anki_root: Path, cache_path: Path | None) -> dict[str, Any] | None:
    """Load the deck corpus, reusing a (mtime, size)-keyed cache when present."""
    paths = _source_paths(anki_root)
    if not paths["notes"].is_file():
        return None
    key = _cache_key(paths)
    if cache_path is not None:
        cached = _read_cache(cache_path, key)
        if cached is not None:
            return cached
    corpus = _build_corpus(paths)
    if cache_path is not None:
        _write_cache(cache_path, key, corpus)
    return corpus


def load_config(config_path: Path | None) -> dict[str, Any]:
    raw = _load_json(config_path) if config_path is not None else None
    return raw if isinstance(raw, dict) else {}


def _stem_words(path_str: Any) -> str:
    if not isinstance(path_str, str) or not path_str:
        return ""
    return Path(path_str).stem.replace("-", " ").replace("_", " ")


def _driver_legs(config: dict[str, Any]) -> list[tuple[str, str]]:
    legs: list[tuple[str, str]] = []
    for scenario in config.get("scenarios") or []:
        drivers = scenario.get("drivers") if isinstance(scenario, dict) else None
        build = drivers.get("revenueBuild") if isinstance(drivers, dict) else None
        for leg in build or []:
            if isinstance(leg, dict) and leg.get("label"):
                legs.append((str(leg.get("id") or leg["label"]), str(leg["label"])))
    return legs


def _derived_groups(config: dict[str, Any]) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    industry = _stem_words(config.get("industry_thesis"))
    if industry:
        groups.append({"id": "industry", "kind": "industry", "text": industry})
    seen_ids: set[str] = set()
    for leg_id, label in _driver_legs(config):
        if leg_id not in seen_ids:
            seen_ids.add(leg_id)
            groups.append({"id": f"driver:{leg_id}", "kind": "driver", "text": label})
    questions = (config.get("belief_state") or {}).get("open_questions") or []
    for idx, question in enumerate(questions):
        groups.append({"id": f"question:{idx + 1}", "kind": "question", "text": str(question)})
    return groups


def _normalize_queries(extra_query: str | list[str] | None) -> list[str]:
    if extra_query is None:
        return []
    raw = [extra_query] if isinstance(extra_query, str) else extra_query
    return [q.strip() for q in raw if q and q.strip()]


def build_seed_groups(
    symbol: str,
    config: dict[str, Any],
    local_config: dict[str, Any],
    extra_query: str | list[str] | None,
) -> list[dict[str, Any]]:
    """Seed groups from public ticker config plus optional local aliases and --query."""
    aliases = (local_config.get("aliases") or {}).get(symbol.upper()) or []
    entity = " ".join([symbol, str(config.get("name") or ""), *map(str, aliases)])
    groups: list[dict[str, Any]] = [
        {"id": "entity", "kind": "entity", "text": entity, "minMatch": 1, "minFraction": 0.0},
        *_derived_groups(config),
    ]
    queries = _normalize_queries(extra_query)
    for idx, query in enumerate(queries):
        qid = "query" if len(queries) == 1 else f"query:{idx + 1}"
        groups.append(
            {"id": qid, "kind": "query", "text": query, "minMatch": 1, "minFraction": 0.0}
        )
    return groups


def _prepare_doc_terms(
    docs: list[dict[str, Any]], vocabulary: set[str]
) -> tuple[list[int], list[dict[str, int]]]:
    lengths: list[int] = []
    term_freqs: list[dict[str, int]] = []
    for doc in docs:
        counts = Counter(tokenize(doc["text"]))
        lengths.append(sum(counts.values()))
        term_freqs.append({t: counts[t] for t in vocabulary if t in counts})
    return lengths, term_freqs


def _bm25_term_score(tf: int, idf: float, length: int, avg_len: float) -> float:
    norm = 1.0 - BM25_B + BM25_B * (length / avg_len)
    return idf * (tf * (BM25_K1 + 1.0)) / (tf + BM25_K1 * norm)


def _score_group(
    terms: list[str],
    min_match: int,
    min_fraction: float,
    term_freqs: list[dict[str, int]],
    lengths: list[int],
    idf: dict[str, float],
    avg_len: float,
) -> dict[int, float]:
    need = min(len(terms), max(min_match, math.ceil(len(terms) * min_fraction)))
    scores: dict[int, float] = {}
    for idx, freqs in enumerate(term_freqs):
        matched = [t for t in terms if t in freqs]
        if len(matched) >= need and matched:
            scores[idx] = sum(
                _bm25_term_score(freqs[t], idf[t], lengths[idx], avg_len) for t in matched
            )
    return scores


def build_bm25_index(docs: list[dict[str, Any]]) -> dict[str, Any]:
    """Pre-tokenize docs into an inverted index for fast repeated BM25 queries."""
    lengths: list[int] = []
    postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for idx, doc in enumerate(docs):
        counts = Counter(tokenize(doc["text"]))
        lengths.append(sum(counts.values()))
        for term, tf in counts.items():
            postings[term].append((idx, tf))
    total = len(docs)
    avg_len = (sum(lengths) / total) if total else 1.0
    return {
        "total": total,
        "lengths": lengths,
        "avgLen": avg_len or 1.0,
        "postings": dict(postings),
    }


def _score_group_indexed(
    terms: list[str],
    min_match: int,
    min_fraction: float,
    index: dict[str, Any],
) -> dict[int, float]:
    if not terms:
        return {}
    total = int(index["total"])
    lengths: list[int] = index["lengths"]
    avg_len = float(index["avgLen"])
    postings: dict[str, list[tuple[int, int]]] = index["postings"]
    need = min(len(terms), max(min_match, math.ceil(len(terms) * min_fraction)))
    doc_hits: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for term in terms:
        plist = postings.get(term)
        if not plist:
            continue
        df = len(plist)
        idf = math.log((total - df + 0.5) / (df + 0.5) + 1.0)
        for idx, tf in plist:
            doc_hits[idx].append((idf, tf))
    scores: dict[int, float] = {}
    for idx in sorted(doc_hits):
        hits = doc_hits[idx]
        if len(hits) >= need:
            scores[idx] = sum(_bm25_term_score(tf, idf, lengths[idx], avg_len) for idf, tf in hits)
    return scores


def score_groups_indexed(
    index: dict[str, Any], groups: list[dict[str, Any]]
) -> list[dict[int, float]]:
    """Score BM25 groups using a precomputed build_bm25_index() structure."""
    return [
        _score_group_indexed(
            sorted(set(tokenize(g["text"]))),
            int(g.get("minMatch", MIN_TERM_MATCH)),
            float(g.get("minFraction", MIN_MATCH_FRACTION)),
            index,
        )
        for g in groups
    ]


def score_groups(
    docs: list[dict[str, Any]], groups: list[dict[str, Any]]
) -> list[dict[int, float]]:
    """BM25 scores per group (doc index -> score); a group needs ``minMatch`` distinct terms
    (default MIN_TERM_MATCH, 1 for the entity group)."""
    group_terms = [sorted(set(tokenize(g["text"]))) for g in groups]
    vocabulary = {t for terms in group_terms for t in terms}
    lengths, term_freqs = _prepare_doc_terms(docs, vocabulary)
    total = len(docs)
    avg_len = (sum(lengths) / total) if total else 1.0
    avg_len = avg_len or 1.0
    df = Counter(t for freqs in term_freqs for t in freqs)
    idf = {t: math.log((total - df[t] + 0.5) / (df[t] + 0.5) + 1.0) for t in vocabulary}
    return [
        _score_group(
            terms,
            int(g.get("minMatch", MIN_TERM_MATCH)),
            float(g.get("minFraction", MIN_MATCH_FRACTION)),
            term_freqs,
            lengths,
            idf,
            avg_len,
        )
        for g, terms in zip(groups, group_terms, strict=True)
    ]


def classify_bucket(stats: list[int] | None) -> str:
    """Review-consolidation bucket from [min reps, total lapses, min ivl days]."""
    if not stats:
        return "unreviewed"
    reps, lapses, ivl = stats
    if lapses >= 1 or ivl < FRAGILE_IVL_DAYS or reps <= FRAGILE_MAX_REPS:
        return "fragile"
    if ivl >= CONSOLIDATED_IVL_DAYS and reps >= CONSOLIDATED_MIN_REPS and lapses == 0:
        return "consolidated"
    return "intermediate"


def _pagerank_percentiles(pagerank: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pagerank.values())
    count = len(ordered)
    if count == 0:
        return {}
    return {guid: bisect_left(ordered, value) / count for guid, value in pagerank.items()}


def _centrality_percentiles(
    pagerank: dict[str, float], adjacency: dict[str, list[str]]
) -> dict[str, float]:
    """Composite centrality percentile: max(directed PR pct, undirected degree pct)."""
    if not pagerank:
        return {}
    pr_pct = _pagerank_percentiles(pagerank)
    deg_pct = _pagerank_percentiles(
        {guid: float(len(adjacency.get(guid, []))) for guid in pagerank}
    )
    return {guid: max(pr_pct.get(guid, 0.0), deg_pct.get(guid, 0.0)) for guid in pagerank}


def _doc_record(
    doc: dict[str, Any],
    score: float,
    corpus: dict[str, Any],
    percentiles: dict[str, float],
    *,
    excerpt_chars: int = 0,
) -> dict[str, Any]:
    guid = doc["guid"]
    stats = corpus["stats"].get(guid)
    record: dict[str, Any] = {
        "guid": guid,
        "noteId": (corpus.get("noteIds") or {}).get(guid),
        "label": doc["label"],
        "score": round(score, 4),
        "pagerankPct": round(percentiles.get(guid, 0.0), 4),
        "bucket": classify_bucket(stats),
        "reps": stats[0] if stats else None,
        "lapses": stats[1] if stats else None,
        "ivlDays": stats[2] if stats else None,
    }
    if excerpt_chars > 0:
        record["excerpt"] = doc["text"][:excerpt_chars]
    return record


def _rank_hits(
    scores: dict[int, float],
    docs: list[dict[str, Any]],
    corpus: dict[str, Any],
    percentiles: dict[str, float],
    top: int,
    *,
    excerpt_chars: int = 0,
) -> list[dict[str, Any]]:
    weighted = sorted(
        scores.items(),
        key=lambda item: item[1] * (0.25 + 0.75 * percentiles.get(docs[item[0]]["guid"], 0.0)),
        reverse=True,
    )
    return [
        _doc_record(docs[idx], score, corpus, percentiles, excerpt_chars=excerpt_chars)
        for idx, score in weighted[:top]
    ]


def _blanket_hubs(
    seed_guids: list[str],
    docs_by_guid: dict[str, dict[str, Any]],
    corpus: dict[str, Any],
    percentiles: dict[str, float],
    top: int,
    *,
    excerpt_chars: int = 0,
) -> list[dict[str, Any]]:
    seeds = set(seed_guids)
    link_counts: Counter[str] = Counter()
    for guid in seeds:
        for neighbor in corpus["adjacency"].get(guid, []):
            if neighbor not in seeds and neighbor in docs_by_guid:
                link_counts[neighbor] += 1
    ranked = sorted(
        link_counts,
        key=lambda g: (link_counts[g], corpus["pagerank"].get(g, 0.0)),
        reverse=True,
    )
    hubs = []
    for guid in ranked[:top]:
        record = _doc_record(
            docs_by_guid[guid], 0.0, corpus, percentiles, excerpt_chars=excerpt_chars
        )
        record["seedLinks"] = link_counts[guid]
        hubs.append(record)
    return hubs


def _first_principles_anchors(
    seed_guids: list[str],
    blanket_guids: list[str],
    docs_by_guid: dict[str, dict[str, Any]],
    corpus: dict[str, Any],
    percentiles: dict[str, float],
    centrality: dict[str, float],
    top: int,
    *,
    excerpt_chars: int = 0,
) -> list[dict[str, Any]]:
    excluded = set(seed_guids) | set(blanket_guids)
    bridge_counts: Counter[str] = Counter()
    stats_map = corpus.get("stats") or {}
    adjacency = corpus.get("adjacency") or {}
    for b_guid in blanket_guids:
        for neighbor in adjacency.get(b_guid, []):
            if neighbor in excluded or neighbor not in docs_by_guid:
                continue
            if classify_bucket(stats_map.get(neighbor)) != "consolidated":
                continue
            if centrality.get(neighbor, 0.0) < FIRST_PRINCIPLES_MIN_PR_PCT:
                continue
            bridge_counts[neighbor] += 1

    ranked = sorted(
        bridge_counts,
        key=lambda g: (bridge_counts[g], centrality.get(g, 0.0), corpus["pagerank"].get(g, 0.0)),
        reverse=True,
    )
    anchors = []
    for guid in ranked[:top]:
        record = _doc_record(
            docs_by_guid[guid], 0.0, corpus, percentiles, excerpt_chars=excerpt_chars
        )
        record["bridgeLinks"] = bridge_counts[guid]
        record["centralityPct"] = round(centrality.get(guid, 0.0), 4)
        anchors.append(record)
    return anchors


def _filter_docs(docs: list[dict[str, Any]], exclude_tags: list[str]) -> list[dict[str, Any]]:
    blocked = {t.lower() for t in exclude_tags}
    if not blocked:
        return docs
    return [d for d in docs if not blocked.intersection(t.lower() for t in d["tags"])]


def _bucket_counts(groups: list[dict[str, Any]]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    seen: set[str] = set()
    for group in groups:
        for hit in group["hits"]:
            if hit["guid"] not in seen:
                seen.add(hit["guid"])
                counts[hit["bucket"]] += 1
    return dict(counts)


def build_prior_brief(
    symbol: str,
    config: dict[str, Any],
    corpus: dict[str, Any],
    local_config: dict[str, Any],
    *,
    extra_query: str | list[str] | None = None,
    top: int = 5,
    excerpt_chars: int = 0,
) -> dict[str, Any]:
    """Retrieve, bucket and graph-expand priors for one ticker."""
    docs = _filter_docs(corpus["docs"], list(local_config.get("exclude_tags") or []))
    docs_by_guid = {d["guid"]: d for d in docs}
    percentiles = _pagerank_percentiles(corpus["pagerank"])
    centrality = _centrality_percentiles(corpus["pagerank"], corpus["adjacency"])
    seeds = build_seed_groups(symbol, config, local_config, extra_query)
    all_scores = score_groups(docs, seeds)
    groups: list[dict[str, Any]] = []
    for seed, scores in zip(seeds, all_scores, strict=True):
        hits = _rank_hits(scores, docs, corpus, percentiles, top, excerpt_chars=excerpt_chars)
        groups.append({"id": seed["id"], "kind": seed["kind"], "covered": bool(hits), "hits": hits})
    seed_guids = [h["guid"] for g in groups for h in g["hits"][:SEED_HITS_FOR_BLANKET]]
    blanket = _blanket_hubs(
        seed_guids, docs_by_guid, corpus, percentiles, top, excerpt_chars=excerpt_chars
    )
    blanket_guids = [h["guid"] for h in blanket]
    return {
        "available": True,
        "symbol": symbol.upper(),
        "docCount": len(docs),
        "groups": groups,
        "uncoveredDrivers": [g["id"] for g in groups if g["kind"] == "driver" and not g["covered"]],
        "bucketCounts": _bucket_counts(groups),
        "blanket": blanket,
        "firstPrinciples": _first_principles_anchors(
            seed_guids,
            blanket_guids,
            docs_by_guid,
            corpus,
            percentiles,
            centrality,
            top,
            excerpt_chars=excerpt_chars,
        ),
    }


def unavailable_brief(symbol: str, reason: str) -> dict[str, Any]:
    return {"available": False, "symbol": symbol.upper(), "reason": reason}


def _format_hit(hit: dict[str, Any]) -> str:
    review = (
        f"reps={hit['reps']} lapses={hit['lapses']} ivl={hit['ivlDays']}d"
        if hit["reps"] is not None
        else "no reviews"
    )
    note_id = f"id={hit['noteId']}, " if hit.get("noteId") is not None else ""
    line = (
        f"    - [{hit['bucket']}] {hit['label']} ({note_id}PR {hit['pagerankPct']:.0%}, {review})"
    )
    if hit.get("excerpt"):
        line += f"\n      {hit['excerpt']}"
    return line


def format_brief(brief: dict[str, Any]) -> str:
    """Human-readable brief for chat consumption."""
    if not brief["available"]:
        return f"=== {brief['symbol']} — 金融 prior brief: SKIPPED ({brief['reason']}) ==="
    lines = [
        f"=== {brief['symbol']} — 金融 Prior Brief ({brief['docCount']} notes searched) ===",
        f"Buckets: {brief['bucketCounts'] or 'none'}",
    ]
    for group in brief["groups"]:
        status = "" if group["covered"] else " — UNCOVERED"
        lines.append(f"  {group['id']} ({group['kind']}){status}")
        lines.extend(_format_hit(hit) for hit in group["hits"])
    if brief["uncoveredDrivers"]:
        lines.append(f"Uncovered EIG drivers: {', '.join(brief['uncoveredDrivers'])}")
    if brief["blanket"]:
        lines.append("Markov blanket (1-hop neighbors):")
        lines.extend(_format_hit(hit) for hit in brief["blanket"])
    if brief.get("firstPrinciples"):
        lines.append("First-principles anchors (2-hop consolidated top-quartile structural hubs):")
        lines.extend(_format_hit(hit) for hit in brief["firstPrinciples"])
    return "\n".join(lines)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True, help="Ticker symbol to brief.")
    parser.add_argument(
        "--name",
        default=None,
        help="Company name fallback when <TICKER>.json does not exist yet.",
    )
    parser.add_argument(
        "--query", action="append", default=None, help="Extra free-text seed group (repeatable)."
    )
    parser.add_argument("--top", type=int, default=5, help="Hits per seed group.")
    parser.add_argument(
        "--show-body",
        action="store_true",
        help="Include truncated plain-text note bodies for epistemic review.",
    )
    parser.add_argument(
        "--excerpt-chars",
        type=int,
        default=DEFAULT_EXCERPT_CHARS,
        help="Max characters for --show-body excerpts.",
    )
    parser.add_argument("--anki-root", type=Path, default=None, help="Anki repo root.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--cache-path", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text.")
    return parser


def run(args: argparse.Namespace) -> dict[str, Any]:
    symbol = args.ticker.upper()
    ticker_config = _load_json(args.data_dir / f"{symbol}.json")
    if not isinstance(ticker_config, dict):
        fallback_name = args.name.strip() if isinstance(args.name, str) else ""
        if _normalize_queries(args.query) or fallback_name:
            ticker_config = {"symbol": symbol, "name": fallback_name}
        else:
            return unavailable_brief(symbol, f"no {symbol}.json under {args.data_dir}")
    anki_root = args.anki_root or _default_anki_root()
    corpus = load_corpus(anki_root, None if args.no_cache else args.cache_path)
    if corpus is None:
        return unavailable_brief(symbol, f"Anki exports not found under {anki_root}")
    return build_prior_brief(
        symbol,
        ticker_config,
        corpus,
        load_config(args.config),
        extra_query=args.query,
        top=args.top,
        excerpt_chars=args.excerpt_chars if args.show_body else 0,
    )


def main(argv: list[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    brief = run(args)
    sys.stdout.write(
        (json.dumps(brief, indent=2, ensure_ascii=False) if args.json else format_brief(brief))
        + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
