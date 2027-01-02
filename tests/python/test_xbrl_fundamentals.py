"""Tests for SEC XBRL fundamentals extraction (scripts.analysis.xbrl_fundamentals)."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from scripts.analysis import xbrl_fundamentals
from scripts.filings.contracts.env_keys import SEC_USER_AGENT_ENV


def _sample_companyfacts() -> dict[str, Any]:
    eps_q = [
        {
            "form": "10-Q",
            "start": "2024-01-01",
            "end": "2024-03-31",
            "filed": "2024-05-01",
            "val": 1.0,
        },
        {
            "form": "10-Q",
            "start": "2024-04-01",
            "end": "2024-06-30",
            "filed": "2024-08-01",
            "val": 1.2,
        },
        {
            "form": "10-Q",
            "start": "2024-07-01",
            "end": "2024-09-30",
            "filed": "2024-11-01",
            "val": 1.3,
        },
        {
            "form": "10-K",
            "start": "2024-10-01",
            "end": "2024-12-31",
            "filed": "2025-02-20",
            "val": 1.5,
        },
        {
            "form": "10-Q",
            "start": "2025-01-01",
            "end": "2025-03-31",
            "filed": "2025-05-02",
            "val": 1.4,
        },
    ]

    def _annual_series(vals: list[float]) -> list[dict[str, Any]]:
        rows = []
        for idx, val in enumerate(vals):
            yr = 2022 + idx
            rows.append(
                {
                    "form": "10-K",
                    "start": f"{yr}-01-01",
                    "end": f"{yr}-12-31",
                    "filed": f"{yr + 1}-02-20",
                    "val": val,
                }
            )
        return rows

    return {
        "facts": {
            "us-gaap": {
                "EarningsPerShareDiluted": {"units": {"USD/shares": eps_q}},
                "RevenueFromContractWithCustomerExcludingAssessedTax": {
                    "units": {"USD": _annual_series([1000.0, 1100.0, 1200.0, 1300.0])}
                },
                "NetIncomeLoss": {"units": {"USD": _annual_series([200.0, 220.0, 240.0, 250.0])}},
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {"USD": _annual_series([260.0, 280.0, 300.0, 320.0])}
                },
                "PaymentsToAcquirePropertyPlantAndEquipment": {
                    "units": {"USD": _annual_series([60.0, 60.0, 60.0, 70.0])}
                },
                "ShareBasedCompensation": {
                    "units": {"USD": _annual_series([30.0, 35.0, 40.0, 50.0])}
                },
                "WeightedAverageNumberOfDilutedSharesOutstanding": {
                    "units": {"shares": _annual_series([100.0, 98.0, 96.0, 94.0])}
                },
            }
        }
    }


def test_extract_pit_ttm_eps_stamps_by_filing_date() -> None:
    pit = xbrl_fundamentals.extract_pit_ttm_eps(_sample_companyfacts())
    assert len(pit) == 2
    assert pit[0] == {"d": "2025-02-20", "v": 5.0, "end": "2024-12-31", "form": "10-K"}
    assert pit[1] == {"d": "2025-05-02", "v": 5.4, "end": "2025-03-31", "form": "10-Q"}


def test_extract_pit_ttm_eps_handles_stock_split_and_ytd_q4() -> None:
    # Simulate a 10:1 split in mid-2024: original 2024 filings reported 10x pre-split EPS,
    # while 2025 filings restated prior-year comparatives post-split.
    # Also omits standalone Q4 90d frames (only 10-K annual frames exist for Q4).
    facts = {
        "facts": {
            "us-gaap": {
                "EarningsPerShareDiluted": {
                    "units": {
                        "USD/shares": [
                            # FY2023 10-K: originally 10.0, restated to 1.0 in FY2024 10-K
                            {
                                "form": "10-K",
                                "start": "2023-01-01",
                                "end": "2023-12-31",
                                "filed": "2024-02-20",
                                "val": 10.0,
                            },
                            {
                                "form": "10-K",
                                "start": "2023-01-01",
                                "end": "2023-12-31",
                                "filed": "2025-02-20",
                                "val": 1.0,
                            },
                            # Q1 2024: originally 3.0, restated to 0.3 in Q1 2025 10-Q
                            {
                                "form": "10-Q",
                                "start": "2024-01-01",
                                "end": "2024-03-31",
                                "filed": "2024-05-01",
                                "val": 3.0,
                            },
                            {
                                "form": "10-Q",
                                "start": "2024-01-01",
                                "end": "2024-03-31",
                                "filed": "2025-05-01",
                                "val": 0.3,
                            },
                            # FY2024 10-K: post-split 1.60
                            {
                                "form": "10-K",
                                "start": "2024-01-01",
                                "end": "2024-12-31",
                                "filed": "2025-02-20",
                                "val": 1.6,
                            },
                            # Q1 2025: post-split 0.50 -> TTM = 1.60 + 0.50 - 0.30 = 1.80
                            {
                                "form": "10-Q",
                                "start": "2025-01-01",
                                "end": "2025-03-31",
                                "filed": "2025-05-01",
                                "val": 0.5,
                            },
                        ]
                    }
                }
            }
        }
    }
    pit = xbrl_fundamentals.extract_pit_ttm_eps(
        facts, split_events=xbrl_fundamentals._split_events("AVGO")
    )
    assert pit == [
        {"d": "2024-02-20", "v": 1.0, "end": "2023-12-31", "form": "10-K"},
        {"d": "2025-02-20", "v": 1.6, "end": "2024-12-31", "form": "10-K"},
        {"d": "2025-05-01", "v": 1.8, "end": "2025-03-31", "form": "10-Q"},
    ]


def test_extract_pit_ttm_eps_normalizes_unrestated_pre_split_quarters_and_multi_splits() -> None:
    # Simulate two splits (4:1 in mid-2021, 10:1 in mid-2024) where older quarters
    # were never re-reported after subsequent splits.
    entries = [
        # 2020 Q1-Q4 (40x pre-current shares, never restated in 2021+)
        {
            "form": "10-Q",
            "start": "2020-01-01",
            "end": "2020-03-31",
            "filed": "2020-05-01",
            "val": 8.0,
        },
        {
            "form": "10-Q",
            "start": "2020-04-01",
            "end": "2020-06-30",
            "filed": "2020-08-01",
            "val": 12.0,
        },
        {
            "form": "10-Q",
            "start": "2020-07-01",
            "end": "2020-09-30",
            "filed": "2020-11-01",
            "val": 16.0,
        },
        {
            "form": "10-K",
            "start": "2020-10-01",
            "end": "2020-12-31",
            "filed": "2021-02-20",
            "val": 20.0,
        },
        # 2021 Q1 originally 24.0, restated to 6.0 in 2022 Q1 after mid-2021 4:1 split
        {
            "form": "10-Q",
            "start": "2021-01-01",
            "end": "2021-03-31",
            "filed": "2021-05-01",
            "val": 24.0,
        },
        {
            "form": "10-Q",
            "start": "2021-01-01",
            "end": "2021-03-31",
            "filed": "2022-05-01",
            "val": 6.0,
        },
        # 2023 Q2-Q4 (10x pre-2024 split, never re-reported in 2024+ quarterly 90d frames)
        {
            "form": "10-Q",
            "start": "2023-04-01",
            "end": "2023-06-30",
            "filed": "2023-08-01",
            "val": 3.0,
        },
        {
            "form": "10-Q",
            "start": "2023-07-01",
            "end": "2023-09-30",
            "filed": "2023-11-01",
            "val": 4.0,
        },
        {
            "form": "10-K",
            "start": "2023-10-01",
            "end": "2023-12-31",
            "filed": "2024-02-20",
            "val": 5.0,
        },
        # 2024 Q1 originally 6.0, restated to 0.6 in 2025 Q1 after mid-2024 10:1 split
        {
            "form": "10-Q",
            "start": "2024-01-01",
            "end": "2024-03-31",
            "filed": "2024-05-01",
            "val": 6.0,
        },
        {
            "form": "10-Q",
            "start": "2024-01-01",
            "end": "2024-03-31",
            "filed": "2025-05-01",
            "val": 0.6,
        },
        # 2024 Q2 post-split 0.7
        {
            "form": "10-Q",
            "start": "2024-04-01",
            "end": "2024-06-30",
            "filed": "2024-08-01",
            "val": 0.7,
        },
    ]
    facts = {"facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": entries}}}}}
    pit = xbrl_fundamentals.extract_pit_ttm_eps(
        facts, split_events=[(date(2021, 7, 20), 4), (date(2024, 6, 10), 10)]
    )
    by_end = {pt["end"]: pt["v"] for pt in pit}
    # 2020 TTM = (8+12+16+20)/40 = 1.40
    assert by_end["2020-12-31"] == pytest.approx(1.4, abs=1e-4)
    # 2021 Q1 TTM = (12+16+20)/40 + 6.0/10 = 1.80
    assert by_end["2021-03-31"] == pytest.approx(1.8, abs=1e-4)
    # 2024 Q1 TTM = 0.3 + 0.4 + 0.5 + 0.6 = 1.80 (no cliff from summing 3+4+5+0.6)
    assert by_end["2024-03-31"] == pytest.approx(1.8, abs=1e-4)
    # 2024 Q2 TTM = 0.4 + 0.5 + 0.6 + 0.7 = 2.20
    assert by_end["2024-06-30"] == pytest.approx(2.2, abs=1e-4)


def test_extract_annual_fundamentals_and_stability() -> None:
    annual = xbrl_fundamentals.extract_annual_fundamentals(_sample_companyfacts())
    # Latest FY: OCF=320, CapEx=70 => FCF=250, Shares=94, SBC=50, NI=250
    assert annual["fcfPerShare"] == pytest.approx(250.0 / 94.0, abs=1e-4)
    assert annual["sbcAdjustedFcfPerShare"] == pytest.approx(200.0 / 94.0, abs=1e-4)
    assert annual["fcfConversion"] == pytest.approx(1.0, abs=1e-4)
    # Shares 100 -> 94 over 3 years => (0.94)**(1/3) - 1 = -0.0204
    assert annual["netShareChange3y"] == pytest.approx(
        (94.0 / 100.0) ** (1.0 / 3.0) - 1.0, abs=1e-4
    )
    stab = annual["fundamentalStability"]
    assert 80.0 <= stab["revenue"] <= 100.0
    assert 80.0 <= stab["netIncome"] <= 100.0
    assert 80.0 <= stab["fcf"] <= 100.0


def test_compute_historical_multiples() -> None:
    pit_eps = [
        {"d": "2025-02-20", "v": 5.0},
        {"d": "2025-05-02", "v": 5.4},
    ]
    prices = [
        {"d": "2025-02-10", "c": 90.0},  # pre-PIT -> skipped
        {"d": "2025-02-24", "c": 100.0},  # P/E = 20.0
        {"d": "2025-03-10", "c": 110.0},  # P/E = 22.0
        {"d": "2025-04-14", "c": 120.0},  # P/E = 24.0
        {"d": "2025-05-05", "c": 108.0},  # P/E = 20.0
        {"d": "2025-05-19", "c": 135.0},  # P/E = 25.0
    ]
    mults = xbrl_fundamentals.compute_historical_multiples(prices, pit_eps)
    assert mults is not None
    assert mults["sampleCount"] == 5
    assert mults["peMedian"] == pytest.approx(22.0)
    assert mults["peP25"] <= mults["peMedian"] <= mults["peP75"] <= mults["peP90"]
    assert mults["currentPePercentile"] == pytest.approx(1.0)


def test_fetch_xbrl_fundamentals_fail_open_without_ua_or_vt(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(SEC_USER_AGENT_ENV, raising=False)
    assert xbrl_fundamentals.fetch_xbrl_fundamentals("NVDA") is None
    assert xbrl_fundamentals.fetch_xbrl_fundamentals("VT") is None

    rc = xbrl_fundamentals.main(["--ticker", "nvda", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "NVDA"
    assert payload["available"] is False


def test_compute_pit_pe_reference_bands_zero_lookahead() -> None:
    pit_eps = [
        {"d": "2024-01-01", "v": 2.0},
        {"d": "2024-02-01", "v": 4.0},
    ]
    # 5 weekly points with P/E = 10, 12, 14, 16, 18 -> P25=12, Med=14, P75=16
    base_prices = [
        {"d": "2024-01-04", "c": 4.0},  # P/E = 2.0 < min_pe=3.0 -> ignored
        {"d": "2024-01-08", "c": 20.0},
        {"d": "2024-01-15", "c": 24.0},
        {"d": "2024-01-22", "c": 28.0},
        {"d": "2024-01-29", "c": 32.0},
        {"d": "2024-02-05", "c": 72.0},  # P/E = 18.0 on EPS 4.0
        {"d": "2024-02-12", "c": 1000.0},  # P/E = 250 > max_pe=200 -> ignored
    ]
    bands_base = xbrl_fundamentals.compute_pit_pe_reference_bands(
        base_prices, pit_eps, target_dates=["2024-02-05"], min_samples=4
    )
    assert len(bands_base) == 1
    assert bands_base[0] == {
        "d": "2024-02-05",
        "p25": pytest.approx(12.0 * 4.0),
        "median": pytest.approx(14.0 * 4.0),
        "p75": pytest.approx(16.0 * 4.0),
    }

    # Appending huge future prices after 2024-02-05 must NOT alter 2024-02-05 bands
    future_prices = base_prices + [
        {"d": "2024-03-01", "c": 400.0},
        {"d": "2024-04-01", "c": 500.0},
    ]
    bands_with_future = xbrl_fundamentals.compute_pit_pe_reference_bands(
        future_prices, pit_eps, target_dates=["2024-02-05"], min_samples=4
    )
    assert bands_with_future == bands_base

    # Gated when fewer than min_samples exist
    assert (
        xbrl_fundamentals.compute_pit_pe_reference_bands(
            base_prices, pit_eps, target_dates=["2024-02-05"], min_samples=10
        )
        == []
    )


def test_compute_share_cagr_3y_normalizes_xbrl_unit_scale_outlier() -> None:
    series = [
        {"end": "2022-12-31", "val": 5_761_291.0},  # reported in thousands vs units
        {"end": "2023-12-31", "val": 5_839_630_000.0},
        {"end": "2024-12-31", "val": 5_916_592_000.0},
        {"end": "2025-12-31", "val": 5_929_576_000.0},
    ]
    expected = round((5_929_576_000.0 / 5_761_291_000.0) ** (1.0 / 3.0) - 1.0, 4)
    assert xbrl_fundamentals._compute_share_cagr_3y(series) == pytest.approx(expected, abs=1e-4)


def test_extract_fundamentals_merges_capex_concepts_and_computes_ttm() -> None:
    # Simulates a filer that tagged FY2022-2023 + 10-Q CapEx as PP&E and FY2024-2025 10-K
    # CapEx as ProductiveAssets, plus 9M'25 / 9M'26 YTD rows in 10-Q.
    def _row(form: str, start: str, end: str, filed: str, val: float) -> dict[str, Any]:
        return {"form": form, "start": start, "end": end, "filed": filed, "val": val}

    facts = {
        "facts": {
            "us-gaap": {
                "RevenueFromContractWithCustomerExcludingAssessedTax": {
                    "units": {
                        "USD": [
                            _row("10-K", "2023-01-01", "2023-12-31", "2024-02-20", 1000.0),
                            _row("10-K", "2024-01-01", "2024-12-31", "2025-02-20", 1200.0),
                            _row("10-K", "2025-01-01", "2025-12-31", "2026-02-17", 1500.0),
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            _row("10-K", "2023-01-01", "2023-12-31", "2024-02-20", 200.0),
                            _row("10-K", "2024-01-01", "2024-12-31", "2025-02-20", 250.0),
                            _row("10-K", "2025-01-01", "2025-12-31", "2026-02-17", 350.0),
                            _row("10-Q", "2025-01-01", "2025-09-30", "2025-11-05", 255.0),
                            _row("10-Q", "2026-01-01", "2026-09-30", "2026-11-04", 380.0),
                            # Standalone Q3 row must not be mistaken for a YTD row
                            _row("10-Q", "2026-07-01", "2026-09-30", "2026-11-04", 150.0),
                        ]
                    }
                },
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {
                        "USD": [
                            _row("10-K", "2023-01-01", "2023-12-31", "2024-02-20", 260.0),
                            _row("10-K", "2024-01-01", "2024-12-31", "2025-02-20", 370.0),
                            _row("10-K", "2025-01-01", "2025-12-31", "2026-02-17", 440.0),
                            _row("10-Q", "2025-01-01", "2025-09-30", "2025-11-05", 310.0),
                            _row("10-Q", "2026-01-01", "2026-09-30", "2026-11-04", 400.0),
                        ]
                    }
                },
                "PaymentsToAcquirePropertyPlantAndEquipment": {
                    "units": {
                        "USD": [
                            _row("10-K", "2023-01-01", "2023-12-31", "2024-02-20", 20.0),
                            _row("10-Q", "2025-01-01", "2025-09-30", "2025-11-05", 10.0),
                            _row("10-Q", "2026-01-01", "2026-09-30", "2026-11-04", 20.0),
                        ]
                    }
                },
                "PaymentsToAcquireProductiveAssets": {
                    "units": {
                        "USD": [
                            # Overlapping 2023 with different value should keep higher-priority PP&E
                            _row("10-K", "2023-01-01", "2023-12-31", "2025-02-20", 99.0),
                            _row("10-K", "2024-01-01", "2024-12-31", "2025-02-20", 15.0),
                            _row("10-K", "2025-01-01", "2025-12-31", "2026-02-17", 15.0),
                        ]
                    }
                },
                "ShareBasedCompensation": {
                    "units": {
                        "USD": [
                            _row("10-K", "2025-01-01", "2025-12-31", "2026-02-17", 44.0),
                            _row("10-Q", "2025-01-01", "2025-09-30", "2025-11-05", 30.0),
                            _row("10-Q", "2026-01-01", "2026-09-30", "2026-11-04", 38.0),
                        ]
                    }
                },
                "WeightedAverageNumberOfDilutedSharesOutstanding": {
                    "units": {
                        "shares": [
                            _row("10-K", "2023-01-01", "2023-12-31", "2024-02-20", 100.0),
                            _row("10-K", "2024-01-01", "2024-12-31", "2025-02-20", 100.0),
                            _row("10-K", "2025-01-01", "2025-12-31", "2026-02-17", 100.0),
                            # Single-quarter row (102) and longer YTD row (100) for same end date
                            _row("10-Q", "2026-07-01", "2026-09-30", "2026-11-04", 102.0),
                            _row("10-Q", "2026-01-01", "2026-09-30", "2026-11-04", 100.0),
                        ]
                    }
                },
            }
        }
    }
    res = xbrl_fundamentals.extract_annual_fundamentals(facts)
    # TTM OCF = 440 + 400 - 310 = 530; TTM CapEx = 15 + 20 - 10 = 25 => TTM FCF = 505
    # TTM SBC = 44 + 38 - 30 = 52 => TTM SBC-adj FCF = 453
    # TTM NI = 350 + 380 - 255 = 475
    # Shares = 100 (YTD preferred over standalone Q3 102)
    assert res["fcfPerShare"] == pytest.approx(5.05, abs=1e-4)
    assert res["sbcAdjustedFcfPerShare"] == pytest.approx(4.53, abs=1e-4)
    assert res["fcfConversion"] == pytest.approx(505.0 / 475.0, abs=1e-4)
    # Stability still uses annual FCF across all 3 years: [260-20=240, 370-15=355, 440-15=425]
    assert res["fundamentalStability"]["fcf"] is not None


def test_extract_annual_fundamentals_skips_stale_capex_fcf() -> None:
    def _row(form: str, start: str, end: str, filed: str, val: float) -> dict[str, object]:
        return {"form": form, "start": start, "end": end, "filed": filed, "val": val}

    facts = {
        "facts": {
            "us-gaap": {
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {
                        "USD": [
                            _row("20-F", "2020-01-01", "2020-12-31", "2021-04-30", 4000.0),
                            _row("20-F", "2025-01-01", "2025-12-31", "2026-04-29", 15000.0),
                        ]
                    }
                },
                "PaymentsToAcquirePropertyPlantAndEquipment": {
                    "units": {
                        "USD": [
                            _row("20-F", "2020-01-01", "2020-12-31", "2021-04-30", 6.0),
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            _row("20-F", "2025-01-01", "2025-12-31", "2026-04-29", 14000.0),
                        ]
                    }
                },
                "WeightedAverageNumberOfDilutedSharesOutstanding": {
                    "units": {
                        "shares": [
                            _row("20-F", "2020-01-01", "2020-12-31", "2021-04-30", 4000.0),
                            _row("20-F", "2025-01-01", "2025-12-31", "2026-04-29", 5000.0),
                        ]
                    }
                },
            }
        }
    }
    res = xbrl_fundamentals.extract_annual_fundamentals(facts, symbol="PDD")
    assert res["ttmShares"] == 1250
    assert res["fcfPerShare"] is None
    assert res["sbcAdjustedFcfPerShare"] is None
    assert res["fcfConversion"] is None
    assert res["fundamentalStability"]["fcf"] is None


@pytest.mark.parametrize("revised", [1.8, 1.0, -1.0])
def test_later_comparative_cannot_change_first_filing_or_infer_split(revised):
    first = {
        "form": "10-K",
        "start": "2023-01-01",
        "end": "2023-12-31",
        "filed": "2024-02-01",
        "val": 2.0,
    }
    rows = [first]
    facts = {"facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": rows}}}}}
    before = xbrl_fundamentals.extract_pit_ttm_eps(facts)
    rows.insert(0, {**first, "filed": "2025-02-01", "val": revised})
    assert xbrl_fundamentals.extract_pit_ttm_eps(facts) == before
    assert before[0]["v"] == 2.0


def test_loss_interrupts_pe_until_positive_eps_returns():
    prices = [{"d": f"2025-01-0{i}", "c": 10} for i in range(1, 8)]
    eps = [{"d": "2025-01-01", "v": 1}, {"d": "2025-01-05", "v": -2}]
    assert xbrl_fundamentals.compute_historical_multiples(prices, eps) is None
    eps.append({"d": "2025-01-07", "v": 2})
    result = xbrl_fundamentals.compute_historical_multiples(prices, eps)
    assert result and result["sampleCount"] == 5
    bands = xbrl_fundamentals.compute_pit_pe_reference_bands(prices, eps, min_samples=1)
    assert [r["d"] for r in bands] == [p["d"] for p in prices[:4] + prices[-1:]]


def test_explicit_split_ledger_only_applies_known_effective_events(tmp_path, monkeypatch):
    path = tmp_path / "splits.csv"
    monkeypatch.setattr(xbrl_fundamentals, "SPLITS_PATH", path)
    path.write_text(
        "Symbol,Split Date,Split Multiplier\nXYZ,2020-02-10,2\nXYZ,2100-01-01,3\nAAA,2021-01-01,4\n"
    )
    assert xbrl_fundamentals._split_events("XYZ") == [(date(2020, 2, 10), 2)]
    with path.open("a") as handle:
        handle.write("XYZ,2020-02-10,3\n")
    with pytest.raises(ValueError, match="Invalid split ledger"):
        xbrl_fundamentals._split_events("XYZ")


def test_analysis_split_history_supplements_portfolio_ledger_once(tmp_path, monkeypatch):
    events = xbrl_fundamentals._split_events
    assert (date(2022, 7, 18), 20) in events("GOOG")
    assert events("AVGO") == [(date(2024, 7, 15), 10)]
    path = tmp_path / "splits.csv"
    monkeypatch.setattr(xbrl_fundamentals, "SPLITS_PATH", path)
    header = "Symbol,Split Date,Split Multiplier\n"
    path.write_text(header + "AVGO,2024-07-15,10\n")
    assert events("AVGO") == [(date(2024, 7, 15), 10)]
    path.write_text(header + "AVGO,2024-07-15,2\n")
    with pytest.raises(ValueError, match="Conflicting split"):
        events("AVGO")


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [
        ("AMZN", [(date(2022, 6, 6), 20)]),
        ("CRM", [(date(2013, 4, 18), 4)]),
        ("LRCX", [(date(2024, 10, 3), 10)]),
        ("NFLX", [(date(2015, 7, 15), 7), (date(2025, 11, 17), 10)]),
        ("TJX", [(date(2012, 2, 3), 2), (date(2018, 11, 7), 2)]),
        ("UNP", [(date(2014, 6, 9), 2)]),
    ],
)
def test_nonportfolio_split_dates_and_factors(symbol, expected, tmp_path, monkeypatch):
    ledger = tmp_path / "splits.csv"
    ledger.write_text("Symbol,Split Date,Split Multiplier\n")
    monkeypatch.setattr(xbrl_fundamentals, "SPLITS_PATH", ledger)
    assert xbrl_fundamentals._split_events(symbol) == expected


def test_netflix_earnings_adjust_only_for_subsequent_splits():
    rows = [
        {"filed": day, "origForm": "10-Q", "origVal": 70.0}
        for day in ("2015-07-14", "2015-07-15", "2025-11-16", "2025-11-17")
    ]
    events = xbrl_fundamentals._split_events("NFLX")
    for _ in range(2):
        xbrl_fundamentals._apply_split_adjustments(rows, events)
        assert [r["val"] for r in rows] == [1, 7, 7, 70]


def _ads_facts():
    facts = _sample_companyfacts()
    gaap = facts["facts"]["us-gaap"]
    for block in gaap.values():
        for rows in block["units"].values():
            for row in rows:
                row["form"] = "20-F"
    years = gaap["NetIncomeLoss"]["units"]["USD"]
    gaap["EarningsPerShareDiluted"]["units"]["USD/shares"] = [
        dict(year, val=v) for year, v in zip(years, [-1, 1.45, 2.6, 2.36], strict=False)
    ]
    return facts


def _fetch_fixture(monkeypatch, tmp_path, symbol, facts):
    async def fetch(*args):
        return facts

    monkeypatch.setenv(SEC_USER_AGENT_ENV, "offline fixture")
    monkeypatch.setattr(xbrl_fundamentals, "_fetch_companyfacts", fetch)
    return xbrl_fundamentals.fetch_xbrl_fundamentals(symbol, workspace=tmp_path)


def test_ads_bundle_normalizes_per_share_values_before_pe_and_band_filters(monkeypatch, tmp_path):
    facts = _ads_facts()
    bundle = _fetch_fixture(monkeypatch, tmp_path, " pdd ", facts)
    assert [p["v"] for p in bundle["pitEps"]] == [-4, 5.8, 10.4, 9.44]
    assert bundle["ttmShares"] == 23.5
    assert bundle["fcfPerShare"] == round(250 / 23.5, 4)
    assert bundle["sbcAdjustedFcfPerShare"] == round(200 / 23.5, 4)
    assert bundle["fcfConversion"] == 1
    assert (
        bundle["netShareChange3y"]
        == xbrl_fundamentals.extract_annual_fundamentals(facts)["netShareChange3y"]
    )
    prices = [{"d": f"2026-02-{day}", "c": 94.4} for day in range(20, 24)]
    assert (
        xbrl_fundamentals.compute_historical_multiples(prices, bundle["pitEps"])["peMedian"] == 10
    )
    # This observation would be above the 200x cutoff using ordinary-share EPS.
    assert (
        xbrl_fundamentals.compute_pit_pe_reference_bands(
            [{"d": "2026-02-21", "c": 944}], bundle["pitEps"], min_samples=1
        )[0]["median"]
        == 944
    )
    assert _fetch_fixture(monkeypatch, tmp_path, "PDD", facts) == bundle


def test_ads_ratio_uses_first_filing_date_and_respects_splits(monkeypatch, tmp_path):
    facts = _ads_facts()
    eps = facts["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"]["USD/shares"]
    eps[0].update(start="2018-04-01", end="2019-03-31", filed="2019-06-05", val=4.97)
    eps.append(dict(eps[0], filed="2020-07-09", val=0.62))
    monkeypatch.setattr(xbrl_fundamentals, "_split_events", lambda _: [(date(2025, 1, 1), 2)])
    points = _fetch_fixture(monkeypatch, tmp_path, "BABA", facts)["pitEps"]
    assert [row["v"] for row in points] == [2.485, 5.8, 20.8, 18.88]
    assert points[0]["d"] == "2019-06-05"


def test_ordinary_and_one_to_one_receipts_preserve_units(monkeypatch, tmp_path):
    for sym, facts in [("XYZ", _sample_companyfacts()), ("NIO", _ads_facts())]:
        bundle = _fetch_fixture(monkeypatch, tmp_path, sym, facts)
        assert bundle["pitEps"] == xbrl_fundamentals.extract_pit_ttm_eps(facts)
        assert bundle["ttmShares"] == 94


def test_stale_or_conflicting_ads_eps_cannot_supply_pe(monkeypatch, tmp_path):
    facts = _ads_facts()
    units = facts["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"]
    latest = units["USD/shares"].pop()
    assert _fetch_fixture(monkeypatch, tmp_path, "BIDU", facts)["pitEps"] == []
    units["USD/shares"].append(latest)
    units["CNY/shares"] = [dict(latest, val=-latest["val"])]
    assert _fetch_fixture(monkeypatch, tmp_path, "XPEV", facts)["pitEps"] == []


def test_ads_comparative_cannot_invalidate_first_filing(monkeypatch, tmp_path):
    facts = _ads_facts()
    units = facts["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"]
    old = dict(units["USD/shares"][0], filed="2026-02-20")
    units["USD/shares"].append(old)
    units["CNY/shares"] = [old]
    assert _fetch_fixture(monkeypatch, tmp_path, "JD", facts)["pitEps"][0]["v"] == -2


def test_ads_subdivision_does_not_imply_dilution_or_restore_stale_cash_flow(monkeypatch, tmp_path):
    facts = _ads_facts()
    gaap = facts["facts"]["us-gaap"]
    shares = gaap["WeightedAverageNumberOfDilutedSharesOutstanding"]["units"]["shares"]
    shares[0].update(start="2019-01-01", end="2019-12-31", filed="2020-03-01", val=1)
    for row in shares[1:]:
        row["val"] = 80
    gaap["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"].pop()
    bundle = _fetch_fixture(monkeypatch, tmp_path, "BIDU", facts)
    assert bundle["netShareChange3y"] == 0
    assert bundle["ttmShares"] == 10 and bundle["fcfPerShare"] is None
    assert bundle["fundamentalStability"]["fcf"] is None


def test_missing_ads_eps_does_not_discard_valid_cash_flow(monkeypatch, tmp_path):
    facts = _ads_facts()
    del facts["facts"]["us-gaap"]["EarningsPerShareDiluted"]
    bundle = _fetch_fixture(monkeypatch, tmp_path, "LI", facts)
    assert not bundle["pitEps"]
    assert bundle["ttmShares"] == 47
    assert bundle["fcfPerShare"] == round(250 / 47, 4)


def test_split_after_last_filing_adjusts_shares_and_eps_together(monkeypatch, tmp_path):
    monkeypatch.setattr(xbrl_fundamentals, "_split_events", lambda _: [(date(2026, 3, 1), 2)])
    bundle = _fetch_fixture(monkeypatch, tmp_path, "PDD", _ads_facts())
    assert bundle["pitEps"][-1]["v"] == 4.72
    assert bundle["ttmShares"] == 47
    assert bundle["fcfPerShare"] == round(250 / 47, 4)
    assert bundle["netShareChange3y"] == pytest.approx((94 / 100) ** (1 / 3) - 1, abs=1e-4)


def _pit(rows):
    block = {"units": {"USD/shares": rows}}
    facts = {"facts": {"us-gaap": {"EarningsPerShareDiluted": block}}}
    return xbrl_fundamentals.extract_pit_ttm_eps(facts)


def _filing(value, **changes):
    row = {
        "form": "10-K",
        "accn": "fy24",
        "start": "2024-01-01",
        "end": "2024-12-31",
        "filed": "2025-02-10",
        "val": value,
    }
    return {**row, **changes}


def test_pit_respects_filing_chronology_and_does_not_break_ties_by_input_order():
    original = _filing(4)
    assert _pit([_filing(4, form=None)]) == []
    assert _pit([_filing(4, filed="2024-12-01")]) == []
    assert _pit([original, _filing(10)]) == []
    assert _pit([_filing(10), original]) == []
    later = _filing(10, accn="amended", filed="2025-06-01")
    points = _pit([later, original, original])
    assert points == [{"d": "2025-02-10", "v": 4, "end": "2024-12-31", "form": "10-K"}]
    prices = [{"d": "2025-02-09", "c": 100}, {"d": "2025-02-10", "c": 80}]
    assert xbrl_fundamentals.compute_pit_pe_reference_bands(prices, points, min_samples=1) == [
        {"d": "2025-02-10", "median": 80, "p25": 80, "p75": 80}
    ]


def test_pit_requires_contiguous_quarters_and_a_full_year():
    rows = _sample_companyfacts()["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"][
        "USD/shares"
    ][:4]
    for start in ("2024-03-31", "2024-04-02"):
        assert _pit([rows[0], dict(rows[1], start=start), *rows[2:]]) == []
    extra = dict(rows[0], start="2024-01-05", end="2024-04-05")
    assert _pit([rows[0], extra, rows[1], rows[2]]) == []
    assert (
        _pit([dict(rows[0], start="2024-01-15"), *rows[1:3], dict(rows[3], end="2024-12-18")]) == []
    )
    assert _pit([*rows[:3], dict(rows[3], end="2025-01-07")])[0]["v"] == 5


def test_pit_ytd_bridge_requires_nonoverlapping_periods():
    fy = _filing(8)
    prior = _filing(2, form="10-Q", accn="q1", end="2024-03-31", filed="2024-05-01")
    current = _filing(
        3, form="10-Q", accn="next", start="2025-01-01", end="2025-03-31", filed="2025-05-05"
    )
    assert _pit([prior, fy, current])[-1]["v"] == 9
    assert _pit([prior, fy, dict(current, start="2024-12-30")]) == _pit([fy])
    assert _pit([dict(prior, start="2024-01-03"), fy, current]) == _pit([fy])


@pytest.mark.parametrize("years", [(0, 1, 2, 3), (0, 1, 3), (0, 3)])
def test_share_dilution_uses_fiscal_span_and_adjusted_share_basis(years):
    shares = [
        _filing(
            100 * 1.015**y * (2 if y > 0 else 1),
            start=f"{2020+y}-01-01",
            end=f"{2020+y}-12-31",
            filed=f"{2021+y}-02-15",
            accn=f"fy{y}",
        )
        for y in years
    ]
    block = {"units": {"shares": shares}}
    facts = {"facts": {"us-gaap": {"WeightedAverageNumberOfDilutedSharesOutstanding": block}}}
    annual = xbrl_fundamentals.extract_annual_fundamentals(
        facts, split_events=[(date(2021, 8, 1), 2)]
    )
    assert annual["netShareChange3y"] == 0.015


def test_share_change_excludes_incomparable_horizons():
    rows = [{"end": "2020-12-31", "val": 100}, {"end": "2025-12-31", "val": 133.1}]
    assert xbrl_fundamentals._compute_share_cagr_3y(rows) is None
    rows[1]["end"] = "2023-06-30"
    assert xbrl_fundamentals._compute_share_cagr_3y(rows) is None


def _cash_inputs():
    return {
        "NetCashProvidedByUsedInOperatingActivities": [_filing(120)],
        "PaymentsToAcquirePropertyPlantAndEquipment": [_filing(20)],
        "WeightedAverageNumberOfDilutedSharesOutstanding": [_filing(10)],
        "ShareBasedCompensation": [_filing(8)],
        "NetIncomeLoss": [_filing(80)],
    }


def _cash_results(inputs):
    gaap = {
        k: {"units": {"shares" if k.startswith("Weighted") else "USD": v}}
        for k, v in inputs.items()
    }
    return xbrl_fundamentals.extract_annual_fundamentals({"facts": {"us-gaap": gaap}})


def test_incomplete_latest_filing_cannot_inherit_fcf_then_recovers():
    rows = _cash_inputs()
    assert _cash_results(rows)["fcfPerShare"] == 10

    def ytd(value, year=2025):
        return _filing(
            value,
            form="10-Q",
            start=f"{year}-01-01",
            end=f"{year}-03-31",
            filed="2025-05-01",
            accn="q1",
        )

    rows["WeightedAverageNumberOfDilutedSharesOutstanding"].append(ytd(20))
    capex = rows["PaymentsToAcquirePropertyPlantAndEquipment"]
    capex.extend([ytd(4, 2024), ytd(6)])
    partial = _cash_results(rows)
    assert partial["ttmShares"] == 20
    assert partial["fcfPerShare"] is None
    assert partial["sbcAdjustedFcfPerShare"] is None
    assert partial["fcfConversion"] is None
    rows["NetCashProvidedByUsedInOperatingActivities"].extend([ytd(30, 2024), ytd(52)])
    complete = _cash_results(rows)
    assert complete["fcfPerShare"] == 6
    assert complete["sbcAdjustedFcfPerShare"] is None
    assert complete["fcfConversion"] is None
    capex[1]["accn"] = "other"
    assert _cash_results(rows)["fcfPerShare"] is None


@pytest.mark.parametrize("corruption", ["accession", "duplicate", "early", "start"])
def test_fcf_rejects_inconsistent_or_conflicting_cash_facts(corruption):
    rows = _cash_inputs()
    capex = rows["PaymentsToAcquirePropertyPlantAndEquipment"]
    if corruption == "accession":
        capex[0]["accn"] = "other"
    elif corruption == "duplicate":
        capex.append(_filing(70))
    elif corruption == "early":
        for data in rows.values():
            data[0]["filed"] = "2024-12-01"
    else:
        capex[0]["start"] = "2024-01-02"
    report = _cash_results(rows)
    assert report["fcfPerShare"] is None
    assert report["sbcAdjustedFcfPerShare"] is None
    assert report["fcfConversion"] is None


def test_pe_observations_unique_by_day_and_rolling_window_is_inclusive():
    eps = [{"d": "2025-12-01", "v": 1}]
    prices = [{"d": f"2026-01-0{i+5}", "c": (i + 1) * 10} for i in range(4)]
    mult = xbrl_fundamentals.compute_historical_multiples
    bands = xbrl_fundamentals.compute_pit_pe_reference_bands
    control = mult(prices, eps)
    assert control and control["peMedian"] == 25 and control["sampleCount"] == 4
    expected = [{"d": "2026-01-08", "p25": 17.5, "median": 25, "p75": 32.5}]
    assert bands(prices, eps, lookback_days=3, min_samples=4) == expected
    assert bands(prices, eps, lookback_days=2, min_samples=4) == []
    repeated = [dict(prices[-1], d="2026-01-08T16:00:00"), *prices]
    assert mult(repeated, eps * 2) == control
    assert bands(repeated, eps * 2, lookback_days=3, min_samples=4) == expected
    for series, earnings in [
        (prices + [dict(prices[-1], c=100)], eps),
        (prices, eps + [dict(eps[0], v=5)]),
    ]:
        assert mult(series, earnings) is None
        assert bands(series, earnings, min_samples=4) == []


def test_ytd_eps_rejects_ambiguous_prior_window():
    annual = _filing(8)
    prior = _filing(2, form="10-Q", accn="q1", end="2024-03-31", filed="2024-05-01")
    concurrent = dict(prior, end="2024-04-05", val=5)
    current = _filing(
        3, form="10-Q", accn="next", start="2025-01-01", end="2025-03-31", filed="2025-05-05"
    )
    assert _pit([annual, prior, concurrent, current]) == _pit([annual])


def test_legacy_ytd_does_not_include_a_later_comparative():
    rows = _cash_inputs()
    for series in rows.values():
        series[0].pop("accn")
        for year, filed in [(2024, "2025-07-01"), (2025, "2025-05-01")]:
            series.append(
                dict(
                    series[0], form="10-Q", start=f"{year}-01-01", end=f"{year}-03-31", filed=filed
                )
            )
    assert _cash_results(rows)["fcfPerShare"] is None


def test_missing_current_shares_withholds_per_share_results_only():
    rows = _cash_inputs()
    rows["WeightedAverageNumberOfDilutedSharesOutstanding"][0]["val"] = 0
    report = _cash_results(rows)
    assert report["ttmShares"] is None
    assert report["fcfPerShare"] is None
    assert report["fcfConversion"] == 1.25


def _dilution_at(points):
    rows = [
        _filing(
            shares,
            accn=f"fy{year}",
            start=f"{year}-01-01",
            end=f"{year}-12-31",
            filed=f"{year+1}-02-01",
        )
        for year, shares in points
    ]
    return _cash_results({"WeightedAverageNumberOfDilutedSharesOutstanding": rows})[
        "netShareChange3y"
    ]


def test_sparse_dilution_cannot_choose_an_ambiguous_unit_scale():
    annual = [(2020, 100), (2021, 101500), (2022, 103022), (2023, 104568)]
    assert _dilution_at(annual) == 0.015
    assert _dilution_at([(2019, 100000), annual[0], annual[-1]]) is None
    assert _dilution_at([(2020, 100000), (2023, 104.568)]) is None
    assert _dilution_at([(2020, 100), (2023, 104568000)]) is None


def test_latest_share_conflict_cannot_roll_back_dilution_to_prior_year():
    earlier = [(2020, 100), (2021, 110), (2022, 121)]
    unchanged, shrinking = (2023, 100), (2023, 95)
    assert _dilution_at([*earlier, unchanged, unchanged]) == 0.0
    assert _dilution_at([*earlier, shrinking]) == -0.017
    assert _dilution_at([*earlier, unchanged, shrinking]) is None
    assert _dilution_at([*earlier, shrinking, unchanged]) is None
