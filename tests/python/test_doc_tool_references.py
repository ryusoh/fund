"""Verify that tool and script files referenced in agent docs and skills exist on disk.

Ensures automated cleanup bots (e.g. Janitor) and refactors never delete
standalone CLI tools, pipeline scripts, or helpers that are referenced by agent
workflows, skills, or documentation.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Regex pattern to extract scripts/, bin/, or tools/ paths from markdown text
SCRIPT_PATH_PATTERN = re.compile(
    r"(?<!venv/)(?<!/)\b((?:scripts|bin|tools)/[a-zA-Z0-9_\-/\.]+\.(?:py|sh|mjs|js|ts|cjs)|bin/(?:fund|portfolio|holdings|update-all))\b"
)

# Regex pattern to extract python -m module references (e.g. python3 -m scripts.agents.gate_guard)
PYTHON_MODULE_PATTERN = re.compile(r"python3\s+-m\s+(scripts\.[a-zA-Z0-9_\.]+)")

# Regex pattern to extract docs/ markdown paths (e.g. docs/fermat-pascal-kelly-system.md)
DOC_PATH_PATTERN = re.compile(r"(?<!/)\bdocs/([a-zA-Z0-9_\-/\.]+\.md)\b")

# Backticked `make <target>` invocations (e.g. `make precommit-fix`, `make test-js FILE=...`)
MAKE_TARGET_PATTERN = re.compile(r"`make\s+([a-zA-Z0-9_-]+)(?:\s[^`]*)?`")

# Keep AGENTS.md compact (~100 lines / <= 10 KB) so it acts as a fast routing map.
AGENTS_MD_MAX_BYTES = 10_000


SYNC_SKILL = REPO_ROOT / ".agents/skills/sibling-repo-sync"
SIBLING_PROFILES = {
    SYNC_SKILL / "references" / f"{repo}.md" for repo in ("anki", "networking", "ryusoh.github.io")
}


def test_sibling_sync_routes_to_existing_profiles() -> None:
    guidance = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert guidance.count("`sibling-repo-sync`") == 1
    assert "incoming syncs" in guidance
    skill = (SYNC_SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert set((SYNC_SKILL / "references").glob("*.md")) == SIBLING_PROFILES
    for profile in SIBLING_PROFILES:
        assert profile.name in skill
        assert profile.read_text(encoding="utf-8").strip()


def _collect_markdown_files() -> list[Path]:
    """Collect AGENTS.md, DESIGN.md, path-scoped rules, and agent skill definitions."""
    md_files = [REPO_ROOT / "AGENTS.md", REPO_ROOT / "DESIGN.md"]

    rules_dir = REPO_ROOT / ".agents" / "rules"
    if rules_dir.is_dir():
        md_files.extend(sorted(rules_dir.rglob("*.md")))

    skills_dir = REPO_ROOT / ".agents" / "skills"
    if skills_dir.is_dir():
        for f in sorted(skills_dir.rglob("*.md")):
            # sibling-repo-sync describes foreign sibling repo scripts (e.g. ryusoh.github.io run-npx.sh)
            if f == SYNC_SKILL / "SKILL.md" or f in SIBLING_PROFILES:
                continue
            md_files.append(f)

    return [f for f in md_files if f.is_file()]


def test_documented_tool_scripts_exist() -> None:
    """All scripts in scripts/, bin/, tools/ referenced by agent docs must exist on disk."""
    md_files = _collect_markdown_files()
    assert md_files, "No markdown documentation files found to validate."

    missing_refs: list[str] = []

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")

        for path_match in SCRIPT_PATH_PATTERN.findall(content):
            script_path = REPO_ROOT / path_match
            if not script_path.exists():
                missing_refs.append(
                    f"{md_file.relative_to(REPO_ROOT)} references missing script: {path_match}"
                )

        for mod_match in PYTHON_MODULE_PATTERN.findall(content):
            mod_rel_path = mod_match.replace(".", "/") + ".py"
            mod_path = REPO_ROOT / mod_rel_path
            mod_dir = REPO_ROOT / mod_match.replace(".", "/")
            if not (mod_path.is_file() or (mod_dir / "__init__.py").is_file()):
                missing_refs.append(
                    f"{md_file.relative_to(REPO_ROOT)} references missing module: {mod_match} ({mod_rel_path})"
                )

    assert (
        not missing_refs
    ), f"Found {len(missing_refs)} missing script reference(s) in documentation:\n" + "\n".join(
        missing_refs
    )


def test_core_infrastructure_tools_exist() -> None:
    """Explicitly verify critical infrastructure tools and scripts exist."""
    core_tools = [
        "scripts/agents/gate_guard.py",
        "scripts/agents/prior_prs.py",
        "scripts/agents/coverage_rank.py",
        "scripts/agents/check_commit_message.py",
        "scripts/agents/doc_structure.py",
        "scripts/agents/check_thinking_comments.py",
        "scripts/agents/check_mutation_ratchet.py",
        "scripts/sync_commands.py",
        "bin/fund",
        "bin/portfolio",
        "bin/holdings",
        "bin/update-all",
    ]

    missing = [tool for tool in core_tools if not (REPO_ROOT / tool).exists()]
    assert not missing, f"Core infrastructure tools missing: {missing}"


def test_documented_doc_files_exist() -> None:
    """All docs/*.md paths referenced by agent docs and skills must exist on disk."""
    md_files = _collect_markdown_files()
    assert md_files, "No markdown documentation files found to validate."

    missing_refs: list[str] = []

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")

        for doc_match in DOC_PATH_PATTERN.findall(content):
            doc_path = REPO_ROOT / "docs" / doc_match
            if not doc_path.exists():
                missing_refs.append(
                    f"{md_file.relative_to(REPO_ROOT)} references missing doc: docs/{doc_match}"
                )

    assert (
        not missing_refs
    ), f"Found {len(missing_refs)} missing doc reference(s) in documentation:\n" + "\n".join(
        missing_refs
    )


def test_agents_md_size_budget() -> None:
    """AGENTS.md must stay under the auto-load byte ceiling to avoid truncation."""
    agents_path = REPO_ROOT / "AGENTS.md"
    size = agents_path.stat().st_size
    assert size <= AGENTS_MD_MAX_BYTES, (
        f"AGENTS.md is {size} bytes (budget: {AGENTS_MD_MAX_BYTES}); "
        "offload verbose subsystem prose to docs/agents/subsystem-landmines.md."
    )


def test_documented_make_targets_exist() -> None:
    """Every backticked `make <target>` in agent docs and skills must exist in Makefile."""
    makefile_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    targets = set(re.findall(r"^([a-zA-Z0-9_-]+)\s*:", makefile_text, re.MULTILINE))
    phony_match = re.search(r"^\.PHONY:\s*(.+)$", makefile_text, re.MULTILINE)
    if phony_match:
        targets.update(phony_match.group(1).split())

    md_files = _collect_markdown_files()
    docs_readme = REPO_ROOT / "docs" / "README.md"
    if docs_readme.is_file():
        md_files.append(docs_readme)

    missing_targets: list[str] = []
    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        for target in MAKE_TARGET_PATTERN.findall(content):
            if target not in targets:
                missing_targets.append(
                    f"{md_file.relative_to(REPO_ROOT)} references unknown make target: make {target}"
                )

    assert (
        not missing_targets
    ), f"Found {len(missing_targets)} missing make target reference(s):\n" + "\n".join(
        missing_targets
    )
