"""Regression tests for the read-only Treasury monitor."""

import json
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from scripts.analysis import rate_sensitivity as monitor

DAY = date(2026, 12, 25)
HEADER = "Date,3 Mo,10 Yr,20 Yr\n"
CSV = HEADER + "12/24/2026,4.46,5.04,5.46\n12/23/2026,4.45,5.03,5.44\n"
RATES = dict(cash=0.04, ten=0.0496, twenty=0.0546)


def config() -> monitor.Row:
    return {
        "symbol": "ANET",
        "model": {"preferences": {"horizon": 7, "kellyScale": 0.35}},
        "market": {
            "marketDataUpdatedAt": "2026-12-24T10:10:10Z",
            "price": 235.2,
            "eps": 4.04,
            "currency": "USD",
            "volatility": 0.6019,
        },
        "scenarios": [
            {"id": name, "prob": prob, "growth": {"epsCagr": growth}, "valuation": {"exitPe": pe}}
            for name, prob, growth, pe in (
                ("bull", 0.2, 0.24, 35),
                ("base", 0.6, 0.21, 30),
                ("bear", 0.2, 0.04, 22),
            )
        ],
    }


def test_dated_rates(tmp_path: Path) -> None:
    source = tmp_path / "yields.csv"
    source.write_text(CSV + "12/25/2026,NaN,5,6\n12/26/2026,5,6,7\ninvalid,,,,\n12/25/2026,2,,3\n")
    rates = monitor.load_rates(DAY, source)
    assert rates["date"] == "2026-12-24"
    assert rates["ten"] == pytest.approx(0.0504)
    assert rates["changeBp"] == dict(cash=1, ten=1, twenty=2)
    with pytest.raises(ValueError):
        monitor.load_rates(DAY + timedelta(days=6), source)


def test_new_year_and_outage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    request = Mock(
        side_effect=[
            requests.Timeout(),
            Mock(text=HEADER + "12/31/2026,4,5,6\n"),
            requests.Timeout(),
            Mock(text=CSV),
        ]
    )
    monkeypatch.setattr(requests, "get", request)
    assert monitor.load_rates(date(2027, 1, 1), None)["cash"] == 0.04
    assert "2026/all" in request.call_args.args[0]
    failed = monitor.build(DAY, None, tmp_path)
    assert "unavailable" in monitor.summary(failed)
    assert "symbols" not in failed
    assert monitor.load_rates(DAY, None)["previousDate"] == "2026-12-23"


def test_quoted_curve_and_break_even() -> None:
    curve = monitor.ticker(config(), RATES, DAY)["curve"]
    assert curve["reference"] == curve["market"]
    assert curve["market"]["fair"] == 247.88
    assert curve["market"]["kelly"] == pytest.approx(0.0148, abs=0.00005)
    assert curve["market"]["cagr"] == pytest.approx(0.073, abs=0.00005)
    prices = [s["fair"] for s in curve["parallel"]]
    assert prices == sorted(prices, reverse=True)
    assert prices[0] == pytest.approx(295.87, abs=0.02)
    assert prices[-1] == pytest.approx(214.95, abs=0.02)
    assert curve["breakEvenBp"] == pytest.approx(34.5, abs=0.2)
    inputs = monitor.model._extract_model_inputs(config(), 235.2)
    points = monitor.exits(0.0496, curve["breakEvenBp"], 235.2)
    assert monitor.metrics(points, inputs)["fair"] == pytest.approx(235.2, abs=0.03)
    assert monitor.breakeven(0.0496, dict(inputs, price=10)) is None
    with pytest.raises(ValueError, match="spread"):
        monitor.operating_multiple(0.0496, -600, 0.57, (0.036,) * 5)


def test_isolated_shocks_and_immutable_inputs() -> None:
    cfg = config()
    original = deepcopy(cfg)
    base = monitor.ticker(cfg, RATES, DAY)
    short = monitor.ticker(cfg, dict(RATES, cash=0.0435), DAY)
    long = monitor.ticker(cfg, dict(RATES, ten=0.0531), DAY)
    assert short["dailyKelly"] < base["base"]["kelly"]
    assert short["curve"]["market"]["fair"] == base["curve"]["market"]["fair"]
    assert base["base"] == short["base"] == long["base"]
    assert long["curve"]["market"]["fair"] == pytest.approx(247.70, abs=0.02)
    assert long["curve"]["reference"] == base["curve"]["reference"]
    assert monitor.ticker(cfg, dict(RATES, twenty=0.06), DAY) == base
    assert cfg == original
    ordinary = monitor.ticker(dict(cfg, symbol="OTHER"), RATES, DAY)
    assert "curve" not in ordinary
    for point in ordinary["benchmarkStress"]:
        expected = base["base"]["fair"] * (1.065 / (1.065 + point["bp"] / 10000)) ** 7
        assert point["fair"] == pytest.approx(expected, abs=0.02)


def test_ineligible_tickers() -> None:
    cfg = config()
    assert "error" in monitor.ticker(cfg, RATES, DAY + timedelta(days=5))
    assert "error" in monitor.ticker(cfg, RATES, DAY - timedelta(days=2))
    assert "error" in monitor.ticker(dict(cfg, scenarios=[]), RATES, DAY)
    cfg["belief_state"] = {"thesis_intact_probability": 0.1}
    assert "error" in monitor.ticker(cfg, RATES, DAY)


def test_held_first_preserves_index_order_and_excludes_closed_theses() -> None:
    watch = monitor.ticker(dict(config(), symbol="AAA", position={"shares": 0}), RATES, DAY)
    held = monitor.ticker(dict(config(), symbol="ZZZ", position={"shares": 0.25}), RATES, DAY)
    assert held["held"] and not watch["held"]
    symbols = {
        "AAA": watch,
        "ZZZ": held,
        "CCC": {"error": "Thesis gate closed"},
        "BBB": watch,
        "MMM": held,
    }
    text = monitor.summary(dict(rates=dict(RATES, date=DAY.isoformat()), symbols=symbols))
    assert [line.split("|")[1] for line in text.splitlines() if line.startswith("|")][2:] == [
        "ZZZ",
        "MMM",
        "AAA",
        "BBB",
    ]
    assert text.index("|BBB|") < text.index("**CCC**")


def test_workflow_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "treasury.csv"
    result = tmp_path / "report.json"
    summary = tmp_path / "summary.md"
    today = monitor.datetime.now(monitor.timezone.utc).date()
    src.write_text(HEADER + today.strftime("%m/%d/%Y") + ",4,5,6\n")
    (tmp_path / "index.json").write_text('{"tickers":[{"symbol":"BAD"},{"symbol":"ANET"}]}')
    cfg = config()
    cfg["market"]["marketDataUpdatedAt"] = today.isoformat()
    (tmp_path / "ANET.json").write_text(json.dumps(cfg))
    (tmp_path / "BAD.json").write_text(json.dumps(cfg))
    monkeypatch.setattr(monitor.model, "DEFAULT_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        "sys.argv", ["rates", "--csv", str(src), "--output", str(result), "--summary", str(summary)]
    )
    monitor.main()
    assert "error" in json.loads(result.read_text())["symbols"]["BAD"]
    assert summary.read_text().index("|ANET|") < summary.read_text().index("**BAD**")
    assert "Break-even" in summary.read_text()
    assert "247.88" in summary.read_text()
    assert json.loads((tmp_path / "ANET.json").read_text()) == cfg
