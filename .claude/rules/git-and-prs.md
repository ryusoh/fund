---
paths:
    - '.github/**'
    - 'docs/**'
---

# Commits, PRs & Documentation Rules

- **Conventional Commits** (enforced by `scripts/agents/check_commit_message.py` and `pr-title`): `type(scope): summary` with type in `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `chore`, `build`, `ci`; lower-case scope `[a-z0-9._/-]`; full subject `<= 72` chars, imperative lower-case summary, no emoji. Check with:
  `printf '%s\n' "<subject>" | python3 -m scripts.agents.check_commit_message --stdin`
- **PR structure:** Publish one substantive commit. For maintenance follow `repair_mode` in `docs/agents/parallel-work.md`. Body: what & why (1–2 sentences); verification (exact commands + pasted results); visual ("no visual surface" or "visual — human review required (draft)").
- **Agent commits:** When committing agent-authored work under a human identity, include an `Agent-Authored: <agent name>` Git trailer.
- **Bot commits:** Workflow-authored commits use `github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>`.
- **Docs hygiene:** Prose docs use lowercase kebab-case filenames (`README.md` and `docs/thesis/<TICKER>.md` excepted; `docs/thesis/industry/` is the only thesis subdirectory). `make docs-check` enforces categories, names, flat thesis layout, no Jekyll/Liquid relics, `docs/README.md` index coverage, and repo-local references. Fold shipped changes into existing living specs.
- **Tier-1 references:** Preserve the content each core reference owns as described in [the docs index](../../docs/README.md). Keep overviews focused on how the system works. Link to subsystem guides for detailed procedures and to `docs/research/` for point-in-time audits and design history.
- **Skills:** Author skills in `.agents/skills/<name>/SKILL.md`; `scripts/sync_commands.py` regenerates `.claude/commands/` and `make sync-check` catches drift (`docs/agents/command-skill-sync.md`).
