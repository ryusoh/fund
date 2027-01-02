"""The calendar is a complete projection of the daily equity ledger."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.pnl import update_daily_pnl as pnl


def fixture():
    days = pd.date_range("2026-01-02", periods=6)
    values = pd.DataFrame(
        {
            "market_value": [100.0, 100.0, 100.0, 200.0, 105.0, 110.0],
            "income": [0.0, 0.0, 0.0, 0.0, 5.0, 0.0],
        },
        index=days,
    )
    flows = pd.DataFrame(
        {
            "cashflow": [-100.0, -100.0, 100.0, 0.0],
            "contribution": [100.0, 100.0, 0.0, 0.0],
            "withdrawal": [0.0, 0.0, 100.0, 0.0],
            "internal_cash": [0.0, 0.0, 0.0, -5.0],
        },
        index=days[[0, 3, 4, 5]],
    )
    fx = pd.DataFrame({"USD": 1.0, "JPY": 100.0, "CNY": 7.0, "KRW": 1300.0}, index=days)
    index = pd.Series([1.0, 1.0, 1.0, 1.0, 1.05, 1.05], index=days, name="twrr")
    return values, flows, fx, index


def test_closed_ledger_credits_income_and_excludes_internal_and_external_funding():
    values, flows, fx, index = fixture()
    fx.iloc[3:, 1] = 110
    report = pnl.daily_report(values, flows, fx, index)
    assert report.pnl_usd.tolist() == [0, 0, 0, 0, 10, 0]
    assert report.return_usd.iloc[4] == pytest.approx(0.05)
    assert report.is_session.tolist() == [1, 0, 0, 1, 1, 1]
    assert report.pnl_jpy.iloc[3] == 1000
    assert report.return_jpy.iloc[3] == pytest.approx(1000 / 21000)
    assert report.net_funding_usd.sum() == 100
    assert report.value_cny.iloc[3] == 1400


@pytest.mark.parametrize("amount", [np.nan, np.inf, 0, -1])
@pytest.mark.parametrize("currency", pnl.CURRENCIES)
def test_incomplete_fx_stops_all_currencies(amount, currency):
    v, c, f, t = fixture()
    f.loc[f.index[0], currency] = amount
    with pytest.raises(ValueError, match="FX"):
        pnl.daily_report(v, c, f, t)


def test_rejects_inconsistent_inputs():
    v, c, f, t = fixture()
    for args in [
        (v, c, f, t + 1),
        (v.iloc[1:], c, f, t),
        (v, c, f.iloc[::-1], t),
        (v, pd.concat([c, c]), f, t),
        (v, c, f.shift(-10, freq="D"), t),
        (v, c, f.iloc[1:], t),
        (v.drop(v.index[2]), c, f, t.drop(t.index[2])),
    ]:
        with pytest.raises(ValueError):
            pnl.daily_report(*args)


def test_full_restatement_is_idempotent_and_preserves_last_good_on_failure(
    tmp_path: Path, monkeypatch
):
    v, c, f, t = fixture()
    monkeypatch.setattr(pnl, "DATA", tmp_path)
    v.to_parquet(tmp_path / "daily_market_value.parquet")
    c.to_parquet(tmp_path / "daily_cash_flow.parquet")
    f.to_csv(tmp_path / "fx_daily_rates.csv", index_label="date")
    t.to_frame().to_parquet(tmp_path / "twrr_series.parquet")
    path = tmp_path / "historical_portfolio_values.csv"
    path.write_text("date,value_usd\n2026-01-02,9999\n")
    pnl.main()
    original = path.read_bytes()
    assert pd.read_csv(path).value_usd.tolist() == v.market_value.tolist()
    pnl.main()
    assert original == path.read_bytes()
    (t + 1).to_frame().to_parquet(tmp_path / "twrr_series.parquet")
    with pytest.raises(ValueError):
        pnl.main()
    assert original == path.read_bytes()


def test_estimated_holdings_cannot_overwrite_the_closed_calendar():
    from datetime import date

    from scripts.data.backfill_portfolio_history import backfill_portfolio_history

    with pytest.raises(ValueError, match="twrr-refresh"):
        backfill_portfolio_history(
            date(2020, 1, 1),
            pnl.DATA / "historical_portfolio_values.csv",
            pnl.DATA / "holdings_details.json",
        )


def test_revision_log_preserves_missing_days_and_original_numbers(tmp_path):
    from io import StringIO

    from scripts.pnl.calendar_revisions import compare

    old = tmp_path / "old"
    new = tmp_path / "new"
    old.write_text("date,value_usd\n2026-01-01,1.0\n2026-01-02,2.33\n")
    new.write_text("date,value_usd\n2026-01-01,1\n2026-01-02,2.31\n2026-01-03,4\n")
    result = StringIO()
    compare(old, new, "split", result)
    assert result.getvalue().splitlines()[1:] == [
        "2026-01-02,value_usd,2.33,2.31,-0.02,split",
        "2026-01-03,value_usd,,4,,split",
    ]
    new.write_text(new.read_text() + "2026-01-03,5\n")
    with pytest.raises(ValueError, match="Duplicate"):
        compare(old, new, "split", result)


def test_aligning_a_carried_fx_row_twice_does_not_reset_its_age():
    from scripts.utils.fx_history import align_fx

    dates = pd.date_range("2026-01-01", periods=6)
    history = pd.DataFrame({"CNY": [7.0], "CNY_AGE": [0]}, index=dates[:1])
    through_day_four = align_fx(history, dates[:5])
    assert through_day_four.CNY_AGE.tolist() == [0, 1, 2, 3, 4]
    with pytest.raises(ValueError, match="FX"):
        align_fx(through_day_four, dates)


@pytest.mark.parametrize("age", [-1, 0.25, np.nan, np.inf, 5])
def test_invalid_observation_age_stops_the_calendar(age):
    v, c, f, t = fixture()
    f["CNY_AGE"] = age
    with pytest.raises(ValueError, match="FX"):
        pnl.daily_report(v, c, f, t)


def test_income_uses_payment_session_fx_and_never_becomes_external_funding():
    values, flows, fx, index = fixture()
    fx.loc[values.index[4] :, "CNY"] = 8
    report = pnl.daily_report(values, flows, fx, index)
    # Prior 200 * 7, closing (105 + 100 withdrawn + 5 gross distribution) * 8.
    assert report.pnl_cny.iloc[4] == 280
    assert report.return_cny.iloc[4] == pytest.approx(0.2)
    assert report.net_funding_usd.iloc[4] == -100


def test_linked_wealth_uses_local_opening_capital_even_on_a_deposit_day():
    values, flows, fx, index = fixture()
    fx.loc[values.index[3] :, "CNY"] = 8
    report = pnl.daily_report(values, flows, fx, index)
    points = [{"date": str(d.date()), "value": v} for d, v in index.items()]
    pnl.attach_local_wealth(points, report, fx)
    assert points[3]["wealth"]["CNY"] == pytest.approx(1600 / 1500)
    assert points[-1]["wealth"] == pytest.approx({"CNY": 1.12, "JPY": 1.05, "KRW": 1.05})
    assert points[-1]["closingFx"] == {"CNY": 8, "JPY": 100, "KRW": 1300}
    with pytest.raises(ValueError, match="dates"):
        pnl.attach_local_wealth(points[::-1], report, fx)
