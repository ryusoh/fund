# AGENTS.md

Canonical agent guidance for this repo — edit this file; `CLAUDE.md` only
imports it. Domain rules live in `.agents/rules/` (and
`docs/agents/subsystem-landmines.md`). All committed `.claude/` config
(`commands/`, `agents/`, `rules/`, `settings.json`) is generated from `.agents/`
by `scripts/sync_commands.py` (`make sync-check` catches drift) — never
hand-edit `.claude/`.

## Context & Workflow

Static vanilla-JS/CSS financial dashboard (no build step; ES modules via import
maps) + Python data pipeline (`data/`). Interactive agent in chat (Jules retired
— `docs/research/jules-retirement-plan.md`). Edit configs/deps when needed.

- **Shared checkout on `main`:** The user reviews evidence and can inspect
  diffs in VS Code before committing accepted work. If your edits vanish from `git status`, run
  `git log --oneline -3` once (user commit) and continue from `HEAD`.
- **Agent coordination:** Run `bin/agent status` yourself before writing.
  For concurrent writers use `bin/agent dispatch` for a plan or
  `bin/agent start` per assignment with explicit outcomes, files and checks.
  Never ask the user to operate the CLI.
  Use scoped tests there. One integrator owns shared docs, generators,
  full gates and shipping. Keep readers on pinned revisions. See
  `docs/agents/parallel-work.md` for dispatch, independent review and repairs.
  Link the handoff report or `scratch/agent-review.html` from the full gate.
  Keep explicit human approval for financial logic, deployment, harness
  changes and visual sign-off.
- **Review PRs:** Unless local-only, the coordinator opens or updates a
  draft from a dedicated branch off current `origin/main`. Commit and push verified
  work with check results. Keep private reports local. Resolve clear base
  conflicts preserving both edits, retest and use `--force-with-lease` pinned to the old SHA.
  Stop on ambiguity or remote edits. Mark complete agent drafts ready
  for review after local checks pass on the published head, including
  work needing human sign-off. Respect holds, draft requests, failed checks
  and open defects. Verify head, state and mergeability. Return the link.
  Enroll reviewed nonvisual PRs for automatic merge per
  `docs/agents/parallel-work.md`. Keep human approvals and deployment separate.
  Workers hand off locally. For other commits and pushes, wait for a user
  request or follow the invoked workflow (`/implement-action-items`, `/ship`,
  `/tdd`, `/gh-action-rescue`, `/goal`). Trivial doc/config fixes go to
  `main` when authorized. A bare `ok` / `yes` answering your offer means do it.
- **Disjoint edits:** Stage only your files (`git add <file>`). Leave other
  uncommitted edits alone. Wider resets (`git reset --hard`, `git clean`,
  `git stash`, `git checkout -- .`) and `--no-verify` need explicit user OK. Run
  `git diff --cached --name-only` to check the whole index, then
  `git branch --show-current` right before every commit.
- **No tracked scratch:** Keep probes/throwaway harnesses under `scratch/`
  (gitignored), never in tracked files.
- **SEC/EDGAR identity:** Before event-scanner, filings-adapter, or XBRL commands,
  run `source .agents/state/sec_user_agent.sh` when that gitignored file exists;
  it supplies the real `SEC_USER_AGENT`. If absent, report skipped EDGAR coverage
  and ask for a name/email — never invent or track the identity.

## Hard Invariants

1. **CI gate is `make precommit-fix`** (format + lint + JS/Py tests + hooks).
   Run full gates solo (never batch with heavy scans). Use
   `python3 -m scripts.agents.gate_guard snapshot` / `check <hash>` before
   rerunning a red gate.
2. **Smallest diff, one concern.** For self-chosen work, run
   `python3 -m scripts.agents.prior_prs` first.
3. **`data/` is pipeline output** — regenerate (`bin/update-all` /
   `make twrr-refresh`); never hand-edit.
4. **Facts only:** Only claim commands/tests you ran this session. Comments
   state facts (`make thinking-check`).
5. **Tests for behaviour changes:** 90% diff-coverage gate in CI.
6. **Anki R2 privacy:** Never transcribe card fields (`flds`), tags, or private
   deck counts from `~/dev/anki/data/cloudflare/` into git-tracked files.

## Core Commands (`Makefile`)

| Need                      | Command                                                                    |
| ------------------------- | -------------------------------------------------------------------------- |
| CI gate (fix, then check) | `make precommit-fix`                                                       |
| All checks (no hooks)     | `make verify`                                                              |
| Full lint / auto-fix      | `make lint` / `make fix`                                                   |
| Full test suite           | `make test` (`make install-dev` for Python+JS setup)                       |
| Scoped JS check / test    | `make check-js FILES="..."` / `make test-js FILE=...`                      |
| Scoped Py check / test    | `make check-py FILES="..."` / `make test-py FILE=...`                      |
| JS strict `tsc`           | `npm run typecheck:js` (never bare `tsc`)                                  |
| Contracts & structure     | `make schema-check`, `make depcheck`, `make docs-check`, `make sync-check` |
| Dev server & visual gates | `make serve`, `make screenshot URL=/terminal/`, `make smoke`               |

## Layout & Routing

- `js/` (`pages/`, `transactions/`, `ui/`, `charts/`, `config.js`, `vendor/`), `css/`,
  `<page>/index.html` (`terminal/`, `position/`, `calendar/`), `worker/`
- `scripts/` (pipeline + `scripts/agents/`), `bin/` (`fund`, `portfolio`,
  `holdings`, `update-all`), `schemas/`, `data/`, `tests/{js,python}/`
- `docs/README.md` (living specs index), `docs/research/` (point-in-time
  studies), `docs/agents/agentic-quality-gates.md` (gate internals)

**Read the matching rule file before deep work in a subsystem:**

- **Frontend JS / TS / Jest:** `.agents/rules/frontend-js.md`
- **Python / Pipelines / Schemas:** `.agents/rules/python-backend.md`
- **UI / CSS / Canvas / Visual:** `.agents/rules/visual-ui.md`
- **Commits / PRs / Docs / Skills:** `.agents/rules/git-and-prs.md`
- **Subsystem landmines** (Anki R2, Analysis GH-7 math, TWRR/PE/filings,
  Worker deploy): `docs/agents/subsystem-landmines.md`

## Code Review Rules

- Review the requested behavior independently. Validate findings against the
  changed code and report consequential, reproducible regressions with a
  location, expected behavior and a suggested regression test; do not edit code.
- Flag financial regressions such as treating external cash flows or stock
  splits as investment returns in TWRR, incorrect currency conversions, or
  silently accepting stale/missing prices that misstate holdings. Preserve the
  financial invariants and explicit data-quality checks.
- Flag authorization bypasses, exposure of secrets or private Anki data, and
  workflow or deployment changes that bypass required checks or human approval.
