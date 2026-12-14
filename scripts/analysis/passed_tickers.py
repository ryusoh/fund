"""Stage-0 'Too Hard / Passed' research ledger CLI.

Maintains git-tracked ``data/analysis/passed_tickers.jsonl`` (zero private Anki
or session fields) so fast-kill business/moat rejections are recorded with their
kill reason and revisit trigger before spinning up full deep-research fan-outs.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.provenance import scan_forbidden_keys

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PASSED_PATH = ROOT / "data" / "analysis" / "passed_tickers.jsonl"

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]*$")
ALLOWED_CATEGORIES: tuple[str, ...] = (
    "too_hard",
    "weak_moat",
    "bad_economics",
    "governance",
    "better_peer",
    "valuation",
)
REQUIRED_FIELDS: tuple[str, ...] = (
    "date",
    "ticker",
    "category",
    "reason",
    "source_ref",
)


def validate_passed_record(obj: Any, line_no: int = 1) -> list[str]:
    """Validate one parsed passed-ticker JSON object and return error strings."""
    if not isinstance(obj, dict):
        return [f"line {line_no}: expected JSON object"]

    errors: list[str] = []
    for field in REQUIRED_FIELDS:
        val = obj.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"line {line_no}: missing or empty '{field}'")

    date_val = str(obj.get("date") or "")
    if date_val and not ISO_DATE_RE.match(date_val):
        errors.append(f"line {line_no}: invalid ISO date {date_val!r}")

    ticker_val = str(obj.get("ticker") or "")
    if ticker_val and not TICKER_RE.match(ticker_val):
        errors.append(f"line {line_no}: invalid uppercase ticker {ticker_val!r}")

    category_val = str(obj.get("category") or "")
    if category_val and category_val not in ALLOWED_CATEGORIES:
        errors.append(
            f"line {line_no}: invalid category {category_val!r} "
            f"(allowed: {', '.join(ALLOWED_CATEGORIES)})"
        )

    revisit = obj.get("revisit_trigger")
    if revisit is not None and (not isinstance(revisit, str) or not revisit.strip()):
        errors.append(f"line {line_no}: revisit_trigger must be a non-empty string or null")

    valid_to = obj.get("valid_to")
    if valid_to is not None and (not isinstance(valid_to, str) or not ISO_DATE_RE.match(valid_to)):
        errors.append(f"line {line_no}: invalid valid_to {valid_to!r}")

    for hit in scan_forbidden_keys(obj):
        errors.append(f"line {line_no}: {hit}")
    return errors


def validate_passed_file(path: Path = DEFAULT_PASSED_PATH) -> list[str]:
    """Validate strict JSONL syntax, trailing newline, and record contracts."""
    if not path.is_file():
        return []
    raw = path.read_text(encoding="utf-8")
    if not raw:
        return []
    if not raw.endswith("\n"):
        return [f"{path.name}: must end with a trailing newline"]

    errors: list[str] = []
    for idx, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            errors.append(f"{path.name}:{idx}: blank line not allowed in JSONL")
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{idx}: invalid JSON ({exc})")
            continue
        for err in validate_passed_record(obj, line_no=idx):
            errors.append(f"{path.name}: {err}")
    return errors


def load_passed_tickers(
    path: Path = DEFAULT_PASSED_PATH,
    *,
    ticker: str | None = None,
    category: str | None = None,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    """Load passed-ticker records filtered by ticker, category, and valid_to."""
    if not path.is_file():
        return []

    target_ticker = ticker.strip().upper() if ticker else None
    target_category = category.strip().lower() if category else None

    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if active_only and obj.get("valid_to") is not None:
            continue
        rec_ticker = str(obj.get("ticker") or "").strip().upper()
        if target_ticker is not None and rec_ticker != target_ticker:
            continue
        rec_category = str(obj.get("category") or "").strip().lower()
        if target_category is not None and rec_category != target_category:
            continue
        rows.append(obj)

    rows.sort(key=lambda r: (str(r.get("date") or ""), str(r.get("ticker") or "")), reverse=True)
    return rows


def record_passed_ticker(
    path: Path = DEFAULT_PASSED_PATH,
    *,
    date_str: str,
    ticker: str,
    category: str,
    reason: str,
    source_ref: str,
    revisit_trigger: str | None = None,
    valid_to: str | None = None,
) -> dict[str, Any]:
    """Validate and append one Stage-0 passed-ticker record to passed_tickers.jsonl."""
    entry: dict[str, Any] = {
        "date": date_str.strip(),
        "ticker": ticker.strip().upper(),
        "category": category.strip().lower(),
        "reason": reason.strip(),
        "source_ref": source_ref.strip(),
        "revisit_trigger": (
            revisit_trigger.strip()
            if isinstance(revisit_trigger, str) and revisit_trigger.strip()
            else None
        ),
        "valid_to": valid_to.strip() if isinstance(valid_to, str) and valid_to.strip() else None,
    }
    errors = validate_passed_record(entry, line_no=1)
    if errors:
        raise ValueError("; ".join(errors))

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def format_passed_tickers(records: list[dict[str, Any]], *, ticker: str | None = None) -> str:
    """Format loaded passed-ticker records for terminal / agent consumption."""
    scope = ticker.strip().upper() if ticker else "ALL"
    if not records:
        return f"=== Passed Tickers [{scope}] : 0 active entries ===\n"

    lines = [f"=== Passed Tickers [{scope}] ({len(records)} matched) ==="]
    for item in records:
        superseded = f" [superseded {item['valid_to']}]" if item.get("valid_to") else ""
        revisit = f" | Revisit: {item['revisit_trigger']}" if item.get("revisit_trigger") else ""
        lines.append(
            f"- [{item['date']}] {item['ticker']} ({item['category']}){superseded}: "
            f"{item['reason']}{revisit} [ref: {item['source_ref']}]"
        )
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")

    show_p = sub.add_parser("show", help="Display matching passed-ticker records.")
    show_p.add_argument("--ticker", type=str, default=None)
    show_p.add_argument("--category", type=str, default=None, choices=ALLOWED_CATEGORIES)
    show_p.add_argument("--all", action="store_true", help="Include superseded entries.")
    show_p.add_argument("--path", type=Path, default=DEFAULT_PASSED_PATH)
    show_p.add_argument("--json", action="store_true")

    rec_p = sub.add_parser("record", help="Append a Stage-0 passed/too-hard ticker entry.")
    rec_p.add_argument("--date", required=True, type=str)
    rec_p.add_argument("--ticker", required=True, type=str)
    rec_p.add_argument("--category", required=True, type=str, choices=ALLOWED_CATEGORIES)
    rec_p.add_argument("--reason", required=True, type=str)
    rec_p.add_argument("--source-ref", required=True, type=str)
    rec_p.add_argument("--revisit-trigger", type=str, default=None)
    rec_p.add_argument("--path", type=Path, default=DEFAULT_PASSED_PATH)

    ver_p = sub.add_parser("verify", help="Validate passed_tickers.jsonl schema and privacy.")
    ver_p.add_argument("--path", type=Path, default=DEFAULT_PASSED_PATH)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Stage-0 passed-ticker ledger."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list or args_list[0].startswith("-"):
        args_list = ["show", *args_list]
    args = _build_parser().parse_args(args_list)

    if args.command == "verify":
        errors = validate_passed_file(args.path)
        if errors:
            for err in errors:
                sys.stderr.write(f"ERROR: {err}\n")
            return 1
        print("Passed-tickers ledger verification passed (0 errors).")
        return 0

    if args.command == "record":
        try:
            entry = record_passed_ticker(
                args.path,
                date_str=args.date,
                ticker=args.ticker,
                category=args.category,
                reason=args.reason,
                source_ref=args.source_ref,
                revisit_trigger=args.revisit_trigger,
            )
        except ValueError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 2
        print(json.dumps(entry, indent=2, ensure_ascii=False))
        return 0

    records = load_passed_tickers(
        args.path,
        ticker=args.ticker,
        category=args.category,
        active_only=not args.all,
    )
    if args.json:
        print(json.dumps(records, indent=2, ensure_ascii=False))
    else:
        print(format_passed_tickers(records, ticker=args.ticker), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
