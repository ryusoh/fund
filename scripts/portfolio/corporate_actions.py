#!/usr/bin/env python3.11
"""Split-source comparison and corporate-action quarantine.

`data/split_history.csv` is the authoritative split ledger. A cached Yahoo
actions export may be compared against it on demand; Yahoo is advisory only:
it never writes `split_history.csv`, never runs in CI, and complex actions
(mergers, spin-offs, ticker changes) are quarantined for manual review.
Ordinary dividends are excluded — they create no stock-ledger row.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.portfolio.reconcile_holdings import (
    Issue,
    Split,
    load_splits,
    parse_split_ratio,
)
from scripts.utils.yf_cache import configure_yfinance_cache

KIND_SPLIT = 'split'
KIND_DIVIDEND = 'dividend'
KIND_COMPLEX = 'complex'

STATUS_MATCH = 'MATCH'
STATUS_DATE_MISMATCH = 'DATE_MISMATCH'
STATUS_LOCAL_ONLY = 'LOCAL_ONLY'
STATUS_YAHOO_ONLY = 'YAHOO_ONLY'

DEFAULT_SPLITS_PATH = Path(__file__).resolve().parents[2] / 'data' / 'split_history.csv'


class ActionsCacheError(ValueError):
    """Raised when a Yahoo actions cache file is malformed."""


@dataclass(frozen=True)
class YahooAction:
    ticker: str
    kind: str
    ex_date: Optional[date] = None
    ratio: Optional[str] = None
    description: str = ''

    def to_dict(self) -> Dict[str, object]:
        return {
            'ticker': self.ticker,
            'kind': self.kind,
            'ex_date': self.ex_date.isoformat() if self.ex_date else None,
            'ratio': self.ratio,
            'description': self.description,
        }


@dataclass(frozen=True)
class SplitComparison:
    ticker: str
    ratio: str
    local_date: Optional[date]
    yahoo_date: Optional[date]
    status: str

    def to_dict(self) -> Dict[str, object]:
        return {
            'ticker': self.ticker,
            'ratio': self.ratio,
            'local_date': self.local_date.isoformat() if self.local_date else None,
            'yahoo_date': self.yahoo_date.isoformat() if self.yahoo_date else None,
            'status': self.status,
        }


@dataclass
class ActionsReport:
    comparisons: List[SplitComparison] = field(default_factory=list)
    quarantined: List[YahooAction] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            'comparisons': [item.to_dict() for item in self.comparisons],
            'quarantined': [action.to_dict() for action in self.quarantined],
            'issues': [issue.to_dict() for issue in self.issues],
        }


def canonical_ratio(raw: str) -> str:
    """Normalize a split ratio string for source comparison."""
    parts = raw.strip().split(':', 1)
    if len(parts) != 2:
        raise ActionsCacheError(f'Invalid split ratio: {raw!r}')
    return f'{parts[0].strip()}:{parts[1].strip()}'


def _parse_cache_date(raw: object, ticker: str) -> Optional[date]:
    if raw in (None, ''):
        return None
    try:
        return date.fromisoformat(str(raw))
    except ValueError as exc:
        raise ActionsCacheError(f'{ticker}: invalid ex_date: {raw!r}') from exc


def load_actions_cache(path: Path) -> Dict[str, List[YahooAction]]:
    """Parse a cached Yahoo actions export: {ticker: [action, ...]}."""
    if not path.exists():
        raise FileNotFoundError(f'Missing actions cache: {path}')
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ActionsCacheError(f'{path}: invalid JSON: {exc}') from exc
    if not isinstance(payload, dict):
        raise ActionsCacheError(f'{path}: cache must be a JSON object keyed by ticker')
    actions: Dict[str, List[YahooAction]] = {}
    for raw_ticker, raw_actions in payload.items():
        ticker = str(raw_ticker).strip().upper()
        if not isinstance(raw_actions, list):
            raise ActionsCacheError(f'{path}: {ticker} actions must be a list')
        parsed: List[YahooAction] = []
        for raw_action in raw_actions:
            if not isinstance(raw_action, dict):
                raise ActionsCacheError(f'{path}: {ticker} action must be an object')
            kind = str(raw_action.get('kind', '')).strip().lower()
            if kind not in {KIND_SPLIT, KIND_DIVIDEND, KIND_COMPLEX}:
                raise ActionsCacheError(f'{path}: {ticker} unknown kind: {kind!r}')
            ratio = raw_action.get('ratio')
            parsed.append(
                YahooAction(
                    ticker=ticker,
                    kind=kind,
                    ex_date=_parse_cache_date(raw_action.get('ex_date'), ticker),
                    ratio=str(ratio).strip() if ratio not in (None, '') else None,
                    description=str(raw_action.get('description', '')),
                )
            )
        actions[ticker] = parsed
    return actions


def compare_actions(
    local_splits: Dict[str, List[Split]],
    yahoo_actions: Dict[str, List[YahooAction]],
) -> ActionsReport:
    """Compare local authoritative splits against cached Yahoo actions.

    Dividends are excluded (no stock-ledger row). Complex actions are
    quarantined. Split proposals are matched by (ticker, canonical ratio);
    equal ratios with different ex-dates report DATE_MISMATCH without any
    automatic edit.
    """
    report = ActionsReport()
    local_index: Dict[Tuple[str, str], List[Split]] = {}
    for ticker, splits in local_splits.items():
        for split in splits:
            key = (ticker, canonical_ratio(split.ratio))
            local_index.setdefault(key, []).append(split)

    yahoo_index: Dict[Tuple[str, str], List[YahooAction]] = {}
    for ticker, actions in yahoo_actions.items():
        for action in actions:
            if action.kind == KIND_DIVIDEND:
                continue
            if action.kind == KIND_COMPLEX or action.ratio is None or action.ex_date is None:
                report.quarantined.append(action)
                continue
            try:
                canonical = canonical_ratio(action.ratio)
            except ActionsCacheError:
                report.quarantined.append(action)
                continue
            try:
                parse_split_ratio(canonical)
            except ValueError:
                report.quarantined.append(action)
                continue
            yahoo_index.setdefault((ticker, canonical), []).append(action)

    for key in sorted(set(local_index) | set(yahoo_index)):
        ticker, ratio = key
        local_group = sorted(local_index.get(key, []), key=lambda split: split.split_date)
        yahoo_group = sorted(
            yahoo_index.get(key, []), key=lambda action: action.ex_date or date.min
        )
        if local_group and not yahoo_group:
            for split in local_group:
                report.comparisons.append(
                    SplitComparison(ticker, ratio, split.split_date, None, STATUS_LOCAL_ONLY)
                )
            continue
        if yahoo_group and not local_group:
            for action in yahoo_group:
                report.comparisons.append(
                    SplitComparison(ticker, ratio, None, action.ex_date, STATUS_YAHOO_ONLY)
                )
            continue
        local_dates = [split.split_date for split in local_group]
        yahoo_dates = [action.ex_date for action in yahoo_group]
        status = STATUS_MATCH if local_dates == yahoo_dates else STATUS_DATE_MISMATCH
        for index in range(max(len(local_dates), len(yahoo_dates))):
            local_date = local_dates[index] if index < len(local_dates) else None
            yahoo_date = yahoo_dates[index] if index < len(yahoo_dates) else None
            report.comparisons.append(
                SplitComparison(ticker, ratio, local_date, yahoo_date, status)
            )
    return report


def fetch_actions(tickers: List[str], cache_path: Path) -> None:
    """Fetch Yahoo splits/dividends for tickers into a local JSON cache.

    Manual, advisory use only: never invoked by CI or the reconcile path.
    """
    from fractions import Fraction  # noqa: PLC0415 - deferred: manual use only

    import yfinance  # noqa: PLC0415 - deferred: manual use only, never in CI

    configure_yfinance_cache(yfinance)

    payload: Dict[str, List[dict]] = {}
    for raw_ticker in tickers:
        ticker = raw_ticker.strip().upper()
        instrument = yfinance.Ticker(ticker)
        actions: List[dict] = []
        for ex_date, ratio in instrument.splits.items():
            fraction = Fraction(float(ratio)).limit_denominator(1000)
            actions.append(
                {
                    'kind': KIND_SPLIT,
                    'ex_date': ex_date.date().isoformat(),
                    'ratio': f'{fraction.numerator}:{fraction.denominator}',
                }
            )
        for ex_date in instrument.dividends.index:
            actions.append({'kind': KIND_DIVIDEND, 'ex_date': ex_date.date().isoformat()})
        payload[ticker] = actions
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote Yahoo actions cache for {len(payload)} ticker(s) to {cache_path}')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest='command', required=True)

    fetch_parser = subparsers.add_parser(
        'fetch', help='Fetch Yahoo actions into a JSON cache (manual use only)'
    )
    fetch_parser.add_argument('tickers', nargs='+', help='Tickers to fetch')
    fetch_parser.add_argument('--cache', type=Path, required=True, help='Cache output path')

    compare_parser = subparsers.add_parser(
        'compare', help='Compare a cached Yahoo actions export against split_history.csv'
    )
    compare_parser.add_argument('--cache', type=Path, required=True)
    compare_parser.add_argument('--splits', type=Path, default=DEFAULT_SPLITS_PATH)
    compare_parser.add_argument('--json', action='store_true', help='Emit JSON instead of text')
    return parser


def render_text(report: ActionsReport) -> str:
    lines = ['CORPORATE ACTIONS COMPARISON', '=' * 30]
    for item in report.comparisons:
        lines.append(
            f'  [{item.status}] {item.ticker} {item.ratio} '
            f'local={item.local_date} yahoo={item.yahoo_date}'
        )
    for action in report.quarantined:
        lines.append(f'  [QUARANTINED] {action.ticker} {action.kind} {action.description}')
    if not report.comparisons and not report.quarantined:
        lines.append('No comparisons.')
    return '\n'.join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == 'fetch':
        fetch_actions(args.tickers, args.cache)
        return 0
    try:
        report = compare_actions(load_splits(args.splits), load_actions_cache(args.cache))
    except (FileNotFoundError, ActionsCacheError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_text(report))
    return 0


if __name__ == '__main__':
    sys.exit(main())
