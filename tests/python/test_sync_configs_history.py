"""Tests for compact per-ticker history generation and orphan cleanup in sync_configs.py."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest

from scripts.analysis import sync_configs


class _FakeTicker:
    def __init__(self, history_df=None, error: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self._history_df = history_df
        self._error = error
        self.info = {
            "regularMarketPrice": 100.0,
            "fiftyTwoWeekHigh": 110.0,
            "fiftyTwoWeekLow": 90.0,
        }

    @property
    def fast_info(self) -> None:
        raise AssertionError("deprecated fast_info must not be accessed")

    def history(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._history_df


def test_build_ticker_history_schema_and_auto_adjust_false(tmp_path, monkeypatch):
    eps_file = tmp_path / "fetched_eps_cache.json"
    eps_file.write_text(
        json.dumps(
            {
                "PDD": {
                    "points": {
                        "2026-06-30": 9.8151,
                        "2020-03-11": -0.58,
                        "2024-03-31": 0.0,
                        "2025-12-31": float("nan") if False else None,
                        "2025-09-30": 8.25,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(sync_configs, "EPS_CACHE_FILE", eps_file)
    monkeypatch.setattr(sync_configs, "HISTORICAL_PRICES_FILE", tmp_path / "missing.json")

    df = pd.DataFrame(
        {"Close": [80.12345, float("nan"), -5.0, 85.5]},
        index=pd.to_datetime(["2026-11-16", "2026-11-09", "2026-11-02", "2026-11-23"]),
    )
    fake_ticker = _FakeTicker(history_df=df)

    payload = sync_configs.build_ticker_history("pdd", ticker=fake_ticker)

    assert fake_ticker.calls == [{"period": "2y", "interval": "1wk", "auto_adjust": False}]
    assert payload["symbol"] == "PDD"
    assert isinstance(payload["asOf"], str) and payload["asOf"]
    assert payload["priceBasis"] == "rawClose"
    assert payload["priceBasisVerified"] is True
    assert payload["epsPointInTimeCertified"] is False
    assert payload["prices"] == [
        {"d": "2026-11-16", "c": 80.1235},
        {"d": "2026-11-23", "c": 85.5},
    ]
    assert payload["eps"] == [
        {"d": "2020-03-11", "v": -0.58},
        {"d": "2024-03-31", "v": 0.0},
        {"d": "2025-09-30", "v": 8.25},
        {"d": "2026-06-30", "v": 9.8151},
    ]


def test_fetch_market_metadata_uses_explicit_auto_adjust_true(monkeypatch):
    df = pd.DataFrame(
        {"Close": [100.0, 102.0, 101.0, 104.0]},
        index=pd.to_datetime(["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"]),
    )
    fake_ticker = _FakeTicker(history_df=df)
    monkeypatch.setattr(sync_configs, "yf", SimpleNamespace(Ticker=lambda _sym: fake_ticker))

    metadata = sync_configs.fetch_market_metadata("GOOG")

    assert fake_ticker.calls == [{"period": "1y", "interval": "1d", "auto_adjust": True}]
    assert metadata["price"] == 100.0
    assert metadata["fiftyTwoWeekHigh"] == 110.0
    assert metadata["fiftyTwoWeekLow"] == 90.0
    assert metadata["volatility"] > 0


def test_build_ticker_history_legacy_fallback_disclosure(tmp_path, monkeypatch):
    legacy_file = tmp_path / "historical_prices.json"
    legacy_file.write_text(
        json.dumps(
            {
                "VT": {
                    "2023-01-03": 85.0,  # older than 2y from latest
                    "2025-11-10": 140.1,
                    "2025-11-14": 141.2,  # same ISO week -> keep latest
                    "2026-11-20": 144.96,
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(sync_configs, "HISTORICAL_PRICES_FILE", legacy_file)
    monkeypatch.setattr(sync_configs, "EPS_CACHE_FILE", tmp_path / "missing_eps.json")

    failing_ticker = _FakeTicker(error=RuntimeError("offline"))
    payload = sync_configs.build_ticker_history("VT", ticker=failing_ticker)

    assert payload["priceBasis"] == "legacyClose"
    assert payload["priceBasisVerified"] is False
    assert payload["epsPointInTimeCertified"] is False
    assert payload["eps"] == []
    assert payload["prices"] == [
        {"d": "2025-11-14", "c": 141.2},
        {"d": "2026-11-20", "c": 144.96},
    ]


def test_orphan_cleanup_preserves_history_and_metadata(tmp_path, monkeypatch, offline_treasury):
    data_dir = tmp_path / "data"
    analysis_dir = data_dir / "analysis"
    analysis_dir.mkdir(parents=True)
    (data_dir / "fund_data.json").write_text(
        json.dumps({"VT": 145.0, "AEHR": 40.9}), encoding="utf-8"
    )
    (data_dir / "holdings_details.json").write_text(
        json.dumps({"VT": {"shares": "100.0"}}), encoding="utf-8"
    )
    (analysis_dir / "watchlist.json").write_text(
        json.dumps({"tickers": ["AEHR"]}), encoding="utf-8"
    )
    (analysis_dir / "event_flags.json").write_text(json.dumps({"flags": []}), encoding="utf-8")
    (analysis_dir / "ORPHAN.json").write_text("{}", encoding="utf-8")
    (analysis_dir / "ORPHAN.history.json").write_text("{}", encoding="utf-8")
    vt_history_sentinel = {"symbol": "VT", "sentinel": "keep-in-scoped"}
    (analysis_dir / "VT.history.json").write_text(json.dumps(vt_history_sentinel), encoding="utf-8")

    monkeypatch.setattr(sync_configs, "FUND_FILE", data_dir / "fund_data.json")
    monkeypatch.setattr(sync_configs, "HOLDINGS_FILE", data_dir / "holdings_details.json")
    monkeypatch.setattr(sync_configs, "ANALYSIS_DIR", analysis_dir)
    monkeypatch.setattr(sync_configs, "INDEX_FILE", analysis_dir / "index.json")
    monkeypatch.setattr(sync_configs, "WATCHLIST_FILE", analysis_dir / "watchlist.json")
    monkeypatch.setattr(sync_configs, "HISTORICAL_PRICES_FILE", tmp_path / "missing.json")
    monkeypatch.setattr(sync_configs, "EPS_CACHE_FILE", tmp_path / "missing_eps.json")
    monkeypatch.setattr(sync_configs, "fetch_market_metadata", lambda _sym: {})
    monkeypatch.setattr(
        sync_configs,
        "yf",
        SimpleNamespace(
            Ticker=lambda _sym: _FakeTicker(
                pd.DataFrame({"Close": [41.0]}, index=pd.to_datetime(["2026-11-20"]))
            )
        ),
    )

    monkeypatch.setattr(sync_configs, "fetch_xbrl_fundamentals", lambda _sym: None)
    monkeypatch.setattr(sync_configs, "fetch_insider_activity", lambda _sym: None)
    monkeypatch.setattr(sync_configs, "_extract_git_valuation_history", lambda _sym: {})

    # Scoped run for AEHR keeps VT.history.json untouched and preserves event_flags.json
    monkeypatch.setattr(sys, "argv", ["sync_configs", "--ticker", "AEHR"])
    sync_configs.main()

    assert not (analysis_dir / "ORPHAN.json").exists()
    assert not (analysis_dir / "ORPHAN.history.json").exists()
    assert (analysis_dir / "event_flags.json").exists()
    assert json.loads((analysis_dir / "VT.history.json").read_text(encoding="utf-8")) == (
        vt_history_sentinel
    )
    aehr_hist = json.loads((analysis_dir / "AEHR.history.json").read_text(encoding="utf-8"))
    assert aehr_hist["symbol"] == "AEHR"
    assert aehr_hist["priceBasis"] == "rawClose"

    # Full run writes VT.history.json and AEHR.history.json and updates index historyPath
    monkeypatch.setattr(sys, "argv", ["sync_configs"])
    sync_configs.main()

    vt_hist = json.loads((analysis_dir / "VT.history.json").read_text(encoding="utf-8"))
    assert vt_hist["priceBasis"] == "rawClose"
    assert vt_hist["prices"] == [{"d": "2026-11-20", "c": 41.0}]
    index = json.loads((analysis_dir / "index.json").read_text(encoding="utf-8"))
    assert index["tickers"] == [
        {
            "symbol": "AEHR",
            "name": "AEHR",
            "path": "../data/analysis/AEHR.json",
            "historyPath": "../data/analysis/AEHR.history.json",
        },
        {
            "symbol": "VT",
            "name": "VT",
            "path": "../data/analysis/VT.json",
            "historyPath": "../data/analysis/VT.history.json",
        },
    ]


def test_compute_iso_cagr_bands_current_legacy_and_gate1() -> None:
    current: dict[str, Any] = {
        "symbol": "GOOG",
        "model": {
            "preferences": {
                "horizon": 10,
                "targetCagr": 0.12,
                "benchmark": {"type": "annualReturn", "value": 0.065},
                "riskFreeRate": 0.04,
                "overrides": {"eps": 10.68},
            }
        },
        "market": {"price": 264.8, "eps": 19.15, "dividendYield": 0.33},
        "scenarios": [
            {"id": "bull", "prob": 0.2, "growth": {"epsCagr": 0.14}, "valuation": {"exitPe": 25.0}},
            {"id": "base", "prob": 0.6, "growth": {"epsCagr": 0.08}, "valuation": {"exitPe": 20.0}},
            {"id": "bear", "prob": 0.2, "growth": {"epsCagr": 0.02}, "valuation": {"exitPe": 15.0}},
        ],
    }
    bands = sync_configs.compute_iso_cagr_bands_from_config(current)
    assert bands is not None
    assert bands["eps"] == 10.68
    assert bands["strongBuy"] < bands["buy"] < bands["fair"] < bands["sell"]
    assert 170.0 < bands["buy"] < 172.0

    legacy = {
        "symbol": "GOOG",
        "manual": {"horizon": 5, "benchmark": 0.065, "targetCagr": 0.11},
        "market": {"price": 278.5, "eps": 10.13, "dividendYield": 0.3},
        "scenarios": [
            {"name": "Bull", "prob": 0.35, "epsCagr": 0.18, "exitPe": 30},
            {"name": "Base", "prob": 0.45, "epsCagr": 0.12, "exitPe": 25},
            {"name": "Bear", "prob": 0.2, "epsCagr": 0.04, "exitPe": 18},
        ],
    }
    legacy_bands = sync_configs.compute_iso_cagr_bands_from_config(legacy)
    assert legacy_bands is not None
    assert legacy_bands["eps"] == 10.13
    assert legacy_bands["buy"] > 200.0

    broken_belief = {**current, "belief_state": {"thesis_intact_probability": 0.10}}
    assert sync_configs.compute_iso_cagr_bands_from_config(broken_belief) is None

    broken_journal = {
        **current,
        "decision_journal": [{"date": "2026-12-01", "action": "EXIT"}],
    }
    assert sync_configs.compute_iso_cagr_bands_from_config(broken_journal) is None

    retired = {
        **current,
        "scenarios": [
            {**current["scenarios"][0], "name": "RETIRED - Bull", "prob": 1.0},
        ],
    }
    assert sync_configs.compute_iso_cagr_bands_from_config(retired) is None

    # Archived commit with 0.95 prob sum: strict live mode returns None, git backfill mode recovers bands
    near_unity = {
        **current,
        "scenarios": [
            {**current["scenarios"][0], "prob": 0.25},
            {**current["scenarios"][1], "prob": 0.50},
            {**current["scenarios"][2], "prob": 0.20},
        ],
    }
    assert sync_configs.compute_iso_cagr_bands_from_config(near_unity) is None
    rescaled = sync_configs.compute_iso_cagr_bands_from_config(
        near_unity, normalize_legacy_probs=True
    )
    assert rescaled is not None
    assert rescaled["buy"] > 150.0


def test_valuation_history_compaction_and_shallow_clone_preservation() -> None:
    by_date = {
        "2025-11-14": {
            "d": "2025-11-14",
            "strongBuy": 150.0,
            "buy": 200.0,
            "fair": 260.0,
            "sell": 300.0,
        },
        "2025-11-15": {
            "d": "2025-11-15",
            "strongBuy": 150.1,
            "buy": 200.2,
            "fair": 260.1,
            "sell": 300.1,
        },
        "2026-05-01": {
            "d": "2026-05-01",
            "strongBuy": 180.0,
            "buy": 240.0,
            "fair": 310.0,
            "sell": 360.0,
        },
        "2026-05-02": {
            "d": "2026-05-02",
            "strongBuy": 180.1,
            "buy": 240.2,
            "fair": 310.1,
            "sell": 360.2,
        },
        "2026-12-14": {
            "d": "2026-12-14",
            "strongBuy": 110.45,
            "buy": 170.94,
            "fair": 282.83,
            "sell": 358.67,
        },
    }
    compacted = sync_configs._compact_valuation_history(by_date)
    assert [row["d"] for row in compacted] == ["2025-11-14", "2026-05-01", "2026-12-14"]

    existing_history = {
        "epsPointInTimeCertified": True,
        "eps": [{"d": "2025-10-30", "v": 10.11}, {"d": "2026-10-29", "v": 19.21}],
        "valuationHistory": [
            {
                "d": "2025-11-14",
                "strongBuy": 150.0,
                "buy": 200.0,
                "fair": 260.0,
                "sell": 300.0,
                "eps": 10.13,
            }
        ],
    }
    merged = sync_configs.build_valuation_history(
        "GOOG",
        {
            "meta": {"asOf": "2026-12-14T00:00:00Z"},
            "model": {
                "preferences": {
                    "horizon": 10,
                    "targetCagr": 0.12,
                    "benchmark": 0.065,
                    "overrides": {"eps": 10.68},
                }
            },
            "market": {"price": 264.8, "eps": 19.15, "dividendYield": 0.33},
            "scenarios": [
                {
                    "id": "bull",
                    "prob": 0.2,
                    "growth": {"epsCagr": 0.14},
                    "valuation": {"exitPe": 25.0},
                },
                {
                    "id": "base",
                    "prob": 0.6,
                    "growth": {"epsCagr": 0.08},
                    "valuation": {"exitPe": 20.0},
                },
                {
                    "id": "bear",
                    "prob": 0.2,
                    "growth": {"epsCagr": 0.02},
                    "valuation": {"exitPe": 15.0},
                },
            ],
        },
        existing_history=existing_history,
        include_git=False,
    )
    assert [row["d"] for row in merged] == ["2025-11-14", "2026-12-14"]

    rebuilt = sync_configs.build_ticker_history(
        "GOOG",
        ticker=_FakeTicker(pd.DataFrame({"Close": [264.8]}, index=pd.to_datetime(["2026-12-07"]))),
        xbrl_eps=None,
        existing_history=existing_history,
        valuation_history=merged,
    )
    assert rebuilt["epsPointInTimeCertified"] is True
    assert rebuilt["eps"] == existing_history["eps"]
    assert rebuilt["valuationHistory"] == merged


def test_build_ticker_history_pe_reference_bands(tmp_path, monkeypatch) -> None:
    # Build 30 weeks of historical_prices.json prior to 2y recent prices
    start = pd.Timestamp("2024-01-01")
    hist_dates = [(start + pd.Timedelta(days=7 * i)).strftime("%Y-%m-%d") for i in range(30)]
    legacy_prices = {d: 100.0 + i * 2.0 for i, d in enumerate(hist_dates)}
    legacy_file = tmp_path / "historical_prices.json"
    legacy_file.write_text(json.dumps({"GOOG": legacy_prices}), encoding="utf-8")
    monkeypatch.setattr(sync_configs, "HISTORICAL_PRICES_FILE", legacy_file)
    monkeypatch.setattr(sync_configs, "EPS_CACHE_FILE", tmp_path / "missing_eps.json")

    recent_df = pd.DataFrame(
        {"Close": [160.0, 170.0]},
        index=pd.to_datetime(["2024-08-05", "2024-08-12"]),
    )
    fresh_eps = [
        {"d": "2024-01-01", "v": 5.0},
        {"d": "2024-07-01", "v": 6.0},
    ]

    # With fresh XBRL EPS, peReferenceHistory is computed from extended history
    payload = sync_configs.build_ticker_history(
        "GOOG",
        ticker=_FakeTicker(recent_df),
        xbrl_eps=fresh_eps,
    )
    assert len(payload["peReferenceHistory"]) == 2
    assert [pt["d"] for pt in payload["peReferenceHistory"]] == ["2024-08-05", "2024-08-12"]
    assert (
        payload["peReferenceHistory"][0]["p25"]
        <= payload["peReferenceHistory"][0]["median"]
        <= payload["peReferenceHistory"][0]["p75"]
    )

    # Offline (xbrl_eps=None) preserves existing peReferenceHistory instead of recomputing
    preserved = sync_configs.build_ticker_history(
        "GOOG",
        ticker=_FakeTicker(recent_df),
        xbrl_eps=None,
        existing_history={
            "epsPointInTimeCertified": True,
            "eps": fresh_eps,
            "peReferenceHistory": payload["peReferenceHistory"],
        },
    )
    assert preserved["peReferenceHistory"] == payload["peReferenceHistory"]

    # Without fresh XBRL EPS or existing peReferenceHistory, defaults to []
    empty = sync_configs.build_ticker_history(
        "GOOG",
        ticker=_FakeTicker(recent_df),
        xbrl_eps=None,
    )
    assert empty["peReferenceHistory"] == []


def test_build_valuation_history_applies_valuation_restatements() -> None:
    existing_history = {
        "valuationHistory": [
            {
                "d": "2026-10-16",
                "strongBuy": 110.25,
                "buy": 137.16,
                "fair": 176.43,
                "sell": 198.68,
                "eps": 8.89,
            },
            {
                "d": "2026-11-19",
                "strongBuy": 55.23,
                "buy": 68.71,
                "fair": 88.38,
                "sell": 99.53,
                "eps": 8.89,
            },
            {
                "d": "2026-12-11",
                "strongBuy": 56.35,
                "buy": 70.10,
                "fair": 90.17,
                "sell": 101.55,
                "eps": 9.07,
            },
        ]
    }
    config = {
        "meta": {"asOf": "2026-12-14T10:00:00Z"},
        "model": {
            "preferences": {
                "horizon": 5,
                "targetCagr": 0.12,
                "benchmark": {"type": "annualReturn", "value": 0.065},
                "riskFreeRate": 0.04,
                "overrides": {},
            }
        },
        "market": {"price": 91.52, "eps": 9.07, "dividendYield": 0.0},
        "scenarios": [
            {"id": "bull", "prob": 0.2, "growth": {"epsCagr": 0.14}, "valuation": {"exitPe": 15.0}},
            {
                "id": "base",
                "prob": 0.55,
                "growth": {"epsCagr": 0.08},
                "valuation": {"exitPe": 12.0},
            },
            {"id": "bear", "prob": 0.25, "growth": {"epsCagr": 0.0}, "valuation": {"exitPe": 8.5}},
        ],
        "valuation_restatements": [
            {
                "from": "2026-11-19",
                "to": "2026-12-13",
                "reason": "Fix Nov 19 scenario calibration",
            }
        ],
    }
    history = sync_configs.build_valuation_history(
        "PDD", config, existing_history=existing_history, include_git=False, restated=True
    )
    by_day = {row["d"]: row for row in history}
    # Untouched prior to restatement window
    assert by_day["2026-10-16"]["buy"] == 137.16
    # Restated inside window, scaled by historical EPS (8.89 / 9.07)
    assert by_day["2026-11-19"]["buy"] == pytest.approx(90.5734 * (8.89 / 9.07), abs=0.05)
    assert by_day["2026-12-11"]["buy"] == pytest.approx(90.5734, abs=0.05)
    assert by_day["2026-12-14"]["buy"] == pytest.approx(90.5734, abs=0.05)


def test_operating_hurdles_keep_frozen_history_and_use_total_wealth() -> None:
    cfg: dict[str, Any] = {
        "meta": {"asOf": "2026-01-02"},
        "market": {"price": 100, "eps": 4, "dividendYield": 2},
        "model": {
            "preferences": {
                "horizon": 2,
                "targetCagr": 0.12,
                "benchmark": 0.065,
                "overrides": {"epsBasis": "taxedOperating"},
            }
        },
        "scenarios": [
            {"prob": 0.75, "growth": {"epsCagr": 0}, "valuation": {"exitPe": 10}},
            {"prob": 0.25, "growth": {"epsCagr": 0}, "valuation": {"exitPe": 160}},
        ],
    }
    old = {"d": "2026-01-01", "strongBuy": 11, "buy": 12, "fair": 13, "sell": 14}
    history = {"valuationHistoryFrozen": True, "valuationHistory": [dict(old)]}
    prior, current = sync_configs.build_valuation_history("TEST", cfg, existing_history=history)
    assert prior == old
    # 40^(3/4) * 640^(1/4) = 80 before reinvestment.
    assert current["buy"] == pytest.approx(80 * (1.02 / 1.065) ** 2, abs=5e-5)
    assert current["strongBuy"] == pytest.approx(80 * (1.02 / 1.12) ** 2, abs=5e-5)
    cfg["scenarios"][1]["valuation"]["exitPe"] = 10
    bands = sync_configs.compute_iso_cagr_bands_from_config(cfg)
    assert bands is not None
    assert bands["buy"] == pytest.approx(40 * (1.02 / 1.12) ** 2, abs=5e-5)
    assert bands["strongBuy"] == pytest.approx(40 * (1.02 / 1.17) ** 2, abs=5e-5)
