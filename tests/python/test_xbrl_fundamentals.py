"""Tests for SEC XBRL fundamentals extraction (scripts.analysis.xbrl_fundamentals)."""

from __future__ import annotations

import json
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
    pit = xbrl_fundamentals.extract_pit_ttm_eps(facts)
    assert pit == [
        {"d": "2024-02-20", "v": 1.0, "end": "2023-12-31", "form": "10-K"},
        {"d": "2025-02-20", "v": 1.6, "end": "2024-12-31", "form": "10-K"},
        {"d": "2025-05-01", "v": 1.8, "end": "2025-03-31", "form": "10-Q"},
    ]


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
