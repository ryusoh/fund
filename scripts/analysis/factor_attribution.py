#!/usr/bin/env python3
"""Offline Buffett's Alpha (Frazzini-Kabiller-Pedersen) multi-factor attribution CLI."""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.utils.market_sessions import (  # noqa: E402
    US_PRICE_INDICES,
    session_on_or_after,
    session_on_or_before,
)
from scripts.utils.sharpe_stats import compute_probabilistic_sharpe  # noqa: E402

DEFAULT_PERF_PATH = ROOT / "data" / "output" / "performance_series.json"
DEFAULT_CACHE_DIR = ROOT / ".agents" / "state" / "factors"

KF_FF5_URL = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
    "F-F_Research_Data_5_Factors_2x3_CSV.zip"
)
KF_MOM_URL = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/" "F-F_Momentum_Factor_CSV.zip"
)
AQR_BAB_URL = (
    "https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/"
    "Betting-Against-Beta-Equity-Factors-Monthly.xlsx"
)
AQR_QMJ_URL = (
    "https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/"
    "Quality-Minus-Junk-Factors-Monthly.xlsx"
)

FACTOR_MODELS: dict[str, list[str]] = {
    "CAPM": ["MKT"],
    "Carhart-4": ["MKT", "SMB", "HML", "UMD"],
    "FF5+Mom": ["MKT", "SMB", "HML", "RMW", "CMA", "UMD"],
    "Buffett-6 (FKP)": ["MKT", "SMB", "HML", "UMD", "BAB", "QMJ"],
}

CANONICAL_FACTOR_COLS = ["MKT", "SMB", "HML", "RMW", "CMA", "UMD", "BAB", "QMJ", "RF"]
_XLSX_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_EXCEL_EPOCH = date(1899, 12, 30)
_YYYYMM_RE = re.compile(r"^\d{6}$")


def parse_ken_french_csv(raw_text: str, rename_map: dict[str, str] | None = None) -> pd.DataFrame:
    """Parse a Ken French monthly CSV file (percent returns -> decimal, indexed by YYYY-MM)."""
    lines = raw_text.splitlines()
    header_idx: int | None = None
    headers: list[str] = []

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or "," not in stripped:
            continue
        parts = [p.strip() for p in stripped.split(",")]
        if len(parts) >= 2 and parts[0] == "" and any(p in {"Mkt-RF", "Mom"} for p in parts[1:]):
            header_idx = idx
            headers = parts[1:]
            break

    if header_idx is None:
        raise ValueError("Ken French CSV header row not found")

    records: dict[str, list[float]] = {}
    for line in lines[header_idx + 1 :]:
        stripped = line.strip()
        if not stripped or "Annual Factors" in stripped:
            break
        parts = [p.strip() for p in stripped.split(",")]
        ym = parts[0]
        if not _YYYYMM_RE.match(ym):
            continue
        month_key = f"{ym[:4]}-{ym[4:6]}"
        vals: list[float] = []
        for raw_val in parts[1 : 1 + len(headers)]:
            try:
                num = float(raw_val)
            except ValueError:
                num = float("nan")
            vals.append(float("nan") if num <= -99.0 else num / 100.0)
        records[month_key] = vals

    if not records:
        raise ValueError("Ken French CSV contained no monthly observations")

    df = pd.DataFrame.from_dict(records, orient="index", columns=headers)
    df.index.name = "month"
    if rename_map:
        df = df.rename(columns=rename_map)
    return df.sort_index()


def _read_xlsx_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    out: list[str] = []
    for si in root.findall("m:si", _XLSX_NS):
        out.append("".join(t.text or "" for t in si.findall(".//m:t", _XLSX_NS)))
    return out


def _cell_value(cell: Any, shared_strings: list[str]) -> str:
    v_elem = cell.find("m:v", _XLSX_NS)
    if v_elem is None or v_elem.text is None:
        return ""
    val = str(v_elem.text).strip()
    if cell.attrib.get("t", "") == "s" and val.isdigit():
        idx = int(val)
        return shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
    return val


def _parse_aqr_month(raw_date: str) -> str | None:
    text = raw_date.strip()
    if not text:
        return None
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", text)
    if m:
        month, _, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= month <= 12:
            return f"{year:04d}-{month:02d}"
    m_iso = re.match(r"^(\d{4})-(\d{2})-\d{2}$", text)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}"
    try:
        serial = float(text)
    except ValueError:
        return None
    if 1000.0 < serial < 100000.0:
        dt = _EXCEL_EPOCH + timedelta(days=int(round(serial)))
        return f"{dt.year:04d}-{dt.month:02d}"
    return None


def _extract_row_cells(row: Any, shared_strings: list[str]) -> dict[str, str]:
    cells: dict[str, str] = {}
    for cell in row.findall("m:c", _XLSX_NS):
        ref = cell.attrib.get("r", "")
        col = "".join(ch for ch in ref if ch.isalpha())
        if col:
            cells[col] = _cell_value(cell, shared_strings)
    return cells


def parse_aqr_xlsx(raw_bytes: bytes, region: str = "USA", factor_name: str = "BAB") -> pd.Series:
    """Parse an AQR monthly factor XLSX workbook for the requested region column."""
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        shared_strings = _read_xlsx_shared_strings(zf)
        ws_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))

    rows = ws_root.findall(".//m:sheetData/m:row", _XLSX_NS)
    date_col = ""
    target_col = ""
    header_pos = -1
    region_lower = region.strip().lower()

    for idx, row in enumerate(rows[:40]):
        cells = _extract_row_cells(row, shared_strings)
        found_date = next((c for c, val in cells.items() if val.strip().upper() == "DATE"), "")
        found_region = next(
            (c for c, val in cells.items() if val.strip().lower() == region_lower), ""
        )
        if found_date and found_region:
            date_col = found_date
            target_col = found_region
            header_pos = idx
            break

    if header_pos < 0:
        raise ValueError(f"Could not find DATE and {region!r} columns in AQR XLSX")

    data: dict[str, float] = {}
    for row in rows[header_pos + 1 :]:
        cells = _extract_row_cells(row, shared_strings)
        month_key = _parse_aqr_month(cells.get(date_col, ""))
        raw_val = cells.get(target_col, "").strip()
        if not month_key or not raw_val:
            continue
        try:
            val = float(raw_val)
        except ValueError:
            continue
        if math.isfinite(val):
            data[month_key] = val

    if not data:
        raise ValueError(f"No monthly values parsed for AQR {factor_name} ({region})")

    series = pd.Series(data, name=factor_name, dtype=float).sort_index()
    series.index.name = "month"
    return series


def load_portfolio_monthly_returns(
    perf_path: Path, series_key: str = "^LZ", *, as_of: date | None = None
) -> pd.Series:
    """Compute month-end total returns (decimal) for a series in performance_series.json."""
    payload = json.loads(perf_path.read_text(encoding="utf-8"))
    if series_key not in payload:
        available = ", ".join(sorted(payload.keys()))
        raise KeyError(f"Series {series_key!r} not found in {perf_path} (available: {available})")

    points = payload[series_key]
    df = pd.DataFrame(points)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    if as_of:
        df = df.loc[: pd.Timestamp(as_of)]
    if df.empty:
        raise ValueError("No portfolio dates in scope")
    if not df.index.is_unique:
        raise ValueError("Duplicate portfolio dates")
    # A missing month-end must not splice partial and multi-month returns into the HAC sample.
    endings = df.groupby(df.index.to_period("M")).tail(1)
    complete = [
        session_on_or_after(stamp.date() + timedelta(days=1)).month != stamp.month
        for stamp in endings.index
    ]
    if not all(complete[:-1]):
        raise ValueError("Missing month-end portfolio close")
    endings = endings.loc[complete]
    # The daily US series can include weekend copies after the last scheduled close.
    # Monthly portfolio exports also support calendar month-end labels.
    if series_key in US_PRICE_INDICES or series_key == "^LZ":
        monthly_labels = df.index[
            df.index.is_month_end & ~df.index.to_period("M").duplicated(keep=False)
        ]
        closes = [
            (
                stamp.date()
                if series_key == "^LZ" and stamp in monthly_labels
                else session_on_or_before(stamp.date())
            )
            for stamp in endings.index
        ]
        endings = df.reindex(pd.DatetimeIndex(closes))
    for flag in ("carried", "provisional"):
        if flag in endings and endings[flag].eq(True).any():
            raise ValueError("Unobserved month-end portfolio close")
    levels = endings["value"].resample("ME").last()
    if not np.isfinite(levels).all() or (levels <= 0).any():
        raise ValueError("Missing or invalid month-end portfolio value")
    monthly = levels.pct_change(fill_method=None).dropna()
    monthly.index = pd.Index([idx.strftime("%Y-%m") for idx in monthly.index], name="month")
    monthly.name = series_key
    return monthly


def _download_bytes(url: str) -> bytes:
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return resp.content


def _extract_first_zip_text(raw_bytes: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        fname = zf.namelist()[0]
        return zf.read(fname).decode("utf-8", errors="replace")


def load_or_fetch_factors(
    cache_dir: Path,
    region: str = "USA",
    refresh: bool = False,
    offline: bool = False,
    factors_csv: Path | None = None,
) -> pd.DataFrame:
    """Load merged monthly factors from CSV override, local cache, or Ken French + AQR."""
    if factors_csv is not None:
        df = pd.read_csv(factors_csv, dtype={"month": str}).set_index("month").sort_index()
        return df

    slug = re.sub(r"[^a-z0-9]+", "_", region.strip().lower()).strip("_")
    cache_path = cache_dir / f"factors_{slug}.csv"

    if cache_path.is_file() and not refresh:
        return pd.read_csv(cache_path, dtype={"month": str}).set_index("month").sort_index()

    if offline:
        raise FileNotFoundError(
            f"Cached factor data not found at {cache_path}. "
            "Run without --offline to download and cache factor data."
        )

    ff5_text = _extract_first_zip_text(_download_bytes(KF_FF5_URL))
    mom_text = _extract_first_zip_text(_download_bytes(KF_MOM_URL))
    bab_bytes = _download_bytes(AQR_BAB_URL)
    qmj_bytes = _download_bytes(AQR_QMJ_URL)

    ff5 = parse_ken_french_csv(ff5_text, rename_map={"Mkt-RF": "MKT"})
    mom = parse_ken_french_csv(mom_text, rename_map={"Mom": "UMD"})
    bab = parse_aqr_xlsx(bab_bytes, region=region, factor_name="BAB")
    qmj = parse_aqr_xlsx(qmj_bytes, region=region, factor_name="QMJ")

    merged = ff5.join(mom, how="outer").join(bab, how="outer").join(qmj, how="outer")
    merged.index.name = "month"
    merged = merged.sort_index()

    cache_dir.mkdir(parents=True, exist_ok=True)
    merged.to_csv(cache_path, index_label="month")
    return merged


def _bandwidth(n: int) -> int:
    return min(max(1, int(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))), max(1, n - 2))


def alpha_interval(annual: float, se: float, family_size: int = 1) -> list[float]:
    """Normal-approximation two-sided 95% interval, optionally Bonferroni adjusted."""
    width = NormalDist().inv_cdf(1 - 0.025 / family_size) * se
    return [annual - width, annual + width]


def _newey_west_se(
    X: np.ndarray, resid: np.ndarray, xtx_inv: np.ndarray, *, lag_count: int | None = None
) -> np.ndarray:
    """Reuse a supplied inverse only when its influence weights form a left inverse."""
    weights = X @ xtx_inv
    if not np.allclose(weights.T @ X, np.eye(X.shape[1]), rtol=1e-9, atol=1e-9):
        weights = np.linalg.pinv(X).T
    return _hac_errors(weights, resid, lag_count)


def _hac_errors(weights: np.ndarray, resid: np.ndarray, lag_count: int | None = None) -> np.ndarray:
    """Accumulate the Bartlett covariance directly in coefficient space."""
    n, k_plus_1 = weights.shape
    dof = n - k_plus_1
    scores = weights * resid[:, None]
    meat = scores.T @ scores
    max_lag = _bandwidth(n) if lag_count is None else min(lag_count, n - 2)
    for lag in range(1, max_lag + 1):
        weight = 1.0 - lag / (max_lag + 1.0)
        gamma = scores[lag:].T @ scores[:-lag]
        meat = meat + weight * (gamma + gamma.T)
    cov_hac = (n / dof) * meat
    return np.asarray(np.sqrt(np.maximum(np.diag(cov_hac), 0.0)), dtype=float)


def _safe_t_stat(coef: float, se: float) -> float:
    if se <= 0.0 or not math.isfinite(se):
        return 0.0
    return float(coef / se)


def _validate_design_rank(
    X: np.ndarray,
    F: np.ndarray,
    factor_names: list[str],
) -> None:
    """Reject constant or collinear factor columns before fitting the model."""
    rank = int(np.linalg.matrix_rank(X))
    if rank >= X.shape[1]:
        return
    const_cols = [
        name for idx, name in enumerate(factor_names) if float(np.ptp(F[:, idx])) <= 1e-12
    ]
    if const_cols:
        raise ValueError(
            "Degenerate factor design matrix (constant/zero-variance columns: "
            + ", ".join(const_cols)
            + ")"
        )
    raise ValueError(
        f"Collinear factor design matrix (rank {rank} < {X.shape[1]} for factors "
        + ", ".join(factor_names)
        + ")"
    )


def run_factor_regression(
    excess_returns: np.ndarray,
    factor_matrix: np.ndarray,
    factor_names: list[str],
) -> dict[str, Any]:
    """Run OLS with classical and Newey-West HAC standard errors on monthly excess returns."""
    y = np.asarray(excess_returns, dtype=float)
    F = np.asarray(factor_matrix, dtype=float)
    if F.ndim == 1:
        F = F[:, None]
    n, k = F.shape
    if y.shape != (n,):
        raise ValueError(f"Mismatched dimensions: y={y.shape}, F={F.shape}")
    if k != len(factor_names):
        raise ValueError(f"Expected {len(factor_names)} factor columns, got {k}")
    if n <= k + 2:
        raise ValueError(f"Insufficient overlapping months ({n}) for {k} factors")

    if not np.isfinite(y).all() or not np.isfinite(F).all():
        raise ValueError("Non-finite factor observations")
    X = np.column_stack([np.ones(n, dtype=float), F])
    _validate_design_rank(X, F, factor_names)
    # SVD on X avoids squaring the design condition number in the normal equations.
    weights = np.linalg.pinv(X).T
    coef = weights.T @ y
    resid = y - X @ coef
    dof = n - (k + 1)

    s2 = float(resid @ resid) / dof
    se_ols = np.linalg.norm(weights, axis=0) * math.sqrt(s2)
    se_hac = _hac_errors(weights, resid)

    y_centered = y - float(np.mean(y))
    tss = float(y_centered @ y_centered)
    rss = float(resid @ resid)
    r_squared = 1.0 - rss / tss if tss > 0.0 else 0.0
    adj_r_squared = 1.0 - (1.0 - r_squared) * ((n - 1) / dof)

    alpha_monthly = float(coef[0])
    alpha_annual = 12.0 * alpha_monthly
    resid_vol_annual = float(np.std(resid, ddof=k + 1) * math.sqrt(12.0))
    appraisal_ratio = alpha_annual / resid_vol_annual if resid_vol_annual > 1e-12 else 0.0

    betas: dict[str, dict[str, float]] = {}
    for idx, name in enumerate(factor_names, start=1):
        betas[name] = {
            "beta": float(coef[idx]),
            "t_ols": _safe_t_stat(float(coef[idx]), float(se_ols[idx])),
            "t_hac": _safe_t_stat(float(coef[idx]), float(se_hac[idx])),
        }

    return {
        "n_months": n,
        "alpha_monthly": alpha_monthly,
        "alpha_annual": alpha_annual,
        "hac_lags": _bandwidth(n),
        "alpha_se_annual_hac": 12.0 * float(se_hac[0]),
        "alpha_ci95_hac": alpha_interval(alpha_annual, 12.0 * float(se_hac[0])),
        "alpha_t_ols": _safe_t_stat(alpha_monthly, float(se_ols[0])),
        "alpha_t_hac": _safe_t_stat(alpha_monthly, float(se_hac[0])),
        "betas": betas,
        "r_squared": float(r_squared),
        "adj_r_squared": float(adj_r_squared),
        "resid_vol_annual": resid_vol_annual,
        "appraisal_ratio": float(appraisal_ratio),
    }


def analyze_portfolio_factors(
    portfolio_monthly: pd.Series,
    factors_df: pd.DataFrame,
    series_key: str,
    region: str,
) -> dict[str, Any]:
    """Align portfolio monthly returns with factor table and fit all attribution models."""
    if not factors_df.index.is_unique or not portfolio_monthly.index.is_unique:
        raise ValueError("Duplicate return or factor months")
    models = {name: cols for name, cols in FACTOR_MODELS.items() if set(cols) <= set(factors_df)}
    needed = sorted({key for cols in models.values() for key in cols})
    joined = factors_df.join(portfolio_monthly.rename("PORT"), how="inner").sort_index()
    joined = joined.dropna(subset=["PORT", "RF", *needed])
    if len(joined) < 6:
        raise ValueError(
            f"Insufficient overlapping months ({len(joined)}) between {series_key} and factors"
        )
    if len(pd.period_range(joined.index[0], joined.index[-1], freq="M")) != len(joined):
        raise ValueError("Missing interior return or factor month")

    port_excess = joined["PORT"] - joined["RF"]
    mean_excess_ann = float(port_excess.mean()) * 12.0
    vol_excess_ann = float(port_excess.std(ddof=1)) * math.sqrt(12.0)
    sharpe_monthly = mean_excess_ann / vol_excess_ann if vol_excess_ann > 1e-12 else 0.0
    psr_stats = compute_probabilistic_sharpe(
        port_excess.tolist(), benchmark_sr_annual=0.0, periods_per_year=12.0
    )

    models_out: dict[str, dict[str, Any]] = {}
    for model_name, cols in models.items():
        sub = joined[["PORT", "RF", *cols]]
        if len(sub) <= len(cols) + 2:
            continue
        y = (sub["PORT"] - sub["RF"]).to_numpy(dtype=float)
        F = sub[cols].to_numpy(dtype=float)
        res = run_factor_regression(y, F, cols)
        res["start_month"] = str(sub.index.min())
        res["end_month"] = str(sub.index.max())
        res["alpha_ci95_family"] = alpha_interval(
            res["alpha_annual"], res["alpha_se_annual_hac"], len(FACTOR_MODELS)
        )
        models_out[model_name] = res

    if not models_out:
        raise ValueError("No factor model had sufficient overlapping observations")

    return {
        "series": series_key,
        "region": region,
        "start_month": str(joined.index.min()),
        "end_month": str(joined.index.max()),
        "n_months": int(len(joined)),
        "excess_return_annual": mean_excess_ann,
        "excess_vol_annual": vol_excess_ann,
        "sharpe_monthly": sharpe_monthly,
        "sharpe_t_stat": psr_stats["sharpe_t_stat"],
        "psr_zero": psr_stats["psr"],
        "skewness": psr_stats["skewness"],
        "kurtosis": psr_stats["kurtosis"],
        "models": models_out,
    }


def format_attribution_report(report: dict[str, Any]) -> str:
    """Format a compact plain-text terminal report for factor attribution results."""
    psr_val = report.get("psr_zero")
    t_val = report.get("sharpe_t_stat")
    psr_bit = (
        f" | PSR(>0)={float(psr_val):.1%} (t={float(t_val):.2f})"
        if isinstance(psr_val, (int, float)) and isinstance(t_val, (int, float))
        else ""
    )
    lines = [
        f"Buffett's Alpha Factor Attribution — {report['series']} ({report['region']} factors)",
        (
            f"Sample: {report['start_month']} to {report['end_month']} "
            f"(N={report['n_months']} months) | "
            f"Monthly Excess Return={report['excess_return_annual']:+.2%}/yr, "
            f"Vol={report['excess_vol_annual']:.2%}/yr, "
            f"Sharpe={report['sharpe_monthly']:.3f}{psr_bit}"
        ),
        "",
        "Model             N  Alpha/yr (t_HAC)   MKT(t)    SMB(t)    HML(t)    UMD(t)    BAB(t)    QMJ(t)    R2   AdjR2    IR",
        "-" * 116,
    ]
    for model_name, res in report["models"].items():
        betas = res["betas"]
        cols = ["MKT", "SMB", "HML", "UMD", "BAB", "QMJ"]
        beta_cells = []
        for col in cols:
            if col in betas:
                b = betas[col]
                beta_cells.append(f"{b['beta']:+5.2f}({b['t_hac']:+.1f})")
            else:
                beta_cells.append("     -   ")
        lines.append(
            f"{model_name:<16s} {res['n_months']:>2d} "
            f"{res['alpha_annual']:>+6.2%}({res['alpha_t_hac']:>+5.2f})  "
            + " ".join(f"{c:>9s}" for c in beta_cells)
            + f" {res['r_squared']:>5.2f} {res['adj_r_squared']:>7.2f} {res['appraisal_ratio']:>+5.2f}"
        )
    lines.append("95% annual alpha intervals (Newey-West, common months, Bonferroni across models)")
    for name, item in report["models"].items():
        low, high = item["alpha_ci95_family"]
        lines.append(f"{name:<16s} {low:+.2%} to {high:+.2%}  (lag {item['hac_lags']})")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(description="Run FKP / Fama-French / AQR factor attribution.")
    parser.add_argument("--series", default="^LZ", help="Series key in performance_series.json")
    parser.add_argument(
        "--region",
        default="USA",
        choices=["USA", "Global"],
        help="AQR factor geography (default: USA)",
    )
    parser.add_argument("--perf-path", type=Path, default=DEFAULT_PERF_PATH)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--factors-csv", type=Path, default=None)
    parser.add_argument("--refresh", action="store_true", help="Re-download factor files")
    parser.add_argument("--offline", action="store_true", help="Require local cache only")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    try:
        portfolio_monthly = load_portfolio_monthly_returns(args.perf_path, series_key=args.series)
        factors_df = load_or_fetch_factors(
            cache_dir=args.cache_dir,
            region=args.region,
            refresh=args.refresh,
            offline=args.offline,
            factors_csv=args.factors_csv,
        )
        report = analyze_portfolio_factors(
            portfolio_monthly=portfolio_monthly,
            factors_df=factors_df,
            series_key=args.series,
            region=args.region,
        )
    except (FileNotFoundError, KeyError, ValueError, requests.RequestException) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_attribution_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
