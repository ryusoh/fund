"""Order-independent annual error bridges and prospective research controls."""

from datetime import datetime, timezone
from itertools import permutations

import pytest

from scripts.analysis import valuation_attribution as va
from scripts.analysis import valuation_drivers as vd
from scripts.analysis import valuation_forward as vf


def annual(year):
    m = 0.01 * (year - 2010)
    return dict(
        start=f"{year}-01-01",
        end=f"{year}-12-31",
        filed=f"{year+1}-02-01",
        accession=str(year),
        revenue=100,
        shares=10,
        margin=m,
        eps=10 * m,
        cashMargin=2 * m,
        sbcMargin=0.01,
    )


def test_separate_cash_and_compensation_across_all_orders():
    target = annual(2021) | dict(eps=1.09)
    projected = vd._project(
        target, dict(growth=0.5, dilution=0.2, margin=-0.2, cashMargin=0.1, sbcMargin=0.04)
    )
    result = va.explain(projected, target)
    keys = ("shares", "revenue", "cashMargin", "sbcMargin")
    expected = dict.fromkeys(keys, 0.0)

    def cash(x):
        return x["revenue"] * (x["cashMargin"] - x["sbcMargin"]) / x["shares"]

    for order in permutations(keys):
        values = target.copy()
        for k in order:
            old = cash(values)
            values[k] = (projected | projected["drivers"])[k]
            expected[k] += (cash(values) - old) / 24
    assert result["cash"]["parts"] == pytest.approx(expected)
    assert result["eps"]["parts"]["proxyToReported"] == pytest.approx(0.01)
    assert sum(result["eps"]["parts"].values()) == pytest.approx(projected["epsProxy"] - 1.09)
    with pytest.raises(ValueError, match="Unreconciled"):
        va.explain(projected | {"epsProxy": 7}, target)
    assert "cash" not in va.explain(projected, target | {"cashMargin": None})


def test_walk_forward_reconciliation_and_basis_reset():
    rows = [annual(y) for y in range(2014, 2024)]
    result = vd.replay(rows)
    for i, point in enumerate(result["resolved"]):
        original = vd.replay(rows[: 4 + i])["pending"]
        assert point["correction"] == original["correction"]
        assert point["attribution"]["eps"]["error"] == pytest.approx(point["epsErrors"]["adaptive"])
        assert point["correction"]["eps"]["count"] == i
        if i < 3:
            assert point["correction"]["eps"]["estimate"] == point["adaptive"]["epsProxy"]
    assert result["correctionComparison"]["eps"]["count"] == 3
    assert result["correctionComparison"]["eps"]["meanAbsoluteErrorChange"] < 0
    assert (
        result["pending"]["correction"]["cash"]["estimate"]
        > result["pending"]["adaptive"]["ownerCashPerShare"]
    )
    rows += [annual(y) | dict(shares=30, eps=annual(y)["eps"] / 3) for y in range(2024, 2028)]
    restarted = vd.replay(rows)
    assert restarted["pending"]["correction"]["eps"]["count"] == 0
    assert restarted["correctionComparison"] == {}


def test_bias_limit_missing_cash_and_cancellation():
    forecast = {"epsProxy": 1, "revenue": 100, "shares": 10, "ownerCashPerShare": None}
    record = {"attribution": {"eps": {"parts": {"margin": 1}, "scale": 1}}}
    loss = {"attribution": {"eps": {"parts": {"margin": -1}, "scale": 1}}}
    correction = va.adjust(forecast, [record] * 5)
    assert correction["eps"]["estimate"] == 0.5
    assert "cash" not in correction
    assert va.adjust(forecast, [loss] * 3)["eps"]["estimate"] == 1.5
    assert va.adjust(forecast, [loss, record] * 3)["eps"]["estimate"] == 1


def test_summary_counts_issuer_once_and_retains_tied_parts():
    first = vd.replay([annual(y) for y in range(2014, 2024)])
    second = vd.replay([annual(y) for y in range(2014, 2022)])
    second["correctionComparison"]["eps"]["meanAbsoluteErrorChange"] = 0.2
    extra = {"resolved": [{"attribution": {"eps": {"parts": {"margin": 1, "shares": -1}}}}]}
    counts = va.summary({"A": first, "B": second, "C": extra, "D": {}})["eps"]
    assert counts["largestAbsolutePart"] == {"margin": 10, "tied": 1}
    assert counts["lowerIssuerError"] == counts["higherIssuerError"] == 1
    assert counts["meanAbsoluteErrorChange"] == pytest.approx(
        (0.2 + first["correctionComparison"]["eps"]["meanAbsoluteErrorChange"]) / 2
    )


def test_prospective_freeze_split_and_incompatible_revenue(tmp_path, monkeypatch):
    rows = [annual(y) for y in range(2014, 2024)]
    now = datetime(2024, 2, 2, tzinfo=timezone.utc)
    item = {"status": "available", "statements": rows, **vd.replay(rows)}
    vf.advance(tmp_path, {"asOf": "2024-02-02", "issuers": {"X": item}}, now)
    frozen = next(iter(vf._origins(tmp_path).values()))
    eps = frozen["snapshot"]["predictions"]["eps"]
    assert eps["corrected"] > eps["adaptive"]
    assert frozen["snapshot"]["point"]["correction"]["model"] == va.MODEL
    monkeypatch.setattr(vf.sec, "_split_events", lambda s: [(vf.date(2024, 6, 1), 2)])
    target = [r | dict(shares=20, eps=r["eps"] / 2) for r in [rows[-1], annual(2024)]]
    item = {"statements": target}
    now = now.replace(year=2025)
    report = vf.advance(tmp_path, {"asOf": "2025-02-02", "issuers": {"X": item}}, now)
    score = vf._read(next((tmp_path / "scores").glob("*.json")))["snapshot"]
    assert score["eps"]["corrected"] == pytest.approx(eps["corrected"] / 2 - target[1]["eps"])
    assert score["attribution"]["eps"]["error"] == pytest.approx(score["eps"]["adaptive"])
    assert report["correctedVsAdaptive"]["early.eps"]["lower"] == 1
    target[-1]["concepts"] = {"revenue": va.TAX_INCLUSIVE_REVENUE}
    assert vf._settle(frozen, item, now)["attribution"] == {}
