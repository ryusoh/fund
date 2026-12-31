"""Tests for scripts.agents.check_bot_pr_hygiene — automated commit checks."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.agents.check_bot_pr_hygiene import _is_stray_artifact, find_violations, main

BOT_NAME = "google-labs-jules[bot]"
BOT_EMAIL = "161369871+google-labs-jules[bot]@users.noreply.github.com"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


def _commit(repo: Path, message: str, bot: bool = True, allow_empty: bool = False) -> None:
    name = BOT_NAME if bot else "Dev"
    email = BOT_EMAIL if bot else "dev@example.com"
    args = ["-c", f"user.email={email}", "-c", f"user.name={name}", "commit", "-m", message]
    if allow_empty:
        args.append("--allow-empty")
    _git(repo, *args)


def _write_and_commit(repo: Path, path: str, content: str, message: str, bot: bool = True) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    _git(repo, "add", path)
    _commit(repo, message, bot=bot)


def _seed_file_on_main(repo: Path, path: str, content: str) -> None:
    """Commit a file as a human on main, then fast-forward the bot branch to it."""
    _git(repo, "checkout", "main")
    _write_and_commit(repo, path, content, "seed", bot=False)
    _git(repo, "checkout", "bot-branch")
    _git(repo, "merge", "main")


@pytest.fixture(scope="module")
def _template_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the base git repo once per module instead of 4x git spawns per test."""
    base: Path = Path(tmp_path_factory.mktemp("hygiene_template")) / "repo"
    base.mkdir()
    _git(base, "init", "-b", "main")
    (base / "README.md").write_text("x\n")
    _git(base, "add", "README.md")
    _commit(base, "init", bot=False)
    _git(base, "checkout", "-b", "bot-branch")
    return base


@pytest.fixture()
def repo(_template_repo: Path, tmp_path: Path) -> Path:
    """A git repo with one human commit on main and a bot branch checked out."""
    dest = tmp_path / "repo"
    shutil.copytree(_template_repo, dest)
    return dest


def test_clean_bot_test_addition_passes(repo: Path) -> None:
    _write_and_commit(
        repo, "tests/python/test_new.py", "def test_x():\n    assert True\n", "add tests"
    )
    assert find_violations(repo, "main") == []


def test_bot_python_test_deletion_flagged(repo: Path) -> None:
    _seed_file_on_main(repo, "tests/python/test_new.py", "def test_x():\n    assert True\n")
    _write_and_commit(
        repo, "tests/python/test_new.py", "def test_x():\n    pass\n", "rewrite tests"
    )
    violations = find_violations(repo, "main")
    assert any("test deletion" in v and "tests/python/test_new.py" in v for v in violations)


def test_bot_js_test_deletion_flagged(repo: Path) -> None:
    _seed_file_on_main(repo, "tests/js/widget.test.js", "a\nb\n")
    _write_and_commit(repo, "tests/js/widget.test.js", "a\n", "trim js test")
    violations = find_violations(repo, "main")
    assert any("test deletion" in v and "tests/js/widget.test.js" in v for v in violations)


def test_bot_scripts_test_file_deletion_flagged(repo: Path) -> None:
    _seed_file_on_main(repo, "scripts/test_widget.py", "a = 1\nb = 2\n")
    _write_and_commit(repo, "scripts/test_widget.py", "a = 1\n", "trim scraper test")
    violations = find_violations(repo, "main")
    assert any("test deletion" in v for v in violations)


def test_bot_production_deletion_not_flagged(repo: Path) -> None:
    _write_and_commit(repo, "scripts/portfolio/core.py", "a = 1\nb = 2\n", "add prod code")
    _write_and_commit(repo, "scripts/portfolio/core.py", "a = 1\n", "trim prod code")
    assert find_violations(repo, "main") == []


def test_bot_test_import_and_async_adaptation_allowed(repo: Path) -> None:
    initial = (
        "import { oldHelper } from './helper.js';\n"
        "it('works', () => {\n"
        "    expect(oldHelper()).toBe(1);\n"
        "});\n"
    )
    updated = (
        "import { newHelper, other } from './helper.js';\n"
        "it('works', async () => {\n"
        "    expect(await newHelper()).toBe(1);\n"
        "});\n"
    )
    _write_and_commit(repo, "tests/js/async_widget.test.js", initial, "add test")
    _write_and_commit(repo, "tests/js/async_widget.test.js", updated, "update to async")
    assert find_violations(repo, "main") == []


def test_bot_test_case_reduction_flagged(repo: Path) -> None:
    initial = (
        "it('case 1', () => {\n    expect(1).toBe(1);\n});\n"
        "it('case 2', () => {\n    expect(2).toBe(2);\n});\n"
    )
    reduced = "it('case 1', () => {\n    expect(1).toBe(1);\n});\n"
    _seed_file_on_main(repo, "tests/js/cases.test.js", initial)
    _write_and_commit(repo, "tests/js/cases.test.js", reduced, "drop 1 case")
    violations = find_violations(repo, "main")
    assert any("reduces test cases (2 -> 1)" in v for v in violations)


def test_bot_test_assertion_reduction_flagged(repo: Path) -> None:
    initial = "it('case 1', () => {\n    expect(1).toBe(1);\n    expect(2).toBe(2);\n});\n"
    reduced = "it('case 1', () => {\n    expect(1).toBe(1);\n});\n"
    _seed_file_on_main(repo, "tests/js/asserts.test.js", initial)
    _write_and_commit(repo, "tests/js/asserts.test.js", reduced, "drop 1 assert")
    violations = find_violations(repo, "main")
    assert any("reduces assertions (2 -> 1)" in v for v in violations)


def test_bot_test_file_removal_flagged(repo: Path) -> None:
    _seed_file_on_main(repo, "tests/js/temp.test.js", "it('temp', () => expect(1).toBe(1));\n")
    target = repo / "tests/js/temp.test.js"
    target.unlink()
    _git(repo, "rm", "tests/js/temp.test.js")
    _commit(repo, "remove test file")
    violations = find_violations(repo, "main")
    assert any("test deletion" in v and "temp.test.js was deleted" in v for v in violations)


def test_bot_churn_on_own_additions_allowed(repo: Path) -> None:
    """fund#685: deleting tests the bot added earlier in the same branch is not a
    violation — only the net diff lands, and the base ref's tests are intact."""
    _seed_file_on_main(repo, "tests/js/churn.test.js", "it('base', () => expect(1).toBe(1));\n")
    grown = (
        "it('base', () => expect(1).toBe(1));\n"
        "it('new 1', () => expect(1).toBe(1));\n"
        "it('new 2', () => expect(1).toBe(1));\n"
    )
    _write_and_commit(repo, "tests/js/churn.test.js", grown, "add tests")
    _write_and_commit(
        repo, "tests/js/churn.test.js", "it('base', () => expect(1).toBe(1));\n", "rework"
    )
    _write_and_commit(repo, "tests/js/churn.test.js", grown + "it('new 3', () => {});\n", "re-add")
    assert find_violations(repo, "main") == []


def test_bot_new_test_file_added_then_removed_allowed(repo: Path) -> None:
    _write_and_commit(
        repo, "tests/js/temp.test.js", "it('temp', () => expect(1).toBe(1));\n", "add temp test"
    )
    target = repo / "tests/js/temp.test.js"
    target.unlink()
    _git(repo, "rm", "tests/js/temp.test.js")
    _commit(repo, "remove temp test")
    assert find_violations(repo, "main") == []


def test_bot_mid_branch_dip_below_base_flagged(repo: Path) -> None:
    """Per-commit strictness: dipping below the base count fails even if a later
    commit restores it — revert commits cannot fix a violation."""
    initial = (
        "it('case 1', () => {\n    expect(1).toBe(1);\n});\n"
        "it('case 2', () => {\n    expect(2).toBe(2);\n});\n"
    )
    _seed_file_on_main(repo, "tests/js/dip.test.js", initial)
    _write_and_commit(
        repo, "tests/js/dip.test.js", "it('case 1', () => {\n    expect(1).toBe(1);\n});\n", "dip"
    )
    _write_and_commit(repo, "tests/js/dip.test.js", initial, "restore")
    violations = find_violations(repo, "main")
    assert any("reduces test cases (2 -> 1)" in v for v in violations)


def _write_and_commit_files(repo: Path, files: dict[str, str | None], message: str) -> None:
    """Commit multiple file changes as the bot; None deletes the file."""
    for path, content in files.items():
        target = repo / path
        if content is None:
            target.unlink()
            _git(repo, "rm", path)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
            _git(repo, "add", path)
    _commit(repo, message)


def test_bot_dead_code_removal_with_tests_allowed(repo: Path) -> None:
    """fund#686: removing dead prod code deletes its tests in the same commit."""
    _seed_file_on_main(
        repo, "js/pages/calendar/dead.js", "export function used() {}\nexport function dead() {}\n"
    )
    _seed_file_on_main(
        repo,
        "tests/js/pages/calendar/dead.test.js",
        "it('used', () => expect(1).toBe(1));\nit('dead', () => expect(1).toBe(1));\n",
    )
    _write_and_commit_files(
        repo,
        {
            "js/pages/calendar/dead.js": "export function used() {}\n",
            "tests/js/pages/calendar/dead.test.js": "it('used', () => expect(1).toBe(1));\n",
        },
        "chore(calendar): remove dead code",
    )
    assert find_violations(repo, "main") == []


def test_bot_prod_module_and_test_file_deleted_together_allowed(repo: Path) -> None:
    _seed_file_on_main(repo, "js/old.js", "export function old() {}\n")
    _seed_file_on_main(repo, "tests/js/old.test.js", "it('old', () => expect(1).toBe(1));\n")
    _write_and_commit_files(
        repo, {"js/old.js": None, "tests/js/old.test.js": None}, "chore: remove old module"
    )
    assert find_violations(repo, "main") == []


def test_bot_test_deletion_in_separate_commit_still_flagged(repo: Path) -> None:
    """The exception requires prod deletions in the SAME commit — splitting the
    test deletion into its own commit does not dodge the gate."""
    _seed_file_on_main(
        repo, "js/split.js", "export function used() {}\nexport function dead() {}\n"
    )
    _seed_file_on_main(
        repo,
        "tests/js/split.test.js",
        "it('used', () => expect(1).toBe(1));\nit('dead', () => expect(1).toBe(1));\n",
    )
    _write_and_commit(
        repo, "tests/js/split.test.js", "it('used', () => expect(1).toBe(1));\n", "drop tests"
    )
    _write_and_commit(repo, "js/split.js", "export function used() {}\n", "chore: remove dead code")
    violations = find_violations(repo, "main")
    assert any("reduces test cases (2 -> 1)" in v for v in violations)


def test_bot_empty_commit_flagged(repo: Path) -> None:
    _commit(repo, "responding to feedback", allow_empty=True)
    violations = find_violations(repo, "main")
    assert any("empty commit" in v for v in violations)


def test_bot_zero_content_file_flagged(repo: Path) -> None:
    _write_and_commit(repo, "dummy_file.txt", "", "add placeholder")
    violations = find_violations(repo, "main")
    assert any("placeholder" in v and "dummy_file.txt" in v for v in violations)


def test_nonempty_rename_is_not_a_placeholder(repo: Path) -> None:
    _git(repo, "mv", "README.md", "guide.md")
    _commit(repo, "move the guide")
    assert find_violations(repo, "main") == []


def test_rename_checks_the_destination_and_empty_files(repo: Path) -> None:
    _git(repo, "mv", "README.md", "pr_body.txt")
    _write_and_commit(repo, "empty.md", "", "move a draft and add a placeholder")
    violations = find_violations(repo, "main")
    assert any("stray artifact: pr_body.txt" in v for v in violations)
    assert any("placeholder change: empty.md" in v for v in violations)


@pytest.mark.parametrize(
    ("source", "destination"),
    [
        ("tests/python/test_old.py", "tests/python/test_new.py"),
        ("tests/js/widget.test.js", "tests/js/ui/widget.test.js"),
        ("tests/widget.test.mjs", "tests/browser/widget.test.mjs"),
    ],
)
def test_move_within_suite_keeps_the_original_baseline(
    repo: Path, source: str, destination: str
) -> None:
    python = source.endswith(".py")
    content = (
        "def test_widget():\n    assert 1\n    assert 2\n"
        if python
        else "test('widget', () => {\n    expect(1);\n    expect(2);\n});\n"
    )
    _seed_file_on_main(repo, source, content)
    if destination.endswith(".mjs"):
        (repo / "Makefile").write_text(f"smoke:\n\tnode --test {destination}\n")
        _git(repo, "add", "Makefile")
    _git(repo, "rm", source)
    _write_and_commit(repo, destination, content + "\n", "move tests")
    assert find_violations(repo, "main") == []
    reduced = content.replace("    assert 2\n" if python else "    expect(2);\n", "")
    _write_and_commit(repo, destination, reduced, "drop an assertion after moving")
    assert "reduces assertions (2 -> 1)" in find_violations(repo, "main")[0]


@pytest.mark.parametrize(
    ("removed", "loss"),
    [
        ("    assert 2\n", "reduces assertions"),
        ("def test_two():\n    assert 3\n", "reduces test cases"),
    ],
)
def test_changed_rename_still_checks_losses(repo: Path, removed: str, loss: str) -> None:
    content = "def test_one():\n    assert 1\n    assert 2\n\ndef test_two():\n    assert 3\n"
    _seed_file_on_main(repo, "tests/python/test_old.py", content)
    _git(repo, "rm", "tests/python/test_old.py")
    _write_and_commit(repo, "tests/python/test_new.py", content.replace(removed, ""), "move")
    assert loss in find_violations(repo, "main")[0]


@pytest.mark.parametrize("destination", ["tests/python/hidden.py", "other/test_hidden.py"])
def test_rename_must_keep_test_discoverable(repo: Path, destination: str) -> None:
    content = "def test_one():\n    assert 1\n"
    _seed_file_on_main(repo, "tests/python/test_old.py", content)
    _git(repo, "rm", "tests/python/test_old.py")
    _write_and_commit(repo, destination, content, "move out of pytest")
    assert "test deletion" in find_violations(repo, "main")[0]


def test_node_rename_requires_updating_the_runner(repo: Path) -> None:
    content = "test('widget', () => expect(1));\n"
    _seed_file_on_main(repo, "tests/widget.test.mjs", content)
    _git(repo, "rm", "tests/widget.test.mjs")
    _write_and_commit(repo, "tests/browser/widget.test.mjs", content, "move without runner")
    assert "test deletion" in find_violations(repo, "main")[0]


def test_unittest_rename_preserves_method_assertions(repo: Path) -> None:
    content = "def test_probe(self):\n    self.assertTrue(1)\n    self.assertEqual(1, 1)\n"
    _seed_file_on_main(repo, "tests/python/test_probe.py", content)
    _git(repo, "rm", "tests/python/test_probe.py")
    _write_and_commit(
        repo, "tests/python/test_new.py", content.split("    self.assertEqual")[0], "move"
    )
    assert "reduces assertions" in find_violations(repo, "main")[0]


def test_diagnostic_rename_preserves_the_cli_and_cannot_hide_tests(repo: Path) -> None:
    cli = "if __name__ == '__main__':\n    print('probe')\n"
    test = "def test_one():\n    assert 1\n"
    for name, content in [("widget", cli), ("real", test), ("edited", cli)]:
        _seed_file_on_main(repo, f"scripts/test_{name}.py", content)
    for name, content in [("widget", cli), ("real", test), ("edited", cli + "print(1)\n")]:
        _git(repo, "rm", f"scripts/test_{name}.py")
        _write_and_commit(repo, f"scripts/diagnostics/probe_{name}.py", content, "move probe")
    violations = find_violations(repo, "main")
    assert len(violations) == 2
    assert "test_real.py" in violations[0]
    assert "test_edited.py" in violations[1]


def test_rename_out_of_test_suite_is_a_deletion(repo: Path) -> None:
    _seed_file_on_main(repo, "tests/test_math.py", "def test_math():\n    assert True\n")
    _git(repo, "mv", "tests/test_math.py", "notes.txt")
    _commit(repo, "move test out of suite")
    assert any("test deletion: tests/test_math.py" in v for v in find_violations(repo, "main"))


def test_moving_source_does_not_permit_deleting_its_tests(repo: Path) -> None:
    _seed_file_on_main(repo, "js/math.js", "export const x = 1;\n")
    _seed_file_on_main(repo, "tests/js/math.test.js", "it('x', () => expect(x).toBe(1));\n")
    _git(repo, "mv", "js/math.js", "js/other.js")
    _git(repo, "rm", "tests/js/math.test.js")
    _commit(repo, "move source and drop tests")
    assert any("test deletion: tests/js/math.test.js" in v for v in find_violations(repo, "main"))


def test_bot_stray_artifact_flagged(repo: Path) -> None:
    _write_and_commit(repo, "pr_body.txt", "Some PR body text\n", "perf(transactions): test")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and "pr_body.txt" in v for v in violations)


def test_bot_verify_output_scratch_flagged(repo: Path) -> None:
    # fund#692: the bot committed its 474-line verification dump
    _write_and_commit(repo, "verify_output.txt", "make verify output...\n", "test: add coverage")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and "verify_output.txt" in v for v in violations)


def test_bot_log_file_flagged(repo: Path) -> None:
    _write_and_commit(repo, "run.log", "log line\n", "test: add coverage")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and "run.log" in v for v in violations)


def test_bot_eslint_out_json_scratch_flagged(repo: Path) -> None:
    # fund#695: the bot committed ~6 MB of eslint JSON output
    _write_and_commit(repo, "eslint_out.json", "[]\n", "refactor: cut complexity")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and "eslint_out.json" in v for v in violations)


def test_bot_warn_out_json_scratch_flagged(repo: Path) -> None:
    _write_and_commit(repo, "eslint_warn_out.json", "[]\n", "refactor: cut complexity")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and "eslint_warn_out.json" in v for v in violations)


def test_bot_root_test_scratch_flagged(repo: Path) -> None:
    # fund#703: the bot committed a root-level test scratch script test_hover_coverage.js
    _write_and_commit(
        repo, "test_hover_coverage.js", "console.log(1);\n", "refactor: cut complexity"
    )
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and "test_hover_coverage.js" in v for v in violations)


@pytest.mark.parametrize(
    "path",
    ["commit_message.txt", "commit-message.txt", "commit_msg.txt"],
)
def test_bot_commit_message_draft_flagged(repo: Path, path: str) -> None:
    _write_and_commit(repo, path, "refactor(data-service): draft\n", "chore: probe artifact")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and path in v for v in violations)


@pytest.mark.parametrize("path", ["patch.diff", "scratch.patch", "temp.diff"])
def test_bot_stray_diff_patch_flagged(repo: Path, path: str) -> None:
    _write_and_commit(repo, path, "diff --git a/foo b/foo\n", "chore: probe artifact")
    violations = find_violations(repo, "main")
    assert any("stray artifact" in v and path in v for v in violations)


def test_bot_suppressions_addition_flagged(repo: Path) -> None:
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 1}}}\n',
        "refactor(transactions): add suppression",
    )
    violations = find_violations(repo, "main")
    assert any("complexity ratchet violation" in v and "added suppression" in v for v in violations)


def test_bot_suppressions_increase_flagged(repo: Path) -> None:
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 1}}}\n',
        "init suppressions",
        bot=False,
    )
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 2}}}\n',
        "refactor(transactions): increase count",
        bot=True,
    )
    violations = find_violations(repo, "main")
    assert any(
        "complexity ratchet violation" in v and "increased suppression count" in v
        for v in violations
    )


def test_bot_suppressions_prune_allowed(repo: Path) -> None:
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 1}}}\n',
        "init suppressions",
        bot=False,
    )
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        "{}\n",
        "refactor(transactions): cut complexity",
        bot=True,
    )
    assert find_violations(repo, "main") == []


def test_bot_suppressions_revert_to_base_allowed(repo: Path) -> None:
    _git(repo, "checkout", "main")
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 5}}}\n',
        "init suppressions",
        bot=False,
    )
    _git(repo, "checkout", "bot-branch")
    _git(repo, "merge", "main")
    # Commit 1: bot mistakenly decrements count 5 -> 4
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 4}}}\n',
        "refactor(terminal): cut complexity",
        bot=True,
    )
    # Commit 2: bot reverts count 4 -> 5 back to baseline
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 5}}}\n',
        "refactor(terminal): restore baseline suppressions",
        bot=True,
    )
    assert find_violations(repo, "main") == []


def test_bot_non_architect_suppression_touch_flagged(repo: Path) -> None:
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 1}}}\n',
        "init suppressions",
        bot=False,
    )
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        "{}\n",
        "perf(transactions): optimize loops",
        bot=True,
    )
    violations = find_violations(repo, "main")
    assert any("lane violation: only refactor commits may touch" in v for v in violations)


def test_human_test_deletion_and_empty_commit_ignored(repo: Path) -> None:
    _write_and_commit(repo, "tests/python/test_new.py", "a = 1\nb = 2\n", "add tests", bot=False)
    _write_and_commit(repo, "tests/python/test_new.py", "a = 1\n", "rewrite tests", bot=False)
    _write_and_commit(repo, "pr_body.txt", "notes\n", "add notes", bot=False)
    _write_and_commit(
        repo,
        "eslint-suppressions.json",
        '{"js/foo.js": {"complexity": {"count": 1}}}\n',
        "human suppression",
        bot=False,
    )
    _commit(repo, "human empty commit", bot=False, allow_empty=True)
    assert find_violations(repo, "main") == []


def test_main_returns_1_with_violations(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _commit(repo, "empty", allow_empty=True)
    assert main(["--repo", str(repo), "--base", "main"]) == 1
    assert "empty commit" in capsys.readouterr().out


def test_main_returns_0_when_clean(repo: Path) -> None:
    _write_and_commit(repo, "tests/python/test_new.py", "x = 1\n", "add tests")
    assert main(["--repo", str(repo), "--base", "main"]) == 0


def test_main_returns_0_on_empty_range(repo: Path) -> None:
    _git(repo, "checkout", "main")
    assert main(["--repo", str(repo), "--base", "main"]) == 0


def test_main_returns_2_on_missing_base(repo: Path) -> None:
    assert main(["--repo", str(repo), "--base", "no-such-ref"]) == 2


def test_main_falls_back_to_local_main(repo: Path) -> None:
    """Default base origin/main is absent outside a clone; fall back to main."""
    _commit(repo, "empty", allow_empty=True)
    assert main(["--repo", str(repo)]) == 1


def test_main_returns_2_when_no_main_ref(tmp_path: Path) -> None:
    """With neither origin/main nor main resolvable, exit 2."""
    _git(tmp_path, "init", "-b", "trunk")
    (tmp_path / "README.md").write_text("x\n")
    _git(tmp_path, "add", "README.md")
    _commit(tmp_path, "init", bot=False)
    assert main(["--repo", str(tmp_path)]) == 2


def test_all_stray_artifact_patterns_are_gitignored() -> None:
    """Ensure every artifact pattern rejected by check_bot_pr_hygiene is covered by .gitignore.

    This prevents drift between the hygiene gate and git's staging layer, ensuring
    agents mechanically cannot stage forbidden scratch or verification files.
    """
    repo_root = Path(__file__).resolve().parent.parent.parent
    sample_artifacts = [
        "pr_body.txt",
        "pr_description.txt",
        "pr_title.txt",
        "commit_message.txt",
        "commit-message.txt",
        "commit_msg.txt",
        "precommit.log",
        "verify.log",
        "temp_notes.tmp",
        "scratch.scratch",
        "test.swp",
        "output.txt",
        "verify_output.txt",
        "eslint_out.json",
        "test_output.json",
        "patch.diff",
        "diff.patch",
    ]
    for path in sample_artifacts:
        assert _is_stray_artifact(path), f"{path} should be detected as stray"
    res = subprocess.run(
        ["git", "check-ignore", "--", *sample_artifacts],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    ignored = set(res.stdout.splitlines())
    missing = [path for path in sample_artifacts if path not in ignored]
    assert not missing, f"stray artifacts not covered by .gitignore: {missing}"


@pytest.mark.parametrize(
    "name,email",
    [
        ("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com"),
        ("Bot", "123+dependabot[bot]@users.noreply.github.com"),
        ("copilot[bot]", "bot@example.org"),
        ("Codex", "codex@openai.com"),
    ],
)
def test_automated_identity(repo: Path, name: str, email: str) -> None:
    _git(
        repo,
        "-c",
        f"user.name={name}",
        "-c",
        f"user.email={email}",
        "commit",
        "--allow-empty",
        "-m",
        "empty",
    )
    assert "empty commit" in find_violations(repo, "main")[0]


@pytest.mark.parametrize(
    "trailer",
    [
        "Agent-Authored: codex",
        "Co-authored-by: Claude <noreply@anthropic.com>",
        "Co-authored-by: dependabot[bot] <bot@example.com>",
    ],
)
def test_agent_trailers(repo: Path, trailer: str) -> None:
    _commit(repo, "empty\n\n" + trailer, bot=False, allow_empty=True)
    assert "empty commit" in find_violations(repo, "main")[0]


def test_human_agent_mentions_are_not_attribution(repo: Path) -> None:
    _commit(
        repo,
        "fix: explain Agent-Authored: codex\n\nCo-authored-by: Claude <dev@example.org>",
        bot=False,
        allow_empty=True,
    )
    assert find_violations(repo, "main") == []


@pytest.mark.parametrize(
    "other", ["README.md", "js/unrelated.js", "js/other/widget.js", "scripts/widget.py"]
)
def test_unrelated_removal_does_not_excuse_test_deletion(repo: Path, other: str) -> None:
    _seed_file_on_main(repo, other, "old\n")
    _seed_file_on_main(repo, "tests/js/widget.test.js", "test('x', () => {});\n")
    _write_and_commit_files(repo, {other: None, "tests/js/widget.test.js": None}, "remove")
    assert "test deletion" in find_violations(repo, "main")[0]


def test_python_module_removal_is_scoped_per_test(repo: Path) -> None:
    _seed_file_on_main(repo, "scripts/agents/old.py", "x = 1\n")
    for name in ("old", "keep"):
        _seed_file_on_main(repo, f"tests/python/test_{name}.py", "def test_it(): pass\n")
    _write_and_commit_files(
        repo,
        {
            "scripts/agents/old.py": None,
            "tests/python/test_old.py": None,
            "tests/python/test_keep.py": None,
        },
        "remove",
    )
    errors = find_violations(repo, "main")
    assert len(errors) == 1 and "test_keep.py" in errors[0]


@pytest.mark.parametrize(
    "drop_test,remaining",
    [
        (True, "export const keep = 1;\n"),
        (False, "export const keep = 1;\nexport const old = 2;\n"),
    ],
)
def test_partial_module_removal_cannot_drop_suite_or_trade_comments_for_tests(
    repo: Path, drop_test: bool, remaining: str
) -> None:
    _seed_file_on_main(repo, "js/foo.js", "// old\nexport const keep = 1;\nexport const old = 2;\n")
    _seed_file_on_main(
        repo, "tests/js/foo.test.js", "test('keep', () => {});\ntest('old', () => {});\n"
    )
    _write_and_commit_files(
        repo,
        {
            "js/foo.js": remaining,
            "tests/js/foo.test.js": None if drop_test else "test('keep', () => {});\n",
        },
        "trim",
    )
    assert "test deletion" in find_violations(repo, "main")[0]


@pytest.mark.parametrize("suite", ["tests/js/worker/index.test.js", "tests/js/index.test.js"])
def test_worker_reduction_only_matches_worker_suite(repo: Path, suite: str) -> None:
    source = "worker/src/index.js"
    keep = "export function keep() {}\n"
    test = "it('keep', () => expect(1).toBe(1));\n"
    _seed_file_on_main(repo, source, keep + "export function old() {}\n")
    _seed_file_on_main(repo, suite, test + "it('old', () => expect(2).toBe(2));\n")
    _write_and_commit_files(repo, {source: keep, suite: test}, "remove Worker behavior")
    errors = find_violations(repo, "main")
    if suite == "tests/js/worker/index.test.js":
        assert errors == []
    else:
        assert any("reduces test cases" in error for error in errors)


@pytest.mark.parametrize(
    "unit,metric",
    [
        ("it('case', () => {});\n", "test cases"),
        ("expect(value).toBe(1);\n", "assertions"),
        ("fixture\n", "lines"),
    ],
)
def test_prior_reduction_is_not_charged_to_later_edit(repo: Path, unit: str, metric: str) -> None:
    path = "tests/js/mixed.test.js"
    _seed_file_on_main(repo, path, "// initial\n" + unit * 3)
    _write_and_commit(repo, path, "// initial\n" + unit * 2, "human reduction", bot=False)
    _write_and_commit(repo, path, "// revised\n" + unit * 2, "edit comment")
    assert find_violations(repo, "main") == []
    _write_and_commit(repo, path, "// revised\n" + unit, "remove another")
    violations = find_violations(repo, "main")
    assert len(violations) == 1
    expected = "loses 1 line(s)" if metric == "lines" else f"reduces {metric} (2 -> 1)"
    assert expected in violations[0]


def test_prior_case_loss_cannot_mask_new_assertion_loss(repo: Path) -> None:
    path = "tests/js/mixed.test.js"
    case = "it('case', () => {});\n"
    assertion = "expect(value).toBe(1);\n"
    _seed_file_on_main(repo, path, case * 2 + assertion * 2)
    _write_and_commit(repo, path, case + assertion * 2, "human reduction", bot=False)
    _write_and_commit(repo, path, case + assertion, "remove assertion")
    violations = find_violations(repo, "main")
    assert len(violations) == 1 and "reduces assertions (2 -> 1)" in violations[0]


@pytest.mark.parametrize(
    "path, original, table, fewer, weaker",
    [
        (
            "tests/python/test_param.py",
            "def test_a():\n    assert check(1)\ndef test_b():\n    assert check(2)\n",
            '@pytest.mark.parametrize("x", [1, 2])\ndef test_both(x):\n    assert check(x)\n',
            "[1, 2]",
            "assert check(x)",
        ),
        (
            "tests/js/param.test.js",
            "it('one', () => expect(check(1)).toBe(true));\nit('two', () => expect(check(2)).toBe(true));\n",
            "it.each([1, 2])('case %i', x => expect(check(x)).toBe(true));\n",
            "[1, 2]",
            "expect(check(x)).toBe(true)",
        ),
    ],
)
def test_table_preserves_cases_and_assertion_floor(repo, path, original, table, fewer, weaker):
    from scripts.agents.check_bot_pr_hygiene import _test_loss

    _seed_file_on_main(repo, path, original)
    _write_and_commit(repo, path, table, "consolidate equivalent tests")
    assert not find_violations(repo, "main")
    assert _test_loss(table, table, table.replace(fewer, "[1]"))
    assert _test_loss(table, table, table.replace(fewer, "[1, 1]"))
    assert _test_loss(
        original,
        original,
        table.replace(weaker, "assert True" if path.endswith(".py") else "expect(true).toBe(true)"),
    )


def test_static_table_counter_leaves_dynamic_expressions_unexpanded():
    from scripts.agents.test_counts import table_extras

    assert table_extras(
        "test.each([[1,true],[2,false]])('works', (x,y) => {\n  expect(x).toBe(y);\n});"
    ) == (2, 1)
    assert table_extras("test.each(['a', 'b'])('%s', fn);") == (2, 0)
    assert table_extras("test.each([values])('%s', fn);") == (0, 0)
    for decorator in [
        "pytest.mark.parametrize('x', values)",
        "pytest.mark.parametrize('x',[fn(), fn()])",
        "pytest.mark.parametrize('x',[1,2],ids=ids)",
        "pytest.mark.parametrize('x',[1,2])\n@skip",
    ]:
        assert table_extras(f"@{decorator}\ndef test_x(x):\n    assert x") == (0, 0)
    assert table_extras("pytest.mark.parametrize(") == (0, 0)
