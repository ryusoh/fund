"""Contract tests for filing-tool result truncation and continuation cursors."""

from __future__ import annotations

from typing import Any

import pytest

from scripts.filings.contracts.protocols import ToolExecutionContext
from scripts.filings.engine import truncation_manager as truncation_module
from scripts.filings.engine.tool_contracts import ToolTruncateSpec
from scripts.filings.engine.truncation_manager import TruncationManager


def _spec(strategy: str, limit: int, target_field: str | None = None) -> ToolTruncateSpec:
    limit_key = {
        "text_chars": "max_chars",
        "text_lines": "max_lines",
        "list_items": "max_items",
        "binary_bytes": "max_bytes",
    }[strategy]
    return ToolTruncateSpec(
        enabled=True,
        strategy=strategy,
        limits={limit_key: limit},
        target_field=target_field,
    )


@pytest.mark.parametrize(
    ("strategy", "value", "expected_value", "expected_unit"),
    [
        ("text_chars", "abcdef", "ab", "chars"),
        ("text_lines", "a\nb\nc\n", "a\nb\n", "lines"),
        ("list_items", [0, 1, 2, 3], [0, 1], "items"),
        ("binary_bytes", b"\x00\x01\x02\x03", b"\x00\x01", "bytes"),
    ],
)
def test_each_strategy_returns_first_chunk_and_a_continuation(
    strategy: str, value: Any, expected_value: Any, expected_unit: str
) -> None:
    manager = TruncationManager()
    result, info = manager.apply_truncation(
        "tool", {"ticker": "ABC"}, value, None, _spec(strategy, 2)
    )

    assert result == expected_value
    assert info is not None
    assert info["unit"] == expected_unit
    assert info["limit"] == 2
    expected_total = (
        len(value.splitlines(keepends=True)) if strategy == "text_lines" else len(value)
    )
    assert info["total_estimate"] == expected_total
    assert info["has_more"] is True
    assert info["continuation_required"] is True
    assert info["next_action"] == "fetch_more"
    assert info["fetch_more_args"]["cursor"] == info["cursor"]
    assert info["fetch_more_args"]["scope_token"]


@pytest.mark.parametrize(
    ("strategy", "value", "limit"),
    [
        ("text_chars", "", 1),
        ("text_chars", "ab", 2),
        ("text_chars", "a", 3),
        ("text_lines", "", 1),
        ("text_lines", "a\nb", 2),
        ("text_lines", "one line", 3),
        ("list_items", [], 1),
        ("list_items", [1, 2], 2),
        ("list_items", [1], 4),
        ("binary_bytes", b"", 1),
        ("binary_bytes", b"\x00\x01", 2),
        ("binary_bytes", b"\x00", 3),
    ],
)
def test_values_at_or_below_the_limit_are_returned_without_cursor(
    strategy: str, value: Any, limit: int
) -> None:
    result, info = TruncationManager().apply_truncation(
        "tool", {}, value, None, _spec(strategy, limit)
    )
    assert result == value
    assert info is None


@pytest.mark.parametrize(
    ("strategy", "value", "expected"),
    [
        ("text_chars", {"text": "abcdef", "other": 1}, {"text": "ab", "other": 1}),
        ("text_lines", {"text": "a\nb\nc\n", "other": 1}, {"text": "a\nb\n", "other": 1}),
        (
            "list_items",
            {"rows": [1, 2, 3], "meta": {"ok": True}},
            {"rows": [1], "meta": {"ok": True}},
        ),
        ("binary_bytes", bytearray(b"abcd"), b"ab"),
    ],
)
def test_targeted_payload_truncation_preserves_the_surrounding_shape(
    strategy: str, value: Any, expected: Any
) -> None:
    result, info = TruncationManager().apply_truncation(
        "tool",
        {},
        value,
        None,
        _spec(
            strategy,
            2 if strategy != "list_items" else 1,
            "text" if strategy.startswith("text_") else "rows",
        ),
    )
    assert result == expected
    assert info is not None
    assert value != result


@pytest.mark.parametrize(
    ("value", "expected_path"),
    [
        ({"outer": {"items": [1, 2, 3]}, "other": [1]}, ["outer", "items"]),
        ({"first": [1], "second": [2, 3]}, ["second"]),
        ({"empty": [], "items": [1]}, ["items"]),
        ({"text": "not a list", "items": [1, 2]}, ["items"]),
        ({"outer": {"inner": {"items": [1, 2]}}}, ["outer", "inner", "items"]),
        ({"items": [], "empty": []}, ["empty"]),
    ],
)
def test_nested_list_target_is_selected_by_size(
    value: dict[str, Any], expected_path: list[str]
) -> None:
    manager = TruncationManager()
    items, template, path = manager._extract_list_target(value)
    assert path == expected_path
    assert items == manager._read_nested_dict_value(value, expected_path)
    assert template is not None
    assert manager._read_nested_dict_value(template, expected_path) is None


@pytest.mark.parametrize(
    ("value", "target_field", "expected"),
    [
        ({"short": "a", "long": "longer"}, None, "longer"),
        ({"first": "same", "second": "same"}, None, "same"),
        ({"preferred": "x", "other": "much longer"}, "preferred", "x"),
        ({"preferred": 1, "other": "text"}, "preferred", None),
        ({}, None, None),
        ({"items": [1]}, None, None),
        ("direct string", "ignored", "direct string"),
        (1, None, None),
    ],
)
def test_text_target_extraction_prefers_valid_explicit_field_then_longest(
    value: Any, target_field: str | None, expected: str | None
) -> None:
    text, _, path = TruncationManager()._extract_text_target(value, target_field)
    assert text == expected
    if isinstance(value, str) or expected is None:
        assert path is None
    else:
        assert path is not None
        assert value[path[0]] == expected


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        (None, 5),
        (0, 5),
        (-1, 5),
        ("2", 5),
        (1, 1),
        (2, 2),
        (5, 5),
        (9, 5),
        (True, 1),
    ],
)
def test_fetch_more_limits_are_positive_and_capped_by_original_limit(
    requested: Any, expected: int
) -> None:
    assert TruncationManager()._resolve_fetch_limit(requested, 5) == expected


@pytest.mark.parametrize(
    ("strategy", "value", "expected_tail"),
    [
        ("text_chars", "abcdef", "cdef"),
        ("text_lines", "a\nb\nc\nd\n", "c\nd\n"),
        ("list_items", [0, 1, 2, 3], [2, 3]),
        ("binary_bytes", b"\x00\x01\x02\x03", b"\x02\x03"),
    ],
)
def test_fetch_more_reads_all_data_in_single_use_chunks(
    strategy: str, value: Any, expected_tail: Any
) -> None:
    manager = TruncationManager()
    first, info = manager.apply_truncation("tool", {}, value, None, _spec(strategy, 2))
    assert info is not None
    args = info["fetch_more_args"]
    combined = list(first) if isinstance(first, list) else first
    next_args = args
    while True:
        second = manager.execute_fetch_more(next_args, None)
        assert second["ok"] is True
        combined += second["value"]
        if "truncation" not in second:
            break
        next_args = second["truncation"]["fetch_more_args"]
    assert combined == value
    assert combined != first
    assert combined[len(first) :] == expected_tail
    assert manager.execute_fetch_more(args, None)["error"] == "cursor_not_found"


@pytest.mark.parametrize("requested", [1, 2, 3, 10])
def test_fetch_more_page_limit_changes_chunk_size_but_not_cursor_limit(requested: int) -> None:
    manager = TruncationManager()
    _, info = manager.apply_truncation("tool", {}, [0, 1, 2, 3, 4], None, _spec("list_items", 2))
    assert info is not None
    result = manager.execute_fetch_more({**info["fetch_more_args"], "limit": requested}, None)
    assert result["ok"] is True
    assert result["value"] == [2, 3][: min(requested, 2)]
    assert result["truncation"]["has_more"] is True
    next_page = manager.execute_fetch_more(result["truncation"]["fetch_more_args"], None)
    assert result["value"] + next_page["value"] == [2, 3, 4]


@pytest.mark.parametrize(
    ("arguments", "expected_error"),
    [
        ({}, "invalid_cursor"),
        ({"cursor": ""}, "invalid_cursor"),
        ({"cursor": 42}, "invalid_cursor"),
        ({"cursor": "not-a-cursor"}, "cursor_not_found"),
    ],
)
def test_fetch_more_rejects_missing_or_unknown_cursors(
    arguments: dict[str, Any], expected_error: str
) -> None:
    assert TruncationManager().execute_fetch_more(arguments, None)["error"] == expected_error


@pytest.mark.parametrize("token_mode", ["missing", "wrong", "empty", "wrong_type"])
def test_fetch_more_requires_the_original_scope_token(token_mode: str) -> None:
    manager = TruncationManager()
    _, info = manager.apply_truncation("tool", {}, "abcdef", None, _spec("text_chars", 2))
    assert info is not None
    args = dict(info["fetch_more_args"])
    if token_mode == "missing":
        args.pop("scope_token")
    elif token_mode == "wrong":
        args["scope_token"] = "wrong-token"
    elif token_mode == "empty":
        args["scope_token"] = ""
    else:
        args["scope_token"] = 1  # type: ignore[assignment]
    result = manager.execute_fetch_more(args, None)
    assert result["ok"] is False
    assert result["error"] == "cursor_scope_mismatch"


@pytest.mark.parametrize(
    ("original_run", "fetch_run", "expected"),
    [
        ("run-1", "run-1", True),
        ("run-1", "run-2", False),
        ("run-1", None, True),
        (None, "run-2", True),
        (None, None, True),
    ],
)
def test_cursor_scope_allows_iteration_changes_but_rejects_other_runs(
    original_run: str | None, fetch_run: str | None, expected: bool
) -> None:
    manager = TruncationManager()
    context = ToolExecutionContext(run_id=original_run, iteration_id="iteration-a")
    _, info = manager.apply_truncation("tool", {}, "abcdef", context, _spec("text_chars", 2))
    assert info is not None
    result = manager.execute_fetch_more(
        info["fetch_more_args"],
        ToolExecutionContext(run_id=fetch_run, iteration_id="iteration-b"),
    )
    assert result["ok"] is expected
    if not expected:
        assert result["error"] == "cursor_scope_mismatch"


def test_cursors_expire_using_the_context_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100.0]
    monkeypatch.setattr(truncation_module.time, "monotonic", lambda: now[0])
    manager = TruncationManager()
    _, info = manager.apply_truncation(
        "tool", {}, "abcdef", ToolExecutionContext(timeout_seconds=2), _spec("text_chars", 2)
    )
    assert info is not None
    now[0] = 102.0
    result = manager.execute_fetch_more(info["fetch_more_args"], None)
    assert result["error"] == "cursor_expired"
    assert info["cursor"] not in manager._cursor_store


def test_clear_cursors_invalidates_all_outstanding_continuations() -> None:
    manager = TruncationManager()
    _, info = manager.apply_truncation("tool", {}, "abcdef", None, _spec("text_chars", 2))
    assert info is not None
    manager.clear_cursors()
    assert manager.execute_fetch_more(info["fetch_more_args"], None)["error"] == "cursor_not_found"


def test_continuation_hint_is_applied_without_changing_cursor_data() -> None:
    manager = TruncationManager()
    spec = _spec("list_items", 1)
    spec.continuation_hint = {"continuation_priority": "low", "custom": True}
    value, info = manager.apply_truncation("tool", {}, [1, 2], None, spec)
    assert value == [1]
    assert info is not None
    assert info["continuation_priority"] == "low"
    assert info["custom"] is True
    assert manager.execute_fetch_more(info["fetch_more_args"], None)["value"] == [2]


@pytest.mark.parametrize(
    ("enabled", "strategy", "limits", "value"),
    [
        (False, None, None, "abcdef"),
        (False, "text_chars", {"max_chars": 1}, "abcdef"),
        (True, "unknown", {"max_chars": 1}, "abcdef"),
        (True, "text_chars", None, "abcdef"),
        (True, "text_chars", {}, "abcdef"),
        (True, "text_chars", {"max_chars": 0}, "abcdef"),
        (True, "text_chars", {"max_chars": -1}, "abcdef"),
        (True, "text_chars", {"max_chars": "2"}, "abcdef"),
        (True, "text_chars", {"other": 2}, "abcdef"),
        (True, "list_items", {"max_items": 2}, "not a list"),
        (True, "binary_bytes", {"max_bytes": 1}, "not bytes"),
    ],
)
def test_invalid_or_inapplicable_specs_leave_input_unchanged(
    enabled: bool, strategy: str | None, limits: dict[str, Any] | None, value: Any
) -> None:
    spec = ToolTruncateSpec(enabled=False)
    spec.enabled = enabled
    spec.strategy = strategy
    spec.limits = limits  # type: ignore[assignment]
    result, info = TruncationManager().apply_truncation("tool", {}, value, None, spec)
    assert result == value
    assert info is None


@pytest.mark.parametrize(
    ("left", "right", "same"),
    [
        (("tool", {"a": 1, "b": 2}), ("tool", {"b": 2, "a": 1}), True),
        (("tool", {"a": 1}), ("tool", {"a": 2}), False),
        (("tool-a", {}), ("tool-b", {}), False),
        (("tool", {"set": {1, 2}}), ("tool", {"set": {2, 1}}), True),
    ],
)
def test_scope_hash_is_stable_and_includes_tool_arguments(
    left: tuple[str, dict[str, Any]], right: tuple[str, dict[str, Any]], same: bool
) -> None:
    manager = TruncationManager()
    assert (manager._build_scope_hash(*left) == manager._build_scope_hash(*right)) is same
