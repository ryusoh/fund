"""Sync commands from .agents/skills to .claude/commands.

`.agents/skills/<name>/SKILL.md` is the canonical source — the open Agent
Skills format, read natively by Antigravity, Kimi, and Codex.
`.claude/commands/*.md` is generated from it for Claude Code. Edit the
SKILL.md files, never the generated commands; `make sync-check` fails the
gate if the generated copy is stale.
"""

import os
import shutil
import subprocess
from typing import Dict, Tuple

# Constants
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(WORKSPACE_ROOT, ".agents", "skills")
AGENTS_DIR = os.path.join(WORKSPACE_ROOT, ".agents", "agents")
CLAUDE_DIR = os.path.join(WORKSPACE_ROOT, ".claude", "commands")
CLAUDE_AGENTS_DIR = os.path.join(WORKSPACE_ROOT, ".claude", "agents")
CLAUDE_SKILLS_LINK = os.path.join(WORKSPACE_ROOT, ".claude", "skills")


def parse_markdown(content: str) -> Tuple[Dict[str, str], str]:
    """Parse SKILL.md frontmatter and body."""
    yaml_data: Dict[str, str] = {}
    body = ""

    # Split by frontmatter delimiters
    parts = content.split("---", 2)
    if len(parts) >= 3:
        yaml_block = parts[1]
        body = parts[2].strip()
        for line in yaml_block.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                yaml_data[key.strip()] = val.strip().strip('"').strip("'")
    else:
        body = content.strip()

    return yaml_data, body


def main() -> None:
    """Regenerate .claude/commands from the canonical .agents/skills sources."""
    # Ensure target directory exists and is clean
    if os.path.exists(CLAUDE_DIR):
        shutil.rmtree(CLAUDE_DIR)
    os.makedirs(CLAUDE_DIR, exist_ok=True)

    if os.path.exists(SKILLS_DIR):
        for entry in sorted(os.listdir(SKILLS_DIR)):
            skill_dir = os.path.join(SKILLS_DIR, entry)
            skill_md_path = os.path.join(skill_dir, "SKILL.md")
            if not os.path.isdir(skill_dir) or not os.path.exists(skill_md_path):
                continue

            with open(skill_md_path, "r", encoding="utf-8") as f:
                content = f.read()

            yaml_data, body = parse_markdown(content)
            description = yaml_data.get("description", "")
            arg_hint = yaml_data.get("argument-hint", "")

            # Agent Skills use {{args}} placeholders; Claude uses $ARGUMENTS.
            body = body.replace("{{args}}", "$ARGUMENTS")

            command_path = os.path.join(CLAUDE_DIR, f"{entry}.md")
            with open(command_path, "w", encoding="utf-8") as f:
                f.write("---\n")
                f.write(f"description: {description}\n")
                if arg_hint:
                    # Quote as a YAML string: values often start with `[`/`<`,
                    # which a bare scalar would parse as an array/tag, not a string.
                    safe_hint = arg_hint.replace("\\", "\\\\").replace('"', '\\"')
                    f.write(f'argument-hint: "{safe_hint}"\n')
                f.write("---\n\n")
                f.write(body)
                f.write("\n")

    sync_agents()
    format_generated_commands()
    ensure_skills_symlink()

    print("Successfully synchronized Agent Skills and subagents to Claude Code.")


def sync_agents() -> None:
    """Mirror canonical .agents/agents/*.md definitions into .claude/agents/."""
    if os.path.exists(CLAUDE_AGENTS_DIR):
        shutil.rmtree(CLAUDE_AGENTS_DIR)
    os.makedirs(CLAUDE_AGENTS_DIR, exist_ok=True)

    if not os.path.isdir(AGENTS_DIR):
        return

    for entry in sorted(os.listdir(AGENTS_DIR)):
        if not entry.endswith(".md"):
            continue
        src = os.path.join(AGENTS_DIR, entry)
        if not os.path.isfile(src):
            continue
        dst = os.path.join(CLAUDE_AGENTS_DIR, entry)
        with open(src, "r", encoding="utf-8") as f_in:
            content = f_in.read()
        with open(dst, "w", encoding="utf-8") as f_out:
            f_out.write(content)


def ensure_skills_symlink() -> None:
    """Ensure .claude/skills symlink exists pointing to ../.agents/skills."""
    claude_base = os.path.join(WORKSPACE_ROOT, ".claude")
    os.makedirs(claude_base, exist_ok=True)
    if not os.path.exists(CLAUDE_SKILLS_LINK) and not os.path.islink(CLAUDE_SKILLS_LINK):
        try:
            os.symlink(os.path.join("..", ".agents", "skills"), CLAUDE_SKILLS_LINK)
        except OSError:
            pass


def format_generated_commands() -> None:
    """Format generated commands with prettier so output matches the pre-commit hook.

    Without this, the lint-staged prettier pass reformats the generated Markdown
    after it lands, so a fresh sync always shows phantom drift against the
    committed files. Mirror the hook's exact invocation to keep sync idempotent.
    Degrade gracefully if prettier/npx is unavailable (script stays stdlib-only).
    """
    local_prettier = os.path.join(WORKSPACE_ROOT, "node_modules", ".bin", "prettier")
    cmd = (
        [
            local_prettier,
            "--write",
            "--ignore-path",
            ".prettierignore",
            CLAUDE_DIR,
            CLAUDE_AGENTS_DIR,
        ]
        if os.path.isfile(local_prettier)
        else [
            "npx",
            "prettier",
            "--write",
            "--ignore-path",
            ".prettierignore",
            CLAUDE_DIR,
            CLAUDE_AGENTS_DIR,
        ]
    )
    try:
        subprocess.run(
            cmd,
            cwd=WORKSPACE_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        print("Warning: npx not found; skipping prettier formatting of generated commands.")
    except subprocess.CalledProcessError as exc:
        print(f"Warning: prettier failed on generated commands:\n{exc.stderr}")


if __name__ == "__main__":
    main()
