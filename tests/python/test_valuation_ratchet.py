"""Private synthetic panels exercise both valuation ratchets together."""

import json
from pathlib import Path

import pytest

from scripts.agents.financial_context import describe
from scripts.analysis import valuation_ratchet as gate
from scripts.analysis.eps_ratchet import BURDENS


@pytest.fixture
def trial(tmp_path, monkeypatch):
    bank = tmp_path / "bank"
    study = tmp_path / "study"
    bank.mkdir()
    study.mkdir()
    (bank / "ledger.json").write_text("{}")
    (bank / "tracked.json").write_text('{"W":3}')
    (bank / "used.json").write_text('{"symbols":["W","T","D"],"ciks":[1,2,3]}')
    (study / "issuers.json").write_text('{"N":4}')
    (study / "design.md").write_text("frozen")
    files = {
        "predictions": "kind,id,prediction",
        "incumbent": "kind,id,signal,incumbent,source,revision",
        "independent": "kind,id,symbol,signal,target,sector,weekly,spot,shadow",
        "outcomes": "kind,id,actual,date,gap",
    }
    for kind, target, label in [
        ("price", "2021-12-31", "2022-02-01"),
        ("pe", "2022-12-14", "2022-12-14"),
    ]:
        core = "id,symbol,sector,panel,actual,weekly,spot,shadow,proxy\n"
        for s, p, sector in [
            ("T", "reserve", "technology"),
            ("D", "cohort", "energy"),
            ("W", "tracked", "technology"),
        ]:
            core += f"{s}-2016-12-5,{s},{sector},{p},10,15,12,11,13\n"
            files["predictions"] += f"\n{kind},{s}-2016-12-5,10"
            files["incumbent"] += f"\n{kind},{s}-2016-12-5,2016-12-14,11,archive,{'a'*40}"
        (bank / f"{kind}-benchmark.csv").write_text(core)
        for s in ("N", "W"):
            key = f"{kind},{s}-2017-12-5"
            files["independent"] += f"\n{key},{s},2017-12-14,{target},energy,15,12,11"
            files["predictions"] += f"\n{key},10"
            files["incumbent"] += f"\n{key},2017-12-14,11,production_replay,{'b'*40}"
            files["outcomes"] += f"\n{key},10,{label},"
    for k, v in files.items():
        (study / f"{k}.csv").write_text(v)
    before = {k: 0 for k in BURDENS}
    before.update(feeds=4)
    card = dict(
        incumbent=before,
        candidate=dict(before, feeds=3),
        evidence="audit",
        maintenance="same",
        onboarding="none",
        failure_modes="missing data",
    )
    (study / "operations.json").write_text(json.dumps(card))
    monkeypatch.setattr(
        gate, "PIN", {p.name: gate._digest(p) for p in bank.iterdir() if p.name != "ledger.json"}
    )
    monkeypatch.setattr(gate, "MINIMUM", {"tracked": (1, 1), "independent": (1, 1)})
    return bank, study


def change(path: Path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def test_both_targets(trial, capsys):
    bank, study = trial
    gate.main([])
    policy = json.loads(capsys.readouterr().out)
    assert policy["version"] == 2 and "incumbent" in policy["accuracy"]
    with pytest.raises(SystemExit):
        gate.main(["score"])
    with pytest.raises(ValueError, match="unregistered"):
        gate.run("score", *trial)
    args = ["--bank", str(bank), "--study", str(study)]
    gate.main(["register", *args])
    with pytest.raises(ValueError, match="reserved"):
        gate.run("register", *trial)
    with pytest.raises(ValueError, match="unscored"):
        gate.run("check", *trial)
    first = gate.run("score", *trial)
    assert gate.run("score", *trial) == first
    assert first["eligible"]
    gate.main(["check", *args])
    for x in first["results"].values():
        assert x["accuracy"] and not x["simplification"]
        assert x["proxy"]["n"] == 3
        assert x["incumbent_sources"] == {"archive": 3, "production_replay": 2}
        assert x["comparisons"]["incumbent"]["tracked"]["changed"] == 2
        assert x["comparisons"]["spot"]["tracked"]["changed"] == 2
    change(study / "outcomes.csv", ",10,", ",11,")
    with pytest.raises(ValueError, match="changed settlement"):
        gate.run("score", *trial)


def test_simplification_boundary(trial):
    bank, study = trial
    p = study / "predictions.csv"
    change(p, ",10", ",11")
    (study / "rerun.csv").write_bytes(p.read_bytes())
    gate.run("register", *trial)
    result = gate.run("score", *trial)
    assert all(r["simplification"] and not r["accuracy"] for r in result["results"].values())
    assert result["eligible"]
    change(study / "design.md", "frozen", "revised")
    with pytest.raises(ValueError, match="changed submission"):
        gate.run("score", *trial)


def test_incomplete_target_blocks_review(trial):
    bank, study = trial
    gate.run("register", *trial)
    change(
        study / "outcomes.csv",
        "price,N-2017-12-5,10,2022-02-01,",
        "price,N-2017-12-5,,,unavailable",
    )
    result = gate.run("score", *trial)
    assert result["results"]["price"]["gaps"] == 1
    assert result["results"]["pe"]["accuracy"] and not result["eligible"]
    with pytest.raises(SystemExit, match="1"):
        gate.main(["check", "--bank", str(bank), "--study", str(study)])


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        ("design.md", "frozen", " "),
        ("issuers.json", '"N"', '"W"'),
        ("issuers.json", "4", "3"),
        ("issuers.json", "4", "false"),
        ("issuers.json", "4", '4,"Q":4'),
        ("operations.json", "audit", " "),
        ("operations.json", "incumbent", "shadow"),
        ("incumbent.csv", "price,T", "price,Q"),
        ("incumbent.csv", "price,T", "price,D"),
        ("incumbent.csv", "2016-12-14", "2015-12-14"),
        ("incumbent.csv", "2016-12-14", "2016-12-15"),
        ("incumbent.csv", "2017-12-14", "2017-12-13"),
        ("incumbent.csv", ",11,", ",0,"),
        ("incumbent.csv", ",11,", ",nan,"),
        ("incumbent.csv", "archive", "proxy"),
        ("incumbent.csv", "production_replay", "shadow"),
        ("incumbent.csv", "a" * 40, "head"),
        ("predictions.csv", ",10", ",nan"),
        ("predictions.csv", ",10", ",0"),
        ("predictions.csv", "price,T", "price,D"),
        ("predictions.csv", "pe,T", "pe,Z"),
        ("independent.csv", "N-2017", "Z-2017"),
        ("independent.csv", "N-2017-12-5,N", "Z-2017-12-5,Z"),
        ("independent.csv", "2017-12-14", "2017-12-01"),
        ("independent.csv", "2021-12-31", "2024-12-31"),
        ("independent.csv", "2022-12-14", "2022-01-01"),
        ("independent.csv", ",15,", ",inf,"),
        ("independent.csv", "N-2017-12-5,N", "W-2018-12-5,W"),
    ],
)
def test_reject_before_registration(trial, file, old, new):
    bank, study = trial
    change(study / file, old, new)
    with pytest.raises(ValueError):
        gate.run("register", *trial)
    assert (bank / "ledger.json").read_text() == "{}"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("2022-02-01", "2021-12-31"),
        ("2022-12-14", "2022-12-13"),
        ("10,2022-02-01,", "10,2022-02-01,gap"),
        ("price,N", "price,Q"),
    ],
)
def test_label_clocks(trial, old, new):
    gate.run("register", *trial)
    change(trial[1] / "outcomes.csv", old, new)
    with pytest.raises(ValueError):
        gate.run("score", *trial)


def test_bank_drift(trial):
    change(trial[0] / "pe-benchmark.csv", "15", "16")
    with pytest.raises(ValueError, match="changed benchmark"):
        gate.run("register", *trial)


def test_routing():
    for module in ("valuation_ratchet", "joint_shadow", "exit_pe_shadow"):
        research = describe([f"scripts/analysis/{module}.py"])["research"]
        assert "scripts.analysis.valuation_ratchet" in research["invariant"]


def test_new_submission_may_not_reuse_an_issuer(trial):
    gate.run("register", *trial)
    change(trial[1] / "predictions.csv", ",10", ",11")
    with pytest.raises(ValueError, match="previously reserved issuer"):
        gate.run("register", *trial)


def test_missing_fresh_panel(trial):
    change(
        trial[1] / "independent.csv",
        "\nprice,N-2017-12-5,N,2017-12-14,2021-12-31,energy,15,12,11",
        "",
    )
    with pytest.raises(ValueError, match="need independent"):
        gate.run("register", *trial)


def test_weighting_and_change_threshold():
    rows = [
        dict(symbol="A", actual=10, spot=10, candidate=10.2),
        dict(symbol="A", actual=10, spot=10, candidate=10),
        dict(symbol="B", actual=10, spot=11, candidate=10),
    ]
    score = gate._stats(rows, "spot")
    assert score["changed"] == 2 and score["changed_issuers"] == 2
    assert score["candidate"]["pooled"] > score["candidate"]["issuer"]
    assert score["reference"]["pooled"] < score["reference"]["issuer"]


def test_only_incumbent_drives_review(trial):
    _, study = trial
    # Candidate loses to every research control, but beats the production forecast.
    change(study / "predictions.csv", ",10", ",16")
    change(study / "incumbent.csv", ",11,", ",18,")
    gate.run("register", *trial)
    result = gate.run("score", *trial)
    assert result["eligible"]
    for target in result["results"].values():
        assert target["accuracy"]
        for c in gate.CONTROLS:
            assert not target["comparisons"][c]["all"]["accuracy"]
    change(study / "incumbent.csv", ",18,", ",17,")
    with pytest.raises(ValueError, match="changed submission"):
        gate.run("check", *trial)


def test_research_win_is_insufficient(trial):
    _, study = trial
    change(study / "predictions.csv", ",10", ",10.5")
    change(study / "incumbent.csv", ",11,", ",10,")
    gate.run("register", *trial)
    result = gate.run("score", *trial)
    assert not result["eligible"]
    for target in result["results"].values():
        assert not target["accuracy"]
        assert all(target["comparisons"][c]["all"]["accuracy"] for c in gate.CONTROLS)


@pytest.mark.parametrize(("ratio", "passes"), [("11.01", True), ("11.02", False)])
def test_simplification_budget_applies_against_production(trial, ratio, passes):
    _, study = trial
    # A 1% relative increase over log(11/10) allows a level just above 11.01.
    p = study / "predictions.csv"
    change(p, ",10", "," + ratio)
    (study / "rerun.csv").write_bytes(p.read_bytes())
    gate.run("register", *trial)
    result = gate.run("score", *trial)
    assert result["eligible"] is passes
    for target in result["results"].values():
        assert target["simplification"] is passes
        assert not target["accuracy"]


def test_legacy_replay_requires_existing_receipt(trial):
    bank, study = trial
    change(study / "operations.json", "incumbent", "shadow")
    (study / "incumbent.csv").unlink()
    with pytest.raises(ValueError, match="missing incumbent"):
        gate.run("register", *trial)
    # Preserve the original format and the old veto by any control.
    change(study / "predictions.csv", ",10", ",11")
    files = ("design.md", "issuers.json", "independent.csv", "predictions.csv", "operations.json")
    hashes = {f: gate._digest(study / f) for f in files}
    receipt = dict(
        version=1,
        kinds=["pe", "price"],
        issuers={"N": 4},
        operations=dict(automated=True, no_increase=True, simpler=True, identical=False),
        hashes=hashes,
    )
    path = bank / "ledger.json"
    path.write_text(json.dumps({hashes["predictions.csv"]: dict(receipt=receipt)}))
    result = gate.run("score", *trial)
    assert not result["eligible"]
    for target in result["results"].values():
        assert "incumbent_sources" not in target
        assert set(target["comparisons"]) == set(gate.CONTROLS)
    saved = path.read_bytes()
    assert gate.run("check", *trial) == result
    assert saved == path.read_bytes()
