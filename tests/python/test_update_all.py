"""Run update-all against an isolated, one-session-behind ledger."""

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from unittest.mock import patch

import pandas as pd
import pytest

from scripts.commands import update_all
from scripts.data import update_fund_data as fund
from scripts.pnl import update_daily_pnl as pnl
from scripts.twrr import financial_release as gate


def test_update_all_rebuilds_lagging_ledger_before_success(tmp_path, monkeypatch, capsys):
    root = update_all.ROOT
    data = tmp_path / "data"
    shutil.copytree(root / "data", data)
    shutil.copytree(
        root / "scripts", tmp_path / "scripts", ignore=shutil.ignore_patterns("__pycache__")
    )
    # Replay the captured price history without network fetches or chart rendering.
    makefile = (root / "Makefile").read_text()
    (tmp_path / "Makefile").write_text(
        makefile + f"\nPYTHON_BIN := {sys.executable}\n"
        "TWRR_STEPS := $(filter %step04_compute_holdings.py %step05_cashflows.py "
        "%step06_compute_twrr.py %update_daily_pnl.py,$(TWRR_STEPS))\n"
    )
    monkeypatch.setenv("TWRR_OFFLINE", "1")
    monkeypatch.setattr(update_all, "ROOT", tmp_path)
    monkeypatch.setattr(pnl, "DATA", data)
    monkeypatch.setattr(gate, "DATA", data)
    monkeypatch.setattr("scripts.data.fetch_forex.fetch_forex_data", lambda: True)
    monkeypatch.setattr("scripts.analysis.screener.run_screener", lambda **kw: {})

    expected = gate.read(gate.MANIFEST)
    session = expected["session"]
    prices = gate.read("fund_data.json")
    evidence = gate.read(gate.SOURCES)
    # The price writer timestamps the whole batch once. A fixed evening time
    # can be in the future when CI replays a release just after market close.
    observed = datetime.fromisoformat(next(iter(evidence.values()))["retrievedAt"])
    monkeypatch.setattr(fund, "DEFAULT_OUTPUT_PATH", data / "fund_data.json")
    monkeypatch.setattr(fund, "completed_session", lambda now: session)

    def fetch(tickers, *, sources):
        sources.update({ticker: evidence[ticker]["provider"] for ticker in tickers})
        return prices

    monkeypatch.setattr(fund, "get_prices", fetch)
    for name in ("daily_market_value", "daily_cash_flow", "twrr_series"):
        path = data / f"{name}.parquet"
        series = pd.read_parquet(path)
        series.loc[series.index < session].to_parquet(path)
    pnl.main()
    calendar = data / "historical_portfolio_values.csv"
    assert pd.read_csv(calendar).date.iloc[-1] < session
    (data / gate.MANIFEST).unlink()

    with patch.object(fund, "datetime") as clock:
        clock.now.return_value = observed
        update_all._run(argparse.Namespace())

    assert pd.read_csv(calendar).date.iloc[-1] == expected["through"]
    assert gate.read(gate.SOURCES) == evidence
    assert gate.read(gate.MANIFEST)["session"] == session
    assert gate.SOURCES in gate.read(gate.MANIFEST)["inputs"]
    assert "All updates completed." in capsys.readouterr().out


@pytest.mark.parametrize("failure", ["refresh", "verify"])
def test_update_all_refuses_incomplete_release(failure, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(update_all, "ROOT", tmp_path)
    with (
        patch("scripts.data.fetch_forex.fetch_forex_data", return_value=True),
        patch("scripts.data.update_fund_data.main"),
        patch("scripts.analysis.screener.run_screener", return_value={}),
        patch("scripts.commands.update_all.subprocess.run") as refresh,
        patch("scripts.twrr.financial_release.run") as verify,
    ):
        if failure == "refresh":
            refresh.side_effect = subprocess.CalledProcessError(1, "make")
        else:
            verify.side_effect = ValueError("Stale closing session")
        with pytest.raises(SystemExit, match="Financial updates incomplete"):
            update_all._run(argparse.Namespace())
        if failure == "refresh":
            verify.assert_not_called()
        else:
            verify.assert_called_once_with(live=True)
    output = capsys.readouterr().out
    assert "Daily P&L update failed" in output
    assert "Daily P&L updated" not in output
    assert "All updates completed." not in output
