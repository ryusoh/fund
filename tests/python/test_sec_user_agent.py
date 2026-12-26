"""Exercise the sourced SEC helper in isolated shells with synthetic contacts."""

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

HELPER = Path(__file__).parents[2] / "scripts/agents/sec_user_agent.sh"
CONTACT = "Example User contact@example.test"


def resolve(tmp_path, *, email="contact@example.test", override="", environment=""):
    # Substitute only the authorized fingerprint. No developer credentials or Git history.
    digest = hashlib.sha256(CONTACT.encode()).hexdigest()
    shell, count = re.subn(r"[0-9a-f]{64}", digest, HELPER.read_text())
    assert count == 1
    (tmp_path / "helper.sh").write_text(shell)
    if override:
        local = tmp_path / ".agents/state/sec_user_agent.sh"
        local.parent.mkdir(parents=True)
        local.write_text(f'SEC_USER_AGENT="{override}"\n')
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(tmp_path.parent),
        "GIT_CONFIG_COUNT": "2",
        "GIT_CONFIG_KEY_0": "user.name",
        "GIT_CONFIG_VALUE_0": "Example User",
        "GIT_CONFIG_KEY_1": "user.email",
        "GIT_CONFIG_VALUE_1": email,
        "SEC_USER_AGENT": environment,
    }
    return subprocess.run(
        ["bash", "-uc", "source helper.sh; status=$?; printenv SEC_USER_AGENT; exit $status"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_reuses_only_approved_contact(tmp_path):
    result = resolve(tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == CONTACT
    assert not result.stderr
    assert not (tmp_path / ".agents").exists()


@pytest.mark.parametrize("email", ["", "other@example.test"])
def test_unknown_contact_is_never_exported_or_printed(tmp_path, email):
    result = resolve(tmp_path, email=email)
    assert result.returncode != 0
    assert not result.stdout
    assert "No approved SEC contact" in result.stderr
    assert "Example User" not in result.stderr and "@example.test" not in result.stderr


@pytest.mark.parametrize("environment", ["", "  ", "Explicit Override explicit@example.test"])
def test_contact_priority(tmp_path, environment):
    local = "Local Override local@example.test"
    result = resolve(tmp_path, environment=environment, override=local)
    assert result.returncode == 0
    assert result.stdout.strip() == (environment.strip() or local)


def test_blank_override_uses_approved_git_contact(tmp_path):
    result = resolve(tmp_path, override="   ")
    assert result.returncode == 0
    assert result.stdout.strip() == CONTACT


def test_failed_override_leaves_no_export(tmp_path):
    local = tmp_path / ".agents/state/sec_user_agent.sh"
    local.parent.mkdir(parents=True)
    local.write_text('export SEC_USER_AGENT="Incomplete user@example.test"\nreturn 1\n')
    result = resolve(tmp_path)
    assert result.returncode != 0
    assert not result.stdout
