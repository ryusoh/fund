import argparse
from unittest.mock import MagicMock, patch

from scripts.commands.forex import _run, add_parser


def test_run():
    args = argparse.Namespace()
    with patch("scripts.data.fetch_forex.fetch_forex_data", return_value=True) as mock_fetch:
        with patch("builtins.print") as mock_print:
            _run(args)
            mock_fetch.assert_called_once()
            mock_print.assert_called_once_with("Forex data updated successfully")


def test_add_parser():
    subparsers = MagicMock()
    mock_parser = MagicMock()
    subparsers.add_parser.return_value = mock_parser

    add_parser(subparsers)

    subparsers.add_parser.assert_called_once_with("forex", help="Update forex exchange rates")
    mock_parser.set_defaults.assert_called_once_with(func=_run)


def test_cli_incomplete_batch_exits_unsuccessfully_and_preserves_files(
    tmp_path, monkeypatch, capsys
):
    import pandas as pd
    import pytest

    from scripts import cli
    from scripts.data import fetch_forex as fx

    snapshot = tmp_path / "fx.json"
    history = tmp_path / "rates.csv"
    snapshot.write_text('{"base":"USD","rates":{"USD":1,"JPY":150}}')
    history.write_text("date,USD,JPY\n2026-01-01,1,150\n")
    original = (snapshot.read_bytes(), history.read_bytes())
    monkeypatch.setattr(fx, "FX_DATA_FILE", str(snapshot))
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(history))
    monkeypatch.setattr(fx.yf, "download", lambda *args, **kwargs: pd.DataFrame())
    monkeypatch.setattr("sys.argv", ["fund", "forex"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code != 0
    output = capsys.readouterr().out
    assert "Incomplete FX" in output
    assert "successfully" not in output
    assert (snapshot.read_bytes(), history.read_bytes()) == original


def test_cli_handles_provider_exception(monkeypatch, capsys):
    import pytest

    from scripts import cli

    monkeypatch.setattr("sys.argv", ["fund", "forex"])
    with (
        patch(
            "scripts.data.fetch_forex.fetch_forex_data", side_effect=ValueError("provider error")
        ),
        pytest.raises(SystemExit) as error,
    ):
        cli.main()
    assert error.value.code == 1
    assert "provider error" in capsys.readouterr().out
