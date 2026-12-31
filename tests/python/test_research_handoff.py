"""A green engineering check cannot resolve research requests."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts.agents import research_handoff as handoff


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def write(name, text):
    path = Path(name)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(text)


def commit(message):
    git("add", ".")
    git("commit", "-qm", message)
    return git("rev-parse", "HEAD")


@pytest.fixture
def history(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    git("init", "-q", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    for path in handoff.INPUTS:
        write(f"{path}/file" if "." not in path else path, "old")
    write("docs/thesis/ABC.md", "old")
    write("docs/research/source.md", "evidence")
    write("data/analysis/ABC.json", "old")
    write("valuation/assumptions/ABC.json", "old")
    parent = commit("base")
    git("switch", "-qc", "draft")
    write("docs/thesis/ABC.md", "new")
    write("valuation/evidence/ZYX.jsonl", "new")
    head = commit("one")
    git("switch", "-q", "main")
    write("data/analysis/ABC.json", "fresh")
    return commit("new publication"), head, parent


def test_replay_on_new_main(history, monkeypatch, capsys):
    base, head, _ = history
    seen = []

    def verify(**options):
        root = options["repo_root"]
        seen.append(root)
        assert (root / "docs/thesis/ABC.md").read_text() == "new"
        assert (root / "docs/research/source.md").is_file()
        assert (options["analysis_dir"] / "ABC.json").read_text() == "fresh"
        assert options["base_ref"] == base
        return dict(
            mode="git-diff",
            resolvedBaseRef=base,
            tickers=[
                dict(
                    ticker=options["ticker"],
                    found=True,
                    researchRequests={"forecast": "private content"},
                    hardFailures=[],
                )
            ],
        )

    monkeypatch.setattr(handoff, "verify_universe", verify)
    assert handoff.main([base, head]) == 0
    result = capsys.readouterr().out
    assert 'ABC' in result and 'ZYX' in result and 'forecast' in result
    assert 'private' not in result and 'diagnostic' in result
    assert base in result and head in result
    assert len(seen) == 2 and not seen[0].exists()
    assert git("status", "--porcelain") == "" and git("rev-parse", "HEAD") == base


@pytest.mark.parametrize("bad", ["link", "code", "deleted", "unpaired", "merge", "conflict"])
def test_reject_unsafe_or_ambiguous_history(history, bad):
    base, head, parent = history
    git("switch", "-qc", "other", parent)
    if bad == "link":
        Path("docs/thesis/LINK.md").symlink_to("ABC.md")
    if bad == "code":
        write("scripts/extra.py", "raise AssertionError")
    if bad == "deleted":
        Path("docs/thesis/ABC.md").unlink()
    if bad == "unpaired":
        write("valuation/assumptions/ABC.json", "unpaired")
    if bad == "merge":
        git("merge", "-q", "--no-ff", "--no-edit", head)
    if bad == "conflict":
        write("data/analysis/ABC.json", "different")
        write("valuation/assumptions/ABC.json", "different")
    other = git("rev-parse", "HEAD") if bad == "merge" else commit("unsafe")
    git("switch", "-q", "main")
    assert handoff.main([base, other]) == 1


def test_unpinned_or_stale(history):
    base, head, parent = history
    for args in [(parent, head), (base, "draft"), (base, base)]:
        assert handoff.main(list(args)) == 1


def test_incomplete_diagnostic(history, monkeypatch):
    base, head, _ = history
    monkeypatch.setattr(handoff, "verify_universe", lambda **kw: dict(mode="static"))
    assert handoff.main([base, head]) == 1


@pytest.mark.parametrize("stale", [True, False])
def test_projection_pair(tmp_path, monkeypatch, stale):
    monkeypatch.chdir(tmp_path)
    source = dict(
        symbol="ABC",
        position={},
        model=dict(preferences={"eps": 2}),
        scenarios=[{"id": "base", "valuation": {"exitPe": 15}}],
    )
    write("valuation/assumptions/ABC.json", json.dumps(source))
    if stale:
        source["model"]["preferences"]["eps"] = 1
    write("data/analysis/ABC.json", json.dumps(dict(source, derived={})))
    if stale:
        with pytest.raises(ValueError, match="projection"):
            handoff.check_projection(tmp_path, "ABC")
    else:
        handoff.check_projection(tmp_path, "ABC")
