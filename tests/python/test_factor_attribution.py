"""Tests for scripts/analysis/factor_attribution.py."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.analysis.factor_attribution import (
    analyze_portfolio_factors,
    load_or_fetch_factors,
    load_portfolio_monthly_returns,
    main,
    parse_aqr_xlsx,
    parse_ken_french_csv,
    run_factor_regression,
)


def _make_aqr_xlsx(rows: list[list[tuple[str, str]]], shared_strings: list[str]) -> bytes:
    """Build a minimal in-memory XLSX zip matching AQR workbook structure."""
    ss_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{s}</t></si>" for s in shared_strings)
        + "</sst>"
    )
    row_xml_parts: list[str] = []
    for r_idx, row in enumerate(rows, start=1):
        cells_xml = []
        for c_idx, (ctype, cval) in enumerate(row):
            col_letter = chr(ord("A") + c_idx)
            ref = f"{col_letter}{r_idx}"
            if ctype == "s":
                cells_xml.append(f'<c r="{ref}" t="s"><v>{cval}</v></c>')
            else:
                cells_xml.append(f'<c r="{ref}"><v>{cval}</v></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    ws_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", ss_xml)
        zf.writestr("xl/worksheets/sheet1.xml", ws_xml)
    return buf.getvalue()


def test_parse_ken_french_csv_handles_preamble_sentinels_and_annual_cutoff() -> None:
    raw = (
        "This file was created using CRSP.\n"
        "The 1-month TBill rate...\n"
        "\n"
        " ,Mkt-RF,SMB,HML,RMW,CMA,RF\n"
        "202501,  2.50, -1.00,  0.50,  0.25, -0.10,  0.35\n"
        "202502, -99.99,  1.20, -0.80,  0.40,  0.10,  0.33\n"
        "\n"
        " Annual Factors: January-December \n"
        "2024, 15.00, 1.00, 2.00, 3.00, 4.00, 5.00\n"
    )
    df = parse_ken_french_csv(raw, rename_map={"Mkt-RF": "MKT"})
    assert list(df.index) == ["2025-01", "2025-02"]
    assert df.loc["2025-01", "MKT"] == pytest.approx(0.025)
    assert df.loc["2025-01", "RF"] == pytest.approx(0.0035)
    assert pd.isna(df.loc["2025-02", "MKT"])
    assert "2024" not in df.index


def test_parse_aqr_xlsx_supports_string_and_serial_dates() -> None:
    # Shared strings: 0=AQR, 1=DATE, 2=USA, 3=Global, 4=01/31/2025
    shared = ["AQR Header", "DATE", "USA", "Global", "01/31/2025"]
    # Serial 45716 -> 2025-02-28 (1899-12-30 + 45716 days)
    rows = [
        [("s", "0")],
        [("s", "1"), ("s", "2"), ("s", "3")],
        [("s", "4"), ("", "0.0215"), ("", "0.0110")],
        [("", "45716"), ("", "-0.0130"), ("", "-0.0050")],
        [("", "45747"), ("", ""), ("", "0.0040")],  # blank USA cell skipped
    ]
    raw_bytes = _make_aqr_xlsx(rows, shared)
    usa = parse_aqr_xlsx(raw_bytes, region="USA", factor_name="BAB")
    assert list(usa.index) == ["2025-01", "2025-02"]
    assert usa.loc["2025-01"] == pytest.approx(0.0215)
    assert usa.loc["2025-02"] == pytest.approx(-0.0130)

    glb = parse_aqr_xlsx(raw_bytes, region="Global", factor_name="BAB")
    assert list(glb.index) == ["2025-01", "2025-02", "2025-03"]
    assert glb.loc["2025-03"] == pytest.approx(0.0040)


def test_run_factor_regression_recovers_known_alpha_and_betas() -> None:
    rng = np.random.default_rng(42)
    n = 72
    names = ["MKT", "SMB", "HML", "UMD", "BAB", "QMJ"]
    true_betas = np.array([1.10, 0.20, -0.30, 0.15, -0.25, 0.40])
    true_alpha_m = 0.004  # +4.80% annualized

    F = rng.normal(0.005, 0.03, size=(n, len(names)))
    noise = rng.normal(0.0, 0.002, size=n)
    y = true_alpha_m + F @ true_betas + noise

    res = run_factor_regression(y, F, names)
    assert res["n_months"] == n
    assert res["alpha_annual"] == pytest.approx(0.048, abs=0.006)
    assert res["r_squared"] > 0.99
    assert res["alpha_t_ols"] > 5.0
    assert res["alpha_t_hac"] > 5.0
    assert res["appraisal_ratio"] > 1.0
    for name, expected in zip(names, true_betas, strict=True):
        assert res["betas"][name]["beta"] == pytest.approx(expected, abs=0.05)


def test_newey_west_hac_inflates_se_on_autocorrelated_residuals() -> None:
    rng = np.random.default_rng(7)
    n = 60
    F = rng.normal(0.0, 0.04, size=(n, 1))
    eps = np.zeros(n)
    innov = rng.normal(0.0, 0.01, size=n)
    for t in range(1, n):
        eps[t] = 0.75 * eps[t - 1] + innov[t]
    y = 0.002 + 1.0 * F[:, 0] + eps

    res = run_factor_regression(y, F, ["MKT"])
    # Positive AR(1) residuals produce smaller HAC t-stat (larger SE) than classical OLS
    assert abs(res["alpha_t_hac"]) < abs(res["alpha_t_ols"])


def test_run_factor_regression_rejects_short_sample() -> None:
    F = np.zeros((5, 4))
    y = np.zeros(5)
    with pytest.raises(ValueError, match="Insufficient overlapping months"):
        run_factor_regression(y, F, ["MKT", "SMB", "HML", "UMD"])


def test_end_to_end_cli_with_factors_csv_and_offline_guard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rng = np.random.default_rng(123)
    dates = pd.date_range("2022-01-31", periods=37, freq="ME")
    months = [d.strftime("%Y-%m") for d in dates]

    # Build monthly factor CSV (36 return months after 2022-01 baseline)
    ret_months = months[1:]
    n = len(ret_months)
    mkt = rng.normal(0.008, 0.035, size=n)
    smb = rng.normal(0.001, 0.02, size=n)
    hml = rng.normal(0.001, 0.02, size=n)
    rmw = rng.normal(0.002, 0.015, size=n)
    cma = rng.normal(0.000, 0.015, size=n)
    umd = rng.normal(0.003, 0.025, size=n)
    bab = rng.normal(0.002, 0.02, size=n)
    qmj = rng.normal(0.003, 0.02, size=n)
    rf = np.full(n, 0.003)
    port_ret = rf + 0.002 + 1.05 * mkt + 0.3 * qmj + rng.normal(0.0, 0.004, size=n)

    factors_df = pd.DataFrame(
        {
            "month": ret_months,
            "MKT": mkt,
            "SMB": smb,
            "HML": hml,
            "RMW": rmw,
            "CMA": cma,
            "UMD": umd,
            "BAB": bab,
            "QMJ": qmj,
            "RF": rf,
        }
    )
    factors_csv = tmp_path / "factors.csv"
    factors_df.to_csv(factors_csv, index=False)

    # Cumulative portfolio value series
    vals = [1.0]
    for r in port_ret:
        vals.append(vals[-1] * (1.0 + r))
    perf_path = tmp_path / "performance_series.json"
    perf_path.write_text(
        json.dumps(
            {
                "^LZ": [
                    {"date": d.strftime("%Y-%m-%d"), "value": float(v)}
                    for d, v in zip(dates, vals, strict=True)
                ]
            }
        ),
        encoding="utf-8",
    )

    loaded_port = load_portfolio_monthly_returns(perf_path, "^LZ")
    assert len(loaded_port) == n

    exit_code = main(
        [
            "--series",
            "^LZ",
            "--perf-path",
            str(perf_path),
            "--factors-csv",
            str(factors_csv),
            "--json",
        ]
    )
    assert exit_code == 0
    captured = json.loads(capsys.readouterr().out)
    assert set(captured["models"].keys()) == {"CAPM", "Carhart-4", "FF5+Mom", "Buffett-6 (FKP)"}
    assert captured["n_months"] == n
    assert np.isfinite(captured["sharpe_monthly"])
    assert captured["psr_zero"] is not None and 0.0 <= captured["psr_zero"] <= 1.0
    assert captured["sharpe_t_stat"] is not None and np.isfinite(captured["sharpe_t_stat"])
    assert captured["kurtosis"] is not None and captured["kurtosis"] > 0.0

    # Also test plain text table output
    exit_code_txt = main(
        [
            "--series",
            "^LZ",
            "--perf-path",
            str(perf_path),
            "--factors-csv",
            str(factors_csv),
        ]
    )
    assert exit_code_txt == 0
    out_txt = capsys.readouterr().out
    assert "Buffett's Alpha Factor Attribution" in out_txt
    assert "PSR(>0)=" in out_txt
    assert "Buffett-6 (FKP)" in out_txt

    # Offline guard fails cleanly when cache is absent
    empty_cache = tmp_path / "empty_cache"
    with pytest.raises(FileNotFoundError, match="Cached factor data not found"):
        load_or_fetch_factors(empty_cache, region="USA", offline=True)

    assert (
        main(
            [
                "--series",
                "^LZ",
                "--perf-path",
                str(perf_path),
                "--cache-dir",
                str(empty_cache),
                "--offline",
            ]
        )
        == 1
    )
    capsys.readouterr()

    # Non-existent series also exits cleanly with code 1
    assert (
        main(
            [
                "--series",
                "^NOPE",
                "--perf-path",
                str(perf_path),
                "--factors-csv",
                str(factors_csv),
            ]
        )
        == 1
    )
    capsys.readouterr()


def test_analyze_portfolio_factors_rejects_tiny_overlap() -> None:
    port = pd.Series([0.01, 0.02], index=["2025-01", "2025-02"], name="^LZ")
    factors = pd.DataFrame(
        {"MKT": [0.01, 0.01], "RF": [0.003, 0.003]},
        index=["2025-01", "2025-02"],
    )
    with pytest.raises(ValueError, match="Insufficient overlapping months"):
        analyze_portfolio_factors(port, factors, "^LZ", "USA")


def test_run_factor_regression_rejects_constant_factor_column() -> None:
    rng = np.random.default_rng(7)
    n = 12
    mkt = rng.normal(0.01, 0.03, size=n)
    bab = np.zeros(n)
    F = np.column_stack([mkt, bab])
    y = 0.002 + 1.0 * mkt
    with pytest.raises(ValueError, match=r"constant/zero-variance.*BAB"):
        run_factor_regression(y, F, ["MKT", "BAB"])


def test_run_factor_regression_rejects_collinear_factor_columns() -> None:
    rng = np.random.default_rng(11)
    n = 12
    mkt = rng.normal(0.01, 0.03, size=n)
    qmj = 2.0 * mkt
    F = np.column_stack([mkt, qmj])
    y = 0.001 + 1.0 * mkt
    with pytest.raises(ValueError, match="Collinear factor design matrix"):
        run_factor_regression(y, F, ["MKT", "QMJ"])


def test_models_share_only_complete_months_and_report_simultaneous_uncertainty():
    rng = np.random.default_rng(184)
    dates = pd.period_range("2022-01", periods=36, freq="M").astype(str)
    factors = pd.DataFrame(
        rng.normal(0, 0.02, (36, 5)), index=dates, columns=["MKT", "RF", "HML", "SMB", "UMD"]
    )
    factors.loc[dates[-1], "UMD"] = np.nan
    port = factors["MKT"] + rng.normal(0, 0.02, 36)
    result = analyze_portfolio_factors(port, factors, "A", "USA")
    assert result["n_months"] == 35
    assert set(result["models"]) == {"CAPM", "Carhart-4"}
    for m in result["models"].values():
        assert m["n_months"] == 35
        assert m["end_month"] == dates[-2]
        assert m["alpha_ci95_hac"][1] - m["alpha_annual"] == pytest.approx(
            1.959964 * m["alpha_se_annual_hac"], rel=1e-6
        )
        assert m["alpha_ci95_family"][0] < m["alpha_ci95_hac"][0]
    with pytest.raises(ValueError, match="Duplicate"):
        analyze_portfolio_factors(pd.concat([port, port]), factors, "A", "USA")


def test_last_partial_month_cannot_enter_monthly_attribution(tmp_path):
    file = tmp_path / "levels.json"
    file.write_text(
        json.dumps(
            {
                "^LZ": [
                    {"date": d, "value": v}
                    for d, v in [("2026-01-30", 1), ("2026-02-27", 1.1), ("2026-03-18", 2)]
                ]
            }
        )
    )
    observed = load_portfolio_monthly_returns(file)
    assert observed.to_dict() == pytest.approx({"2026-02": 0.1})


@pytest.mark.parametrize("feb", [[], [{"date": "2026-02-25", "value": 2}]])
def test_interior_month_end_required_for_monthly_attribution(tmp_path, feb):
    file = tmp_path / "levels.json"
    rows = [{"date": "2026-01-30", "value": 1}, *feb, {"date": "2026-03-31", "value": 3}]
    file.write_text(json.dumps({"^LZ": rows}))
    with pytest.raises(ValueError, match="month-end"):
        load_portfolio_monthly_returns(file)


def test_missing_interior_factor_month_must_not_compress_hac_time():
    months = pd.period_range("2024-01", periods=12, freq="M").astype(str)
    factors = pd.DataFrame({"MKT": np.arange(12), "RF": 0.0}, index=months)
    port = factors["MKT"].copy()
    with pytest.raises(ValueError, match="interior"):
        analyze_portfolio_factors(port, factors.drop(months[3]), "A", "USA")


def test_as_of_excludes_even_invalid_later_months(tmp_path):
    from datetime import date

    path = tmp_path / "performance.json"
    points = [{"date": d, "value": v} for d, v in [("2026-01-30", 1), ("2026-02-27", 1.1)]]
    path.write_text(json.dumps({"^LZ": points + [{"date": "2026-03-31", "value": -1}]}))
    prior = load_portfolio_monthly_returns(path, as_of=date(2026, 2, 28))
    with pytest.raises(ValueError, match="in scope"):
        load_portfolio_monthly_returns(path, as_of=date(2026, 1, 1))
    path.write_text(json.dumps({"^LZ": points}))
    pd.testing.assert_series_equal(prior, load_portfolio_monthly_returns(path))


@pytest.mark.parametrize("flag", ["carried", "provisional"])
@pytest.mark.parametrize("key", ["^GSPC", "^LZ"])
def test_monthly_return_rejects_unobserved_close_even_after_weekend(tmp_path, key, flag):
    path = tmp_path / "perf.json"
    rows = [
        {"date": "2024-01-31", "value": 100},
        {"date": "2024-02-29", "value": 120},
        {"date": "2024-03-28", "value": 125},
        {"date": "2024-03-31", "value": 125},
        {"date": "2024-04-30", "value": 130},
    ]
    for i in (1, 2):
        bad = [dict(p) for p in rows]
        bad[i][flag] = True
        path.write_text(json.dumps({key: bad}))
        with pytest.raises(ValueError, match="month-end"):
            load_portfolio_monthly_returns(path, key)


def test_monthly_index_uses_observed_us_close_and_ignores_closed_day_print(tmp_path):
    path = tmp_path / "perf.json"
    rows = [
        {"date": "2024-02-29", "value": 100},
        {"date": "2024-03-28", "value": 125},
        {"date": "2024-03-31", "value": 300},
        {"date": "2024-04-30", "value": 150},
    ]
    path.write_text(json.dumps({"^IXIC": rows}))
    assert load_portfolio_monthly_returns(path, "^IXIC").to_dict() == pytest.approx(
        {"2024-03": 0.25, "2024-04": 0.20}
    )
    path.write_text(json.dumps({"^IXIC": [rows[0], *rows[2:]]}))
    with pytest.raises(ValueError, match="month-end"):
        load_portfolio_monthly_returns(path, "^IXIC")


@pytest.mark.parametrize("spread", [1e-3, 1e-9, 1e-11])
def test_factor_uncertainty_matches_orthogonalized_reference(spread):
    rng = np.random.default_rng(138)
    n = 96
    a = rng.normal(0, 0.04, n)
    b = a + rng.normal(0, spread, n)
    y = 0.003 + 0.5 * a + rng.normal(0, 0.02, n)

    # In the well-scaled basis [1, b, (a-b)/spread], the last coefficient
    # is spread times the original A coefficient, with the same t-statistic.
    z = np.column_stack((np.ones(n), b, (a - b) / spread))
    coef = np.linalg.lstsq(z, y, rcond=None)[0]
    resid = y - z @ coef
    influence = np.linalg.solve(z.T @ z, z.T)[2]
    scores = influence * resid
    lags = 3
    bartlett = np.maximum(0, 1 - np.abs(np.subtract.outer(np.arange(n), np.arange(n))) / (lags + 1))
    hac_se = np.sqrt(scores @ bartlett @ scores * n / (n - 3))
    sigma = np.linalg.norm(resid) / np.sqrt(n - 3)
    result = run_factor_regression(y, np.column_stack((a, b)), ["A", "B"])
    assert result["hac_lags"] == lags
    assert result["resid_vol_annual"] == pytest.approx(sigma * np.sqrt(12), rel=1e-6)
    assert result["betas"]["A"]["t_hac"] == pytest.approx(coef[2] / hac_se, abs=1e-5)
    assert result["betas"]["A"]["t_ols"] == pytest.approx(
        coef[2] / (np.linalg.norm(influence) * sigma), abs=1e-5
    )


def test_hac_recovers_from_unreliable_normal_equations_inverse():
    from scripts.analysis.factor_attribution import _newey_west_se

    design = np.column_stack((np.ones(6), np.arange(6)))
    resid = np.array([0.01, -0.02, 0.01] * 2)
    expected = np.linalg.norm(np.linalg.pinv(design) * resid, axis=1) * np.sqrt(6 / 4)
    for inverse in (np.linalg.inv(design.T @ design), np.zeros((2, 2))):
        assert _newey_west_se(design, resid, inverse, lag_count=0) == pytest.approx(expected)


def test_appending_partial_daily_series_preserves_monthly_portfolio_labels(tmp_path):
    path = tmp_path / "perf.json"
    rows = [
        {"date": "2024-02-29", "value": 100},
        {"date": "2024-03-31", "value": 125},
        {"date": "2024-04-01", "value": 110},
    ]
    path.write_text(json.dumps({"^LZ": rows}))
    assert load_portfolio_monthly_returns(path).to_dict() == pytest.approx({"2024-03": 0.25})
