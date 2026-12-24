import json
from datetime import date
from unittest.mock import Mock, patch

import pytest

from scripts.analysis import valuation_consensus as vc
from scripts.analysis.belief_gap import evaluate_scenario_consensus_gap

TODAY = date(2025, 1, 1)
ENDS = [f"{year}-12-31" for year in range(2025, 2030)]


def export():
    return dict(
        provider="example",
        symbol="ABC",
        currency="USD",
        basis=vc.BASIS,
        asOf="2024-12-31",
        periods={
            ENDS[0]: {
                key: dict(mean=x, low=x - 1, high=x + 1, analysts=7, mean90dAgo=x - 2)
                for key, x in zip(vc.METRICS, [100, 2, 20, 10, 30, 0.2], strict=False)
            }
        },
    )


def check(data):
    return vc.validate_export(data, "ABC", "USD", ENDS, TODAY)


def test_partial_feed(tmp_path):
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(export()))
    result = check(vc.read_export(str(path)))
    assert len(result["issues"]) == 24
    assert result["periods"][ENDS[4]] == {}
    fcf = result["periods"][ENDS[0]]["fcf"]
    assert (fcf["mean"], fcf["spread"], fcf["revision90d"]) == (20, 2, 2)
    path.write_text("[]")
    with pytest.raises(ValueError):
        vc.read_export(str(path))


def test_https():
    with patch.object(vc.requests, "get", return_value=Mock(status_code=200)) as get:
        get.return_value.json.return_value = export()
        assert vc.read_export("https://example.org/annual") == export()
        get.return_value.status_code = 302
        with pytest.raises(ValueError):
            vc.read_export("https://example.org/annual")


@pytest.mark.parametrize(
    "change",
    [
        dict(currency="EUR"),
        dict(provider=""),
        dict(basis="FCFF"),
        dict(symbol="XYZ"),
        dict(asOf="2024-01-01"),
        dict(asOf="2025-01-02"),
        dict(periods={"2020-01-01": {}}),
        dict(periods={ENDS[0]: []}),
    ],
)
def test_match(change):
    with pytest.raises(ValueError):
        check(export() | change)


def test_end_dates():
    with pytest.raises(ValueError):
        vc.validate_export(export(), "ABC", "USD", ENDS[::-1], TODAY)


def test_quality():
    data = export()
    row = data["periods"][ENDS[0]]
    row["fcf"].update(mean=5, low=4)
    row["eps"].update(analysts=2)
    row["operatingMargin"].update(mean90dAgo=float("inf"))
    row["revenue"].update(low=-1)
    result = check(data)
    assert set(result["periods"][ENDS[0]]) == {"eps", "ocf", "capex"}
    assert any("thin" in x for x in result["issues"])
    row["ocf"].update(analysts=True)
    row["eps"].update(low=3)
    assert set(check(data)["periods"][ENDS[0]]) == {"fcf", "capex"}


@pytest.mark.parametrize("invalid", [dict(analysts=0), dict(epsHigh=1), dict(epsLow=3)])
def test_bad_fy0_never_used_for_growth(invalid):
    config = dict(
        market=dict(
            eps=2, consensus=dict(fy0=dict(epsAvg=2, **invalid), fy1=dict(epsAvg=3, analysts=9))
        ),
        scenarios=[dict(id="base", growth=dict(epsCagr=0.1))],
    )
    result = evaluate_scenario_consensus_gap(config)
    assert result["flag"]["code"] == "CONSENSUS_DATA_INVALID"
    assert vc.eps_issue({"epsAvg": float("nan")})


def test_visible_public_forecast():
    html = """<title>Company (ABC)</title>USD<table>
    <tr><th>Fiscal Year</th><td>FY 2024</td><td>FY 2025E</td><td>FY 2026E</td><td>FY 2027E</td></tr>
    <tr><th>Period Ending</th><td>-</td><td>Dec 31, 2025</td><td>Dec 31, 2026</td><td>Nov 30, 2027</td></tr>
    <tr><th>Free Cash Flow</th><td>5B</td><td>-2.4M</td><td>Upgrade</td><td>3B</td></tr>
    <tr><th>Revenue</th><td>5B</td><td>3.5B</td><td>invalidB</td><td>2B</td></tr>
    </table>"""
    with patch.object(vc.requests, "get", return_value=Mock(status_code=200, content=html)) as get:
        report = vc.public_forecast("ABC", ENDS, TODAY)
        assert report["periods"] == {ENDS[0]: dict(fcf=-2.4e6, revenue=3.5e9), ENDS[1]: {}}
        for sym in ("XYZ", "A/"):
            with pytest.raises(ValueError):
                vc.public_forecast(sym, ENDS, TODAY)
        get.return_value.content = html.split("<table>")[0]
        with pytest.raises(ValueError):
            vc.public_forecast("ABC", ENDS, TODAY)
        get.return_value.status_code = 403
        with pytest.raises(ValueError):
            vc.public_forecast("ABC", ENDS, TODAY)
