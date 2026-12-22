"""Deterministic checks for mobile viewport and font-preload HTML invariants."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HTML_ENTRYPOINTS = (
    "index.html",
    "position/index.html",
    "calendar/index.html",
    "terminal/index.html",
)
VIEWPORT_RE = re.compile(
    r'<meta\s+[^>]*name="viewport"[^>]*content="([^"]+)"',
    re.IGNORECASE | re.DOTALL,
)
FONT_PRELOAD_RE = re.compile(
    r'<link\s+[^>]*rel="preload"[^>]*href="[^"]*JetBrainsMono-Regular\.woff2"[^>]*>',
    re.IGNORECASE | re.DOTALL,
)


def test_html_entrypoints_use_viewport_fit_cover() -> None:
    """All page entrypoints must set viewport-fit=cover so env(safe-area-inset-*) activates."""
    for rel in HTML_ENTRYPOINTS:
        html = (REPO_ROOT / rel).read_text(encoding="utf-8")
        match = VIEWPORT_RE.search(html)
        assert match is not None, f"{rel}: missing <meta name='viewport'>"
        assert "viewport-fit=cover" in match.group(
            1
        ), f"{rel}: viewport meta must contain viewport-fit=cover (got {match.group(1)!r})"


def test_html_entrypoints_preload_jetbrains_mono_regular() -> None:
    """All page entrypoints must preload JetBrainsMono-Regular.woff2 to curb cold-load swap."""
    for rel in HTML_ENTRYPOINTS:
        html = (REPO_ROOT / rel).read_text(encoding="utf-8")
        match = FONT_PRELOAD_RE.search(html)
        assert match is not None, f"{rel}: missing JetBrainsMono-Regular.woff2 preload link"
        tag = match.group(0)
        assert 'as="font"' in tag, f"{rel}: font preload missing as='font'"
        assert "crossorigin" in tag, f"{rel}: font preload missing crossorigin"
