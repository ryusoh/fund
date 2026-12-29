"""Reproduce per-ticker decisions on one validated publication, without a data refresh."""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from scripts.analysis import valuation_snapshot as snapshot
from scripts.analysis.kelly_math import is_finite_number
from scripts.utils import strict_json

Row = dict[str, Any]
ROOT = Path(__file__).resolve().parents[2]
BRIDGE = Path(__file__).with_name("model_decision.mjs")
PYTHON = Path(__file__).with_name("model_derived.py")


def timestamp(text: str) -> datetime:
    instant = datetime.fromisoformat(text)
    if instant.utcoffset() is None:
        raise ValueError("Timestamp requires a timezone")
    return instant.astimezone(timezone.utc)


def weights(configs: Row, holdings: Row, captured: datetime) -> dict[str, float]:
    """Mark the whole held book in USD before selecting any individual ticker."""
    values: dict[str, float] = {}
    for symbol, holding in holdings.items():
        if symbol not in configs:
            raise ValueError(f"Unpriced holding: {symbol}")
        cfg = configs[symbol]
        count = float(holding["shares"])
        quote = cfg["market"]
        price = quote.get("price")
        age = captured - timestamp(quote["marketDataUpdatedAt"])
        if (
            isinstance(holding["shares"], bool)
            or not math.isfinite(count)
            or count < 0
            or count != cfg["position"]["shares"]
            or quote.get("currency") != "USD"
            or not is_finite_number(price)
            or price <= 0
            or not timedelta(0) <= age <= timedelta(days=7)
        ):
            raise ValueError(f"Invalid or stale USD holding: {symbol}")
        values[symbol] = count * price
    for symbol, cfg in configs.items():
        if symbol not in holdings and cfg["position"].get("shares") not in (0, None):
            raise ValueError(f"Position absent from holdings: {symbol}")
    total = math.fsum(values.values())
    if not math.isfinite(total) or total <= 0:
        raise ValueError("No priced holdings")
    return {symbol: values.get(symbol, 0.0) / total for symbol in configs}


def read_input(root: Path, record: Row, name: str) -> Row:
    raw = (root / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != record["inputs"].get(name):
        raise ValueError(f"Snapshot input changed: {name}")
    result: Row = strict_json.loads(raw.decode())
    return result


def capture(root: Path, as_of: str | None) -> tuple[Row, Row]:
    folder = root / "data/analysis"
    record = snapshot.read_manifest(folder)
    snapshot.verify(folder, record, pages=True)
    configs = {}
    for symbol, entry in record["tickers"].items():
        cfg = strict_json.loads((folder / f"{symbol}.json").read_text(encoding="utf-8"))
        if snapshot.digest(cfg) != entry["config"] or cfg["symbol"] != symbol:
            raise ValueError(f"Ticker changed during capture: {symbol}")
        plan = f"valuation/events/{symbol}.json"
        if plan in record["inputs"]:
            cfg["eventForecast"] = read_input(root, record, plan)
        configs[symbol] = cfg
    holdings = read_input(root, record, "data/holdings_details.json")
    flags = read_input(root, record, "data/analysis/event_flags.json")
    captured = max(timestamp(c["refresh"]["observedAt"]) for c in configs.values())
    clock = timestamp(as_of) if as_of is not None else captured
    if clock < captured:
        raise ValueError("Cannot backdate a published universe")
    # The first whole millisecond at or after the observation is shared with Date.now().
    now_ms = math.ceil(clock.timestamp() * 1000)
    request = dict(
        configs=list(configs.values()),
        weights=weights(configs, holdings, captured),
        flags=flags,
        nowMs=now_ms,
    )
    meta = dict(
        publication=snapshot.digest(record),
        frozenInputs=snapshot.digest(request),
        asOf=datetime.fromtimestamp(now_ms / 1000, timezone.utc).isoformat(),
        basis="Published tickers, reviewed events and USD equity weights at capture. No live quotes or orders.",
        units="Per-share amounts in quote currency, horizons in years, returns and weights as fractions.",
    )
    return request, meta


def evaluate(tree: Path, request: Row) -> Row:
    """Use the same adapters, serialized payload and clock for each engine revision."""
    payload = json.dumps(request, allow_nan=False)

    def run(command: list[str]) -> Row:
        result = subprocess.run(
            command,
            cwd=tree,
            input=payload,
            text=True,
            capture_output=True,
            timeout=60,
            env={"PATH": os.environ["PATH"], "TZ": "UTC"},
        )
        if result.returncode:
            raise ValueError(f"Cannot replay {Path(command[-1]).name}: {result.stderr[-600:]}")
        rows: Row = strict_json.loads(result.stdout)
        if set(rows) != {cfg["symbol"] for cfg in request["configs"]}:
            raise ValueError("Engine output does not match the frozen universe")
        return rows

    python = run([sys.executable, "-I", "-B", str(PYTHON)])
    browser = run(["node", str(BRIDGE)])
    return {symbol: dict(python=python[symbol], **board) for symbol, board in browser.items()}


def ancestor(root: Path, ref: str) -> str:
    """Execute only a local commit reachable from the checked-out history."""

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=15)

    if ref == "main" and git("show-ref", "--verify", "refs/heads/main").returncode:
        ref = "refs/remotes/origin/main"
    resolved = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    commit = resolved.stdout.strip()
    if resolved.returncode or git("merge-base", "--is-ancestor", commit, "HEAD").returncode:
        raise ValueError("Base must be a trusted local ancestor of HEAD")
    return commit


def baseline(root: Path, commit: str, request: Row) -> Row:
    raw = subprocess.check_output(
        ["git", "archive", "--format=zip", commit, "scripts", "js/pages/analysis"],
        cwd=root,
        timeout=30,
    )
    scratch = root / "scratch"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp, ZipFile(io.BytesIO(raw)) as archive:
        for name in archive.namelist():
            if name.endswith((".py", ".js", ".mjs")):
                archive.extract(name, tmp)
        return evaluate(Path(tmp), request)


def differences(before: Row, after: Row) -> Row:
    """Compare raw numeric outputs and discrete states, including availability transitions."""
    if set(before) != set(after):
        raise ValueError("Cannot compare different universes")
    changes: Row = {}
    for symbol in sorted(before):
        for group, values in before[symbol].items():
            new = after[symbol][group]
            for key in sorted(values.keys() | new.keys()):
                if (
                    key not in values
                    or key not in new
                    or snapshot.digest(values[key]) != snapshot.digest(new[key])
                ):
                    changes.setdefault(symbol, {})[f"{group}.{key}"] = {
                        "before": values.get(key, {"absent": True}),
                        "after": new.get(key, {"absent": True}),
                    }
    return changes


def explain(config: Row, result: Row) -> Row:
    symbol = config["symbol"]
    prefs = config["model"]["preferences"]
    market = config["market"]
    overrides = prefs.get("overrides") or {}
    event = "eventForecast" in config or config["refresh"].get("eventHold")
    metrics = result["metrics"]
    gates = result["gates"]
    bands = gates.get("bands") or {}
    return dict(
        symbol=symbol,
        summary=dict(
            thesis=gates["gate1Reasons"] if gates["gate1Broken"] else "gate passed",
            eligibility=result["python"]["eligibility"],
            hold=metrics.get("eventHold"),
            zone=gates["zone"],
            price=metrics.get("price"),
            buyThreshold=bands.get("buy"),
            geometricCagr=metrics.get("geometricCagr"),
            benchmark=metrics.get("benchmark"),
            scaledKelly=metrics.get("scaledKelly"),
            cap=gates.get("maxWeight"),
            currentWeight=gates["currentWeight"],
            targetWeight=(
                gates.get("richTargetWeight")
                if gates["verdictCode"] == "TRIM_RICH"
                else gates.get("targetWeight")
            ),
            verdict=gates["verdictCode"],
            warnings=gates["tickerWarnings"],
        ),
        sources=dict(
            assumptions=f"valuation/assumptions/{symbol}.json",
            published=f"data/analysis/{symbol}.json",
            event=f"valuation/events/{symbol}.json" if "eventForecast" in config else None,
            specification="docs/fermat-pascal-kelly-system.md §§1–4",
        ),
        inputs=dict(
            quote={
                key: market.get(key)
                for key in (
                    "price",
                    "eps",
                    "currency",
                    "marketDataUpdatedAt",
                    "dividendYield",
                    "netCashPerShare",
                )
            },
            overrides=overrides,
            effectiveSources={
                k: (
                    "model.preferences.overrides."
                    if overrides.get(k) not in ("", None)
                    else "market."
                )
                + k
                for k in ("price", "eps")
            },
            operatingPlan=config["model"].get("burnIn"),
            annualPlan=prefs.get("annualPlan"),
            volatility=dict(
                risk=config.get("risk", {}).get("volatility"), market=market.get("volatility")
            ),
            adjustments={k: prefs.get(k) for k in ("dilutionRate", "cashHaircut", "researchHold")},
            thesisIntactProbability=config.get("belief_state", {}).get("thesis_intact_probability"),
            refresh=config["refresh"],
            scenarios=[
                {
                    k: s[k]
                    for k in ("id", "name", "prob", "growth", "valuation", "drivers")
                    if k in s
                }
                for s in config["scenarios"]
            ],
            eventExit=config.get("eventForecast", {}).get("exits", {}).get(str(prefs["horizon"])),
        ),
        calculation=(
            "Event exit outcomes after paid distributions. The board uses all branches for risk and value."
            if event
            else "Terminal EPS after growth and dilution × exit P/E + cash once. Reinvest dividends for total wealth. Market yield is in percentage points."
        ),
        interpretation="Use metrics for effective inputs and outcomes. Check thesis, valuation zone and sizing in gates. Python reports standard valuation only.",
        **result,
    )


def report(root: Path, command: str, value: str, as_of: str | None = None) -> Row:
    request, meta = capture(root, as_of)
    if command == "explain":
        symbol = value.upper()
        cfg = next((c for c in request["configs"] if c["symbol"] == symbol), None)
        if cfg is None:
            raise ValueError(f"Unknown published ticker: {symbol}")
        rows = evaluate(root, dict(request, configs=[cfg], sensitivity=True))
        return dict(meta, **explain(cfg, rows[symbol]))
    commit = ancestor(root, value)
    before = baseline(root, commit, request)
    after = evaluate(root, request)
    changes = differences(before, after)
    return dict(
        meta,
        base=commit,
        candidate="working tree",
        tickers=sorted(after),
        scope="Python recompute_derived and browser metrics and gates only. Excludes upstream data preparation, portfolio optimization and research.",
        changed=len(changes),
        changes=changes,
    )


if __name__ == "__main__":
    try:
        print(json.dumps(report(ROOT, *sys.argv[1:]), indent=2, allow_nan=False))
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Valuation replay stopped: {error}")
