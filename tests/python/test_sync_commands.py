"""Tests for scripts.sync_commands.

`.agents/skills/<name>/SKILL.md` is the canonical source; `.claude/commands/`
is generated. See docs/agents/command-skill-sync.md.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.sync_commands import ensure_skills_symlink, main, parse_markdown


def test_parse_markdown() -> None:
    content = """---
name: ship
description: Ship a branch
argument-hint: "<branch_name>"
---

You are tasked with shipping the branch: **{{args}}**.
"""
    yaml_data, body = parse_markdown(content)
    assert yaml_data == {
        "name": "ship",
        "description": "Ship a branch",
        "argument-hint": "<branch_name>",
    }
    assert body == "You are tasked with shipping the branch: **{{args}}**."


def _run_main(skills_dir: Path, claude_dir: Path) -> None:
    # Patch out all repo-root paths and prettier so the test is hermetic and fast.
    tmp_root = skills_dir.parents[1]
    with (
        patch("scripts.sync_commands.WORKSPACE_ROOT", str(tmp_root)),
        patch("scripts.sync_commands.format_generated_commands"),
    ):
        main()


def test_verify_skill_matches_generated_command(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    path = Path(".agents/skills/verify/SKILL.md")
    source = (root / path).read_text(encoding="utf-8")
    skill = tmp_path / path
    skill.parent.mkdir(parents=True)
    skill.write_text(source, encoding="utf-8")
    commands = tmp_path / ".claude/commands"
    _run_main(tmp_path / ".agents/skills", commands)

    generated = (commands / "verify.md").read_text(encoding="utf-8")
    meta, body = parse_markdown(generated)
    assert meta["argument-hint"] == "<base> [ticker]"
    assert "$ARGUMENTS" in body and "{{args}}" not in body
    assert body == parse_markdown(source)[1].replace("{{args}}", "$ARGUMENTS")
    checked_in = (root / ".claude/commands/verify.md").read_text(encoding="utf-8")
    assert (meta, body) == parse_markdown(checked_in)


def test_main_generates_commands_from_skills(tmp_path: Path) -> None:
    skills_dir = tmp_path / ".agents" / "skills"
    claude_dir = tmp_path / ".claude" / "commands"

    jules_dir = skills_dir / "jules-persona"
    jules_dir.mkdir(parents=True)
    (jules_dir / "SKILL.md").write_text(
        "---\nname: jules-persona\ndescription: Jules Persona\n---\nHello Jules",
        encoding="utf-8",
    )

    ship_dir = skills_dir / "ship"
    ship_dir.mkdir(parents=True)
    (ship_dir / "SKILL.md").write_text(
        '---\nname: ship\ndescription: Ship Claude\nargument-hint: "<branch_name>"\n---\n'
        "Ship **{{args}}** now.",
        encoding="utf-8",
    )

    _run_main(skills_dir, claude_dir)

    assert (claude_dir / "jules-persona.md").exists()
    assert (claude_dir / "ship.md").exists()

    jules_content = (claude_dir / "jules-persona.md").read_text(encoding="utf-8")
    assert "description: Jules Persona" in jules_content
    assert "Hello Jules" in jules_content
    assert "name:" not in jules_content

    ship_content = (claude_dir / "ship.md").read_text(encoding="utf-8")
    assert "description: Ship Claude" in ship_content


def test_non_skill_entries_are_ignored(tmp_path: Path) -> None:
    """A skills-dir entry without a SKILL.md must not produce a command."""
    skills_dir = tmp_path / ".agents" / "skills"
    claude_dir = tmp_path / ".claude" / "commands"
    skills_dir.mkdir(parents=True)

    ship_dir = skills_dir / "ship"
    ship_dir.mkdir(parents=True)
    (ship_dir / "SKILL.md").write_text(
        "---\nname: ship\ndescription: Ship Claude\n---\nHello Claude Ship",
        encoding="utf-8",
    )
    # A stray file (not a skill directory) must be ignored.
    (skills_dir / "README.md").write_text("not a skill", encoding="utf-8")

    _run_main(skills_dir, claude_dir)

    ship_content = (claude_dir / "ship.md").read_text(encoding="utf-8")
    assert "description: Ship Claude" in ship_content
    assert not (claude_dir / "README.md").exists()


def test_arguments_placeholder_is_translated(tmp_path: Path) -> None:
    """{{args}} (Agent Skills) must become $ARGUMENTS (Claude)."""
    skills_dir = tmp_path / ".agents" / "skills"
    claude_dir = tmp_path / ".claude" / "commands"
    ship_dir = skills_dir / "ship"
    ship_dir.mkdir(parents=True)
    (ship_dir / "SKILL.md").write_text(
        "---\nname: ship\ndescription: Ship\n---\nShip **{{args}}** now.",
        encoding="utf-8",
    )

    _run_main(skills_dir, claude_dir)

    content = (claude_dir / "ship.md").read_text(encoding="utf-8")
    assert "Ship **$ARGUMENTS** now." in content
    assert "{{args}}" not in content


def test_argument_hint_is_quoted_string(tmp_path: Path) -> None:
    """A bare `argument-hint: [..]` parses as a YAML array, not a string."""
    skills_dir = tmp_path / ".agents" / "skills"
    claude_dir = tmp_path / ".claude" / "commands"
    retro_dir = skills_dir / "retro"
    retro_dir.mkdir(parents=True)
    (retro_dir / "SKILL.md").write_text(
        '---\nname: retro\ndescription: Retro\nargument-hint: "[optional focus]"\n---\nbody',
        encoding="utf-8",
    )

    _run_main(skills_dir, claude_dir)

    content = (claude_dir / "retro.md").read_text(encoding="utf-8")
    assert 'argument-hint: "[optional focus]"' in content


def test_ensure_skills_symlink(tmp_path: Path) -> None:
    """ensure_skills_symlink creates the symlink idempotently."""
    claude_skills_link = tmp_path / ".claude" / "skills"
    with (patch("scripts.sync_commands.WORKSPACE_ROOT", str(tmp_path)),):
        ensure_skills_symlink()
        assert claude_skills_link.is_symlink()
        assert claude_skills_link.readlink() == Path("..") / ".agents" / "skills"

        # Calling again should be idempotent without error
        ensure_skills_symlink()
        assert claude_skills_link.is_symlink()


def test_sync_rules_and_configs(tmp_path: Path) -> None:
    """main() mirrors .agents/rules/*.md and .agents JSON configs into .claude/."""
    agents_dir = tmp_path / ".agents"
    skills_dir = agents_dir / "skills"
    rules_dir = agents_dir / "rules"
    skills_dir.mkdir(parents=True)
    rules_dir.mkdir(parents=True)

    (rules_dir / "frontend-js.md").write_text(
        '---\npaths:\n  - "js/**"\n---\n\n# JS Rules\n',
        encoding="utf-8",
    )
    launch = agents_dir / "launch.json"
    launch.write_text('{"configurations": []}\n', encoding="utf-8")
    (agents_dir / "settings.json").write_text('{"permissions": {}}\n', encoding="utf-8")

    claude_dir = tmp_path / ".claude" / "commands"
    _run_main(skills_dir, claude_dir)

    mirrored_rule = tmp_path / ".claude" / "rules" / "frontend-js.md"
    mirrored_settings = tmp_path / ".claude" / "settings.json"
    assert (tmp_path / ".claude/launch.json").read_bytes() == launch.read_bytes()
    assert mirrored_rule.is_file()
    assert "# JS Rules" in mirrored_rule.read_text(encoding="utf-8")
    assert mirrored_settings.is_file()
    assert '"permissions"' in mirrored_settings.read_text(encoding="utf-8")


def test_check_preserves_stale_files(tmp_path: Path) -> None:
    skill = tmp_path / ".agents/skills/demo/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("demo")
    with (
        patch("scripts.sync_commands.WORKSPACE_ROOT", tmp_path),
        patch("scripts.sync_commands.format_generated_commands"),
    ):
        assert main(check=True) == 1
        assert not (tmp_path / ".claude").exists()
        assert main() == main(check=True) == 0
        stale = tmp_path / ".claude/commands/extra.md"
        stale.write_text("old")
        assert main(check=True) == 1
        assert stale.read_text() == "old"
        assert main() == 0
        assert not stale.exists()


def test_codex_reviewers_sync_and_drift(tmp_path: Path) -> None:
    agent = tmp_path / ".agents/agents/reviewer.md"
    agent.parent.mkdir(parents=True)
    body = 'Review "quoted" paths.\nCheck C:\\data and 日本語.'
    agent.write_text(
        "---\nname: reviewer\ndescription: Check work\ntools: Read, Grep\n---\n" + body,
        encoding="utf-8",
    )
    reviewer = tmp_path / ".codex/agents/reviewer.toml"
    hooks = tmp_path / ".codex/hooks.json"
    hooks.parent.mkdir()
    hooks.write_text("{}")
    with (
        patch("scripts.sync_commands.WORKSPACE_ROOT", tmp_path),
        patch("scripts.sync_commands.format_generated_commands"),
    ):
        assert main() == main(check=True) == 0
        assert tomllib.loads(reviewer.read_text(encoding="utf-8")) == {
            "name": "reviewer",
            "description": "Check work",
            "sandbox_mode": "read-only",
            "developer_instructions": body + "\n\nLimit tool use to these operations: Read, Grep",
        }
        reviewer.unlink()
        assert main(check=True) == 1
        assert not reviewer.exists()
        reviewer.write_text("drift")
        assert main(check=True) == 1
        assert reviewer.read_text() == "drift"
        assert main() == main(check=True) == 0
        agent.unlink()
        assert main(check=True) == 1
        assert reviewer.exists()
        assert main() == main(check=True) == 0
        assert not reviewer.exists()
        assert hooks.read_text() == "{}"


def test_invalid_agent_fails_before_sync(tmp_path: Path) -> None:
    agent = tmp_path / ".agents/agents/reviewer.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: reviewer\n---\nMissing description")
    with (
        patch("scripts.sync_commands.WORKSPACE_ROOT", tmp_path),
        pytest.raises(ValueError, match="reviewer.md"),
    ):
        main()
    assert not (tmp_path / ".codex").exists()
