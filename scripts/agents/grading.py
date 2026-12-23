"""Resume interrupted grading at individual completed checks, including failures."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from scripts.agents.trial_metrics import freeze

_ACTIVE: ContextVar[tuple[Path, str] | None] = ContextVar("grading_scope", default=None)


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def pin(folder: Path, plan: dict[str, Any], records: list[dict[str, Any]]) -> str:
    key = digest([plan, records])
    freeze(folder / "grading.json", dict(inputs=key))
    return key


@contextmanager
def checkpoint(folder: Path, inputs: str, job: str) -> Iterator[None]:
    token = _ACTIVE.set((folder, digest([inputs, job])))
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def check(key: Any, run: Callable[[], bool]) -> bool:
    current = _ACTIVE.get()
    if current is None:
        return run()
    folder, scope = current
    identity = digest([scope, key])
    path = folder / f"check-{identity}.json"
    if path.exists():
        saved = json.loads(path.read_text())
        if (
            not isinstance(saved, dict)
            or type(saved.get("passed")) is not bool
            or saved.get("digest") != digest([identity, saved["passed"]])
        ):
            raise ValueError("Grading checkpoint changed")
        return bool(saved["passed"])
    passed = run()
    freeze(path, dict(passed=passed, digest=digest([identity, passed])))
    return passed
