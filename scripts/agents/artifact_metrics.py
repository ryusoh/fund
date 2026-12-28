"""Measure CI outputs in the test job. Only bounded numbers cross into reports."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def coverage(path: str) -> str:
    with TemporaryDirectory() as directory:
        output = Path(directory) / "diff.json"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "diff_cover.diff_cover_tool",
                path,
                "--compare-branch",
                "origin/main",
                "--format",
                f"json:{output}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=45,
        )
        stats = json.loads(output.read_text())
    total = stats["total_num_lines"]
    return str(round(10000 * (total - stats["total_num_violations"]) / total)) if total else "na"


def returns() -> str:
    import pandas as pd

    from scripts.twrr.step06_compute_twrr import compute_twrr

    values = pd.Series([100.0, 150.0, 100.0, 110.0])
    flows = pd.Series([0.0, -50.0, 50.0, 0.0])
    factors = compute_twrr(values, flows).pct_change().iloc[1:]
    return "_".join(str(round(value * 10000)) for value in factors)


def metrics() -> str:
    return f"{coverage('coverage/lcov.info')}_{coverage('scratch/coverage.xml')}_{returns()}"


if __name__ == "__main__":
    print(metrics())
