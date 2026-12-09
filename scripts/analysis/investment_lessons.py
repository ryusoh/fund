"""Cross-ticker investment post-mortem & rulebook ledger CLI.

Maintains git-tracked ``data/analysis/lessons.jsonl`` (zero private Anki data),
validating schema + provenance privacy and surfacing active ticker-specific plus
PORTFOLIO-wide rules at the start of /thesis-update and /deep-research sessions.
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
DEFAULT_LESSONS_PATH = ROOT / "data" / "analysis" / "lessons.jsonl"

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REGIME_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
REQUIRED_FIELDS: tuple[str, ...] = (
    "date",
    "ticker",
    "regime_tag",
    "failure_mode",
    "rule",
    "source_ref",
)


def validate_lesson_record(obj: Any, line_no: int = 1) -> list[str]:
    """Validate one parsed lesson JSON object and return any error strings."""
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

    regime_val = str(obj.get("regime_tag") or "")
    if regime_val and not REGIME_TAG_RE.match(regime_val):
        errors.append(
            f"line {line_no}: invalid regime_tag {regime_val!r} (expected lowercase slug)"
        )

    valid_to = obj.get("valid_to")
    if valid_to is not None and (not isinstance(valid_to, str) or not ISO_DATE_RE.match(valid_to)):
        errors.append(f"line {line_no}: invalid valid_to {valid_to!r}")

    for hit in scan_forbidden_keys(obj):
        errors.append(f"line {line_no}: {hit}")
    return errors


def validate_lessons_file(path: Path = DEFAULT_LESSONS_PATH) -> list[str]:
    """Validate strict JSONL syntax, trailing newline, and record contracts."""
    if not path.is_file():
        return [f"missing lessons file: {path}"]
    raw = path.read_text(encoding="utf-8")
    if not raw.endswith("\n"):
        return [f"{path.name}: must end with a trailing newline"]

    errors: list[str] = []
    lines = raw.splitlines()
    if not lines:
        return [f"{path.name}: must contain at least one lesson or remain valid non-empty JSONL"]

    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            errors.append(f"{path.name}:{idx}: blank line not allowed in JSONL")
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{idx}: invalid JSON ({exc})")
            continue
        for err in validate_lesson_record(obj, line_no=idx):
            errors.append(f"{path.name}: {err}")
    return errors


def load_lessons(
    path: Path = DEFAULT_LESSONS_PATH,
    *,
    ticker: str | None = None,
    regime_tag: str | None = None,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    """Load lessons filtered by ticker (+ PORTFOLIO globals), regime_tag, and valid_to."""
    if not path.is_file():
        return []

    target_ticker = ticker.strip().upper() if ticker else None
    target_regime = regime_tag.strip().lower() if regime_tag else None
    allowed_tickers = {target_ticker, "PORTFOLIO"} if target_ticker else None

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
        if allowed_tickers is not None and rec_ticker not in allowed_tickers:
            continue
        rec_regime = str(obj.get("regime_tag") or "").strip().lower()
        if target_regime is not None and rec_regime != target_regime:
            continue
        rows.append(obj)

    rows.sort(key=lambda r: (str(r.get("date") or ""), str(r.get("ticker") or "")), reverse=True)
    return rows


def record_lesson(
    path: Path = DEFAULT_LESSONS_PATH,
    *,
    date_str: str,
    ticker: str,
    regime_tag: str,
    failure_mode: str,
    rule: str,
    source_ref: str,
    valid_to: str | None = None,
) -> dict[str, Any]:
    """Validate and append one lesson record to lessons.jsonl."""
    entry: dict[str, Any] = {
        "date": date_str.strip(),
        "ticker": ticker.strip().upper(),
        "regime_tag": regime_tag.strip().lower(),
        "failure_mode": failure_mode.strip(),
        "rule": rule.strip(),
        "source_ref": source_ref.strip(),
        "valid_to": valid_to.strip() if isinstance(valid_to, str) and valid_to.strip() else None,
    }
    errors = validate_lesson_record(entry, line_no=1)
    if errors:
        raise ValueError("; ".join(errors))

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def format_lessons(lessons: list[dict[str, Any]], *, ticker: str | None = None) -> str:
    """Format loaded investment lessons for terminal / agent consumption."""
    scope = f"{ticker.upper()} + PORTFOLIO" if ticker else "ALL"
    if not lessons:
        return f"=== Investment Lessons [{scope}] : 0 matching rules ===\n"

    lines = [f"=== Investment Lessons [{scope}] ({len(lessons)} active/matched) ==="]
    for item in lessons:
        superseded = f" [superseded {item['valid_to']}]" if item.get("valid_to") else ""
        lines.append(
            f"- [{item['date']}] {item['ticker']} ({item['regime_tag']}){superseded}: "
            f"{item['failure_mode']} -> RULE: {item['rule']} [ref: {item['source_ref']}]"
        )
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")

    show_p = sub.add_parser("show", help="Display matching investment lessons.")
    show_p.add_argument("--ticker", type=str, default=None)
    show_p.add_argument("--regime", type=str, default=None)
    show_p.add_argument("--all-history", action="store_true", help="Include superseded lessons.")
    show_p.add_argument("--path", type=Path, default=DEFAULT_LESSONS_PATH)
    show_p.add_argument("--json", action="store_true")

    rec_p = sub.add_parser("record", help="Append a new structured investment lesson.")
    rec_p.add_argument("--date", required=True, type=str)
    rec_p.add_argument("--ticker", required=True, type=str)
    rec_p.add_argument("--regime", required=True, type=str)
    rec_p.add_argument("--failure-mode", required=True, type=str)
    rec_p.add_argument("--rule", required=True, type=str)
    rec_p.add_argument("--source-ref", required=True, type=str)
    rec_p.add_argument("--path", type=Path, default=DEFAULT_LESSONS_PATH)

    ver_p = sub.add_parser("verify", help="Validate lessons.jsonl schema and privacy.")
    ver_p.add_argument("--path", type=Path, default=DEFAULT_LESSONS_PATH)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for investment lessons ledger."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list or args_list[0].startswith("-"):
        args_list = ["show", *args_list]
    args = _build_parser().parse_args(args_list)

    if args.command == "verify":
        errors = validate_lessons_file(args.path)
        if errors:
            for err in errors:
                sys.stderr.write(f"ERROR: {err}\n")
            return 1
        print("Lessons ledger verification passed (0 errors).")
        return 0

    if args.command == "record":
        try:
            entry = record_lesson(
                args.path,
                date_str=args.date,
                ticker=args.ticker,
                regime_tag=args.regime,
                failure_mode=args.failure_mode,
                rule=args.rule,
                source_ref=args.source_ref,
            )
        except ValueError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 2
        print(json.dumps(entry, indent=2, ensure_ascii=False))
        return 0

    lessons = load_lessons(
        args.path,
        ticker=args.ticker,
        regime_tag=args.regime,
        active_only=not args.all_history,
    )
    if args.json:
        print(json.dumps(lessons, indent=2, ensure_ascii=False))
    else:
        print(format_lessons(lessons, ticker=args.ticker), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
