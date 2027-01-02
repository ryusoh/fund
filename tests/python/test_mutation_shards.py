"""The Python mutation matrix must partition the exact scope and fail closed."""

import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from scripts.agents import mutation_shards as shards


def test_cost_order_spreads_large_functions_without_losing_keys():
    costs = {f"x_heavy__mutmut_{i}": 10.0 for i in range(6)}
    costs.update({f"x_light__mutmut_{i}": 0.01 for i in range(15000)})
    count, assigned = shards.assign(costs)
    assert count == 3
    assert Counter(assigned.values()) == {0: 5002, 1: 5002, 2: 5002}
    assert [assigned[f"x_heavy__mutmut_{i}"] for i in range(6)] == [0, 1, 2] * 2
    assert assigned.keys() == costs.keys()
    assert shards.assign(dict(reversed(costs.items()))) == (count, assigned)
    assert shards.assign({"tiny": 1.0}) == (1, {"tiny": 0})
    sparse = dict.fromkeys(costs, -1.0)
    sparse.update({"rare": 0.0, "expensive": 1.0})
    count, assigned = shards.assign(sparse)
    assert count == 2
    assert assigned["rare"] != assigned["expensive"]


def test_prepare_passes_literal_filters_and_only_plans_selected_mutants(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PY_SCOPE", "scripts.one.* scripts.two.x_plus*")
    monkeypatch.setenv("GITHUB_OUTPUT", "outputs")
    source = SimpleNamespace(hash_by_function_name={"f": "hash"}, exit_code_by_key={"a": 1, "b": 0})
    mm = MagicMock()
    mm.collect_source_file_mutation_data.return_value = ([(source, "a", 1)], {"one.py": source})
    mm.estimated_worst_case_time.return_value = 0.5
    with patch.object(shards, "import_module", return_value=mm):
        shards.main(["prepare"])
        mm.collect_source_file_mutation_data.assert_called_once_with(
            mutant_names=["scripts.one.*", "scripts.two.x_plus*"]
        )
        assert json.loads(shards.PLAN.read_text())["files"] == {
            "one.py": {"hashes": {"f": "hash"}, "shards": {"a": 0}}
        }
        assert Path("outputs").read_text().splitlines() == [
            "shards=[0]",
            f"digest={shards.fingerprint(['a'])}",
        ]
        mm.collect_source_file_mutation_data.return_value = ([], {})
        with pytest.raises(ValueError, match="distinct"):
            shards.main(["prepare"])
    with pytest.raises(ValueError, match="unscoped"):
        shards.prepare([])


def test_stage_restores_only_completed_results_assigned_to_this_shard(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = "scripts/one.py"
    (shards.ROOT / "scripts").mkdir(parents=True)
    plan = {path: {"hashes": {"f": "hash"}, "shards": {"a": 0, "b": 1, "c": 0, "d": 0}}}
    shards.PLAN.write_text(json.dumps({"files": plan, "uncovered": False}))
    with pytest.raises(FileNotFoundError):
        shards.stage(0)
    (shards.ROOT / path).touch()
    data = MagicMock(exit_code_by_key={"a": 0, "b": 1, "c": 2, "stale": 0})
    module = MagicMock()
    module.SourceFileMutationData.return_value = data
    with patch.object(shards, "import_module", return_value=module):
        shards.main(["stage", "0"])
        assert data.hash_by_function_name == {"f": "hash"}
        assert data.exit_code_by_key == {"a": 0, "c": None, "d": None}
        data.save.assert_called_once()
        with pytest.raises(ValueError, match="Empty shard"):
            shards.stage(5)


def test_wholly_uncovered_scope_runs_controls_and_records_no_tests(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_OUTPUT", "outputs")
    mm = MagicMock()
    source = MagicMock(hash_by_function_name={"f": "h"}, exit_code_by_key={"a": None, "b": 0})
    mm.collect_source_file_mutation_data.return_value = ([(source, "a", None)], {"one.py": source})
    mm.state().tests_by_mangled_function_name = {"other": {"test_other"}}
    runner = mm.get_mutant_runner.return_value
    runner.run_clean_tests.return_value = 1
    with patch.object(shards, "import_module", return_value=mm):
        with pytest.raises(RuntimeError, match="Clean tests"):
            shards.prepare(["a"])
        assert not shards.PLAN.exists()
        runner.run_clean_tests.return_value = 0
        shards.prepare(["a"])
        mm._check_test_to_mutant_associations.assert_called_with({"one.py": source})
        mm.run_forced_fail_test.assert_called_once_with(runner)
        (shards.ROOT / "one.py").touch()
        mm.SourceFileMutationData.return_value = source
        shards.stage(0)
        assert source.exit_code_by_key == {"a": 33}
        assert "uncovered=true" in Path("outputs").read_text()


def _part(index, lines, **stats):
    root = Path("parts") / f"mutmut-part-{index}"
    root.mkdir(parents=True)
    (root / shards.STATS).write_text(json.dumps(stats))
    (root / shards.RESULTS).write_text("".join(f"    {line}\n" for line in lines))


def test_complete_partition_reproduces_native_reports(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _part(0, ["c: no tests", "a: killed"], total=2, killed=1, survived=0, no_tests=1)
    _part(1, ["b: survived", "d: killed"], total=2, killed=1, survived=1, no_tests=0)
    shards.main(["merge", shards.fingerprint(["c", "d", "a", "b"])])
    assert json.loads((shards.ROOT / shards.STATS).read_text()) == {
        "killed": 2,
        "survived": 1,
        "total": 4,
        "no_tests": 1,
    }
    assert (shards.ROOT / shards.RESULTS).read_text() == "    b: survived\n    c: no tests\n"


@pytest.mark.parametrize(
    ("line", "stats", "reason"),
    [
        ("a: killed", {"total": 1, "killed": 1}, "duplicate"),
        ("c: killed", {"total": 1, "killed": 1}, "unexpected"),
        ("b: not checked", {"total": 1}, "Incomplete"),
        ("b: check was interrupted by user", {"total": 1}, "Incomplete"),
        ("b: killed", {"total": 2, "killed": 2}, "total"),
        ("b: survived", {"total": 1, "killed": 1}, "counts"),
    ],
)
def test_bad_shards_never_publish_a_score(tmp_path, monkeypatch, line, stats, reason):
    monkeypatch.chdir(tmp_path)
    digest = shards.fingerprint(["a", "b"])
    _part(0, ["a: killed"], total=1, killed=1)
    with pytest.raises(ValueError, match="Missing"):
        shards.merge(digest)
    _part(1, [line], **stats)
    with pytest.raises(ValueError, match=reason):
        shards.merge(digest)
    assert not shards.ROOT.exists()


def test_single_artifact_download_extracts_directly_into_parts(tmp_path, monkeypatch):
    """download-artifact v8 flattens a pattern that matches one artifact."""
    monkeypatch.chdir(tmp_path)
    parts = Path("parts")
    parts.mkdir()
    (parts / shards.STATS).write_text(json.dumps({"total": 1, "survived": 1, "killed": 0}))
    (parts / shards.RESULTS).write_text("    only: survived\n")
    with pytest.raises(ValueError, match="Missing"):
        shards.merge(shards.fingerprint(["only", "missing"]))
    shards.merge(shards.fingerprint(["only"]))
    assert (shards.ROOT / shards.RESULTS).read_text() == "    only: survived\n"


def test_plan_distinguishes_sole_test_mapping_from_actual_kill(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_OUTPUT", "outputs")
    source = SimpleNamespace(hash_by_function_name={}, exit_code_by_key={"a": None, "b": None})
    mm = MagicMock()
    mm.collect_source_file_mutation_data.return_value = (
        [(source, "a", None), (source, "b", None)],
        {"one.py": source},
    )
    mm.mangled_name_from_mutant_name.side_effect = lambda name: name
    mm.state().tests_by_mangled_function_name = {
        "a": {"test_a"},
        "b": {"test_a", "test_b"},
        "unselected": {"other"},
    }
    mm.estimated_worst_case_time.return_value = 1
    with patch.object(shards, "import_module", return_value=mm):
        shards.prepare(["a", "b"])
    assert json.loads(shards.PLAN.read_text())["singleTests"] == {"a": "test_a"}
