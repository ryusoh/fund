"""Unit tests for scripts/agents/mutation_diff_scope.py."""

from __future__ import annotations

from unittest.mock import patch

from scripts.agents import mutation_diff_scope


def test_parse_js_diff_ranges_extracts_added_and_modified_lines() -> None:
    diff = "\n".join(
        [
            "diff --git a/js/utils/date.js b/js/utils/date.js",
            "index 111..222 100644",
            "--- a/js/utils/date.js",
            "+++ b/js/utils/date.js",
            "@@ -10 +10 @@ function foo() {",
            "-  return 1;",
            "+  return 2;",
            "@@ -20,0 +21,3 @@ function bar() {",
            "+  a();",
            "+  b();",
            "+  c();",
            "@@ -40,2 +44,0 @@ function baz() {",
            "-  old1();",
            "-  old2();",
        ]
    )
    assert mutation_diff_scope.parse_js_diff_ranges(diff) == [
        "js/utils/date.js:10-10",
        "js/utils/date.js:21-23",
    ]


def test_parse_js_diff_ranges_skips_vendor_deleted_and_non_js() -> None:
    diff = "\n".join(
        [
            "+++ b/js/vendor/d3.v7.mjs",
            "@@ -1,0 +1,5 @@",
            "+++ b/js/vendor/cursor.js",
            "@@ -1,0 +1,5 @@",
            "+++ /dev/null",
            "@@ -1,5 +0,0 @@",
            "+++ b/scripts/foo.py",
            "@@ -1,0 +1,3 @@",
            "+++ b/js/types/data-contracts.d.ts",
            "@@ -1,0 +1,2 @@",
            "+++ b/js/app.js",
            "@@ -5,1 +5,2 @@",
            "not-a-valid-hunk",
            "@@ bad header @@",
        ]
    )
    assert mutation_diff_scope.parse_js_diff_ranges(diff) == ["js/app.js:5-6"]


def test_js_scope_from_git_and_main(capsys) -> None:
    sample_diff = "+++ b/js/cursor-init.js\n@@ -18 +18,2 @@\n"
    with patch.object(
        mutation_diff_scope.subprocess, "check_output", return_value=sample_diff
    ) as mock_git:
        rc = mutation_diff_scope.main(["--base", "abc123", "--head", "def456"])
    assert rc == 0
    assert capsys.readouterr().out.strip() == "js/cursor-init.js:18-19"
    mock_git.assert_called_once_with(
        [
            "git",
            "diff",
            "-U0",
            "abc123",
            "def456",
            "--",
            "js/*.js",
            "js/**/*.js",
            "sw.js",
            "worker/src/*.js",
        ],
        text=True,
    )


def test_service_worker_and_quote_worker_are_mutation_targets():
    diff = "+++ b/sw.js\n@@ -141 +141 @@\n+++ b/worker/src/index.js\n@@ -29 +29 @@\n"
    assert mutation_diff_scope.parse_js_diff_ranges(diff) == [
        "sw.js:141-141",
        "worker/src/index.js:29-29",
    ]
