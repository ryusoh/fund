---
name: branch-cleanup
description: Prune the repo down to main — delete branches of merged/closed PRs, audit remaining branches for content worth merging (salvage via squash or discard), clean up worktrees. Use when the user asks to clean up branches, delete stale/closed-PR branches, or reduce the repo to only the main branch.
---

Reduce the repo to a single `main` branch (local and remote), salvaging
anything worth keeping. Run from the **primary checkout** (first entry in
`git worktree list`; `main` stays checked out there, outside linked worktrees).

## 1. Survey and classify

```bash
git fetch --prune origin
bin/agent status
git worktree list
git branch -vv
git branch -r
gh pr list --state all --limit 100 --json number,title,headRefName,state,mergedAt
```

Protect registered worktrees and worker branches first, including expired
and failed assignments. Use `bin/agent cleanup <task> <number>` for accepted
clean worktrees. Preserve pending patches and foreign indexes.

### Follow up after delivery

After reconciliation, automatically revisit expired SKIPPED workers from the
primary checkout. Confirm ownership, check for active writers, holds, stacked
or open PRs. Preserve unverified edits and unrelated work. For a clean disposable worker, preview
`bin/agent cleanup <task> <number> --delivered <full-worker-sha>`. For a
single-commit squash also supply `--squash <full-main-sha>` after confirming
the PR head and merge on GitHub.

Automatically revisit verified handoffs after merge and at lease expiry.
Use `--handoff <full-main-sha>` with `--delivered <full-worker-sha>` for an
expired SKIPPED or DONE worker at its initial base. An expired, submitted,
single-gate REVIEW with no pending reviewer is also eligible after independent
confirmation of the merged PR and its scoped changes, even if the worker
started on an integration branch or main advanced later. The unstaged patch
must match both the saved handoff and the scoped change in that main commit.
This records external delivery as SKIPPED without granting approval.
If the base is itself a PR head squashed into main, independently verify the
parent PR head and squash on GitHub. Use
`python3 -m scripts.agents.cleanup <task> <number> --handoff <child-main-sha> --base-squash <parent-main-sha> --digest <recorded-sha256>`.
Both replay and merge must reproduce the full parent squash before checking
the child patch.

For an expired SKIPPED draft, verify that the merged replacement actually
supersedes the work. Inspect the complete diff and confirm authorship,
including changes since handoff. Matching paths alone are insufficient.
Preview `python3 -m scripts.agents.cleanup <task> <number> --replacement <full-main-sha> --digest <recorded-sha256>`.
If no handoff was submitted or the local draft differs, preserve any original
handoff and use `--draft-digest <verified-local-sha256>` instead. Compute
that digest with `hashlib.sha256(worktrees.snapshot(gate)).hexdigest()`
from the inspected registry entry. Pin the same digest through apply.
Never refresh it automatically after a mismatch. Keep uncertain work intact.

Recheck eligibility and repeat the preview with `--apply`. This moves ignored
paths into the shared Git directory under `fund-agents/archive/`. Handoff
mode also archives and reverses the verified patch. A failed final check can
leave evidence in the archive and the checkout registered. Inspect both before
retrying. Handoffs and registry history remain. Recheck the exact local tip before `git branch -d`. On refusal,
keep the branch unless the coordinator squash procedure below applies.
Never delete remote branches during automatic cleanup.

### Reconcile reservations

Run this section independently after merges and when inspecting expired
leases. Reconciliation itself leaves branches and worktrees in place. Check GitHub for the merged
PR, its head and its squash on main. Never infer approval from a merge.

After a confirmed squash, fetch and fast-forward a clean `main`. For standalone
host assignments on `main` still in REVIEW, preview from the repository root
with `python3 -m scripts.agents.retire <task> <full-squash-sha>`. Append
`--also <task>` for each additional assignment in the same squash. The
worker scopes must be disjoint and each patch must match. By default
the named assignments must cover every changed path.

If the coordinator added files or main advanced within a reviewed file,
confirm the merged PR and squash SHA on GitHub. Include all worker
handoffs. Fetch the original single-commit head with
`git fetch origin refs/pull/<number>/head` if missing locally. Append
`--pr <number>` to both preview and apply. This checks the upstream head,
all claimed patches and overlapping reservations. Inspect any extra files.
When the full delta differs, the changed paths and change types must match.
Applying the original patch to the squash parent in a temporary index and
merging the PR head into that parent must both reproduce the entire squash
tree. Preserve the group if the head is unavailable or any check fails.

For a standalone IN_PROGRESS host assignment delivered directly without a
handoff, verify the complete squash, clean worker at the exact PR head,
unchanged scope and absence of pending evidence. Choose the matching preview.

- With a live lease, only the owner runs
  `python3 -m scripts.agents.retire <task> <full-squash-sha> --pr <number> --own-worker`
  from the assigned checkout. Avoid `release` for delivered work because it
  requeues the assignment for another writer.
- Other coordinators leave live leases alone. After expiry, inspect the
  checkout and confirm the owner has stopped. Preview from main with
  `python3 -m scripts.agents.retire <task> <full-squash-sha> --pr <number> --expired-worker`.

On success, repeat with `--apply` to release all named reservations together.
This records SKIPPED and keeps the worktrees, patches and review history.
Preserve mismatches for inspection, including changes made during PR review.

### Classify branches

Classify every non-`main` branch (local or remote) into one bucket:

- **PR merged** (`mergedAt` set) — content is on `main`; safe to delete.
- **No PR, fully merged** (`git branch --merged main` or
  `git merge-base --is-ancestor <branch> origin/main`) — safe to delete.
- **PR open** — live work; keep untouched and report as kept.
- **PR closed unmerged** or **No PR, unmerged** — audit the diff in step 3.

## 2. Delete safe buckets

```bash
git branch -d <branch>
git push origin --delete <branch>                               # if remote exists
```

Respect hook failures. Bypassing a hook requires explicit user approval.

### Verified coordinator squashes

After normal local deletion refuses a squash, confirm ownership and the merged
PR's exact head branch, head SHA, main target and squash SHA on GitHub.
Check for holds, protected branches, active writers and open or stacked PRs.
Only proceed for this task's idle, unregistered `codex/` topic after removing
its verified worktree. Preserve uncertain branches and respect any explicit
restriction on removing them.

```bash
python3 -m scripts.agents.squash_topic "$BRANCH" --pr "$PR" --head "$HEAD_SHA" --squash "$SQUASH_SHA"
```

Review the preview, recheck eligibility and repeat with the same pins and
`--apply`. The command requires synchronized main, an absent remote topic,
the pinned upstream PR head and exact single-commit replay. One local
transaction verifies both main refs, archives the original commit under
`refs/fund/archive/` and removes only the pinned topic ref. Keep the printed
recovery command. Branch configuration stays local. On any refusal, preserve
the branch. Never substitute an unconditional deletion.

## 3. Audit unmerged buckets

Inspect `git log --oneline origin/main..<ref>` and
`git diff origin/main...<ref> --stat` (for remote-only refs, diff
`origin/<branch>`), then choose one outcome:

- **Already on `main`** (empty or superseded net diff) — delete as in step 2
  with evidence.
- **Worth merging** — salvage one branch at a time via the `/ship` PR workflow.
- **Discard** (unrecoverable content) — get explicit user confirmation listing
  what will be lost before `git branch -D` / `git push origin --delete`. When
  unsure between salvage and discard, show the diff stat and last commit date
  and let the user decide.

## 4. Clean up worktrees and report

Remove worktrees whose branch was deleted (`git worktree remove <path>`;
warn instead of forcing if uncommitted changes exist). End with `git branch -a`
showing only `main` plus deliberately kept open-PR branches, and report a
table of branch, bucket, action (deleted/merged/kept), and one-line evidence.

## Invariants

- Kept: `main`, branches with an open PR, and branches checked out in another
  active worktree (`git worktree list`).
- `main` ends green: every salvage merge passes `make precommit-fix` before
  pushing.
- AGENTS.md "Shared checkout" rules apply throughout.
