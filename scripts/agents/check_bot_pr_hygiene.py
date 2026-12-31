"""Check each attributed automation commit against its parent and the PR merge base.

Git author and trailer metadata identify automation for review policy.
Ordinary human commits are exempt. Test counts may shrink alongside
removal of matching production code in the same commit.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from scripts.agents.test_counts import table_extras

AUTOMATION = re.compile(
    r"(?:\[bot\](?=\s|@)|\bgoogle-labs-jules\b|<(?:codex@openai\.com|noreply@anthropic\.com)>)",
    re.IGNORECASE,
)


def _automated(repo: Path, sha: str) -> bool:
    fields = "%an <%ae>%n%(trailers:key=Co-authored-by,valueonly)%x00%(trailers:key=Agent-Authored,valueonly)"
    authors, agent = _git(repo, "show", "-s", "--format=" + fields, sha).split("\0", 1)
    return bool(agent.strip() or AUTOMATION.search(authors))


def _related_tests(rows: list[tuple[str, str, str]]) -> dict[str, str]:
    """Map net source reductions to the repository's mirrored JS and flat Python tests."""
    related = {}
    for added, deleted, path in rows:
        if deleted == "-" or int(deleted) <= int(added) or _is_test_path(path):
            continue
        source = Path(path)
        if path.startswith(("js/", "worker/src/")) and source.suffix in {".js", ".ts"}:
            if path.startswith("worker/src/"):
                source = Path("js/worker") / source.relative_to("worker/src")
            related["tests/" + str(source.with_suffix(".test" + source.suffix))] = path
        elif path.startswith("scripts/") and source.suffix == ".py":
            related[f"tests/python/test_{source.name}"] = path
    return related


def _git(repo: Path, *args: str) -> str:
    """Run a git command in ``repo`` and return stdout as text."""
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        check=True,
        text=True,
    )
    return result.stdout


TEST_PATTERNS = (
    re.compile(r"^\s*(?:it|test)\s*\(", re.MULTILINE),
    re.compile(r"^\s*(?:async\s+)?def\s+test_\w+", re.MULTILINE),
)
ASSERT_PATTERNS = (
    re.compile(r"\bexpect\s*\(", re.MULTILINE),
    re.compile(r"^\s*assert\b", re.MULTILINE),
    re.compile(r"\bself\.assert[A-Z]\w*\s*\("),
)


def _count_tests_and_asserts(content: str) -> tuple[int, int]:
    """Count test cases and assertions in a file's content."""
    tests = sum(len(p.findall(content)) for p in TEST_PATTERNS)
    asserts = sum(len(p.findall(content)) for p in ASSERT_PATTERNS)
    rows, checks = table_extras(content)
    return tests + rows, asserts + checks


def _test_loss(base: str, parent: str, after: str) -> str | None:
    """Allow branch-local churn and charge only reductions made by this commit."""
    baseline = _count_tests_and_asserts(base)
    previous = _count_tests_and_asserts(parent)
    current = _count_tests_and_asserts(after)
    for index, label in enumerate(("test cases", "assertions")):
        floor = min(baseline[index], previous[index])
        if current[index] < floor:
            return f"reduces {label} ({floor} -> {current[index]})"
    if baseline == (0, 0):
        lost = min(len(base.splitlines()), len(parent.splitlines())) - len(after.splitlines())
        if lost > 0:
            return f"loses {lost} line(s)"
    return None


def _file_content(repo: Path, rev: str, path: str) -> str | None:
    """Return text content of path at rev, or None if file does not exist."""
    try:
        return _git(repo, "show", f"{rev}:{path}")
    except subprocess.CalledProcessError:
        return None


def _removed_code(repo: Path, sha: str, source: str, whole_suite: bool) -> bool:
    """A whole test file may disappear only with the entire module."""
    current = _file_content(repo, sha, source)
    if current is None:
        # A moved module still needs its tests. Detect renames across the entire commit.
        deleted = _git(
            repo, "show", "--find-renames", "--diff-filter=D", "--name-only", "-z", "--format=", sha
        )
        return source in deleted.split("\0")
    if whole_suite:
        return False

    def code_lines(text: str) -> int:
        return sum(
            1
            for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith(("#", "//", "/*", "*"))
        )

    return code_lines(current) < code_lines(_file_content(repo, sha + "^", source) or "")


def _is_test_path(path: str) -> bool:
    """True for fund test conventions: tests/**, test_*.py, *.test.js."""
    parts = path.split("/")
    name = parts[-1]
    return "tests" in parts or name.startswith("test_") or ".test." in name


def _is_stray_artifact(path: str) -> bool:
    """Detect stray PR draft files, scratch logs, or temporary artifacts."""
    parts = path.split("/")
    name = parts[-1].lower()
    if name in {
        "pr_body.txt",
        "pr_description.txt",
        "pr_title.txt",
        "commit_message.txt",
        "commit-message.txt",
        "commit_msg.txt",
    }:
        return True
    if name.endswith((".tmp", ".scratch", ".swp", ".log")):
        return True
    # Verification-run scratch (fund#692 shipped a 474-line verify_output.txt;
    # fund#695 shipped 6 MB of eslint_out.json / eslint_warn_out.json).
    if name == "output.txt" or name.endswith("_output.txt"):
        return True
    if name.endswith(("_out.json", "_output.json")):
        return True
    if name.startswith(("temp_", "dummy_")):
        return True
    # Stray patch/diff files (e.g. net-tools PR #212 shipped a 158-line patch.diff)
    if name in {"patch.diff", "diff.patch"} or name.endswith((".diff", ".patch")):
        return True
    # Root-level test/scratch scripts (fund#703 committed test_hover_coverage.js in root).
    if len(parts) == 1 and name.startswith("test_") and name.endswith((".js", ".ts", ".py", ".sh")):
        return True
    return False


def _read_json_at(repo: Path, ref: str, path: str) -> dict:
    """Read and parse a JSON file at a given git revision."""
    try:
        content = _git(repo, "show", f"{ref}:{path}")
        data = json.loads(content)
        if isinstance(data, dict):
            return data
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        pass
    return {}


def _suppressions_violation(repo: Path, sha: str, path: str, base: str = "main") -> str | None:
    """Check if a commit added new suppressions or increased counts in eslint-suppressions.json.

    A commit that increases counts relative to its parent commit is only a ratchet
    violation if it also increases counts beyond the base ref (e.g. restoring
    counts back up to baseline to fix an erroneous decrement is allowed).
    """
    before = _read_json_at(repo, f"{sha}~1", path)
    after = _read_json_at(repo, sha, path)
    base_data = _read_json_at(repo, base, path)

    for file_path, file_rules in after.items():
        if file_path not in before and file_path not in base_data:
            return f"added suppression for new file {file_path}"
        if not isinstance(file_rules, dict):
            continue
        before_rules = before[file_path] if isinstance(before.get(file_path), dict) else {}
        base_rules = base_data[file_path] if isinstance(base_data.get(file_path), dict) else {}
        for rule_name, rule_data in file_rules.items():
            if rule_name not in before_rules and rule_name not in base_rules:
                return f"added suppression for new rule {rule_name} in {file_path}"
            after_count = (
                rule_data.get("count", 1)
                if isinstance(rule_data, dict)
                else (rule_data if isinstance(rule_data, int) else 1)
            )
            before_rule_data = before_rules.get(rule_name, {})
            before_count = (
                (
                    before_rule_data.get("count", 1)
                    if isinstance(before_rule_data, dict)
                    else (before_rule_data if isinstance(before_rule_data, int) else 1)
                )
                if rule_name in before_rules
                else 0
            )

            base_rule_data = base_rules.get(rule_name, {})
            base_count = (
                (
                    base_rule_data.get("count", 1)
                    if isinstance(base_rule_data, dict)
                    else (base_rule_data if isinstance(base_rule_data, int) else 1)
                )
                if rule_name in base_rules
                else 0
            )

            if after_count > before_count and after_count > base_count:
                return (
                    f"increased suppression count for {rule_name} in {file_path} "
                    f"({before_count} -> {after_count})"
                )
    return None


def _numstat(repo: Path, sha: str) -> list[tuple[str, str, str]]:
    """Return (added, deleted, path) rows for one commit ('-' for binary)."""
    # Inspect both paths. A combined rename row reports zero lines for unchanged content.
    out = _git(repo, "show", "--no-renames", "--numstat", "-z", "--format=", sha)
    rows = []
    for line in out.split("\0"):
        if line:
            added, deleted, path = line.split("\t", 2)
            rows.append((added, deleted, path))
    return rows


def _renames(repo: Path, sha: str) -> dict[str, str]:
    """Read Git's NUL-separated status, source, destination triples."""
    fields = _git(
        repo, "show", "--find-renames", "--diff-filter=R", "--name-status", "-z", "--format=", sha
    ).split("\0")
    return dict(zip(fields[1::3], fields[2::3], strict=True))


def _same_suite(
    repo: Path, sha: str, source: str, destination: str, before: str, after: str
) -> bool:
    """A rename must preserve the test runner's collection pattern."""
    for pattern in (
        r"tests/python/(?:.*/)?test_[^/]+\.py",
        r"tests/js/.+\.test\.js",
    ):
        if re.fullmatch(pattern, source) and re.fullmatch(pattern, destination):
            return True

    # Node test files are named explicitly by the runner.
    node_test = r"tests/(?:browser/)?[^/]+\.test\.mjs"
    if re.fullmatch(node_test, source) and re.fullmatch(node_test, destination):
        return any(
            destination in line.partition("node --test ")[2].split('"')[0].split()
            for config in ("Makefile", "package.json")
            for line in (_file_content(repo, sha, config) or "").splitlines()
            if not line.lstrip().startswith("#")
        )

    # Legacy command-line probes shared pytest's filename prefix outside its testpaths.
    return (
        source.startswith("scripts/test_")
        and destination == "scripts/diagnostics/probe_" + source.removeprefix("scripts/test_")
        and source.endswith(".py")
        and before == after
        and "__main__" in before
        and _count_tests_and_asserts(before) == (0, 0)
    )


def _test_change(
    repo: Path,
    sha: str,
    base: str,
    original: str,
    path: str,
    destination: str | None,
    source: str | None,
) -> str | None:
    baseline = _file_content(repo, base, original)
    if baseline is None:
        return None
    parent = _file_content(repo, sha + "^", path)
    current = _file_content(repo, sha, destination or path)
    if not destination and source and _removed_code(repo, sha, source, current is None):
        return None
    if current is None or (
        destination and not _same_suite(repo, sha, path, destination, parent or "", current)
    ):
        return "was deleted"
    return _test_loss(baseline, parent if parent is not None else baseline, current)


def find_violations(repo: Path, base: str, head: str = "HEAD") -> list[str]:
    """Inspect bot-authored commits in ``base..head``; return violation strings."""
    revs = _git(repo, "rev-list", "--no-merges", f"{base}..{head}").split()
    merge_base = _git(repo, "merge-base", base, head).strip()
    origins: dict[str, str] = {}
    violations = []
    for sha in reversed(revs):
        renames = _renames(repo, sha)
        # Follow the merge-base test through later commits, including human renames.
        origins.update(
            {new: origins.get(old, old) for old, new in renames.items() if _is_test_path(old)}
        )
        if not _automated(repo, sha):
            continue
        subject = _git(repo, "show", "-s", "--format=%s", sha).strip()
        rows = _numstat(repo, sha)
        if not rows:
            violations.append(f"{sha[:8]} empty commit: changes no files")
            continue
        related = _related_tests(rows)
        for added, deleted, path in rows:
            if added == "0" and deleted == "0":
                violations.append(f"{sha[:8]} placeholder change: {path} has zero content lines")
            original = origins.get(path, path)
            if _is_test_path(original) and deleted not in ("0", "-"):
                loss = _test_change(
                    repo, sha, merge_base, original, path, renames.get(path), related.get(path)
                )
                if loss:
                    violations.append(f"{sha[:8]} test deletion: {path} {loss}")
            if _is_stray_artifact(path):
                violations.append(f"{sha[:8]} stray artifact: {path} must not be committed")
            if path == "eslint-suppressions.json" or path.endswith("/eslint-suppressions.json"):
                if not subject.startswith("refactor"):
                    violations.append(
                        f"{sha[:8]} lane violation: only refactor commits may touch {path}"
                    )
                err = _suppressions_violation(repo, sha, path, base)
                if err:
                    violations.append(f"{sha[:8]} complexity ratchet violation: {path} {err}")
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail on empty commits, placeholder files, test deletions, stray artifacts, or ratchet violations in bot-authored commits.",
    )
    parser.add_argument(
        "--base",
        default="origin/main",
        help="Base ref for the commit range (default: origin/main, falls back to main).",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)

    base = args.base
    try:
        _git(args.repo, "rev-parse", "--verify", base)
    except subprocess.CalledProcessError:
        if base != "origin/main":
            print(f"error: base ref {base!r} not found", file=sys.stderr)
            return 2
        base = "main"
        try:
            _git(args.repo, "rev-parse", "--verify", base)
        except subprocess.CalledProcessError:
            print("error: neither origin/main nor main found", file=sys.stderr)
            return 2

    if not _git(args.repo, "rev-list", "--no-merges", f"{base}..HEAD").split():
        print("no commits in range; nothing to check")
        return 0

    violations = find_violations(args.repo, base)
    if violations:
        print("Automated commit hygiene violations:")
        for violation in violations:
            print(f"  {violation}")
        print(
            "Push commits whose diff matches their message and addresses review feedback — "
            "or push nothing."
        )
        print(
            "This gate checks each bot commit individually, not the net diff: a violation "
            "that was later reverted still fails, and revert commits cannot fix it. "
            "Recovery: squash the branch into a single commit and force-push — "
            "git reset --soft $(git merge-base origin/main HEAD) && "
            "git commit -m '<conventional subject>' && git push --force-with-lease"
        )
        return 1
    print("no bot-commit hygiene violations in range")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
