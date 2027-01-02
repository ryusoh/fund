"""Keep unresolved findings across scope changes without recycling old evidence."""

import json
from datetime import date
from pathlib import Path

import pytest


def _js(status="Survived", *, name="js/one.js", source="a > b", identifier="0", covered=("a",)):
    mutant = dict(
        id=identifier,
        status=status,
        mutatorName="EqualityOperator",
        replacement=">=",
        location={"start": {"line": 1, "column": 2}, "end": {"line": 1, "column": 3}},
        coveredBy=covered,
    )
    report = {
        "files": {name: {"source": source, "mutants": [mutant]}},
        "testFiles": {"tests/js/one.js": {"tests": [{"id": "a", "name": "orders input"}]}},
    }
    path = Path("reports/mutation/mutation.json")
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report))


def _run(engine, day=1):
    from scripts.agents import mutation_history

    mutation_history.record(engine, date(2026, 1, day))
    folder = "reports/mutation" if engine == "stryker" else "mutants"
    return json.loads((Path(folder) / "observations.json").read_text())


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_SHA", "c" * 40)
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    monkeypatch.setenv("JS_SCOPE", "js/one.js,js/other.js")


def test_js_survivor_age_survives_scope_rotation_and_inconclusive_runs(monkeypatch):
    _js()
    report = _run("stryker")
    assert report["commit"] == "c" * 40 and report["run"] == "123"
    assert not report["historyAvailable"]
    monkeypatch.setenv("GITHUB_RUN_ID", "456")
    (first,) = report["observations"]
    assert first["newSurvivor"] and first["ageDays"] == 0
    assert first["singleTest"] == "tests/js/one.js::orders input"
    _js("NoCoverage", name="js/other.js", covered=())
    other = _run("stryker", 8)
    assert other["counts"] == {"NoCoverage": 1}
    assert other["historyAvailable"] and other["run"] == "456"
    (second,) = other["observations"]
    assert second["path"] == "js/other.js" and second["singleTest"] is None
    _js("Timeout")
    assert _run("stryker", 9)["counts"] == {"Timeout": 1}
    _js(identifier="7", covered=("a", "b"))
    (again,) = _run("stryker", 15)["observations"]
    assert again["id"] == first["id"] and again["ageDays"] == 14
    assert again["firstSurvived"] == "2026-01-01" and not again["newSurvivor"]
    assert again["singleTest"] is None
    _js("Killed")
    assert _run("stryker", 16)["counts"] == {"Killed": 1}
    _js()
    assert _run("stryker", 22)["observations"][0]["newSurvivor"]
    _js(source="c > d")
    assert _run("stryker", 23)["observations"][0]["id"] != first["id"]


@pytest.mark.parametrize("status", ["CompileError", "RuntimeError", "Ignored"])
def test_js_invalid_and_excluded_results_are_distinct(status):
    _js(status)
    report = _run("stryker")
    assert report["counts"] == {status: 1}
    assert report["observations"][0]["firstSurvived"] is None


def _py(status="survived", *, digest="aabbcc"):
    root = Path("mutants")
    root.mkdir(exist_ok=True)
    key = "scripts.cash.x_total__mutmut_1"
    plan = {
        "files": {"scripts/cash.py": {"hashes": {"x_total": digest}, "shards": {key: 0}}},
        "singleTests": {"scripts.cash.x_total": "test_cash.py::test_total"},
    }
    (root / "plan.json").write_text(json.dumps(plan))
    parts = Path("parts/mutmut-part-0")
    parts.mkdir(parents=True, exist_ok=True)
    (parts / "mutmut-results.txt").write_text(f"    {key}: {status}\n")


def test_python_uses_planned_function_fingerprint_and_includes_kills():
    _py("no tests")
    (initial,) = _run("mutmut")["observations"]
    assert initial["path"] == "scripts/cash.py" and initial["status"] == "no tests"
    _py()
    (result,) = _run("mutmut", 3)["observations"]
    assert result["id"] == initial["id"] and result["newSurvivor"] and result["ageDays"] == 0
    assert result["singleTest"] == "test_cash.py::test_total"
    _py("skipped")
    assert _run("mutmut", 5)["counts"] == {"skipped": 1}
    _py()
    assert _run("mutmut", 7)["observations"][0]["ageDays"] == 4
    _py("killed")
    assert _run("mutmut", 8)["counts"] == {"killed": 1}
    _py()
    assert _run("mutmut", 9)["observations"][0]["newSurvivor"]
    _py(digest="ffff")
    assert _run("mutmut", 10)["observations"][0]["id"] != result["id"]


def test_incomplete_or_empty_input_does_not_erase_cache():
    _py()
    _run("mutmut")
    cache = Path(".mutation-state/mutmut.json")
    first = cache.read_bytes()
    _py("not checked")
    with pytest.raises(ValueError):
        _run("mutmut", 4)
    assert cache.read_bytes() == first
    Path("parts/mutmut-part-0/mutmut-results.txt").write_text("")
    with pytest.raises(ValueError):
        _run("mutmut", 5)
    assert cache.read_bytes() == first
    _js()
    Path("reports/mutation/mutation.json").write_text('{"files":{}}')
    with pytest.raises(ValueError):
        _run("stryker")


@pytest.mark.parametrize(
    "line", ["scripts.cash.x_total__mutmut_1: killed", "scripts.extra.x_total__mutmut_2: survived"]
)
def test_history_rejects_duplicate_or_unplanned_shard_rows(line):
    _py()
    with Path("parts/mutmut-part-0/mutmut-results.txt").open("a") as stream:
        print(line, file=stream)
    with pytest.raises(ValueError):
        _run("mutmut")
    assert not Path(".mutation-state/mutmut.json").exists()


def test_incremental_report_reuses_only_the_requested_files_and_whole_mutation_ranges(monkeypatch):
    _js()
    (old,) = _run("stryker")["observations"]
    cache = Path(".mutation-state/stryker.json")
    untouched = json.loads(cache.read_text())[old["id"]]
    path = Path("reports/mutation/mutation.json")
    report = json.loads(path.read_text())
    old_mutant = report["files"]["js/one.js"]["mutants"][0]
    old_mutant["status"] = "Killed"

    def mutate(identifier, start, end):
        return dict(
            old_mutant,
            id=identifier,
            status="Survived",
            location={"start": {"line": start, "column": 1}, "end": {"line": end, "column": 3}},
        )

    report["files"].update(
        {
            "js/one.js": {
                "source": "a > b\nx > y\nz > w\ny != x",
                "mutants": [
                    old_mutant,
                    mutate("current", 2, 2),
                    mutate("overlap", 2, 3),
                    mutate("other-hunk", 4, 4),
                ],
            },
            "js/rotated.js": {"source": "a\nb", "mutants": [mutate("rotated", 1, 2)]},
            "js/omitted.js": {"source": "q", "mutants": [mutate("omitted", 1, 1)]},
            "../not-a-file.js": {"source": "r", "mutants": [mutate("unsafe", 1, 1)]},
        }
    )
    report["config"] = {"mutate": ["js/omitted.js", "../not-a-file.js"]}
    path.write_text(json.dumps(report))
    monkeypatch.setenv("JS_SCOPE", "js/one.js:2-2,js/one.js:4-4,js/rotated.js")
    observed = _run("stryker", 8)
    assert {r["mutant"] for r in observed["observations"]} == {"current", "rotated", "other-hunk"}
    assert observed["counts"] == {"Survived": 3}
    assert json.loads(cache.read_text())[old["id"]] == untouched


@pytest.mark.parametrize(
    "scope", ["", "js/absent.js", "js/one.js:2-2", "js/one.js:2-1,js/other.js"]
)
def test_missing_or_invalid_js_scope_never_overwrites_history(monkeypatch, scope):
    _js()
    _run("stryker")
    cache = Path(".mutation-state/stryker.json")
    saved = cache.read_bytes()
    monkeypatch.setenv("JS_SCOPE", scope)
    with pytest.raises(ValueError):
        _run("stryker", 8)
    assert cache.read_bytes() == saved


def test_weekly_findings_distinguish_risk_domains(monkeypatch):
    path = "js/transactions/performanceCurrency.js"
    monkeypatch.setenv("JS_SCOPE", path)
    _js(name=path)
    assert _run("stryker")["observations"][0]["riskDomain"] == "performance"
    _py()
    assert _run("mutmut")["observations"][0]["riskDomain"] == "other"


def test_rotation_has_a_known_domain_in_both_languages():
    from scripts.agents.mutation_diff_scope import FINANCIAL_ROTATION, PY_FINANCIAL_ROTATION
    from scripts.agents.mutation_history import _risk_domain

    modules = [name.removesuffix(".*").replace(".", "/") + ".py" for name in PY_FINANCIAL_ROTATION]
    domains = {_risk_domain(path) for path in (*modules, *FINANCIAL_ROTATION)}
    assert domains == {"fx", "performance", "portfolio", "valuation"}
