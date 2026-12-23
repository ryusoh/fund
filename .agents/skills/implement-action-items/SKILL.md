---
name: implement-action-items
description: Execute the work orders in an action-items doc sequentially or with isolated parallel workers, verifying each item without pushing. Use when the user points you at a doc containing tagged work orders (Find/Change/Verify) and asks you to implement them.
argument-hint: '[path/to/action-items.md]'
---

# Implement action items

Execute the work orders in **{{args}}** (or the doc from the conversation) in
order by default. For concurrent assignments use the parallel procedure below. You are the implementer: the authoring agent verified
the anchors and snippets, so apply them literally and report anything that
doesn't fit rather than redesigning it.

Invoking this skill (including via `/goal`) authorizes a local commit per
verified work order. Pushing stays with the user.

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
Only the integrator updates the status document and performs step 5 and
full gates. Record acceptance after the commit reaches the local base.
Leave pushing to the user.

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
5. **Update doc status & commit that item alone.** Set or update
   `- **Status (<YYYY-MM-DD>):** **Complete** ...` (or **Skipped** / **Failed**)
   under that work order in the action-items doc inside the same commit (omit
   self-referential commit hashes; the commit body carries the WO number). Stage
   explicit file paths (`git add <files> <doc>` — avoid wildcards over
   partially gitignored directories like `data/analysis/*.json`, which hit
   gitignored files under `data/` and exit 1); use a Conventional Commits
   subject (`type(scope): summary`) with the work-order number in the body.
   Each item gets its own new commit — leave earlier commits and the remote as
   they are.

## Final report

Each work order as done (commit hash) / skipped (`[skip]`) / failed (anchor
mismatch or red verification, with the failing command's output). Report only
what you verified this run.

## Resume protocol

For registered orders resume with `bin/agent status <task>` and verify the assigned worktree first. For sequential work after an interruption or compaction, use `git status --short`,
`git log -n 5 --oneline`, and the doc identify the first work order without a
commit. State its number, target file, and Verify command before calling
tools.
