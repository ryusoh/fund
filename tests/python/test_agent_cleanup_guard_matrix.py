"""Exhaustive fail-closed combinations for worker retirement validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, TypedDict

import pytest

from scripts.agents import cleanup
from scripts.agents.work_orders import GateItem

FAULT_BITS = range(10)
FAULT_MASKS = range(1, 1 << len(FAULT_BITS))


class ValidationState(TypedDict):
    repo_common: Path
    tree_common: Path
    head: str
    refs: dict[str, str]
    status: bytes
    index: bytes


def _validation_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, GateItem, ValidationState, Path, str]:
    repo = tmp_path / "main"
    repo.mkdir()
    worktree_root = repo.parent / f"{repo.name}-worktrees"
    tree = worktree_root / "worker-12345678"
    tree.mkdir(parents=True)
    git_dir = repo / ".git"
    admin = git_dir / "worktrees" / tree.name
    admin.mkdir(parents=True)
    base = "a" * 40
    gate = GateItem(
        1,
        "task",
        ["source.py"],
        "check",
        "",
        status="SKIPPED",
        branch=f"agent/{tree.name}",
        worktree=str(tree),
        base=base,
        token="12345678",
    )
    state: ValidationState = {
        "repo_common": git_dir,
        "tree_common": git_dir,
        "head": base,
        "refs": {},
        "status": b"",
        "index": b"",
    }

    monkeypatch.setattr(
        cleanup.wt,
        "common",
        lambda path: state["repo_common"] if path == repo else state["tree_common"],
    )
    monkeypatch.setattr(
        cleanup.wt,
        "ref",
        lambda _path, ref: state["refs"].get(ref, state["head"]),
    )
    monkeypatch.setattr(cleanup.wt, "ensure_worker", lambda _: None)

    def git(_path: Path, *args: str, **_kwargs: Any) -> bytes:
        if args[:2] == ("rev-parse", "--absolute-git-dir"):
            return str(admin).encode()
        if args[0] == "status":
            return state["status"]
        if args[0] == "ls-files":
            return state["index"]
        return b""

    monkeypatch.setattr(cleanup.wt, "git", git)
    return repo, tree, gate, state, admin, base


def _ineligible(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del state, admin
    gate.status = "DONE"


def _active_session(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del state, admin
    gate.session = "active"


def _pending_check(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del state, admin
    gate.pending_check = "verify"


def _wrong_repo_common(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del gate, admin
    state["repo_common"] = Path("/foreign/repository/.git")


def _symlinked_worktree(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del state, admin
    tree = Path(gate.worktree)
    alias = tree.parent / "alias-12345678"
    alias.symlink_to(tree, target_is_directory=True)
    gate.worktree = str(alias)
    gate.branch = f"agent/{alias.name}"


def _missing_token(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del state, admin
    gate.token = ""


def _active_operation(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del gate, state
    (admin / "locked").touch()


def _changed_tip(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del gate, admin
    state["head"] = "b" * 40


def _dirty_worktree(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del gate, admin
    state["status"] = b" M source.py"


def _hidden_index_entry(gate: GateItem, state: ValidationState, admin: Path) -> None:
    del gate, admin
    state["index"] = b"S source.py"


FAULTS: tuple[Callable[[GateItem, ValidationState, Path], None], ...] = (
    _ineligible,
    _active_session,
    _pending_check,
    _wrong_repo_common,
    _symlinked_worktree,
    _missing_token,
    _active_operation,
    _changed_tip,
    _dirty_worktree,
    _hidden_index_entry,
)


def _first_failure(mask: int) -> str:
    if mask & 0b111:
        return "Expected an expired, retired host assignment"
    if mask & 0b111000:
        return "Expected the registered linked worker and primary checkout"
    if mask & (1 << 6):
        return "Worker has an active operation or foreign index"
    if mask & (1 << 7):
        return "Worker tip changed"
    if mask & (1 << 8):
        return "Dirty worker"
    return "Hidden index entries"


def _validate(repo: Path, gate: GateItem, head: str) -> Path:
    return cleanup.validate(repo, gate, head, handoff=None)


def test_validate_accepts_a_clean_registered_retired_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, tree, gate, _, _, head = _validation_case(tmp_path, monkeypatch)

    assert _validate(repo, gate, head) == tree


@pytest.mark.parametrize("fault_mask", FAULT_MASKS)
def test_validate_rejects_every_combination_of_retirement_guard_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault_mask: int,
) -> None:
    repo, _, gate, state, admin, head = _validation_case(tmp_path, monkeypatch)
    for bit, fault in enumerate(FAULTS):
        if fault_mask & (1 << bit):
            fault(gate, state, admin)

    with pytest.raises(ValueError, match=_first_failure(fault_mask)):
        _validate(repo, gate, head)


@pytest.mark.parametrize(
    "fault",
    ["future_expiry", "review_status", "wrong_branch", "different_git_dir", "foreign_index"],
)
def test_validate_rejects_additional_independent_scope_and_index_faults(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    repo, _, gate, state, _, head = _validation_case(tmp_path, monkeypatch)
    if fault == "future_expiry":
        gate.expires = 10**12
    elif fault == "review_status":
        gate.status = "REVIEW"
    elif fault == "wrong_branch":
        gate.branch = "agent/another-worker"
    elif fault == "different_git_dir":
        state["tree_common"] = Path("/foreign/repository/.git")
    else:
        monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "foreign-index"))

    with pytest.raises(ValueError):
        _validate(repo, gate, head)


@pytest.mark.parametrize(
    ("replacement", "head", "expected"),
    [
        ("c" * 40, "a" * 40, "Expected an original superseded handoff"),
        ("c" * 40, "c" * 40, "Expected an original superseded handoff"),
    ],
)
def test_validate_requires_a_replacement_pinned_to_the_original_draft(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    replacement: str,
    head: str,
    expected: str,
) -> None:
    repo, _, gate, state, _, _ = _validation_case(tmp_path, monkeypatch)
    state["head"] = head
    state["refs"][replacement] = replacement
    gate.digest = "" if head == gate.base and replacement != gate.base else "d" * 64

    with pytest.raises(ValueError, match=expected):
        cleanup.validate(
            repo,
            gate,
            head,
            handoff=None,
            replacement=replacement,
        )


def test_replacement_tree_requires_a_full_replacement_different_from_the_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _, gate, state, _, _ = _validation_case(tmp_path, monkeypatch)
    state["refs"][gate.base] = gate.base

    with pytest.raises(ValueError, match="Expected the full replacement commit ID"):
        cleanup.replacement_tree(repo, gate, gate.base, b"")


def test_validate_rejects_a_draft_digest_without_its_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _, gate, _, _, head = _validation_case(tmp_path, monkeypatch)

    with pytest.raises(ValueError, match="Working copies require a replacement"):
        cleanup.retire(
            repo,
            gate,
            head,
            squash=None,
            apply=False,
            task="task",
            draft_digest="d" * 64,
        )
