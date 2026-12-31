"""Tests for event_scanner (scripts.analysis.event_scanner)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.agents.validate_data_schemas import DEFAULT_SCHEMAS_DIR, validate_file
from scripts.analysis.event_scanner import (
    SEC_USER_AGENT_ENV,
    main,
    scan_edgar_leg,
    scan_review_dates,
    scan_upcoming_earnings,
    tracked_tickers,
)


def _submissions(rows: list[tuple[str, str, str, str]]) -> dict[str, Any]:
    """Canned submissions payload: parallel arrays, one tuple per filing."""
    return {
        "filings": {
            "recent": {
                "form": [r[0] for r in rows],
                "filingDate": [r[1] for r in rows],
                "accessionNumber": [r[2] for r in rows],
                "primaryDocument": [r[3] for r in rows],
            }
        }
    }


class _FakeDownloader:
    """Test double for SecDownloader; canned payload, no network."""

    payload: dict[str, Any] | Exception = {}

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace

    async def close(self) -> None:
        return None

    def normalize_ticker(self, ticker: str) -> str:
        return ticker.upper()

    async def resolve_company(self, ticker: str) -> tuple[str, str, str]:
        return ("0000320193", "Fake Co", "0000320193")

    async def fetch_submissions(self, cik10: str) -> dict[str, Any]:
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


@pytest.fixture
def fake_downloader(monkeypatch: pytest.MonkeyPatch) -> type[_FakeDownloader]:
    monkeypatch.setenv(SEC_USER_AGENT_ENV, "event-scanner-test contact@example.com")
    monkeypatch.setattr("scripts.analysis.event_scanner.SecDownloader", _FakeDownloader)
    return _FakeDownloader


@pytest.fixture
def analysis_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FILINGS_WORKSPACE", str(tmp_path / "ws"))
    data_dir = tmp_path / "analysis"
    data_dir.mkdir()
    return data_dir


def _write_ticker(data_dir: Path, ticker: str, review_date: str | None) -> None:
    entry: dict[str, Any] = {"date": "2026-06-01", "action": "HOLD"}
    if review_date is not None:
        entry["review_date"] = review_date
    config = {"decision_journal": [entry]}
    (data_dir / f"{ticker}.json").write_text(json.dumps(config), encoding="utf-8")


def test_tracked_tickers_excludes_non_ticker_configs(analysis_dir: Path) -> None:
    _write_ticker(analysis_dir, "AAPL", "2027-01-01")
    for name in (
        "index.json",
        "watchlist.json",
        "event_flags.json",
        "risk_policy.json",
        "alerts.json",
        "screener_universe.json",
        "screener_public.json",
        "AAPL.history.json",
    ):
        (analysis_dir / name).write_text(json.dumps({"tickers": []}), encoding="utf-8")
    assert tracked_tickers(analysis_dir) == ["AAPL"]


def test_downloader_import_skips_heavy_tool_stack() -> None:
    code = """
import builtins

real_import = builtins.__import__


def block_heavy_imports(name, *args, **kwargs):
    if name == "pandas" or name.startswith("pandas."):
        raise ModuleNotFoundError("pandas must not be imported by the event scanner")
    if name.startswith("scripts.filings.fins.tools"):
        raise ModuleNotFoundError("the full tool stack must stay out of the downloader import")
    return real_import(name, *args, **kwargs)


builtins.__import__ = block_heavy_imports
from scripts.filings.fins.downloaders.sec_downloader import SecDownloader
assert SecDownloader is not None
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_edgar_form_filtering_and_lookback_boundary(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_downloader.payload = _submissions(
        [
            ("8-K", "2026-06-10", "0000320193-26-000001", "a.htm"),
            ("10-Q", "2026-06-01", "0000320193-26-000002", "b.htm"),
            ("4-K", "2026-06-12", "0000320193-26-000003", "c.htm"),
            ("10-K", "2026-05-31", "0000320193-26-000004", "d.htm"),
        ]
    )
    _write_ticker(analysis_dir, "AAPL", "2027-01-01")
    code = main(["--data-dir", str(analysis_dir), "--as-of", "2026-06-15"])
    captured = capsys.readouterr().out
    assert code == 0
    assert (
        "AAPL 8-K filed 2026-06-10: https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/a.htm"
        in captured
    )
    assert (
        "AAPL 10-Q filed 2026-06-01: https://www.sec.gov/Archives/edgar/data/320193/000032019326000002/b.htm"
        in captured
    )
    assert "4-K" not in captured
    assert "2026-05-31" not in captured


def test_edgar_future_filings_not_flagged(
    fake_downloader: type[_FakeDownloader], analysis_dir: Path
) -> None:
    fake_downloader.payload = _submissions([("8-K", "2026-06-20", "0000320193-26-000001", "a.htm")])
    _write_ticker(analysis_dir, "AAPL", "2027-01-01")
    flags = scan_edgar_leg(
        ["AAPL"], analysis_dir / "ws", pytest.importorskip("datetime").date(2026, 6, 15), 14
    )
    assert flags == []


def test_edgar_skips_non_sec_tickers(
    monkeypatch: pytest.MonkeyPatch,
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(SEC_USER_AGENT_ENV, "event-scanner-test contact@example.com")

    class _ExplodingDownloader:
        def __init__(self, workspace: Path) -> None:
            raise AssertionError("downloader must not be constructed for skipped tickers")

    monkeypatch.setattr("scripts.analysis.event_scanner.SecDownloader", _ExplodingDownloader)
    flags = scan_edgar_leg(
        ["VT"], analysis_dir / "ws", pytest.importorskip("datetime").date(2026, 6, 15), 14
    )
    assert flags == []
    assert capsys.readouterr().err == ""


def test_review_dates_past_soon_future(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(SEC_USER_AGENT_ENV, raising=False)
    _write_ticker(analysis_dir, "PAST", "2026-06-01")
    _write_ticker(analysis_dir, "SOON", "2026-06-20")
    _write_ticker(analysis_dir, "FUTURE", "2026-08-01")

    code = main(["--data-dir", str(analysis_dir), "--as-of", "2026-06-15"])
    out = capsys.readouterr().out
    assert code == 0
    assert "PAST review_date 2026-06-01 (14 days past)" in out
    assert "SOON review_date 2026-06-20 (due in 5 days)" in out
    assert "FUTURE" not in out


def test_fail_open_on_downloader_runtime_error(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_downloader.payload = RuntimeError("EDGAR unreachable")
    _write_ticker(analysis_dir, "AAPL", "2027-01-01")

    flags = scan_edgar_leg(
        ["AAPL"], analysis_dir / "ws", pytest.importorskip("datetime").date(2026, 6, 15), 14
    )
    assert flags == []
    assert "Warning: EDGAR leg failed for AAPL: EDGAR unreachable" in capsys.readouterr().err


def test_reviewed_filings_are_acknowledged_individually(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_downloader.payload = _submissions(
        [
            ("8-K", "2026-06-10", "0000320193-26-000001", "a.htm"),
            ("10-Q", "2026-06-11", "0000320193-26-000002", "b.htm"),
        ]
    )
    reviewed_url = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/a.htm"
    unreviewed_url = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000002/b.htm"
    config = {
        "decision_journal": [{"date": "2026-06-01", "review_date": "2027-01-01"}],
        "reviewed_filings": [
            {"url": reviewed_url, "reviewed_date": "2026-06-12"},
            {"url": unreviewed_url},
        ],
    }
    config_path = analysis_dir / "AAPL.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")

    args = ["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--fail-on-flag"]
    assert main(args) == 1
    out = capsys.readouterr().out
    assert reviewed_url not in out
    assert unreviewed_url in out
    assert "Summary: 1 event flag(s) found across 1 ticker(s)." in out

    config["reviewed_filings"][1]["reviewed_date"] = "2026-06-13"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    assert main(args) == 0
    assert "Summary: 0 event flags found." in capsys.readouterr().out

    config_path.write_text("[]", encoding="utf-8")
    assert main(args) == 1
    assert unreviewed_url in capsys.readouterr().out


def test_edgar_skipped_without_user_agent(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(SEC_USER_AGENT_ENV, raising=False)
    _write_ticker(analysis_dir, "AAPL", "2027-01-01")

    flags = scan_edgar_leg(
        ["AAPL"], analysis_dir / "ws", pytest.importorskip("datetime").date(2026, 6, 15), 14
    )
    assert flags == []
    assert f"Warning: {SEC_USER_AGENT_ENV} unset" in capsys.readouterr().err


def test_main_fail_on_flag_exit_codes(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_downloader.payload = _submissions([])
    _write_ticker(analysis_dir, "AAPL", "2026-06-01")

    code = main(["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--fail-on-flag"])
    assert code == 1
    out = capsys.readouterr().out
    assert "Summary: 1 event flag(s) found across 1 ticker(s)." in out

    code = main(["--data-dir", str(analysis_dir), "--as-of", "2026-06-15"])
    assert code == 0

    _write_ticker(analysis_dir, "AAPL", "2027-01-01")
    code = main(["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--fail-on-flag"])
    assert code == 0
    assert "Summary: 0 event flags found." in capsys.readouterr().out


def test_malformed_review_date_warns(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_downloader.payload = _submissions([])
    _write_ticker(analysis_dir, "AAPL", "not-a-date")
    flags = scan_review_dates(
        analysis_dir, ["AAPL"], pytest.importorskip("datetime").date(2026, 6, 15), 14
    )
    assert flags == []
    assert (
        "Warning: malformed review_date in AAPL decision_journal: not-a-date"
        in capsys.readouterr().err
    )


def test_json_out_dump(
    fake_downloader: type[_FakeDownloader], analysis_dir: Path, tmp_path: Path
) -> None:
    fake_downloader.payload = _submissions([("8-K", "2026-06-10", "0000320193-26-000001", "a.htm")])
    _write_ticker(analysis_dir, "AAPL", "2026-06-20")
    out_path = tmp_path / "event_flags.json"
    code = main(
        ["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--json-out", str(out_path)]
    )
    assert code == 0
    dumped = json.loads(out_path.read_text(encoding="utf-8"))
    assert isinstance(dumped["generatedAt"], str) and dumped["generatedAt"]
    filing = dumped["flags"][0]
    assert filing == {
        "ticker": "AAPL",
        "kind": "filing",
        "form": "8-K",
        "date": "2026-06-10",
        "url": "https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/a.htm",
    }
    review = dumped["flags"][1]
    assert review == {"ticker": "AAPL", "kind": "review-date", "date": "2026-06-20"}
    assert dumped["errors"] == []
    assert dumped["edgarCheckedCount"] == 1
    assert "edgarSkippedReason" not in dumped
    assert validate_file(DEFAULT_SCHEMAS_DIR / "event_flags.schema.json", out_path) == []


def test_json_out_records_edgar_errors_and_skipped_reason(
    fake_downloader: type[_FakeDownloader],
    analysis_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_ticker(analysis_dir, "AAPL", "2027-01-01")
    _write_ticker(analysis_dir, "VT", "2027-01-01")
    fake_downloader.payload = RuntimeError("EDGAR HTTP 503")
    out_path = tmp_path / "event_flags.json"

    code = main(
        ["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--json-out", str(out_path)]
    )
    assert code == 0
    dumped = json.loads(out_path.read_text(encoding="utf-8"))
    assert dumped["errors"] == [{"ticker": "AAPL", "error": "EDGAR HTTP 503"}]
    assert dumped["edgarCheckedCount"] == 1
    assert "edgarSkippedReason" not in dumped

    monkeypatch.delenv(SEC_USER_AGENT_ENV, raising=False)
    code = main(
        ["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--json-out", str(out_path)]
    )
    assert code == 0
    skipped = json.loads(out_path.read_text(encoding="utf-8"))
    assert skipped["errors"] == []
    assert skipped["edgarCheckedCount"] == 1
    assert skipped["edgarSkippedReason"] == f"{SEC_USER_AGENT_ENV} unset"


def test_scan_upcoming_earnings_window_and_contract(
    fake_downloader: type[_FakeDownloader], analysis_dir: Path, tmp_path: Path
) -> None:
    import datetime as dt

    fake_downloader.payload = _submissions([])
    (analysis_dir / "SOON.json").write_text(
        json.dumps({"market": {"nextEarningsDate": "2026-06-20"}}),
        encoding="utf-8",
    )
    (analysis_dir / "LATER.json").write_text(
        json.dumps({"market": {"nextEarningsDate": "2026-08-15"}}),
        encoding="utf-8",
    )
    (analysis_dir / "PAST.json").write_text(
        json.dumps({"market": {"nextEarningsDate": "2026-06-01"}}),
        encoding="utf-8",
    )
    flags = scan_upcoming_earnings(
        analysis_dir, ["SOON", "LATER", "PAST"], dt.date(2026, 6, 15), warn_days=14
    )
    assert flags == [
        {
            "ticker": "SOON",
            "type": "earnings_upcoming",
            "earnings_date": "2026-06-20",
            "days_until": 5,
        }
    ]
    out_path = tmp_path / "event_flags.json"
    code = main(
        ["--data-dir", str(analysis_dir), "--as-of", "2026-06-15", "--json-out", str(out_path)]
    )
    assert code == 0
    dumped = json.loads(out_path.read_text(encoding="utf-8"))
    assert {
        "ticker": "SOON",
        "kind": "earnings_upcoming",
        "date": "2026-06-20",
        "daysUntil": 5,
    } in dumped["flags"]
    assert validate_file(DEFAULT_SCHEMAS_DIR / "event_flags.schema.json", out_path) == []


def test_scan_edgar_leg_flags_20f_and_6k(
    fake_downloader: type[_FakeDownloader], analysis_dir: Path
) -> None:
    import datetime as dt

    fake_downloader.payload = _submissions(
        [
            ("20-F", "2026-06-10", "0001111111-26-000001", "pdd-20f.htm"),
            ("6-K", "2026-06-12", "0001111111-26-000002", "pdd-6k.htm"),
            ("4", "2026-06-12", "0001111111-26-000003", "insider.xml"),
        ]
    )
    flags = scan_edgar_leg(["PDD"], analysis_dir, dt.date(2026, 6, 15), lookback_days=14)
    assert [(f["form"], f["filing_date"]) for f in flags] == [
        ("20-F", "2026-06-10"),
        ("6-K", "2026-06-12"),
    ]


@pytest.mark.parametrize("original", ["8-K", "6-K"])
def test_current_report_amendments_are_separate_reviews(
    fake_downloader: type[_FakeDownloader], analysis_dir: Path, tmp_path: Path, original: str
) -> None:
    from datetime import date

    from scripts.analysis import monitor_reviews, risk_alerts

    amendment = original + "/A"
    fake_downloader.payload = _submissions(
        [
            (original, "2026-06-01", "0000320193-26-000001", "a.htm"),
            (amendment, "2026-06-15", "0000320193-26-000002", "b.htm"),
            (amendment, "2026-06-15", "0000320193-26-000003", "c.htm"),
            (amendment, "2026-05-31", "0000320193-26-000004", "old.htm"),
            (amendment, "2026-06-16", "0000320193-26-000005", "future.htm"),
            ("4/A", "2026-06-15", "0000320193-26-000006", "other.htm"),
        ]
    )
    output = tmp_path / "flags.json"
    today = date(2026, 6, 15)

    def scan(reviewed: list[str]) -> list[dict[str, Any]]:
        config = {
            "reviewed_filings": [{"url": url, "reviewed_date": str(today)} for url in reviewed]
        }
        (analysis_dir / "AAPL.json").write_text(json.dumps(config), encoding="utf-8")
        assert (
            main(
                ["--data-dir", str(analysis_dir), "--as-of", str(today), "--json-out", str(output)]
            )
            == 0
        )
        report = json.loads(output.read_text(encoding="utf-8"))
        assert report["errors"] == []
        alerts, _ = risk_alerts.evaluate_event_and_edgar_alerts(report, {}, {}, today)
        return alerts

    alerts = scan([])
    assert len(alerts) == 3
    assert alerts[0]["id"] == f"FILING:AAPL:2026-06-01:{original}"
    first, second = alerts[1:]
    assert first["id"] != second["id"]
    assert amendment in first["title"] and first["detail"].endswith("/b.htm")
    assert second["detail"].endswith("/c.htm")
    receipt = {"status": "VERIFIED_FIXED", "checked": str(today), "pr": 1}
    assert monitor_reviews.valid(first["id"], receipt, today)

    urls = [a["detail"].split()[-1] for a in alerts]
    assert scan(urls[:1]) == [first, second]
    assert scan(urls[:2]) == [second]
    assert scan(urls) == []


def test_two_reviewed_december_filings_leave_the_next_accession_open(
    fake_downloader: type[_FakeDownloader], analysis_dir: Path, tmp_path: Path
) -> None:

    fake_downloader.payload = _submissions(
        [
            ("8-K", "2026-12-28", "0000320193-26-000001", "report.htm"),
            ("8-K", "2026-12-29", "0000320193-26-000002", "report.htm"),
            ("8-K/A", "2026-12-31", "0000320193-26-000003", "report.htm"),
        ]
    )
    prefix = "https://www.sec.gov/Archives/edgar/data/320193/00003201932600000"
    records = [
        dict(url=f"{prefix}{i}/report.htm", reviewed_date="2026-12-31", note="Item reviewed")
        for i in (1, 2)
    ]
    (analysis_dir / "AAPL.json").write_text(json.dumps(dict(reviewed_filings=records)))
    output = tmp_path / "flags.json"
    assert (
        main(["--data-dir", str(analysis_dir), "--as-of", "2026-12-31", "--json-out", str(output)])
        == 0
    )
    result = json.loads(output.read_text())
    assert not result["errors"]
    assert [f["form"] for f in result["flags"]] == ["8-K/A"]
    assert prefix + "3/report.htm" in json.dumps(result["flags"])
