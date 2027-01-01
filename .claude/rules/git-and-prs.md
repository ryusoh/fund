---
paths:
    - '.github/**'
    - 'docs/**'
---

# Commits, PRs & Documentation Rules

- **Conventional Commits** (enforced by `scripts/agents/check_commit_message.py` and `pr-title`): `type(scope): summary` with type in `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `chore`, `build`, `ci`; lower-case scope `[a-z0-9._/-]`; full subject `<= 72` chars, imperative lower-case summary, no emoji. Check with:
  `printf '%s\n' "<subject>" | python3 -m scripts.agents.check_commit_message --stdin`
- **PRs:** One substantive commit. Follow `docs/agents/parallel-work.md` for repair, readiness and review. Include purpose, verification commands and results, and visual review status.
- **Agent commits:** When committing agent-authored work under a human identity, include an `Agent-Authored: <agent name>` Git trailer.
- **Bot commits:** Workflow-authored commits use `github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>`.
- **Docs:** Follow the [index and lifecycle](../../docs/README.md#document-lifecycle). Use kebab-case for prose. Update the owning guide and test when a contract changes. Keep detailed procedures in subsystem guides and dated studies in research. Run `make docs-check`.
- **Skills:** Author skills in `.agents/skills/<name>/SKILL.md`; `scripts/sync_commands.py` regenerates `.claude/commands/` and `make sync-check` catches drift (`docs/agents/command-skill-sync.md`).
