"""Idempotent temporary timezone-cache configuration for yfinance."""

from __future__ import annotations

import atexit
import shutil
import tempfile
from typing import Any

_configured_cache_dir: str | None = None


def configure_yfinance_cache(yf_module: Any, *, force: bool = False) -> str:
    """Point ``yf_module`` at a process-scoped temporary tz cache directory.

    Safe to call multiple times in the same process: creates at most one
    temp directory (unless ``force=True``) and registers ``atexit`` cleanup.
    """
    global _configured_cache_dir
    if _configured_cache_dir is None or force:
        cache_dir = tempfile.mkdtemp(prefix="yf-cache-")
        yf_module.set_tz_cache_location(cache_dir)
        atexit.register(shutil.rmtree, cache_dir, ignore_errors=True)
        _configured_cache_dir = cache_dir
    return _configured_cache_dir
