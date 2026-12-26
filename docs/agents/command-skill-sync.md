# Command / skill sync

Slash-commands (a.k.a. skills) are maintained in **one** place and generated into
the others. Getting this wrong wastes a round-trip: authoring a command in the
generated directory looks fine until the next sync **deletes it**.

## The one rule

- **Canonical source:** `.agents/skills/<name>/SKILL.md` — the open Agent Skills
  format: YAML frontmatter (`name`, `description`, optional `argument-hint`) +
  Markdown body, using `{{args}}` for interpolated arguments. Edit skills **here**.
- **Generated:** `.claude/commands/<name>.md`, `.claude/agents/*.md`,
  `.claude/rules/*.md`, and `.claude/settings.json` — consumed by Claude Code.
  **Never hand-edit.** `scripts/sync_commands.py` regenerates these from
  `.agents/`, so any manual edit is **silently lost**.

## Codex skills and reviewers

Codex discovers repo skills directly under `.agents/skills/`. In clients with
skill completion, type `$` to find a skill such as `$verify`.

Edit reviewers in `.agents/agents/<name>.md`. Run `python3 scripts/sync_commands.py`
to refresh both Claude's Markdown and Codex's `.codex/agents/<name>.toml`.
The generator owns all TOML files directly in that directory and removes
obsolete ones. Each reviewer gets its name, description and instructions from
the Markdown and runs with a read-only sandbox. Claude tool lists become
instructions in Codex. They do not enforce a command allowlist.

## Session hooks

Claude's session hook comes from [the canonical settings](../../.agents/settings.json).
Codex reads [its own hooks file](../../.codex/hooks.json), which the generator
does not write. [The parity test](../../tests/python/test_review_policy.py)
checks that both hosts call `bin/agent session`. The separate
[skill hook](../../.agents/hooks.json) invokes the generator for `sync-commands`.
See [session entry](parallel-work.md#session-entry) for the fallback when
project hooks are disabled.

## Progressive disclosure

Skills are loaded progressively: only the frontmatter `name` + `description`
enter an agent's system prompt; the body is read on demand once the skill
triggers. So the `description` is the only always-loaded surface — write it as a
discriminative trigger ("Use when ..."), and don't contort the body to save
prompt space; length there is free until the skill fires.

## Adding or editing a skill

1. Create/edit `.agents/skills/<name>/SKILL.md`.
2. Run the sync: `python3 scripts/sync_commands.py` (or the `/sync-commands` skill).
3. Run `make sync-check`. Review both the source and the generated files.
   Include both in the same change when a commit is authorized.

## What the generator does (`scripts/sync_commands.py`)

For each `.agents/skills/<name>/SKILL.md` it writes `.claude/commands/<name>.md`:

- Drops the `name` field (redundant — Claude Code infers it from the filename).
- Translates `{{args}}` (Agent Skills placeholder) → `$ARGUMENTS` (Claude placeholder).
- Emits `argument-hint` as a **quoted** YAML string — bare values starting with
  `[`/`<` would otherwise parse as an array/tag, not a string, and fail validation.
- Runs `prettier` over the output (mirroring the lint-staged pre-commit hook) so a
  fresh sync is **idempotent** — no phantom diff between generated and committed
  files. (Without this, the commit hook reformats generated Markdown after the
  fact and every subsequent sync shows spurious drift.)

## Gate enforcement

`make sync-check` runs inside `make verify` and `make precommit-fix`.
It renders both hosts' files in a temporary directory, formats Claude files with Prettier,
checks the generated file set, contents and skills symlink, and leaves the
checkout unchanged. Run `python3 scripts/sync_commands.py` to publish the
generated files. The check also
runs `python3 -m scripts.agents.validate_harness` to enforce the always-on byte
cap (`AGENTS.md` + `.agents/rules/*.md`), skill frontmatter invariants,
`scripts/` / `.agents/` references in harness markdown, and `.agents/hooks.json`
schema.

## Tests & schema validation

- `tests/python/test_skills.py` validates that all `.agents/skills/*/SKILL.md`
  definitions have valid frontmatter (`name`, `description`), a non-empty body,
  no unexpanded `$ARGUMENTS`, and that `.claude/skills` symlink exists and resolves
  to `.agents/skills`.
- `tests/python/test_sync_commands.py` covers the generator. **Run it when you touch
  `scripts/sync_commands.py`** — the scoped `ruff`/`black`/`mypy` loop does _not_ run
  tests, so a signature change (e.g. dropping a function) passes those and still
  breaks the suite:

```sh
venv/bin/pytest tests/python/test_sync_commands.py tests/python/test_skills.py
```

It locks the behaviours that have already regressed once: `{{args}}` → `$ARGUMENTS`
translation, `argument-hint` quoting, and symlink maintenance.

## Gotchas that already cost a round-trip

- Authoring a new command under `.claude/commands/` → wiped by the next
  `/sync-commands`. Author under `.agents/skills/<name>/SKILL.md`.
- Editing a generated `.claude/commands/*.md` directly → lost on next sync, and
  it won't match the canonical source.
