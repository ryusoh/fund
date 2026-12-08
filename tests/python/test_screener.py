"""Tests for Munger Screener & Anki Circle-of-Competence Seeding (scripts.analysis.screener)."""

from __future__ import annotations

import datetime
import gzip
import json
from pathlib import Path
from typing import Any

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
    assert avgo_comp["ddTier"] == "WARM"
    assert avgo_comp["consolidatedNotes"] == 2

    mrvl_comp = anki_screener_seed.score_ticker_competence(
        "MRVL", ctx["corpus"], ctx["localConfig"], domain_keywords=["networking", "silicon"]
    )
    assert mrvl_comp["ddTier"] == "PARTIAL"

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
    assert by_sym["AVGO"]["ddTier"] == "WARM"
    assert by_sym["AVGO"]["trackingStatus"] == "HELD"
    assert by_sym["COLD"]["ddTier"] == "COLD"
    assert by_sym["COLD"]["trackingStatus"] == "WATCHLIST"
    assert by_sym["REJECT_WARM"]["screenBucket"] == "REJECT"
    assert out_path.is_file()

    table = screener.format_screener_table(payload)
    assert "FAT_PITCH" in table
    assert "WARM" in table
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
    # COHR has only 1 fragile direct card, yet graph propagation sees h1/h2 + 2 physics hubs -> graphScore > 0.75
    assert by_sym["COHR"]["graphScore"] >= 0.75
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
    centrality = anki_screener_seed._centrality_percentiles(
        corpus["pagerank"], corpus["adjacency"]
    )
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
