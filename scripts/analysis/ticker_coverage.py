"""Check every registered ticker offline, independently of the generated index."""

from __future__ import annotations

from pathlib import Path

from scripts.analysis.constants import NON_TICKER_ANALYSIS_FILES
from scripts.analysis.replay_coverage import ROOT, Row, policy, read_object, universe, validate
from scripts.analysis.verify_thesis import _is_valid_active_evidence, parse_evidence_jsonl

INPUT_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError)


def _inventory(folder: Path, symbols: set[str]) -> list[str]:
    errors = []
    seen: set[str] = set()
    for entry in read_object(folder / "index.json")["tickers"]:
        symbol = entry["symbol"]
        if symbol in seen or symbol not in symbols:
            errors.append(f"{symbol}: duplicate or orphan index entry")
        seen.add(symbol)
        base = f"../data/analysis/{symbol}"
        if (
            entry.get("path") != base + ".json"
            or entry.get("historyPath") != base + ".history.json"
        ):
            errors.append(f"{symbol}: wrong index paths")
    errors.extend(f"{s}: missing index entry" for s in sorted(symbols - seen))
    expected = {s + suffix for s in symbols for suffix in (".json", ".history.json")}
    for path in sorted(folder.glob("*.json")):
        if path.name not in NON_TICKER_ANALYSIS_FILES and path.name not in expected:
            errors.append(f"orphan analysis file {path.name}")
    for path in sorted((folder / "replay").glob("*.json")):
        if path.stem not in symbols:
            errors.append(f"orphan replay {path.name}")
    return errors


def _core(root: Path, symbol: str, shares: float) -> tuple[Row, Row]:
    folder = root / "data/analysis"
    if not (root / f"docs/thesis/{symbol}.md").read_text(encoding="utf-8").strip():
        raise ValueError("empty thesis")
    assumptions = read_object(root / f"valuation/assumptions/{symbol}.json")
    evidence = (root / f"valuation/evidence/{symbol}.jsonl").read_text(encoding="utf-8")
    records, errors = parse_evidence_jsonl(evidence)
    if errors or not any(map(_is_valid_active_evidence, records)):
        raise ValueError("invalid or missing active evidence")
    config = read_object(folder / f"{symbol}.json")
    history = read_object(folder / f"{symbol}.history.json")
    for name, data in (("assumptions", assumptions), ("config", config), ("history", history)):
        if data.get("symbol") != symbol:
            raise ValueError(f"{name} symbol mismatch")
    actual = config["position"]["shares"]
    if type(actual) not in (int, float) or actual != shares:
        raise ValueError(f"expected {shares} position shares")
    if not history["daily"]["bars"] or not isinstance(history["daily"]["bars"], list):
        raise ValueError("missing daily bars")
    return config, history


def _replay(folder: Path, symbol: str, history: Row, rule: Row) -> tuple[str, bool]:
    if "unavailable" in rule:
        return f"UNAVAILABLE ({rule['unavailable']})", True
    path = folder / f"replay/{symbol}.json"
    if not path.is_file():
        return "MISSING (publish replay or document unavailability)", False
    try:
        return validate(symbol, history, read_object(path), rule.get("method", "equity")), True
    except INPUT_ERRORS as exc:
        return f"STALE ({exc})", False


def _optional(path: Path) -> Row:
    try:
        return read_object(path)
    except INPUT_ERRORS:
        return {}


def _memberships(root: Path) -> dict[str, set[str]]:
    folder = root / "data/analysis"
    risk = _optional(folder / "risk_policy.json")
    screen = _optional(folder / "screener_public.json")
    buckets = _optional(folder / "screener_universe.json").get("buckets", {})
    feeds = _optional(root / ".agents/state/watchlist_news/sources.json")
    return {
        "cluster": {s for c in risk.get("thematicClusters", []) for s in c["tickers"]},
        "screen": {s for b in buckets.values() for s in b["tickers"]},
        "candidate": {r["symbol"] for r in screen.get("candidates", [])},
        "events": {p.stem for p in (root / "valuation/events").glob("*.json")},
        "ir": {s for s, f in feeds.items() if isinstance(f, dict) and f.get("ir")},
        "rss": {s for s, f in feeds.items() if isinstance(f, dict) and f.get("rss")},
    }


def _predictions(config: Row) -> str:
    checks = [str(p.get("id", "")).startswith("checkpoint:") for p in config.get("predictions", [])]
    eps = config.get("market", {}).get("eps")
    applicable = "absent" if eps and eps > 0 else "n/a"
    return f"EPS={'yes' if any(checks) else applicable} manual={checks.count(False)}"


def check(root: Path = ROOT) -> int:
    """Print one line per ticker. Advisory columns never require a private source."""
    folder = root / "data/analysis"
    try:
        shares = universe(folder)
        rules = policy(folder, set(shares))
        errors = _inventory(folder, set(shares))
        memberships = _memberships(root)
    except INPUT_ERRORS as exc:
        print(f"ERROR registration: {exc}")
        return 1
    print("Optional membership (+/-):", " ".join(memberships))
    for symbol in sorted(shares):
        try:
            config, history = _core(root, symbol, shares[symbol])
            status, ok = _replay(folder, symbol, history, rules.get(symbol, {}))
            flags = " ".join("+" if symbol in group else "-" for group in memberships.values())
            print(f"{symbol:<8} {flags}  {_predictions(config)} replay={status}")
            if not ok:
                errors.append(f"{symbol}: replay requires attention")
        except INPUT_ERRORS as exc:
            errors.append(f"{symbol}: {exc}")
    for error in errors:
        print(f"ERROR {error}")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(check())
