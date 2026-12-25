"""Preflight never contacts a remote or displays an unexpected remote URL."""

import subprocess

import pytest

from scripts.agents import preflight


def test_known_target(monkeypatch):
    values = iter(["git@github.com:ryusoh/fund.git", "feat/task", "abc123"])
    monkeypatch.setattr(preflight, "git", lambda *_: next(values))
    assert "feat/task at abc123" in preflight.publication()


@pytest.mark.parametrize("branch", ["", "main", "master"])
def test_non_review_branch(monkeypatch, branch):
    values = iter(["https://github.com/ryusoh/fund.git", branch])
    monkeypatch.setattr(preflight, "git", lambda *_: next(values))
    with pytest.raises(ValueError, match="dedicated"):
        preflight.publication()


@pytest.mark.parametrize(
    "origin",
    ["https://secret@github.com/ryusoh/fund", "https://github.com/ryusoh/fund.git\nsecret"],
)
def test_unknown_target_and_blocked_socket(monkeypatch, capsys, origin):
    monkeypatch.setattr(preflight, "git", lambda *_: origin)

    def blocked():
        raise PermissionError()

    monkeypatch.setattr(preflight.socket, "socket", blocked)
    assert preflight.main() == 1
    output = capsys.readouterr().out
    assert "secret" not in output and "TCP blocked" in output


def test_missing_remote(monkeypatch, capsys):
    def missing(*_):
        raise subprocess.CalledProcessError(2, "git")

    monkeypatch.setattr(preflight, "git", missing)
    assert preflight.main() == 1
    assert "Cannot resolve" in capsys.readouterr().out
