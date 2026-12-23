# Agent feedback and evaluation

## Command reference

Run `bin/agent status` before editing. Its compact list includes open plans.
`bin/agent status guide` shows a complete plan and `bin/agent status --all`
includes archived plans. Status reports registry state. `bin/agent verify-all guide`
and `bin/agent reconcile guide` verify accepted commits against the registered
branch. A deferred or skipped order can close a plan but cannot supply a
prerequisite. Reopen an unclaimed, specified order with `bin/agent reopen guide 1`.
Replan if the prerequisite itself changed. See the [operating guide](parallel-work.md)
for scope reservations, review and approval.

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

## Record delivery and subsequent outcomes

At dispatch, identify the host model, reasoning setting and orchestration
strategy. The launcher accepts `--model`, `--reasoning` and `--strategy` on
start and dispatch. Environment defaults are `FUND_AGENT_MODEL`,
`FUND_AGENT_REASONING` and `FUND_AGENT_STRATEGY`. Omit unreported values.
Use the same names across comparable sessions. Confirm the host can honor
the returned profile before assigning work. A model name is a coordinator
attestation. The host launches the model. A local builder image has its own ID.

```sh
bin/agent dispatch guide plan.md --model "$MODEL" --reasoning high --strategy team
bin/agent feedback
bin/agent dashboard
```

The shared Git directory holds the private SQLite registry and append-only
observations. Assignment transitions retain the branch, base, harness content
hash, review state, failures, retries and measured outcomes. A claim's profile
is associated with that branch. Retried assignments keep whole-task measurements
and separate claim events. They are excluded from profile rankings. The open task index is maintained for legacy
writers too. Older writers do not supply historical attribution.

`bin/agent feedback` and the dashboard import gate events, offline calls,
trial results and exact delivery matches. They retain the checkout's older
gate records while that checkout exists. New gate runs also append a shared
event at completion. Its ID deduplicates the local copy. Detailed reasons stay
local. Custom log destinations are excluded. Review `invalid_events` before
interpreting totals. Inspect the chronological ingestion history with
`bin/agent feedback --events`. Keep it local.

When checking deliveries, reconcile confirmed external squashes that still
hold reservations. Group standalone host assignments on main by squash SHA.
After synchronizing a clean main, preview each group with
`python3 -m scripts.agents.retire <task> <full-squash-sha>`. Repeat
`--also <task>` for each additional handoff in that squash. If the preview
succeeds, repeat the command with `--apply`. Preserve mismatches for
inspection. The [cleanup procedure](../../.agents/skills/branch-cleanup/SKILL.md)
explains which evidence is retained. Releasing a reservation grants no approval.

For external deliveries, use the full commit printed for that assignment.
The outcome command checks the unique patch match again. A local acceptance
requires the registered commit. Record only what an inspection, test or
follow-up established. A Git match by itself cannot measure quality.
Repeat the command if a later finding changes the outcome. The journal
keeps earlier observations. Omitted measurements preserve recorded values.

```sh
bin/agent outcome guide 1 --result clean --minutes 4 --cost 1.25
bin/agent outcome imported 1 --commit "$SHA" --result defect
```

Inspect `regression_candidates` after a defect, revert or repeated repair.
An exact inverse patch also triggers inspection. It does not set an outcome.
Minimize the example with synthetic inputs. Add a failing regression test
and a known good control. For a new held-out workflow, extend
`scripts/agents/benchmarks.py` and its control tests together. Keep reference
solutions, historical commits and grading files outside the worker's context.
Record a new experiment before comparing the changed suite.

## Compare pinned workflows

Use a full checkout with historical commit `6c96ec18f` and a trusted local
Docker image containing Python 3 and Node. Pin both configurations, including
the model, reasoning setting and tools in each identifier. The coordinator
must use the indicated revision of the harness in each fresh host session.
The measured workload is fixed across arms.

```sh
bin/agent experiment calibrate controls --checker "$TOOLS"
bin/agent experiment create sample --baseline "$OLD" --baseline-ref "$BASE" --candidate "$NEW" --candidate-ref "$HEAD" --checker "$TOOLS" --trials 3
bin/agent experiment next sample
bin/agent experiment submit sample --job "$JOB" --cost 0.50 --minutes 2
bin/agent experiment score sample
```

Repeat next and submit until complete. Give each fresh session only its
returned workspace and prompt. Preserve the handoff between phases. Do not
mix in the checkout, grader, model answers from other sessions or production
data. The prompts require a cross-language extraction, recovery of a historical
interrupted assignment, then reconciliation of overlapping changes while
preserving earlier contracts. Checkpoint each phase. Next resumes interrupted
work. Submit with `--abandoned` to count a failed attempt. Omit unavailable
measurements. Wall time includes coordinator waiting.

The plan pins the checker, suite and fresh random seeds. Both arms receive
the same held-out inputs in a repetition. Starting order alternates across
repetitions. Grading uses frozen submissions and known good and bad controls.
Retry infrastructure failures against those exact files. A lost case,
additional abandonment or measured resource regression recommends rollback.
A review recommendation requires at least three paired repetitions, complete
cost and review data, no candidate abandonments, all candidate checks passing, and improvement
in quality or resource use. Otherwise hold. Recommendations never change
live policy or grant approval. Review a rollback against the saved baseline
revision before changing the host configuration.

## Route and review

`bin/agent route --files scripts/agents/review.py` shows the relevant guides, review floor
and comparable profiles. An observed defect or revert at that risk in the current
harness recommends additional review. Use `bin/agent dispatch guide plan.md --adaptive`
to select a profile and cap the next batch. The first eligible order sets
the batch risk. Dispatch other tiers on subsequent calls. The cold start is one writer
with the host default. Measured team profiles can use up to four writers
within the caller's limit. Explicit settings and adaptive dispatch are
mutually exclusive.

The initial selection rule requires the current harness hash, same risk,
three distinct delivered commits, clean observed outcomes and complete
cost, review and elapsed measurements. It ranks profiles by repairs and
failed checks, human minutes, cost, then elapsed time. These conservative
thresholds are operating choices. Observational comparisons do not establish
causality. Confirm changes through paired experiments.

Use `bin/agent feedback --queue` for decisions alone. The feedback report
groups the review queue by remaining decision and
submission time. Verify each digest before acting. The highest actual changed
path risk still controls review. Retain independent review for R2 and R3,
human sign-off for protected or public UI changes, and separate deployment controls.
