"""Tests for Munger Screener & Anki Circle-of-Competence Seeding (scripts.analysis.screener)."""

from __future__ import annotations

import datetime
import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import anki_screener_seed, screener


def _write_gz_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle)


def _synthetic_anki_root(tmp_path: Path) -> Path:
    anki_root = tmp_path / "anki"
    notes = [
        # WARM ticker: AVGO with 2 consolidated notes + acronym AI/PE noise
        {
            "guid": "g1",
            "deck": "金融",
            "flds": "博通 Broadcom AVGO Tomahawk 5\x1fMerchant silicon AI switch AI EV PE ROE",
            "tags": "semiconductor",
        },
        {
            "guid": "g2",
            "deck": "金融",
            "flds": "AVGO Jericho 3AI\x1fData center networking moat FCF margin",
            "tags": "networking",
        },
        # Single-mention fragile ticker: MRVL (only 1 unreviewed/fragile note -> NOT seeded by floor, but PARTIAL if in curated)
        {
            "guid": "g3",
            "deck": "金融",
            "flds": "Marvell MRVL optical DSP\x1fPAM4 SerDes",
            "tags": "optical",
        },
        # Seeded via consolidated note + Chinese alias: COST
        {
            "guid": "g4",
            "deck": "金融",
            "flds": "开市客会员费飞轮\x1fScale economies shared moat",
            "tags": "retail",
        },
        # Non-finance deck ignored
        {
            "guid": "g5",
            "deck": "Other",
            "flds": "NVDA GPU\x1fignored",
            "tags": "",
        },
    ]
    anki_notes = [{"guid": f"g{i}", "id": i} for i in range(1, 6)]
    cards = [
        {"nid": 1, "reps": 5, "lapses": 0, "ivl": 240},  # consolidated
        {"nid": 2, "reps": 4, "lapses": 0, "ivl": 200},  # consolidated
        {"nid": 3, "reps": 1, "lapses": 1, "ivl": 20},  # fragile
        {"nid": 4, "reps": 6, "lapses": 0, "ivl": 300},  # consolidated
    ]
    graph = {
        "nodes": [
            {"id": "g1", "deck": "金融", "pagerank": 0.9},
            {"id": "g2", "deck": "金融", "pagerank": 0.8},
            {"id": "g3", "deck": "金融", "pagerank": 0.1},
            {"id": "g4", "deck": "金融", "pagerank": 0.7},
        ],
        "links": [],
    }
    _write_gz_json(anki_root / "data" / "cloudflare" / "collection" / "notes.json.gz", notes)
    _write_gz_json(anki_root / "data" / "anki" / "notes.json.gz", anki_notes)
    _write_gz_json(anki_root / "data" / "anki" / "cards.json.gz", cards)
    (anki_root / "graph").mkdir(parents=True, exist_ok=True)
    (anki_root / "graph" / "graph_data.json").write_text(json.dumps(graph), encoding="utf-8")
    return anki_root


def test_extract_metrics_and_inversion_disqualifiers() -> None:
    healthy = screener.extract_metrics(
        "AVGO",
        {
            "currentPrice": 150.0,
            "fiftyTwoWeekHigh": 200.0,
            "averageVolume": 10_000_000,
            "enterpriseValue": 600_000_000_000,
            "ebitda": 30_000_000_000,
            "totalDebt": 20_000_000_000,
            "totalCash": 30_000_000_000,
            "operatingCashflow": 25_000_000_000,
            "freeCashflow": 22_000_000_000,
            "totalRevenue": 55_000_000_000,
            "operatingMargins": 0.35,
            "returnOnEquity": 0.32,
            "forwardPE": 18.0,
            "enterpriseToEbitda": 12.0,
            "revenueGrowth": 0.25,
        },
    )
    assert screener.check_inversion_disqualifiers(healthy) == []
    qual = screener.score_quality(healthy)
    val = screener.score_valuation(healthy)
    assert qual >= 90.0
    assert val >= 65.0
    assert screener.classify_candidate(qual, val, []) == "FAT_PITCH"

    bad = screener.extract_metrics(
        "BAD",
        {
            "currentPrice": 10.0,
            "averageVolume": 100_000,  # $1M ADV -> ILLIQUID
            "ebitda": 100.0,
            "totalDebt": 500.0,
            "totalCash": 0.0,  # 5.0x netDebt/EBITDA -> HIGH_LEVERAGE
            "operatingCashflow": -10.0,  # NEG_OCF
            "forwardPE": 60.0,
            "revenueGrowth": 0.05,  # RICH_SLOW_GROWTH
        },
    )
    flags = screener.check_inversion_disqualifiers(bad)
    assert set(flags) == {"NEG_OCF", "HIGH_LEVERAGE", "ILLIQUID", "RICH_SLOW_GROWTH"}
    assert screener.classify_candidate(80.0, 80.0, flags) == "REJECT"


def test_anki_seeding_filters_acronyms_and_scores_dd_tiers(tmp_path: Path) -> None:
    anki_root = _synthetic_anki_root(tmp_path)
    config_path = tmp_path / "anki_prior_config.json"
    config_path.write_text(json.dumps({"aliases": {"COST": ["开市客"]}}), encoding="utf-8")
    seeds_out = tmp_path / "anki_screener_seeds.json"

    ctx = anki_screener_seed.load_or_build_anki_context(
        anki_root=anki_root,
        cache_path=tmp_path / "anki_cache.json.gz",
        config_path=config_path,
        sec_cache_path=tmp_path / "missing_sec.json",
        seeds_out_path=seeds_out,
        extra_tickers={"AVGO", "MRVL", "AI", "PE", "ROE"},
        write_seeds=True,
    )
    assert ctx["available"] is True
    seeds = ctx["seeds"]
    assert "AVGO" in seeds
    assert "COST" in seeds  # matched via Chinese alias + consolidated card
    assert "MRVL" not in seeds  # 1 fragile note below seed floor
    assert "AI" not in seeds and "PE" not in seeds and "ROE" not in seeds
    assert seeds_out.is_file()

    avgo_comp = anki_screener_seed.score_ticker_competence(
        "AVGO", ctx["corpus"], ctx["localConfig"], domain_keywords=["networking", "silicon"]
    )
    assert avgo_comp["ddTier"] == "PARTIAL"
    assert avgo_comp["consolidatedNotes"] == 2
    assert avgo_comp["graphScore"] < anki_screener_seed.WARM_GRAPH_SCORE_FLOOR

    mrvl_comp = anki_screener_seed.score_ticker_competence(
        "MRVL", ctx["corpus"], ctx["localConfig"], domain_keywords=["networking", "silicon"]
    )
    assert mrvl_comp["ddTier"] == "COLD"

    cold_comp = anki_screener_seed.score_ticker_competence(
        "ZZZZ", ctx["corpus"], ctx["localConfig"], domain_keywords=["timber"]
    )
    assert cold_comp["ddTier"] == "COLD"

    # Fail-open when Anki exports are absent
    missing_ctx = anki_screener_seed.load_or_build_anki_context(
        anki_root=tmp_path / "missing_anki",
        cache_path=None,
        config_path=None,
        seeds_out_path=tmp_path / "unused_seeds.json",
    )
    assert missing_ctx["available"] is False
    assert missing_ctx["seeds"] == {}


def test_run_screener_offline_ranking_and_privacy(tmp_path: Path) -> None:
    anki_root = _synthetic_anki_root(tmp_path)
    universe_path = tmp_path / "screener_universe.json"
    universe_path.write_text(
        json.dumps(
            {
                "buckets": {
                    "test": {
                        "label": "Test",
                        "keywords": ["networking"],
                        "tickers": ["AVGO", "COLD", "REJECT_WARM"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    holdings_path = tmp_path / "holdings_details.json"
    holdings_path.write_text(json.dumps({"AVGO": {"shares": "10"}}), encoding="utf-8")
    watchlist_path = tmp_path / "watchlist.json"
    watchlist_path.write_text(json.dumps({"tickers": ["COLD"]}), encoding="utf-8")

    good_info = {
        "shortName": "Great Co",
        "currentPrice": 140.0,
        "fiftyTwoWeekHigh": 200.0,
        "averageVolume": 8_000_000,
        "enterpriseValue": 100_000_000_000,
        "ebitda": 10_000_000_000,
        "totalDebt": 2_000_000_000,
        "totalCash": 5_000_000_000,
        "operatingCashflow": 9_000_000_000,
        "freeCashflow": 8_000_000_000,
        "totalRevenue": 25_000_000_000,
        "operatingMargins": 0.30,
        "returnOnEquity": 0.28,
        "forwardPE": 16.0,
        "enterpriseToEbitda": 10.0,
        "revenueGrowth": 0.22,
    }
    bad_warm_info = {**good_info, "operatingCashflow": -100.0}

    cache_path = tmp_path / "screener_cache.json"
    now_iso = "2026-12-08T12:00:00+00:00"
    cache_path.write_text(
        json.dumps(
            {
                "AVGO": {"fetchedAt": now_iso, "info": good_info},
                "COLD": {"fetchedAt": now_iso, "info": good_info},
                "REJECT_WARM": {"fetchedAt": now_iso, "info": bad_warm_info},
            }
        ),
        encoding="utf-8",
    )

    out_path = tmp_path / "screener_candidates.json"
    payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        out_path=out_path,
        offline=True,
        use_anki=True,
        anki_root=anki_root,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )

    ranked_syms = [c["symbol"] for c in payload["candidates"]]
    assert ranked_syms == ["AVGO", "COLD", "REJECT_WARM"]
    by_sym = {c["symbol"]: c for c in payload["candidates"]}
    assert by_sym["AVGO"]["ddTier"] == "PARTIAL"
    assert by_sym["AVGO"]["trackingStatus"] == "HELD"
    assert by_sym["COLD"]["ddTier"] == "COLD"
    assert by_sym["COLD"]["trackingStatus"] == "WATCHLIST"
    assert by_sym["REJECT_WARM"]["screenBucket"] == "REJECT"
    assert out_path.is_file()

    table = screener.format_screener_table(payload)
    assert "FAT_PITCH" in table
    assert "PARTIAL" in table
    assert "NEG_OCF" in table

    # CLI offline no-anki smoke check
    rc = screener.main(
        [
            "--universe",
            str(universe_path),
            "--cache",
            str(cache_path),
            "--out",
            str(out_path),
            "--offline",
            "--no-anki",
            "--json",
        ]
    )
    assert rc == 0


def test_graph_propagation_first_principles_and_holding_overlap(tmp_path: Path) -> None:
    anki_root = tmp_path / "anki_graph"
    notes = [
        {"guid": "av1", "deck": "金融", "flds": "AVGO switch\x1fmerchant silicon", "tags": ""},
        {"guid": "co1", "deck": "金融", "flds": "COHR optics\x1foptical link", "tags": ""},
        {"guid": "h1", "deck": "金融", "flds": "SerDes hub\x1fpam4 copper", "tags": ""},
        {"guid": "h2", "deck": "金融", "flds": "LPO hub\x1fpower efficiency", "tags": ""},
        {"guid": "phys1", "deck": "金融", "flds": "Skin effect\x1fattenuation limit", "tags": ""},
        {"guid": "phys2", "deck": "金融", "flds": "Shannon bound\x1fchannel capacity", "tags": ""},
        {"guid": "cs1", "deck": "金融", "flds": "COST warehouse\x1fscale economies", "tags": ""},
        {"guid": "d1", "deck": "金融", "flds": "Filler A\x1funrelated", "tags": ""},
        {"guid": "d2", "deck": "金融", "flds": "Filler B\x1funrelated", "tags": ""},
    ]
    anki_notes = [{"guid": n["guid"], "id": idx} for idx, n in enumerate(notes, start=1)]
    cards = [
        {"nid": 1, "reps": 5, "lapses": 0, "ivl": 220},
        {"nid": 2, "reps": 1, "lapses": 1, "ivl": 15},  # COHR alone is 1 fragile note
        {"nid": 3, "reps": 5, "lapses": 0, "ivl": 240},
        {"nid": 4, "reps": 5, "lapses": 0, "ivl": 240},
        {"nid": 5, "reps": 6, "lapses": 0, "ivl": 300},  # 2-hop consolidated physics
        {"nid": 6, "reps": 6, "lapses": 0, "ivl": 300},  # 2-hop consolidated physics
        {"nid": 7, "reps": 5, "lapses": 0, "ivl": 240},
    ]
    graph = {
        "nodes": [
            {"id": "av1", "deck": "金融", "pagerank": 0.50},
            {"id": "co1", "deck": "金融", "pagerank": 0.20},
            {"id": "h1", "deck": "金融", "pagerank": 0.85},
            {"id": "h2", "deck": "金融", "pagerank": 0.88},
            {"id": "phys1", "deck": "金融", "pagerank": 0.95},
            {"id": "phys2", "deck": "金融", "pagerank": 0.99},
            {"id": "cs1", "deck": "金融", "pagerank": 0.60},
            {"id": "d1", "deck": "金融", "pagerank": 0.05},
            {"id": "d2", "deck": "金融", "pagerank": 0.06},
        ],
        "links": [
            {"source": "av1", "target": "h1"},
            {"source": "av1", "target": "h2"},
            {"source": "co1", "target": "h1"},
            {"source": "co1", "target": "h2"},
            {"source": "h1", "target": "phys1"},
            {"source": "h2", "target": "phys2"},
        ],
    }
    _write_gz_json(anki_root / "data" / "cloudflare" / "collection" / "notes.json.gz", notes)
    _write_gz_json(anki_root / "data" / "anki" / "notes.json.gz", anki_notes)
    _write_gz_json(anki_root / "data" / "anki" / "cards.json.gz", cards)
    (anki_root / "graph").mkdir(parents=True, exist_ok=True)
    (anki_root / "graph" / "graph_data.json").write_text(json.dumps(graph), encoding="utf-8")

    universe_path = tmp_path / "screener_universe.json"
    universe_path.write_text(
        json.dumps(
            {
                "buckets": {
                    "net": {"label": "Net", "keywords": [], "tickers": ["AVGO", "COHR", "COST"]}
                }
            }
        ),
        encoding="utf-8",
    )
    holdings_path = tmp_path / "holdings.json"
    holdings_path.write_text(json.dumps({"AVGO": {"shares": "10"}}), encoding="utf-8")
    watchlist_path = tmp_path / "watchlist.json"
    watchlist_path.write_text(json.dumps({"tickers": []}), encoding="utf-8")

    good_info = {
        "shortName": "Co",
        "currentPrice": 140.0,
        "fiftyTwoWeekHigh": 200.0,
        "averageVolume": 8_000_000,
        "enterpriseValue": 100_000_000_000,
        "ebitda": 10_000_000_000,
        "totalDebt": 1_000_000_000,
        "totalCash": 5_000_000_000,
        "operatingCashflow": 9_000_000_000,
        "freeCashflow": 8_000_000_000,
        "totalRevenue": 25_000_000_000,
        "operatingMargins": 0.30,
        "returnOnEquity": 0.28,
        "forwardPE": 16.0,
        "enterpriseToEbitda": 10.0,
        "revenueGrowth": 0.22,
    }
    now_iso = "2026-12-08T12:00:00+00:00"
    cache_path = tmp_path / "cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "AVGO": {"fetchedAt": now_iso, "info": good_info},
                "COHR": {"fetchedAt": now_iso, "info": good_info},
                "COST": {"fetchedAt": now_iso, "info": good_info},
            }
        ),
        encoding="utf-8",
    )
    out_path = tmp_path / "out.json"

    payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        out_path=out_path,
        offline=True,
        use_anki=True,
        anki_root=anki_root,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )

    by_sym = {c["symbol"]: c for c in payload["candidates"]}
    # COHR has only 1 fragile direct card, yet graph propagation sees h1/h2 + 2 physics hubs -> graphScore >= floor
    assert by_sym["COHR"]["graphScore"] >= anki_screener_seed.GRAPH_SEED_SCORE_FLOOR
    assert by_sym["COHR"]["firstPrinciplesHits"] == 2
    assert by_sym["COHR"]["ddTier"] == "PARTIAL"
    assert by_sym["COHR"]["overlapTag"] == "CORRELATED:AVGO"
    assert by_sym["COST"]["overlapTag"] == "ORTHOGONAL"

    # Privacy check: never persist internal neighborhood GUID maps
    raw_out = out_path.read_text(encoding="utf-8")
    assert "neighborhood" not in raw_out
    assert "phys1" not in raw_out
    assert "CORRELATED:AVGO" in screener.format_screener_table(payload)


def test_cjk_prose_boundaries_and_deterministic_peer_graph_centroid(
    tmp_path: Path,
) -> None:
    anki_root = tmp_path / "anki_cjk"
    notes = [
        {
            "guid": "tsm1",
            "deck": "金融",
            "flds": "台积电TSM产能瓶颈\x1f先进封装与晶圆良率",
            "tags": "",
        },
        {
            "guid": "nv1",
            "deck": "金融",
            "flds": "为什么分析（NVDA）护城河需要看系统耦合？\x1f算力集群与光互连",
            "tags": "",
        },
        {
            "guid": "acr1",
            "deck": "金融",
            "flds": "量子色动力学(QCD)与奇异值分解（SVD）\x1f快速傅里叶变换(FFT)数学基础",
            "tags": "",
        },
        {
            "guid": "dom1",
            "deck": "金融",
            "flds": "Optical Networking Semiconductors\x1f高速光模块与先进晶圆",
            "tags": "",
        },
        {
            "guid": "dom2",
            "deck": "金融",
            "flds": "Optical Networking Hardware\x1f高速光通信交换",
            "tags": "",
        },
        {
            "guid": "dom3",
            "deck": "金融",
            "flds": "Semiconductors Foundry\x1f先进制程",
            "tags": "",
        },
        {
            "guid": "dom4",
            "deck": "金融",
            "flds": "Semiconductors Packaging\x1f先进封装",
            "tags": "",
        },
        {
            "guid": "dom5",
            "deck": "金融",
            "flds": "Optical Semiconductors Yield\x1f良率提升",
            "tags": "",
        },
        {
            "guid": "dom6",
            "deck": "金融",
            "flds": "Semiconductors Optical Link\x1f光电协同",
            "tags": "",
        },
        {
            "guid": "hub_b1",
            "deck": "金融",
            "flds": "系统互连桥接笔记\x1f连接测试公司与第一性原理",
            "tags": "",
        },
        {
            "guid": "hub_b2",
            "deck": "金融",
            "flds": "先进封装桥接笔记\x1f良率与互连密度",
            "tags": "",
        },
        {
            "guid": "fp_cjk",
            "deck": "金融",
            "flds": "为什么香农极限与热力学能耗下限无法绕过？\x1f第一性原理缩放极限",
            "tags": "",
        },
        {"guid": "c1", "deck": "金融", "flds": "关联一\x1f物理约束", "tags": ""},
        {"guid": "c2", "deck": "金融", "flds": "关联二\x1f热力学约束", "tags": ""},
        {"guid": "c3", "deck": "金融", "flds": "关联三\x1f信号完整性", "tags": ""},
        {"guid": "z1", "deck": "金融", "flds": "Filler A\x1fnoise", "tags": ""},
        {"guid": "z2", "deck": "金融", "flds": "Filler B\x1fnoise", "tags": ""},
        {"guid": "z3", "deck": "金融", "flds": "Filler C\x1fnoise", "tags": ""},
    ]
    anki_notes = [{"guid": n["guid"], "id": idx} for idx, n in enumerate(notes, start=1)]
    # First 12 notes (tsm1, nv1, acr1, dom1..dom6, hub_b1, hub_b2, fp_cjk) are consolidated.
    cards = [{"nid": idx, "reps": 6, "lapses": 0, "ivl": 300} for idx in range(1, 13)]
    # Give fp_cjk low quantized directed PageRank (0.08) but high undirected degree (4 neighbors).
    graph = {
        "nodes": [
            {"id": "tsm1", "deck": "金融", "pagerank": 0.12},
            {"id": "nv1", "deck": "金融", "pagerank": 0.12},
            {"id": "acr1", "deck": "金融", "pagerank": 0.20},
            {"id": "dom1", "deck": "金融", "pagerank": 0.15},
            {"id": "dom2", "deck": "金融", "pagerank": 0.14},
            {"id": "dom3", "deck": "金融", "pagerank": 0.13},
            {"id": "dom4", "deck": "金融", "pagerank": 0.11},
            {"id": "dom5", "deck": "金融", "pagerank": 0.10},
            {"id": "dom6", "deck": "金融", "pagerank": 0.09},
            {"id": "hub_b1", "deck": "金融", "pagerank": 0.25},
            {"id": "hub_b2", "deck": "金融", "pagerank": 0.28},
            {"id": "fp_cjk", "deck": "金融", "pagerank": 0.08},
            {"id": "c1", "deck": "金融", "pagerank": 0.05},
            {"id": "c2", "deck": "金融", "pagerank": 0.05},
            {"id": "c3", "deck": "金融", "pagerank": 0.05},
            {"id": "z1", "deck": "金融", "pagerank": 0.90},
            {"id": "z2", "deck": "金融", "pagerank": 0.91},
            {"id": "z3", "deck": "金融", "pagerank": 0.92},
        ],
        "links": [
            {"source": "tsm1", "target": "hub_b1"},
            {"source": "tsm1", "target": "hub_b2"},
            {"source": "nv1", "target": "hub_b1"},
            {"source": "nv1", "target": "hub_b2"},
            {"source": "hub_b1", "target": "fp_cjk"},
            {"source": "fp_cjk", "target": "c1"},
            {"source": "fp_cjk", "target": "c2"},
            {"source": "fp_cjk", "target": "c3"},
        ],
    }
    _write_gz_json(anki_root / "data" / "cloudflare" / "collection" / "notes.json.gz", notes)
    _write_gz_json(anki_root / "data" / "anki" / "notes.json.gz", anki_notes)
    _write_gz_json(anki_root / "data" / "anki" / "cards.json.gz", cards)
    (anki_root / "graph").mkdir(parents=True, exist_ok=True)
    (anki_root / "graph" / "graph_data.json").write_text(json.dumps(graph), encoding="utf-8")

    ctx = anki_screener_seed.load_or_build_anki_context(
        anki_root=anki_root,
        cache_path=tmp_path / "cjk_cache.json.gz",
        config_path=None,
        sec_cache_path=tmp_path / "missing_sec.json",
        seeds_out_path=tmp_path / "cjk_seeds.json",
        extra_tickers={"TSM", "NVDA"},
        write_seeds=True,
    )
    seeds = ctx["seeds"]
    assert "TSM" in seeds
    assert "NVDA" in seeds
    assert "QCD" not in seeds
    assert "SVD" not in seeds
    assert "FFT" not in seeds

    corpus = ctx["corpus"]
    centrality = anki_screener_seed._centrality_percentiles(corpus["pagerank"], corpus["adjacency"])
    peer_direct = {
        sym: anki_screener_seed.find_direct_ticker_guids(sym, corpus, {})[0]
        for sym in ("TSM", "NVDA")
    }
    centroid = anki_screener_seed.build_peer_graph_centroid(peer_direct, corpus, centrality)
    assert centroid == {"hub_b1", "hub_b2"}

    # 1. Cold peer in bucket uses deterministic peer centroid without hardcoded keywords.
    cold_peer = anki_screener_seed.score_ticker_competence(
        "NEWCO", corpus, {}, peer_centroid_guids=centroid
    )
    assert cold_peer["domainHubHits"] == 2
    assert cold_peer["firstPrinciplesHits"] == 1
    assert "fp_cjk" in cold_peer["neighborhood"]
    assert cold_peer["graphScore"] >= anki_screener_seed.GRAPH_SEED_SCORE_FLOOR
    assert cold_peer["ddTier"] == "PARTIAL"

    # 2. Direct-first rule: ticker with direct notes ignores peer_centroid_guids
    #    and counts the 2-hop low-PR high-degree CJK prose card in firstPrinciplesHits.
    direct_peer = anki_screener_seed.score_ticker_competence(
        "TSM", corpus, {}, peer_centroid_guids={"dom1", "dom2", "dom3"}
    )
    assert direct_peer["domainHubHits"] == 0
    assert direct_peer["totalNotes"] == 1
    assert direct_peer["firstPrinciplesHits"] == 1

    # 3. Cold ticker with no peer centroid falls back to bounded BM25 on yfinance industry terms.
    bm25_cold = anki_screener_seed.score_ticker_competence(
        "ADHOC", corpus, {}, industry_terms=["Optical Networking", "Semiconductors"]
    )
    assert 1 <= bm25_cold["domainHubHits"] <= anki_screener_seed.DOMAIN_FALLBACK_TOP_K
    assert bm25_cold["ddTier"] == "PARTIAL"


def test_degree_dampened_bounded_expansion_and_cosine_overlap_invariance() -> None:
    docs: list[dict[str, Any]] = [
        *[
            {"guid": f"anet{i}", "label": f"ANET note {i}", "tags": [], "text": "ANET switch"}
            for i in range(12)
        ],
        {"guid": "avgo0", "label": "AVGO note", "tags": [], "text": "AVGO silicon"},
        {"guid": "pdd0", "label": "PDD note 0", "tags": [], "text": "PDD retail"},
        {"guid": "pdd1", "label": "PDD note 1", "tags": [], "text": "PDD marketplace"},
        {"guid": "spec_hub", "label": "Ethernet SerDes", "tags": [], "text": "optical pam4"},
        {"guid": "super_hub", "label": "General Macro", "tags": [], "text": "broad macro hub"},
        *[
            {"guid": f"noise{i}", "label": f"Noise {i}", "tags": [], "text": f"unrelated {i}"}
            for i in range(60)
        ],
    ]
    links: list[dict[str, str]] = [
        {"source": "anet0", "target": "spec_hub"},
        {"source": "avgo0", "target": "spec_hub"},
        {"source": "avgo0", "target": "super_hub"},
        {"source": "pdd0", "target": "super_hub"},
        {"source": "pdd1", "target": "super_hub"},
        *[{"source": "super_hub", "target": f"noise{i}"} for i in range(60)],
    ]
    note_ids = {d["guid"]: idx for idx, d in enumerate(docs, start=1)}
    corpus: dict[str, Any] = {
        "docs": docs,
        "pagerank": {d["guid"]: 0.5 for d in docs},
        "adjacency": {},
        "noteIds": note_ids,
        "stats": {d["guid"]: [5, 0, 240] for d in docs},
    }
    adj: dict[str, list[str]] = {d["guid"]: [] for d in docs}
    for link in links:
        s, t = link["source"], link["target"]
        adj[s].append(t)
        adj[t].append(s)
    corpus["adjacency"] = adj
    corpus["pagerank"]["spec_hub"] = 0.85
    corpus["pagerank"]["super_hub"] = 0.99

    avgo = anki_screener_seed.score_ticker_competence("AVGO", corpus, {})
    anet = anki_screener_seed.score_ticker_competence("ANET", corpus, {})
    pdd = anki_screener_seed.score_ticker_competence("PDD", corpus, {})

    max_nodes = 1 + anki_screener_seed.HOP1_MAX_NODES + anki_screener_seed.HOP2_MAX_NODES
    assert len(avgo["neighborhood"]) <= max_nodes
    assert avgo["neighborhood"].get("spec_hub", 0.0) > avgo["neighborhood"].get("super_hub", 0.0)

    overlap_tag, score, sym = anki_screener_seed.compute_holding_overlap(
        avgo["neighborhood"],
        {"ANET": anet["neighborhood"], "PDD": pdd["neighborhood"]},
    )
    assert overlap_tag == "CORRELATED:ANET"
    assert sym == "ANET"
    assert score >= anki_screener_seed.OVERLAP_CORRELATED_THRESHOLD


def test_anki_diagnostic_privacy_and_fail_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    anki_root = _synthetic_anki_root(tmp_path)
    config_path = tmp_path / "anki_prior_config.json"
    config_path.write_text(json.dumps({"aliases": {"COST": ["开市客"]}}), encoding="utf-8")
    universe_path = tmp_path / "screener_universe.json"
    universe_path.write_text(
        json.dumps({"buckets": {"net": {"label": "Net", "tickers": ["AVGO", "MRVL", "COST"]}}}),
        encoding="utf-8",
    )
    holdings_path = tmp_path / "holdings.json"
    holdings_path.write_text(json.dumps({"AVGO": {"shares": "10"}}), encoding="utf-8")

    diag = anki_screener_seed.run_anki_diagnostic(
        anki_root=anki_root,
        cache_path=tmp_path / "diag_cache.json.gz",
        config_path=config_path,
        universe_path=universe_path,
        holdings_path=holdings_path,
    )
    assert diag["available"] is True
    assert diag["corpusHealth"]["totalDocs"] == 4
    assert diag["holdings"][0]["symbol"] == "AVGO"
    assert diag["buckets"][0]["bucket"] == "net"

    rendered = anki_screener_seed.format_anki_diagnostic(diag)
    dumped = json.dumps(diag, ensure_ascii=False)
    for sensitive in ("Tomahawk", "Jericho", "开市客", "PAM4", "g1", "semiconductor"):
        assert sensitive not in dumped
        assert sensitive not in rendered

    missing = anki_screener_seed.run_anki_diagnostic(anki_root=tmp_path / "missing_anki")
    assert missing["available"] is False
    assert "SKIPPED" in anki_screener_seed.format_anki_diagnostic(missing)

    monkeypatch.setenv("ANKI_REPO_ROOT", str(anki_root))
    monkeypatch.setattr(
        anki_screener_seed, "DEFAULT_CACHE_PATH", tmp_path / "cli_diag_cache.json.gz"
    )
    monkeypatch.setattr(anki_screener_seed, "DEFAULT_CONFIG_PATH", config_path)
    rc = anki_screener_seed.main(
        [
            "--diagnose",
            "--json",
            "--universe",
            str(universe_path),
            "--holdings",
            str(holdings_path),
        ]
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["available"] is True


def test_sec_tickers_cache_refresh_and_fail_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sec_path = tmp_path / "sec_tickers.json"
    monkeypatch.delenv(anki_screener_seed.SEC_USER_AGENT_ENV, raising=False)
    assert anki_screener_seed.refresh_sec_tickers_cache(sec_path) is False
    assert not sec_path.exists()

    calls: list[str] = []

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"0": {"ticker": "MKTCO", "title": "Market Co"}}

    def _fake_get(url: str, *, headers: dict[str, str], timeout: int) -> _FakeResp:
        calls.append(f"{url}|{headers.get('User-Agent')}|{timeout}")
        return _FakeResp()

    monkeypatch.setenv(anki_screener_seed.SEC_USER_AGENT_ENV, "FundResearch test@example.com")
    monkeypatch.setattr(anki_screener_seed.requests, "get", _fake_get)
    assert anki_screener_seed.refresh_sec_tickers_cache(sec_path) is True
    assert sec_path.is_file()
    assert len(calls) == 1
    assert "MKTCO" in anki_screener_seed.load_known_tickers(sec_path)

    # Fresh cache reuses local file without another HTTP request.
    assert anki_screener_seed.refresh_sec_tickers_cache(sec_path) is True
    assert len(calls) == 1


def test_market_screen_offline_cache_and_industry_centroid(tmp_path: Path) -> None:
    anki_root = tmp_path / "anki_mkt"
    notes = [
        {"guid": "t1", "deck": "金融", "flds": "TSM foundry\x1fleading node", "tags": ""},
        {"guid": "n1", "deck": "金融", "flds": "NVDA GPU\x1fcompute fabric", "tags": ""},
        {
            "guid": "ind1",
            "deck": "金融",
            "flds": "EUV lithography\x1fsemiconductor hub",
            "tags": "",
        },
        {
            "guid": "ind2",
            "deck": "金融",
            "flds": "CoWoS packaging\x1fadvanced packaging hub",
            "tags": "",
        },
    ]
    anki_notes = [{"guid": n["guid"], "id": idx} for idx, n in enumerate(notes, start=1)]
    cards = [{"nid": idx, "reps": 5, "lapses": 0, "ivl": 240} for idx in range(1, 5)]
    graph = {
        "nodes": [
            {"id": "t1", "deck": "金融", "pagerank": 0.4},
            {"id": "n1", "deck": "金融", "pagerank": 0.4},
            {"id": "ind1", "deck": "金融", "pagerank": 0.85},
            {"id": "ind2", "deck": "金融", "pagerank": 0.90},
        ],
        "links": [
            {"source": "t1", "target": "ind1"},
            {"source": "t1", "target": "ind2"},
            {"source": "n1", "target": "ind1"},
            {"source": "n1", "target": "ind2"},
        ],
    }
    _write_gz_json(anki_root / "data" / "cloudflare" / "collection" / "notes.json.gz", notes)
    _write_gz_json(anki_root / "data" / "anki" / "notes.json.gz", anki_notes)
    _write_gz_json(anki_root / "data" / "anki" / "cards.json.gz", cards)
    (anki_root / "graph").mkdir(parents=True, exist_ok=True)
    (anki_root / "graph" / "graph_data.json").write_text(json.dumps(graph), encoding="utf-8")

    universe_path = tmp_path / "universe.json"
    universe_path.write_text(
        json.dumps({"buckets": {"semi": {"label": "Semi", "tickers": ["TSM", "NVDA"]}}}),
        encoding="utf-8",
    )
    holdings_path = tmp_path / "holdings.json"
    holdings_path.write_text(json.dumps({}), encoding="utf-8")
    watchlist_path = tmp_path / "watchlist.json"
    watchlist_path.write_text(json.dumps({"tickers": []}), encoding="utf-8")

    semi_info = {
        "shortName": "Widget Co",
        "industry": "Semiconductors",
        "sector": "Technology",
        "currentPrice": 120.0,
        "fiftyTwoWeekHigh": 180.0,
        "averageVolume": 8_000_000,
        "enterpriseValue": 100_000_000_000,
        "ebitda": 10_000_000_000,
        "totalDebt": 1_000_000_000,
        "totalCash": 5_000_000_000,
        "operatingCashflow": 9_000_000_000,
        "freeCashflow": 8_000_000_000,
        "totalRevenue": 25_000_000_000,
        "operatingMargins": 0.30,
        "returnOnEquity": 0.28,
        "forwardPE": 16.0,
        "enterpriseToEbitda": 10.0,
        "revenueGrowth": 0.22,
    }
    now_iso = "2026-12-08T12:00:00+00:00"
    cache_path = tmp_path / "screener_cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "TSM": {"fetchedAt": now_iso, "info": semi_info},
                "NVDA": {"fetchedAt": now_iso, "info": semi_info},
                "MKTCO": {
                    "fetchedAt": now_iso,
                    "info": {**semi_info, "shortName": "Alpine Zenith"},
                },
            }
        ),
        encoding="utf-8",
    )
    market_cache_path = tmp_path / "screener_market_cache.json"
    market_cache_path.write_text(
        json.dumps({"fetchedAt": now_iso, "tickers": ["MKTCO", "TSM"]}),
        encoding="utf-8",
    )

    payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        market_cache_path=market_cache_path,
        out_path=tmp_path / "out.json",
        include_market=True,
        offline=True,
        use_anki=True,
        anki_root=anki_root,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )
    by_sym = {c["symbol"]: c for c in payload["candidates"]}
    assert by_sym["MKTCO"]["source"] == "market"
    assert by_sym["MKTCO"]["themeBucket"] == "market_screen"
    assert by_sym["MKTCO"]["domainHubHits"] == 2
    assert by_sym["MKTCO"]["ddTier"] == "PARTIAL"
    assert by_sym["TSM"]["source"] == "cur+mkt"


def test_shortname_boilerplate_fx_mismatch_and_otc_filter(tmp_path: Path) -> None:
    docs = [
        {"guid": "g_new", "label": "New product cycle", "tags": [], "text": "new pricing model"},
        {
            "guid": "g_semi",
            "label": "Semiconductor manufacturing",
            "tags": [],
            "text": "foundry tech",
        },
        {"guid": "g_coh", "label": "Coherent optics", "tags": [], "text": "coherent detection"},
        {"guid": "g_cost", "label": "Costco flywheel", "tags": [], "text": "Costco membership"},
    ]
    corpus = {
        "docs": docs,
        "pagerank": {d["guid"]: 0.5 for d in docs},
        "adjacency": {},
        "stats": {d["guid"]: [5, 0, 240] for d in docs},
    }

    assert (
        anki_screener_seed.find_direct_ticker_guids(
            "BRK-B", corpus, {}, company_name="Berkshire Hathaway Inc. New"
        )[1]
        == 0
    )
    assert (
        anki_screener_seed.find_direct_ticker_guids(
            "TSM", corpus, {}, company_name="Taiwan Semiconductor Manufactur"
        )[1]
        == 0
    )
    assert (
        anki_screener_seed.find_direct_ticker_guids(
            "COHR", corpus, {}, company_name="Coherent Corp."
        )[1]
        == 0
    )
    assert (
        anki_screener_seed.find_direct_ticker_guids(
            "COST", corpus, {}, company_name="Costco Wholesale Corporation"
        )[1]
        == 1
    )

    fx_metrics = screener.extract_metrics(
        "JD",
        {
            "shortName": "JD.com",
            "currency": "USD",
            "financialCurrency": "CNY",
            "currentPrice": 70.0,
            "fiftyTwoWeekHigh": 100.0,
            "enterpriseValue": 6_000_000_000,
            "freeCashflow": 7_100_000_000,
            "enterpriseToEbitda": 2.0,
            "forwardPE": 15.0,
        },
    )
    assert fx_metrics["fxMismatch"] is True
    assert fx_metrics["fcfYield"] is None
    assert fx_metrics["enterpriseToEbitda"] is None
    assert screener.score_valuation(fx_metrics) == 70.0

    mkt_cache = tmp_path / "mkt.json"
    now = datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc)
    mkt_cache.write_text(
        json.dumps(
            {
                "fetchedAt": now.isoformat(),
                "tickers": ["NVO", "NONOF", "TCEHY", "TCTZF", "SAP", "SAPGF"],
            }
        ),
        encoding="utf-8",
    )
    filtered, errs = screener.fetch_market_screen_tickers(mkt_cache, offline=True, now_utc=now)
    assert errs == []
    assert filtered == ["NVO", "TCEHY", "SAP"]


def test_public_screener_payload_strips_private_anki_fields(tmp_path: Path) -> None:
    anki_root = _synthetic_anki_root(tmp_path)
    universe_path = tmp_path / "universe.json"
    universe_path.write_text(
        json.dumps({"buckets": {"net": {"label": "Net", "tickers": ["AVGO", "COST"]}}}),
        encoding="utf-8",
    )
    holdings_path = tmp_path / "holdings.json"
    holdings_path.write_text(json.dumps({}), encoding="utf-8")
    watchlist_path = tmp_path / "watchlist.json"
    watchlist_path.write_text(json.dumps({"tickers": []}), encoding="utf-8")

    good_info = {
        "shortName": "Solid Co",
        "currentPrice": 140.0,
        "fiftyTwoWeekHigh": 200.0,
        "averageVolume": 8_000_000,
        "enterpriseValue": 100_000_000_000,
        "ebitda": 10_000_000_000,
        "totalDebt": 1_000_000_000,
        "totalCash": 5_000_000_000,
        "operatingCashflow": 9_000_000_000,
        "freeCashflow": 8_000_000_000,
        "totalRevenue": 25_000_000_000,
        "operatingMargins": 0.30,
        "returnOnEquity": 0.28,
        "forwardPE": 16.0,
        "enterpriseToEbitda": 10.0,
        "revenueGrowth": 0.22,
    }
    now_iso = "2026-12-08T12:00:00+00:00"
    cache_path = tmp_path / "cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "AVGO": {"fetchedAt": now_iso, "info": good_info},
                "COST": {"fetchedAt": now_iso, "info": good_info},
                "ANKI_ONLY": {"fetchedAt": now_iso, "info": good_info},
            }
        ),
        encoding="utf-8",
    )
    out_path = tmp_path / "private_out.json"
    public_out_path = tmp_path / "screener_public.json"

    raw_payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        out_path=out_path,
        public_out_path=public_out_path,
        offline=True,
        use_anki=True,
        anki_root=anki_root,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )
    # Force an anki-only candidate check cleanly via build_public_screener_payload.
    synthetic_with_anki = {
        **raw_payload,
        "candidates": [
            *raw_payload["candidates"],
            {
                **raw_payload["candidates"][0],
                "symbol": "PRIV_ONLY",
                "source": "anki",
            },
        ],
    }
    pub_checked = screener.build_public_screener_payload(synthetic_with_anki)
    pub_syms = {c["symbol"] for c in pub_checked["candidates"]}
    assert "PRIV_ONLY" not in pub_syms
    assert "AVGO" in pub_syms

    pub_text = public_out_path.read_text(encoding="utf-8")
    for forbidden in (
        "ankiAvailable",
        "ankiNotes",
        "ankiConsolidated",
        "domainHubHits",
        "firstPrinciplesHits",
        "overlapTag",
        "maxHoldingOverlap",
        '"source": "both"',
    ):
        assert forbidden not in pub_text
    pub_data = json.loads(pub_text)
    assert pub_data["schemaVersion"] == "1.0.0"
    assert all("graphScore" in c and "ddTier" in c for c in pub_data["candidates"])


def test_competence_snapshot_export_and_no_anki_fallback(tmp_path: Path) -> None:
    anki_root = _synthetic_anki_root(tmp_path)
    universe_path = tmp_path / "universe.json"
    universe_path.write_text(
        json.dumps(
            {
                "buckets": {
                    "net": {"label": "Net", "tickers": ["AVGO", "COST"]},
                }
            }
        ),
        encoding="utf-8",
    )
    holdings_path = tmp_path / "holdings.json"
    holdings_path.write_text(json.dumps({}), encoding="utf-8")
    watchlist_path = tmp_path / "watchlist.json"
    watchlist_path.write_text(json.dumps({"tickers": []}), encoding="utf-8")

    good_info = {
        "shortName": "Broadcom Inc.",
        "sector": "Technology",
        "industry": "Semiconductors",
        "currentPrice": 120.0,
        "marketCap": 3_000_000_000_000,
        "enterpriseValue": 3_000_000_000_000,
        "trailingEps": 3.0,
        "forwardPE": 25.0,
        "enterpriseToEbitda": 20.0,
        "freeCashflow": 60_000_000_000,
        "operatingCashflow": 70_000_000_000,
        "returnOnEquity": 0.85,
        "operatingMargins": 0.62,
        "revenueGrowth": 0.55,
        "fiftyTwoWeekHigh": 150.0,
    }
    now_iso = "2026-12-08T12:00:00+00:00"
    cache_path = tmp_path / "cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "AVGO": {"fetchedAt": now_iso, "info": good_info},
                "COST": {"fetchedAt": now_iso, "info": {**good_info, "shortName": "Costco"}},
            }
        ),
        encoding="utf-8",
    )
    comp_path = tmp_path / "anki_competence.json"
    screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        out_path=None,
        competence_out_path=comp_path,
        offline=True,
        use_anki=True,
        anki_root=anki_root,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )
    comp_data = json.loads(comp_path.read_text(encoding="utf-8"))
    assert comp_data["scores"]["AVGO"]["graphScore"] > 0.0
    assert comp_data["scores"]["AVGO"]["ddTier"] in {"WARM", "PARTIAL", "COLD"}

    # Corrupt/missing competence file fails open cleanly
    assert screener._load_competence_snapshot(tmp_path / "missing.json") == {}
    bad_path = tmp_path / "bad.json"
    bad_path.write_text("{not-json", encoding="utf-8")
    assert screener._load_competence_snapshot(bad_path) == {}

    # --no-anki run loads graphScore/ddTier from competence_in_path into public output
    pub_path = tmp_path / "screener_public.json"
    res = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        out_path=None,
        public_out_path=pub_path,
        competence_in_path=comp_path,
        offline=True,
        use_anki=False,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )
    avgo_row = next(c for c in res["candidates"] if c["symbol"] == "AVGO")
    assert avgo_row["graphScore"] == comp_data["scores"]["AVGO"]["graphScore"]
    assert avgo_row["ddTier"] == comp_data["scores"]["AVGO"]["ddTier"]
    pub_rows = json.loads(pub_path.read_text(encoding="utf-8"))["candidates"]
    pub_avgo = next(c for c in pub_rows if c["symbol"] == "AVGO")
    assert pub_avgo["graphScore"] == comp_data["scores"]["AVGO"]["graphScore"]
    assert pub_avgo["ddTier"] == comp_data["scores"]["AVGO"]["ddTier"]


def test_committed_screener_public_privacy_and_hygiene() -> None:
    pub_path = Path("data/analysis/screener_public.json")
    assert pub_path.is_file()
    raw = pub_path.read_text(encoding="utf-8")
    for forbidden in (
        "ankiAvailable",
        "ankiNotes",
        "ankiConsolidated",
        "domainHubHits",
        "firstPrinciplesHits",
        "overlapTag",
        "maxHoldingOverlap",
    ):
        assert forbidden not in raw

    payload = json.loads(raw)
    assert payload.get("schemaVersion") == "1.0.0"
    candidates = payload.get("candidates")
    assert isinstance(candidates, list) and len(candidates) > 0
    for item in candidates:
        assert item["source"] not in ("anki", "both")
        assert not screener._is_otc_foreign_ordinary(str(item["symbol"]))
        fcf_y = (item.get("metrics") or {}).get("fcfYield")
        assert fcf_y is None or abs(float(fcf_y)) <= 0.50


def test_ascii_alias_word_boundaries_and_two_letter_ticker_gating() -> None:
    config = {
        "aliases": {
            "AEHR": ["SiC", "wafer-level"],
            "VT": ["ERP", "全球股票"],
        }
    }
    aliases = anki_screener_seed._compile_alias_patterns(config)
    known = {"AEHR", "VT", "PG", "HD", "AVGO"}
    priority = {"VT"}

    noisy_doc = {"text": "Basic physics enterprise super HD PG PostgreSQL sic erp", "tags": []}
    matched_noisy = anki_screener_seed._doc_matched_tickers(
        noisy_doc, known, aliases, priority_tickers=priority
    )
    assert matched_noisy == set()

    clean_doc = {"text": "碳化硅SiC wafer-level burn-in and 全球股票 $PG AVGO", "tags": []}
    matched_clean = anki_screener_seed._doc_matched_tickers(
        clean_doc, known, aliases, priority_tickers=priority
    )
    assert matched_clean == {"AEHR", "VT", "PG", "AVGO"}

    # Bare 2-letter priority ticker (VT) is still allowed without $.
    vt_doc = {"text": "Long VT index core", "tags": []}
    assert anki_screener_seed._doc_matched_tickers(
        vt_doc, known, aliases, priority_tickers=priority
    ) == {"VT"}


def test_direct_note_bonus_for_isolated_consolidated_card() -> None:
    pagerank: dict[str, float] = {"g1": 0.9}
    adjacency: dict[str, list[str]] = {"g1": []}
    corpus: dict[str, Any] = {
        "pagerank": pagerank,
        "adjacency": adjacency,
        "stats": {"g1": [5, 0, 60]},
    }
    centrality = anki_screener_seed._centrality_percentiles(pagerank, adjacency)
    _nb, graph_score, _fp = anki_screener_seed.compute_node_neighborhood(
        {"g1"}, corpus, centrality, seed_hop=0
    )
    assert graph_score > 0.0


def test_company_name_phrase_matching_and_centroid_cap() -> None:
    ascii_re, _ = anki_screener_seed._company_name_matchers("Lam Research Corporation")
    assert ascii_re is not None
    assert ascii_re.search("lam research etcher")
    assert not ascii_re.search("operations research paper")

    shell_re, _ = anki_screener_seed._company_name_matchers("Shell plc")
    assert shell_re is None

    # 0-direct-note spillover (seed_hop=1) is capped at the 0-40 domain/neighborhood ceiling.
    pagerank: dict[str, float] = {f"h{i}": 0.99 for i in range(10)}
    adjacency: dict[str, list[str]] = {f"h{i}": [] for i in range(10)}
    corpus: dict[str, Any] = {
        "pagerank": pagerank,
        "adjacency": adjacency,
        "stats": {f"h{i}": [10, 0, 90] for i in range(10)},
    }
    centrality = anki_screener_seed._centrality_percentiles(pagerank, adjacency)
    _nb, centroid_score, _fp = anki_screener_seed.compute_node_neighborhood(
        set(pagerank), corpus, centrality, seed_hop=1
    )
    assert 0.0 < centroid_score <= 40.0


def test_market_acronym_context_gate_and_guid_overrides() -> None:
    docs = [
        {"guid": "g_tech_nvs", "text": "NVS non-volatile storage margin PE", "tags": []},
        {"guid": "g_fin_nvs", "text": "NVS healthcare drug pipeline and PE valuation", "tags": []},
        {"guid": "g_tech_pg", "text": "PG port group and PostgreSQL index", "tags": []},
        {"guid": "g_fin_pg", "text": "$PG consumer moat and dividend", "tags": []},
        {"guid": "g_verified", "text": "Novartis pipeline note without ticker", "tags": []},
    ]
    corpus: dict[str, Any] = {
        "docs": docs,
        "pagerank": {d["guid"]: 0.5 for d in docs},
        "adjacency": {},
        "stats": {d["guid"]: [5, 0, 90] for d in docs},
    }

    nvs_guids, _, _, _ = anki_screener_seed.find_direct_ticker_guids(
        "NVS",
        corpus,
        {},
        company_name="Novartis AG",
        is_tracked_or_curated=False,
        context_terms=["Drug Manufacturers", "Healthcare"],
    )
    assert nvs_guids == {"g_fin_nvs", "g_verified"}

    pg_guids, _, _, _ = anki_screener_seed.find_direct_ticker_guids(
        "PG",
        corpus,
        {},
        company_name="The Procter & Gamble Company",
        is_tracked_or_curated=False,
        context_terms=["Household Products"],
    )
    assert pg_guids == {"g_fin_pg"}

    # excluded_guids & verified_guids overrides in local_config
    override_cfg = {
        "excluded_guids": {"NVS": ["g_fin_nvs"]},
        "verified_guids": {"PG": ["g_verified"]},
    }
    nvs_ovr, _, _, _ = anki_screener_seed.find_direct_ticker_guids(
        "NVS",
        corpus,
        override_cfg,
        company_name="Novartis AG",
        is_tracked_or_curated=False,
        context_terms=["Healthcare"],
    )
    assert nvs_ovr == {"g_verified"}

    pg_ovr, _, _, _ = anki_screener_seed.find_direct_ticker_guids(
        "PG",
        corpus,
        override_cfg,
        company_name="The Procter & Gamble Company",
        is_tracked_or_curated=False,
    )
    assert pg_ovr == {"g_fin_pg", "g_verified"}


def test_share_class_canonical_map_gives_googl_goog_parity() -> None:
    docs = [
        {"guid": "g1", "text": "Google Search moat and Waymo", "tags": []},
        {"guid": "g2", "text": "GOOG TPU efficiency", "tags": []},
    ]
    corpus: dict[str, Any] = {
        "docs": docs,
        "pagerank": {"g1": 0.9, "g2": 0.8},
        "adjacency": {},
        "stats": {"g1": [5, 0, 90], "g2": [5, 0, 90]},
    }
    cfg = {"aliases": {"GOOG": ["Google", "Waymo"]}}
    goog = anki_screener_seed.score_ticker_competence(
        "GOOG", corpus, cfg, company_name="Alphabet Inc.", is_tracked_or_curated=False
    )
    googl = anki_screener_seed.score_ticker_competence(
        "GOOGL", corpus, cfg, company_name="Alphabet Inc.", is_tracked_or_curated=False
    )
    assert googl["totalNotes"] == goog["totalNotes"] == 2
    assert googl["graphScore"] == goog["graphScore"]


def test_dd_tier_is_monotonic_with_graph_score() -> None:
    # Pure graphScore thresholds: WARM >= 35.0, PARTIAL >= 8.0, COLD < 8.0
    assert anki_screener_seed._assign_dd_tier(anki_screener_seed.WARM_GRAPH_SCORE_FLOOR) == "WARM"
    assert anki_screener_seed._assign_dd_tier(34.9) == "PARTIAL"
    assert (
        anki_screener_seed._assign_dd_tier(anki_screener_seed.GRAPH_SEED_SCORE_FLOOR) == "PARTIAL"
    )
    assert anki_screener_seed._assign_dd_tier(7.9) == "COLD"


def test_single_word_company_name_guard_avoids_common_word_false_positives() -> None:
    docs = [
        {"guid": "g1", "text": "progressive overload in strength training", "tags": []},
        {"guid": "g2", "text": "Progressive discipline policy", "tags": []},
        {"guid": "g3", "text": "Progressive combined ratio and auto insurance moat", "tags": []},
        {"guid": "g4", "text": "Costco membership flywheel", "tags": []},
    ]
    corpus: dict[str, Any] = {
        "docs": docs,
        "pagerank": {d["guid"]: 0.5 for d in docs},
        "adjacency": {},
        "stats": {d["guid"]: [5, 0, 240] for d in docs},
    }
    pgr_guids, pgr_tot, _, _ = anki_screener_seed.find_direct_ticker_guids(
        "PGR", corpus, {}, company_name="The Progressive Corporation"
    )
    assert pgr_guids == {"g3"}
    assert pgr_tot == 1

    cost_guids, cost_tot, _, _ = anki_screener_seed.find_direct_ticker_guids(
        "COST", corpus, {}, company_name="Costco Wholesale Corporation"
    )
    assert cost_guids == {"g4"}
    assert cost_tot == 1


def test_extract_summary_tech_terms_and_bm25_blending() -> None:
    info = {
        "longBusinessSummary": (
            "Founded in 1985 in the USA, the company develops 5G, ADAS, and "
            "system-on-a-chip platforms with OFDMA-based modems."
        )
    }
    tech_terms = screener._extract_summary_tech_terms(info)
    assert set(tech_terms) == {"5G", "ADAS", "OFDMA-based", "system-on-a-chip"}

    docs = [
        {"guid": "g1", "text": "5G modem and ADAS RF front-end architecture", "tags": []},
        {"guid": "g2", "text": "Railroad freight pricing power", "tags": []},
    ]
    corpus: dict[str, Any] = {
        "docs": docs,
        "pagerank": {"g1": 0.9, "g2": 0.5},
        "adjacency": {},
        "stats": {"g1": [5, 0, 240], "g2": [5, 0, 240]},
    }
    res = anki_screener_seed.score_ticker_competence(
        "QCOM",
        corpus,
        {},
        industry_terms=["Semiconductors"],
        summary_terms=tech_terms,
        company_name="QUALCOMM Incorporated",
    )
    assert "g1" in res["neighborhood"]
    assert "g2" not in res["neighborhood"]
    assert res["graphScore"] > 0.0


def test_direct_mass_applies_stub_floor_and_mention_dampening() -> None:
    substantive_text = (
        "AVGO custom ASIC Tomahawk Ethernet SerDes PAM4 optical switch "
        "networking silicon backlog gross margin recurring software "
        "VMware VCF hyperscaler capex semiconductor foundry yield"
    )
    stub_text = "AVGO chip"
    multi_ticker_text = f"{substantive_text} NVDA AMD MRVL"
    stats = {"sub": [5, 0, 240], "stub": [5, 0, 240], "multi": [5, 0, 240]}
    corpus_sub = {
        "docs": [{"guid": "sub", "text": substantive_text, "tags": []}],
        "pagerank": {"sub": 0.5},
        "adjacency": {},
        "stats": {"sub": stats["sub"]},
    }
    corpus_stub = {
        "docs": [{"guid": "stub", "text": stub_text, "tags": []}],
        "pagerank": {"stub": 0.5},
        "adjacency": {},
        "stats": {"stub": stats["stub"]},
    }
    corpus_multi = {
        "docs": [{"guid": "multi", "text": multi_ticker_text, "tags": []}],
        "pagerank": {"multi": 0.5},
        "adjacency": {},
        "stats": {"multi": stats["multi"]},
    }
    known = {"AVGO", "NVDA", "AMD", "MRVL"}

    sub_res = anki_screener_seed.score_ticker_competence(
        "AVGO", corpus_sub, {}, known_tickers=known
    )
    stub_res = anki_screener_seed.score_ticker_competence(
        "AVGO", corpus_stub, {}, known_tickers=known
    )
    multi_res = anki_screener_seed.score_ticker_competence(
        "AVGO", corpus_multi, {}, known_tickers=known
    )

    assert 0.0 < stub_res["graphScore"] < sub_res["graphScore"]
    assert 0.0 < multi_res["graphScore"] < sub_res["graphScore"]
    # Canonical share-class pair (GOOG/GOOGL) counts as one company, not two
    share_class_corpus = {
        "docs": [{"guid": "g1", "text": f"{substantive_text} GOOG GOOGL", "tags": []}],
        "pagerank": {"g1": 0.5},
        "adjacency": {},
        "stats": {"g1": [5, 0, 240]},
    }
    idx = anki_screener_seed.build_corpus_search_index(
        share_class_corpus, {}, known_tickers={"AVGO", "GOOG", "GOOGL"}
    )
    assert idx["mentionCounts"]["g1"] == 2
    assert anki_screener_seed.STUB_FLOOR <= anki_screener_seed._note_stub_weight("") <= 1.0
    assert anki_screener_seed._note_stub_weight(substantive_text) == 1.0


def test_corpus_search_index_matches_unindexed_scoring() -> None:
    docs = [
        {"guid": "g1", "text": "Broadcom AVGO custom ASIC Tomahawk 5G", "tags": ["semi"]},
        {"guid": "g2", "text": "Progressive combined ratio insurance moat", "tags": []},
        {"guid": "g3", "text": "progressive overload in strength training", "tags": []},
        {"guid": "g4", "text": "开市客 Costco membership flywheel", "tags": ["retail"]},
        {"guid": "g5", "text": "carbon silicon SiC wafer-level burn-in", "tags": []},
        {"guid": "g6", "text": "basic sic erp acronym noise", "tags": []},
    ]
    corpus: dict[str, Any] = {
        "docs": docs,
        "pagerank": {d["guid"]: 0.2 + 0.1 * i for i, d in enumerate(docs)},
        "adjacency": {"g1": ["g5"], "g5": ["g1"]},
        "stats": {d["guid"]: [5, 0, 240] for d in docs},
    }
    local_config = {
        "aliases": {
            "AVGO": ["Broadcom", "博通"],
            "AEHR": ["SiC", "wafer-level"],
            "COST": ["开市客"],
        }
    }
    index = anki_screener_seed.build_corpus_search_index(corpus, local_config)
    cases = [
        ("AVGO", "Broadcom Inc.", ["Semiconductors"], ["ASIC"], ["5G"], True),
        ("PGR", "The Progressive Corporation", ["Insurance"], [], [], False),
        ("AEHR", "Aehr Test Systems", ["Semiconductors"], [], ["wafer-level"], True),
        ("COST", "Costco Wholesale Corporation", ["Retail"], [], [], True),
    ]
    for sym, name, ind, kws, sum_terms, tracked in cases:
        expected = anki_screener_seed.score_ticker_competence(
            sym,
            corpus,
            local_config,
            industry_terms=ind,
            domain_keywords=kws,
            summary_terms=sum_terms,
            company_name=name,
            is_tracked_or_curated=tracked,
        )
        actual = anki_screener_seed.score_ticker_competence(
            sym,
            corpus,
            local_config,
            industry_terms=ind,
            domain_keywords=kws,
            summary_terms=sum_terms,
            company_name=name,
            is_tracked_or_curated=tracked,
            search_index=index,
        )
        assert actual == expected


def test_run_screener_out_path_none_skips_default_competence_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    comp_default = tmp_path / "anki_competence.json"
    monkeypatch.setattr(screener, "DEFAULT_COMPETENCE_PATH", comp_default)
    monkeypatch.setattr(
        screener,
        "load_or_build_anki_context",
        lambda **_kwargs: {
            "available": True,
            "corpus": {
                "docs": [{"guid": "g1", "text": "AVGO networking", "tags": []}],
                "pagerank": {"g1": 0.9},
                "adjacency": {},
                "stats": {"g1": [5, 0, 240]},
            },
            "localConfig": {},
            "seeds": {},
        },
    )
    universe_path = tmp_path / "universe.json"
    universe_path.write_text(
        json.dumps({"buckets": {"net": {"tickers": ["AVGO"]}}}), encoding="utf-8"
    )
    cache_path = tmp_path / "cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "AVGO": {
                    "fetchedAt": "2026-12-08T12:00:00+00:00",
                    "info": {"shortName": "Broadcom", "currentPrice": 150.0},
                }
            }
        ),
        encoding="utf-8",
    )
    payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=tmp_path / "missing_holdings.json",
        watchlist_path=tmp_path / "missing_watchlist.json",
        cache_path=cache_path,
        out_path=None,
        competence_out_path=None,
        offline=True,
        use_anki=True,
        now_utc=datetime.datetime(2026, 12, 8, 12, 0, tzinfo=datetime.timezone.utc),
    )
    assert payload["candidateCount"] == 1
    assert not comp_default.exists()


def test_merge_market_entries_deduplicates_share_classes() -> None:
    entries_goog_first: dict[str, dict[str, Any]] = {}
    screener._merge_market_entries(entries_goog_first, ["GOOG", "GOOGL"])
    assert list(entries_goog_first) == ["GOOG"]

    entries_googl_first: dict[str, dict[str, Any]] = {}
    screener._merge_market_entries(entries_googl_first, ["GOOGL", "GOOG"])
    assert list(entries_googl_first) == ["GOOG"]

    entries_curated: dict[str, dict[str, Any]] = {
        "GOOGL": {"symbol": "GOOGL", "source": "curated", "bucket": "ai", "keywords": []}
    }
    screener._merge_market_entries(entries_curated, ["GOOG"])
    assert list(entries_curated) == ["GOOGL"]
    assert entries_curated["GOOGL"]["source"] == "cur+mkt"

    entries_curated_canon: dict[str, dict[str, Any]] = {
        "GOOG": {"symbol": "GOOG", "source": "curated", "bucket": "ai", "keywords": []}
    }
    screener._merge_market_entries(entries_curated_canon, ["GOOGL", "GOOG"])
    assert list(entries_curated_canon) == ["GOOG"]
    assert entries_curated_canon["GOOG"]["source"] == "cur+mkt"


def test_run_screener_dedups_market_share_classes_and_canonicalizes_tracking(
    tmp_path: Path,
) -> None:
    now_iso = "2026-12-28T12:00:00+00:00"
    now_dt = datetime.datetime(2026, 12, 28, 12, 0, tzinfo=datetime.timezone.utc)
    universe_path = tmp_path / "universe.json"
    universe_path.write_text(json.dumps({"buckets": {}}), encoding="utf-8")
    holdings_path = tmp_path / "holdings.json"
    holdings_path.write_text(json.dumps({"GOOG": {"shares": 10}}), encoding="utf-8")
    watchlist_path = tmp_path / "watchlist.json"
    watchlist_path.write_text(json.dumps({"tickers": ["BRK-B"]}), encoding="utf-8")
    cache_path = tmp_path / "cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "GOOG": {
                    "fetchedAt": now_iso,
                    "info": {"shortName": "Alphabet Inc.", "currentPrice": 285.4},
                },
                "GOOGL": {
                    "fetchedAt": now_iso,
                    "info": {"shortName": "Alphabet Inc.", "currentPrice": 289.5},
                },
                "BRK-A": {
                    "fetchedAt": now_iso,
                    "info": {"shortName": "Berkshire Hathaway", "currentPrice": 700000.0},
                },
            }
        ),
        encoding="utf-8",
    )
    market_cache_path = tmp_path / "market_cache.json"
    market_cache_path.write_text(
        json.dumps({"fetchedAt": now_iso, "tickers": ["GOOGL", "GOOG", "BRK-A"]}),
        encoding="utf-8",
    )

    payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        market_cache_path=market_cache_path,
        out_path=None,
        include_market=True,
        offline=True,
        use_anki=False,
        now_utc=now_dt,
    )
    by_sym = {c["symbol"]: c for c in payload["candidates"]}
    assert set(by_sym) == {"GOOG", "BRK-A"}
    assert by_sym["GOOG"]["trackingStatus"] == "HELD"
    assert by_sym["BRK-A"]["trackingStatus"] == "WATCHLIST"

    alias_payload = screener.run_screener(
        universe_path=universe_path,
        holdings_path=holdings_path,
        watchlist_path=watchlist_path,
        cache_path=cache_path,
        out_path=None,
        cli_tickers="GOOGL",
        offline=True,
        use_anki=False,
        now_utc=now_dt,
    )
    assert [c["symbol"] for c in alias_payload["candidates"]] == ["GOOGL"]
    assert alias_payload["candidates"][0]["trackingStatus"] == "HELD"
