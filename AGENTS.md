# AGENTS.md

Edit this file. `CLAUDE.md` imports it. See rules below.
Never hand-edit `.claude/`. Regenerate from `.agents/` with
`scripts/sync_commands.py` and verify with `make sync-check`.

## Context & Workflow

Static vanilla JS/CSS dashboard (ES modules, import maps, no build) +
Python pipeline (`data/`). Edit configs/deps as needed.

- Before finishing substantive tasks, silently check for friction. Run
  `/retro` automatically for user corrections, repeated failures, wasted
  investigation or missing knowledge. Skip clean tasks silently.
- **Shared main:** Users review diffs in VS Code. If edits vanish, run
  `git log --oneline -3` once (user commit) and continue from `HEAD`.
- **Agent coordination:** Run `bin/agent status` yourself before writing.
  For concurrent writers use `bin/agent dispatch` for a plan or
  `bin/agent start` per assignment with explicit outcomes, files and checks.
  Never ask the user to operate the CLI.
  Use scoped tests there. One integrator owns shared docs, generators,
  full gates and shipping. Keep readers on pinned revisions. See
  `docs/agents/parallel-work.md` for dispatch, independent review, PR artifacts and repairs.
  Link the handoff report or `scratch/agent-review.html` from the full gate.
  Agents merge independently reviewed nonvisual PRs by default, including
  financial and harness work with verified invariants and regression tests.
  Private agent reports count as tooling. Require explicit human sign-off
  for public UI changes, uncertain effects, deployment,
  permission changes and changes to merge or review safeguards.
- **Live visual review:** After coding or revising any visual PR, the coordinator
  automatically opens each affected dashboard page in a visible browser tab
  for manual testing before handoff. Use a verified preview of the PR head
  or run `make serve PORT=<free-port>` from the matching checkout. Confirm
  the pages load, leave them open and running, and share the URLs. If blocked,
  explain why and give the shortest working fallback. Keep human sign-off
  separate from previewing, merging and deployment.
- Standing user approval across sessions for requested feature-branch pushes
  and review PRs to `ryusoh/fund`. Verify origin and proceed without re-asking.
- **Review PRs:** Unless local-only, the coordinator opens or updates a
  draft from a dedicated branch off current `origin/main`. Commit and push verified
  work with check results. CI publishes artifacts. Keep private reports local. Resolve clear base
  conflicts preserving both edits, retest and use `--force-with-lease` pinned to the old SHA.
  Stop on ambiguity or remote edits. Mark complete agent drafts ready
  once local checks pass on the published head, even pending sign-off.
  For unattended handoffs follow the draft recovery rules in the guide.
  Respect holds, draft requests, failed checks and open defects. Verify
  head, state and mergeability. Run `--check-threads`, link PR and list open threads.
  Enroll reviewed nonvisual PRs for auto-merge per
  `docs/agents/parallel-work.md`. Serialize per repo, test against
  current main and stop on red main gates. Keep deployment separate.
  After every merge, automatically remove only your task's scratch files
  and unstaged edits verified byte-for-byte against the merged revision.
  Preserve unrelated or uncertain work. Fast-forward clean local main,
  verify Git status and report any blockers before handoff.
  After a merge or when a lease expires, the coordinator checks for
  externally delivered assignments using the reservation procedure in
  `.agents/skills/branch-cleanup/SKILL.md`. Preserve branches and worktrees.
  Workers hand off locally. For other commits and pushes, wait for a user
  request or follow the invoked workflow (`/implement-action-items`, `/ship`,
  `/tdd`, `/gh-action-rescue`, `/goal`). Trivial doc/config fixes go to
  `main` when authorized. A bare `ok` / `yes` answering your offer means do it.
- After verification, only the originating coordinator runs `sibling-repo-sync`
  once for reusable tooling, gate or shared agent improvements. Skip local-only
  work and incoming syncs.
- **Disjoint edits:** Stage only your files (`git add <file>`). Leave other
  uncommitted edits alone. Wider resets (`git reset --hard`, `git clean`,
  `git stash`, `git checkout -- .`) and `--no-verify` need explicit user OK. Run
  `git diff --cached --name-only` to check the whole index, then
  `git branch --show-current` right before every commit.
- **No tracked scratch:** Keep probes/throwaway harnesses under `scratch/`
  (gitignored), never in tracked files.
- **SEC/EDGAR:** Before event-scanner, filings-adapter or XBRL commands,
  run `source scripts/agents/sec_user_agent.sh`. If it fails, report skipped
  EDGAR coverage and ask for a name/email. Never invent or track contacts.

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

## Routing

Run `bin/agent context --files <paths>` for guides and scoped checks.
For FY3–5 EPS first run `python3 -m scripts.analysis.eps_ratchet`.

`docs/agents/feedback.md` covers checks, architecture, outcomes,
reviews and dispatch. Name a task for full status. Skips never satisfy
prerequisites. Guides in `docs/README.md`.

Read rules before deep work:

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
