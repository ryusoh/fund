"""Guard both parameter writers and journal accepted changes for private replay."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from scripts.analysis import exit_pe_policy
from scripts.analysis.parameter_schema import digest, snapshot
from scripts.analysis.valuation_consensus import Row
from scripts.utils import strict_json


class StaleInputs(ValueError):
    """The assumptions or inputs changed after preparation, before writing."""


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes() if path.is_file() else b"").hexdigest()


def pins(config: Path, evidence: Path) -> Row:
    return dict(configSha256=fingerprint(config), evidenceSha256=fingerprint(evidence))


def check(report: Row, config: Path, evidence: Path) -> None:
    if any(report.get(k) != v for k, v in pins(config, evidence).items()):
        raise StaleInputs("stale parameter inputs, rebuild the report")


def _folder(config: Path) -> Path:
    root = config.parent
    if root.parts[-2:] == ("valuation", "assumptions"):
        root = root.parent.parent
    return root / ".agents/state/parameter_history" / config.stem


def _write(path: Path, raw: bytes, *, exclusive: bool = False) -> None:
    """Stage and sync on the target filesystem before replacing a file."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            if exclusive:
                os.link(tmp, path)
            else:
                if path.exists():
                    os.chmod(tmp, path.stat().st_mode & 0o777)
                tmp.replace(path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            tmp.unlink(missing_ok=True)


def _recover(folder: Path, config: Path, evidence: Path) -> None:
    pending = folder / "pending.json"
    if not pending.exists():
        return
    data = strict_json.loads(pending.read_text())
    if data["evidencePath"] != str(evidence.resolve()):
        raise ValueError("recover with the original evidence file")
    receipt = folder / (data["id"] + ".decision.json")
    paths = [config, evidence][: len(data["before"])]
    current = [path.read_bytes().decode() for path in paths]
    if receipt.exists():
        if digest(strict_json.loads(receipt.read_text())) != data["id"] or current != data["after"]:
            raise ValueError("committed parameter files changed during recovery")
    else:
        edits = list(zip(paths, current, data["before"], data["after"], strict=True))
        if any(raw not in (old, new) for _, raw, old, new in edits):
            raise ValueError("preserving unrelated edits during parameter recovery")
        for path, raw, old, _ in edits:
            if raw != old:
                _write(path, old.encode())
    pending.unlink()


@contextmanager
def locked(config: Path, evidence: Path) -> Iterator[Path]:
    folder = _folder(config)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _recover(folder, config, evidence)
        yield folder


def commit(
    config: Path,
    evidence: Path,
    report: Row,
    proposed: Row,
    *,
    method: str,
    reasons: Row,
    notes: list[Row],
    stamped: str | None = None,
    verify: Callable[[], bool] | None = None,
) -> None:
    """The receipt commits the pair. A missing receipt means restore both originals."""
    with locked(config, evidence) as folder:
        check(report, config, evidence)
        raw = config.read_bytes().decode()
        previous = strict_json.loads(raw)
        if proposed["symbol"] != previous["symbol"] or previous["symbol"] != config.stem:
            raise ValueError("wrong ticker for parameter update")
        if "burnIn" in previous.get("model", {}) or "annualPlan" in previous.get("model", {}).get(
            "preferences", {}
        ):
            raise ValueError("Update operating inputs to change projected parameters")
        if config.parent.name == "assumptions" and "model" in proposed:
            output = config.parents[2] / "data" / "analysis" / config.name
            published = strict_json.loads(output.read_text()) if output.is_file() else {}
            context = {k: published[k] for k in ("market", "refresh") if k in published}
            exit_pe_policy.project(
                deepcopy(proposed) | context,
                output,
                datetime.now(timezone.utc).date(),
                previous | context,
            )
        before = [raw]
        after = [json.dumps(proposed, allow_nan=False, ensure_ascii=False, indent=4) + "\n"]
        if stamped is not None:
            before.append(evidence.read_bytes().decode())
            after.append(stamped)
        receipt = dict(
            method=method,
            actor=method,
            at=datetime.now(timezone.utc).isoformat(),
            before=snapshot(previous),
            after=snapshot(proposed),
            inputs={
                k: report[k]
                for k in ("configSha256", "evidenceSha256", "policy", "publication")
                if k in report
            },
            reasons=reasons,
            evidence=notes,
        )
        key = digest(receipt)
        pending = folder / "pending.json"
        entry = dict(id=key, evidencePath=str(evidence.resolve()), before=before, after=after)
        check(report, config, evidence)
        if verify and not verify():
            raise StaleInputs("stale proposal inputs")
        _write(pending, json.dumps(entry).encode(), exclusive=True)
        try:
            for path, old, new in zip((config, evidence), before, after, strict=False):
                if path.read_bytes() != old.encode():
                    raise ValueError("parameter file changed during application")
                _write(path, new.encode())
            _write(
                folder / (key + ".decision.json"),
                json.dumps(receipt, allow_nan=False).encode(),
                exclusive=True,
            )
        except Exception:
            _recover(folder, config, evidence)
            raise
        pending.unlink()
