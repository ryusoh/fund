"""Regression tests for automatic valuation and Treasury sensitivity."""

import json
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from scripts.analysis import rate_sensitivity as monitor
from scripts.analysis import sync_configs as sync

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
                ("bull", 0.2, 0, 598.30 / 4.04),
                ("base", 0.6, 0, 400.93 / 4.04),
                ("bear", 0.2, 0, 124.91 / 4.04),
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
    row = monitor.ticker(config(), RATES, DAY)
    curve = row["curve"]
    assert row["fundamental"] == row["marketAdjusted"]
    assert row["marketAdjusted"]["fair"] == 247.88
    assert row["marketAdjusted"]["kelly"] == pytest.approx(0.019934, abs=0.000001)
    assert row["marketAdjusted"]["cagr"] == pytest.approx(0.073, abs=0.00005)
    prices = [s["fair"] for s in curve["parallel"]]
    assert prices == sorted(prices, reverse=True)
    assert prices[0] == pytest.approx(295.87, abs=0.02)
    assert prices[-1] == pytest.approx(214.95, abs=0.02)
    assert curve["breakEvenBp"] == pytest.approx(34.5, abs=0.2)
    inputs = monitor.model._extract_model_inputs(config(), 235.2)
    cases = monitor.model._build_scenario_outcomes(config(), 4.04, 235.2, 7, 0)
    assert cases
    points = monitor.exits(cases, 0.0496, curve["breakEvenBp"], 235.2)
    assert monitor.metrics(points, inputs)["fair"] == pytest.approx(235.2, abs=0.03)
    assert monitor.breakeven(cases, 0.0496, dict(inputs, price=10)) is None
    with pytest.raises(ValueError, match="spread"):
        monitor.operating_multiple(0.0496, -600, 0.57, (0.036,) * 5)


def test_isolated_shocks_and_immutable_inputs() -> None:
    cfg = config()
    original = deepcopy(cfg)
    base = monitor.ticker(cfg, RATES, DAY)
    short = monitor.ticker(cfg, dict(RATES, cash=0.0435), DAY)
    long = monitor.ticker(cfg, dict(RATES, ten=0.0531), DAY)
    assert short["marketAdjusted"]["kelly"] < base["fundamental"]["kelly"]
    assert short["marketAdjusted"]["fair"] == base["marketAdjusted"]["fair"]
    assert base["fundamental"] == short["fundamental"] == long["fundamental"]
    assert long["marketAdjusted"]["fair"] == pytest.approx(247.70, abs=0.02)
    assert long["marketAdjusted"]["kelly"] < base["marketAdjusted"]["kelly"]
    assert monitor.ticker(cfg, dict(RATES, twenty=0.06), DAY) == base
    assert cfg == original
    ordinary = monitor.ticker(dict(cfg, symbol="OTHER"), RATES, DAY)
    assert "curve" not in ordinary
    for point in ordinary["benchmarkStress"]:
        expected = base["fundamental"]["fair"] * (1.065 / (1.065 + point["bp"] / 10000)) ** 7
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
    monkeypatch.setattr(monitor.refs, "curve_inputs", lambda *a: monitor.refs.REFERENCE)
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


def test_curve_uses_approved_exits_and_probabilities() -> None:
    cfg = config()
    cfg["scenarios"].reverse()
    cfg["scenarios"][0]["prob"] = 0.3
    cfg["scenarios"][1]["prob"] = 0.5
    cfg["scenarios"][2]["valuation"]["exitPe"] = 120
    row = monitor.ticker(cfg, RATES, DAY)
    assert row["fundamental"] == row["marketAdjusted"]
    assert row["fundamental"]["fair"] == round(
        (0.3 * 124.91 + 0.5 * 400.93 + 0.2 * 120 * 4.04) / 1.065**7, 2
    )
    cfg["scenarios"][0]["id"] = "new"
    assert "Incompatible" in monitor.ticker(cfg, RATES, DAY)["error"]
    assert "error" in monitor.ticker(
        dict(config(), market=dict(config()["market"], currency="CAD")), RATES, DAY
    )


def test_daily_sync_and_scoped_refresh(sync_sandbox: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    today = monitor.datetime.now(monitor.timezone.utc).date()
    monkeypatch.setattr(monitor.refs, "curve_inputs", lambda *a: monitor.refs.REFERENCE)
    rates = Mock(return_value=dict(RATES, date=today.isoformat(), source="CSV"))
    monkeypatch.setattr(monitor, "load_rates", rates)
    cfg = config()
    cfg["market"]["marketDataUpdatedAt"] = today.isoformat()
    sync.WATCHLIST_FILE.write_text('{"tickers":["ANET"]}')
    path = sync_sandbox / "ANET.json"
    path.write_text(json.dumps(cfg))
    sync.FUND_FILE.write_text('{"ANET":230}')
    summary = sync_sandbox.parent / "summary.md"
    monkeypatch.setattr("sys.argv", ["sync", "--rate-summary", str(summary)])
    sync.main()
    rates.assert_called_once_with(today, None)
    original = json.loads(path.read_text())
    assert original["derived"]["rateSensitivity"]["price"] == 230
    assert original["derived"]["marketAdjusted"] == original["derived"]["fundamental"]
    assert "$230.00" in summary.read_text()
    other = sync_sandbox / "VT.json"
    other_bytes = other.read_bytes()
    history = sync_sandbox / "ANET.history.json"
    history_bytes = history.read_bytes()
    monkeypatch.setattr(
        "sys.argv", ["sync", "--rates-only", "--ticker", "anet", "--rates-csv", "local.csv"]
    )
    rates.return_value = dict(rates.return_value, cash=0.045, ten=0.052)
    sync.main()
    rates.assert_called_with(today, Path("local.csv"))
    refreshed = json.loads(path.read_text())
    derived = refreshed["derived"]
    assert derived["marketAdjusted"]["fair"] < derived["fundamental"]["fair"]
    for key in ("marketAdjusted", "rateSensitivity"):
        original["derived"][key] = derived[key]
    assert refreshed == original
    sync.main()
    assert json.loads(path.read_text()) == refreshed
    rates.side_effect = ValueError("stale")
    sync.main()
    failed = json.loads(path.read_text())["derived"]
    assert "unavailable" in failed["rateSensitivity"]["error"]
    assert failed["marketAdjusted"] is None
    assert failed["fundamental"] == derived["fundamental"]
    assert history.read_bytes() == history_bytes
    assert other.read_bytes() == other_bytes


def _observations(tmp_path: Path) -> Path:
    prices: monitor.Row = {"ANET": {}, "^GSPC": {}}
    stock = index = 100.0
    for i in range(61):
        y, m = divmod(2021 * 12 + 10 + i, 12)
        day = date(y, m + 1, monitor.refs.calendar.monthrange(y, m + 1)[1]).isoformat()
        change = 0.02 if i % 2 else -0.01
        stock *= 1 + change * 1.5
        index *= 1 + change
        prices["ANET"][day] = stock
        prices["^GSPC"][day] = index
    history = tmp_path / "historical_prices.json"
    history.write_text(json.dumps(prices))
    return history


def _pages(
    monkeypatch: pytest.MonkeyPatch,
    years: range = range(2006, 2027),
    stamp: str = "December 1, 2026",
) -> None:
    header = "<tr><td>Year</td><td>T.Bond Rate</td><td>Implied ERP (FCFE)</td></tr>"
    annual = header + "".join(
        f"<tr><td>{year}</td><td>{2 if year<2016 else 4}%</td><td>5%</td></tr>" for year in years
    )
    monthly = f"Implied ERP on {stamp} = 5.12 % (Trailing 12 month, with adjusted payout)"

    def fetch(url: str, timeout: int) -> Mock:
        return Mock(content=(annual if url == monitor.refs.ANNUAL else monthly).encode())

    monkeypatch.setattr(requests, "get", fetch)


def test_auto_curve_estimates_reprice_and_anchor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _pages(monkeypatch)
    history = _observations(tmp_path)
    cfg = config()
    cfg["market"].update(marketCap=110, enterpriseValue=100)
    cfg["model"]["preferences"].update(targetCagr=0.13, benchmark={"value": 0.07})
    old = deepcopy(cfg)
    daily = monitor.ticker(cfg, RATES, DAY, tmp_path / "analysis")
    auto = daily["auto"]
    assert auto["annual"]["through"] == 2025
    assert auto["curve"] == dict(rf=0.03, erp=0.05, startErp=0.0512, startBeta=1.65, beta=1.1975)
    assert auto["regression"]["equity"] == 1.5
    assert {"rfWindow", "startErp"} <= auto["alerts"].keys()
    assert daily["ratesOnly"] == daily["fundamental"]
    assert daily["marketAdjusted"] != daily["ratesOnly"]
    assert daily["benchmark"] == 0.07
    assert daily["curve"]["parallel"] != monitor.ticker(cfg, RATES, DAY)["curve"]["parallel"]
    assert daily["curve"]["breakEvenBp"] != monitor.ticker(cfg, RATES, DAY)["curve"]["breakEvenBp"]
    assert cfg == old
    cfg["derived"] = {"rateSensitivity": daily}
    monkeypatch.setattr(requests, "get", Mock(side_effect=requests.Timeout))
    retry = monitor.ticker(cfg, RATES, DAY, tmp_path / "analysis")
    assert retry["marketAdjusted"] == daily["marketAdjusted"]
    assert {"monthly", "annual"} <= retry["auto"]["alerts"].keys()
    with pytest.raises(ValueError):
        monitor.refs.operating_beta(history, dict(marketCap=999, enterpriseValue=10), DAY)


def test_missing_stale_and_incomplete_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _pages(monkeypatch, range(2007, 2026), "December 26, 2026")
    monkeypatch.setattr(monitor.refs, "peer_estimate", lambda *a: {"betas": [1.1]})
    row = monitor.ticker(config(), RATES, DAY, tmp_path)
    assert row["auto"]["curve"] == monitor.refs.REFERENCE
    assert set(row["auto"]["alerts"]) == {"annual", "monthly", "peers", "regression"}
    assert row["fundamental"] == row["marketAdjusted"]
    _pages(monkeypatch, range(2006, 2026), "October 1, 2026")
    with pytest.raises(ValueError):
        monitor.refs.monthly_estimate(DAY)
    monkeypatch.setattr(monitor.refs, "annual_estimate", lambda t: {"rf": 0.01, "erp": 0.02})
    row = monitor.ticker(config(), RATES, DAY, tmp_path)
    assert "spread" in row["auto"]["alerts"]
    assert row["marketAdjusted"] == row["fundamental"]


def test_refresh_peers(monkeypatch: pytest.MonkeyPatch) -> None:
    quote = Mock(return_value=Mock(info=dict(beta=1.2, marketCap=12, enterpriseValue=10)))
    monkeypatch.setattr("yfinance.Ticker", quote)
    assert monitor.refs.peer_estimate({}, DAY)["source"] == "ANET #959 §5.2"
    quote.assert_not_called()
    with pytest.raises(ValueError):
        monitor.refs.peer_estimate({}, DAY - timedelta(days=5))
    assert monitor.refs.peer_estimate({}, DAY + timedelta(days=90))["betas"] == [1.44] * 4
    assert quote.call_count == 4


def _growth_config() -> monitor.Row:
    cfg = config()
    cfg["symbol"] = "XYZ"
    cfg["scenarios"][1]["growth"].update(nearTermCagr=0.1, nearTermYears=2, epsCagrSigma=0.05)
    cfg["market"]["consensus"] = {
        k: dict(epsAvg=v, analysts=8, epsDispersionPct=0.1) for k, v in (("fy0", 5), ("fy1", 6))
    }
    return cfg


def _evidence(group: str, **fields: object) -> str:
    record = dict(
        date="2026-12-22",
        claim="EPS evidence",
        direction="bullish",
        strength=0.8,
        source_url="https://example.org/" + group,
        independenceGroup=group,
    )
    return json.dumps({**record, **fields})


def test_auto_growth_probabilities_and_alerts(tmp_path: Path) -> None:
    from scripts.analysis.risk_alerts import evaluate_reference_alerts

    cfg = _growth_config()
    original = deepcopy(cfg)
    (tmp_path / "evidence").mkdir()
    evidence = tmp_path / "evidence/XYZ.jsonl"
    evidence.write_text(
        "\n".join(
            [
                _evidence("a"),
                _evidence("a"),
                _evidence("b"),
                _evidence("c", date="2026-12-26"),
                _evidence("d", incorporated_at="2026-12-22"),
            ]
        )
    )
    before = monitor.ticker(cfg, RATES, DAY, tmp_path)
    assert before["auto"]["probabilities"]["groups"] == 2
    assert before["auto"]["probabilities"]["status"] == "baseline"
    evidence.write_text(evidence.read_text() + "\n" + _evidence("e"))
    report = dict(asOf=DAY.isoformat(), symbols={}, rates=dict(RATES, date=DAY.isoformat()))
    fields = monitor.snapshot(cfg, report, tmp_path)
    assert cfg == original
    auto = fields["rateSensitivity"]["auto"]
    assert (1 + auto["consensus"]["applied"]) ** 2 == pytest.approx(1.125 * 1.1)
    applied = auto["probabilities"]["applied"]
    assert applied == dict(bull=0.22, base=0.6, bear=0.18)
    assert fields["marketAdjusted"]["fair"] > before["marketAdjusted"]["fair"]
    assert fields["fundamental"] == before["fundamental"]
    assert "Scenario weight gap" in monitor.summary(report)
    cfg["derived"] = fields
    assert monitor.snapshot(cfg, report, tmp_path) == fields
    alerts = evaluate_reference_alerts({"XYZ": cfg}, DAY)
    assert {a["id"] for a in alerts} == {"REFERENCE:XYZ:growth", "REFERENCE:XYZ:odds"}
    assert evaluate_reference_alerts({"XYZ": cfg}, DAY + timedelta(days=1)) == []


def test_auto_quantified_evidence_needs_independent_groups(tmp_path: Path) -> None:
    cfg = _growth_config()
    (tmp_path / "evidence").mkdir()
    path = tmp_path / "evidence/XYZ.jsonl"
    attrs = dict(scenarioId="base", parameter="epsCagr", estimate=0.04, standardError=0.02)
    path.write_text("\n".join(_evidence(group, **attrs) for group in ("same", "same")))
    assert "growth" not in monitor.ticker(cfg, RATES, DAY, tmp_path)["auto"]
    path.write_text(path.read_text() + "\n" + _evidence("other", **attrs))
    auto = monitor.ticker(cfg, RATES, DAY, tmp_path)["auto"]
    assert auto["growth"]["base.epsCagr"]["applied"] == 0.02
    assert auto["growth"]["base.epsCagr"]["groups"] == 2
    assert auto["probabilities"]["groups"] == 0
    path.write_text(path.read_text() + "\n" + _evidence("conflict", **dict(attrs, estimate=0.95)))
    auto = monitor.ticker(cfg, RATES, DAY, tmp_path)["auto"]
    assert "evidence" in auto["alerts"]
    assert "growth" not in auto


@pytest.mark.parametrize(
    "bad", [dict(analysts=1), dict(epsDispersionPct=0.8), dict(epsAvg=15), dict(epsAvg=-2)]
)
def test_auto_rejects_weak_growth(tmp_path: Path, bad: monitor.Row) -> None:
    cfg = _growth_config()
    cfg["market"]["consensus"]["fy1"].update(bad)
    result = monitor.ticker(cfg, RATES, DAY, tmp_path)
    assert result["marketAdjusted"] == result["fundamental"]
    assert result["auto"]["consensus"]["status"] != "adopted"
    cfg = _growth_config()
    cfg["market"]["consensus"]["asOf"] = "2020-01-01"
    assert (
        monitor.ticker(cfg, RATES, DAY, tmp_path)["auto"]["consensus"]["status"]
        == "stale consensus"
    )


def test_auto_switch_and_stale_vendor_snapshot(
    sync_sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = monitor.datetime.now(monitor.timezone.utc)
    cfg = _growth_config()
    cfg["market"]["marketDataUpdatedAt"] = now.date().isoformat()
    sync.WATCHLIST_FILE.write_text('{"tickers":["XYZ"]}')
    path = sync_sandbox / "XYZ.json"
    path.write_text(json.dumps(cfg))
    monkeypatch.setattr("sys.argv", ["sync", "--ticker", "XYZ", "--rates-only", "-auto"])
    sync.main()
    auto = json.loads(path.read_text())["derived"]
    assert auto["marketAdjusted"]["fair"] > auto["fundamental"]["fair"]
    monkeypatch.setattr("sys.argv", ["sync", "--ticker", "XYZ", "--rates-only", "--no-auto"])
    sync.main()
    fixed = json.loads(path.read_text())["derived"]
    assert fixed["marketAdjusted"] == auto["rateSensitivity"]["ratesOnly"]
    monkeypatch.setattr("sys.argv", ["sync", "--ticker", "XYZ"])
    monkeypatch.setattr(
        sync, "fetch_market_metadata", lambda s: {"marketDataUpdatedAt": now.isoformat()}
    )
    sync.main()
    refreshed = json.loads(path.read_text())
    assert (
        refreshed["derived"]["rateSensitivity"]["auto"]["consensus"]["status"] == "stale consensus"
    )


def test_auto_invalid_exit_order_and_unknown_case(tmp_path: Path) -> None:
    cfg = _growth_config()
    cfg["scenarios"][0]["valuation"]["exitPe"] = 1
    row = monitor.ticker(cfg, RATES, DAY, tmp_path)
    assert "Invalid" in row["auto"]["alerts"]["cases"]
    cfg["scenarios"][0]["id"] = "other"
    assert "Unrecognized" in monitor.ticker(cfg, RATES, DAY, tmp_path)["auto"]["alerts"]["cases"]
