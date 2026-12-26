from datetime import date

import pytest

from scripts.analysis.valuation_pit_controls import observations, replay

DAY = date(2026, 12, 25)
SPLIT = date(2026, 1, 1)


def inputs():
    history = dict(
        symbol='X',
        asOf='2026-12-25T00:00:00Z',
        priceBasis='rawClose',
        priceBasisVerified=True,
        epsPointInTimeCertified=True,
        prices=[
            dict(d=d, c=p)
            for d, p in [
                ('2025-09-08', 50),
                ('2025-12-08', 100),
                ('2026-03-09', 125),
                ('2026-12-21', 1),
            ]
        ],
        eps=[
            dict(d=d, v=v)
            for d, v in [
                ('2025-09-04', -1),
                ('2025-12-04', 2),
                ('2026-03-04', 3),
                ('2026-12-18', 1),
            ]
        ],
    )
    annual = dict(
        filed='2025-03-04',
        accession='original',
        comparativeMismatch=False,
        revenue=100,
        shares=10,
        cashMargin=0.3,
        sbcMargin=0.1,
    )
    return history, dict(
        symbol='X',
        statements=[
            annual,
            dict(annual, filed='2026-03-05', cashMargin=0.5),
            dict(annual, filed='2026-03-09', cashMargin=9),
        ],
    )


def test_no_lookahead():
    h, i = inputs()
    out = replay(h, i, date(2027, 1, 1), SPLIT)
    assert out['observations'] == 3 and out['common'] == 1
    row = out['scored'][0]
    assert row['previousWeek'] == '2025-12-08' and row['priorCounts'] == dict(eps=1, owner=2)
    assert row['estimates'] == pytest.approx(dict(previous=100, eps=150, owner=150))
    assert out['metrics']['eps']['mape'] == pytest.approx(0.2)
    h['prices'][2]['c'] = 999
    assert replay(h, i, DAY, SPLIT)['scored'][0]['estimates'] == row['estimates']
    assert not replay(h, i, date(2026, 3, 10), SPLIT)['metrics']


def test_missing_or_invalid():
    h, i = inputs()
    for change in [
        dict(priceBasisVerified=False),
        dict(prices=h['prices'][::-1]),
        dict(eps=h['eps'] * 2),
    ]:
        with pytest.raises(ValueError):
            observations(dict(h, **change), i, DAY)
    assert not observations(h, dict(i, statements=[]), DAY)
    assert not observations(
        h, dict(i, statements=[dict(a, sbcMargin=None) for a in i['statements']]), DAY
    )
    h['prices'][2]['d'] = '2026-03-15'
    assert replay(h, i, DAY, SPLIT)['common'] == 0


def test_quarter_boundary_cannot_reuse_target_price():
    h, i = inputs()
    h['eps'] = [dict(d='2026-03-31', v=2), dict(d='2026-04-01', v=3)]
    h['prices'] = [dict(d='2026-04-06', c=125)]
    with pytest.raises(ValueError, match="overlapping"):
        replay(h, i, DAY, SPLIT)


def test_distinct_releases_in_same_calendar_quarter():
    h, i = inputs()
    h['eps'] = [dict(d='2026-01-08', v=2), dict(d='2026-03-04', v=3)]
    h['prices'] = [dict(d='2026-01-12', c=100), dict(d='2026-03-09', c=125)]
    result = replay(h, i, DAY, SPLIT)
    assert result['observations'] == 2
    assert result['scored'][0]['previousWeek'] == '2026-01-12'
    assert result['scored'][0]['filed'] == '2026-03-04'

    h['eps'].append(dict(d='2026-03-04', v=4))
    with pytest.raises(ValueError, match='duplicate'):
        replay(h, i, DAY, SPLIT)
