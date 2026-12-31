"""IPO coverage, signed equity repricing and independent research holds."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.analysis import (
    belief_gap,
    underwriting_review,
    verify_thesis,
)
from scripts.analysis import exit_pe_history as history


def company():
    return dict(
        symbol="XYZ",
        meta=dict(asOf="2026-12-27T18:00:00Z"),
        model=dict(preferences=dict(horizon=5, benchmark=dict(value=0.065))),
        market=dict(
            price=35,
            eps=2.0,
            dividendYield=2,
            historicalMultiples=dict(peP25=10, peMedian=15, peP75=20, sampleCount=105),
        ),
        scenarios=[
            dict(
                id=name,
                name=name.capitalize(),
                prob=prob,
                growth=dict(epsCagr=0),
                valuation=dict(exitPe=pe, exitCashPerShare=cash),
            )
            for name, prob, pe, cash in [
                ("bull", 0.25, 18, 4),
                ("base", 0.5, 10, 6),
                ("bear", 0.25, 8, 2),
            ]
        ],
        exitPeHistory=dict(
            ipoYear=2015,
            fiscalEndMonth=12,
            ipoSource="https://example.com/ipo",
            source="Split-adjusted issuer statements and fiscal closes",
            annual=[dict(year=2015 + i, close=2 * (16 + i), dilutedEps=2) for i in range(11)],
        ),
    )


def test_dollar_gap_removes_cash_once_and_never_changes_the_selected_forecast(tmp_path):
    cfg = company()
    snapshot = deepcopy(cfg)
    audit = history.audit(cfg, "XYZ", tmp_path)
    assert audit["holds"] == [] and cfg == snapshot
    multiplier = (1.02 / 1.065) ** 5
    assert audit["fair"] == pytest.approx((0.25 * 40 + 0.5 * 26 + 0.25 * 18) * multiplier)
    annual = audit["annual"]
    assert (annual["minimumYear"], annual["minimum"], annual["through"]) == (2015, 16, 2025)
    assert [annual[k] for k in ("p25", "median", "p75")] == [18.5, 21, 23.5]
    assert annual["belowMinimum"] == ["base", "bear"]
    assert annual["minimumBaseDelta"] == pytest.approx(3 * multiplier)
    assert annual["medianBaseDelta"] == pytest.approx(8 * multiplier)
    assert annual["gaps"]["base"]["targetPe"] == 18.5
    assert annual["gaps"]["base"]["turns"] == pytest.approx(5.5)
    assert annual["gaps"]["bull"]["delta"] == pytest.approx(0.5 * multiplier)
    assert annual["delta"] == pytest.approx(6 * multiplier)
    assert annual["alternativeFair"] == pytest.approx(
        (0.25 * 42 + 0.5 * 37 + 0.25 * 18) * multiplier
    )
    assert audit["recent"]["delta"] == 0
    assert audit["cases"]["base"]["statedPe"] == 10
    assert audit["cases"]["base"]["cash"] == 6
    assert audit["cases"]["base"]["equityPe"] == pytest.approx(13)
    assert "IPO 2015" in history.summary(audit)


def test_offsetting_and_negative_effects_keep_their_signs(tmp_path):
    cfg = company()
    for s, pe in zip(cfg["scenarios"], (19, 21, 23), strict=True):
        s["valuation"] = dict(exitPe=pe)
    audit = history.audit(cfg, "XYZ", tmp_path)
    annual = audit["annual"]
    assert annual["gaps"]["bull"]["delta"] > 0
    assert annual["gaps"]["bear"]["delta"] < 0
    assert annual["delta"] == pytest.approx(0)
    assert annual["minimumBaseDelta"] < 0
    assert audit["recent"]["gaps"]["base"]["turns"] == pytest.approx(-1)
    assert audit["recent"]["alternativeFair"] < audit["fair"]


def test_fiscal_year_losses_dilution_and_partial_window(tmp_path):
    cfg = company()
    raw = cfg.pop("exitPeHistory")
    raw.update(symbol="XYZ", ipoYear=2010, fiscalEndMonth=10)
    raw["annual"] += [dict(year=y, close=3, dilutedEps=e) for y, e in [(2012, 0), (2013, -1)]]
    raw["annual"].append(dict(year=2014, close=10, legacyEps=0.5))
    cfg["model"]["preferences"].update(dilutionRate=0.02, horizon=4.75, cashHaircut=0.5)
    cfg["market"]["netCashPerShare"] = 12
    cfg["scenarios"][1]["valuation"].pop("exitCashPerShare")
    (tmp_path / "XYZ.json").write_text(json.dumps(raw))
    result = history.audit(cfg, "XYZ", tmp_path)
    annual = result["annual"]
    assert result["holds"] and annual["count"] == 11
    assert annual["through"] == 2026
    assert annual["missingYears"] == [2010, 2011, 2026]
    assert annual["nonpositiveYears"] == [2012, 2013]
    assert annual["legacyPe"] == {"2014": 20}
    assert annual["median"] == 21
    assert result["cases"]["base"]["eps"] == pytest.approx(2 / 1.02**4.75)
    assert result["cases"]["base"]["cash"] == pytest.approx(6)
    assert result["cases"]["bear"]["cash"] == pytest.approx(2)
    assert result["cases"]["base"]["pvPerTurn"] == pytest.approx(1 / 1.065**4.75)
    assert verify_thesis.check_exit_pe_range(cfg, annual=True, sample=annual)["status"] == "WARN"


def test_losses_are_coverage_and_partial_observations_stay_visible(tmp_path):
    cfg = company()
    data = cfg["exitPeHistory"]
    data["annual"][0]["dilutedEps"] = -1
    assert not history.audit(cfg, "XYZ", tmp_path)["holds"]
    data["annual"] = data["annual"][:2]
    audit = history.audit(cfg, "XYZ", tmp_path)
    assert audit["holds"] and audit["annual"]["minimum"] == 17
    assert "delta" not in audit["annual"] and "delta" in audit["recent"]
    data["annual"] = []
    empty = history.audit(cfg, "XYZ", tmp_path)
    assert empty["holds"] and not empty["annual"]["count"]
    assert "lowest annual" not in history.summary(empty)


@pytest.mark.parametrize(
    "change",
    [
        dict(ipoSource=""),
        dict(ipoSource="unsourced"),
        dict(source=" "),
        dict(ipoYear=True),
        dict(ipoYear=2027),
        dict(fiscalEndMonth=0),
        dict(annual="none"),
        dict(annual=[dict(year=2026)]),
        dict(annual=[dict(year=2015, close=1, dilutedEps=1)] * 2),
        dict(annual=[dict(year=2015, close=0, dilutedEps=1)]),
        dict(annual=[dict(year=2015, close=1, dilutedEps=True)]),
        dict(annual=[dict(year=2015, close=1, legacyEps=1, dilutedEps=1)]),
        dict(annual=[dict(year=2015, close=float("inf"), dilutedEps=1)]),
    ],
)
def test_bad_history_cannot_be_passed_off_as_since_ipo(tmp_path, change):
    cfg = company()
    cfg["exitPeHistory"].update(change)
    report = history.audit(cfg, "XYZ", tmp_path)
    assert report["holds"] and "annual" not in report and "recent" in report


def test_archive_is_issuer_specific_and_failures_leave_independent_windows(tmp_path):
    cfg = company()
    path = tmp_path / "XYZ.json"
    path.write_text('{"symbol":"OTHER"}')
    assert "wrong issuer" in history.summary(history.audit(cfg, "XYZ", tmp_path))
    path.write_text('{"symbol":"XYZ","symbol":"OTHER"}')
    assert "duplicate key" in history.summary(history.audit(cfg, "XYZ", tmp_path))
    path.unlink()
    for bad in (["bad"], {}, dict(sampleCount=10, peP25=1, peMedian=2, peP75=3)):
        cfg["market"]["historicalMultiples"] = bad
        result = history.audit(cfg, "XYZ", tmp_path)
        assert "recent" not in result and result["annual"]["delta"] > 0
    cfg["model"]["preferences"]["benchmark"]["value"] = -1
    assert "invalid benchmark" in history.summary(history.audit(cfg, "XYZ", tmp_path))
    cfg["scenarios"] = []
    result = history.audit(cfg, "XYZ", tmp_path)
    assert result["holds"] and "fair" not in result and "minimum" in result["annual"]


def test_private_review_rejects_prose_wrong_driver_stale_prices_and_incomplete_history(tmp_path):
    cfg = company()
    audit = history.audit(cfg, "XYZ", tmp_path)
    check = underwriting_review.history_holds
    assert check({"reason": "looks cheap but returns fade"}, audit)
    controls = dict(exitPeAudit=deepcopy(audit), decisions=dict(exitPeAudit=dict(driver="service")))
    assert check(controls, audit)
    controls["decisions"]["exitPeAudit"]["driver"] = "terminal"
    assert check(controls, audit) == []
    changed = deepcopy(cfg)
    changed["scenarios"][1]["valuation"]["exitCashPerShare"] += 1
    assert check(controls, history.audit(changed, "XYZ", tmp_path))
    cfg["exitPeHistory"]["annual"].pop(0)
    partial = history.audit(cfg, "XYZ", tmp_path)
    assert check(dict(controls, exitPeAudit=partial), partial) == partial["holds"] != []


def test_single_ticker_cli_reprices_counterfactual_without_changing_original(tmp_path, capsys):
    cfg = company()
    (tmp_path / "XYZ.json").write_text(json.dumps(cfg))
    args = ["--ticker", "XYZ", "--data-dir", str(tmp_path)]
    assert belief_gap.main([*args, "--json", "--eps", "3"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["exitPeAudit"]["cases"]["base"]["eps"] == 3
    assert report["exitPeAudit"]["fair"] == pytest.approx(report["valuation"]["bands"]["fair"])
    assert belief_gap.main(args) == 0
    assert "lowest annual close P/E 16.00x" in capsys.readouterr().out


def test_post_close_listing_and_coverage_are_separate_from_pricing(tmp_path):
    cfg = company()
    history_data = cfg["exitPeHistory"]
    history_data.update(ipoYear=2014, ipoDate="2014-10-14", fiscalEndMonth=9)
    history_data["annual"].append(dict(year=2026, close=12, dilutedEps=1))
    report = history.audit(cfg, "XYZ", tmp_path)
    assert report["annual"]["firstTradedFiscalYear"] == 2015
    assert not report["coverageLimits"]
    for i in (0, 1, 2):
        history_data["annual"][i]["dilutedEps"] = -1
    thin = history.audit(cfg, "XYZ", tmp_path)
    assert thin["coverageLimits"] == ["fewer than ten positive diluted observations"]
    assert thin["annual"]["missingYears"] == [] and thin["fair"] == report["fair"]
    history_data["ipoDate"] = "2013-12-01"
    assert "inconsistent IPO date" in history.audit(cfg, "XYZ", tmp_path)["holds"][0]


def test_pre_edgar_legacy_and_cyclical_caveats_do_not_block_holds(tmp_path):
    cfg = company()
    # Pre-EDGAR IPO (1990) with 1990-1993 missing, 1994-1996 legacyEps, 1997-2025 dilutedEps
    annual = [dict(year=y, close=20, legacyEps=1.0) for y in range(1994, 1997)]
    annual += [dict(year=y, close=30, dilutedEps=2.0) for y in range(1997, 2026)]
    cfg["exitPeHistory"].update(ipoYear=1990, annual=annual)
    audit = history.audit(cfg, "XYZ", tmp_path)
    assert audit["holds"] == []
    assert any("pre-EDGAR" in c for c in audit["caveats"])
    assert any("pre-SFAS-128" in c for c in audit["caveats"])
    assert "caveat:" in history.summary(audit)

    # Cyclical issuer with full post-EDGAR history, 7 loss years and 4 profitable years (2 <= n < 10)
    cyc = company()
    cyc["exitPeHistory"].update(
        ipoYear=2015,
        annual=[
            dict(year=2015 + i, close=20, dilutedEps=1.0 if i >= 7 else -1.0) for i in range(11)
        ],
    )
    cyc_audit = history.audit(cyc, "XYZ", tmp_path)
    assert cyc_audit["coverageLimits"] == ["fewer than ten positive diluted observations"]
    assert any("thin profitable-year" in c for c in cyc_audit["caveats"])
    assert cyc_audit["annual"]["count"] == 4
    assert (
        verify_thesis.check_exit_pe_range(cyc, annual=True, sample=cyc_audit["annual"])["status"]
        == "WARN"
    )


def test_marvell_traded_years_and_reported_loss_exclusion(tmp_path):
    folder = Path(__file__).resolve().parents[2] / "valuation/pe-history"
    cfg = company()
    cfg.pop("exitPeHistory", None)
    cfg["symbol"] = "MRVL"
    archive = json.loads((folder / "MRVL.json").read_text())
    rows = {row["year"]: row for row in archive["annual"]}
    assert rows[2005]["dilutedEps"] == 0.11
    assert rows[2006]["dilutedEps"] == 0.32
    assert rows[2024]["closeDate"] == "2024-02-02"
    assert rows[2026]["close"] == 78.92
    archive["annual"] = [rows[y] for y in range(2001, 2027)]
    local = tmp_path / "MRVL.json"
    local.write_text(json.dumps(archive))
    result = history.audit(cfg, "MRVL", tmp_path)
    assert not result["holds"]
    annual = result["annual"]
    losses = [2001, 2002, 2003, 2004, 2007, 2008, 2016, 2019, 2021, 2022, 2023, 2024, 2025]
    assert annual["firstTradedFiscalYear"] == 2001
    assert not annual["missingYears"]
    assert annual["nonpositiveYears"] == losses
    assert annual["count"] == 13 and annual["minimum"] == pytest.approx(24.04 / 2.34)
    archive["annual"].pop(0)
    local.write_text(json.dumps(archive))
    assert "missing traded fiscal years" in history.audit(cfg, "MRVL", tmp_path)["holds"]
