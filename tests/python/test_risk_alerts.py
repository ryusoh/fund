"""Tests for Portfolio Risk-Redline & Pipeline Alert Evaluator (scripts.analysis.risk_alerts)."""

from __future__ import annotations

import calendar
import datetime
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import risk_alerts


def _base_policy() -> dict[str, Any]:
    return risk_alerts.load_risk_policy(Path("/nonexistent/risk_policy.json"))


def test_evaluate_ticker_alerts_rules_and_silence() -> None:
    reports = [
        {
            "symbol": "AEHR",
            "currentWeight": 0.0,
            "maxWeight": 0.1,
            "deadband": 0.01,
            "gate1Broken": True,
            "gate1Reasons": ["eps <= 0"],
            "valuation": None,
            "hygieneFlags": [],
        },
        {
            "symbol": "CBRS",
            "currentWeight": 0.05,
            "maxWeight": 0.1,
            "deadband": 0.01,
            "gate1Broken": True,
            "gate1Reasons": ["thesis_intact_probability < 0.15"],
            "valuation": None,
            "hygieneFlags": [],
        },
        {
            "symbol": "NVDA",
            "currentWeight": 0.15,
            "maxWeight": 0.1,
            "deadband": 0.01,
            "gate1Broken": False,
            "gate1Reasons": [],
            "valuation": {"zone": "OVERVALUED", "expectedCagr": 0.02, "geometricCagr": 0.01},
            "hygieneFlags": [{"code": "CAP_BREACH"}, {"code": "JOURNAL_ACTION_CONFLICT"}],
        },
        {
            "symbol": "PDD",
            "currentWeight": 0.0,
            "maxWeight": 0.2,
            "deadband": 0.02,
            "gate1Broken": False,
            "gate1Reasons": [],
            "valuation": {"zone": "DEEP_VALUE", "expectedCagr": 0.22, "geometricCagr": 0.18},
            "hygieneFlags": [
                {"code": "FWD_EPS_DIVERGENCE"},
                {"code": "DRIVER_SCENARIO_DRIFT"},
                {"code": "BELIEF_STALE"},
            ],
        },
        {
            "symbol": "ANET",
            "currentWeight": 0.34,
            "maxWeight": 0.3,
            "deadband": 0.03,
            "gate1Broken": False,
            "gate1Reasons": [],
            "valuation": {"zone": "FAIR", "expectedCagr": 0.09, "geometricCagr": 0.07},
            "hygieneFlags": [{"code": "CAP_BREACH"}],
        },
    ]

    alerts = risk_alerts.evaluate_ticker_alerts(reports)
    by_id = {a["id"]: a for a in alerts}

    assert "GATE1:AEHR" not in by_id  # unheld broken thesis is not a held-position loss alert
    assert by_id["GATE1:CBRS"]["severity"] == "CRITICAL"
    assert by_id["ZONE:NVDA:OVERVALUED"]["severity"] == "CRITICAL"
    assert by_id["CAP_BREACH:NVDA"]["severity"] == "CRITICAL"  # RICH/OVERVALUED -> CRITICAL
    assert by_id["ZONE:PDD:DEEP_VALUE"]["severity"] == "OPPORTUNITY"
    assert by_id["CAP_BREACH:ANET"]["severity"] == "WARN"  # BUY/FAIR -> WARN
    assert len(alerts) == 5  # noisy hygiene flags suppressed


def test_evaluate_sector_and_cluster_alerts() -> None:
    policy = _base_policy()
    reports = [
        {"symbol": "ANET", "currentWeight": 0.45},
        {"symbol": "GOOG", "currentWeight": 0.32},
        {"symbol": "VT", "currentWeight": 0.23},
    ]
    sector_allocations = {"VT": {"Technology": 80.0, "Financials": 20.0}}
    ticker_metadata = {
        "ANET": {"sector": "Technology"},
        "GOOG": {"sector": "Communication Services"},
    }

    alerts = risk_alerts.evaluate_sector_and_cluster_alerts(
        reports, policy, sector_allocations, ticker_metadata
    )
    by_id = {a["id"]: a for a in alerts}

    # Tech = 0.45 + 0.23 * 0.80 = 0.634 (>= 0.60 WARN, < 0.75)
    assert by_id["SECTOR_CAP:Technology"]["severity"] == "WARN"
    # ai_capex = 0.45 + 0.32 = 0.77 (>= 0.75 CRITICAL)
    assert by_id["CLUSTER_CAP:ai_capex"]["severity"] == "CRITICAL"


def test_evaluate_liquidity_alerts_and_privacy_invariant() -> None:
    policy = _base_policy()
    reports = [
        {"symbol": "THIN", "currentWeight": 0.10, "price": 10.0},
        {"symbol": "MICRO", "currentWeight": 0.05, "price": 5.0},
        {"symbol": "LIQ", "currentWeight": 0.50, "price": 100.0},
    ]
    # THIN: 400k shares * $10 = $4M pos; ADV = 100k * $10 = $1M -> 40d @ 10% ADV (CRITICAL)
    # MICRO: 100k shares * $5 = $500k pos; ADV = 600k * $5 = $3M (< $5M WARN) -> 1.67d
    # LIQ: 1k shares * $100 = $100k pos; ADV = 10M * $100 = $1B -> fine
    configs = {
        "THIN": {"market": {"averageVolume": 100_000}},
        "MICRO": {"market": {"averageVolume": 600_000}},
        "LIQ": {"market": {"averageVolume": 10_000_000}},
    }
    holdings = {
        "THIN": {"shares": "400000"},
        "MICRO": {"shares": "100000"},
        "LIQ": {"shares": "1000"},
    }

    alerts = risk_alerts.evaluate_liquidity_alerts(reports, configs, holdings, policy)
    by_id = {a["id"]: a for a in alerts}
    assert by_id["LIQUIDITY:THIN"]["severity"] == "CRITICAL"
    assert by_id["LIQUIDITY:MICRO"]["severity"] == "WARN"
    assert "LIQUIDITY:LIQ" not in by_id

    # Privacy check: no share counts or dollar balances in details/titles
    for alert in alerts:
        text = f"{alert['title']} {alert['detail']}"
        assert "400000" not in text
        assert "4,000,000" not in text
        assert "$" not in text


def test_evaluate_event_and_edgar_alerts_consecutive_and_systemic() -> None:
    policy = _base_policy()
    today = datetime.date(2026, 12, 8)

    # Run 1: single ticker error (1 of 4) -> not yet consecutive warn (2 runs)
    flags_day1 = {
        "flags": [
            {"ticker": "ANET", "kind": "filing", "form": "8-K", "date": "2026-12-07", "url": "u"},
            {"ticker": "GOOG", "kind": "review-date", "date": "2026-12-08"},
            {"ticker": "PDD", "kind": "review-date", "date": "2026-12-20"},  # future -> skip
        ],
        "errors": [{"ticker": "AEHR", "error": "timeout"}],
        "edgarCheckedCount": 4,
    }
    alerts1, next_err1 = risk_alerts.evaluate_event_and_edgar_alerts(flags_day1, {}, policy, today)
    ids1 = {a["id"] for a in alerts1}
    assert ids1 == {"FILING:ANET:2026-12-07:8-K", "REVIEW_DUE:GOOG"}
    assert next_err1 == {"AEHR": 1}

    # Run 2: same ticker fails again -> consecutive=2 -> WARN
    alerts2, next_err2 = risk_alerts.evaluate_event_and_edgar_alerts(
        {"flags": [], "errors": [{"ticker": "AEHR", "error": "503"}], "edgarCheckedCount": 4},
        next_err1,
        policy,
        today,
    )
    assert [a["id"] for a in alerts2] == ["EDGAR_OUTAGE:AEHR"]
    assert alerts2[0]["severity"] == "WARN"
    assert next_err2 == {"AEHR": 2}

    # Systemic outage (>= 50% of 4 tickers) -> CRITICAL
    alerts3, _ = risk_alerts.evaluate_event_and_edgar_alerts(
        {
            "flags": [],
            "errors": [{"ticker": "AEHR", "error": "503"}, {"ticker": "ANET", "error": "503"}],
            "edgarCheckedCount": 4,
        },
        next_err2,
        policy,
        today,
    )
    assert [a["id"] for a in alerts3] == ["EDGAR_OUTAGE:SYSTEMIC"]
    assert alerts3[0]["severity"] == "CRITICAL"

    # Skipped preserves previous error counts
    alerts4, next_err4 = risk_alerts.evaluate_event_and_edgar_alerts(
        {"flags": [], "errors": [], "edgarSkippedReason": "SEC_USER_AGENT unset"},
        next_err2,
        policy,
        today,
    )
    assert [a["id"] for a in alerts4] == ["EDGAR_SKIPPED"]
    assert next_err4 == next_err2


def test_diff_alerts_and_markdown_renderers() -> None:
    prev = [
        {"id": "CAP_BREACH:ANET", "severity": "WARN", "title": "ANET cap", "detail": "d1"},
        {"id": "FILING:GOOG:2026-12-01:8-K", "severity": "WARN", "title": "GOOG", "detail": "d2"},
    ]
    curr = [
        {"id": "CAP_BREACH:ANET", "severity": "CRITICAL", "title": "ANET cap", "detail": "d1"},
        {"id": "ZONE:PDD:DEEP_VALUE", "severity": "OPPORTUNITY", "title": "PDD", "detail": "d3"},
    ]
    diff = risk_alerts.diff_alerts(prev, curr)
    assert [a["id"] for a in diff["new"]] == ["ZONE:PDD:DEEP_VALUE"]
    assert [a["id"] for a in diff["escalated"]] == ["CAP_BREACH:ANET"]
    assert [a["id"] for a in diff["resolved"]] == ["FILING:GOOG:2026-12-01:8-K"]
    assert risk_alerts.alerts_body_changed(prev, curr) is True

    comment = risk_alerts.render_transition_comment(diff, "2026-12-08")
    assert "New alerts:" in comment
    assert "Escalated alerts:" in comment
    assert "Resolved since last check:" in comment

    # Unchanged alerts produce empty transition comment
    no_change = risk_alerts.diff_alerts(curr, curr)
    assert risk_alerts.render_transition_comment(no_change, "2026-12-08") == ""
    assert risk_alerts.alerts_body_changed(curr, curr) is False

    # Weekly digest only includes CRITICAL and PRED_OVERDUE
    digest = risk_alerts.render_weekly_digest(
        [*curr, {"id": "PRED_OVERDUE:p1", "severity": "WARN", "title": "p1", "detail": "due"}],
        "2026-12-08",
    )
    assert "CAP_BREACH:ANET" in digest
    assert "PRED_OVERDUE:p1" in digest
    assert "ZONE:PDD:DEEP_VALUE" not in digest

    # Empty alerts render all-clear body
    assert "All clear" in risk_alerts.render_issue_body([], "2026-12-08")


def test_cli_write_and_github_out_roundtrip(tmp_path: Path) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    gh_out = tmp_path / "gh_out"

    (root_data / "fund_data.json").write_text(json.dumps({"ANET": 100.0}), encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": "10", "average_price": "50"}}), encoding="utf-8"
    )
    (root_data / "fund_sector_allocations.json").write_text("{}", encoding="utf-8")
    (root_data / "ticker_metadata.json").write_text(
        json.dumps({"ANET": {"sector": "Technology"}}), encoding="utf-8"
    )
    (analysis_dir / "risk_policy.json").write_text(json.dumps(_base_policy()), encoding="utf-8")
    (analysis_dir / "event_flags.json").write_text(
        json.dumps({"generatedAt": "2026-12-08T00:00:00Z", "flags": [], "errors": []}),
        encoding="utf-8",
    )
    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "name": "Arista",
                "model": {
                    "preferences": {
                        "horizon": 5,
                        "benchmark": {"value": 0.065},
                        "kellyScale": 0.5,
                        "targetCagr": 0.12,
                    }
                },
                "market": {"price": 100.0, "eps": 2.0, "averageVolume": 1_000_000},
                "risk": {"volatility": 0.4},
                "position": {"constraints": {"maxWeight": 0.3}},
                "scenarios": [
                    {
                        "id": "base",
                        "prob": 1.0,
                        "growth": {"epsCagr": 0.15},
                        "valuation": {"exitPe": 25.0},
                    }
                ],
                "predictions": [
                    {
                        "id": "anet-past",
                        "claim": "Revenue exceeds target",
                        "target_date": "2026-12-01",
                        "probability": 0.7,
                        "resolved": False,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    code = risk_alerts.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--as-of",
            "2026-12-08",
            "--write",
            "--github-out",
            str(gh_out),
        ]
    )
    assert code == 0
    saved = json.loads((analysis_dir / "alerts.json").read_text(encoding="utf-8"))
    state = json.loads((gh_out / "state.json").read_text(encoding="utf-8"))
    assert len(saved["valuationDigest"]) == 64
    assert state["activeCount"] == len(saved["alerts"])
    assert state["shouldComment"] is True
    assert state["hasDigest"] is True  # PRED_OVERDUE:anet-past
    assert "CAP_BREACH:ANET" in (gh_out / "issue_body.md").read_text(encoding="utf-8")
    assert "PRED_OVERDUE:anet-past" in (gh_out / "digest_comment.md").read_text(encoding="utf-8")

    # Replay a publication where one review cleared and no new alert arrived.
    saved["alerts"].append(dict(id="FILING:ANET:2026-12-07:8-K", severity="WARN"))
    (analysis_dir / "alerts.json").write_text(json.dumps(saved))
    args = [
        "--data-dir",
        str(analysis_dir),
        "--root-data-dir",
        str(root_data),
        "--as-of",
        "2026-12-08",
        "--write",
        "--github-out",
        str(gh_out),
    ]
    assert risk_alerts.main(args) == 0
    state = json.loads((gh_out / "state.json").read_text())
    assert state["shouldComment"] and state["resolvedCount"] == 1
    assert state["transitionAlerts"] == []
    assert "FILING:ANET:2026-12-07:8-K" in (gh_out / "transition_comment.md").read_text()
    assert risk_alerts.main(args) == 0
    assert not json.loads((gh_out / "state.json").read_text())["shouldComment"]


def _build_weekday_prices(returns: list[float], start_price: float = 100.0) -> dict[str, float]:
    out: dict[str, float] = {}
    cur = datetime.date(2026, 9, 1)
    price = start_price
    idx = 0
    while idx <= len(returns):
        if cur.weekday() < 5:
            out[cur.isoformat()] = round(price, 6)
            if idx < len(returns):
                price *= 1.0 + returns[idx]
            idx += 1
        cur += datetime.timedelta(days=1)
    return out


def test_evaluate_correlation_alerts_pairs_etf_exclusion_and_portfolio_avg() -> None:
    policy = _base_policy()
    reports = [
        {"symbol": "AAA", "currentWeight": 0.40},
        {"symbol": "BBB", "currentWeight": 0.35},
        {"symbol": "VT", "currentWeight": 0.25},
    ]
    base_rets = [0.012 if i % 2 == 0 else -0.009 for i in range(60)]
    near_dup = [r + (0.0005 if i % 3 == 0 else -0.0005) for i, r in enumerate(base_rets)]
    historical_prices = {
        "AAA": _build_weekday_prices(base_rets),
        "BBB": _build_weekday_prices(near_dup),
        "VT": _build_weekday_prices(base_rets),
    }
    sector_allocations = {"VT": {"Technology": 40.0, "Financials": 30.0, "Industrials": 30.0}}

    alerts = risk_alerts.evaluate_correlation_alerts(
        reports, historical_prices, sector_allocations, policy
    )
    by_id = {a["id"]: a for a in alerts}
    assert by_id["CORR_PAIR:AAA:BBB"]["severity"] == "CRITICAL"
    # VT is a broad >=3 sector ETF so pairwise CORR_PAIR alerts against VT are excluded
    assert "CORR_PAIR:AAA:VT" not in by_id
    assert "CORR_PAIR:BBB:VT" not in by_id
    # Portfolio weighted average still includes all held assets and triggers CRITICAL (> 0.70)
    assert by_id["CORR_PORTFOLIO_AVG"]["severity"] == "CRITICAL"
    for alert in alerts:
        assert "$" not in f"{alert['title']} {alert['detail']}"

    # When excludeBroadEtfs is disabled, VT pairwise alerts fire too; WARN threshold also tested
    policy_include_etf = {
        **policy,
        "correlation": {**policy["correlation"], "excludeBroadEtfs": False, "pairCritical": 1.1},
    }
    alerts_with_etf = risk_alerts.evaluate_correlation_alerts(
        reports, historical_prices, sector_allocations, policy_include_etf
    )
    etf_by_id = {a["id"]: a for a in alerts_with_etf}
    assert etf_by_id["CORR_PAIR:AAA:VT"]["severity"] == "WARN"


def test_evaluate_correlation_alerts_skips_short_overlap_zero_var_and_empty_prices() -> None:
    policy = _base_policy()
    reports = [
        {"symbol": "AAA", "currentWeight": 0.50},
        {"symbol": "BBB", "currentWeight": 0.50},
    ]
    assert risk_alerts.evaluate_correlation_alerts(reports, {}, {}, policy) == []

    short_prices = {
        "AAA": _build_weekday_prices([0.01, -0.01] * 5),
        "BBB": _build_weekday_prices([0.01, -0.01] * 5),
    }
    assert risk_alerts.evaluate_correlation_alerts(reports, short_prices, {}, policy) == []

    flat_prices = {
        "AAA": _build_weekday_prices([0.0] * 40),
        "BBB": _build_weekday_prices([0.01 if i % 2 == 0 else -0.01 for i in range(40)]),
    }
    assert risk_alerts.evaluate_correlation_alerts(reports, flat_prices, {}, policy) == []


def test_evaluate_calibration_alerts_low_n_rot_and_well_calibrated() -> None:
    policy = _base_policy()

    # Below minResolved (10) -> suppressed.
    small_configs = {
        "ANET": {
            "predictions": [
                {
                    "id": f"p{i}",
                    "probability": 0.90,
                    "registered_date": "2025-01-01",
                    "outcome_available_date": "2025-02-01",
                    "resolved_date": "2025-02-02",
                    "resolved": True,
                    "outcome": False,
                }
                for i in range(9)
            ]
        }
    }
    assert risk_alerts.evaluate_calibration_alerts(small_configs, policy) == []

    # Well-calibrated N=10 -> no alert.
    clean_preds = [
        {
            "id": f"c{i}",
            "probability": 0.80,
            "registered_date": "2025-01-01",
            "outcome_available_date": "2025-02-01",
            "resolved_date": "2025-02-02",
            "resolved": True,
            "outcome": i < 8,
        }
        for i in range(10)
    ]
    assert (
        risk_alerts.evaluate_calibration_alerts({"GOOG": {"predictions": clean_preds}}, policy)
        == []
    )

    # High overconfidence + negative BSS at N=10 -> fires ticker + PORTFOLIO CALIBRATION_ROT.
    rot_preds = [
        {
            "id": f"r{i}",
            "probability": 0.85,
            "registered_date": "2025-01-01",
            "outcome_available_date": "2025-02-01",
            "resolved_date": "2025-02-02",
            "resolved": True,
            "outcome": False,
        }
        for i in range(10)
    ]
    alerts = risk_alerts.evaluate_calibration_alerts({"ANET": {"predictions": rot_preds}}, policy)
    by_id = {a["id"]: a for a in alerts}
    assert by_id["CALIBRATION_ROT:ANET"]["severity"] == "WARN"
    assert by_id["CALIBRATION_ROT:PORTFOLIO"]["severity"] == "WARN"
    assert "0.35" in by_id["CALIBRATION_ROT:PORTFOLIO"]["detail"]
    assert "$" not in by_id["CALIBRATION_ROT:PORTFOLIO"]["detail"]

    # Portfolio aggregate rot even when each ticker alone has <10 resolved.
    split_configs = {
        "AAA": {"predictions": rot_preds[:5]},
        "BBB": {"predictions": rot_preds[5:]},
    }
    split_ids = {a["id"] for a in risk_alerts.evaluate_calibration_alerts(split_configs, policy)}
    assert "CALIBRATION_ROT:PORTFOLIO" in split_ids
    assert "CALIBRATION_ROT:AAA" not in split_ids


def test_evaluate_portfolio_drawdown_alerts_levels() -> None:
    policy = _base_policy()
    assert risk_alerts.evaluate_portfolio_drawdown_alerts({}, policy) == []

    healthy = {"^LZ": [{"value": 1.0}, {"value": 1.5}, {"value": 1.35}]}  # -10%
    assert risk_alerts.evaluate_portfolio_drawdown_alerts(healthy, policy) == []

    warn_series = {"^LZ": [{"value": 1.0}, {"value": 2.0}, {"value": 1.56}]}  # -22%
    warn_alerts = risk_alerts.evaluate_portfolio_drawdown_alerts(warn_series, policy)
    assert len(warn_alerts) == 1
    assert warn_alerts[0]["id"] == "PORTFOLIO_DRAWDOWN"
    assert warn_alerts[0]["severity"] == "WARN"
    assert "freeze new adds" in warn_alerts[0]["detail"]

    crit_series = {"^LZ": [{"value": 1.0}, {"value": 2.0}, {"value": 1.30}]}  # -35%
    crit_alerts = risk_alerts.evaluate_portfolio_drawdown_alerts(crit_series, policy)
    assert crit_alerts[0]["severity"] == "CRITICAL"


def test_evaluate_alpha_decay_alerts_offline_and_triggers(tmp_path: Path) -> None:
    import math

    policy = _base_policy()
    perf_path = tmp_path / "performance_series.json"
    factors_csv = tmp_path / "factors_usa.csv"

    # Missing cache -> fail-open empty list.
    assert risk_alerts.evaluate_alpha_decay_alerts(perf_path, factors_csv, policy) == []

    # Build 26 months of linearly independent factors and negative alpha portfolio series.
    factor_lines = ["month,MKT,SMB,HML,RMW,CMA,RF,UMD,BAB,QMJ"]
    perf_pos: list[dict[str, Any]] = [{"date": "2024-01-31", "value": 1.0}]
    perf_neg: list[dict[str, Any]] = [{"date": "2024-01-31", "value": 1.0}]
    for idx in range(1, 27):
        year = 2024 + (idx // 12)
        month = (idx % 12) + 1
        mkt = round(0.025 * math.sin(idx * 1.1 + 0.1), 6)
        smb = round(0.012 * math.cos(idx * 1.7 + 0.3), 6)
        hml = round(0.013 * math.sin(idx * 2.3 + 0.5), 6)
        rmw = round(0.009 * math.cos(idx * 2.7 + 0.2), 6)
        cma = round(0.008 * math.sin(idx * 3.1 + 0.9), 6)
        umd = round(0.015 * math.cos(idx * 2.9 + 0.7), 6)
        bab = round(0.011 * math.sin(idx * 3.7 + 1.1), 6)
        qmj = round(0.010 * math.cos(idx * 4.3 + 1.3), 6)
        rf = 0.003
        factor_lines.append(
            f"{year}-{month:02d},{mkt},{smb},{hml},{rmw},{cma},{rf},{umd},{bab},{qmj}"
        )
        noise = 0.0005 * math.sin(idx * 5.1)
        r_pos = rf + 0.006 + 1.0 * mkt + noise
        r_neg = rf - 0.010 + 1.0 * mkt + noise
        month_end = f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}"
        perf_pos.append(
            {
                "date": month_end,
                "value": round(perf_pos[-1]["value"] * (1 + r_pos), 6),
            }
        )
        perf_neg.append(
            {
                "date": month_end,
                "value": round(perf_neg[-1]["value"] * (1 + r_neg), 6),
            }
        )

    factors_csv.write_text("\n".join(factor_lines) + "\n", encoding="utf-8")

    perf_path.write_text(json.dumps({"^LZ": perf_pos}), encoding="utf-8")
    assert risk_alerts.evaluate_alpha_decay_alerts(perf_path, factors_csv, policy) == []

    perf_path.write_text(json.dumps({"^LZ": perf_neg}), encoding="utf-8")
    assert (
        risk_alerts.evaluate_alpha_decay_alerts(
            perf_path, factors_csv, policy, as_of=datetime.date(2025, 1, 1)
        )
        == []
    )
    decay_alerts = risk_alerts.evaluate_alpha_decay_alerts(perf_path, factors_csv, policy)
    assert len(decay_alerts) == 1
    assert decay_alerts[0]["id"] == "ALPHA_DECAY:PORTFOLIO"
    assert decay_alerts[0]["severity"] == "WARN"
    assert "freeze new adds" in decay_alerts[0]["detail"]


def test_load_risk_policy_merges_position_caps(tmp_path: Path) -> None:
    policy_file = tmp_path / "risk_policy.json"
    policy_file.write_text(
        json.dumps(
            {
                "positionCaps": {
                    "tiers": {"core_compounder": 0.22},
                    "maxSingleNameBearNavLoss": 0.09,
                }
            }
        ),
        encoding="utf-8",
    )
    loaded = risk_alerts.load_risk_policy(policy_file)
    assert loaded["positionCaps"]["tiers"]["core_compounder"] == 0.22
    assert loaded["positionCaps"]["tiers"]["broad_etf"] == 0.30
    assert loaded["positionCaps"]["maxSingleNameBearNavLoss"] == 0.09


def test_evaluate_cap_policy_alerts_tiers_bear_budget_and_exemptions() -> None:
    policy = _base_policy()
    sector_allocations = {"VT": {"Technology": 40.0, "Financials": 30.0, "Industrials": 30.0}}
    reports = [
        {"symbol": "VT", "maxWeight": 0.30, "gate1Broken": False},
        {"symbol": "CORE_OK", "maxWeight": 0.25, "gate1Broken": False},
        {"symbol": "CORE_DRIFT", "maxWeight": 0.30, "gate1Broken": False},
        {"symbol": "DISC_OK", "maxWeight": 0.15, "gate1Broken": False},
        {"symbol": "BEAR_DRIFT", "maxWeight": 0.25, "gate1Broken": False},
        {"symbol": "STRICTER_OK", "maxWeight": 0.05, "gate1Broken": False},
        {"symbol": "RETIRED_DRIFT", "maxWeight": 0.05, "gate1Broken": True},
    ]

    def _cfg(
        intact: float | None, price: float, eps: float, bear_g: float, bear_pe: float
    ) -> dict[str, Any]:
        return {
            "model": {"preferences": {"horizon": 5}},
            "market": {"price": price, "eps": eps, "dividendYield": 0.0},
            "belief_state": {"thesis_intact_probability": intact} if intact is not None else {},
            "scenarios": [
                {
                    "id": "bear",
                    "prob": 0.3,
                    "growth": {"epsCagr": bear_g},
                    "valuation": {"exitPe": bear_pe},
                }
            ],
        }

    configs = {
        "VT": _cfg(0.95, 100.0, 5.0, 0.0, 18.0),
        # bear mult = 5 * 1.0^5 * 14 / 100 = 0.70 (-30% dd) -> 0.25 * 0.30 = 7.5% <= 12%
        "CORE_OK": _cfg(0.85, 100.0, 5.0, 0.0, 14.0),
        # intact 0.85 -> core_compounder 25%, maxWeight 30% breaches tier
        "CORE_DRIFT": _cfg(0.85, 100.0, 5.0, 0.0, 14.0),
        # intact 0.65 -> cyclical_or_discount 15%, bear -50% -> 0.15 * 0.50 = 7.5% <= 12%
        "DISC_OK": _cfg(0.65, 100.0, 5.0, 0.0, 10.0),
        # intact 0.85 -> core_compounder 25% OK, but bear -70% -> 0.25 * 0.70 = 17.5% > 12%
        "BEAR_DRIFT": _cfg(0.85, 100.0, 5.0, 0.0, 6.0),
        # intact 0.60 -> tier 15%, stricter cap 5% passes cleanly
        "STRICTER_OK": _cfg(0.60, 100.0, 5.0, 0.0, 10.0),
        # gate1Broken -> retired 0%, cap 5% breaches
        "RETIRED_DRIFT": _cfg(0.05, 100.0, 5.0, -0.1, 10.0),
    }

    alerts = risk_alerts.evaluate_cap_policy_alerts(reports, configs, sector_allocations, policy)
    by_id = {a["id"]: a for a in alerts}
    assert set(by_id) == {
        "CAP_POLICY_DRIFT:CORE_DRIFT",
        "CAP_POLICY_DRIFT:BEAR_DRIFT",
        "CAP_POLICY_DRIFT:RETIRED_DRIFT",
    }
    assert "core_compounder tier 25%" in by_id["CAP_POLICY_DRIFT:CORE_DRIFT"]["detail"]
    assert "bear NAV hit 17.5000%" in by_id["CAP_POLICY_DRIFT:BEAR_DRIFT"]["detail"]
    assert "retired tier 0%" in by_id["CAP_POLICY_DRIFT:RETIRED_DRIFT"]["detail"]
    for alert in alerts:
        assert "$" not in f"{alert['title']} {alert['detail']}"


def test_evaluate_macro_state_alerts_flags_divergent_shared_probabilities() -> None:
    configs = {
        "AAA": {
            "scenarios": [
                {"name": "Bull", "prob": 0.25, "macroState": "ai_capex_boom"},
                {"name": "Base", "prob": 0.50, "macroState": "ai_capex_normal"},
                {"name": "Bear", "prob": 0.25, "macroState": "ai_capex_bust"},
            ]
        },
        "BBB": {
            "scenarios": [
                {"name": "Bull", "prob": 0.25, "macroState": "ai_capex_boom"},
                {"name": "Base", "prob": 0.55, "macroState": "ai_capex_normal"},
                {"name": "Bear", "prob": 0.20, "macroState": "ai_capex_bust"},
            ]
        },
        "RET": {
            "scenarios": [
                {"name": "RETIRED - Bear", "prob": 0.90, "macroState": "ai_capex_bust"},
            ]
        },
    }
    alerts = risk_alerts.evaluate_macro_state_alerts(configs)
    by_id = {a["id"]: a for a in alerts}
    assert "MACRO_STATE_PROB_DRIFT:ai_capex_bust" in by_id
    assert "MACRO_STATE_PROB_DRIFT:ai_capex_normal" in by_id
    assert "MACRO_STATE_PROB_DRIFT:ai_capex_boom" not in by_id
    assert "RET" not in by_id["MACRO_STATE_PROB_DRIFT:ai_capex_bust"]["detail"]


def test_evaluate_price_shock_and_insider_and_freshness_alerts(tmp_path: Path) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir(parents=True)
    # Build a history series with a recent >2-sigma move
    prices = [
        {"d": f"2026-11-{i:02d}", "c": 100.0 + (0.2 if i % 2 == 0 else -0.2)} for i in range(1, 20)
    ]
    prices.append({"d": "2026-12-14", "c": 120.0})
    (analysis_dir / "NVDA.history.json").write_text(
        json.dumps({"symbol": "NVDA", "prices": prices}), encoding="utf-8"
    )
    # Stale shock (older than 7 days) should not trigger
    old_prices = [
        {"d": f"2026-10-{i:02d}", "c": 100.0 + (0.2 if i % 2 == 0 else -0.2)} for i in range(1, 20)
    ]
    old_prices.append({"d": "2026-11-25", "c": 80.0})
    (analysis_dir / "OLD.history.json").write_text(
        json.dumps({"symbol": "OLD", "prices": old_prices}), encoding="utf-8"
    )

    shock_alerts = risk_alerts.evaluate_price_shock_alerts(
        [{"symbol": "NVDA"}, {"symbol": "OLD"}],
        analysis_dir,
        datetime.date(2026, 12, 15),
    )
    assert [a["id"] for a in shock_alerts] == ["PRICE_SHOCK:NVDA"]
    assert shock_alerts[0]["severity"] == "WARN"

    insider_alerts = risk_alerts.evaluate_insider_alerts(
        {
            "CLS": {
                "market": {
                    "insiderActivity": {
                        "asOf": "2026-12-14",
                        "buys90d": 3,
                        "sells90d": 0,
                        "clusterBuys90d": 2,
                        "clusterBuySignal": True,
                    }
                }
            },
            "ANET": {
                "market": {"insiderActivity": {"clusterBuySignal": False, "buys90d": 0}},
            },
        }
    )
    assert [a["id"] for a in insider_alerts] == ["INSIDER_CLUSTER:CLS"]
    assert insider_alerts[0]["severity"] == "OPPORTUNITY"
    assert "$" not in insider_alerts[0]["detail"]

    stale_alerts = risk_alerts.evaluate_freshness_alerts(
        [
            {"source": "TWRR", "latest": "2026-12-01", "ageDays": 14, "slaDays": 5, "stale": True},
            {"source": "Forex", "latest": "2026-12-14", "ageDays": 1, "slaDays": 3, "stale": False},
        ]
    )
    assert [a["id"] for a in stale_alerts] == ["DATA_STALE:TWRR"]


def test_daily_snapshot_renders_all_sections_and_preserves_privacy(tmp_path: Path) -> None:
    from scripts.analysis import monitor_report

    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    output_dir = root_data / "output"
    analysis_dir.mkdir(parents=True)
    output_dir.mkdir(parents=True)

    (root_data / "fx_data.json").write_text(
        json.dumps({"last_updated": "2026-12-14T12:00:00+00:00"}), encoding="utf-8"
    )
    (analysis_dir / "event_flags.json").write_text(
        json.dumps(
            {
                "generatedAt": "2026-12-15T07:00:00+00:00",
                "flags": [
                    {
                        "ticker": "ANET",
                        "kind": "earnings_upcoming",
                        "date": "2026-12-20",
                        "daysUntil": 5,
                    }
                ],
                "errors": [],
            }
        ),
        encoding="utf-8",
    )
    (analysis_dir / "screener_public.json").write_text(
        json.dumps(
            {
                "generatedAt": "2026-12-14T08:00:00+00:00",
                "candidates": [
                    {
                        "symbol": "TSM",
                        "themeBucket": "ai_networking_silicon",
                        "trackingStatus": "NEW",
                        "screenBucket": "FAT_PITCH",
                        "compositeScore": 96.0,
                        "qualityScore": 92.7,
                        "valuationScore": 100.0,
                        "metrics": {"forwardPE": 14.1, "drawdownFrom52wHigh": -0.32},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (output_dir / "performance_series.json").write_text(
        json.dumps(
            {
                "^LZ": [
                    {"date": "2025-12-31", "value": 2.0},
                    {"date": "2026-11-30", "value": 2.4},
                    {"date": "2026-12-11", "value": 2.5},
                    {"date": "2026-12-14", "value": 2.6},
                ],
                "^GSPC": [
                    {"date": "2025-12-31", "value": 1.5},
                    {"date": "2026-12-14", "value": 1.65},
                ],
            }
        ),
        encoding="utf-8",
    )
    (output_dir / "ratios.txt").write_text(
        "| ^LZ    |  0.656 |   0.961 |   95.5% | 1.09 |  +3.48% |      0.361 |\n"
        "| ^GSPC  |  0.581 |   0.825 |   93.3% | 1.00 |  -0.00% |        N/A |\n",
        encoding="utf-8",
    )

    snapshot = monitor_report.build_daily_snapshot(
        reports=[
            {
                "symbol": "ANET",
                "currentWeight": 0.25,
                "maxWeight": 0.25,
                "valuation": {
                    "zone": "FAIR",
                    "expectedCagr": 0.14,
                    "geometricCagr": 0.12,
                    "recommendedWeight": 0.18,
                },
                "hygieneFlags": [{"code": "FWD_EPS_DIVERGENCE"}],
            }
        ],
        configs={
            "ANET": {
                "belief_state": {"as_of": "2026-12-01", "thesis_intact_probability": 0.85},
                "predictions": [
                    {
                        "id": "p1",
                        "claim": "Gross margin > 60%",
                        "target_date": "2026-12-22",
                        "probability": 0.8,
                        "resolved": False,
                    }
                ],
            }
        },
        policy=_base_policy(),
        sector_allocations={},
        ticker_metadata={"ANET": {"sector": "Technology"}},
        historical_prices={},
        performance_series=json.loads(
            (output_dir / "performance_series.json").read_text(encoding="utf-8")
        ),
        event_flags_data=json.loads(
            (analysis_dir / "event_flags.json").read_text(encoding="utf-8")
        ),
        upcoming_predictions=[
            {
                "ticker": "ANET",
                "id": "p1",
                "claim": "Gross margin > 60%",
                "target_date": "2026-12-22",
                "days_due": 7,
            }
        ],
        stale_predictions=[],
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        as_of=datetime.date(2026, 12, 15),
    )
    body = risk_alerts.render_issue_body([], "2026-12-15", snapshot=snapshot)
    assert "All clear" in body
    assert "Portfolio Performance (`^LZ` as of `2026-12-14`)" in body
    assert "**Risk Ratios (`^LZ`):**" in body
    assert "Sharpe `0.656`" in body
    assert "**Risk Ratios (`^GSPC`):**" in body
    assert "Sharpe `0.581`" in body
    assert "Info Ratio `N/A`" in body
    assert "Upcoming 14-Day Catalysts" in body
    assert "2026-12-20" in body
    assert "2026-12-22" in body
    assert "Tracked Universe Board (1 tickers)" in body
    assert "FWD_EPS_DIVERGENCE" in body
    assert "Top Screener Fat Pitches (1 NEW)" in body
    assert "`TSM`" in body
    assert "Calibration & Pipeline Health" in body
    assert "$" not in body


def test_parameter_table_renders_two_stage_tpeg_and_md_drift(tmp_path: Path) -> None:
    from scripts.analysis import monitor_report

    analysis_dir = tmp_path / "data" / "analysis"
    thesis_dir = tmp_path / "docs" / "thesis"
    analysis_dir.mkdir(parents=True)
    thesis_dir.mkdir(parents=True)
    # Thesis doc still says epsCagr 0.15 while JSON has 0.0883 -> MD_DRIFT
    (thesis_dir / "ANET.md").write_text(
        "### 4.2 Bull Case\n- `prob`: 0.20\n- `growth.epsCagr`: 0.25\n- `valuation.exitPe`: 48\n"
        "### 4.3 Base Case\n- `prob`: 0.55\n- `growth.epsCagr`: 0.15\n- `valuation.exitPe`: 32\n"
        "### 4.4 Bear Case\n- `prob`: 0.25\n- `growth.epsCagr`: 0.05\n- `valuation.exitPe`: 20\n",
        encoding="utf-8",
    )
    configs = {
        "ANET": {
            "symbol": "ANET",
            "market": {
                "price": 220.0,
                "eps": 3.84,
                "fcfConversion": 0.68,
                "sbcAdjustedFcfPerShare": 2.60,
                "volatility": 0.55,
            },
            "risk": {"volatility": 0.55},
            "position": {"shares": 10.0, "constraints": {"maxWeight": 0.25}},
            "model": {"preferences": {"horizon": 7, "targetCagr": 0.12}},
            "belief_state": {"thesis_intact_probability": 0.80, "as_of": "2026-12-21"},
            "scenarios": [
                {
                    "id": "bull",
                    "name": "Bull",
                    "prob": 0.20,
                    "macroState": "ai_capex_boom",
                    "growth": {"epsCagr": 0.25, "nearTermCagr": 0.33, "nearTermYears": 2.0},
                    "valuation": {"exitPe": 48.0},
                },
                {
                    "id": "base",
                    "name": "Base",
                    "prob": 0.55,
                    "macroState": "ai_capex_normal",
                    "growth": {"epsCagr": 0.0883, "nearTermCagr": 0.23, "nearTermYears": 2.0},
                    "valuation": {"exitPe": 32.0},
                },
                {
                    "id": "bear",
                    "name": "Bear",
                    "prob": 0.25,
                    "macroState": "ai_capex_bust",
                    "growth": {"epsCagr": 0.05},
                    "valuation": {"exitPe": 20.0},
                },
            ],
        }
    }
    rows = monitor_report.build_parameter_rows(
        [{"symbol": "ANET", "currentWeight": 0.30}],
        configs,
        _base_policy(),
        analysis_dir,
        datetime.date(2026, 12, 21),
    )
    assert len(rows) == 1
    assert rows[0]["horizon"] == 7
    assert rows[0]["probs"] == "20/55/25"
    assert "+23.0%×2y → +8.8%" in rows[0]["basePath"]
    assert "MD_DRIFT" in rows[0]["flags"]
    assert "TERMINAL_PEG" in rows[0]["flags"]

    md = monitor_report.render_daily_snapshot_markdown({"parameters": rows})
    assert "Scenario Parameters &amp; Proposal Drift (1 tickers, 1 flagged)" in md
    assert "`32.0x` (`3.62!`)" in md
    assert "MD_DRIFT" in md
    assert "$" not in md


def test_stale_marks_suppress_opportunities_only() -> None:
    alerts = [{"ticker": "A", "severity": s} for s in ("WARN", "OPPORTUNITY")]
    configs: dict[str, Any] = {"A": {"market": {"marketDataUpdatedAt": "2026-12-10T12:00:00Z"}}}
    assert (
        risk_alerts._filter_stale_opportunities(alerts, configs, datetime.date(2026, 12, 11))
        == alerts
    )
    filtered = risk_alerts._filter_stale_opportunities(alerts, configs, datetime.date(2026, 12, 19))
    assert filtered[0] == alerts[0] and filtered[1]["id"] == "STALE_MARK:A"


def test_cap_policy_precision_near_loss_boundary() -> None:
    reports = [{"symbol": "AAA", "maxWeight": 0.25}]
    config: dict[str, Any] = {
        "market": {"price": 100.0, "eps": 1.0},
        "belief_state": {"thesis_intact_probability": 0.9},
        "scenarios": [{"id": "bear", "growth": {"epsCagr": 0}, "valuation": {}}],
    }

    def alerts(price: float) -> list[dict[str, Any]]:
        config["scenarios"][0]["valuation"]["exitPe"] = price
        return risk_alerts.evaluate_cap_policy_alerts(reports, {"AAA": config}, {}, _base_policy())

    assert not alerts(52.1)
    assert not alerts(52)
    assert not alerts(51.9999)  # Inside existing numerical tolerance.
    detail = alerts(51.9195832)[0]["detail"]
    assert "12.0201%" in detail and "12.0000% by 2.01 bp" in detail


def test_missing_reference_is_neither_a_fresh_estimate_nor_a_resolution() -> None:
    today = datetime.date(2026, 12, 25)
    snap: dict[str, Any] = dict(
        asOf=today.isoformat(),
        auto=dict(
            alerts={"growth": "old estimate", "odds": "old adjustment"},
            consensus={"status": "adopted"},
            probabilities={"status": "baseline"},
        ),
    )
    configs = {"AAA": {"derived": {"rateSensitivity": snap}}}
    prior = risk_alerts.evaluate_reference_alerts(configs, today)
    assert len(prior) == 2
    assert not risk_alerts.pending_references(prior, prior, configs, today)
    tomorrow = today + datetime.timedelta(days=1)
    waiting = risk_alerts.pending_references(prior, [], configs, tomorrow)
    assert len(waiting) == 2 and "old estimate" not in str(waiting)
    assert not risk_alerts.diff_alerts(prior, waiting)["resolved"]
    snap["asOf"] = tomorrow.isoformat()
    snap["auto"]["alerts"] = {}
    snap["auto"]["consensus"]["status"] = "missing paired EPS"
    residual = risk_alerts.pending_references(waiting, [], configs, tomorrow)
    assert [r["id"] for r in residual] == ["REFERENCE:AAA:growth"]
    snap["error"] = "unavailable"
    assert len(risk_alerts.pending_references(waiting, [], configs, tomorrow)) == 2
    del snap["error"]
    snap["auto"]["consensus"]["status"] = "matched fiscal anchor"
    assert not risk_alerts.pending_references(residual, [], configs, tomorrow)


def test_only_matching_observations_can_clear_reference_alerts() -> None:
    day = "2026-12-26"
    auto: dict[str, Any] = {"alerts": {}, "curve": {"rf": 0.02}}
    cfg = {"derived": {"rateSensitivity": dict(asOf=day, auto=auto)}}
    keys = (
        "base.epsCagr",
        "annual",
        "rf",
        "rfWindow",
        "monthly",
        "startErp",
        "regression",
        "startBeta",
        "peers",
        "beta",
        "cases",
        "basis",
        "spread",
        "evidence",
    )
    for key in (*keys, "unknown"):
        assert risk_alerts.reference_status(cfg, day, key) == "unavailable"
    auto.update(
        growth={"base.epsCagr": {"estimate": 0.0}},
        annual=dict(rf=0.03, erp=0.05, rf10=0.035),
        monthly=dict(startErp=0.04),
        regression=dict(startBeta=1.4),
        peers=dict(betas=[1.2] * 4),
        probabilities=dict(status="baseline"),
        consensus=dict(status="matched fiscal anchor"),
        curve=dict(rf=0.03, erp=0.05, beta=1.2),
    )
    for key in keys:
        assert risk_alerts.reference_status(cfg, day, key) != "unavailable", key
    auto["alerts"] = {"annual": "outage"}
    assert risk_alerts.reference_status(cfg, day, "rfWindow") == "unavailable"


def test_bear_cap_uses_dashboard_terminal_wealth_and_distinguishes_exposures():
    from scripts.analysis.sync_configs import _compute_scenario_metrics

    cfg = {
        "model": {"preferences": {"horizon": 5, "overrides": {"eps": 11.22931, "price": 289.2}}},
        "market": {"eps": 19.38, "price": 300.0, "dividendYield": 0.3},
        "belief_state": {"thesis_intact_probability": 0.85},
        "scenarios": [
            {
                "id": "bear",
                "prob": 1.0,
                "growth": {"epsCagr": -0.07012335, "nearTermCagr": -0.12486862, "nearTermYears": 2},
                "valuation": {"exitPe": 16.616842},
            }
        ],
    }
    metrics = _compute_scenario_metrics(cfg)
    assert metrics is not None
    loss = risk_alerts._compute_bear_drawdown(cfg)
    assert loss is not None
    assert loss == pytest.approx(1 - metrics[0])
    assert round(289.2 * metrics[0], 2) == 116.63
    reports = [dict(symbol="ABC", maxWeight=0.25, currentWeight=0.18)]
    (alert,) = risk_alerts.evaluate_cap_policy_alerts(reports, {"ABC": cfg}, {}, _base_policy())
    assert f"bear NAV hit {0.25 * loss:.4%}" in alert["detail"]
    assert f"at current weight 18.0000%, bear NAV hit {0.18 * loss:.4%}" in alert["detail"]
    cfg["model"]["preferences"].update(dilutionRate=0.02, cashHaircut=0.5)
    cfg["market"]["netCashPerShare"] = 10
    metrics = _compute_scenario_metrics(cfg)
    assert metrics is not None
    assert risk_alerts._compute_bear_drawdown(cfg) == pytest.approx(1 - metrics[0])
    cfg["model"]["preferences"]["dilutionRate"] = -1
    assert risk_alerts._compute_bear_drawdown(cfg) is None


def test_alerts_use_adjacent_sessions_and_ignore_later_closes(tmp_path):
    from scripts.analysis import monitor_report

    day = datetime.date(2026, 1, 20)
    quotes = {"2026-01-16": 100, "2026-01-19": 99, "2026-01-20": 102, "2026-01-22": 51}
    expected = {"2026-01-20": pytest.approx(0.02)}
    assert monitor_report.weekday_daily_returns(quotes, 60, day) == expected
    assert monitor_report.weekday_daily_returns(quotes, 60) == expected
    with pytest.raises(ValueError, match="Duplicate session"):
        monitor_report.weekday_daily_returns({**quotes, "2026-01-20T17:00": 99}, 60)

    levels = {"^LZ": [{"date": d, "value": v / 100} for d, v in quotes.items()]}
    path = tmp_path / "ratios.txt"
    path.write_text("| ^LZ | 1 | 1 | 99% | 1 | 5% | 2 |\n")
    view = monitor_report.build_performance_summary(levels, path, day)
    assert view["lz"]["asOf"] == "2026-01-20"
    assert view["lz"]["ret1d"] == pytest.approx(0.02)
    assert not view["ratios"]
    assert monitor_report.build_performance_summary(levels, path)["lz"]["ret1d"] is None
    assert monitor_report.build_performance_summary(levels, path, day.replace(day=1)) == {}
    assert not risk_alerts.evaluate_portfolio_drawdown_alerts(levels, _base_policy(), day)
    assert risk_alerts.evaluate_portfolio_drawdown_alerts(levels, _base_policy())


@pytest.mark.parametrize(
    ("peak", "latest", "expected"),
    [
        (1, 0.8000000000000002, []),
        (1, 0.8, ["WARN"]),
        (1, 0.7999, ["WARN"]),
        (100, 70.01, ["WARN"]),
        (100, 70, ["CRITICAL"]),
        (0.1, 0.07, ["CRITICAL"]),
        (1, 0, ["CRITICAL"]),
    ],
)
def test_drawdown_includes_exact_boundaries_and_total_loss(peak, latest, expected):
    rows = [{"date": "2026-01-05", "value": peak}, {"date": "2026-01-06", "value": latest}]
    for points in (rows, rows[::-1]):
        alerts = risk_alerts.evaluate_portfolio_drawdown_alerts({"^LZ": points}, {})
        assert [a["severity"] for a in alerts] == expected


def test_drawdown_uses_latest_as_of_and_historical_peak():
    policy = {"portfolioDrawdown": {"warn": 0.25, "critical": 0.40}}
    points = {
        "^LZ": [
            {"date": "2026-01-08", "value": 2},
            {"date": "2026-01-07", "value": 1.5},
            {"date": "2026-01-06", "value": 2},
            {"date": "2026-01-05", "value": 1},
        ]
    }
    assert not risk_alerts.evaluate_portfolio_drawdown_alerts(points, policy)
    alerts = risk_alerts.evaluate_portfolio_drawdown_alerts(
        points, policy, datetime.date(2026, 1, 7)
    )
    assert [a["severity"] for a in alerts] == ["WARN"]


@pytest.mark.parametrize("bad", [None, True, -0.1, float("inf"), float("nan")])
def test_drawdown_invalid_wealth_cannot_fall_back_to_previous_level(bad):
    with pytest.raises(ValueError, match="wealth"):
        risk_alerts.evaluate_portfolio_drawdown_alerts({"^LZ": [{"value": 1}, {"value": bad}]}, {})


@pytest.mark.parametrize("date", ["2026-01-05", "2026-02-31", None])
def test_drawdown_rejects_duplicate_or_invalid_dates(date):
    first = {"date": "2026-01-05", "value": 1}
    last = {"date": date, "value": 0.7} if date else {"value": 0.7}
    with pytest.raises(ValueError, match="date"):
        risk_alerts.evaluate_portfolio_drawdown_alerts({"^LZ": [first, last]}, {})


@pytest.mark.parametrize("points", [[None], [{"value": 0}, {"value": 0}], "bad"])
def test_drawdown_requires_valid_observations_and_a_positive_peak(points):
    with pytest.raises(ValueError, match="wealth"):
        risk_alerts.evaluate_portfolio_drawdown_alerts({"^LZ": points}, {})


@pytest.mark.parametrize("warn, critical", [(20, 30), (0.3, 0.1), (False, 1), (float("nan"), 1)])
def test_drawdown_rejects_invalid_limits(warn, critical):
    policy = {"portfolioDrawdown": {"warn": warn, "critical": critical}}
    with pytest.raises(ValueError, match="thresholds"):
        risk_alerts.evaluate_portfolio_drawdown_alerts(
            {"^LZ": [{"value": 1}, {"value": 0.5}]}, policy
        )


def test_drawdown_alert_and_snapshot_agree_on_total_loss(tmp_path):
    from scripts.analysis.monitor_report import build_performance_summary

    path = tmp_path / "ratios.txt"
    day = datetime.date(2026, 1, 6)
    rows = [
        {"date": "2026-01-05", "value": 1.0},
        {"date": "2026-01-06", "value": 0.0},
        {"date": "2026-01-07", "value": 1.0},
    ]
    levels = {"^LZ": rows, "^GSPC": rows}
    alerts = risk_alerts.evaluate_portfolio_drawdown_alerts(levels, {}, day)
    assert [a["severity"] for a in alerts] == ["CRITICAL"]
    snapshot = build_performance_summary(levels, path, day)
    assert snapshot["lz"]["asOf"] == day.isoformat()
    assert snapshot["lz"]["drawdown"] == 1.0
    assert snapshot["lz"]["ret1d"] == snapshot["lz"]["cumReturn"] == -1.0
    assert not snapshot["gspc"]
    assert build_performance_summary(levels, path)["lz"]["ret1d"] is None
    assert not build_performance_summary({"^LZ": rows[1:2]}, path)
    for invalid in (None, False, True, "", -1):
        partial = [rows[0], {**rows[1], "value": invalid}]
        assert build_performance_summary({"^LZ": partial}, path)["lz"]["asOf"] == "2026-01-05"
