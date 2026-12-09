"""Prune stale sibling-repo sync staging dirs under .agents/state/.

The cross-repo skills (consolidate-docs, sibling-repo-sync) stage sibling
checkouts under <repo>/.agents/state/ (gitignored) to diff, probe, and apply
changes. Those copies are regenerable and accumulate until removed. This
utility reports or deletes staging dirs whose newest content is older than a
threshold, so a concurrent session mid-sync (fresh mtimes) is never touched.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

# Staging dir names created by the cross-repo skills. Explicit list — never
# guess inside .agents/state/, which also holds task-harness state that must
# survive pruning.
STAGING_DIR_NAMES = ('sibling-consolidate-sync', 'sibling-sync')
DEFAULT_ROOTS = (
    Path.home() / 'dev' / 'fund',
    Path.home() / 'dev' / 'anki',
    Path.home() / 'dev' / 'networking',
    Path.home() / 'dev' / 'ryusoh.github.io',
)
DEFAULT_MAX_AGE_HOURS = 48.0


def _newest_mtime_seconds(path: Path) -> float:
    newest = 0.0
    for dirpath, _dirnames, filenames in os.walk(path):
        for name in filenames:
            mtime = (Path(dirpath) / name).stat().st_mtime
            newest = max(newest, mtime)
    if newest == 0.0:
        newest = path.stat().st_mtime
    return newest


def _stale_dirs(root: Path, max_age_hours: float, now: float) -> list[Path]:
    state = root / '.agents' / 'state'
    if not state.is_dir():
        return []
    cutoff = now - max_age_hours * 3600
    stale = []
    for name in STAGING_DIR_NAMES:
        candidate = state / name
        if candidate.is_dir() and _newest_mtime_seconds(candidate) < cutoff:
            stale.append(candidate)
    return stale


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('check', 'prune'))
    parser.add_argument('--roots', nargs='+', type=Path, default=list(DEFAULT_ROOTS))
    parser.add_argument('--max-age-hours', type=float, default=DEFAULT_MAX_AGE_HOURS)
    args = parser.parse_args(argv)

    now = time.time()
    scanned = 0
    stale_total = 0
    for root in args.roots:
        if not (root / '.git').exists():
            print(f'skipped (not a git repo): {root}', file=sys.stderr)
            continue
        scanned += 1
        for path in _stale_dirs(root, args.max_age_hours, now):
            stale_total += 1
            print(f'{args.command}: {path}')
            if args.command == 'prune':
                shutil.rmtree(path)
    print(f'{stale_total} staging dir(s) across {scanned} repo(s)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
