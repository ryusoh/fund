"""Atomic completion markers with config and input identity checks.

Adapted from the run-marker pattern in ``google-research/harness2``: a cached
artifact directory carries a ``.runmark.json`` written atomically via
temp-file + ``os.replace``. Callers can ask both whether the output is reusable
(``is_complete``) and *why* it is not (``why_not``).

Usage::

    from pathlib import Path
    from scripts.agents.runmark import fingerprint_paths, is_complete, why_not, write_mark

    cfg_hash = fingerprint_paths([Path("scripts/analysis/filings_adapter.py")])
    in_hash = fingerprint_paths([Path("data/analysis/NVDA.json")])
    if not is_complete(cache_dir, config_hash=cfg_hash, inputs_hash=in_hash):
        reason = why_not(cache_dir, config_hash=cfg_hash, inputs_hash=in_hash)
        ...  # recompute artifact into cache_dir
        write_mark(cache_dir, run_id="nvda-2026q4", config_hash=cfg_hash, inputs_hash=in_hash)
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Iterable

MARK_FILENAME = ".runmark.json"
MARK_VERSION = 1


def fingerprint_text(text: str) -> str:
    """Return a short deterministic SHA-256 hex digest for UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def fingerprint_paths(paths: Iterable[Path], *, base: Path | None = None) -> str:
    """Return a deterministic SHA-256 hex digest over file names and contents."""
    digest = hashlib.sha256()
    normalized = sorted(
        (Path(p) for p in paths),
        key=lambda p: str(p.relative_to(base) if base and p.is_relative_to(base) else p),
    )
    for path in normalized:
        label = str(path.relative_to(base) if base and path.is_relative_to(base) else path)
        digest.update(label.encode("utf-8"))
        digest.update(b"\0")
        if path.is_file():
            digest.update(path.read_bytes())
        else:
            digest.update(b"<MISSING>")
        digest.update(b"\0")
    return digest.hexdigest()[:16]


def write_mark(
    where: Path,
    *,
    run_id: str,
    config_hash: str | None = None,
    inputs_hash: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Atomically write ``.runmark.json`` into ``where``."""
    target_dir = Path(where)
    target_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "version": MARK_VERSION,
        "run_id": run_id,
        "at": round(time.time(), 3),
        **(extra or {}),
    }
    if config_hash is not None:
        payload["config_hash"] = config_hash
    if inputs_hash is not None:
        payload["inputs_hash"] = inputs_hash

    final_path = target_dir / MARK_FILENAME
    tmp_path = target_dir / f"{MARK_FILENAME}.{os.getpid()}.tmp"
    tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_path, final_path)
    return final_path


def read_mark(where: Path) -> dict[str, Any] | None:
    """Read and parse ``.runmark.json`` from ``where``, or return ``None``."""
    mark_path = Path(where) / MARK_FILENAME
    try:
        data = json.loads(mark_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _field_matches(mark: dict[str, Any], key: str, expected: str | None) -> bool:
    """Return True when ``expected`` is unset, legacy mark lacks ``key``, or values match."""
    if expected is None:
        return True
    recorded = mark.get(key)
    return recorded is None or recorded == expected


def is_complete(
    where: Path,
    *,
    config_hash: str | None = None,
    inputs_hash: str | None = None,
) -> bool:
    """Return True when ``where`` carries a valid matching completion marker."""
    mark = read_mark(where)
    if not mark or mark.get("version") != MARK_VERSION:
        return False
    return _field_matches(mark, "config_hash", config_hash) and _field_matches(
        mark, "inputs_hash", inputs_hash
    )


def why_not(
    where: Path,
    *,
    config_hash: str | None = None,
    inputs_hash: str | None = None,
) -> str:
    """Explain in one sentence why ``where`` is or is not reusable."""
    mark = read_mark(where)
    if not mark:
        return f"no valid {MARK_FILENAME} — never finished or marker unreadable"
    if mark.get("version") != MARK_VERSION:
        return f"marker version {mark.get('version')!r} != {MARK_VERSION}"
    if not _field_matches(mark, "inputs_hash", inputs_hash):
        return (
            f"inputs_hash {mark.get('inputs_hash')} != {inputs_hash} — "
            "source inputs changed since completion"
        )
    if not _field_matches(mark, "config_hash", config_hash):
        return (
            f"config_hash {mark.get('config_hash')} != {config_hash} — "
            "produced by a different configuration or tool version"
        )
    return "reusable"
