"""Private write-ahead undo journal for local statement imports on POSIX filesystems."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator


def _sync_directory(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path: Path, data: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temp, path)
        _sync_directory(path.parent)
    finally:
        temp.unlink(missing_ok=True)


def _content(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def _finish(journal: Path) -> None:
    journal.unlink()
    _sync_directory(journal.parent)


def _recover(journal: Path, allowed: set[Path]) -> None:
    records = json.loads(journal.read_bytes())
    restore: dict[Path, bytes | None] = {}
    for item in records:
        path = Path(item["path"])
        if path not in allowed:
            raise OSError("Unfinished statement for another ledger or account. Resume it first.")
        before = None if item["before"] is None else bytes.fromhex(item["before"])
        current = _content(path)
        if current == before:
            continue
        if current is None or hashlib.sha256(current).hexdigest() != item["after"]:
            raise OSError("Imported files changed during recovery. Reconcile before retrying.")
        restore[path] = before
    for path, original in restore.items():
        if original is None:
            path.unlink()
            _sync_directory(path.parent)
        else:
            _write(path, original)
    _finish(journal)


@contextmanager
def statement_lock(ledger: Path, splits: Path, receipt: Path, apply: bool) -> Iterator[None]:
    journal = receipt.parent.parent / "pending.json"
    with locked_files({ledger, splits, receipt}, journal, apply):
        yield


@contextmanager
def locked_files(paths: set[Path], journal: Path, apply: bool) -> Iterator[None]:
    # Lock the directory inode, which survives replacement of the ledger itself.
    directories = {p.parent.resolve() for p in paths | {journal}}
    with ExitStack() as stack:
        for directory in sorted(directories):
            if directory.is_dir():
                fd = os.open(directory, os.O_RDONLY)
                stack.callback(os.close, fd)
                fcntl.flock(fd, fcntl.LOCK_EX)
        if journal.exists():
            if not apply:
                raise OSError("Interrupted import. Resume with --apply before a dry run.")
            _recover(journal, {p.resolve() for p in paths})
        yield


def publish(staged: dict[Path, Path], journal: Path) -> None:
    records = []
    for path, temp in staged.items():
        original = _content(path)
        with temp.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            os.fsync(stream.fileno())
        records.append(
            {
                "path": str(path.resolve()),
                "before": None if original is None else original.hex(),
                "after": digest,
            }
        )
    _write(journal, json.dumps(records).encode())
    try:
        for path, temp in staged.items():
            os.replace(temp, path)
            _sync_directory(path.parent)
    except BaseException:
        _recover(journal, {path.resolve() for path in staged})
        raise
    _finish(journal)
