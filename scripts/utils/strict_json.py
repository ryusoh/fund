"""Reject ambiguous object keys and non-finite numbers before validation."""

import json
import math
from typing import Any


def loads(text: str) -> Any:
    """Decode a JSON document, raising JSONDecodeError on invalid input."""

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise json.JSONDecodeError(f"duplicate key {key!r}", text, 0)
            obj[key] = value
        return obj

    def finite(token: str) -> float:
        value = float(token)
        if not math.isfinite(value):
            raise json.JSONDecodeError(f"non-finite number {token}", text, 0)
        return value

    return json.loads(text, object_pairs_hook=unique, parse_constant=finite, parse_float=finite)
