#!/usr/bin/env python3.11
"""Deterministic repository-only inference of legacy sell lot allocations.

The solver consumes only existing buy/sell rows, splits, and current
holdings. Candidate decompositions replay the ledger under fixed disposal
priorities (fifo, lifo, hifo, lofo, pro-rata) and are filtered by hard
constraints: sell quantities, chronological per-lot inventory, split
adjustments, current shares, and current total cost. Each ticker reports its
candidate count, feasible remaining-cost interval, heuristic score, and
sensitivity. Inferred decompositions are labeled INFERRED — never tax-lot
truth — and the aggregate anchor remains the fallback whenever no candidate
matches the anchored cost.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.portfolio.reconcile_holdings import (
    ACTIVE_SHARE_TOLERANCE,
    AVERAGE_COST_ABS_TOLERANCE,
    AVERAGE_COST_REL_TOLERANCE,
    REPLAY_DECIMAL_PRECISION,
    Issue,
    OpenLot,
    ReconciliationReport,
    Split,
    Transaction,
    format_decimal,
    replay_report,
)

PRO_RATA_RULE = 'pro_rata'
RULE_PREFERENCE = ('fifo', 'lifo', 'hifo', 'lofo', PRO_RATA_RULE)

LABEL_INFERRED = 'INFERRED'
LABEL_AGGREGATE = 'AGGREGATE_ESTIMATE'

ISSUE_INFEASIBLE = 'INFERENCE_INFEASIBLE'
ISSUE_ANCHOR_MISMATCH = 'INFERENCE_ANCHOR_MISMATCH'
ISSUE_INDETERMINATE = 'INDETERMINATE_LEGACY_COST'


@dataclass(frozen=True)
class RemainingLot:
    lot_id: str
    quantity: Decimal
    total_cost: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'lot_id': self.lot_id,
            'quantity': format_decimal(self.quantity),
            'total_cost': format_decimal(self.total_cost),
        }


@dataclass(frozen=True)
class CandidateDecomposition:
    rule: str
    remaining_lots: Tuple[RemainingLot, ...]
    total_cost: Decimal
    score: Decimal
    matches_anchor: bool

    def to_dict(self) -> Dict[str, object]:
        return {
            'rule': self.rule,
            'remaining_lots': [lot.to_dict() for lot in self.remaining_lots],
            'total_cost': format_decimal(self.total_cost),
            'score': format_decimal(self.score),
            'matches_anchor': self.matches_anchor,
        }


@dataclass(frozen=True)
class TickerInference:
    ticker: str
    label: str
    chosen_rule: Optional[str]
    candidates: Tuple[CandidateDecomposition, ...]
    feasible_cost_min: Decimal
    feasible_cost_max: Decimal
    feasible_cost_width: Decimal
    sensitivity_ratio: Optional[Decimal]
    cost_quality: str
    issues: Tuple[Issue, ...] = field(default_factory=tuple)

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)

    @property
    def chosen(self) -> Optional[CandidateDecomposition]:
        if self.chosen_rule is None:
            return None
        for candidate in self.candidates:
            if candidate.rule == self.chosen_rule:
                return candidate
        return None

    def to_dict(self) -> Dict[str, object]:
        return {
            'ticker': self.ticker,
            'label': self.label,
            'chosen_rule': self.chosen_rule,
            'candidate_count': self.candidate_count,
            'candidates': [candidate.to_dict() for candidate in self.candidates],
            'feasible_cost_min': format_decimal(self.feasible_cost_min),
            'feasible_cost_max': format_decimal(self.feasible_cost_max),
            'feasible_cost_width': format_decimal(self.feasible_cost_width),
            'sensitivity_ratio': (
                format_decimal(self.sensitivity_ratio)
                if self.sensitivity_ratio is not None
                else None
            ),
            'cost_quality': self.cost_quality,
            'issues': [issue.to_dict() for issue in self.issues],
        }


def _average_tolerance(anchor_average: Decimal) -> Decimal:
    return max(AVERAGE_COST_ABS_TOLERANCE, anchor_average * AVERAGE_COST_REL_TOLERANCE)


def _score(distance: Decimal, tolerance: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        return Decimal('1') / (Decimal('1') + distance / tolerance)


def _remaining_lots(position_lots: Dict[str, OpenLot]) -> Tuple[RemainingLot, ...]:
    remaining = [
        RemainingLot(lot_id=lot.lot_id, quantity=lot.quantity, total_cost=lot.total_cost)
        for lot in position_lots.values()
        if lot.quantity > 0
    ]
    return tuple(sorted(remaining, key=lambda lot: lot.lot_id))


def _candidate(
    rule: str,
    report: ReconciliationReport,
    ticker: str,
    expected_shares: Decimal,
    expected_average: Decimal,
) -> Optional[CandidateDecomposition]:
    """Build a candidate from a rule replay; None when hard constraints fail."""
    quarantined = [issue for issue in report.issues if issue.ticker == ticker]
    if any(issue.code == 'LOT_REPLAY_ERROR' for issue in quarantined):
        return None
    position = report.positions.get(ticker)
    if position is None:
        return None
    if abs(position.shares - expected_shares) > ACTIVE_SHARE_TOLERANCE:
        return None
    if expected_shares <= 0:
        return None
    average = position.average_price
    if average is None:
        return None
    tolerance = _average_tolerance(expected_average)
    distance = abs(average - expected_average)
    matches_anchor = distance <= tolerance
    return CandidateDecomposition(
        rule=rule,
        remaining_lots=_remaining_lots(position.lots),
        total_cost=position.total_cost,
        score=Decimal('1') if matches_anchor else _score(distance, tolerance),
        matches_anchor=matches_anchor,
    )


def infer_ticker(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    ticker: str,
    holdings_row: Dict[str, Decimal],
) -> Optional[TickerInference]:
    """Infer lot decompositions for one held ticker; None when nothing to infer."""
    security_transactions = [
        transaction for transaction in transactions if transaction.security == ticker
    ]
    has_legacy_sell = any(
        transaction.order_type == 'SELL' and not transaction.lot_allocations
        for transaction in security_transactions
    )
    if not has_legacy_sell:
        return None

    expected_shares = holdings_row['shares']
    expected_average = holdings_row['average_price']
    anchor_cost = expected_shares * expected_average
    indeterminate_anchor = expected_shares > 0 and anchor_cost == 0

    candidates: List[CandidateDecomposition] = []
    for rule in RULE_PREFERENCE:
        report = replay_report(
            transactions, splits, legacy_priority=None if rule == PRO_RATA_RULE else rule
        )
        candidate = _candidate(rule, report, ticker, expected_shares, expected_average)
        if candidate is not None:
            candidates.append(candidate)

    if not candidates:
        return TickerInference(
            ticker=ticker,
            label=LABEL_AGGREGATE,
            chosen_rule=None,
            candidates=(),
            feasible_cost_min=Decimal('0'),
            feasible_cost_max=Decimal('0'),
            feasible_cost_width=Decimal('0'),
            sensitivity_ratio=None,
            cost_quality='ESTIMATED',
            issues=(
                Issue(
                    ISSUE_INFEASIBLE,
                    ticker,
                    'No disposal rule reproduces current shares; '
                    'ledger replay disagrees with holdings',
                ),
            ),
        )

    feasible_costs = [candidate.total_cost for candidate in candidates]
    feasible_min = min(feasible_costs)
    feasible_max = max(feasible_costs)
    width = feasible_max - feasible_min
    sensitivity_ratio = width / anchor_cost if anchor_cost > 0 else None

    issues: List[Issue] = []
    if indeterminate_anchor:
        issues.append(
            Issue(
                ISSUE_INDETERMINATE,
                ticker,
                'Holdings carry zero total cost; legacy sale cost is indeterminate',
            )
        )
        return TickerInference(
            ticker=ticker,
            label=LABEL_AGGREGATE,
            chosen_rule=None,
            candidates=tuple(candidates),
            feasible_cost_min=feasible_min,
            feasible_cost_max=feasible_max,
            feasible_cost_width=width,
            sensitivity_ratio=None,
            cost_quality='INDETERMINATE',
            issues=tuple(issues),
        )

    matching = [candidate for candidate in candidates if candidate.matches_anchor]
    if not matching:
        issues.append(
            Issue(
                ISSUE_ANCHOR_MISMATCH,
                ticker,
                'No candidate decomposition matches anchored total cost; '
                'aggregate estimate remains the fallback',
            )
        )
        return TickerInference(
            ticker=ticker,
            label=LABEL_AGGREGATE,
            chosen_rule=None,
            candidates=tuple(candidates),
            feasible_cost_min=feasible_min,
            feasible_cost_max=feasible_max,
            feasible_cost_width=width,
            sensitivity_ratio=sensitivity_ratio,
            cost_quality='ESTIMATED',
            issues=tuple(issues),
        )

    ranked = sorted(
        matching,
        key=lambda candidate: (-candidate.score, RULE_PREFERENCE.index(candidate.rule)),
    )
    chosen = ranked[0]
    return TickerInference(
        ticker=ticker,
        label=LABEL_INFERRED,
        chosen_rule=chosen.rule,
        candidates=tuple(candidates),
        feasible_cost_min=feasible_min,
        feasible_cost_max=feasible_max,
        feasible_cost_width=width,
        sensitivity_ratio=sensitivity_ratio,
        cost_quality='INFERRED',
        issues=tuple(issues),
    )


def infer_lots(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    holdings: Dict[str, Dict[str, Decimal]],
) -> Dict[str, TickerInference]:
    """Infer lot decompositions for every held ticker with legacy sells."""
    transaction_list = list(transactions)
    inferences: Dict[str, TickerInference] = {}
    for ticker in sorted(holdings):
        row = holdings[ticker]
        if row['shares'] <= 0:
            continue
        inference = infer_ticker(transaction_list, splits, ticker, row)
        if inference is not None:
            inferences[ticker] = inference
    return inferences


def inference_to_dict(inferences: Dict[str, TickerInference]) -> Dict[str, object]:
    return {ticker: inference.to_dict() for ticker, inference in sorted(inferences.items())}
