"""Additional statically identifiable cases in literal pytest and Jest tables."""

import ast
import re

# Restrict JS tables to simple literal arrays, with a callback ending on its
# opening line or at the test's indentation. Never import or run a test file.
_EACH = re.compile(
    r"^(?P<indent>[ \t]*)(?:it|test)\.each\(\s*(?P<table>\[[^;()]*?\])\s*\)\s*\("
    r"(?P<body>[^\n]*?\);[ \t]*$|.*?^\1\}\s*\);[ \t]*$)",
    re.MULTILINE | re.DOTALL,
)


def _jest_rows(table: str) -> int:
    try:
        rows = ast.parse(table, mode="eval").body
    except (SyntaxError, RecursionError):
        return 0
    if not isinstance(rows, ast.List):
        return 0
    for item in ast.walk(rows):
        if isinstance(item, ast.Name) and item.id in {"true", "false", "null"}:
            continue
        if not isinstance(item, (ast.List, ast.Constant, ast.Load, ast.UnaryOp, ast.USub)):
            return 0
    return len({ast.dump(row) for row in rows.elts})


def _pytest_rows(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    if len(fn.decorator_list) != 1:
        return 1
    call = fn.decorator_list[0]
    if not isinstance(call, ast.Call) or ast.unparse(call.func) != "pytest.mark.parametrize":
        return 1
    if len(call.args) != 2 or call.keywords or not isinstance(call.args[1], (ast.List, ast.Tuple)):
        return 1
    try:
        values = ast.literal_eval(call.args[1])
    except (TypeError, ValueError, RecursionError):
        return 1
    return max(1, len({repr(value) for value in values}))


def table_extras(content: str) -> tuple[int, int]:
    tests = assertions = 0
    for match in _EACH.finditer(content):
        rows = _jest_rows(match["table"])
        tests += rows
        checks = re.findall(r"\bexpect\s*\((?!\s*(?:true|false)\s*\))", match["body"])
        assertions += max(0, rows - 1) * len(checks)
    if "pytest.mark.parametrize" in content:
        try:
            tree = ast.parse(content)
        except (SyntaxError, RecursionError):
            return tests, assertions
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith(
                "test_"
            ):
                extra = _pytest_rows(fn) - 1
                tests += extra
                assertions += extra * sum(
                    isinstance(node, ast.Assert) and not isinstance(node.test, ast.Constant)
                    for node in fn.body
                )
    return tests, assertions
