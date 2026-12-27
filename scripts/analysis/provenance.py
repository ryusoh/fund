"""Artifact & Local Session Provenance CLI (scripts/analysis/provenance.py).

Separates public git-tracked provenance (optional ``artifact_path`` and
``thesis_commit`` on decision_journal[] / valuation/evidence/*.jsonl) from local-only agent
session indexes stored in gitignored ``.agents/state/session_index.json``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.constants import NON_TICKER_ANALYSIS_FILES
from scripts.analysis.valuation_inputs import evidence_dir

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ANALYSIS_DIR = ROOT / "data" / "analysis"
DEFAULT_SESSION_INDEX = ROOT / ".agents" / "state" / "session_index.json"

COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
FORBIDDEN_PUBLIC_KEYS = frozenset({"session_id", "agent_provider", "resume_hint"})
FORBIDDEN_SOCIAL_HOSTS = frozenset(
    {
        "xueqiu.com",
        "mp.weixin.qq.com",
        "weixin.qq.com",
        "bilibili.com",
        "zhihu.com",
        "weibo.com",
        "xiaohongshu.com",
        "reddit.com",
        "twitter.com",
        "x.com",
        "substack.com",
    }
)
SOCIAL_HOST_TEXT_RE = re.compile(
    r"(?:https?://)?(?:[\w-]+\.)?(?:"
    + "|".join(re.escape(h) for h in sorted(FORBIDDEN_SOCIAL_HOSTS))
    + r")(?:/|\b)",
    re.IGNORECASE,
)
VALID_PROVIDERS = frozenset({"antigravity", "claude-code", "kimi", "codex"})


def find_social_source_url(url: Any) -> str | None:
    """Return the matched forbidden social/UGC host if url points to one."""
    if not isinstance(url, str) or not url.strip():
        return None
    hostname = (urlparse(url.strip()).hostname or "").lower()
    for host in FORBIDDEN_SOCIAL_HOSTS:
        if hostname == host or hostname.endswith(f".{host}"):
            return host
    return None


def scan_social_source_text(text: str) -> list[str]:
    """Return sorted unique social/UGC host references found inside prose text."""
    return sorted({m.lower().rstrip("/") for m in SOCIAL_HOST_TEXT_RE.findall(text)})


def is_bare_homepage_url(url: Any) -> bool:
    """Return True when url is an http(s) origin without a deep-link path, query, or fragment."""
    if not isinstance(url, str):
        return False
    stripped = url.strip()
    if not stripped.startswith(("http://", "https://")):
        return False
    parsed = urlparse(stripped)
    return (
        bool(parsed.hostname)
        and parsed.path.strip("/") == ""
        and not parsed.query
        and not parsed.fragment
    )


def validate_artifact_path(path_value: Any, repo_root: Path = ROOT) -> str | None:
    """Return an error message if artifact_path is malformed or missing on disk."""
    if not isinstance(path_value, str) or not path_value.strip():
        return f"artifact_path must be a non-empty string, got {path_value!r}"
    if path_value != path_value.strip():
        return f"artifact_path has surrounding whitespace: {path_value!r}"
    if path_value.startswith("/") or ".." in Path(path_value).parts:
        return f"artifact_path must be a clean repo-relative path: {path_value!r}"
    if not path_value.startswith("docs/"):
        return f"artifact_path must live under docs/: {path_value!r}"
    if not (repo_root / path_value).is_file():
        return f"artifact_path target does not exist on disk: {path_value!r}"
    return None


def validate_thesis_commit(commit_value: Any) -> str | None:
    """Return an error message if thesis_commit is not a valid lowercase git SHA."""
    if not isinstance(commit_value, str) or not COMMIT_SHA_RE.match(commit_value):
        return f"thesis_commit must match ^[0-9a-f]{{7,40}}$, got {commit_value!r}"
    return None


def scan_forbidden_keys(obj: Any, prefix: str = "") -> list[str]:
    """Recursively locate any local-session keys leaked into git-tracked data."""
    hits: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            loc = f"{prefix}.{key}" if prefix else str(key)
            if key in FORBIDDEN_PUBLIC_KEYS:
                hits.append(f"forbidden local-only key {key!r} at {loc}")
            hits.extend(scan_forbidden_keys(value, loc))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(scan_forbidden_keys(item, f"{prefix}[{idx}]"))
    return hits


def _validate_ticker_json(path: Path, repo_root: Path) -> list[str]:
    errors: list[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{path.name}: failed to parse JSON ({exc})"]

    for hit in scan_forbidden_keys(data):
        errors.append(f"{path.name}: {hit}")

    journal = data.get("decision_journal") if isinstance(data, dict) else None
    if not isinstance(journal, list):
        return errors

    for idx, entry in enumerate(journal):
        if not isinstance(entry, dict):
            continue
        if "artifact_path" in entry and entry["artifact_path"] is not None:
            err = validate_artifact_path(entry["artifact_path"], repo_root=repo_root)
            if err:
                errors.append(f"{path.name}: decision_journal[{idx}] {err}")
        if "thesis_commit" in entry and entry["thesis_commit"] is not None:
            err = validate_thesis_commit(entry["thesis_commit"])
            if err:
                errors.append(f"{path.name}: decision_journal[{idx}] {err}")
    return errors


def _validate_evidence_jsonl(path: Path, repo_root: Path) -> list[str]:
    errors: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [f"{path.name}: failed to read ({exc})"]

    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{idx}: invalid JSON ({exc})")
            continue
        for hit in scan_forbidden_keys(obj):
            errors.append(f"{path.name}:{idx}: {hit}")
        if isinstance(obj, dict):
            social_host = find_social_source_url(obj.get("source_url"))
            if social_host is not None:
                errors.append(
                    f"{path.name}:{idx}: forbidden social/UGC source_url host {social_host!r}"
                )
        if isinstance(obj, dict) and "artifact_path" in obj and obj["artifact_path"] is not None:
            err = validate_artifact_path(obj["artifact_path"], repo_root=repo_root)
            if err:
                errors.append(f"{path.name}:{idx}: {err}")
    return errors


def validate_analysis_provenance(
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    repo_root: Path = ROOT,
) -> list[str]:
    """Validate artifact_path, thesis_commit, and privacy boundaries in configs and evidence logs."""
    if not analysis_dir.is_dir():
        return [f"Analysis directory does not exist: {analysis_dir}"]

    errors: list[str] = []
    for path in sorted(analysis_dir.glob("*.json")):
        if path.name in NON_TICKER_ANALYSIS_FILES or path.name.endswith(".history.json"):
            continue
        errors.extend(_validate_ticker_json(path, repo_root))

    for ev_path in sorted(evidence_dir(analysis_dir).glob("*.jsonl")):
        errors.extend(_validate_evidence_jsonl(ev_path, repo_root))
    return errors


def load_session_index(index_path: Path = DEFAULT_SESSION_INDEX) -> list[dict[str, Any]]:
    """Load local gitignored session provenance records."""
    if not index_path.is_file():
        return []
    try:
        raw = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict)]


def _default_resume_hint(agent_provider: str, session_id: str) -> str | None:
    if agent_provider == "antigravity":
        return f"conversation://{session_id}"
    if agent_provider == "claude-code":
        return f"claude --resume {session_id}"
    return None


def record_session_entry(
    index_path: Path = DEFAULT_SESSION_INDEX,
    *,
    ticker: str,
    date_str: str,
    agent_provider: str,
    session_id: str,
    artifact_path: str | None = None,
    resume_hint: str | None = None,
) -> dict[str, Any]:
    """Upsert a local session record into gitignored session_index.json."""
    datetime.date.fromisoformat(date_str)
    sym = ticker.strip().upper()
    if not sym:
        raise ValueError("ticker must be non-empty")
    provider = agent_provider.strip().lower()
    if not provider:
        raise ValueError("agent_provider must be non-empty")
    sid = session_id.strip()
    if not sid:
        raise ValueError("session_id must be non-empty")

    entry: dict[str, Any] = {
        "ticker": sym,
        "date": date_str,
        "artifact_path": artifact_path,
        "agent_provider": provider,
        "session_id": sid,
        "resume_hint": (
            resume_hint if resume_hint is not None else _default_resume_hint(provider, sid)
        ),
    }

    records = load_session_index(index_path)
    key = (sym, date_str, provider, sid)
    updated = [
        r
        for r in records
        if (
            str(r.get("ticker") or "").upper(),
            str(r.get("date") or ""),
            str(r.get("agent_provider") or "").lower(),
            str(r.get("session_id") or ""),
        )
        != key
    ]
    updated.append(entry)
    updated.sort(key=lambda r: (str(r.get("date") or ""), str(r.get("ticker") or "")))

    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(updated, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return entry


def collect_ticker_provenance(
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    session_index_path: Path = DEFAULT_SESSION_INDEX,
    *,
    ticker: str | None = None,
) -> list[dict[str, Any]]:
    """Collect git-tracked journal artifact refs merged with local session records."""
    sym_filter = ticker.upper() if ticker else None
    sessions = load_session_index(session_index_path)
    sessions_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for rec in sessions:
        key = (str(rec.get("ticker") or "").upper(), str(rec.get("date") or ""))
        sessions_by_key.setdefault(key, []).append(rec)

    rows: list[dict[str, Any]] = []
    if not analysis_dir.is_dir():
        return rows

    for path in sorted(analysis_dir.glob("*.json")):
        if path.name in NON_TICKER_ANALYSIS_FILES or path.name.endswith(".history.json"):
            continue
        sym = path.stem.upper()
        if sym_filter and sym != sym_filter:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for entry in data.get("decision_journal") or []:
            if not isinstance(entry, dict):
                continue
            art = entry.get("artifact_path")
            commit = entry.get("thesis_commit")
            date_str = str(entry.get("date") or "")
            matched_sessions = sessions_by_key.get((sym, date_str), [])
            if art or commit or matched_sessions:
                rows.append(
                    {
                        "ticker": sym,
                        "date": date_str,
                        "action": entry.get("action"),
                        "artifactPath": art,
                        "thesisCommit": commit,
                        "localSessions": matched_sessions,
                    }
                )
    rows.sort(key=lambda r: (str(r.get("ticker") or ""), str(r.get("date") or "")))
    return rows


def _format_provenance_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No structured provenance links found.\n"
    lines = ["=== Structured Artifact & Session Provenance ==="]
    for r in rows:
        commit_bit = f" ({r['thesisCommit']})" if r.get("thesisCommit") else ""
        art_bit = r.get("artifactPath") or "(no artifact_path)"
        sess_bits = [
            f"{s.get('agent_provider')}:{s.get('session_id')}"
            for s in (r.get("localSessions") or [])
        ]
        sess_str = f" | local=[{', '.join(sess_bits)}]" if sess_bits else ""
        lines.append(
            f"- {r['ticker']} {r['date']} [{r.get('action') or 'NOTE'}]: "
            f"{art_bit}{commit_bit}{sess_str}"
        )
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")

    show_p = sub.add_parser("show", help="Show git-tracked artifact refs + local session index.")
    show_p.add_argument("--ticker", type=str, default=None)
    show_p.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    show_p.add_argument("--session-index", type=Path, default=DEFAULT_SESSION_INDEX)
    show_p.add_argument("--json", action="store_true")

    rec_p = sub.add_parser(
        "record", help="Record a local session in gitignored session_index.json."
    )
    rec_p.add_argument("--ticker", required=True, type=str)
    rec_p.add_argument("--date", required=True, type=str)
    rec_p.add_argument(
        "--provider",
        required=True,
        type=str,
        help=f"Agent provider (e.g. {', '.join(sorted(VALID_PROVIDERS))}).",
    )
    rec_p.add_argument("--session-id", required=True, type=str)
    rec_p.add_argument("--artifact-path", type=str, default=None)
    rec_p.add_argument("--resume-hint", type=str, default=None)
    rec_p.add_argument("--session-index", type=Path, default=DEFAULT_SESSION_INDEX)

    ver_p = sub.add_parser("verify", help="Validate provenance paths, commits, and privacy guard.")
    ver_p.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    ver_p.add_argument("--repo-root", type=Path, default=ROOT)

    return parser


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list or args_list[0].startswith("-"):
        args_list = ["show", *args_list]
    args = _build_parser().parse_args(args_list)

    if args.command == "verify":
        errors = validate_analysis_provenance(analysis_dir=args.data_dir, repo_root=args.repo_root)
        if errors:
            for err in errors:
                sys.stderr.write(f"ERROR: {err}\n")
            return 1
        print("Provenance verification passed (0 errors).")
        return 0

    if args.command == "record":
        if args.artifact_path is not None:
            path_err = validate_artifact_path(args.artifact_path)
            if path_err:
                sys.stderr.write(f"Error: {path_err}\n")
                return 2
        try:
            entry = record_session_entry(
                args.session_index,
                ticker=args.ticker,
                date_str=args.date,
                agent_provider=args.provider,
                session_id=args.session_id,
                artifact_path=args.artifact_path,
                resume_hint=args.resume_hint,
            )
        except ValueError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 2
        print(json.dumps(entry, indent=2))
        return 0

    rows = collect_ticker_provenance(
        analysis_dir=args.data_dir,
        session_index_path=args.session_index,
        ticker=args.ticker,
    )
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(_format_provenance_rows(rows), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
