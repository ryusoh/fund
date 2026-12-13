"""Regression coverage for SEC tool argument validation and coercion."""

from __future__ import annotations

from typing import Any, cast

import pytest

from scripts.filings.engine.argument_validator import ArgumentValidator

validator = ArgumentValidator()


def _validate_value(value: Any, schema: dict[str, Any]) -> dict[str, Any]:
    parameters = {
        "type": "object",
        "properties": {"value": schema},
        "required": ["value"],
    }
    result = validator.validate_and_coerce({"value": value}, parameters)
    assert isinstance(result, dict)
    return result


def _value(result: dict[str, Any]) -> Any:
    assert result["ok"] is True
    return result["arguments"]["value"]


def _issues(result: dict[str, Any]) -> list[dict[str, Any]]:
    assert result["ok"] is False
    assert result["error"] == "invalid_argument"
    issues = result["meta"]["issues"]
    assert isinstance(issues, list)
    return cast(list[dict[str, Any]], issues)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, 0),
        (1, 1),
        (-1, -1),
        (10**40, 10**40),
        (0.0, 0),
        (7.0, 7),
        (-12.0, -12),
        ("0", 0),
        ("+8", 8),
        ("-13", -13),
        (" 42 ", 42),
    ],
)
def test_integer_schema_coerces_integral_values(raw: Any, expected: int) -> None:
    assert _value(_validate_value(raw, {"type": "integer"})) == expected


@pytest.mark.parametrize("raw", [True, False, 1.5, -2.25, "1.0", "1.2", "", "abc", None, [], {}])
def test_integer_schema_rejects_non_integral_or_non_numeric_values(raw: Any) -> None:
    assert _issues(_validate_value(raw, {"type": "integer"}))[0]["reason"] == "type_mismatch"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, 0),
        (7, 7),
        (-8, -8),
        (0.125, 0.125),
        (-3.75, -3.75),
        ("0", 0.0),
        ("+12.5", 12.5),
        ("-0.25", -0.25),
        ("1e3", 1000.0),
        (" 4.5 ", 4.5),
        ("2E-3", 0.002),
    ],
)
def test_number_schema_coerces_finite_numeric_values(raw: Any, expected: float) -> None:
    assert _value(_validate_value(raw, {"type": "number"})) == expected


@pytest.mark.parametrize(
    "raw",
    [
        True,
        False,
        None,
        [],
        {},
        "not-a-number",
        float("nan"),
        float("inf"),
        float("-inf"),
        "nan",
        "Infinity",
        "-Infinity",
    ],
)
def test_number_schema_rejects_non_numeric_and_non_finite_values(raw: Any) -> None:
    issues = _issues(_validate_value(raw, {"type": "number"}))
    assert issues[0]["reason"] == "type_mismatch"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (True, True),
        (False, False),
        ("true", True),
        ("false", False),
        ("TRUE", True),
        ("False", False),
        (" true ", True),
        (" FALSE ", False),
        (0, False),
        (1, True),
    ],
)
def test_boolean_schema_coerces_only_supported_boolean_forms(raw: Any, expected: bool) -> None:
    assert _value(_validate_value(raw, {"type": "boolean"})) is expected


@pytest.mark.parametrize("raw", [2, -1, 0.0, 1.0, "yes", "no", "0", "1", None, []])
def test_boolean_schema_rejects_ambiguous_values(raw: Any) -> None:
    issues = _issues(_validate_value(raw, {"type": "boolean"}))
    assert issues[0]["expected"] == "boolean"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("text", "text"),
        (1, "1"),
        (0, "0"),
        (True, "True"),
        (False, "False"),
        (None, "None"),
        (1.5, "1.5"),
        ([1, 2], "[1, 2]"),
        ({"a": 1}, "{'a': 1}"),
        ("  padded  ", "  padded  "),
    ],
)
def test_string_schema_stringifies_values_without_trimming(raw: Any, expected: str) -> None:
    assert _value(_validate_value(raw, {"type": "string"})) == expected


@pytest.mark.parametrize(
    ("raw", "schema", "expected_reason"),
    [
        ("", {"type": "string", "minLength": 1}, "string_too_short"),
        ("a", {"type": "string", "minLength": 2}, "string_too_short"),
        ("abcd", {"type": "string", "maxLength": 3}, "string_too_long"),
        ("", {"type": "string", "maxLength": 0}, ""),
        ("abc", {"type": "string", "minLength": 3, "maxLength": 3}, ""),
        ("", {"type": "string", "minLength": 0}, ""),
    ],
)
def test_string_schema_enforces_inclusive_length_bounds(
    raw: str, schema: dict[str, Any], expected_reason: str
) -> None:
    result = _validate_value(raw, schema)
    if expected_reason:
        assert _issues(result)[0]["reason"] == expected_reason
    else:
        assert _value(result) == raw


@pytest.mark.parametrize(
    ("raw", "schema", "expected"),
    [
        ("buy", {"type": "string", "enum": ["buy", "sell"]}, "buy"),
        ("sell", {"enum": ["buy", "sell"]}, "sell"),
        ("3", {"type": "integer", "enum": [2, 3]}, 3),
        (True, {"type": "boolean", "enum": [True]}, True),
    ],
)
def test_enum_validation_applies_to_the_coerced_value(
    raw: Any, schema: dict[str, Any], expected: Any
) -> None:
    assert _value(_validate_value(raw, schema)) == expected


@pytest.mark.parametrize(
    ("raw", "schema"),
    [
        ("hold", {"type": "string", "enum": ["buy", "sell"]}),
        ("4", {"type": "integer", "enum": [2, 3]}),
        ("3", {"enum": ["1", "2"]}),
    ],
)
def test_enum_validation_rejects_values_outside_the_allowlist(
    raw: Any, schema: dict[str, Any]
) -> None:
    assert _issues(_validate_value(raw, schema))[0]["reason"] == "enum_mismatch"


@pytest.mark.parametrize(
    ("raw", "schema", "expected"),
    [
        ("12", {"type": ["integer", "string"]}, 12),
        ("not a number", {"type": ["integer", "string"]}, "not a number"),
        (1, {"type": ["boolean", "integer"]}, 1),
        (True, {"type": ["boolean", "string"]}, True),
        ((1, 2), {"type": ["array", "string"]}, [1, 2]),
    ],
)
def test_union_schema_uses_first_successful_coercion(
    raw: Any, schema: dict[str, Any], expected: Any
) -> None:
    assert _value(_validate_value(raw, schema)) == expected


@pytest.mark.parametrize(
    ("raw", "schema", "expected"),
    [
        ([], {"type": "array"}, []),
        ((1, 2), {"type": "array"}, [1, 2]),
        ([1, "2", 3.0], {"type": "array", "items": {"type": "integer"}}, [1, 2, 3]),
        (
            [{"count": "4"}],
            {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"count": {"type": "integer"}},
                    "required": ["count"],
                },
            },
            [{"count": 4}],
        ),
        ([1, 2], {"type": "array", "minItems": 2, "maxItems": 2}, [1, 2]),
        ([1], {"type": "array", "items": "untyped"}, [1]),
    ],
)
def test_array_schema_accepts_and_coerces_supported_values(
    raw: Any, schema: dict[str, Any], expected: Any
) -> None:
    assert _value(_validate_value(raw, schema)) == expected


@pytest.mark.parametrize(
    ("raw", "schema", "expected_reason"),
    [
        ("not an array", {"type": "array"}, "type_mismatch"),
        ([1], {"type": "array", "minItems": 2}, "array_too_small"),
        ([1, 2], {"type": "array", "maxItems": 1}, "array_too_large"),
        (["bad"], {"type": "array", "items": {"type": "integer"}}, "type_mismatch"),
        ([1, "bad"], {"type": "array", "items": {"type": "integer"}}, "type_mismatch"),
    ],
)
def test_array_schema_reports_bounds_and_item_errors(
    raw: Any, schema: dict[str, Any], expected_reason: str
) -> None:
    assert _issues(_validate_value(raw, schema))[0]["reason"] == expected_reason


@pytest.mark.parametrize(
    ("arguments", "schema", "expected"),
    [
        (
            {},
            {"type": "object", "properties": {"enabled": {"type": "boolean", "default": False}}},
            {"enabled": False},
        ),
        (
            {},
            {"type": "object", "properties": {"count": {"type": "integer", "default": 0}}},
            {"count": 0},
        ),
        (
            {},
            {"type": "object", "properties": {"query": {"type": "string", "default": ""}}},
            {"query": ""},
        ),
        (
            {"query": "x"},
            {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            {"query": "x"},
        ),
    ],
)
def test_object_schema_preserves_present_values_and_falsey_defaults(
    arguments: dict[str, Any], schema: dict[str, Any], expected: dict[str, Any]
) -> None:
    result = validator.validate_and_coerce(arguments, schema)
    assert result == {"ok": True, "arguments": expected}


@pytest.mark.parametrize(
    ("arguments", "schema", "expected_path"),
    [
        ({}, {"type": "object", "required": ["ticker"]}, "$.ticker"),
        (
            {},
            {"type": "object", "properties": {"ticker": {"default": None}}, "required": ["ticker"]},
            "$.ticker",
        ),
        (
            {"nested": {}},
            {
                "type": "object",
                "properties": {
                    "nested": {
                        "type": "object",
                        "required": ["ticker"],
                    }
                },
            },
            "$.nested.ticker",
        ),
    ],
)
def test_object_schema_reports_missing_required_paths(
    arguments: dict[str, Any], schema: dict[str, Any], expected_path: str
) -> None:
    result = validator.validate_and_coerce(arguments, schema)
    assert _issues(result)[0]["path"] == expected_path


@pytest.mark.parametrize("field", ["extra", "ticker", "x", "nested"])
def test_object_schema_rejects_additional_fields_with_repair_hint(field: str) -> None:
    result = validator.validate_and_coerce(
        {field: "value"},
        {"type": "object", "properties": {"allowed": {"type": "string"}}},
    )
    issues = _issues(result)
    assert issues[0]["reason"] == "additional_properties"
    assert result["meta"]["repair_hint"]["action"] == "drop_unsupported_fields"


@pytest.mark.parametrize(
    ("extra_value", "valid"),
    [
        ("small", True),
        ([1, 2], True),
        ({"x": "y"}, True),
        ("x" * (ArgumentValidator.SCHEMA_MAX_STRING_LENGTH + 1), False),
        ([None] * (ArgumentValidator.SCHEMA_MAX_ARRAY_ITEMS + 1), False),
    ],
)
def test_object_schema_additional_properties_obey_generic_limits(
    extra_value: Any, valid: bool
) -> None:
    result = validator.validate_and_coerce(
        {"extra": extra_value},
        {"type": "object", "additionalProperties": True},
    )
    assert result["ok"] is valid


@pytest.mark.parametrize("depth", [1, 2, 3, 4, 5, 6, 7, 8])
def test_schema_less_arguments_accept_depth_at_or_below_limit(depth: int) -> None:
    arguments: Any = {}
    for _ in range(depth - 1):
        arguments = {"nested": arguments}
    assert validator.validate_and_coerce(arguments, None)["ok"] is True


@pytest.mark.parametrize("depth", [9, 10, 12])
def test_schema_less_arguments_reject_depth_above_limit(depth: int) -> None:
    arguments: Any = {}
    for _ in range(depth - 1):
        arguments = {"nested": arguments}
    issues = _issues(validator.validate_and_coerce(arguments, None))
    assert issues[0]["reason"] == "depth_exceeded"


@pytest.mark.parametrize(
    ("arguments", "valid"),
    [
        ({"text": "x" * 4095}, True),
        ({"text": "x" * 4096}, True),
        ({"text": "x" * 4097}, False),
        ({"items": [None] * 999}, True),
        ({"items": [None] * 1000}, True),
        ({"items": [None] * 1001}, False),
    ],
)
def test_schema_less_arguments_enforce_generic_string_and_array_limits(
    arguments: dict[str, Any], valid: bool
) -> None:
    assert validator.validate_and_coerce(arguments, None)["ok"] is valid


@pytest.mark.parametrize("arguments", [None, [], 1, "{}", True, 1.5])
def test_non_object_arguments_fail_with_structured_type_issue(arguments: Any) -> None:
    result = validator.validate_and_coerce(arguments, None)
    issues = _issues(result)
    assert issues == [{"path": "$", "reason": "type_mismatch", "expected": "object"}]


def test_missing_required_fields_produce_actionable_repair_hint() -> None:
    result = validator.validate_and_coerce(
        {},
        {
            "type": "object",
            "properties": {"ticker": {"type": "string"}, "period": {"type": "string"}},
            "required": ["ticker", "period"],
        },
    )

    assert result["meta"]["repair_hint"] == {
        "action": "add_required_fields",
        "required_fields": ["period", "ticker"],
        "message": "Add all required fields and retry.",
    }
