"""Tests for scripts.data.fetch_rf_rates."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts.data import fetch_rf_rates as fr


def test_extract_close_series_handles_multiindex_and_clips_negative() -> None:
    idx = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]).tz_localize("UTC")
    cols = pd.MultiIndex.from_tuples([("Close", "^IRX"), ("Open", "^IRX")])
    raw = pd.DataFrame([[4.25, 4.20], [-0.10, 0.0], [4.30, 4.28]], index=idx, columns=cols)

    out = fr._extract_close_series(raw, "^IRX")
    assert len(out) == 3
    assert getattr(out.index, "tz", None) is None
    assert out.iloc[0] == 0.0425
    assert out.iloc[1] == 0.0
    assert out.iloc[2] == 0.043


def test_fetch_rf_rates_merges_and_preserves_cache_on_empty(tmp_path: Path) -> None:
    csv_path = tmp_path / "rf_daily_rates.csv"
    first = pd.DataFrame(
        {"Close": [4.0, 4.1]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
    )
    with patch("yfinance.download", return_value=first):
        res1 = fr.fetch_rf_rates(output_path=csv_path, start_date="2024-01-01")
    assert res1 is not None
    assert len(res1) == 2

    # Subsequent update merges overlap + new row
    second = pd.DataFrame(
        {"Close": [4.15, 4.20]},
        index=pd.to_datetime(["2024-01-03", "2024-01-04"]),
    )
    with patch("yfinance.download", return_value=second):
        res2 = fr.fetch_rf_rates(output_path=csv_path, start_date="2024-01-01")
    assert res2 is not None
    assert len(res2) == 3
    assert abs(float(res2.iloc[1]["rf_annual"]) - 0.0415) < 1e-9
    assert abs(float(res2.iloc[2]["rf_annual"]) - 0.0420) < 1e-9

    # Empty download preserves cached file
    with patch("yfinance.download", return_value=pd.DataFrame()):
        res3 = fr.fetch_rf_rates(output_path=csv_path, start_date="2024-01-01")
    assert res3 is not None
    assert len(res3) == 3


def test_script_runs_directly_without_pythonpath(tmp_path: Path) -> None:
    """Running `python scripts/data/fetch_rf_rates.py` must resolve `scripts.*` imports."""
    script_path = Path(fr.__file__).resolve()
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    code = "\n".join(
        [
            "import runpy, sys",
            "from unittest.mock import patch",
            "import pandas as pd",
            f"sys.path[0] = {str(script_path.parent)!r}",
            "with patch('yfinance.download', return_value=pd.DataFrame()):",
            f"    runpy.run_path({str(script_path)!r}, run_name='__main__')",
        ]
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
