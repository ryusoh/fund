"""Run the private valuation experiments serially and attest fresh reports."""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from scripts.analysis import parameter_history
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_outcomes import _session
from scripts.analysis.valuation_replay import _hash
from scripts.filings.contracts.env_keys import SEC_USER_AGENT_ENV

# Each entry invokes an existing research CLI with its own settlement policy.
STEPS = (
    "cycle",
    "turnover",
    "thesis",
    "distribution",
    "risk_forward",
    "drivers",
    "intervals",
    "filing_returns",
    "quarterly",
    "interim",
    "opportunities",
    "risk",
    "timing",
)
ARGS = {
    "opportunities": ("run", "--discover"),
    "cycle": ("--round-trip-bps", "25"),
    "risk": ("--one-way-bps", "12.5"),
    "risk_forward": ("--one-way-bps", "12.5"),
}
DATED = ("drivers", "risk")
STAMP = "%Y%m%dT%H%M%S%f"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _revision(root: Path) -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError("Use a clean main checkout")
    head = git("rev-parse", "HEAD")
    if head != git("rev-parse", "origin/main"):
        raise ValueError("Synchronize main first")
    return head


@contextmanager
def _snapshot(root: Path, revision: str) -> Iterator[Path]:
    """Use one committed source and data tree for every child, including retries."""
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder)
        with tempfile.TemporaryFile() as archive:
            subprocess.run(
                ["git", "archive", "--format=tar", revision], cwd=root, stdout=archive, check=True
            )
            archive.seek(0)
            with tarfile.open(fileobj=archive, mode="r:") as files:
                files.extractall(tree, filter="data")
        state = tree / ".agents/state"
        state.parent.mkdir(exist_ok=True)
        state.symlink_to((root / ".agents/state").resolve(), target_is_directory=True)
        yield tree


def _invoke(root: Path, name: str) -> int:
    # A single slow provider cannot consume the rest of the daily run.
    result = subprocess.run(
        [sys.executable, "-m", f"scripts.analysis.valuation_{name}", *ARGS.get(name, ())],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root.resolve())},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=1800,
        check=False,
    )
    return result.returncode


def _folder(state: Path, name: str) -> Path:
    return state / ("valuation_learning" if name == "cycle" else "valuation_" + name)


def _due(state: Path, now: datetime) -> bool:
    first = _session(now.date().replace(day=1))
    if first >= now.date():
        return False
    for path in sorted(_folder(state, "risk").glob(now.strftime("%Y%m??T*.json")), reverse=True):
        data = json.loads(path.read_text())
        if data["base"]["unresolved"]["start"] == str(first):
            return False
    return True


def _hold(root: Path, state: Path, name: str, steps: Row, now: datetime) -> str | None:
    if not (root / "scripts/analysis" / f"valuation_{name}.py").is_file():
        return "module unavailable"
    if (
        name in ("drivers", "quarterly", "interim", "filing_returns")
        and not os.getenv(SEC_USER_AGENT_ENV, "").strip()
    ):
        return "SEC_USER_AGENT missing"
    if name == "risk" and not _due(state, now):
        return "not due"
    if name == "filing_returns" and not all(steps[k].get("report") for k in ("drivers", "cycle")):
        return "missing fresh inputs"
    if (
        name == "intervals"
        and not steps["drivers"].get("report")
        and not (state / "valuation_intervals/reference.json").exists()
    ):
        return "missing fresh panel"
    return None


def _output(
    folder: Path, name: str, start: datetime, end: datetime, before: set[Path]
) -> tuple[Path, Row]:
    if name in DATED:
        created = set(folder.glob("*.json")) - before
        if len(created) != 1:
            raise ValueError("Expected exactly one new report")
        path = created.pop()
        stamp = datetime.strptime(path.stem, STAMP).replace(tzinfo=timezone.utc)
        report = json.loads(path.read_text())
        if name == "drivers" and report["asOf"] != start.date().isoformat():
            raise ValueError("Wrong filing day")
    else:
        path = folder / "latest.json"
        report = _read(path)["snapshot"]
        stamp = datetime.fromisoformat(report["asOf"])
    if not start <= stamp <= end or start.date() != end.date():
        raise ValueError("Stale report or UTC day changed")
    return path, report


def _attempt(root: Path, state: Path, name: str, start: datetime) -> Row:
    folder = _folder(state, name)
    before = set(folder.glob("*.json")) if name in DATED else set()
    latest = folder / "latest.json"
    old = latest.stat() if name not in DATED and latest.exists() else None
    code = _invoke(root, name)
    end = _now()
    if code and (
        name not in ("cycle", "drivers", "distribution", "quarterly", "risk_forward") or code != 1
    ):
        return {"status": "failed", "exit": code}
    path, report = _output(folder, name, start, end, before)
    if old and os.path.samestat(old, path.stat()):
        raise ValueError("Expected a newly published report")
    digest = _hash(report)
    if name not in DATED:
        # Keep the exact report after the next invocation replaces latest.json.
        path = state / "valuation_daily/reports" / (digest + ".json")
        if _save(path, report)["digest"] != digest:
            raise ValueError("Conflicting archived report")
    status = str(report.get("status", ""))
    partial = any(report.get(k) for k in ("gaps", "gap", "captureError", "fetchErrors"))
    transient = name == "filing_returns" and status.startswith("verification failed for ")
    if name == "drivers":
        partial = partial or bool(report["prospective"]["gaps"])
    if name == "risk":
        partial = report["base"]["unresolved"]["start"] != str(
            _session(start.date().replace(day=1))
        )
    return {
        "status": "partial" if code or partial or transient else "ok",
        "exit": code,
        "retry": transient,
        "report": str(path.relative_to(state)),
        "digest": digest,
        "asOf": report.get("asOf", path.stem),
    }


def _step(root: Path, state: Path, name: str, steps: Row, started: datetime) -> Row:
    now = _now()
    if now.date() != started.date():
        return {"status": "failed", "reason": "UTC day changed"}
    hold = _hold(root, state, name, steps, now)
    if hold:
        return {"status": "skipped", "reason": hold}
    launch = _now()
    if launch.date() != started.date():
        return {"status": "failed", "reason": "UTC day changed"}
    result = _attempt(root, state, name, launch)
    if result.get("retry"):
        retry = _now()
        if retry.date() == started.date():
            result = _attempt(root, state, name, retry)
            result["retried"] = True
    return result


def run(root: Path) -> Row:
    state = root / ".agents/state"
    folder = state / "valuation_daily"
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (folder / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        revision = _revision(root)
        started = _now()
        steps: Row = {}
        with _snapshot(root, revision) as tree:
            has_assumptions = (tree / "valuation/assumptions").is_dir()
            for name in STEPS:
                try:
                    steps[name] = _step(tree, state, name, steps, started)
                except Exception as exc:
                    # Provider exceptions can include private URLs and request headers.
                    steps[name] = {"status": "failed", "reason": type(exc).__name__}
                steps[name]["revision"] = revision
        report: Row = {
            "started": started.isoformat(),
            "revision": revision,
            "researchOnly": True,
            "steps": steps,
        }
        # The sealed manifest includes index metadata. Each child step still
        # corresponds to one research command with its own report digest.
        if has_assumptions:
            try:
                index = parameter_history.rebuild(root, revision)
                report["parameterIndex"] = {"status": "ok", **index}
            except Exception as exc:
                report["parameterIndex"] = dict(
                    status="failed", reason=type(exc).__name__, revision=revision
                )
        report["finished"] = _now().isoformat()
        _save(folder / "runs" / (started.strftime(STAMP) + ".json"), report)
        _save(folder / "latest.json", report, replace=True)
        return report


if __name__ == "__main__":
    result = run(Path(__file__).resolve().parents[2])
    print(json.dumps(result, indent=2))
    if result.get("parameterIndex", {}).get("status") == "failed" or any(
        step["status"] == "failed" for step in result["steps"].values()
    ):
        raise SystemExit(1)
