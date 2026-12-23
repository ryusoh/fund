"""Generate the Claude mirror from .agents or compare it without touching the checkout."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = ("commands", "agents", "rules")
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


def render(out: Path) -> None:
    source = Path(WORKSPACE_ROOT) / ".agents"
    for directory in DIRECTORIES:
        (out / directory).mkdir()
    for skill in (source / "skills").glob("*/SKILL.md"):
        (out / "commands" / f"{skill.parent.name}.md").write_text(command(skill), encoding="utf-8")
    for directory in ("agents", "rules"):
        for path in (source / directory).glob("*.md"):
            shutil.copyfile(path, out / directory / path.name)
    if (source / "settings.json").exists():
        shutil.copyfile(source / "settings.json", out / "settings.json")
    format_generated_commands(out)


def generated(root: Path) -> dict[Path, bytes]:
    paths = [root / "settings.json"]
    for directory in DIRECTORIES:
        paths.extend((root / directory).rglob("*"))
    return {p.relative_to(root): p.read_bytes() for p in paths if p.is_file()}


def main(check: bool = False) -> int:
    target = Path(WORKSPACE_ROOT) / ".claude"
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        render(out)
        expected, actual = generated(out), generated(target)
    link = target / "skills"
    if check:
        if expected != actual or not link.is_symlink() or link.readlink() != LINK:
            print("Claude mirror stale. Run python3 scripts/sync_commands.py")
            return 1
        print("Claude mirror up to date")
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
    print("Synchronized Claude mirror")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    raise SystemExit(main(parser.parse_args().check))
