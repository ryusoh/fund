---
name: retro
description: Retrospective — turn this session's friction into durable repo improvements (the compounding loop)
argument-hint: "[optional focus area, e.g. 'visual verification']"
---

You just finished a task. Run a **compounding-loop retrospective** so the next task
in this repo is closer to one-shot. Be honest and concrete, and prefer patching the
repo over re-explaining things in chat.

## When to run

An explicit `/retro` runs the full workflow below, even without a focus area.
For automatic runs, the coordinator reviews only the task just completed,
once, before final handoff. Workers pass evidence to the coordinator.

- For minor friction, check the relevant existing guidance or tool first.
  If it already covers the issue, stop silently.
- For user corrections, repeated failures, avoidable investigation or missing
  knowledge, apply the steps below to that issue. Consult telemetry and the
  dashboard for recurring problems. Prioritize a regression check for repeat bugs.
- Evaluate the evidence in step 7 before editing. With inconclusive evidence,
  leave the repo unchanged and omit the empty report. Keep unrelated fixes
  out of the task diff and flag actionable follow-ups separately.
- Respect read-only tasks and approval boundaries. Report any changes and
  checks with the task result. A retro never triggers another retro.

## Full workflow

1. **Diagnose the friction.** Look back over THIS session and name the specific
   things that cost tokens or caused back-and-forth: wrong guesses, missing
   context, repeated verification, commands you had to discover, knowledge you
   re-derived from scratch, edits that matched the wrong site. Quote concrete
   moments — don't generalize. Run `bin/agent feedback` to collect
   delivery matches, gate telemetry across worktrees, and regression candidates.
   Use `bin/agent feedback --events` for individual observations. Capture a
   reproducible defect as a sanitized regression with good and bad controls.
   Record measured outcomes for delivered changes using the procedure in
   `docs/agents/feedback.md`. Leave missing cost, time and quality unknown.
   Reproduce a reported miss against both controls. An accepted patch can
   still fail a new behavioral check. Keep follow-up probes separate from
   the original score. Use `scripts/agents/history_trials.py` for historical
   cases and `scripts/agents/evaluations.py` for synthetic cases.
   If `{{args}}` is non-empty, focus the retrospective there.

2. **Map each friction point to a lens, principle, and durable artifact.** Use
   `docs/research/ai-native-repo-structure.md` as the framework (e.g. §2 fast scoped
   verification, §7B knowledge capture, §11 edit precision, §15 cache-stable
   context, §17 the compounding loop). Its work orders and thresholds are
   historical. Check `docs/agents/parallel-work.md` and the implementation
   for current behavior. Separate the failure lens so you fix the right layer:
    - **`INV` (procedure / mechanics):** tool errors, retries, verification,
      scripts, hooks, or output paths → fix in `Makefile`, `scripts/agents/`, or
      a lint/CI gate.
    - **`DOM` (practitioner knowledge):** artifact contracts, analytical moves,
      required consistency checks, or decision rules → fix in `docs/` or the
      relevant domain skill (`thesis-update`, `watchlist-add`, etc.).
      For each item, name the artifact that would have prevented it: a knowledge
      doc under `docs/`, a line in `AGENTS.md`, a `Makefile` target, a test / lint
      / CI gate, or a script/skill.

3. **Check what already exists first.** Read the relevant `AGENTS.md` section,
   `Makefile`, `docs/`, and skills before adding anything, so you patch real
   gaps instead of duplicating. Repo knowledge belongs in a version-controlled
   file rather than chat or memory.

4. **Implement the safe, high-leverage fixes now.** Knowledge capture, scoped
   commands, deduplication, and tests/gates are usually safe to just do.
   Promote standards up the ratchet: prose → checklist → lint/type rule →
   CI-blocking check — a gate makes the prose redundant, so shrink the prose
   when you add one.

5. **Ask before anything heavy or hard to reverse** — new dependencies, browser or
   tool installs, CI changes, file moves, anything outward-facing. Present the
   trade-off and let the user choose; don't install it unilaterally.

6. **Verify and report.** Run the relevant `make` checks, keep tests and lint
   green, and summarize what you changed and exactly how it pays off next time.
   Do not commit unless explicitly asked.

7. **Distill the session into a skill delta (ACE step).** Separate _what each
   edit did_ from _what generalizes_:
    - Tag each harness/workflow edit tried this session with a causal verdict:
      `helped`, `hurt`, `no observed effect`, or `confounded`. Prefer
      `confounded` whenever multiple edits changed together or a single run is
      all that stands behind the difference — never invent attribution.
    - Emit at most **one** transferable lesson, and only if non-`confounded`
      evidence supports it (otherwise write `NO_ENTRY`):
        - `cue`: the reusable shape of situation that triggers it (not this task's facts)
        - `lesson`: the checkable operation, naming the component it updates
        - `evidence`: the observed edit/execution contrast
        - `confidence`: `high` | `medium` | `low`
    - Keep ticker-specific or one-off matter facts out of durable skills and
      rules — they are wrong anchors for future tasks.
    - Edit the existing `.agents/skills/*/SKILL.md` or `AGENTS.md` it belongs to
      rather than spawning a near-duplicate skill. Every line in an auto-loaded
      file is paid for in every session (checked by `validate_harness` in
      `make sync-check`), so a line earns its place only if it is a
      repo/environment fact a capable model can't infer, a user preference, or
      cheaper than rediscovery. Write it as the fact or goal ("`data/` is
      pipeline output — regenerate it"), not a new prohibition or an incident
      story (dates and PR numbers belong in commit messages and docs). When the
      section you touch already covers the point, merge or replace instead of
      appending. Run `make sync-check` after any skill edit.

Guiding test (§17A): _a correction given today should be impossible to need next
month_ — because it now lives in the repo, not in this conversation.
