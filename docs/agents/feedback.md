# Agent feedback and evaluation

Use the [architecture overview](../agentic-harness-architecture.md) to
locate each decision. Fig. 1 shows why a successful check, a delivered
patch and an observed clean outcome have different meanings.

```mermaid
flowchart TD
    accTitle: From local work to measured outcomes
    accDescr: A delivery match connects a handoff to Git history. Inspections supply outcomes. Historical routing and paired trials answer different questions.
    A[Saved patch] --> M[Match changed paths]
    B[Git history] --> M
    M -->|Unique match| I[Inspect the delivery]
    M -->|Uncertain| U[Keep outcome unknown]
    I --> O[Record observed result]
    O --> R[Compare delivery profiles]
    O -->|Reproduce a failure| T[Regression test]
```

**Fig. 1.** Evidence for external deliveries. A later change can trigger
another inspection. Only an explicit observation changes the recorded outcome.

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

### Browser readiness and handoff

Use `make agent-preflight BROWSER=1` to add offline Playwright, Chromium
and chart fixture checks to the publication preflight. For local work alone
run `node scripts/browser/preflight.mjs`. Each browser check owns a fresh
server. Explicit ports must be free. Select mobile Balance with
`--only contribution` and desktop Balance with `--only balance`. An empty,
unknown or unchecked selection fails. Mobile failures include gesture timing
and chart and label states. Add `--measure` to inspect a passing run.

The Codex and Claude Stop hooks give a read-only reminder when changes
since the local merge base with `origin/main` (falling back to `main`)
lack a matching private report. Run `python3 -B -m scripts.agents.completion`
for the same diagnostic with a nonzero exit on missing or failed evidence.
The check binds the report to the current branch, HEAD, index and worktree.
It accepts the integrator's passing full gate or a verified `/verify` report
for that base. Model changes require the scoped frozen comparison after
registration. Terminal and board changes require a separate
`make analysis-layout-check` result. The reminder never launches tests, edits files or grants
approval. Keep required checks and review independent of the reminder.

The trusted Stop command uses isolated Python and two pinned Git blobs.
It disables replacement objects and lazy fetching. A missing pin produces
a reminder. After reviewing a change to `gate_guard.py` or `completion.py`,
use `git hash-object --no-filters scripts/agents/{gate_guard,completion}.py`
to update the two IDs in both `.agents/settings.json` and `.codex/hooks.json`.
Regenerate Claude settings and review the hook again before trusting it.

## Live progress and recovery

Run `bin/agent dashboard --watch` in the coordinator checkout. Open the
private `progress.html` path printed on stderr. The browser refreshes every
three seconds while the watcher rewrites the file. Stop with Ctrl-C.
The ordinary `bin/agent dashboard` writes a static report with delivery
history. Both views show the suggested action, elapsed time, risk,
checkpoint or submitted digest, failed checks and open and resolved counts.

The watcher emits one JSON line per open order on startup and then only
changed rows, including a final observed completion or skip. It samples
committed registry changes and reevaluates lease expiry every three seconds.
Short intermediate states can coalesce. Use `bin/agent feedback --events`
for history. Keep stdout private. It omits tokens and finding descriptions.
A session start also surfaces the suggested mode for active assignments.
Use `bin/agent status` for current `mode` and `next` fields.

| Situation                                   | Coordinator response                                                        |
| ------------------------------------------- | --------------------------------------------------------------------------- |
| Waiting or expired                          | Check dependencies, reservations or lease recovery before dispatch          |
| Saved builder checkpoint                    | Resume verification on the matching patch                                   |
| Review or repair                            | Inspect the digest and [open findings](parallel-work.md#structured-repairs) |
| Invalid output                              | Correct the adapter response before resuming the same phase                 |
| Timeout or environment failure              | Check cleanup and dependencies, then repeat the supervised invocation       |
| Stale evidence, permission failure or guard | Stop and inspect the assignment and patch                                   |
| Escalation or approval hold                 | Resolve the outstanding decision explicitly                                 |

The offline runner journals the failing phase and recovery advice separately
from the assignment. A later assignment update supersedes that pause.
Routes are advisory. A status change never grants write access, invokes a
command from a review, authorizes integration or triggers deployment.

## Layout & Routing

- `js/` (`pages/`, `transactions/`, `ui/`, `charts/`, `config.js`, `vendor/`), `css/`,
  `<page>/index.html` (`terminal/`, `position/`, `calendar/`), `worker/`
- `scripts/` (pipeline + `scripts/agents/`), `bin/` (`fund`, `portfolio`,
  `holdings`, `update-all`), `schemas/`, `data/`, `tests/{js,python}/`
- `docs/README.md` (living specs index), `docs/research/` (point-in-time
  studies), [current gate procedures](parallel-work.md#quality-gates) and
  [design history](agentic-quality-gates.md)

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

### Interpret a delivery match

`bin/agent delivery` compares each submitted patch with first-parent changes
on the same paths after its pinned base. The [matcher](../../scripts/agents/delivery.py)
reports `truncated` above 100 relevant commits. Zero matches are `unmatched`,
multiple matches are `ambiguous` and missing history can be `unavailable`.
For a recorded external squash, replay can verify a patch shifted by earlier
edits. A skipped order without a handoff can supply separate evidence from
its surviving worker branch. The dashboard saves `delivery.json` privately.

For a unique match, `predates_handoff` flags a commit timestamp earlier than
submission. The `reversal` field identifies the first later exact inverse on
those paths. Neither field establishes attribution or a defect. Handoff time
runs from first claim to latest submission. Delivery latency ends at commit
time. Profile comparisons sum worker time, so two concurrent ten-minute
assignments can contribute twenty minutes of effort to one delivery.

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
bin/agent outcome guide 1 --result clean --minutes 4 --cost 1.25 --evidence "Replayed acceptance tests and inspected subsequent changes"
bin/agent outcome imported 1 --commit "$SHA" --result defect
```

Use `--evidence` to record the check, its scope and limitations. The journal
pins that inspection to the delivery and the branch tip. Each feedback or
dashboard refresh recomputes `followups` for missing evidence, subsequent
changes to assigned paths, unavailable history and inspections at least
seven days old. The list shows at most ten recent touching commits per
assignment. Inspect the full interval before renewing an observation.
No follow-up changes an outcome automatically.

### Read the quality summary

The [quality calculation](../../scripts/agents/monitor.py) groups rows by
commit. For the delivered parts of one commit, `reverted` takes precedence
over `defect`. A clean result requires every part to be clean. A recorded
failure, repair, repeat attempt or multiple claims disqualify first pass,
including a matched failed attempt on a subset of the replacement paths.
Historical records may omit attempts.

The static dashboard shows inspections due and compares `by_harness` groups
from `bin/agent feedback` by harness revision and risk. Mixed or missing
attribution stays in a separate group. Read the observed and delivered
counts together. Rates describe inspected work only. Inspect a regression,
record the outcome and add a reproducing test before crediting a fix.
Use paired trials below to isolate the effect of a harness change.

Let $N$ count distinct commits, $O$ observed commits, $C$ clean commits,
$D$ defects, $R$ reverts and $F$ clean first passes. For $O>0$,

$$
O=C+D+R,\qquad
\mathrm{defect\ rate}=\frac{D}{O},\qquad
\mathrm{first\ pass\ rate}=\frac{F}{O}.
$$

Both rates are unavailable when $O=0$. For example, six first-pass clean
commits, one repaired clean commit, one defect, one revert and one unknown
give $N=10$, $O=9$, a defect rate of $1/9$ and a first-pass rate of $6/9$.
Report the observed fraction $9/10$ alongside them.

Cost per verified delivery divides **all** recorded delivery cost by $C$.
It requires $O=N$, positive $C$ and complete costs. Human minutes per
delivery divide complete minutes by $N$ even if outcomes are missing.
Allocate each part’s share once in a combined squash. Median latency uses
available observations only. Report sample counts.

For a [fixed weekly comparison](../../scripts/agents/cohort.py), save the
`through` sequence from `python3 -m scripts.agents.cohort` and rerun with
`--through SEQUENCE`. The baseline requires dated inspections for every
linked part. Follow-up is due seven days after the last baseline inspection
for that commit. An earlier adverse inspection of an initially clean commit
can flag a new finding while follow-up is still pending. Keep missing and
incomplete records visible.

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
When infrastructure interrupts a score, rerun it with unchanged inputs.
Each completed check is retained, including failures. The plan and frozen
submissions, including measurements, must still match. A checker failure
that returns a negative decision has no retry. A new grader requires a
new experiment. Never edit checkpoints to replace missing results.

### Record a job’s usage

The coordinator can supply one local JSON receipt with `submit` or
`cycle --job`. Keep it outside the worker workspace. For example, use
`bin/agent experiment submit sample --job 0-baseline-0 --usage-receipt scratch/usage.json`
with the following illustrative values.

```json
{
    "experiment": "sample",
    "job": "0-baseline-0",
    "input_tokens": 4200,
    "cached_input_tokens": 900,
    "output_tokens": 600,
    "estimated_usd": 0.02,
    "billed_usd": null,
    "intervention_seconds": 45
}
```

Copy the exact experiment name and job ID. Record the job’s measured
token counts across calls. Input includes cached input. Track active
human seconds spent clarifying, correcting or reviewing that job.
Exclude unattended waiting and avoid charging overlapping time twice.
Use zero only for observed zero effort. Omit unknown measurements or
use `null`. Do not include prompts, transcripts or unrelated fields.

The submission freezes the receipt. Each arm’s `usage` report gives
sample counts per measurement and totals only for complete coverage.
Only billed USD and intervention seconds converted to minutes enter the
resource comparison. Estimates remain separate. Record the rate source
and assumptions privately alongside the receipt. To enter measured USD
and human minutes manually, use `--cost` and `--minutes` without a receipt.

### Interpret paired effects

The [scorer](../../scripts/agents/comparison.py) treats each complete pair
of workflows as one repetition. In pair $i$, both arms have the same
$m_i>0$ distinct phase and check keys. Let $g_i$ count newly passed checks
and $\ell_i$ newly failed checks. For resource $r$, let $a$ and $b$ be
baseline and candidate totals within this pair. The effects are

$$
q_i=\frac{g_i-\ell_i}{m_i},\qquad
e_{i,r}=\frac{b-a}{\max(0.05a,f_r)}.
$$

Higher quality $q_i$ is better. Positive $e_{i,r}$ means higher resource
use. The policy floors $f_r$ are 2 seconds, 0.25 human minutes and 0.01
cost units. A change from 20 to 23 seconds gives $3/2=1.5$. Missing
measurements exclude that pair from the affected resource estimate.

The scorer rounds effects within a relative tolerance of $10^{-12}$ of
$1$ or $-1$ to that boundary. For each metric, sort the $n$ available effects as $x_{(1)}\leq\cdots\leq x_{(n)}$.
Use the largest integer $k$ from 1 through $\lfloor n/2\rfloor$ satisfying

$$
2^{1-n}\sum_{j=0}^{k-1}\binom{n}{j}\leq 0.05.
$$

The median interval is $[x_{(k)},x_{(n-k+1)}]$. With six pairs it spans
the minimum and maximum, with at least $1-2/64=96.875\%$ coverage.
Below six pairs there is no such interval. The binomial guarantee assumes
independent draws from the same distribution and applies per metric.
Checks within a workflow share history. Repeating one task measures
repeatability on that task. Confirm broader claims on unseen tasks.

Apply the following rules in order. Bounds refer to the intervals above.

1. **Rollback** if any check is lost, abandonment increases, or a resource
   lower bound exceeds $1$. Gaining another check cannot cancel a loss.
2. **Hold** if any candidate check fails, any candidate submission is
   abandoned, the quality interval is unavailable, a resource has missing
   pairs, or a resource upper bound exceeds $1$.
3. **Review** if the quality lower bound is positive or any resource upper
   bound is below $-1$. Otherwise **hold**.

These recommendations leave live policy, guidance and approvals unchanged.

### Repeat a comparison

```sh
bin/agent experiment cycle proposal --baseline "$PROFILE" --baseline-ref "$BASE" --candidate "$PROFILE" --candidate-ref "$HEAD" --checker "$TOOLS" --trials 8
bin/agent experiment cycle proposal --job "$JOB"
bin/agent experiment cycle proposal
bin/agent experiment audit HEAD
```

Use the same host profile for a harness comparison. The first call
freezes the plan and returns a ticket. The host applies its pinned
configuration and supplies only the prompt and workspace to a fresh
session. Submit with the job ID and measured cost and minutes when
available. Each submission returns the next ticket or grades the final
pair. Call without a job ID after an interruption. Keep the baseline
fixed. Use a new name for another proposal.

Review the audit monthly and before retiring guidance. It matches
single-file comparisons with identical host profiles against unchanged
baseline content. Changes to multiple components or host settings
cannot isolate a component's effect. Missing evidence stays untested.
Retest changed or expired guidance. For a proposed removal, compare the
current version with an otherwise identical revision omitting only that
component. Inspect the actual task mix, the evidence of improvement and
the human review requirements before deciding. A stale record alone
cannot justify deletion.

## Route and review

Run `bin/agent context --files scripts/figures/generate_pe_data.py` for a
worked example. Both context and route return `guides` for discovery.
The `finance` and `topics` groups provide the relevant heading, invariant,
implementation paths and scoped checks. The private handoff flags related
guides and identifies files in the patch. Check the actual section even if
the file changed. Guidance is advisory and never changes review requirements.

Use `python3 -m scripts.agents.doc_structure audit` to compare tracked path
coverage, eligible research orders and instruction size after a change.
Counts measure direct retrieval. A guide reached by a link can have zero
direct matches. Check actual relevance with
`make test-py FILE=tests/python/test_guide_context.py`. When a task misses
its guide, record the path and expected section there with an unrelated
control. Update [the topic map](../../scripts/agents/guide_context.py) or
[financial routes](../../scripts/agents/financial_context.py). Run
`make docs-check` to validate referenced headings, owners and test files.
Use [observed outcomes](#record-delivery-and-subsequent-outcomes) to judge
whether the fix reduced repairs.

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
