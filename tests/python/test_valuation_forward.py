"""Prospective annual research ledger with synthetic filings."""

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import pytest

from scripts.analysis import valuation_forward as vf


def filing(year, eps=2):
    return dict(
        start=f"{year}-01-01",
        end=f"{year}-12-31",
        filed=f"{year+1}-02-01",
        accession=f"acc-{year}",
        shares=100,
        eps=eps,
        revenue=1000,
        cashMargin=0.3,
        sbcMargin=0.1,
    )


def issuer(*rows):
    last = rows[-1]
    point = dict(
        fiscalEnd=last["end"],
        source=last["accession"],
        origin=last["filed"],
        guardedEps=2.5,
        flatEps=last["eps"],
        adaptive={"epsProxy": 3, "ownerCashPerShare": 2},
        median={"epsProxy": 2, "ownerCashPerShare": 1},
        trend={"epsProxy": 4, "ownerCashPerShare": 4},
    )
    return {"status": "available", "statements": list(rows), "pending": point}


def run(state, day, **issuers):
    now = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    return vf.advance(state, {"asOf": day, "issuers": issuers}, now)


def records(state, kind):
    return [vf._read(p)["snapshot"] for p in sorted((state / kind).glob("*.json"))]


def test_first_forecast_and_outcome_are_immutable(tmp_path):
    a, b = filing(2023), filing(2024, 3)
    first = issuer(a)
    run(tmp_path, "2024-02-02", TEST=first)
    first["pending"]["adaptive"]["epsProxy"] = 100
    run(tmp_path, "2024-06-01", TEST=first)
    assert vf.outstanding(tmp_path) == {"TEST"}
    report = run(tmp_path, "2025-02-02", TEST=issuer(a, b))
    assert report["scored"] == 1
    score = records(tmp_path, "scores")[0]
    assert score["eps"]["adaptive"] == 0 and score["eps"]["flat"] == -1
    assert score["cash"]["adaptive"] == pytest.approx(0)
    assert score["cash"]["median"] == pytest.approx(-1)
    assert all(not p["training"] for p in records(tmp_path, "origins"))
    assert report["blendVsControl"]["early.eps"]["lower"] == 1
    assert report["blendVsEqual"]["early.eps"]["tied"] == 1
    run(tmp_path, "2025-02-03", TEST=issuer(a, b), NEW=issuer(b))
    assert records(tmp_path, "scores") == [score]
    new = next(p for p in records(tmp_path, "origins") if p["symbol"] == "NEW")
    assert len(new["training"]) == 1 and new["weights"]["eps"] > 0.5
    assert new["weights"]["cash"] > 0.5
    run(tmp_path, "2025-11-01", TEST=issuer(a, b), NEW=issuer(b), LATE=issuer(b))
    late = next(p for p in records(tmp_path, "origins") if p["symbol"] == "LATE")
    assert late["training"] == []
    assert run(
        tmp_path, "2025-11-02", TEST=issuer(a, b | {"eps": 9}), NEW=issuer(b), LATE=issuer(b)
    )["boundedOutcomes"]
    assert records(tmp_path, "scores") == [score]


def test_split_reconciliation_and_missing_cash(tmp_path, monkeypatch):
    a, b = filing(2023), filing(2024, 1.5)
    run(tmp_path, "2024-02-02", TEST=issuer(a))
    monkeypatch.setattr(vf.sec, "_split_events", lambda symbol: [(vf.date(2024, 6, 1), 2.0)])
    newer = issuer(a | {"eps": 1, "shares": 200}, b | {"shares": 200, "cashMargin": None})
    run(tmp_path, "2025-02-02", TEST=newer)
    score = records(tmp_path, "scores")[0]
    assert score["eps"]["adaptive"] == 0 and "cash" not in score
    assert score["splitFactor"] == 2


@pytest.mark.parametrize(
    "patch",
    [
        {"comparativeMismatch": True},
        {"shares": 200},
        {"start": "2024-01-03"},
        {"filed": "2026-01-01"},
    ],
)
def test_no_resolution_across_an_unverified_boundary(tmp_path, patch):
    a, b = filing(2023), filing(2024)
    run(tmp_path, "2024-02-02", TEST=issuer(a))
    report = run(tmp_path, "2025-02-02", TEST=issuer(a, b | patch))
    assert report["gaps"] and not records(tmp_path, "scores")


def test_coverage_integrity_and_late_registration(tmp_path):
    a = filing(2023)
    run(tmp_path, "2024-12-30", TEST=issuer(a))
    assert not vf.outstanding(tmp_path)
    run(tmp_path, "2024-02-02", TEST=issuer(a))
    assert run(tmp_path, "2025-08-01")["gaps"]
    assert run(tmp_path, "2025-08-01", TEST=issuer(a | {"eps": 9}))["gaps"]
    path = next((tmp_path / "origins").glob("*.json"))
    path.write_text(path.read_text().replace("TEST", "EDIT"))
    with pytest.raises(ValueError, match="Digest"):
        vf.outstanding(tmp_path)


def test_followup_only_and_corrupt_links(tmp_path):
    a, b = filing(2023), filing(2024)
    run(tmp_path, "2024-02-01", TEST=issuer(a))
    now = datetime(2025, 2, 2, tzinfo=timezone.utc)
    report = {"issuers": {"TEST": issuer(a, b)}, "asOf": "2025-02-02", "followupOnly": ["TEST"]}
    with pytest.raises(ValueError, match="UTC"):
        vf.advance(tmp_path, report, now.replace(tzinfo=None))
    vf.advance(tmp_path, report, now)
    assert not vf.outstanding(tmp_path)
    assert len(records(tmp_path, "origins")) == 1
    file = next((tmp_path / "scores").glob("*.json"))
    vf._save(file, {"origin": "wrong"}, replace=True)
    with pytest.raises(ValueError, match="wrong forecast"):
        vf.advance(tmp_path, report, now)
    file = next((tmp_path / "origins").glob("*.json"))
    file.rename(file.with_name("moved.json"))
    with pytest.raises(ValueError, match="Misplaced"):
        vf.outstanding(tmp_path)


def test_issuer_balance_and_incomplete_cash(tmp_path):
    history = [{"symbol": "A", "eps": {"adaptive": 0, "flat": 2}}] * 4 + [
        {"symbol": "B", "eps": {"adaptive": 2, "flat": 0}}
    ]
    assert vf._weight(history, "eps", "flat") == 0.5
    assert vf._weight(history, "cash", "median") == 0.5
    issue = issuer(filing(2023))
    issue["pending"]["adaptive"]["ownerCashPerShare"] = None
    run(tmp_path, "2024-02-02", TEST=issue)
    assert "cash" not in records(tmp_path, "origins")[0]["predictions"]
    assert run(tmp_path, "2025-09-01", TEST=issue)["gaps"] == {"TEST:2023-12-31": "overdue"}


def test_collector_tracks_removed_symbol_without_reopening(tmp_path, monkeypatch):
    import asyncio
    import json

    from scripts.analysis import valuation_drivers as vd

    state = tmp_path / ".agents/state/valuation_forward"
    a, b = filing(2023), filing(2024)
    run(state, "2024-02-02", OLD=issuer(a))
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps({"tickers": []}))
    monkeypatch.setenv(vd.sec.SEC_USER_AGENT_ENV, "test fixture")
    monkeypatch.setattr(vd.sec, "_resolve_workspace", lambda _: tmp_path)

    async def fetch(symbol, workspace):
        assert symbol == "OLD"
        return issuer(a, b)

    monkeypatch.setattr(vd.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setattr(vd, "research", lambda symbol, facts, day: facts)
    now = datetime(2025, 2, 2, tzinfo=timezone.utc)
    report = asyncio.run(vd.collect(tmp_path, now.date()))
    assert report["followupOnly"] == ["OLD"]
    assert vf.advance(state, report, now)["scored"] == 1
    assert not vf.outstanding(state)
    assert not asyncio.run(vd.collect(tmp_path, now.date()))["issuers"]


def test_gap_bounds_do_not_disable_unrelated_evidence():
    wins = [{"symbol": s, "eps": {"adaptive": 0, "flat": 1}} for s in "ABC"]
    assert vf._weight(wins[:1], "eps", "flat", {"D"}) == 0.5
    assert vf._weight(wins, "eps", "flat", {"D"}) == pytest.approx(5 / 8)
    assert vf._weight(wins, "eps", "flat", {"A"}) == pytest.approx(4 / 7)
    losses = [{"symbol": s, "eps": {"adaptive": 1, "flat": 0}} for s in "ABC"]
    assert vf._weight(losses, "eps", "flat", {"D"}) == pytest.approx(3 / 8)


def test_checkout_update_during_collection_preserves_model_hashes(tmp_path, monkeypatch):
    sources = (Path(vf.__file__), Path(vf.__file__).with_name("valuation_drivers.py"))
    expected = {path.name: sha256(path.read_bytes()).hexdigest() for path in sources}
    read = Path.read_bytes
    monkeypatch.setattr(
        Path, "read_bytes", lambda path: b"new checkout" if path in sources else read(path)
    )
    run(tmp_path, "2024-02-02", TEST=issuer(filing(2023)))
    assert records(tmp_path, "origins")[0]["model"] == expected


def test_prospective_loss_bounds_and_split_invariance(tmp_path, monkeypatch):
    a, b = filing(2023), filing(2024, 1.5)
    issued = run(tmp_path, "2024-02-02", TEST=issuer(a))
    eps = issued["issuerEvidence"]["early.eps"]["blendVsControl"]
    assert eps["registered"] == eps["changed"] == eps["issuers"] == 1
    assert eps["observed"] == 0 and eps["observedMean"] is None
    assert eps["allBounds"] == pytest.approx([-0.05, 0.05])
    equal = issued["issuerEvidence"]["early.eps"]["blendVsEqual"]
    assert equal["changed"] == 0 and equal["allBounds"] == [0, 0]
    assert issued["issuerEvidence"]["late.eps"]["blendVsControl"]["allBounds"] is None
    assert issued["issuerEvidence"]["early.eps"]["correctedVsAdaptive"]["registered"] == 0
    monkeypatch.setattr(vf.sec, "_split_events", lambda symbol: [(vf.date(2024, 6, 1), 2.0)])
    updated = issuer(a | {"eps": 1, "shares": 200}, b | {"shares": 200, "cashMargin": None})
    updated["pending"] = None
    report = run(tmp_path, "2025-02-02", TEST=updated)
    resolved = report["issuerEvidence"]["early.eps"]["blendVsControl"]
    assert resolved["observed"] == 1
    assert resolved["observedMean"] == pytest.approx(-0.05)
    assert resolved["allBounds"] == pytest.approx([-0.05, -0.05])
    cash = report["issuerEvidence"]["early.cash"]["blendVsControl"]
    assert cash["observed"] == 0 and cash["unverified"] == 1
    assert cash["allBounds"] == pytest.approx([-0.05, 0.05])


def test_multiple_years_keep_equal_issuer_weight_even_with_gaps(tmp_path):
    a, b, c = filing(2022), filing(2023, 3), filing(2024, 4)
    run(tmp_path, "2023-02-02", A=issuer(a))
    second = issuer(a, b)
    second["pending"]["adaptive"]["epsProxy"] = 4
    second["pending"]["correction"] = {"eps": {"estimate": 3.75}}
    run(tmp_path, "2024-02-02", A=second, B=issuer(b | {"eps": 2}))
    end = issuer(b, c)
    end["pending"] = None
    partial = run(tmp_path, "2025-02-02", A=end)
    ev = partial["issuerEvidence"]["early.eps"]["blendVsControl"]
    assert ev["registered"] == 3 and ev["issuers"] == 2
    assert ev["observed"] == 2 and ev["observedIssuers"] == 1
    assert ev["unverified"] == 1
    assert ev["allBounds"] == pytest.approx([-0.05, 0])
    other = issuer(b | {"eps": 2}, c | {"eps": 2})
    other["pending"] = None
    final = run(tmp_path, "2025-02-03", A=end, B=other)
    eps = final["issuerEvidence"]["early.eps"]
    assert eps["blendVsControl"]["observedMean"] == pytest.approx(0)
    assert eps["blendVsControl"]["allBounds"] == pytest.approx([0, 0])
    assert eps["correctedVsAdaptive"]["observedMean"] == pytest.approx(0.025)
    assert final["blendVsControl"]["early.eps"]["lower"] == 2


def test_future_annual_score_does_not_enter_evidence(tmp_path):
    a, b = filing(2023), filing(2024)
    run(tmp_path, "2024-02-02", A=issuer(a))
    run(tmp_path, "2025-02-02", A=issuer(a, b) | {"pending": None})
    with pytest.raises(ValueError, match="observation"):
        run(tmp_path, "2025-02-01", A=issuer(a, b))


def test_equal_blend_uses_exact_registration_arithmetic(tmp_path):
    first = issuer(filing(2023))
    first["pending"]["median"]["ownerCashPerShare"] = -0.1
    first["pending"]["adaptive"]["ownerCashPerShare"] = 0.2
    report = run(tmp_path, "2024-02-02", TEST=first)
    cash = report["issuerEvidence"]["early.cash"]["blendVsEqual"]
    assert cash["changed"] == 0 and cash["allBounds"] == [0, 0]


def test_no_evidence_before_registration(tmp_path):
    run(tmp_path, "2024-02-02", TEST=issuer(filing(2023)))
    with pytest.raises(ValueError, match="registration"):
        run(tmp_path, "2024-02-01")
