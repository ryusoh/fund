"""The retrospective control cannot use a target close to set its assumptions."""

from datetime import date

import pytest

from scripts.analysis import underwriting_review as review
from scripts.analysis.underwriting_replay import reconstruct
from scripts.analysis.valuation_anchors import prepare
from tests.python.test_underwriting import controls, plan
from tests.python.test_valuation_anchors import inputs, rows


def panel():
    quarters = []
    for year in (2023, 2024):
        for month, day in ((3, 31), (6, 30), (9, 30), (12, 31)):
            close = f"{year}-{month:02}-{day}"
            d = f"{year}-02-01"
            evidence = dict(available=d, source="https://example.org/report")
            facts = dict(
                **evidence,
                symbol="ABC",
                year=year - 1,
                sales=110,
                priorSales=100,
                shares=10,
                eps=1,
                netCash=3,
                ebit=20,
                da=4,
                wc=1,
                guidance=dict(**evidence, value=8),
            )
            spec = dict(
                **evidence,
                through=d,
                rf=0.04,
                erp=0.05,
                equityBeta=1,
                peers=[
                    dict(**evidence, through=d, symbol=k, beta=1, marketCap=50, ev=50)
                    for k in ["X", "Y"]
                ],
                pairs=[dict(**evidence, year=y, rf=0.04, erp=0.05) for y in [2020, 2021]],
            )
            quarters.append(
                dict(
                    close=close,
                    facts=facts,
                    rates=spec,
                    capitalization=dict(**evidence, value=100),
                    quote=dict(available=close, source="https://example.org/quote", value=40),
                    earnings=dict(**evidence, value=1),
                    peer=dict(**evidence, value=12, symbol="XYZ"),
                )
            )
    return dict(
        builtOn="2025-04-02", method="annual-v1", basis="USD-split-adjusted", quarters=quarters
    )


def test_joint_replay():
    settings, cfg, proposal = inputs()
    proposal["underwriting"] = plan()
    ref = prepare(cfg, settings, rows(), date(2025, 3, 1))
    record = review.register(ref, cfg, proposal)
    c = dict(controls(), reconstruction=panel(), history=[])

    def check():
        return review.diagnostics(record, record, cfg, c)

    result = check()
    test = result["history"]
    assert test["kind"] == "retrospective" and test["development"]["curve"]["n"] == 3
    assert test["holdout"]["curve"]["n"] == 4
    assert "limited quarterly holdout" not in result["holds"]
    assert "missing risk inputs" in result["holds"]
    last = c["reconstruction"]["quarters"][-1]
    last["quote"]["value"] = 1
    second = check()
    assert test["rows"][-1]["estimates"] == second["history"]["rows"][-1]["estimates"]
    assert "curve trails flat control" in second["holds"]
    record["plan"]["fiscalEnds"] = ["2025-06-30"]
    c["reconstruction"]["fiscalEndMonth"] = 12
    with pytest.raises(ValueError, match="mismatched replay fiscal year-end"):
        check()
    # Non-December (June) fiscal year-end replay works when facts align to June fiscal calendar
    june_panel = panel()
    june_panel["fiscalEndMonth"] = 6
    for q in june_panel["quarters"]:
        yr = int(q["close"][:4])
        mo = int(q["close"][5:7])
        fy = yr if mo > 6 else yr - 1
        filed = f"{fy}-08-15"
        q["facts"]["year"] = fy
        q["facts"]["available"] = filed
        q["facts"]["guidance"]["available"] = filed
    c_june = dict(controls(), reconstruction=june_panel, history=[])
    june_diag = review.diagnostics(record, record, cfg, c_june)
    assert june_diag["history"]["holdout"]["curve"]["n"] == 4
    del record["plan"]["fiscalEnds"]
    c["reconstruction"].pop("fiscalEndMonth", None)
    c["history"] = controls()["history"]
    with pytest.raises(ValueError, match="cannot mix"):
        check()


@pytest.mark.parametrize(
    "field",
    ["facts", "earnings", "peer", "rates", "capitalization", "quote", "guidance", "beta", "pair"],
)
def test_reject_future(field):
    p = panel()
    row = p["quarters"][0]
    candidates = dict(
        row,
        guidance=row["facts"]["guidance"],
        beta=row["rates"]["peers"][0],
        pair=row["rates"]["pairs"][0],
    )
    candidates[field]["available"] = "2023-04-01"
    with pytest.raises(ValueError, match="future replay"):
        reconstruct(p, "ABC", "2025-03-01")


def test_reject_revisions_and_selection():
    p = panel()
    q = p["quarters"]
    q[1]["facts"]["sales"] = 200
    with pytest.raises(ValueError, match="release changed"):
        reconstruct(p, "ABC", "2025-03-01")
    q.pop(1)
    with pytest.raises(ValueError, match="nonconsecutive"):
        reconstruct(p, "ABC", "2025-03-01")
    with pytest.raises(ValueError, match="stale"):
        reconstruct(panel(), "ABC", "2025-04-01")


@pytest.mark.parametrize("field", ["rates", "earnings", "capitalization"])
def test_nested_cutoffs(field):
    p = panel()
    item = p["quarters"][0][field]
    item.update(betaThrough="2023-03-31", asOf="2023-03-31", quarters=[dict(date="2023-03-31")])
    with pytest.raises(ValueError, match="unavailable observation|future earnings|future cap"):
        reconstruct(p, "ABC", "2025-03-01")


def test_may_year_end_june_close_uses_latest_published_release():
    from scripts.analysis.underwriting_replay import _value

    may_panel = panel()
    may_panel["fiscalEndMonth"] = 5
    # Keep June 30, 2023 (pre-filing window for FY2023) and Sept 30, 2023 (after Aug FY2023 release).
    q_jun, q_sep = [dict(q) for q in may_panel["quarters"][1:3]]
    may_panel["quarters"] = [q_jun, q_sep]

    q_jun["facts"] = dict(
        q_jun["facts"],
        year=2022,
        available="2022-08-15",
        guidance=dict(available="2022-08-15", source="https://example.org/report", value=8),
    )
    q_sep["facts"] = dict(
        q_sep["facts"],
        year=2023,
        available="2023-08-15",
        guidance=dict(available="2023-08-15", source="https://example.org/report", value=8),
    )
    rows_out = reconstruct(may_panel, "ABC", "2023-10-01", fiscal_end_month=5)
    assert [r["close"] for r in rows_out] == ["2023-06-30", "2023-09-30"]

    # Boundary continuity: lag=0, stub=0 matches lag=1, stub=1 on a flat curve.
    facts = q_jun["facts"]
    curve = [0.09] * 10
    assert _value(facts, curve, 0.0, lag=0) == pytest.approx(_value(facts, curve, 1.0, lag=1))

    # Non-flat curve: lag=1 must discount the first future stub with curve[0], not curve[1].
    low_first = [0.05] + [0.09] * 9
    high_first = [0.30] + [0.09] * 9
    assert _value(facts, low_first, 0.9, lag=1) > _value(facts, high_first, 0.9, lag=1)

    # August FY2023 release cannot be used at June 30 close.
    future = dict(may_panel, quarters=[dict(q_jun, facts=q_sep["facts"]), q_sep])
    with pytest.raises(ValueError, match="future replay evidence"):
        reconstruct(future, "ABC", "2023-10-01", fiscal_end_month=5)

    # Past the 90-day filing window (Sept 30 close), FY2022 is rejected as stale.
    stale = dict(may_panel, quarters=[q_jun, dict(q_sep, facts=q_jun["facts"])])
    with pytest.raises(ValueError, match="wrong issuer or fiscal year"):
        reconstruct(stale, "ABC", "2023-10-01", fiscal_end_month=5)

    # Filing date before the May 31 fiscal close is rejected.
    early_facts = dict(q_jun["facts"], available="2022-05-15")
    early = dict(may_panel, quarters=[dict(q_jun, facts=early_facts), q_sep])
    with pytest.raises(ValueError, match="invalid filing date"):
        reconstruct(early, "ABC", "2023-10-01", fiscal_end_month=5)
