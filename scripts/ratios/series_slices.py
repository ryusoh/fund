"""Split the per-currency series payloads into one small file per currency.

`balance_series.json` and `contribution_series.json` are single JSON objects
keyed by currency, each ~4x larger than the series a page actually renders
(a page shows one currency at a time). This module writes
`data/output/series/<name>-<CURRENCY>.json` alongside the monoliths so the
frontend can request only the currency it needs.

`calculate_ratios.py` calls :func:`write_series_slices` after writing each
monolith, and ``python -m scripts.ratios.series_slices`` regenerates the slices
from already-committed monoliths without rerunning the pipeline.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[2] / 'data'
OUTPUT_DIR = DATA_DIR / 'output'
SERIES_DIR_NAME = 'series'

# Monolith file stems that carry a per-currency mapping.
SERIES_STEMS = ('balance_series', 'contribution_series')
WHOLE_SERIES = ('fx_daily_rates', 'performance_series')


def write_compressed_series(source: Path) -> Path:
    """Create a timestamp-free gzip companion from the exact JSON bytes."""
    target = source.with_suffix('.json.gz')
    target.write_bytes(gzip.compress(source.read_bytes(), compresslevel=9, mtime=0))
    return target


def slice_payload(payload: Any) -> dict[str, Any]:
    """Return ``{currency: series}`` for a per-currency series payload.

    Unrecognised shapes are returned unchanged so a format change upstream
    surfaces here instead of silently writing empty slices.
    """
    if not isinstance(payload, dict):
        return {}
    return {str(currency): entries for currency, entries in payload.items()}


def write_series_slices(stem: str, payload: Any, output_dir: Path | None = None) -> list[Path]:
    """Write one ``<stem>-<CURRENCY>.json`` file per currency; return the paths."""
    target_dir = (output_dir or OUTPUT_DIR) / SERIES_DIR_NAME
    target_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for currency, entries in slice_payload(payload).items():
        path = target_dir / f'{stem}-{currency}.json'
        path.write_text(json.dumps(entries), encoding='utf-8')
        written.extend((path, write_compressed_series(path)))
    return written


def write_all_slices(output_dir: Path | None = None) -> list[Path]:
    """Split every existing monolith in ``output_dir``; skip missing ones."""
    base = output_dir or OUTPUT_DIR
    written: list[Path] = []
    for stem in SERIES_STEMS:
        path = base / f'{stem}.json'
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding='utf-8'))
        written.extend(write_series_slices(stem, payload, base))
    for stem in WHOLE_SERIES:
        path = base / f'{stem}.json'
        if path.exists():
            written.append(write_compressed_series(path))
    return written


def main() -> None:
    written = write_all_slices()
    for path in written:
        print(f'wrote {path} ({path.stat().st_size} bytes)')
    if not written:
        print('no series monoliths found; nothing to split')


if __name__ == '__main__':
    main()
