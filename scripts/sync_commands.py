"""Generate Claude files and Codex reviewers from .agents or compare it without touching the checkout."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = ("commands", "agents", "rules")
CONFIGS = ("settings.json", "launch.json")
LINK = Path("../.agents/skills")


def parse_markdown(content: str) -> tuple[dict[str, str], str]:
    """Parse skill frontmatter and body."""
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content.strip()
    meta = {}
    for line in parts[1].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip("\"'")
    return meta, parts[2].strip()


def command(skill: Path) -> str:
    meta, body = parse_markdown(skill.read_text(encoding="utf-8"))
    lines = ["---", f"description: {meta.get('description', '')}"]
    if hint := meta.get("argument-hint"):
        hint = hint.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'argument-hint: "{hint}"')
    lines.extend(["---", "", body.replace("{{args}}", "$ARGUMENTS"), ""])
    return "\n".join(lines)


def ensure_skills_symlink() -> None:
    link = Path(WORKSPACE_ROOT) / ".claude/skills"
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() and link.readlink() != LINK:
        link.unlink()
    if not link.is_symlink():
        link.symlink_to(LINK)


def format_generated_commands(out: Path) -> None:
    prettier = Path(WORKSPACE_ROOT) / "node_modules/.bin/prettier"
    files = [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()]
    if files:
        subprocess.run(
            [
                str(prettier),
                "--write",
                "--log-level",
                "warn",
                "--config",
                str(Path(WORKSPACE_ROOT) / ".prettierrc.cjs"),
                *files,
            ],
            cwd=out,
            check=True,
        )


def codex_agent(path: Path) -> str:
    meta, body = parse_markdown(path.read_text(encoding="utf-8"))
    if meta.get("name") != path.stem or not meta.get("description") or not body:
        raise ValueError(f"{path}: expected a matching name, description and instructions")
    if tools := meta.get("tools"):
        body += f"\n\nLimit tool use to these operations: {tools}"
    fields = {
        "name": meta["name"],
        "description": meta["description"],
        "sandbox_mode": "read-only",
        "developer_instructions": body,
    }
    return "".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in fields.items()
    )


def render(root: Path) -> None:
    out = root / ".claude"
    out.mkdir()
    reviewers = root / ".codex/agents"
    reviewers.mkdir(parents=True)
    source = Path(WORKSPACE_ROOT) / ".agents"
    for directory in DIRECTORIES:
        (out / directory).mkdir()
    for skill in (source / "skills").glob("*/SKILL.md"):
        (out / "commands" / f"{skill.parent.name}.md").write_text(command(skill), encoding="utf-8")
    for directory in ("agents", "rules"):
        for path in (source / directory).glob("*.md"):
            shutil.copyfile(path, out / directory / path.name)
    for filename in CONFIGS:
        if (source / filename).exists():
            shutil.copyfile(source / filename, out / filename)
    for agent in (source / "agents").glob("*.md"):
        (reviewers / f"{agent.stem}.toml").write_text(codex_agent(agent), encoding="utf-8")
    format_generated_commands(out)


def generated(root: Path) -> dict[Path, bytes]:
    paths = [root / ".claude" / filename for filename in CONFIGS]
    paths.extend((root / ".codex/agents").glob("*.toml"))
    for directory in DIRECTORIES:
        paths.extend((root / ".claude" / directory).rglob("*"))
    return {p.relative_to(root): p.read_bytes() for p in paths if p.is_file()}


def main(check: bool = False) -> int:
    target = Path(WORKSPACE_ROOT)
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        render(out)
        expected, actual = generated(out), generated(target)
    link = target / ".claude/skills"
    if check:
        if expected != actual or not link.is_symlink() or link.readlink() != LINK:
            print("Claude or Codex files stale. Run python3 scripts/sync_commands.py")
            return 1
        print("Claude and Codex files up to date")
        return 0
    ensure_skills_symlink()
    for path, data in expected.items():
        if actual.get(path) != data:
            dest = target / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
                tmp.write(data)
            os.chmod(tmp.name, 0o644)
            os.replace(tmp.name, dest)
    for path in actual.keys() - expected.keys():
        (target / path).unlink()
    print("Synchronized Claude and Codex files")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    raise SystemExit(main(parser.parse_args().check))
