---
name: ship
description: Ship work — verify, commit, push to main; merges branches/worktrees and cleans them up
argument-hint: '[branch_name]'
---

You are tasked with shipping: **{{args}}**

## Pick the mode first

Inspect where you are before touching anything:

```bash
git branch --show-current
git worktree list        # first entry is the primary checkout
git status --short
```

- **Branch-name argument** → Mode B for that branch. If the argument is empty
  or clearly not a branch name (e.g. injected `<system-reminder>` text or a
  sentence), treat it as no argument — never `git checkout` a garbage string.
- **No argument, on `main` in the primary checkout** → Mode A: ship the
  working tree as-is.
- **No argument, on a non-main branch or inside a linked worktree** (common
  for spawned background-task sessions) → Mode B for the current branch,
  plus worktree cleanup.

## Mode A — ship the working tree on main

1. **Verify:** `make precommit-fix && make verify` (the CI gate plus
   mypy/bandit/sync-check); the fixer's reformat of your files is part of the
   change.
2. **Commit:** stage the files that make up this change by name and commit
   with a real conventional-commit message describing it. If `git status`
   shows dirty files you can't attribute to this work, ask before including
   them (the checkout is shared).
3. **Push:** `git pull --rebase origin main && git push origin main`.

## Mode B — ship a branch (and its worktree, if any)

1. **Sync:** `git fetch origin`. Work in the branch's own worktree if it has
   one (see `git worktree list`); otherwise `git checkout <branch>`. If the
   branch has an upstream, `git pull origin <branch>`.
2. **Commit pending work on the branch:** uncommitted changes in a worktree
   are part of the deliverable — commit them with a descriptive message
   before merging.
3. **Fix quality and CI failures on the branch:**
    - `make verify` (lint + type + sec + tests); if it fails on
      formatting/lint, `make fix`.
    - `make precommit` until clean.
    - Commit any fixes.
4. **Merge into main from the primary checkout** (the first path in
   `git worktree list` — you cannot check out `main` inside a linked
   worktree). **Prefer a squash merge** — one clean commit on main, no matter
   how messy the branch history is:
    - `git checkout main && git pull origin main`
    - `git merge --squash <branch>`
    - `git commit` with a single conventional-commit message describing the
      whole change (e.g. reuse the branch's main commit subject).
    - On conflicts: `git status`, resolve each file, `git add`, `git commit`.
5. **Final verification on merged main:** `make precommit && make verify`.
6. **Push:** `git push origin main`.
7. **Cleanup:**
    - Remove the worktree if the branch lived in one (run from the primary
      checkout): `git worktree remove <path>` (`--force` only if you are sure
      nothing unshipped remains).
    - `git branch -d <branch>` — after a squash merge Git does not consider
      the branch merged, so `-d` refuses; use `git branch -D <branch>` once
      the squash commit is pushed and you are sure nothing unshipped remains.
    - Delete the remote branch only if it exists:
      `git ls-remote --exit-code origin <branch> && git push origin --delete <branch>`.
      If a pre-push hook mistakes the delete for history rewriting, retry the
      delete alone with `git push --no-verify origin --delete <branch>`.

## Shipping via a GitHub PR

When the change ships as a PR (fund: substantive work goes on a branch as a
PR; sibling repos likewise):

1. Push the branch and open the PR with explicit head/base:
   `gh pr create --head <branch> --base <base> --title ... --body ...` —
   gh can resolve the wrong head in shared checkouts, so pass both flags.
   Title is a Conventional Commit subject ≤ 72 chars (squash merges use it
   verbatim); the body carries what & why, verification commands with
   pasted results, and "no visual surface" (or a draft visual-review note).
2. Wait for green with
   `gh pr checks <N> --repo <owner/repo> --watch` (exits non-zero on
   failure; run it in a background task for long suites). Never parse the
   checks table yourself — check names contain spaces (e.g.
   "Analyze (actions)") and break naive field-splitting loops, which can
   spin forever while everything is already green.
3. Merge: `gh pr merge <N> --squash --delete-branch`.
4. Sync the checkout: `git checkout <base> && git pull --ff-only`, then
   delete the local branch (`git branch -d`; recent git patch-id-matches
   squash merges — on an older git that refuses, use `-D` once the squash
   commit is confirmed on the base).

## Report

Summarize what shipped: mode used, commits created, gate results, conflicts
resolved, and what was cleaned up.
