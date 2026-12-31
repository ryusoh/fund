"""Archive an idle local coordinator branch after verifying its PR squash."""

import argparse
import re
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.cleanup import delivery
from scripts.agents.registry import registry
from scripts.agents.retire import integration_head


def _check_operations(common: Path, branch: str, ref: str) -> None:
    # A detached HEAD can still reserve a branch until an operation finishes.
    markers = (
        "BISECT_START",
        "rebase-merge/head-name",
        "rebase-apply/head-name",
        "rebase-merge/update-refs",
    )
    linked = common / "worktrees"
    for admin in [common, *(linked.iterdir() if linked.exists() else ())]:
        for name in markers:
            marker = admin / name
            if marker.exists() and {branch.encode(), ref.encode()}.intersection(
                marker.read_bytes().splitlines()
            ):
                raise ValueError("Topic is in use by an ongoing operation")


def _idle(repo: Path, branch: str, head: str) -> None:
    ref = "refs/heads/" + branch
    if (
        wt.common(repo).parent != repo
        or wt.git(repo, "symbolic-ref", "HEAD").strip() != b"refs/heads/main"
    ):
        raise ValueError("Run in the primary checkout on main")
    info = wt.git(
        repo, "for-each-ref", "--format=%(refname) %(objectname) %(symref) %(worktreepath)", ref
    )
    if info != f"{ref} {head}  \n".encode():
        raise ValueError("Expected an idle direct local branch at the pinned head")
    _check_operations(wt.common(repo), branch, ref)
    links = wt.git(repo, "for-each-ref", "--format=%(symref)%0a%(upstream)")
    if ref.encode() in links.splitlines():
        raise ValueError("Another ref depends on this topic")
    # Other labels on the identical commit have no additional work.
    descendants = wt.git(
        repo, "for-each-ref", "--format=%(objectname)", "--contains", head, "refs/heads"
    )
    if set(descendants.splitlines()) != {head.encode()}:
        raise ValueError("A local branch builds on this head")


def retire(repo: Path, branch: str, head: str, squash: str, pr: int, apply: bool) -> str:
    if not re.fullmatch(r"(?:codex|review)/[A-Za-z0-9][A-Za-z0-9._-]*", branch):
        raise ValueError("Expected a local codex or review topic")
    wt.git(repo, "check-ref-format", "refs/heads/" + branch)
    _idle(repo, branch, head)
    tip = delivery(repo, head, squash)
    if integration_head(repo, squash, pr) != head:
        raise ValueError("PR head differs from the local branch")
    remote = wt.git(
        repo, "ls-remote", "--heads", "origin", "refs/heads/main", "refs/heads/" + branch
    )
    if remote.split() != [tip.encode(), b"refs/heads/main"]:
        raise ValueError("Origin main changed or the remote topic still exists")
    archive = f"refs/fund/archive/pr-{pr}/{head}"
    with registry(repo) as states:
        if any(g.branch == branch for state in states.values() for g in state.gates):
            raise ValueError("Preserve registered branches")
        _idle(repo, branch, head)
        if not apply:
            return f"Would archive {branch} at {archive} and remove the local branch"
        transaction = (
            f"verify refs/heads/main {tip}\n"
            f"verify refs/remotes/origin/main {tip}\n"
            f"create {archive} {head}\n"
            f"delete refs/heads/{branch} {head}\n"
        )
        wt.git(repo, "update-ref", "--stdin", "--no-deref", patch=transaction.encode())
    return f"Retired {branch}. Recover with git branch {branch} {archive}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch")
    parser.add_argument("--head", required=True)
    parser.add_argument("--squash", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(retire(Path.cwd(), args.branch, args.head, args.squash, args.pr, args.apply))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
