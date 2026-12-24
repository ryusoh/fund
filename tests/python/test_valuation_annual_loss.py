"""Prospective annual loss learning on dated synthetic annual filings."""

from datetime import datetime, timezone

import pytest

from scripts.analysis import valuation_forward as vf


def annual(year, eps=1, scale=10):
    return dict(
        start=f"{year}-01-01",
        end=f"{year}-12-31",
        filed=f"{year+1}-02-01",
        accession=f"annual-{year}",
        shares=100,
        eps=eps,
        revenue=100 * scale,
        cashMargin=0.3,
        sbcMargin=0.1,
    )


def proposal(base, delta=1):
    point = dict(
        fiscalEnd=base["end"],
        source=base["accession"],
        origin=base["filed"],
        flatEps=base["eps"],
        guardedEps=base["eps"],
    )
    for name, step in (("adaptive", delta), ("median", 0), ("trend", 2 * delta)):
        point[name] = {"epsProxy": base["eps"] + step, "ownerCashPerShare": 1 + step}
    return {"status": "available", "statements": [base], "pending": point}


def run(state, day, items):
    return vf.advance(
        state,
        {"asOf": day, "issuers": items},
        datetime.fromisoformat(day).replace(tzinfo=timezone.utc),
    )


def frozen(state, symbol):
    return next(
        x["snapshot"] for x in vf._origins(state).values() if x["snapshot"]["symbol"] == symbol
    )


def test_large_losses_outweigh_more_frequent_small_wins(tmp_path):
    names = {s: proposal(annual(2022), 0.01 if s in "ABC" else 1) for s in "ABCDE"}
    run(tmp_path, "2023-02-02", names)
    panel = {
        s: {"statements": [annual(2022), annual(2023, 1.01 if s in "ABC" else 1)]} for s in names
    }
    run(tmp_path, "2024-02-02", {**panel, "TODAY": proposal(annual(2023))})
    today = frozen(tmp_path, "TODAY")
    assert today["lossFit"]["eps"]["share"] == 0.5
    run(tmp_path, "2024-02-03", {"TODAY": proposal(annual(2023)), "NEXT": proposal(annual(2023))})
    plan = frozen(tmp_path, "NEXT")
    assert plan["weights"]["eps"] > 0.5
    assert plan["lossFit"]["eps"]["share"] == 0
    assert plan["predictions"]["eps"]["lossBlend"] == 1
    assert plan["lossFit"]["cash"]["share"] == 1
    assert plan["lossFit"]["eps"]["issuerCount"] == 5
    assert plan["lossFit"]["eps"]["worstGain"] == pytest.approx((0.05 - 3 * 0.0005) / 4)
    run(tmp_path, "2024-11-02", {"LATE": proposal(annual(2023))})
    assert frozen(tmp_path, "LATE")["lossFit"]["eps"]["issuerCount"] == 0
    before = vf._origins(tmp_path)
    result = run(tmp_path, "2025-02-03", {"NEXT": {"statements": [annual(2023), annual(2024)]}})
    assert vf._origins(tmp_path) == before
    evidence = result["issuerEvidence"]["early.eps"]
    assert evidence["lossVsBlend"]["observed"] == 6
    assert evidence["lossVsBlend"]["observedMean"] < 0
    assert evidence["lossVsEqual"]["changed"] == 1
    assert evidence["lossVsControl"]["observed"] == 6
    assert result["livePromotion"] is False


@pytest.mark.parametrize("gap", ["absent", "delayed", "missingCash"])
def test_uncertain_outcomes_and_one_influential_issuer(tmp_path, gap):
    run(tmp_path, "2023-02-02", {s: proposal(annual(2022)) for s in "ABC"})
    panel = {s: {"statements": [annual(2022), annual(2023, 2)]} for s in "AB"}
    if gap == "delayed":
        panel["C"] = {"statements": [annual(2022)]}
    elif gap == "missingCash":
        panel["C"] = {"statements": [annual(2022), annual(2023, 2) | {"cashMargin": None}]}
    run(tmp_path, "2024-02-02", panel)
    run(tmp_path, "2024-02-03", {**panel, "NEW": proposal(annual(2023))})
    fit = frozen(tmp_path, "NEW")["lossFit"]
    assert fit["cash"]["share"] == 0.5 and len(fit["cash"]["unresolved"]) == 1
    assert fit["eps"]["share"] == (1 if gap == "missingCash" else 0.5)


def test_legacy_plans_are_training_only_and_split_adjusted(tmp_path, monkeypatch):
    run(tmp_path, "2023-02-02", {s: proposal(annual(2022)) for s in "AB"})
    for file in (tmp_path / "origins").glob("*.json"):
        plan = vf._read(file)["snapshot"]
        del plan["lossFit"]
        for values in plan["predictions"].values():
            del values["lossBlend"]
        vf._save(file, plan, replace=True)
    monkeypatch.setattr(vf.sec, "_split_events", lambda s: [(vf.date(2023, 6, 1), 2)])
    panel = {
        s: {
            "statements": [
                annual(2022, 0.5) | {"shares": 200},
                annual(2023, 0.875) | {"shares": 200},
            ]
        }
        for s in "AB"
    }
    run(tmp_path, "2024-02-02", panel)
    result = run(tmp_path, "2024-02-03", {"NEW": proposal(annual(2023))})
    p = frozen(tmp_path, "NEW")
    assert p["lossFit"]["eps"]["share"] == 0.75
    assert p["predictions"]["eps"]["lossBlend"] == 1.75
    assert result["issuerEvidence"]["early.eps"]["lossVsEqual"]["observed"] == 0
    assert result["issuerEvidence"]["early.eps"]["lossVsEqual"]["registered"] == 1


def test_periods_cannot_multiply_a_single_issuer_vote():
    origins = {}
    history = []
    for symbol, years, target in (("A", range(2014, 2023), 2), ("B", [2022], 2), ("C", [2022], 1)):
        for year in years:
            key = f"{symbol}:{year}"
            plan = dict(
                symbol=symbol,
                base=annual(year),
                group="early",
                predictions={"eps": {"flat": 1, "adaptive": 2}},
            )
            origins[key] = dict(digest=key, snapshot=plan)
            history.append(
                dict(
                    origin=key,
                    observed=f"{year+2}-02-02",
                    eps={},
                    actual={"eps": target},
                    splitFactor=1,
                )
            )
    fit = vf._loss_fit(origins, history, "early", "eps", vf.date(2025, 1, 1))
    assert fit["issuerCount"] == 3 and fit["share"] == 0.5
    assert (
        vf._loss_fit({"A": origins["A:2022"]}, history, "early", "eps", vf.date(2025, 1, 1))[
            "share"
        ]
        == 0.5
    )
