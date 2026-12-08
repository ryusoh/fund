"""Tests for deterministic repository-only lot inference."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Dict, Iterable, List, Optional

from scripts.portfolio import reconcile_holdings as reconcile
from scripts.portfolio.lot_inference import (
    ISSUE_ANCHOR_MISMATCH,
    ISSUE_INDETERMINATE,
    ISSUE_INFEASIBLE,
    LABEL_AGGREGATE,
    LABEL_INFERRED,
    TickerInference,
    infer_lots,
    inference_to_dict,
)


def _transaction(
    row: int,
    trade_date: str,
    order_type: str,
    quantity: str,
    price: str,
    lot_id: Optional[str] = None,
    lot_allocations: Optional[str] = None,
    security: str = 'XYZ',
) -> reconcile.Transaction:
    return reconcile.Transaction(
        row_number=row,
        trade_date=date.fromisoformat(trade_date),
        order_type=order_type,
        security=security,
        quantity=Decimal(quantity),
        executed_price=Decimal(price),
        lot_id=lot_id,
        lot_allocations=lot_allocations,
    )


def _split(day: str, ratio: str) -> reconcile.Split:
    return reconcile.Split(
        split_date=date.fromisoformat(day), factor=reconcile.parse_split_ratio(ratio), ratio=ratio
    )


def _holdings(shares: str, average: str) -> Dict[str, Dict[str, Decimal]]:
    return {'XYZ': {'shares': Decimal(shares), 'average_price': Decimal(average)}}


def _remaining_by_rule(inference: TickerInference, rule: str) -> Dict[str, Decimal]:
    for candidate in inference.candidates:
        if candidate.rule == rule:
            return {lot.lot_id: lot.total_cost for lot in candidate.remaining_lots}
    raise AssertionError(f'candidate {rule} not found')


def _two_lot_history() -> List[reconcile.Transaction]:
    return [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '10', '200', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'SELL', '5', '300'),
    ]


def test_lifo_and_hifo_reproduce_known_truth() -> None:
    transactions = _two_lot_history()
    expected_average = Decimal('2000') / Decimal('15')

    inferences = infer_lots(transactions, {}, _holdings('15', str(expected_average)))
    inference = inferences['XYZ']

    assert inference.label == LABEL_INFERRED
    assert inference.chosen_rule == 'lifo'
    assert inference.candidate_count == 5
    truth = _remaining_by_rule(inference, 'lifo')
    assert truth == {'lot_a': Decimal('1000'), 'lot_b': Decimal('1000')}
    assert _remaining_by_rule(inference, 'fifo') == {
        'lot_a': Decimal('500'),
        'lot_b': Decimal('2000'),
    }
    assert inference.feasible_cost_min == Decimal('2000')
    assert inference.feasible_cost_max == Decimal('2500')
    assert inference.feasible_cost_width == Decimal('500')
    assert inference.sensitivity_ratio == Decimal('500') / Decimal('2000')
    assert inference.cost_quality == 'INFERRED'
    assert inference.issues == ()


def test_inferred_candidate_preserves_aggregate_cost_exactly() -> None:
    transactions = _two_lot_history()
    expected_average = Decimal('2000') / Decimal('15')

    inferences = infer_lots(transactions, {}, _holdings('15', str(expected_average)))
    chosen = inferences['XYZ'].chosen

    assert chosen is not None
    total_quantity = sum(lot.quantity for lot in chosen.remaining_lots)
    total_cost = sum(lot.total_cost for lot in chosen.remaining_lots)
    assert total_quantity == Decimal('15')
    assert total_cost == Decimal('2000')


def test_determinism_across_runs() -> None:
    transactions = _two_lot_history()
    expected_average = Decimal('2000') / Decimal('15')
    holdings = _holdings('15', str(expected_average))

    first = inference_to_dict(infer_lots(transactions, {}, holdings))
    second = inference_to_dict(infer_lots(transactions, {}, holdings))

    assert first == second


def test_non_unique_matches_rank_by_preference_and_zero_width() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '10', '100', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'SELL', '10', '150'),
    ]

    inferences = infer_lots(transactions, {}, _holdings('10', '100'))
    inference = inferences['XYZ']

    assert inference.label == LABEL_INFERRED
    assert inference.chosen_rule == 'fifo'
    assert inference.candidate_count == 5
    assert all(candidate.matches_anchor for candidate in inference.candidates)
    assert inference.feasible_cost_width == 0
    assert inference.sensitivity_ratio == 0


def test_no_anchor_match_falls_back_to_aggregate() -> None:
    transactions = _two_lot_history()

    inferences = infer_lots(transactions, {}, _holdings('15', '160'))
    inference = inferences['XYZ']

    assert inference.label == LABEL_AGGREGATE
    assert inference.chosen_rule is None
    assert inference.chosen is None
    assert inference.candidate_count == 5
    assert inference.cost_quality == 'ESTIMATED'
    codes = [issue.code for issue in inference.issues]
    assert codes == [ISSUE_ANCHOR_MISMATCH]
    non_matching = [c for c in inference.candidates if not c.matches_anchor]
    assert len(non_matching) == 5
    assert all(candidate.score < 1 for candidate in non_matching)


def test_infeasible_when_no_rule_reproduces_shares() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'SELL', '5', '120'),
    ]

    inferences = infer_lots(transactions, {}, _holdings('8', '100'))
    inference = inferences['XYZ']

    assert inference.label == LABEL_AGGREGATE
    assert inference.candidate_count == 0
    assert inference.chosen_rule is None
    assert [issue.code for issue in inference.issues] == [ISSUE_INFEASIBLE]


def test_quarantined_oversell_makes_inference_infeasible() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'SELL', '6', '120'),
        _transaction(3, '2026-01-03', 'SELL', '6', '120'),
    ]

    inferences = infer_lots(transactions, {}, _holdings('4', '100'))
    inference = inferences['XYZ']

    assert inference.candidate_count == 0
    assert [issue.code for issue in inference.issues] == [ISSUE_INFEASIBLE]


def test_indeterminate_anchor_reports_interval_without_choice() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '0', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'SELL', '4', '1'),
    ]

    inferences = infer_lots(transactions, {}, _holdings('6', '0'))
    inference = inferences['XYZ']

    assert inference.label == LABEL_AGGREGATE
    assert inference.chosen_rule is None
    assert inference.cost_quality == 'INDETERMINATE'
    assert [issue.code for issue in inference.issues] == [ISSUE_INDETERMINATE]
    assert inference.sensitivity_ratio is None


def test_split_adjusted_inventory_is_respected() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-05', 'SELL', '10', '60'),
    ]
    splits = {'XYZ': [_split('2026-01-03', '2:1')]}

    inferences = infer_lots(transactions, splits, _holdings('10', '50'))
    inference = inferences['XYZ']

    assert inference.label == LABEL_INFERRED
    assert inference.chosen_rule == 'fifo'
    chosen = inference.chosen
    assert chosen is not None
    assert len(chosen.remaining_lots) == 1
    lot = chosen.remaining_lots[0]
    assert lot.quantity == Decimal('10')
    assert lot.total_cost == Decimal('500')


def test_explicit_sells_leave_nothing_to_infer() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'SELL', '5', '120', lot_allocations='lot_a:5'),
    ]

    assert infer_lots(transactions, {}, _holdings('5', '100')) == {}


def test_tickers_without_holdings_or_shares_are_skipped() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'SELL', '10', '120'),
    ]

    assert infer_lots(transactions, {}, {}) == {}
    zeroed: Dict[str, Dict[str, Decimal]] = {
        'XYZ': {'shares': Decimal('0'), 'average_price': Decimal('100')}
    }
    assert infer_lots(transactions, {}, zeroed) == {}


def test_non_legacy_transactions_only_replay_is_not_reported() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
    ]

    assert infer_lots(transactions, {}, _holdings('10', '100')) == {}


def _replayed_quantities(
    transactions: Iterable[reconcile.Transaction], priority: str
) -> Dict[str, Decimal]:
    report = reconcile.replay_report(transactions, {}, legacy_priority=priority)
    return {lot_id: lot.quantity for lot_id, lot in report.positions['XYZ'].lots.items()}


def test_replay_legacy_priority_fifo_consumes_oldest_first() -> None:
    transactions = _two_lot_history()

    lots = _replayed_quantities(transactions, 'fifo')

    assert lots == {'lot_a': Decimal('5'), 'lot_b': Decimal('10')}


def test_replay_legacy_priority_lifo_consumes_newest_first() -> None:
    transactions = _two_lot_history()

    lots = _replayed_quantities(transactions, 'lifo')

    assert lots == {'lot_a': Decimal('10'), 'lot_b': Decimal('5')}


def test_replay_legacy_priority_hifo_prefers_highest_unit_cost() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '10', '100', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '10', '100', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'BUY', '10', '200', lot_id='lot_c'),
        _transaction(4, '2026-01-04', 'SELL', '12', '150'),
    ]

    lots = _replayed_quantities(transactions, 'hifo')

    assert lots == {'lot_a': Decimal('10'), 'lot_b': Decimal('8')}


def test_replay_unknown_priority_raises() -> None:
    transactions = _two_lot_history()

    try:
        reconcile.replay_report(transactions, {}, legacy_priority='closest')
    except reconcile.LotReplayError as exc:
        assert 'Unknown legacy disposal priority' in str(exc)
    else:
        raise AssertionError('expected LotReplayError')
