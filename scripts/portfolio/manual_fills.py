"""Bind optional fee and funding defaults to the exact rows written by the holdings CLI."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from scripts.utils import strict_json

FILE = "checkpoints/manual_fills.json"


def _load(data: Path) -> dict[str, str]:
    path = data / FILE
    if not path.exists():
        return {}
    records = strict_json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, dict):
        raise ValueError("Invalid manual fill receipts")
    return records


def _digest(row: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()


def extend(data: Path, work: Path, count: int) -> None:
    """Record only new, ordinary CLI fills. Row numbers distinguish identical partial fills."""
    records = _load(data)
    with (work / "transactions.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream, strict=True))
    for index in range(len(rows) - count, len(rows)):
        key = str(index + 1)
        if key in records:
            raise ValueError(f"Manual fill {key} already recorded")
        records[key] = _digest(rows[index])
    path = work / FILE
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def defaults(ledger: Path, reviewed_rows: int) -> dict[str, int]:
    """Independently count unreported fields without expanding the reviewed legacy allowance."""
    totals = {"missing_fees": 0, "assumed_funding": 0}
    receipts = _load(ledger.parent)
    if not receipts:
        return totals
    with ledger.open(newline="", encoding="utf-8") as stream:
        for number, row in enumerate(csv.DictReader(stream, strict=True), 1):
            if str(number) not in receipts:
                continue
            if (
                number <= reviewed_rows
                or receipts.pop(str(number)) != _digest(row)
                or row["Order Type"] not in ("Buy", "Sell")
                or any(value for key, value in row.items() if key.startswith("Reinvestment "))
            ):
                raise ValueError(f"Manual fill mismatch at data row {number}")
            totals["missing_fees"] += int(not row["Fee"])
            totals["assumed_funding"] += int(not row["Cashflow Type"])
    if receipts:
        raise ValueError("Missing manual fills in transactions.csv")
    return totals
