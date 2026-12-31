---
name: ship
description: Verify changes, publish a review PR, and clean up after an authorized merge
argument-hint: '[branch_name]'
---

You are tasked with shipping: **{{args}}**

## Inspect ownership

Inspect `bin/agent status`, `git worktree list`, `git branch --show-current`,
`git status --short` and `git diff --cached --name-only`. Use an explicit
branch argument when supplied. Leave every other checkout and its index alone.
If an assignment is registered, the coordinator owns integration. Workers
submit handoffs and preserve their worktrees. Follow
`docs/agents/parallel-work.md` for acceptance and cleanup.

For registered changes check the pinned verdict and risk before publication.
Enroll eligible nonvisual PRs under the operating guide after independent
review. Verify financial invariants or harness behavior with regression tests.
Private agent reports count as tooling. Require human sign-off for public UI
changes, uncertain effects, deployment,
permissions and merge or review safeguards. Keep deployment separate.

## Verify and prepare

1. Use the assigned branch in its own checkout. Substantive changes ship via
   PR. Reserve direct main publication for authorized trivial doc/config fixes.
   Isolate foreign changes before running a repository-wide fixer by using
   another worktree containing only the reviewed change.
2. Run `make precommit-fix SHIP_CHECK=1` solo. It includes the static
   checks from `make verify` under the same lock and runs the test suites
   once per required environment. Inspect the entire
   resulting diff including untracked files. Stage only reviewed paths.
   Check the whole staged diff and run `git branch --show-current` immediately
   before committing. Stop on foreign staged changes. Follow the conventional
   commit and single-commit PR rules.
3. Fetch the base and revalidate if it advanced. Use the PR path below for
   substantive work. For authorized direct publication, push only the verified
   main commit with a fast-forward push.

## Shipping via a GitHub PR

When the change ships as a PR (fund: substantive work goes on a branch as a
PR; sibling repos likewise):

1. Push the branch and open the PR with explicit head/base:
   `gh pr create --draft --head <branch> --base <base> --title ... --body ...` —
   gh can resolve the wrong head in shared checkouts, so pass both flags.
   Title is a Conventional Commit subject ≤ 72 chars (squash merges use it
   verbatim); the body carries what & why, verification commands with
   pasted results, and "no visual surface" (or a draft visual-review note).
   Mark the verified head ready per `docs/agents/parallel-work.md`. If
   handing off before readiness, follow its draft recovery procedure.
   GitHub Actions publishes PR artifacts.
2. Wait for green with
   `gh pr checks <N> --repo <owner/repo> --watch` (exits non-zero on
   failure; run it in a background task for long suites). Never parse the
   checks table yourself — check names contain spaces (e.g.
   "Analyze (actions)") and break naive field-splitting loops, which can
   spin forever while everything is already green.
3. Use the trusted sweep for enrolled PRs. Verify the merged SHA and wait
   for main gates before the next merge. Recheck review and tests against
   current main after any change. Respect holds and protected paths. Preserve
   active branches and worktrees. Update the local base with a fast-forward
   only in its own clean checkout when available. For registered assignments,
   record the accepted SHA and verify before cleanup. Never force-remove a
   worktree or bypass hooks without explicit authorization.

## Report

Summarize what shipped: mode used, commits created, gate results, conflicts
resolved, and what was cleaned up.
