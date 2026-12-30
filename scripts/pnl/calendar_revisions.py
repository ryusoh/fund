"""Compare an archived calendar CSV with the current closed ledger. Emit private CSV."""

from __future__ import annotations

import argparse
import csv
import sys
from decimal import Decimal
from pathlib import Path
from typing import TextIO

CURRENT = Path(__file__).resolve().parents[2] / "data" / "historical_portfolio_values.csv"


def rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as source:
        result = {}
        for row in csv.DictReader(source):
            day = row["date"]
            if day in result:
                raise ValueError(f"Duplicate calendar date {day}")
            result[day] = row
    return result


def compare(old: Path, new: Path, reason: str, output: TextIO) -> None:
    before, after = rows(old), rows(new)
    writer = csv.writer(output)
    writer.writerow(["date", "field", "before", "after", "change", "reason"])
    for day in sorted(before.keys() | after.keys()):
        original = before.get(day, {})
        revised = after.get(day, {})
        for field in sorted((original.keys() | revised.keys()) - {"date"}):
            a, b = original.get(field), revised.get(field)
            if a == b:
                continue
            delta = Decimal(b) - Decimal(a) if a and b else None
            if delta != 0:
                writer.writerow([day, field, a, b, delta, reason])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--current", type=Path, default=CURRENT)
    parser.add_argument("--reason", required=True)
    args = parser.parse_args()
    compare(args.previous, args.current, args.reason, sys.stdout)
