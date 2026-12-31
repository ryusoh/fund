"""Tests for scripts/analysis/anki_prior.py (synthetic fixtures only)."""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import anki_prior

SEP = "\x1f"


def _write_gz(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)


def _note(guid: str, front: str, back: str, tags: str = "", deck: str = "金融") -> dict[str, Any]:
    return {"guid": guid, "mid": 1, "flds": f"{front}{SEP}{back}", "tags": tags, "deck": deck}


NOTES = [
    _note("g1", "<b>Zorblax fabric</b>", "zorblax switch buffer queue depth mechanism", "topic"),
    _note("g2", "Zorblax scheduler", "zorblax scheduler credit queue mechanism"),
    _note("g3", "光模块功耗", "光模块的功耗由驱动芯片决定，光模块成本下降"),
    _note("g4", "Unrelated bond duration", "duration convexity yield curve"),
    _note("g5", "Zorblax interview", "zorblax queue interview prep", "noise"),
    _note("g6", "Other deck", "zorblax switch buffer queue", deck="other"),
]
ANKI_NOTES = [{"id": 10 + i, "guid": f"g{i}"} for i in range(1, 7)]
CARDS = [
    {"id": 1, "nid": 11, "reps": 6, "lapses": 0, "ivl": 400},
    {"id": 2, "nid": 12, "reps": 5, "lapses": 1, "ivl": 300},
    {"id": 3, "nid": 13, "reps": 2, "lapses": 0, "ivl": 20},
    {"id": 4, "nid": 14, "reps": 4, "lapses": 0, "ivl": 120},
    {"id": 5, "nid": 15, "reps": 0, "lapses": 0, "ivl": 0},
]
GRAPH = {
    "nodes": [
        {"id": "g1", "label": "Zorblax fabric", "deck": "金融", "pagerank": 0.9},
        {"id": "g2", "label": "Zorblax scheduler", "deck": "金融", "pagerank": 0.5},
        {"id": "g3", "label": "光模块功耗", "deck": "金融", "pagerank": 0.4},
        {"id": "g4", "label": "Unrelated bond duration", "deck": "金融", "pagerank": 0.7},
        {"id": "g5", "label": "Zorblax interview", "deck": "金融", "pagerank": 0.1},
        {"id": "g6", "label": "Other deck", "deck": "other", "pagerank": 0.99},
    ],
    "links": [
        {"source": "g1", "target": "g4", "weight": 2.0},
        {"source": "g2", "target": "g3", "weight": 1.0},
        {"source": "g1", "target": "g6", "weight": 1.0},
        {"source": "g1", "target": "g1", "weight": 1.0},
    ],
}


def _make_anki_root(tmp_path: Path, *, with_graph: bool = True, with_cards: bool = True) -> Path:
    root = tmp_path / "anki"
    _write_gz(root / "data" / "cloudflare" / "collection" / "notes.json.gz", NOTES)
    if with_cards:
        _write_gz(root / "data" / "anki" / "notes.json.gz", ANKI_NOTES)
        _write_gz(root / "data" / "anki" / "cards.json.gz", CARDS)
    if with_graph:
        graph_path = root / "graph" / "graph_data.json"
        graph_path.parent.mkdir(parents=True, exist_ok=True)
        graph_path.write_text(json.dumps(GRAPH), encoding="utf-8")
    return root


def _ticker_config() -> dict[str, Any]:
    return {
        "symbol": "TST",
        "name": "Zorblax Corp",
        "industry_thesis": "docs/thesis/industry/ai-networking.md",
        "scenarios": [
            {
                "id": "base",
                "drivers": {
                    "revenueBuild": [
                        {"id": "fabric", "label": "zorblax switch buffer"},
                        {"id": "fabric", "label": "duplicate leg ignored"},
                        {"id": "ghost", "label": "quuxnovel frobnicator"},
                        {"label": ""},
                    ]
                },
            },
            {"id": "bear"},
        ],
        "belief_state": {"open_questions": ["How deep is the zorblax queue mechanism?"]},
    }


def _load(tmp_path: Path, **kwargs: Any) -> dict[str, Any]:
    corpus = anki_prior.load_corpus(_make_anki_root(tmp_path, **kwargs), None)
    assert corpus is not None
    return corpus


def _group(brief: dict[str, Any], group_id: str) -> dict[str, Any]:
    groups: list[dict[str, Any]] = brief["groups"]
    return next(g for g in groups if g["id"] == group_id)


def test_tokenize_ascii_cjk_and_stopwords() -> None:
    tokens = anki_prior.tokenize("The Zorblax-9 a 光模块 和 x [CLS] bare CLS [SEP] Celestica")
    assert "zorblax-9" in tokens
    assert "the" not in tokens and "a" not in tokens
    assert "光模" in tokens and "模块" in tokens
    assert "和" in tokens
    assert "cls" not in tokens
    assert "sep" not in tokens
    assert "celestica" in tokens
    assert "cls" in anki_prior.tokenize("CLS Q3 revenue")


@pytest.mark.parametrize(
    ("stats", "bucket"),
    [
        (None, "unreviewed"),
        ([6, 0, 400], "consolidated"),
        ([6, 1, 400], "fragile"),
        ([6, 0, 30], "fragile"),
        ([2, 0, 400], "fragile"),
        ([4, 0, 120], "intermediate"),
    ],
)
def test_classify_bucket(stats: list[int] | None, bucket: str) -> None:
    assert anki_prior.classify_bucket(stats) == bucket


def test_load_corpus_filters_deck_and_joins_reviews(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    assert {d["guid"] for d in corpus["docs"]} == {"g1", "g2", "g3", "g4", "g5"}
    assert corpus["docs"][0]["label"] == "Zorblax fabric"
    assert corpus["stats"]["g1"] == [6, 0, 400]
    assert "g5" not in corpus["stats"]
    assert "g6" not in corpus["pagerank"]
    assert corpus["adjacency"]["g1"] == ["g4"]


def test_load_corpus_missing_notes_returns_none(tmp_path: Path) -> None:
    assert anki_prior.load_corpus(tmp_path / "nowhere", None) is None


def test_load_corpus_degrades_without_graph_or_cards(tmp_path: Path) -> None:
    corpus = _load(tmp_path, with_graph=False, with_cards=False)
    assert corpus["pagerank"] == {} and corpus["adjacency"] == {} and corpus["stats"] == {}
    brief = anki_prior.build_prior_brief("TST", _ticker_config(), corpus, {})
    assert brief["available"] is True
    assert brief["blanket"] == []


def test_load_corpus_accepts_short_graph_keys(tmp_path: Path) -> None:
    root = _make_anki_root(tmp_path)
    short = {
        "nodes": [{"id": "g1", "d": "金融", "p": 0.3}, {"id": "g4", "d": "金融", "p": 0.2}],
        "links": [{"s": "g1", "t": "g4"}],
    }
    (root / "graph" / "graph_data.json").write_text(json.dumps(short), encoding="utf-8")
    corpus = anki_prior.load_corpus(root, None)
    assert corpus is not None
    assert corpus["pagerank"] == {"g1": 0.3, "g4": 0.2}
    assert corpus["adjacency"]["g4"] == ["g1"]


def test_brief_ranks_english_and_cjk_priors(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    local = {"aliases": {"TST": ["光模块"]}}
    brief = anki_prior.build_prior_brief("TST", _ticker_config(), corpus, local)
    entity = _group(brief, "entity")
    labels = [h["label"] for h in entity["hits"]]
    assert "光模块功耗" in labels
    assert any(label.startswith("Zorblax") for label in labels)
    assert all(h["guid"] != "g4" for h in entity["hits"])


def test_brief_buckets_and_counts(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    brief = anki_prior.build_prior_brief("TST", _ticker_config(), corpus, {})
    by_guid = {h["guid"]: h for g in brief["groups"] for h in g["hits"]}
    assert by_guid["g1"]["bucket"] == "consolidated"
    assert by_guid["g2"]["bucket"] == "fragile"
    assert by_guid["g5"]["bucket"] == "unreviewed"
    assert by_guid["g1"]["ivlDays"] == 400
    assert by_guid["g5"]["reps"] is None
    assert brief["bucketCounts"]["consolidated"] >= 1


def test_uncovered_drivers_and_dedupe(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    brief = anki_prior.build_prior_brief("TST", _ticker_config(), corpus, {})
    ids = [g["id"] for g in brief["groups"]]
    assert ids.count("driver:fabric") == 1
    assert brief["uncoveredDrivers"] == ["driver:ghost"]
    assert _group(brief, "driver:fabric")["covered"] is True
    assert "industry" in ids and "question:1" in ids


def test_exclude_tags_removes_noise_docs(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    plain = anki_prior.build_prior_brief("TST", _ticker_config(), corpus, {}, top=10)
    filtered = anki_prior.build_prior_brief(
        "TST", _ticker_config(), corpus, {"exclude_tags": ["NOISE"]}, top=10
    )
    plain_guids = {h["guid"] for h in _group(plain, "entity")["hits"]}
    filtered_guids = {h["guid"] for h in _group(filtered, "entity")["hits"]}
    assert "g5" in plain_guids and "g5" not in filtered_guids
    assert filtered["docCount"] == plain["docCount"] - 1


def test_blanket_expands_one_hop_excluding_seeds(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    brief = anki_prior.build_prior_brief(
        "TST", _ticker_config(), corpus, {}, extra_query="zorblax queue"
    )
    blanket_guids = [h["guid"] for h in brief["blanket"]]
    assert "g4" in blanket_guids
    assert "g6" not in blanket_guids
    assert brief["blanket"][0]["seedLinks"] >= 1
    seed_guids = {h["guid"] for g in brief["groups"] for h in g["hits"][:3]}
    assert not seed_guids.intersection(blanket_guids)


def test_extra_query_group(tmp_path: Path) -> None:
    corpus = _load(tmp_path)
    brief = anki_prior.build_prior_brief(
        "TST", _ticker_config(), corpus, {}, extra_query="credit scheduler"
    )
    assert _group(brief, "query")["hits"][0]["guid"] == "g2"


def test_cache_reused_and_invalidated_on_source_change(tmp_path: Path) -> None:
    root = _make_anki_root(tmp_path)
    cache = tmp_path / "state" / "cache.json.gz"
    first = anki_prior.load_corpus(root, cache)
    assert cache.is_file() and first is not None
    notes_path = root / "data" / "cloudflare" / "collection" / "notes.json.gz"

    stamp = cache.stat().st_mtime_ns
    reused = anki_prior.load_corpus(root, cache)
    assert reused == first
    assert cache.stat().st_mtime_ns == stamp

    _write_gz(notes_path, [*NOTES, _note("g7", "New concept", "brand new mechanism")])
    os.utime(notes_path, ns=(1, 1))
    refreshed = anki_prior.load_corpus(root, cache)
    assert refreshed is not None
    assert "g7" in {d["guid"] for d in refreshed["docs"]}


def test_corrupt_cache_is_rebuilt(tmp_path: Path) -> None:
    root = _make_anki_root(tmp_path)
    cache = tmp_path / "cache.json.gz"
    cache.write_bytes(b"not gzip")
    corpus = anki_prior.load_corpus(root, cache)
    assert corpus is not None and len(corpus["docs"]) == 5
    assert anki_prior._read_cache(cache, "wrong-key") is None


def test_unwritable_cache_does_not_fail(tmp_path: Path) -> None:
    root = _make_anki_root(tmp_path)
    blocker = tmp_path / "blocker"
    blocker.write_text("file", encoding="utf-8")
    corpus = anki_prior.load_corpus(root, blocker / "cache.json.gz")
    assert corpus is not None


def test_load_config_reads_json_and_tolerates_absence(tmp_path: Path) -> None:
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps({"exclude_tags": ["x"]}), encoding="utf-8")
    assert anki_prior.load_config(path) == {"exclude_tags": ["x"]}
    assert anki_prior.load_config(tmp_path / "missing.json") == {}
    assert anki_prior.load_config(None) == {}
    path.write_text("[1]", encoding="utf-8")
    assert anki_prior.load_config(path) == {}


def test_default_anki_root_honors_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ANKI_REPO_ROOT", str(tmp_path))
    assert anki_prior._default_anki_root() == tmp_path
    monkeypatch.delenv("ANKI_REPO_ROOT")
    assert anki_prior._default_anki_root().name == "anki"


def _cli_args(tmp_path: Path, anki_root: Path, *extra: str) -> list[str]:
    data_dir = tmp_path / "analysis"
    data_dir.mkdir(exist_ok=True)
    (data_dir / "TST.json").write_text(json.dumps(_ticker_config()), encoding="utf-8")
    return [
        "--ticker",
        "tst",
        "--anki-root",
        str(anki_root),
        "--data-dir",
        str(data_dir),
        "--config",
        str(tmp_path / "no-config.json"),
        "--cache-path",
        str(tmp_path / "cache.json.gz"),
        *extra,
    ]


def test_main_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _make_anki_root(tmp_path)
    assert anki_prior.main(_cli_args(tmp_path, root, "--json", "--query", "credit")) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["available"] is True and payload["symbol"] == "TST"
    assert (tmp_path / "cache.json.gz").is_file()


def test_main_text_output_and_no_cache(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _make_anki_root(tmp_path)
    assert anki_prior.main(_cli_args(tmp_path, root, "--no-cache")) == 0
    out = capsys.readouterr().out
    assert "金融 Prior Brief" in out and "UNCOVERED" in out
    assert "Uncovered EIG drivers: driver:ghost" in out
    assert "Markov blanket" in out
    assert not (tmp_path / "cache.json.gz").exists()


def test_main_fails_open_without_anki_exports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert anki_prior.main(_cli_args(tmp_path, tmp_path / "absent")) == 0
    out = capsys.readouterr().out
    assert "SKIPPED" in out and "Anki exports not found" in out


def test_main_reports_missing_ticker_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = _cli_args(tmp_path, tmp_path / "absent")
    args[1] = "nope"
    assert anki_prior.main(args) == 0
    assert "no NOPE.json" in capsys.readouterr().out


def test_format_hit_without_reviews() -> None:
    hit = {
        "bucket": "unreviewed",
        "label": "x",
        "pagerankPct": 0.5,
        "reps": None,
        "lapses": None,
        "ivlDays": None,
    }
    formatted = anki_prior._format_hit(hit)
    assert "no reviews" in formatted and "id=" not in formatted


def test_note_ids_and_show_body_excerpts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_anki_root(tmp_path)
    assert anki_prior.main(_cli_args(tmp_path, root, "--json", "--query", "credit")) == 0
    plain_payload = json.loads(capsys.readouterr().out)
    plain_hit = _group(plain_payload, "query")["hits"][0]
    assert plain_hit["noteId"] == 12
    assert "excerpt" not in plain_hit

    assert (
        anki_prior.main(_cli_args(tmp_path, root, "--json", "--show-body", "--excerpt-chars", "25"))
        == 0
    )
    body_payload = json.loads(capsys.readouterr().out)
    entity_hit = _group(body_payload, "entity")["hits"][0]
    assert entity_hit["noteId"] in (11, 12)
    assert len(entity_hit["excerpt"]) == 25
    assert body_payload["blanket"][0]["noteId"] == 14
    assert "excerpt" in body_payload["blanket"][0]

    assert anki_prior.main(_cli_args(tmp_path, root, "--show-body", "--excerpt-chars", "20")) == 0
    text_out = capsys.readouterr().out
    assert "id=11," in text_out and "\n      " in text_out


def test_note_ids_none_when_anki_notes_absent(tmp_path: Path) -> None:
    corpus = _load(tmp_path, with_cards=False)
    assert corpus["noteIds"] == {}
    brief = anki_prior.build_prior_brief("TST", _ticker_config(), corpus, {})
    assert _group(brief, "entity")["hits"][0]["noteId"] is None


def test_repeatable_or_ranked_queries(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _make_anki_root(tmp_path)
    args = _cli_args(
        tmp_path,
        root,
        "--json",
        "--query",
        "credit",
        "--query",
        "光模块 nonexistentterm",
    )
    assert anki_prior.main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    q1 = _group(payload, "query:1")
    q2 = _group(payload, "query:2")
    assert q1["covered"] and q1["hits"][0]["guid"] == "g2"
    assert q2["covered"] and q2["hits"][0]["guid"] == "g3"


def test_pagerank_percentiles_empty() -> None:
    assert anki_prior._pagerank_percentiles({}) == {}


def test_first_principles_two_hop_anchors() -> None:
    corpus = {
        "docs": [
            {"guid": "seed1", "label": "TST switch", "tags": [], "text": "TST ethernet"},
            {"guid": "b1", "label": "SerDes hub", "tags": [], "text": "pam4 serdes"},
            {"guid": "fp_ok", "label": "Shannon capacity", "tags": [], "text": "physics limit"},
            {"guid": "fp_frag", "label": "Fragile math", "tags": [], "text": "fragile concept"},
            {"guid": "fp_low", "label": "Low PR hub", "tags": [], "text": "minor concept"},
            {"guid": "d1", "label": "Filler 1", "tags": [], "text": "filler one"},
            {"guid": "d2", "label": "Filler 2", "tags": [], "text": "filler two"},
            {"guid": "d3", "label": "Filler 3", "tags": [], "text": "filler three"},
        ],
        "pagerank": {
            "seed1": 0.2,
            "b1": 0.3,
            "fp_ok": 0.95,
            "fp_frag": 0.99,
            "fp_low": 0.1,
            "d1": 0.05,
            "d2": 0.06,
            "d3": 0.07,
        },
        "adjacency": {
            "seed1": ["b1"],
            "b1": ["seed1", "fp_ok", "fp_frag", "fp_low"],
            "fp_ok": ["b1"],
            "fp_frag": ["b1"],
            "fp_low": ["b1"],
        },
        "noteIds": {"seed1": 1, "b1": 2, "fp_ok": 3, "fp_frag": 4, "fp_low": 5},
        "stats": {
            "seed1": [4, 0, 200],
            "b1": [4, 0, 200],
            "fp_ok": [5, 0, 240],
            "fp_frag": [1, 1, 20],
            "fp_low": [4, 0, 200],
        },
    }
    brief = anki_prior.build_prior_brief("TST", {"name": "TST", "scenarios": []}, corpus, {})
    assert [h["guid"] for h in brief["firstPrinciples"]] == ["fp_ok"]
    assert brief["firstPrinciples"][0]["bridgeLinks"] == 1
    rendered = anki_prior.format_brief(brief)
    assert "First-principles anchors" in rendered
    assert "Shannon capacity" in rendered
    assert "Fragile math" not in rendered
    assert "Low PR hub" not in rendered


def test_first_principles_cjk_prose_high_degree_low_pr() -> None:
    corpus = {
        "docs": [
            {"guid": "seed1", "label": "TST switch", "tags": [], "text": "TST ethernet"},
            {"guid": "b1", "label": "光互连核心概念", "tags": [], "text": "光模块 功耗"},
            {
                "guid": "fp_cjk",
                "label": "为什么香农极限决定了光互连的能耗下限？",
                "tags": [],
                "text": "信息论 热力学",
            },
            {"guid": "fp_low", "label": "普通概念卡", "tags": [], "text": "一般描述"},
            {"guid": "n1", "label": "关联卡一", "tags": [], "text": "关联一"},
            {"guid": "n2", "label": "关联卡二", "tags": [], "text": "关联二"},
            {"guid": "n3", "label": "关联卡三", "tags": [], "text": "关联三"},
            {"guid": "d1", "label": "Filler A", "tags": [], "text": "filler one"},
            {"guid": "d2", "label": "Filler B", "tags": [], "text": "filler two"},
            {"guid": "d3", "label": "Filler C", "tags": [], "text": "filler three"},
        ],
        "pagerank": {
            "seed1": 0.08,
            "b1": 0.08,
            "fp_cjk": 0.08,
            "fp_low": 0.08,
            "n1": 0.05,
            "n2": 0.05,
            "n3": 0.05,
            "d1": 0.90,
            "d2": 0.91,
            "d3": 0.92,
        },
        "adjacency": {
            "seed1": ["b1"],
            "b1": ["seed1", "fp_cjk", "fp_low"],
            "fp_cjk": ["b1", "n1", "n2", "n3"],
            "fp_low": ["b1"],
            "n1": ["fp_cjk"],
            "n2": ["fp_cjk"],
            "n3": ["fp_cjk"],
        },
        "noteIds": {"seed1": 1, "b1": 2, "fp_cjk": 3, "fp_low": 4},
        "stats": {
            "seed1": [4, 0, 200],
            "b1": [4, 0, 200],
            "fp_cjk": [6, 0, 320],
            "fp_low": [6, 0, 320],
        },
    }
    brief = anki_prior.build_prior_brief("TST", {"name": "TST", "scenarios": []}, corpus, {})
    assert [h["guid"] for h in brief["firstPrinciples"]] == ["fp_cjk"]
    assert brief["firstPrinciples"][0]["centralityPct"] >= 0.75
    assert brief["firstPrinciples"][0]["pagerankPct"] < 0.75


def test_bm25_index_matches_score_groups() -> None:
    docs = [
        {"guid": "d1", "text": "Optical networking SerDes PAM4 transceiver"},
        {"guid": "d2", "text": "高速光通信与光模块功耗"},
        {"guid": "d3", "text": "Merchant silicon Ethernet switch ASIC"},
        {"guid": "d4", "text": "Costco warehouse club membership flywheel"},
    ]
    groups: list[dict[str, Any]] = [
        {"id": "g1", "kind": "domain", "text": "optical networking switch"},
        {"id": "g2", "kind": "domain", "text": "光模块 功耗", "minMatch": 1, "minFraction": 0.0},
        {"id": "g3", "kind": "domain", "text": "nonexistentterm"},
        {"id": "g4", "kind": "domain", "text": ""},
    ]
    index = anki_prior.build_bm25_index(docs)
    assert anki_prior.score_groups_indexed(index, groups) == anki_prior.score_groups(docs, groups)


def test_main_allows_pre_onboarding_with_name_or_query(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_anki_root(tmp_path)
    base_args = _cli_args(tmp_path, root)
    base_args[1] = "NEWCO"

    assert anki_prior.main([*base_args, "--name", "Zorblax", "--json"]) == 0
    by_name = json.loads(capsys.readouterr().out)
    assert by_name["available"] is True and by_name["symbol"] == "NEWCO"
    assert _group(by_name, "entity")["covered"] is True

    assert anki_prior.main([*base_args, "--query", "credit", "--json"]) == 0
    by_query = json.loads(capsys.readouterr().out)
    assert by_query["available"] is True and _group(by_query, "query")["hits"][0]["guid"] == "g2"

    assert anki_prior.main([*base_args, "--json"]) == 0
    skipped = json.loads(capsys.readouterr().out)
    assert skipped["available"] is False and "no NEWCO.json" in skipped["reason"]
