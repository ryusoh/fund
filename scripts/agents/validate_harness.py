"""Static validator for the repository agent harness tree.

Checks always-on prompt budget (AGENTS.md + .agents/rules/*.md), skill
frontmatter contracts, script/module references inside harness markdown, and
.agents/hooks.json command-hook schema so misconfigurations fail loudly during
`make sync-check` rather than silently degrading agent behavior.

Usage::

    python3 -m scripts.agents.validate_harness
    python3 -m scripts.agents.validate_harness --max-bytes 16384 --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

DEFAULT_ALWAYS_ON_MAX_BYTES = 16_384

_SCRIPT_REF_RE = re.compile(r"(?:python3?\s+(?:-m\s+)?)((?:scripts|\.?agents)[\w./\-*<>]+)")


def _parse_frontmatter(content: str) -> tuple[dict[str, str], str]:
    """Extract simple key: value YAML frontmatter and markdown body."""
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content.strip()
    data: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            data[key.strip()] = val.strip().strip('"').strip("'")
    return data, parts[2].strip()


def always_on_files(repo_root: Path) -> list[Path]:
    """Return auto-loaded always-on harness markdown files in stable order."""
    files: list[Path] = []
    agents_md = repo_root / "AGENTS.md"
    if agents_md.is_file():
        files.append(agents_md)
    rules_dir = repo_root / ".agents" / "rules"
    if rules_dir.is_dir():
        files.extend(sorted(p for p in rules_dir.glob("*.md") if p.is_file()))
    return files


def check_always_on_budget(
    repo_root: Path,
    *,
    max_bytes: int = DEFAULT_ALWAYS_ON_MAX_BYTES,
) -> tuple[list[str], int]:
    """Fail when always-on markdown exceeds ``max_bytes`` UTF-8 bytes."""
    total = sum(len(p.read_bytes()) for p in always_on_files(repo_root))
    errors: list[str] = []
    if total > max_bytes:
        errors.append(
            f"always-on harness files total {total} bytes, exceeding cap {max_bytes} "
            "(AGENTS.md + .agents/rules/*.md)"
        )
    return errors, total


def check_skills(repo_root: Path) -> tuple[list[str], int]:
    """Validate .agents/skills/*/SKILL.md frontmatter and placeholder contract."""
    skills_dir = repo_root / ".agents" / "skills"
    if not skills_dir.is_dir():
        return [], 0
    errors: list[str] = []
    count = 0
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        count += 1
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f".agents/skills/{skill_dir.name}: missing SKILL.md")
            continue
        meta, body = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        name = meta.get("name", "")
        desc = meta.get("description", "")
        if name != skill_dir.name:
            errors.append(
                f".agents/skills/{skill_dir.name}/SKILL.md: frontmatter name "
                f"{name!r} does not match directory {skill_dir.name!r}"
            )
        if len(desc) <= 10:
            errors.append(
                f".agents/skills/{skill_dir.name}/SKILL.md: description missing or too short"
            )
        if not body:
            errors.append(f".agents/skills/{skill_dir.name}/SKILL.md: body is empty")
        if "$ARGUMENTS" in body:
            errors.append(
                f".agents/skills/{skill_dir.name}/SKILL.md: contains '$ARGUMENTS' "
                "(use '{{args}}' in canonical skills)"
            )
    return errors, count


def _resolve_script_ref(repo_root: Path, ref: str) -> bool:
    """Return True if a python script path or dotted module reference exists."""
    cleaned = ref.rstrip(".,;:)")
    if (repo_root / cleaned).exists():
        return True
    if "." in cleaned and "/" not in cleaned:
        mod_rel = Path(*cleaned.split("."))
        if (repo_root / mod_rel).with_suffix(".py").is_file():
            return True
        if (repo_root / mod_rel / "__main__.py").is_file():
            return True
    return False


def check_script_references(repo_root: Path) -> tuple[list[str], int]:
    """Verify python script/module refs in always-on files and canonical skills exist."""
    targets = always_on_files(repo_root)
    skills_dir = repo_root / ".agents" / "skills"
    if skills_dir.is_dir():
        targets.extend(sorted(skills_dir.glob("*/SKILL.md")))

    errors: list[str] = []
    checked = 0
    for md_path in targets:
        text = md_path.read_text(encoding="utf-8")
        rel = md_path.relative_to(repo_root)
        for raw_ref in _SCRIPT_REF_RE.findall(text):
            if any(ch in raw_ref for ch in ("*", "<", ">")):
                continue
            checked += 1
            if not _resolve_script_ref(repo_root, raw_ref):
                errors.append(f"{rel}: referenced script/module not found: {raw_ref}")
    return errors, checked


def _validate_command_hook(label: str, hook: Any, errors: list[str]) -> None:
    if not isinstance(hook, dict):
        errors.append(f"{label}: hook entry must be an object")
        return
    if hook.get("type") != "command":
        errors.append(f"{label}: hook type must be 'command', got {hook.get('type')!r}")
        return
    if not str(hook.get("command", "")).strip():
        errors.append(f"{label}: hook 'command' must be a non-empty string")


def check_hooks_json(repo_root: Path) -> list[str]:
    """Validate .agents/hooks.json command-hook schema when present."""
    hooks_path = repo_root / ".agents" / "hooks.json"
    if not hooks_path.is_file():
        return []
    try:
        doc = json.loads(hooks_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f".agents/hooks.json: invalid JSON ({exc})"]
    if not isinstance(doc, dict) or not doc:
        return [".agents/hooks.json: must be a non-empty JSON object"]

    errors: list[str] = []
    for top_key, top_val in doc.items():
        if not isinstance(top_val, dict) or not top_val:
            errors.append(f".agents/hooks.json: {top_key!r} must map to a non-empty event object")
            continue
        for event, entries in top_val.items():
            if not isinstance(entries, list) or not entries:
                errors.append(f".agents/hooks.json: {top_key}.{event} must be a non-empty list")
                continue
            for idx, entry in enumerate(entries):
                label = f".agents/hooks.json: {top_key}.{event}[{idx}]"
                # Support both wrapper format {"hooks": {"Event": [{"hooks": [...]}]}}
                # and direct group format {"sync-commands": {"PreInvocation": [{"type": ...}]}}.
                if top_key == "hooks" and isinstance(entry, dict) and "hooks" in entry:
                    nested = entry["hooks"]
                    if not isinstance(nested, list) or not nested:
                        errors.append(f"{label}: 'hooks' must be a non-empty list")
                        continue
                    for h_idx, hook in enumerate(nested):
                        _validate_command_hook(f"{label}.hooks[{h_idx}]", hook, errors)
                else:
                    _validate_command_hook(label, entry, errors)
    return errors


def validate_harness(
    repo_root: Path,
    *,
    max_always_on_bytes: int = DEFAULT_ALWAYS_ON_MAX_BYTES,
) -> tuple[list[str], dict[str, int]]:
    """Run all static harness checks and return ``(errors, summary)``."""
    errors: list[str] = []
    budget_errs, always_on_bytes = check_always_on_budget(repo_root, max_bytes=max_always_on_bytes)
    skill_errs, skill_count = check_skills(repo_root)
    ref_errs, ref_count = check_script_references(repo_root)
    hook_errs = check_hooks_json(repo_root)
    errors.extend(budget_errs + skill_errs + ref_errs + hook_errs)
    summary = {
        "alwaysOnBytes": always_on_bytes,
        "alwaysOnMaxBytes": max_always_on_bytes,
        "skills": skill_count,
        "scriptRefsChecked": ref_count,
        "errors": len(errors),
    }
    return errors, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository root path.")
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_ALWAYS_ON_MAX_BYTES,
        help="Maximum allowed UTF-8 bytes across AGENTS.md + .agents/rules/*.md.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    errors, summary = validate_harness(args.repo, max_always_on_bytes=args.max_bytes)
    if args.json:
        print(json.dumps({"ok": not errors, "summary": summary, "errors": errors}, indent=2))
    elif errors:
        print("validate_harness FAIL:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
    else:
        print(
            "validate_harness: OK "
            f"(always-on {summary['alwaysOnBytes']}/{summary['alwaysOnMaxBytes']} bytes, "
            f"{summary['skills']} skills, {summary['scriptRefsChecked']} script refs)"
        )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
