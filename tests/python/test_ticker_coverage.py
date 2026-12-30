"""Registration is independent of existing history, the index and private replay inputs."""

import json
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from scripts.analysis.ticker_coverage import check


def write(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "data/analysis"
    write(folder.parent / "holdings_details.json", {})
    write(folder / "watchlist.json", dict(tickers=["NEW.A"]))
    write(tmp_path / "valuation/replay_policy.json", {})
    write(tmp_path / "valuation/assumptions/NEW.A.json", dict(symbol="NEW.A"))
    write(
        tmp_path / "valuation/evidence/NEW.A.jsonl",
        dict(
            date="2025-01-01",
            claim="claim",
            source_url="https://example.org",
            direction="neutral",
            strength=0.5,
        ),
    )
    (tmp_path / "docs/thesis").mkdir(parents=True)
    (tmp_path / "docs/thesis/NEW.A.md").write_text("Research")
    write(folder / "NEW.A.json", dict(symbol="NEW.A", position=dict(shares=0), market=dict(eps=-1)))
    write(
        folder / "NEW.A.history.json",
        dict(
            symbol="NEW.A",
            priceBasisVerified=True,
            priceBasis="rawClose",
            daily=dict(bars=[dict(d="2025-01-02", c=10)]),
            valuationHistory=[dict(d="2025-01-02")],
        ),
    )
    write(
        folder / "index.json",
        dict(
            tickers=[
                dict(
                    symbol="NEW.A",
                    path="../data/analysis/NEW.A.json",
                    historyPath="../data/analysis/NEW.A.history.json",
                )
            ]
        ),
    )
    write(
        folder / "replay/NEW.A.json",
        dict(
            symbol="NEW.A",
            asOf="2025-01-02",
            anchor=10,
            weeks=[["2024-12-27", 9]],
            rows=[dict(d="2025-01-01", source="thin", strongBuy=5, buy=7, fair=10, sell=12)],
        ),
    )
    return folder


def test_watch_to_holding_and_private_advisories(tmp_path, folder, capsys):
    assert check(tmp_path) == 0
    assert "EPS=n/a manual=0 replay=THIN" in capsys.readouterr().out
    write(folder.parent / "holdings_details.json", {"NEW.A": dict(shares="2.50")})
    assert check(tmp_path) == 1
    write(
        folder / "NEW.A.json",
        dict(
            symbol="NEW.A",
            position=dict(shares=2.5),
            predictions=[dict(id="checkpoint:annual"), dict(id="manual")],
        ),
    )
    write(tmp_path / ".agents/state/watchlist_news/sources.json", {"NEW.A": dict(ir=["PRIVATE"])})
    assert check(tmp_path) == 0
    write(folder / "watchlist.json", dict(tickers=[]))
    assert check(tmp_path) == 0
    report = capsys.readouterr().out
    assert "+ -  EPS=yes manual=1" in report and "PRIVATE" not in report


def test_missing_requires_explicit_reason_and_no_output(tmp_path, folder, capsys):
    write(tmp_path / "valuation/replay_policy.json", {"NEW.A": dict(unavailable="New listing")})
    assert check(tmp_path) == 1
    (folder / "replay/NEW.A.json").unlink()
    assert check(tmp_path) == 0
    assert "UNAVAILABLE (New listing)" in capsys.readouterr().out
    write(tmp_path / "valuation/replay_policy.json", {})
    assert check(tmp_path) == 1
    assert "MISSING" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("file", "data", "message"),
    [
        ("data/analysis/watchlist.json", dict(tickers=["../bad"]), "invalid ticker"),
        ("data/analysis/watchlist.json", dict(tickers=["NEW.A", "NEW.A"]), "duplicate"),
        ("data/analysis/watchlist.json", dict(tickers="AB"), "invalid watchlist"),
        ("data/holdings_details.json", {"NEW.A": dict(shares="nan")}, "invalid shares"),
        (
            "data/analysis/NEW.A.json",
            dict(symbol="NEW.A", position=dict(shares=1)),
            "position shares",
        ),
        (
            "data/analysis/NEW.A.history.json",
            dict(symbol="NEW.A", daily=dict(bars=[])),
            "daily bars",
        ),
        ("data/analysis/index.json", dict(tickers=[]), "missing index"),
        (
            "data/analysis/index.json",
            dict(tickers=[dict(symbol="NEW.A")] * 2),
            "duplicate or orphan",
        ),
        ("data/analysis/index.json", dict(tickers=[dict(symbol="NEW.A")]), "wrong index paths"),
        ("data/analysis/replay/OLD.A.json", {}, "orphan replay"),
        ("data/analysis/OLD.A.history.json", {}, "orphan analysis"),
        ("valuation/assumptions/NEW.A.json", dict(symbol="NEW"), "assumptions symbol"),
        ("valuation/evidence/NEW.A.jsonl", {}, "active evidence"),
        ("valuation/replay_policy.json", {"OLD": dict(method="fund")}, "orphan replay policy"),
        ("valuation/replay_policy.json", {"NEW.A": dict(method="etf")}, "invalid replay method"),
        ("valuation/replay_policy.json", {"NEW.A": dict(unavailable=" ")}, "missing replay reason"),
        ("valuation/replay_policy.json", {"NEW.A": dict(typo="x")}, "invalid replay policy"),
        ("valuation/replay_policy.json", [], "expected object"),
    ],
)
def test_registration_errors(tmp_path, folder, capsys, file, data, message):
    write(tmp_path / file, data)
    assert check(tmp_path) == 1
    assert message in capsys.readouterr().out


@pytest.mark.parametrize(
    "change",
    [
        dict(symbol="NEW"),
        dict(asOf="2025-01-01"),
        dict(anchor=10.001),
        dict(anchor=False),
        dict(weeks=None),
        dict(weeks=[["2025-01-03", 10]]),
        dict(rows=[]),
        dict(asOf="20250102"),
        dict(private="unexpected"),
        dict(row=dict(source="fund")),
        dict(row=dict(fair=7)),
        dict(row=dict(strongBuy=-1)),
        dict(row=dict(d="2025-01-03")),
        dict(row=dict(d="2025-01-02")),
    ],
)
def test_unusable_replay_fails(tmp_path, folder, capsys, change):
    path = folder / "replay/NEW.A.json"
    series = json.loads(path.read_text())
    if "row" in change:
        series["rows"][0].update(change["row"])
    else:
        series.update(change)
    write(path, series)
    assert check(tmp_path) == 1
    assert "STALE" in capsys.readouterr().out


def test_first_interval_opens_after_snapshot_day(tmp_path, folder, capsys):
    history = folder / "NEW.A.history.json"
    write(history, dict(json.loads(history.read_text()), valuationHistory=[]))
    path = folder / "replay/NEW.A.json"
    series = json.loads(path.read_text())
    series["rows"][0].update(d=series["asOf"], source="consensus")
    write(path, series)
    with patch("scripts.analysis.replay_coverage.datetime") as clock:
        clock.now.return_value = datetime(2025, 1, 2, 23, 59, tzinfo=timezone.utc)
        assert check(tmp_path) == 1
        assert "STALE" in capsys.readouterr().out
        clock.now.return_value = datetime(2025, 1, 3, tzinfo=timezone.utc)
        assert check(tmp_path) == 0
        assert "READY" in capsys.readouterr().out


def test_ready_with_tolerance_requires_verified_raw_close(tmp_path, folder, capsys):
    path = folder / "replay/NEW.A.json"
    series = json.loads(path.read_text())
    series["rows"][0]["source"] = "filed"
    series["anchor"] = 10.00009
    write(path, series)
    assert check(tmp_path) == 0
    assert "READY" in capsys.readouterr().out
    history = folder / "NEW.A.history.json"
    write(history, dict(json.loads(history.read_text()), priceBasisVerified=False))
    assert check(tmp_path) == 1
    (tmp_path / "docs/thesis/NEW.A.md").write_text("")
    assert check(tmp_path) == 1
    assert "empty thesis" in capsys.readouterr().out
