"""Synthetic checks of the private FY3–5 research gate."""

import csv
import json

import pytest

from scripts.analysis import eps_ratchet as gate


def write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def row(panel, i, h):
    return dict(
        panel=panel,
        symbol=f"S{i}",
        signal="2019-06-01",
        h=str(h),
        target=f"{2018+h}-12-31",
        fy2="2020-12-31",
        quote="2019-05-30",
        bounded=100,
        cap30=100 * 1.01 ** (h - 2),
        cik=i,
    )


@pytest.fixture()
def study(tmp_path, monkeypatch):
    bank = tmp_path / "bank"
    bank.mkdir()
    core = [
        row(p, i, h)
        for p in ("tracked", "tech", "diverse")
        for i in range(1, 11)
        for h in (3, 4, 5)
    ]
    fresh = [row("independent", i, h) for i in range(11, 31) for h in (3, 4, 5)]

    def labels(rows):
        return [dict(r, provider=135, label_date=f"{2019+int(r['h'])}-04-01") for r in rows]

    write(bank / "core.csv", core)
    write(bank / "core-outcomes.csv", labels(core))
    (bank / "used.json").write_text(json.dumps(dict(symbols=["OLD"], ciks=list(range(1, 11)))))
    monkeypatch.setattr(gate, "PIN", {f: gate._sha(bank / f) for f in gate.PIN})
    write(tmp_path / "independent.csv", fresh)
    write(tmp_path / "predictions.csv", [dict(r, prediction=120) for r in core + fresh])
    write(tmp_path / "outcomes.csv", labels(fresh))
    counts = dict.fromkeys(gate.BURDENS, 0)
    card = dict(
        bounded=dict(counts, tuned_parameters=2),
        candidate=dict(counts, tuned_parameters=1),
        maintenance="one limit",
        onboarding="one feed",
        evidence="fixture",
        failure_modes="missing estimates",
    )
    (tmp_path / "operations.json").write_text(json.dumps(card))
    return bank, tmp_path


def test_register_score_replay_and_close(study, capsys):
    bank, path = study
    args = ["--bank", str(bank), "--study", str(path)]
    gate.main([])
    assert json.loads(capsys.readouterr().out)["version"] == 4
    with pytest.raises(SystemExit):
        gate.main(["register"])
    with pytest.raises(FileNotFoundError):
        gate.run("score", bank, path)
    gate.main(["register", *args])
    assert len(json.loads(capsys.readouterr().out)["ciks"]) == 20
    with pytest.raises(ValueError, match="previously used"):
        gate.run("register", bank, path)
    gate.main(["score", *args])
    report = json.loads(capsys.readouterr().out)
    assert len(report["tests"]) == 8 and all(report["tests"].values())
    assert report["panels"]["tracked"]["bounded"]["decisions"] == 10
    assert report["min_leave"] == 20 and report["tracked_interval"] == [20, 20]
    assert gate.run("score", bank, path) == report
    outcomes = path / "outcomes.csv"
    labels = list(gate._rows(outcomes).values())
    labels[0].update(provider="", label_date="")
    write(outcomes, labels)
    with pytest.raises(ValueError, match="changed settlement"):
        gate.run("score", bank, path)


@pytest.mark.parametrize(
    "field,change,problem",
    [
        ("predictions.csv", dict(quote="2018-01-01"), "vintage drift"),
        ("predictions.csv", dict(prediction="NaN"), "nonfinite"),
        ("predictions.csv", dict(target="2025-01-01"), "coverage"),
        ("independent.csv", dict(cik=0), "invalid independent"),
        ("independent.csv", dict(cik=15), "changed issuer"),
        ("independent.csv", dict(quote="2019-06-01"), "clock"),
        ("independent.csv", dict(quote="2019-05-29"), "mixed fiscal"),
        ("independent.csv", dict(cap30=150), "benchmark levels"),
        ("independent.csv", dict(cap30=100), "benchmark path"),
        (
            "independent.csv",
            dict(target="2021-12-30", h="4", fy2="2019-12-31"),
            "duplicate or invalid horizon",
        ),
        ("independent.csv", dict(n="4"), "registration mismatch"),
        ("outcomes.csv", dict(label_date="2021-12-31"), "outcome clock"),
        ("outcomes.csv", dict(target="2022-01-01"), "coverage"),
    ],
)
def test_malformed(study, field, change, problem):
    bank, path = study
    gate.run("register", bank, path)
    file = path / field
    rows = list(gate._rows(file).values())
    rows[0].update(change)
    write(file, rows)
    with pytest.raises(ValueError, match=problem):
        gate.run("score", bank, path)


def test_issuer_and_input_integrity(study):
    bank, path = study
    fresh = gate._rows(path / "independent.csv")
    with pytest.raises(ValueError, match="three horizons"):
        gate._cohort(dict(list(fresh.items())[1:]))
    for r in fresh.values():
        if r["symbol"] == "S11":
            r["cik"] = 12
    with pytest.raises(ValueError, match="duplicate issuer"):
        gate._cohort(fresh)
    write(path / "independent.csv", list(fresh.values()) * 2)
    with pytest.raises(ValueError, match="duplicate fiscal"):
        gate.run("register", bank, path)
    (bank / "core.csv").write_text("")
    with pytest.raises(ValueError, match="changed benchmark"):
        gate.run("register", bank, path)


def test_fail_closed_and_ties(study):
    bank, path = study
    with pytest.raises(ValueError, match="no independent"):
        gate.verdict({})
    gate.run("register", bank, path)
    panels = gate._settle(bank, path, gate._register(bank, path, False)[0])
    for r in panels["independent"]:
        r["candidate"] = float(r['cap30'])
    tests = gate.verdict(panels)["tests"]
    assert tests["independent"] and not tests["simpler"] and not tests["material"]
    for r in panels["independent"]:
        r["candidate"] = 100
    assert not gate.verdict(panels)["tests"]["independent"]
    for r in panels["tracked"]:
        r["candidate"] = 102 if r["symbol"] == "S1" else 101.99
    stats = gate._compare(panels["tracked"], "bounded")
    assert stats["decisions"] == stats["issuers"] == 1
    assert not gate.verdict(panels)["tests"]["material"]


def simplified(study, prediction=99.75):
    bank, path = study
    for file in (bank / "core.csv", path / "independent.csv", path / "predictions.csv"):
        rows = list(gate._rows(file).values())
        for r in rows:
            r["cap30"] = 100
            if "prediction" in r:
                r["prediction"] = prediction
        write(file, rows)
    gate.PIN["core.csv"] = gate._sha(bank / "core.csv")
    (path / "rerun.csv").write_bytes((path / "predictions.csv").read_bytes())


@pytest.mark.parametrize("prediction,eligible", [(100, True), (99.75, True), (99.64, False)])
def test_simpler_noninferiority(study, prediction, eligible):
    bank, path = study
    simplified(study, prediction)
    gate.run("register", bank, path)
    report = gate.run("score", bank, path)
    assert report["routes"] == dict(accuracy=False, simplification=eligible)
    assert (report["decision"] == "eligible for independent review") is eligible
    assert report["version"] == 4 and not report["tests"]["material"]
    assert gate.run("score", bank, path) == report


@pytest.mark.parametrize("problem", ["llm_calls", "feeds", "manual_steps", "rerun", "tie"])
def test_burden_or_replay_blocks_tradeoff(study, problem):
    bank, path = study
    simplified(study)
    file = path / "operations.json"
    card = json.loads(file.read_text())
    if problem == "tie":
        card["candidate"] = card["bounded"]
    elif problem == "rerun":
        (path / "rerun.csv").write_text("different")
    else:
        card["candidate"][problem] = 1
    file.write_text(json.dumps(card))
    gate.run("register", bank, path)
    report = gate.run("score", bank, path)
    assert not any(report["routes"].values())


def test_preregister_card_and_replay_legacy(study):
    bank, path = study
    file = path / "operations.json"
    card = json.loads(file.read_text())
    file.write_text(json.dumps(dict(card, maintenance="")))
    with pytest.raises(ValueError, match="maintenance"):
        gate.run("register", bank, path)
    card["candidate"]["feeds"] = -1
    file.write_text(json.dumps(card))
    with pytest.raises(ValueError, match="feeds"):
        gate.run("register", bank, path)
    file.unlink()
    with pytest.raises(FileNotFoundError):
        gate.run("register", bank, path)
    receipt = dict(
        gate._cohort(gate._rows(path / "independent.csv")),
        reference=gate._sha(path / "independent.csv"),
        predictions=gate._sha(path / "predictions.csv"),
    )
    gate._freeze(bank / "receipts" / (receipt["predictions"] + ".json"), receipt)
    assert gate.run("score", bank, path)["version"] == 2


def test_issuer_uncertainty_and_missing_horizons(study):
    bank, path = study
    simplified(study, 100)
    gate.run("register", bank, path)
    (path / "rerun.csv").unlink()
    with pytest.raises(ValueError, match="registration mismatch"):
        gate.run("score", bank, path)
    simplified(study, 100)
    panels = gate._settle(bank, path, gate._register(bank, path, False)[0])
    for r in panels["tracked"]:
        if r["symbol"] == "S2":
            r["candidate"] = 97
    panels["independent"] = [r for r in panels["independent"] if r["h"] != "5"]
    result = gate._review(
        panels, gate.verdict(panels), gate._operations(path, gate._sha(path / "predictions.csv"))
    )
    assert result["safety"]["tracked"]["pooled_slack"] > 0
    assert result["safety"]["tracked"]["lower_slack"] < 0
    assert result["operational_tests"]["accuracy_budget"]
    assert not result["diagnostics"]["lower_budget_bound"]
    assert not result["operational_tests"]["independent_horizons"]


def test_v4_diagnostics_do_not_veto_and_v3_replay(study):
    bank, path = study
    data = gate.run("register", bank, path)
    panels = gate._settle(bank, path, gate._register(bank, path, False)[0])
    for r in panels["tracked"]:
        r["candidate"] = 135 if r["symbol"] == "S1" else 98
        r["cap30"] = 100
    result = gate._review(panels, gate.verdict(panels), data["operations"])
    assert result["routes"]["accuracy"]
    assert not result["diagnostics"]["robust_to_any_one_removal"]
    assert not result["diagnostics"]["lower_95_positive"]
    assert not gate._review(panels, gate.verdict(panels), data["operations"], 3)["routes"][
        "accuracy"
    ]
    receipt = bank / "receipts" / (data["predictions"] + ".json")
    del data["version"]
    receipt.write_text(json.dumps(data))
    assert gate.run("score", bank, path)["version"] == 3
