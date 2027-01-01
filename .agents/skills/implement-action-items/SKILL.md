---
name: implement-action-items
description: Execute verified work orders or accepted recommendations and coordinate delivery through a review PR.
argument-hint: '[path/to/action-items.md]'
---

# Implement action items

Execute **{{args}}** or the recommendations accepted in this conversation.
For a freeform roadmap, first confirm the remaining gaps against the current
branch and translate them into scoped orders with observable checks using
the format in `.agents/skills/action-items/SKILL.md`. Keep deferred work out.
Follow only pending orders on the selected active plan. Check the lifecycle
in `docs/README.md` even for sequential work. Never start work from historical
orders or examples. Work sequentially by default.

The coordinator owns delivery through the review PR under `AGENTS.md` and
`docs/agents/parallel-work.md`. Honor explicit local-only instructions.
Workers stop at local handoff. Check `bin/agent status` before writing.

## Concurrent assignments

Read `docs/agents/parallel-work.md`. For self-contained text orders with
approved local inference and checker images, register with `bin/agent init`
and use the guide's supervised `bin/agent run` procedure. Inspect each
report and leave approval and integration to the coordinator. Use the
host workflow below when the necessary images or inputs are unavailable.

For host-managed workers the coordinator runs
`bin/agent dispatch <task> <doc>` to register the plan and provision a batch
of independent worktrees. Inspect `bin/agent status <task>` and give each
assigned writer its own directory and `bin/agent render-worker-prompt <task> <number>`.
Use the sequential path for edits requiring a pending patch.

Workers follow steps 1–4 and run `bin/agent handoff <task> <number> --check <command>`
with the registered check. Dispatch a fresh read-only `behavior-reviewer`
for each material or visual handoff, passing the brief, original goal,
digest and evidence. Record its verdict from the coordinating checkout.
Return each reproducible finding to the builder, then verify and review
the new digest. Stop after two repair rounds and escalate unresolved
findings. If independent review is unavailable, leave it pending.
Only the integrator updates the status document and runs full gates.
Record acceptance after the reviewed change reaches the local base.

## Per work order

1. **Tags.** `[trivial]`, `[low]`, and `[design]` → implement directly from
   the work order's specification. `[visual]` → implement, and flag "visual —
   human review required" in the report. `[skip]` → record as skipped (only for
   genuinely blocked or deferred items).
2. **Anchor.** Find the exact `Find` string in the named file. If it doesn't
   match exactly, record the mismatch and move to the next item — the doc's
   author fixes work orders, not you.
3. **Change.** Make exactly the stated change and nothing else.
4. **Verify.** Run the item's Verify commands plus the preamble's
   format/lint commands, covering every file type you touched (including
   `npx eslint --max-warnings=0` on JS and `venv/bin/mypy` on touched
   `scripts/` or `tests/python/` files; `make precommit-fix` is the CI-identical
   gate). Run lint/type/test checks **before** `prettier --write` or `black`,
   and re-read target lines after any formatter run before editing again
   (formatters wrap lines on disk and invalidate exact-match edit anchors).
   Check that the verification could actually go red on the unfixed state — e.g.
   a layout assertion must first confirm the element is constrained, or
   `scroll == client` passes vacuously. On failure, apply the item's fallback
   once if it has one; otherwise undo your edit (confirm with `git diff <file>`
   that every hunk is yours), record the failure, and move on.
5. **Record the outcome.** The coordinator updates the source document
   with the date, work order number, outcome and remaining limitations.
   Keep private plans and evidence local. A successful scoped check alone
   does not establish acceptance or publication. Once delivered, mark the
   plan Completed. For replaced work use Superseded. Link the living guide
   and preserve dated evidence. Never infer acceptance from the plan.

## Coordinator delivery

- Integrate reviewed work on a dedicated branch from current `origin/main`.
  Keep independent concerns in separate PRs. For each PR run the full
  `make precommit-fix` gate solo, inspect the complete diff, stage explicit
  paths, check the index and branch, and create one substantive Conventional
  Commit identifying the included orders. Preserve existing commits.
- Unless local-only, verify the destination, push the feature branch and
  open or update a draft PR. Follow the repository's readiness and review
  rules in `AGENTS.md`. Verify the published head and checks, inspect
  unresolved threads and address findings. Respect holds and human
  sign-off requirements, including public UI changes. Enroll only eligible
  independently reviewed nonvisual PRs under the operating guide.
- After a merge, verify the accepted commit and follow the guide for
  base synchronization, registered order reconciliation and cleanup.
  Keep deployment separate.

## Final report

List completed, skipped, blocked and failed orders, verified checks, commit
IDs and PR links, review status, open threads and required human decisions.
Link private reports locally. Distinguish local work, open PRs and merges.

## Resume protocol

Check `bin/agent status <task>` for registered orders. Confirm the assigned
worktree, branch, status, recent commits, source document and any existing
PR before resuming the first unfinished order or delivery step.
