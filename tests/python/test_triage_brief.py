"""Tests for event-driven pre-research triage brief CLI (scripts.analysis.triage_brief)."""

from __future__ import annotations

import datetime
import json
import sqlite3
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import research_inbox, risk_alerts, triage_brief


def test_extract_triage_triggers_filters_correctly() -> None:
    alerts: list[dict[str, Any]] = [
        {"id": "CAP_BREACH:ANET", "ticker": "ANET", "severity": "WARN", "title": "cap"},
        {"id": "SECTOR_CAP:Technology", "ticker": None, "severity": "WARN", "title": "sec"},
        {"id": "FILING:ANET:acc1", "ticker": "anet", "severity": "WARN", "title": "10-Q"},
        {"id": "ZONE:PDD:DEEP_VALUE", "ticker": "PDD", "severity": "OPPORTUNITY", "title": "dv"},
        {"id": "ZONE:ANET:OVERVALUED", "ticker": "ANET", "severity": "CRITICAL", "title": "ov"},
        {"id": "PRED_OVERDUE:p1", "ticker": "GOOG", "severity": "WARN", "title": "due"},
        {"id": "GATE1:CBRS", "ticker": "CBRS", "severity": "CRITICAL", "title": "broken"},
    ]
    grouped = triage_brief.extract_triage_triggers(alerts)
    assert sorted(grouped) == ["ANET", "CBRS", "GOOG", "PDD"]
    assert [a["id"] for a in grouped["ANET"]] == ["FILING:ANET:acc1", "ZONE:ANET:OVERVALUED"]


def _setup_triage_repo(tmp_path: Path) -> tuple[Path, Path, Path]:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (root_data / "fund_data.json").write_text(json.dumps({"ANET": 200.0}), encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": "100", "average_price": "100.0"}}),
        encoding="utf-8",
    )
    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "model": {
                    "preferences": {
                        "horizon": 5,
                        "targetCagr": 0.12,
                        "kellyScale": 0.5,
                        "benchmark": {"value": 0.065},
                    }
                },
                "market": {"price": 200.0, "eps": 4.0, "volatility": 0.5},
                "position": {"constraints": {"minWeight": 0.0, "maxWeight": 0.3}},
                "scenarios": [
                    {
                        "id": "bull",
                        "prob": 0.3,
                        "growth": {"epsCagr": 0.25},
                        "valuation": {"exitPe": 35.0},
                    },
                    {
                        "id": "base",
                        "prob": 0.5,
                        "growth": {"epsCagr": 0.15},
                        "valuation": {"exitPe": 28.0},
                    },
                    {
                        "id": "bear",
                        "prob": 0.2,
                        "growth": {"epsCagr": 0.05},
                        "valuation": {"exitPe": 18.0},
                    },
                ],
                "predictions": [],
                "belief_state": {"as_of": "2026-12-01", "confidence": 0.75},
            }
        ),
        encoding="utf-8",
    )
    lessons_path = analysis_dir / "lessons.jsonl"
    lessons_path.write_text(
        json.dumps(
            {
                "date": "2026-12-01",
                "ticker": "ANET",
                "regime_tag": "driver-horizon",
                "failure_mode": "horizon offset",
                "rule": "Align horizonYears",
                "source_ref": "data/analysis/ANET.json",
                "valid_to": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return analysis_dir, root_data, lessons_path


def test_triage_brief_state_file_ingest_and_privacy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    analysis_dir, root_data, lessons_path = _setup_triage_repo(tmp_path)
    state_path = tmp_path / "state.json"
    md_out = tmp_path / "out" / "triage.md"

    # Empty transitionAlerts -> empty markdown output.
    state_path.write_text(json.dumps({"transitionAlerts": []}), encoding="utf-8")
    rc_empty = triage_brief.main(
        [
            "--from-alerts-state",
            str(state_path),
            "--markdown-out",
            str(md_out),
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--lessons-path",
            str(lessons_path),
            "--as-of",
            "2026-12-09",
        ]
    )
    assert rc_empty == 0
    assert md_out.read_text(encoding="utf-8") == ""
    _ = capsys.readouterr()

    # Qualifying alert + mocked SEC_USER_AGENT filings_adapter.ingest_ticker.
    fake_adapter = types.ModuleType("scripts.analysis.filings_adapter")
    monkeypatch.setattr(
        fake_adapter, "ingest_ticker", lambda sym: [{"doc": f"{sym}_10Q"}], raising=False
    )
    monkeypatch.setitem(sys.modules, "scripts.analysis.filings_adapter", fake_adapter)
    monkeypatch.setenv("SEC_USER_AGENT", "FundTest/1.0 (test@example.com)")

    state_path.write_text(
        json.dumps(
            {
                "transitionAlerts": [
                    {
                        "id": "FILING:ANET:0001",
                        "ticker": "ANET",
                        "severity": "WARN",
                        "title": "ANET 10-Q",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    rc_hit = triage_brief.main(
        [
            "--from-alerts-state",
            str(state_path),
            "--ingest-filings",
            "--markdown-out",
            str(md_out),
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--lessons-path",
            str(lessons_path),
            "--as-of",
            "2026-12-09",
            "--json",
        ]
    )
    assert rc_hit == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["packetCount"] == 1
    assert payload["packets"][0]["filingsIngestStatus"] == "ok (1 doc(s) synced)"
    assert payload["packets"][0]["recommendedCommand"] == "/thesis-update ANET"
    md_text = md_out.read_text(encoding="utf-8")
    assert "Pre-Research Triage Brief" in md_text
    assert "Align horizonYears" in md_text
    assert "$" not in md_text  # privacy invariant: no dollar balances


def test_triage_brief_ticker_mode_and_live_smoke(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc_bad = triage_brief.main(["--as-of", "bad-date"])
    assert rc_bad == 2
    _ = capsys.readouterr()

    rc_ticker = triage_brief.main(["--ticker", "ANET", "--as-of", "2026-12-09", "--json"])
    assert rc_ticker == 0
    data = json.loads(capsys.readouterr().out)
    assert data["packetCount"] == 1
    assert data["packets"][0]["ticker"] == "ANET"

    # Active-alerts smoke against live repo state (should succeed cleanly with 0 network).
    rc_live = triage_brief.main(["--active-alerts", "--as-of", "2026-12-09"])
    assert rc_live == 0


def test_triage_brief_ingest_fallbacks_and_state_legacy_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    assert triage_brief._maybe_ingest_filings("ANET", True) == "skipped (SEC_USER_AGENT unset)"

    monkeypatch.setenv("SEC_USER_AGENT", "FundTest/1.0")
    broken_adapter = types.ModuleType("scripts.analysis.filings_adapter")

    def _boom(_sym: str) -> list[dict[str, Any]]:
        raise RuntimeError("network down")

    monkeypatch.setattr(broken_adapter, "ingest_ticker", _boom, raising=False)
    monkeypatch.setitem(sys.modules, "scripts.analysis.filings_adapter", broken_adapter)
    assert "error (network down)" in triage_brief._maybe_ingest_filings("ANET", True)

    assert (
        triage_brief._recommended_command("PDD", [{"id": "ZONE:PDD:DEEP_VALUE"}])
        == "/thesis-update PDD gap"
    )

    state_legacy = tmp_path / "legacy.json"
    state_legacy.write_text(
        json.dumps(
            {
                "new": [{"id": "ZONE:PDD:DEEP_VALUE", "ticker": "PDD"}],
                "escalated": [{"id": "GATE1:ANET", "ticker": "ANET"}],
            }
        ),
        encoding="utf-8",
    )
    loaded = triage_brief._load_alerts_from_state(state_legacy)
    assert len(loaded) == 2
    assert triage_brief._load_alerts_from_state(tmp_path / "missing.json") == []


def test_triage_brief_includes_latest_price_shock_and_omits_when_missing(tmp_path: Path) -> None:
    analysis_dir, root_data, lessons_path = _setup_triage_repo(tmp_path)
    brief_no_hist = triage_brief.build_triage_brief(
        ticker="ANET",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        lessons_path=lessons_path,
    )
    assert "latestPriceShock" not in brief_no_hist["packets"][0]["snapshot"]

    (analysis_dir / "ANET.history.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "prices": [
                    {"d": "2026-01-05", "c": 100.0},
                    {"d": "2026-01-12", "c": 101.0},
                    {"d": "2026-01-19", "c": 100.0},
                    {"d": "2026-01-26", "c": 101.0},
                    {"d": "2026-02-02", "c": 100.0},
                    {"d": "2026-02-09", "c": 101.0},
                    {"d": "2026-02-16", "c": 100.0},
                    {"d": "2026-02-23", "c": 101.0},
                    {"d": "2026-03-02", "c": 75.0},
                ],
            }
        ),
        encoding="utf-8",
    )
    brief = triage_brief.build_triage_brief(
        ticker="ANET",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        lessons_path=lessons_path,
    )
    shock = brief["packets"][0]["snapshot"]["latestPriceShock"]
    assert shock["pctChange"] < -20.0
    assert shock["isShock"] is True
    md = triage_brief.format_triage_markdown(brief)
    assert "Catalysts & Insider Signals:" in md
    assert "[2σ+ SHOCK]" in md
    assert "$" not in md


def test_triage_brief_surfaces_parameter_proposal_when_drift_detected(tmp_path: Path) -> None:
    analysis_dir, root_data, lessons_path = _setup_triage_repo(tmp_path)
    cfg = json.loads((analysis_dir / "ANET.json").read_text(encoding="utf-8"))
    cfg["belief_state"]["thesis_intact_probability"] = 0.85
    cfg["position"]["constraints"]["maxWeight"] = 0.25
    cfg["model"]["preferences"]["horizon"] = 5
    (analysis_dir / "ANET.json").write_text(json.dumps(cfg), encoding="utf-8")

    brief = triage_brief.build_triage_brief(
        ticker="ANET",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        lessons_path=lessons_path,
    )
    pprop = brief["packets"][0]["snapshot"]["parameterProposal"]
    assert pprop["driftDetected"] is True
    assert pprop["horizonCurrent"] == 5
    assert pprop["horizonProposed"] in (7, 10)
    md = triage_brief.format_triage_markdown(brief)
    assert "Parameter Proposal (read-only):" in md
    assert "$" not in md


@pytest.fixture
def inbox_repo(tmp_path, monkeypatch):
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(triage_brief, "ROOT", tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Inbox test")
    git("config", "user.email", "test@example.org")
    data = tmp_path / "data/analysis"
    data.mkdir(parents=True)
    (data / "index.json").write_text(
        json.dumps({"tickers": [{"symbol": "AAA"}, {"symbol": "BBB"}]})
    )

    day = 0

    def save(alerts):
        nonlocal day
        path = data / "alerts.json"
        if alerts is None:
            path.unlink()
        else:
            path.write_text(json.dumps({"alerts": alerts, "day": day}))
        day += 1
        git("add", "data")
        git("commit", "-qm", "snapshot")
        return git("rev-parse", "HEAD")

    return git, save, save([])


def test_inbox_replays_each_transition_and_resumes(inbox_repo, tmp_path, capsys):
    git, save, base = inbox_repo
    journal = tmp_path / "inbox.sqlite"
    with pytest.raises(ValueError):
        triage_brief.capture_inbox(journal)
    save([])
    save([])
    assert triage_brief.main(["--changes-since", base]) == 0
    assert json.loads(capsys.readouterr().out)["tasks"] == []
    filing = dict(id="FILING:AAA:10-Q", ticker="AAA", severity="WARN", title="untrusted text")
    zone = dict(id="ZONE:AAA:DEEP_VALUE", ticker="AAA", severity="OPPORTUNITY")
    pred = dict(id="PRED_OVERDUE:p1", ticker="BBB", severity="WARN")
    gate = dict(id="GATE1:AAA", ticker="AAA", severity="CRITICAL")
    first = save([pred, zone, filing])
    save([zone, filing])
    raised = save([zone, dict(filing, severity="CRITICAL"), gate])
    save([])
    initial = triage_brief.capture_inbox(journal, base)
    assert [r["kind"] for r in initial] == ["source_review", "adjudication", "human_review"]
    assert initial[0]["alertIds"] == [filing["id"], zone["id"]]
    assert initial[2]["alertIds"] == [gate["id"], filing["id"]]
    assert initial[2]["commit"] == raised
    assert "untrusted text" not in json.dumps(initial)
    assert triage_brief.capture_inbox(journal) == initial
    (tmp_path / "review.md").write_text("Filing reviewed")
    with pytest.raises(ValueError, match="Unknown research assignment"):
        research_inbox.record(journal, base, "issuer/AAA", "RESEARCHED_NO_CHANGE", "review.md")
    research_inbox.record(journal, first, "issuer/AAA", "RESEARCHED_NO_CHANGE", "review.md")
    reopened = save([zone])
    pending = triage_brief.capture_inbox(journal)
    assert pending[:-1] == initial[1:]
    assert pending[-1] == dict(
        commit=reopened,
        scope="issuer/AAA",
        ticker="AAA",
        alertIds=[zone["id"]],
        kind="gap_diagnosis",
    )
    assert triage_brief.capture_inbox(journal, base) == pending
    report = triage_brief.research_history(base)
    assert report == triage_brief.research_history(base)
    assert report["tasks"] == [initial[0], *pending]
    assert report["head"] == reopened
    assert not triage_brief.research_history(reopened)["tasks"]
    assert triage_brief.main(["--changes-since", base[:10], "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == report


def test_inbox_rejects_non_first_parent_and_walks_merged_changes(inbox_repo):
    git, save, base = inbox_repo
    git("checkout", "-qb", "side")
    side = save([dict(id="GATE1:AAA", ticker="AAA", severity="CRITICAL")])
    git("checkout", "-q", "main")
    git("merge", "--no-ff", "-qm", "merge", "side")
    for invalid in (
        side,
        "a" * 40,
        "--all",
        "HEAD",
        git("rev-parse", "HEAD:data/analysis/index.json"),
    ):
        with pytest.raises(ValueError):
            triage_brief.research_history(invalid)
    rows = triage_brief.research_history(base)["tasks"]
    assert len(rows) == 1 and rows[0]["commit"] == git("rev-parse", "HEAD")


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        [None],
        [{}],
        [dict(id="GATE1:AAA", severity="WARN")],
        [dict(id="GATE1:CCC", ticker="CCC", severity="WARN")],
        [dict(id="GATE1:BBB", ticker="AAA", severity="CRITICAL")],
        [dict(id="FILING:AAA:", ticker="AAA", severity="WARN")],
        [dict(id="FILING:AAA:  :form", ticker="AAA", severity="WARN")],
        [dict(id="FILING:AAA:form\nnew", ticker="AAA", severity="WARN")],
        [dict(id="PRED_OVERDUE:a\x00b", ticker="BBB", severity="WARN")],
        [dict(id="PRED_OVERDUE:p", ticker="BBB", severity="bad")],
        [dict(id="PRED_OVERDUE: ", ticker="BBB", severity="WARN")],
        [dict(id="ZONE:BBB:INVALID", ticker="BBB", severity="WARN")],
        [dict(id="GATE1:BBB", ticker="BBB", severity="WARN")] * 2,
    ],
)
def test_inbox_malformed_history_never_falls_back(inbox_repo, tmp_path, bad, capsys):
    git, save, base = inbox_repo
    journal = tmp_path / "inbox.sqlite"
    assert triage_brief.capture_inbox(journal, base) == []
    save([dict(id="GATE1:BBB", ticker="BBB", severity="WARN")])
    save(bad)
    save([])
    with pytest.raises(ValueError):
        triage_brief.capture_inbox(journal)
    with sqlite3.connect(journal) as db:
        assert db.execute("SELECT revision FROM cursor").fetchone() == (base,)
        assert db.execute("SELECT * FROM tasks").fetchall() == []
    assert triage_brief.main(["--changes-since", base, "--json"]) == 2
    out = capsys.readouterr()
    assert not out.out and out.err


def test_inbox_exclusive_mode(inbox_repo, capsys):
    _, _, base = inbox_repo
    for flag in (
        "--ticker=AAA",
        "--from-alerts-state=x",
        "--active-alerts",
        "--ingest-filings",
        "--markdown-out=out",
    ):
        assert triage_brief.main(["--changes-since", base, flag]) == 2
        out = capsys.readouterr()
        assert not out.out and out.err


def test_inbox_validates_historical_universe(inbox_repo, tmp_path):
    _, save, base = inbox_repo
    index = tmp_path / "data/analysis/index.json"
    index.write_text(json.dumps({"tickers": [{"symbol": "NEW"}]}))
    save([dict(id="FILING:NEW:quarter", ticker="NEW", severity="WARN")])
    index.write_text(json.dumps({"tickers": [{"symbol": "LATER"}]}))
    save([dict(id="CAP_BREACH:LATER", ticker="LATER", severity="WARN")])
    assert [t["scope"] for t in triage_brief.research_history(base)["tasks"]] == [
        "issuer/NEW",
        "risk/LATER",
    ]
    index.write_text(json.dumps({"tickers": [{"symbol": "--bad"}]}))
    save([])
    with pytest.raises(ValueError, match="symbol"):
        triage_brief.research_history(base)


def test_inbox_groups_all_task_kinds_in_priority_order():
    ids = [
        "GATE1:AAA",
        "FILING:AAA:10-Q",
        "PRED_OVERDUE:a",
        "PRED_OVERDUE:b",
        "ZONE:AAA:OVERVALUED",
    ]
    rows = [dict(id=aid, ticker="AAA", severity="WARN") for aid in reversed(ids)]
    assert triage_brief.research_tasks([], rows + [rows[0]], "a" * 40) == [
        dict(commit="a" * 40, scope="issuer/AAA", ticker="AAA", kind="human_review", alertIds=ids)
    ]


@pytest.mark.parametrize("bad_index", [None, "{", '{"tickers": []}'])
def test_inbox_rejects_unusable_head_and_recovers(inbox_repo, tmp_path, bad_index, capsys):
    git, save, base = inbox_repo
    journal = tmp_path / "inbox.sqlite"
    assert not triage_brief.capture_inbox(journal, base)
    origin = save([dict(id="GATE1:AAA", ticker="AAA", severity="CRITICAL")])
    index = tmp_path / "data/analysis/index.json"
    original = index.read_bytes()
    if bad_index is None:
        index.unlink()
    else:
        index.write_text(bad_index)
    git("commit", "-qam", "break index only")
    with pytest.raises(ValueError):
        triage_brief.capture_inbox(journal)
    with sqlite3.connect(journal) as db:
        assert db.execute("SELECT revision FROM cursor").fetchone() == (base,)
        assert db.execute("SELECT * FROM tasks").fetchall() == []
    assert triage_brief.main(["--changes-since", base, "--json"]) == 2
    out = capsys.readouterr()
    assert not out.out and out.err

    index.write_bytes(original)
    git("add", "data")
    git("commit", "-qm", "restore index only")
    pending = triage_brief.capture_inbox(journal)
    assert [task["commit"] for task in pending] == [origin]
    assert triage_brief.capture_inbox(journal) == pending


def test_private_routing_does_not_expand_public_comments(inbox_repo, tmp_path, capsys):
    git, save, base = inbox_repo
    rows = [
        dict(id=aid, ticker=sym, severity="WARN", detail="untrusted output")
        for aid, sym in [
            ("CAP_BREACH:AAA", "AAA"),
            ("CAP_POLICY_DRIFT:AAA", "AAA"),
            ("INSIDER_CLUSTER:AAA", "AAA"),
            ("ZONE:AAA:DEEP_VALUE", "AAA"),
            ("MACRO_STATE_PROB_DRIFT:ai_capex_boom", None),
            ("MACRO_STATE_PROB_DRIFT:ai_capex_normal", None),
            ("EDGAR_OUTAGE:SYSTEMIC", None),
            ("DATA_STALE:FOREX", None),
            ("INPUT_REVIEW:BBB", "BBB"),
            ("UNKNOWN:foo", None),
        ]
    ]
    assert list(triage_brief.extract_triage_triggers(rows)) == ["AAA"]
    rev = save(rows)
    report = triage_brief.research_history(base)
    scopes = {t["scope"]: t for t in report["tasks"]}
    assert len(scopes) == 8
    assert len(scopes["macro/ai_capex"]["alertIds"]) == 2
    assert scopes["macro/ai_capex"]["ticker"] is None
    assert scopes["risk/AAA"]["kind"] == "human_review"
    assert scopes["issuer/BBB"]["kind"] == "input_review"
    assert scopes["insider/AAA"]["kind"] == "insider_review"
    assert scopes["review/UNKNOWN:foo"]["kind"] == "manual_triage"
    assert "untrusted" not in json.dumps(report)
    assert triage_brief.main(["--backfill"]) == 2
    assert triage_brief.main(["--changes-since", rev, "--backfill"]) == 0
    assert json.loads(capsys.readouterr().out)["tasks"] == report["tasks"]
    db = tmp_path / "test.sqlite"
    with pytest.raises(ValueError, match="moved"):
        triage_brief.capture_inbox(db, rev, backfill=True, expected_head=base)
    assert triage_brief.capture_inbox(db, rev, backfill=True) == report["tasks"]
    (tmp_path / "note.md").write_text("Evidence")
    with pytest.raises(ValueError, match="owner"):
        research_inbox.record(db, rev, "risk/AAA", "RESEARCHED_NO_CHANGE", "note.md")
    research_inbox.record(db, rev, "risk/AAA", "HUMAN_DECISION", "note.md")
    assert len(triage_brief.capture_inbox(db, backfill=True)) == 8
    research_inbox.record(db, rev, "risk/AAA", "OWNER_REVIEWED", "note.md")
    assert len(triage_brief.capture_inbox(db, backfill=True)) == 7
    save([dict(a, detail="changed") for a in rows])
    assert {t["scope"] for t in triage_brief.research_history(rev)["tasks"]} == {
        "issuer/BBB",
        "macro/ai_capex",
    }


def test_legacy_journal_backfill_keeps_outstanding_work(inbox_repo, tmp_path):
    git, save, base = inbox_repo
    zone = dict(id="ZONE:AAA:DEEP_VALUE", ticker="AAA", severity="WARN")
    rev = save([zone, dict(id="INPUT_REVIEW:AAA", ticker="AAA", severity="WARN")])
    journal = tmp_path / "legacy.sqlite"
    legacy = dict(commit=rev, ticker="AAA", kind="gap_diagnosis", alertIds=[zone["id"]])
    with sqlite3.connect(journal) as db:
        db.execute(
            "CREATE TABLE tasks (revision TEXT, ticker TEXT, payload TEXT, done INTEGER DEFAULT 0, PRIMARY KEY (revision,ticker))"
        )
        db.execute(
            "INSERT INTO tasks (revision,ticker,payload) VALUES(?,?,?)",
            (rev, "AAA", json.dumps(legacy)),
        )
    pending = triage_brief.capture_inbox(journal, rev, backfill=True)
    assert len(pending) == 1
    assert pending[0]["previous"] == legacy
    assert set(pending[0]["alertIds"]) == {"ZONE:AAA:DEEP_VALUE", "INPUT_REVIEW:AAA"}
    assert triage_brief.capture_inbox(journal, backfill=True) == pending


@pytest.fixture
def private_publication(inbox_repo, tmp_path, monkeypatch):
    git, save, base = inbox_repo
    data = tmp_path / "data"
    (data / "holdings_details.json").write_text("{}")
    (data / "fund_data.json").write_text("{}")
    folder = tmp_path / "private"
    folder.mkdir(mode=0o700)
    monkeypatch.setattr(triage_brief, "ROOT", tmp_path)
    monkeypatch.setenv("FUND_INBOX_DIR", str(folder))
    monkeypatch.setenv("FUND_INBOX_BASE", base)
    (folder / "note.md").write_text("Sourced review")

    def publish(alerts, status="adopted", day="2026-12-25", broken=False):
        auto = dict(alerts={}, consensus=dict(status=status))
        snap = dict(asOf=day, auto=auto)
        configs = {
            "AAA": dict(symbol="AAA", derived=dict(rateSensitivity=snap)),
            "BBB": dict(symbol="BBB"),
        }
        for sym, cfg in configs.items():
            (data / f"analysis/{sym}.json").write_text(json.dumps(cfg))
        digest = risk_alerts.valuation_digest(configs, {}, {})
        report = dict(
            alerts=alerts,
            asOf=day,
            priceBasis="fund_then_snapshot",
            valuationDigest="bad" if broken else digest,
        )
        (data / "analysis/alerts.json").write_text(json.dumps(report))
        git("add", "data")
        git("commit", "-qm", "publish")
        return git("rev-parse", "HEAD")

    return git, folder, publish


def test_private_journal_requires_explicit_restricted_directory(
    private_publication, monkeypatch, tmp_path
):
    _, folder, _ = private_publication
    monkeypatch.delenv("FUND_INBOX_DIR")
    assert research_inbox.main(["capture"]) == 2
    monkeypatch.setenv("FUND_INBOX_DIR", str(folder))
    assert research_inbox.main(["capture"]) == 2
    monkeypatch.setattr(triage_brief, "ROOT", tmp_path / "checkout")
    folder.chmod(0o755)
    assert research_inbox.main(["capture"]) == 2
    folder.chmod(0o700)
    (folder / "research.sqlite").symlink_to(tmp_path / "elsewhere")
    assert research_inbox.main(["capture"]) == 2


def test_publication_dates_and_retry(private_publication, monkeypatch, capsys, tmp_path):
    git, folder, publish = private_publication
    row = dict(id="REFERENCE:AAA:growth", ticker="AAA", severity="WARN")
    first = publish([row])
    # Use a private journal outside the synthetic Git checkout.
    private = tmp_path.parent / (tmp_path.name + "-state")
    private.mkdir(mode=0o700)
    monkeypatch.setenv("FUND_INBOX_DIR", str(private))
    (private / "note.md").write_text("Checked source")
    args = ["record", first, "issuer/AAA"]

    def capture():
        assert research_inbox.main(["capture"]) == 0
        return json.loads(capsys.readouterr().out)["tasks"]

    assert capture()[0]["references"] == {row["id"]: "adopted"}
    assert research_inbox.main(args + ["PR_OPEN", "../note.md", "--pr", "1"]) == 2
    assert research_inbox.main(args + ["PR_OPEN", "absent.md", "--pr", "1"]) == 2
    assert research_inbox.main(args + ["PR_OPEN", "note.md"]) == 2
    check = args + ["VERIFIED_FIXED", "note.md"]
    assert research_inbox.main(check) == 2
    assert research_inbox.main(args + ["PR_OPEN", "note.md", "--pr", "1"]) == 0
    assert research_inbox.main(args + ["PR_OPEN", "note.md", "--pr", "2"]) == 2
    assert research_inbox.main(args + ["PR_OPEN", "note.md", "--pr", "1"]) == 0
    pending = capture()
    assert pending[0]["pr"] == 1 and len(pending[0]["receipts"]) == 1
    git("commit", "--allow-empty", "-qm", "merge")
    merge = git("rev-parse", "HEAD")
    check += ["--merge", merge]
    assert research_inbox.main(check) == 2
    assert capture()[0]["commit"] == first
    assert research_inbox.main(check) == 2
    publish([row], "inconsistent growth", "2026-12-26")
    assert len(capture()) == 2

    state = "OPEN"

    def mock_view(cmd, **kwargs):
        assert cmd[:4] == ["gh", "pr", "view", "1"]
        return subprocess.CompletedProcess(
            cmd,
            0,
            json.dumps(dict(state=state, baseRefName="main", mergeCommit=dict(oid=merge))),
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            research_inbox,
            "subprocess",
            types.SimpleNamespace(run=mock_view, TimeoutExpired=subprocess.TimeoutExpired),
        )
        assert research_inbox.main(check) == 2
        state = "MERGED"
        assert research_inbox.main(check) == 2
        publish([], "stale consensus", "2026-12-27")
        capture()
        assert research_inbox.main(check) == 2
        publish([], "adopted", "2026-12-28")
        capture()
        assert research_inbox.main(check) == 0
        assert len(capture()) == 1
    publish([], "adopted", "2026-12-29", broken=True)
    assert research_inbox.main(["capture"]) == 2
    assert (private / "research.sqlite").stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    "bad",
    [
        dict(id="CAP_BREACH:BBB", ticker="AAA", severity="WARN"),
        dict(id="REFERENCE:AAA:", ticker="AAA", severity="WARN"),
        dict(id="MACRO_STATE_PROB_DRIFT:ai_capex_boom", ticker="AAA", severity="WARN"),
        dict(id="MACRO_STATE_PROB_DRIFT:../file", ticker=None, severity="WARN"),
        dict(id="INSIDER_CLUSTER:CCC", ticker="CCC", severity="WARN"),
    ],
)
def test_inbox_rejects_misrouted_scopes(inbox_repo, bad):
    _, save, base = inbox_repo
    save([bad])
    with pytest.raises(ValueError):
        triage_brief.research_history(base)


def test_missing_parameter_cannot_verify_a_reference_fix(monkeypatch):
    report = dict(asOf="2026-12-26", priceBasis="snapshot", alerts=[])
    monkeypatch.setattr(research_inbox, "_read", lambda rev, path: report)
    task = dict(commit="a" * 40, ticker="AAA", alertIds=["REFERENCE:AAA:base.exitPe"])
    auto = dict(alerts={}, valuation={"bull.exitPe": {"estimate": 32.0}})
    snap = dict(asOf=report["asOf"], auto=auto)
    configs = {"AAA": dict(derived=dict(rateSensitivity=snap))}
    prior = [dict(id=task["alertIds"][0])]
    day = datetime.date.fromisoformat(report["asOf"])
    with pytest.raises(ValueError, match="Reference coverage missing"):
        research_inbox._check_coverage(task, "b" * 40, report, configs)
    assert risk_alerts.pending_references(prior, [], configs, day)
    auto["valuation"]["base.exitPe"] = {"estimate": 25.0}
    research_inbox._check_coverage(task, "b" * 40, report, configs)
    assert not risk_alerts.pending_references(prior, [], configs, day)


def test_shock_verification_uses_history_at_publication(private_publication, tmp_path):
    _, _, publish = private_publication
    path = tmp_path / "data/analysis/AAA.history.json"
    prices = [dict(d=f"2026-12-{i}", c=c) for i, c in enumerate([100, 101, 100, 101, 120], 20)]
    path.write_text(json.dumps(dict(symbol="AAA", prices=prices)))
    first = publish([dict(id="PRICE_SHOCK:AAA", ticker="AAA", severity="WARN")])
    task = dict(commit=first, ticker="AAA", alertIds=["PRICE_SHOCK:AAA"])
    path.unlink()
    missing = publish([], day="2026-12-26")
    path.write_text(json.dumps(dict(symbol="AAA", prices=prices + [dict(d="2026-12-26", c=121)])))
    complete = publish([], day="2026-12-27")
    rev, report, configs = research_inbox._publication(missing)
    with pytest.raises(ValueError):
        research_inbox._check_coverage(task, rev, report, configs)
    research_inbox._check_coverage(task, *research_inbox._publication(complete))


def test_shock_requires_comparable_prices_and_a_measured_result(monkeypatch):
    report = dict(asOf="2026-12-26", priceBasis="snapshot", alerts=[])
    task = dict(commit="a" * 40, ticker="AAA", alertIds=["PRICE_SHOCK:AAA"])
    prices = [dict(d=f"2026-12-{i}", c=c) for i, c in enumerate([100, 101, 100, 101, 120], 20)]
    history = dict(symbol="AAA", prices=prices)
    for invalid in (
        dict(symbol="AAA", prices="bad"),
        dict(symbol="BBB", prices=prices),
        dict(history, prices=prices[:1]),
        dict(history, prices=prices + [dict(d="2026-12-26", c=None)]),
        dict(history, prices=[dict(d=f"2026-11-{i}", c=i) for i in range(10, 14)]),
        dict(history, prices=prices + [dict(d="2026-12-27", c=121)]),
        history,
    ):

        def read(rev, path, candidate=invalid):
            if path == "analysis/alerts":
                return report
            return history if rev == task["commit"] else candidate

        monkeypatch.setattr(research_inbox, "_read", read)
        with pytest.raises(ValueError):
            research_inbox._check_coverage(task, "b" * 40, report, {"AAA": {}})


def test_missing_coverage_blocks_verification(monkeypatch):
    day = "2026-12-26"
    report = dict(asOf=day, priceBasis="snapshot", alerts=[])
    flags = dict(generatedAt=day, edgarCheckedCount=1)
    task = dict(
        commit="a" * 40,
        ticker="AAA",
        alertIds=["INSIDER_CLUSTER:AAA", "FILING:AAA:acc", "PRED_OVERDUE:p1"],
    )
    monkeypatch.setattr(
        research_inbox, "_read", lambda rev, path: flags if path.endswith("flags") else report
    )

    def check(configs):
        research_inbox._check_coverage(task, "b" * 40, report, configs)

    with pytest.raises(ValueError, match="no longer"):
        check({})
    cfg: dict[str, Any] = {"AAA": {}}
    with pytest.raises(ValueError, match="Insider"):
        check(cfg)
    cfg["AAA"]["market"] = dict(insiderActivity=dict(complete=True, asOf=day))
    flags["edgarSkippedReason"] = "offline"
    with pytest.raises(ValueError, match="Filing"):
        check(cfg)
    del flags["edgarSkippedReason"]
    with pytest.raises(ValueError, match="Prediction"):
        check(cfg)
    cfg["AAA"]["predictions"] = [dict(id="p1", resolved=True, outcome=False)]
    check(cfg)
    report["alerts"] = [dict(id="INPUT_REVIEW:AAA")]
    with pytest.raises(ValueError, match="inputs"):
        check(cfg)
    monkeypatch.setattr(
        research_inbox, "_read", lambda *a: dict(report, priceBasis="fund_then_snapshot")
    )
    with pytest.raises(ValueError, match="Incomparable"):
        check(cfg)


def test_guarded_publication_checks_input_digest(private_publication, tmp_path):
    git, _, publish = private_publication
    publish([])
    data = tmp_path / "data"
    configs = {s: dict(symbol=s, refresh={}) for s in ("AAA", "BBB")}
    prices = {"AAA": 1.1}
    for sym, cfg in configs.items():
        (data / f"analysis/{sym}.json").write_text(json.dumps(cfg))
    (data / "fund_data.json").write_text(json.dumps(prices))
    alert_file = data / "analysis/alerts.json"
    row = json.loads(alert_file.read_text())
    row.update(
        priceBasis="snapshot", valuationDigest=risk_alerts.valuation_digest(configs, prices, {})
    )
    alert_file.write_text(json.dumps(row))
    git("commit", "-qam", "guarded")
    assert research_inbox._publication("HEAD")[1] == row
    row["priceBasis"] = "unspecified"
    alert_file.write_text(json.dumps(row))
    git("commit", "-qam", "unsupported")
    with pytest.raises(ValueError, match="basis"):
        research_inbox._publication("HEAD")
