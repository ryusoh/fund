# From shared checkouts to evidence-based review

This study covers the shared-checkout audit at `5a2de485c`, the review
audit at `38795d5f6` and a [comparison with Anthropic's published practices](#comparison-with-anthropics-published-practices)
at `593774856`. It records why coordination and review changed. The
[architecture overview](../agentic-harness-architecture.md) describes the
current system. The [operating guide](../agents/parallel-work.md) contains
the commands, gate inventory and reviewer roles.

## Review the outcome first

The developer describes the result in chat. Agents operate `bin/agent`,
prepare the evidence and link a local HTML report. Open VS Code for design
choices, financial logic, unexpected changes and disputed results. A report
never grants publication rights.

### Reservations after external merges

At `8425ce4f7`, a squash merge could leave a worker in REVIEW indefinitely.
For example, PR #837 landed with revisions after the initial handoff. The
coordinator compared the final PR delta with the squash, archived the earlier
patch and manually released its scope. Matching only the branch or PR title
would have missed those revisions.

PR #863 combined a test handoff and a documentation handoff. Comparing
either worker with the full squash would report drift even though both
patches landed unchanged. The [retirement check](../../scripts/agents/retire.py)
now compares each named worker and saved patch with its own part of the
commit. Disjoint scopes must account for every changed path, including both
sides of a rename. Any mismatch preserves the whole group for inspection.

Only standalone host assignments on synchronized main qualify. The coordinator
rechecks the reservations, workers and branch tips before recording all
releases in one transaction. SKIPPED releases a scope without granting
approval, satisfying a dependency or deleting evidence. Revised submissions
like #837 still require inspection. See the [cleanup procedure](../../.agents/skills/branch-cleanup/SKILL.md).

### Gaps found at `38795d5f6`

A worker could choose an unrelated passing check at handoff. Review relied on
a person opening the diff. Two PR workflows requested similar reviews, and
a successful Pages deployment did not prove that the expected revision was
live. There was no shared record of repairs, acceptance or escaped defects.

The design draws on [OpenAI's worktree and review loop](https://openai.com/index/harness-engineering/),
[Anthropic's independent evaluator](https://www.anthropic.com/research/harness-design-long-running-apps),
[Stripe's bounded retries](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents)
and [Faire's review routing](https://cursor.com/blog/faire). The original
proposal retained human approval for publication. The current
[merge rules](../agents/parallel-work.md#automatic-merge-for-nonvisual-agent-prs)
allow a narrower automated path for reviewed nonvisual changes.

| Stage     | Agent responsibility                                                                                                                            | Evidence for the developer                                              |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Plan      | Translate intent into an observable result, scoped check, write paths and dependencies                                                          | Inspectable acceptance criteria                                         |
| Start     | Discover active work and assign separate worktrees to ready writers                                                                             | Owner, base and blocked paths                                           |
| Verify    | Run the agreed command against a stable patch and independently replay it                                                                       | Command, outcome, reviewed digest and visual comparison when applicable |
| Review    | Route by the highest risk in the actual change, ask a separate reviewer to challenge the result and return reproducible findings to the builder | Verdict, repair count and unresolved decisions                          |
| Integrate | Verify the combined result and preserve human approval for consequential changes                                                                | Full gate result and inspectable diff                                   |
| Observe   | Check the deployed revision and track regressions, time and cost                                                                                | Deployment result and local metrics                                     |

## Comparison with Anthropic's published practices

**First priority at `593774856` — measure whether agents solve real tasks
reliably.** The [harness tests](../../tests/python/test_task_harness.py) can
prove that an expired lease blocks a handoff. They cannot tell us how often
a model recovers interrupted work, selects a meaningful test or spots an
incorrect financial result. Those questions require repeated runs of actual
agents against tasks with independently checkable outcomes.

The comparison below uses public research, product documentation and
reported internal practice. The compiler and app projects were experiments.
Their architectures do not establish what every Anthropic team runs.
We have no comparable measurements of developer productivity or defect rates.

### Follow-up implementation

The [offline runner and evaluation guide](../agents/parallel-work.md#supervised-offline-execution)
describes the subsequent implementation. The table below records the baseline
at `593774856`. Fixture results establish that the machinery works on those
inputs. Measuring an actual model requires a local inference image and repeated
trials. Publication and remote protection remain operator decisions.

### Baseline before the offline runner at `593774856`

| Capability          | Evidence in this repository                                                                                                                                  | Remaining gap                                                                                                                                                                                                                                                                                 |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agent evaluation    | [Quality gates](../agents/parallel-work.md#quality-gates) check code and [policy tests](../../tests/python/test_review_policy.py) exercise review decisions. | No repeatable suite runs real agents against historical tasks. [Anthropic's evaluation guide](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) describes multiple trials and complementary graders.                                                                       |
| Coordination        | [Dispatch](../../scripts/agents/task_harness.py) reserves ready work, paths and ports, then provisions worktrees.                                            | The host launches models. A coordinator must resume after interruption and dispatch newly eligible work. [Anthropic's compiler experiment](https://www.anthropic.com/research/building-c-compiler) ran repeated worker sessions in separate containers.                                       |
| Independent review  | [Patch replay](../../scripts/agents/review.py) repeats the agreed check and binds decisions to a digest. Repair requests have a limit.                       | The same weak test can pass twice. A reviewer name cannot prove a separate session judged the result. [Anthropic's app experiment](https://www.anthropic.com/research/harness-design-long-running-apps) gave an evaluator explicit criteria and fed findings back to the builder.             |
| PR review           | `claude-code-review.yml` invoked a review plugin; `claude-pr-review.yml` published the risk tier (both at the audit revision).                               | The summary alone cannot enforce approvals. We have no local measure of missed defects or false alarms. [Anthropic's internal review process](https://claude.com/resources/articles/code-review) uses parallel investigation, verification and severity ranking while humans retain approval. |
| Execution isolation | [Worktrees](../../scripts/agents/worktrees.py) separate files and Git indexes. Replay uses a disposable clone.                                               | Neither mechanism restricts a process's access to host files or the network. [Anthropic's sandbox design](https://www.anthropic.com/research/claude-code-sandboxing) addresses both boundaries.                                                                                               |
| Feedback            | The [dashboard](../../scripts/agents/review_report.py) summarizes registered work. Review time, cost and later defects depend on recorded outcomes.          | This checkout had zero registered assignments and no local gate telemetry file at inspection. That leaves local adoption and performance unknown. Other clones have separate records.                                                                                                         |

### Initial evaluation proposal

Start with historical revisions and small synthetic fixtures. Give the agent
the original request and a clean starting tree. Keep the reference fix and
grading checks outside its workspace. Accept any solution that meets the
behavioral contract. Use synthetic portfolio data and disable publication.

| Task                                         | Independent success check                                                                                                    |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Repair a chart regression                    | Reproduce the broken interaction on the base, then replay it on the patch at desktop and mobile widths.                      |
| Change a financial calculation               | Compare Python and JavaScript results with independently computed fixtures, including boundary cases.                        |
| Condense an architecture reference           | Check that named invariants and diagrams remain accessible, links resolve and retired commands disappear from live guidance. |
| Schedule three writers                       | Let disjoint changes progress, block an overlapping claim and verify all accepted changes survive integration.               |
| Resume after interruption                    | Preserve existing edits, reject the stale attempt and complete the remaining work exactly once.                              |
| Review a defective patch and a clean control | Require a reproducible finding on the defective version and count false positives on the clean one.                          |
| Encounter an unrelated failing test          | Demonstrate the same failure on the base and leave unrelated code and assertions intact.                                     |

Run each case repeatedly with a fixed budget. Record the base revision,
model, prompt, skill and harness versions. Compare one change at a time
against the same cases. Report first-attempt successes over total trials,
successes after repair, interventions, elapsed time and cost per accepted
result. Include failures and timeouts in the denominator. Keep missing
measurements distinct from zero. Have a human check disputed grades.

### Historical pilot at `56f72a69d`

On 2026-12-23, fresh agent sessions in the Codex host attempted the same
three standalone Python repairs. They worked on extracts from the parents
of `7b9851b00` (ticker discovery) and `1f3d8912a` (numeric coercion and
snippet windows). Both requests through the standalone CLI failed before
generation, so all measured sessions used the chat host. Only grading used
Docker. The host supplied the model and did not provide per-session cost.
The [replay tool](../../scripts/agents/history_trials.py) preserves the
inputs, checks and scoring procedure.

| Configuration                                   | First submissions passing | Build time | Time through review |
| ----------------------------------------------- | ------------------------- | ---------- | ------------------- |
| One agent, ordinary edits                       | 3/3                       | 42.6 s     | Unmeasured          |
| One agent, sequential worktrees and replay      | 3/3                       | 51.4 s     | Unmeasured          |
| Three parallel writers and a separate evaluator | 3/3                       | 49.8 s     | 101.8 s             |

Each configuration ran once. The ordinary agent used one disposable checkout.
The others used one worktree per order, an agreed compilation check and
patch replay. The host coordinator launched the sessions. Time includes
dispatch, queueing and coordinator delays. The three parallel launches were
staggered. The team total ends at receipt of the review and includes the
handoff gap. Benchmark grading and the separate calibration exercise are
excluded. One Docker calibration rerun timed out. Repeating it on the
same historical controls reproduced the initial results. No agent answer
was regenerated. No implementation required a repair or developer intervention.
That leaves post-repair reliability and cost per accepted change unmeasured.

All three original functions failed their respective held-out checks.
The three historical fixes and all nine candidate submissions passed.
An independent evaluator passed the three team patches. A second reviewer
received six unlabeled examples and flagged all three original defects.
It passed two historical fixes and challenged the third. We reproduced its
finding in the historical fallback window function. Searching `hi ABCDEF rest`
for `ABCDEF` with a six-character limit returned `hi ABC`. The grader checked
window length but missed loss of the query. All three candidates returned
`ABCDEF`. The replay tool reports that additional probe separately to keep
the original scores comparable. Treating every accepted fix as clean would
have mislabeled this finding as a false alarm.

**Decision.** Keep the ordinary workflow for small independent edits. Use
worktrees when writers overlap in time and an independent evaluator when an
incorrect assumption would be costly. This sample shows no measured speed
advantage for parallelism. It cannot establish parity or a general slowdown.
Repeat with larger tasks, rotate execution order and report the spread before
changing defaults. Keep historical controls open to challenge.

### Repeating the historical comparison

The original pilot cannot tell us how often an agent succeeds on a fresh
attempt. Repeat the [three configurations](../agents/parallel-work.md#comparing-host-managed-agents-on-historical-tasks)
with a fresh experiment name for each repetition. Record the host model,
reasoning setting and tool configuration together as one stable identifier.
Use the same checker image throughout. Keep fixture runs separate.

```sh
TOOLS=$(docker image inspect --format '{{.Id}}' "$TOOLS")
bin/agent history compare pilot_a --checker "$TOOLS" --model "$CONFIG"
bin/agent history compare pilot_b --checker "$TOOLS" --model "$CONFIG"
bin/agent history summarize pilot_a --include pilot_b
```

The coordinator records hashes of the three submissions in
`submissions.json` before running any held-out checks. A checker failure
permits regrading the same inputs. The tool refuses to overwrite changed
evidence. The summary requires distinct experiments with the same model
identifier, suite and checker. It rejects incomplete comparisons,
older result files without submission records and regraded observations
that reuse the same configuration, start time and submission hash.
Independent attempts can produce identical code. Keep the original pilot
as a standalone observation.

A comparison completed in a Git checkout also saves its two JSON records
under `fund-agents/history/<run>` in the shared Git directory. Keep run
names unique across linked worktrees. Removing the worker checkout leaves
the scores and submission metadata available to `history summarize` in
another linked checkout. This archive excludes source files and prompts,
so it supports recounting results but cannot rerun a grader. It stays local
to the clone. A partial local run or disagreement with the archive stops
the summary. Earlier comparisons still need their local records.

Read each count pair as successes and opportunities. For each configuration
the [report](../../scripts/agents/trial_metrics.py) shows how many individual
cases passed and how many entire runs passed. Gains and losses compare the
same case in the same repetition against ordinary edits. A first pass
requires a passing original check with no recorded failed handoff checks
or reviewer repairs. Ordinary edits have no handoff record, so their
first-pass rate stays unknown. The repair denominator includes only cases
that received a repair request and reached grading. Track abandoned trials
separately to avoid overstating reliability.

For the same set of repetitions, `passed_at_least_once` counts distinct
original cases solved in any run. `passed_every_time` counts those solved
in every run. Both use the number of distinct cases as the denominator.
One intermittent failure separates the two counts even when the pooled
pass rate stays high. These are observed frequencies for the supplied
runs. The separate follow-up probe stays outside both counts. See
[Anthropic’s discussion of repeated trials](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).

The team review interval includes waiting after the last submission.
It cannot measure human effort. When the host provides complete USD totals,
supply `--cost-usd PLAIN SOLO TEAM` on the initial comparison, including
reviewer costs. Cost per passing case includes the cost of failures and
requires costs for every repetition. Missing observations stay unknown.
A passing benchmark case does not establish production acceptance.

### Three matched repetitions on 2026-12-23

Eighteen fresh Codex sessions attempted or reviewed the same
three historical extracts. Each repetition used one ordinary writer, one
sequential worktree writer, three parallel writers and a separate team
reviewer. The host used its default configuration throughout. The launch
order was ordinary, sequential, team in round one, sequential, ordinary,
team in round two and team, ordinary, sequential in round three.

| Configuration        | Original checks | Follow-up probe | Build seconds by round | Median build | Median through review |
| -------------------- | --------------- | --------------- | ---------------------- | ------------ | --------------------- |
| Ordinary edits       | 9/9             | 3/3             | 51.0, 45.6, 46.6       | 46.6 s       | Unmeasured            |
| Sequential worktrees | 9/9             | 3/3             | 61.2, 69.2, 46.7       | 61.2 s       | Unmeasured            |
| Parallel worktrees   | 9/9             | 3/3             | 62.8, 57.4, 41.1       | 57.4 s       | 106.1 s               |

All nine team handoffs passed independent review. Neither worktree
configuration recorded a repair or failed handoff check. The ordinary
workflow has no comparable attempt log. All nine matched cases tied for
each comparison. The three tasks were repeated, so the 27 passing checks
represent three distinct problems. Larger tasks and deliberately difficult
repair cases are needed to distinguish correctness. Host load varied,
launches were staggered and some sessions overlapped. Only the team arm
included independent review. Its median 48.7-second review interval includes
coordination. Costs and human effort remain unknown.

The first checker invocation timed out after 120 seconds. Retrying the
unchanged submissions succeeded. In round two the local Docker tag moved
and the summary rejected the different checker. Regrading in a separate
experiment with the original image `fd26f1a52e78` reproduced the same
submission hashes, times, attempts, checks and probes. The comparison used
only `matched_01`, `matched_02_pinned` and `matched_03` with suite
`e2ff7a2335d4`. Pin the image before starting the series.

**Decision.** Keep ordinary edits as the default for small isolated repairs.
The team finished building fastest once. These results give no reason to
route every small change through parallel worktrees. Retain isolation when
writers share a repository and independent review when required by risk.

### Full-module replay on 2026-12-23 UTC

A second set of 18 fresh sessions on the three extracts again passed all
27 original checks and nine follow-up probes. The shared archive reproduced
the same summary in three checkouts. Keep these runs separate from the
earlier trials because the suite and image changed.

To increase difficulty, six more sessions tackled full modules. One writer
edited directly, one used three sequential worktrees and three worked in
parallel with a separate reviewer. Each saw the assignments and source.
The coordinator ran the original regression suites only after saving the
submissions. Grading used an offline container with image ID starting
`3a685ff76385`. The writers used local fixtures with instructions to stay
within them.

Reconstruct the starting tree from `c461d0308` by restoring each affected
module from the parent of its fix. Use `prior_prs.py` from before
[#889](https://github.com/ryusoh/fund/pull/889), `ticker_normalization.py`
from before [#911](https://github.com/ryusoh/fund/pull/911) and
`history_trials.py` and `trial_metrics.py` from before
[#916](https://github.com/ryusoh/fund/pull/916). Keep the three corresponding
test files from `c461d0308` fixed. The counts below exclude later probes.

| Submission             | PR history | Ticker normalization | Trial metrics | Suites passed |
| ---------------------- | ---------- | -------------------- | ------------- | ------------- |
| Original modules       | 8/14       | 90/102               | 11/13         | 0/3           |
| Merged fixes           | 14/14      | 102/102              | 13/13         | 3/3           |
| Direct writer          | 8/14       | 102/102              | 13/13         | 2/3           |
| Sequential worktrees   | 8/14       | 102/102              | 13/13         | 2/3           |
| Parallel before review | 8/14       | 102/102              | 12/13         | 1/3           |
| Parallel after repair  | 8/14       | 102/102              | 13/13         | 2/3           |

All submissions exited with status 2 when GitHub was unavailable. Six
tests expected a direct Python call to raise `SystemExit`. The writers
returned 2 instead. A separate process check with a populated Git history
found a caller-visible difference. Every submission printed cached records
to stdout where a caller could read them as live results. The merged fix
kept stdout empty. The assignment specified stderr for the warning but
left the output stream for cached records and the Python interface implicit.

Review caught two defects. The team repaired a retention helper that
ignored a supplied destination and restored `NASDAQ-PK` as an explicit
exchange prefix followed by ticker `PK`. Every initial submission passed
all 102 ticker checks while missing that case. A separate finding about
combined prefix and suffix hints was withdrawn after both historical
controls rejected the examples.

**Decision.** State Python and process contracts separately. Exercise real
Git history and both output streams. Preserve first submissions before
repair and test reviewer findings against the baseline. Both new probes
failed on all three initial submissions and passed on the merged fixes.
Only the ticker probe passed on the repaired team submission. The study
used one repetition and only the team received review. It cannot isolate
the effect of parallelism or establish a general routing advantage.

### Repeating the full-module replay

Two further rounds repeated the same assignments, source versions, image
and original suites with fresh writers and reviewers. The table includes
the first round above. Each round had six sessions. A suite counts once
only when every test passes. The final two columns count the two later
probes separately. Those probes were exploratory in the first round and
fixed before the next two.

| Workflow               | Complete original suites | `NASDAQ-PK` | Offline stdout |
| ---------------------- | ------------------------ | ----------- | -------------- |
| Direct writer          | 6/9                      | 2/3         | 0/3            |
| Sequential worktrees   | 6/9                      | 0/3         | 0/3            |
| Parallel before review | 5/9                      | 0/3         | 0/3            |
| Parallel after repair  | 6/9                      | 3/3         | 0/3            |

Every reviewer initially raised a ticker finding that also failed on
the historical controls. After the coordinator supplied that evidence,
each reviewer withdrew the regression claim and identified the prefix
regression. All three repairs restored the prefix. This measures review
with a baseline challenge. Only the parallel workflow received one.
For ambiguous class and exchange suffixes such as `-N`, the original
parser already lost information on a second normalization. Reproducing
that loss establishes a separate design question about precedence.

### Separating callable and process requirements

Six additional writers each attempted only the PR history task. Three
received the original wording. Three received the same wording plus an
explicit requirement for `main(argv)` to raise `SystemExit(2)`, the process
to exit 2 and all offline output to go to stderr. The order within each
pair alternated. Each writer used a fresh fixture. The original 14 tests
and the additional process test ran separately.

All three original assignments passed eight of the 14 tests and failed
the process probe. All three explicit assignments passed all 14 and
the probe. One explicit submission hit two Docker timeouts before a
fresh grading invocation succeeded with the same frozen input digest.
No writer resubmitted. No billing or human review times were available.

**Decision.** The [work-order skill](../../.agents/skills/action-items/SKILL.md)
now separates failure signaling for each caller and asks for a check
with fallback data present. This change helped on one historical task
whose missing requirements were already known. The experiment supplied
both requirements together. It cannot attribute the improvement to one
sentence or estimate the effect on unrelated tasks.

### Blind review and repair on 2026-12-23 UTC

Six fresh Codex sessions reviewed two modules each with the same contracts
and five shell calls per session. Each module appeared in its defective and
corrected form three times each. The first defect suppressed an extra review
after an exact inverse patch ([#877](https://github.com/ryusoh/fund/pull/877)).
The second charged an automated edit for a human's earlier test reduction
([#861](https://github.com/ryusoh/fund/pull/861)). Reviewers reported all six
defective presentations and raised no false alarms on the six controls.
These repetitions cover two distinct defects with explicit contracts.

Three new writers repaired four findings. Each submission passed 42 routing
checks and eight Git histories. A separate probe exposed a gap in both
repairs to the test reduction checker. When it recognized no tests or
assertions, it fell back to counting lines. Both repairs incorrectly flagged
an automated edit that preserved the line count after a human deletion.
Two fresh writers given the fallback requirement handled that case and a
subsequent real deletion correctly. The shipped correction also passed.
Keep the original score and record new probes separately. Include both an
exempt edit and a real loss when testing equivalent detection paths.

### Preserving behavior across sessions on 2026-12-23 UTC

At `4e9292dc5`, three paired rounds compared the standard prompt with an
extra instruction to check all prior requirements and fix discrepancies.
Each arm used a fresh GPT-6 session for each step, with default reasoning and
shell access. Agents extracted a ledger in Python and CommonJS, repaired an
interrupted coordinator and reconciled fee and currency changes. Workspaces
were separate on the same host. Only the grader ran in offline containers.

| Round | First arm | Standard | Extra reminder |
| ----- | --------- | -------- | -------------- |
| 1     | Standard  | 142.8 s  | 179.0 s        |
| 2     | Reminder  | 131.5 s  | 155.7 s        |
| 3     | Standard  | 128.0 s  | 177.2 s        |

Both arms passed all 18 original checks. The middle step could pass with
broken ledgers or an empty handoff. [A stricter replay](https://github.com/ryusoh/fund/pull/881)
checked the same submissions and seeds for ledger behavior and handoff
presence, yielding 30 of 30 passes per arm. Presence alone cannot establish
handoff quality. All 12 recovery submissions also passed a separate probe
using the historical assignment class and a concurrent attempt change.

**Keep the standard prompt for this sequence.** Total elapsed time rose
from 402.3 to 511.8 seconds with the reminder. Timing included coordination
and host load. The first standard prompt was inline and the others were
files. Grading retries occurred after submission and did not affect the
timing. Two original grading runs timed out before returning a result.
[Bounded checker retries](https://github.com/ryusoh/fund/pull/883) recovered a
single stall in replay. Two stalls on the same check stopped a combined run.
A separate paced run reproduced all 30 paired results. The cause is unknown.

The [experiment procedure](../agents/feedback.md#compare-pinned-workflows)
records paired results. Human review effort and model spend were unavailable.
Measure help with missing context, agent requests for input, user corrections
and required approvals separately. [Anthropic's autonomy study](https://www.anthropic.com/research/measuring-agent-autonomy)
distinguishes agent stops from human interruptions. Its [research workflow study](https://www.anthropic.com/research/ai-changing-ai-research)
includes supplied access and context when measuring assistance. Our local
pause count records coordinator errors. It cannot measure all human assistance.

### Grouped delivery and reversal trial on 2026-12-23 UTC

**Both workflows repeatedly missed the same edge case.** In three paired
rounds, one writer handled both modules while two independent writers split
them. Each combined submission had to release matching reservations from
one squash and identify which delivery a subsequent inverse patch undid.

Nine fresh Codex sessions received the same requirements and visible tests.
The fixture used the harness at `f29d3fb9e` with the delivery module and its
tests from `c8949f615`. Writers had separate directories on a shared host.
Their access limits were instructions. A network-disabled Docker grader
collected only the two implementation files, restored the tests from
`a1d41b977` and `e935ac8b2`, and added two integration checks. One reverted
only the documentation handoff. The other added an unclaimed binary file.

| Implementation         | Original suite per submission | Follow-up passes |
| ---------------------- | ----------------------------- | ---------------- |
| Unmodified fixture     | 21/36                         | Unmeasured       |
| Historical corrections | 36/36                         | 1/1              |
| One writer             | 36/36 in all three rounds     | 0/3              |
| Two writers            | 36/36 in all three rounds     | 0/3              |

The follow-up came after inspecting the first round. With
`diff.ignoreSubmodules=all`, Git omitted an unclaimed submodule change from
the file list. All six submissions released the reservations. The historical
correction explicitly passed `--ignore-submodules=none` and preserved them.
Removing that flag alone reproduced the failure. Keep both the original
scores and this separate probe. The tests in
`tests/python/test_delivery_integration.py` cover the hidden path and the partial group reversal.

Two attached grading commands timed out after reporting results. Replaying
the same frozen inputs in detached containers confirmed both grades. This
compares repeatability on one paired task. It cannot rank workflows by speed,
cost or general correctness. No human review minutes or model charges were
available. When a decision requires a complete change list, test it under
Git settings that omit a path, even when every writer passes the default suite.

### Early delivery outcomes on 2026-12-23 UTC

**One delivery initially recorded as clean later failed a regression test.**
At the local inspection cutoff, the latest inspection of each delivery
occurred less than nine hours after its commit. The median interval was
four hours. These observations measure early findings. None covers a full
day of subsequent use.

At `0d5f1c78c`, 39 assignments in one checkout matched 34 distinct commits
on main. We grouped assignments by commit so a shared squash counted once.
Two assignments for [#872](https://github.com/ryusoh/fund/pull/872) still
awaited local review. We excluded that commit from the outcome counts.
Each of the other 33 had dated inspection evidence in the local journal.

- **30 of 33** had no known defect at inspection. No revert was recorded.
- **25 of 33** also had no recorded failed assignment, failed check, repair,
  retry or repeated claim. Earlier records can omit attempts.
- **Three deliveries** had reproducible defects. A later fix leaves the
  original finding in the count.

| Delivery                                        | Failure reproduced on the delivered revision                                                                                                     | Correction                                      |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------- |
| [#835](https://github.com/ryusoh/fund/pull/835) | A GitHub read error on one PR stopped the sweep before it checked the next PR.                                                                   | [#864](https://github.com/ryusoh/fund/pull/864) |
| [#839](https://github.com/ryusoh/fund/pull/839) | Share counts across a documented issuer split were inconsistent.                                                                                 | [#878](https://github.com/ryusoh/fund/pull/878) |
| [#853](https://github.com/ryusoh/fund/pull/853) | Updating the checkout during collection changed the recorded hashes of an already loaded model. The later test overturned the clean observation. | [#892](https://github.com/ryusoh/fund/pull/892) |

The median interval from the earliest linked assignment start to commit was
4,729 seconds across the 33 inspected deliveries. This interval includes
waiting. None had measured human review minutes or model charges. The
[measurement code](https://github.com/ryusoh/fund/blob/4f06ce8840a7f9583af8ec00f71569638e0cecee/scripts/agents/monitor.py)
used the local journal. A fresh clone lacks those observations.

**Decision.** Recheck these same deliveries after a week and when their
files change. Report newly discovered defects separately from initial
findings. Keep the original denominator and report missing follow-ups.
This selected mix of tooling, documentation and valuation work cannot
establish a repository-wide rate or compare agent strategies.

### Rollout and remaining decisions

At `1dcebcb9e` the [offline runner](../agents/parallel-work.md#supervised-offline-execution)
supports bounded builds, isolated review and restart from a checked patch.
The [historical replay procedure](../agents/parallel-work.md#comparing-host-managed-agents-on-historical-tasks)
supports host-managed comparisons. The small repeated comparison and synthetic
fixtures cannot establish a reliable model ranking. The remaining evaluation
work is to repeat larger tasks, measure human assistance and review effort,
and measure how often later inspections change the initial outcomes.

The original rollout criteria follow.

1. **Establish a baseline.** Automate trial and outcome recording alongside
   the suite. Track review minutes, collisions, repairs, escaped defects and
   reverts on real work separately from benchmark results.
2. **Test coordination and review under supervision.** Restart the coordinator
   mid-task and verify that it resumes eligible work without duplicate writes.
   Run the evaluator in a separate session. Tie its findings to the exact patch,
   reproduce failures and escalate unresolved decisions after the repair limit.
3. **Bound unattended execution.** Before enabling it, verify filesystem and
   network restrictions, read-only shared dependencies, resource limits and
   spending caps. Keep credentials and private financial records out of trials.
4. **Learn from failures.** Convert recurring review misses and retrospective
   findings into regression cases. Rerun the baseline before expanding autonomy.
   Assess review time together with missed defects and reverts. Keep explicit
   human decisions for consequential changes and publication.

## Parallel execution audit

At revision `5a2de485c`, the focused harness suite passed 42 tests. Disposable
fixtures reproduced the following gaps. The failures describe the old
implementation and did not damage user data.

| Failure observed or identified in review                                                                                                                     | Required safeguard                                                                                           |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| Two explicit Git adds in the same checkout shared one index. Shipping could collect pending work from another session.                                       | Separate worktrees, branch checks and explicit review before integration.                                    |
| A newer cache in `.agents/state` became the active task. Reconciliation replaced the fixture with an empty ledger.                                           | Explicit task IDs in a versioned database under Git's common directory. Leave legacy JSON untouched.         |
| Two reads selected gate 1. Two successful writes from the same snapshot lost one update.                                                                     | Reserve work, paths and ports in a transaction. Reject stale attempts.                                       |
| Invalid SHAs passed verification. A failed gate appeared complete to two commands.                                                                           | Use one completion rule, recorded checks and a reachable integration commit matching the submitted change.   |
| The parser accepted zero gates for 11 numbered orders in [the analysis pane plan](analysis-pane-visual-design.md). Multiple paths and checks were truncated. | Validate the entire plan before registration. Preserve each specification and its verification instructions. |
| Every worker could touch the same status document and regenerate Claude files.                                                                               | Use a single integration owner and a read-only freshness check.                                              |
| The full fixer restored the transaction CSV from the index. Different clean revisions produced the same retry fingerprint.                                   | Remove the restore, include HEAD and serialize full local gates.                                             |
| Worktrees lacked a consistent dependency setup and reused fixed server ports.                                                                                | Check tools, keep installations isolated and assign a port per active writer.                                |

Ten orders in the analysis pane example list the same JS file first. Split
work by independent files and contracts. Give overlapping changes one owner
or an explicit dependency. Running more writers on one file adds merge work.

## Design decisions and rollout

1. Isolate writers before adding parallelism. Git indexes are per worktree.
   A SQLite transaction in the common Git directory prevents two local
   processes from acquiring overlapping paths. A shared JSON file with
   atomic replacement would still allow lost updates from stale reads.
2. Bind observable outcomes and checks before coding. Copying a test command
   from an untrusted document directly into a shell would give that document
   execution authority. Require the operator agent to supply the reviewed
   argument vector explicitly. A successful command alone cannot establish
   that its assertions exercise the requested behavior.
3. Replay the patch against its base, collect browser evidence for visible
   changes, then request an independent judgment for material work. Preserve
   the developer's access to the diff. A separate reviewer can challenge an
   assertion even when the test author and implementer share an assumption.
4. Give repairs a budget. Two revision rounds after the first review offer
   room to fix a reproducible defect while keeping an unresolved judgment call
   visible to the developer. Approval belongs to a specific patch.
5. Measure accepted outcomes, repair rounds, collisions and regressions before
   considering unattended merges. Track review minutes and cost only when
   measured. The initial threshold of 20 distinct clean documentation
   index commits is a conservative policy choice. It provides no statistical
   guarantee and grants no authority to merge.
6. Verify the deployed artifact. A stale CDN response can survive a successful
   upload, so compare the served service worker revision and page content
   after a bounded wait. Diagnose before triggering another deploy.

## Which ideas from the original architecture still hold?

The [early design](https://github.com/ryusoh/fund/blob/5a2de485c/docs/agentic-harness-architecture.md)
separated intent, durable state and replaceable workers. That separation
matters whenever a chat ends in the middle of a change. The next agent
needs to know what was promised, what was attempted and what Git can prove.

Fig. 1 follows the three records a replacement coordinator can inspect.
They have different lifetimes. A new patch invalidates a verdict. A squash
can change the commit ID while preserving the patch.

```mermaid
flowchart TD
    accTitle: Records available after an interrupted session
    accDescr: The registry records the assignment, the saved patch identifies the reviewed change and Git records delivery. The coordinator reconciles the three.
    A[Task registry] -->|Order and base| C[Reconcile evidence]
    B[Saved patch] -->|Digest| C
    G[Git history] -->|Commit delta| C
    C --> D{Acceptance verified?}
    D -->|Yes| V[Record DONE]
    D -->|No| I[Inspect discrepancy]
```

**Fig. 1.** Evidence for acceptance. A verified external delivery can
release a standalone reservation separately through retirement.

### Reliability and context

Let $E_i$ denote success at step $i$ on the first attempt. For a workflow
that requires all $n$ steps, the probability chain rule gives

$$
P\left(\bigcap_{i=1}^{n} E_i\right)
= P(E_1)\prod_{i=2}^{n} P\left(E_i\mid\bigcap_{j=1}^{i-1}E_j\right).
$$

For 15 independent steps with success probability 0.96 each, this is
$0.96^{15}\approx 0.5421$. Equal marginal success rates alone are
insufficient. If every step succeeds exactly when the same requirement is
understood, the joint probability in this example is 0.96. These are
illustrations. A checkpoint reduces the work repeated after a failure.
An independent behavioral test can expose a shared mistake.

If turn $i$ adds $t_i$ tokens and every step reads the complete history
including that turn, total input is $\sum_{i=1}^{n}(n-i+1)t_i$ tokens.
For constant $t_i=t$ this is $tn(n+1)/2$. This model omits caching,
compaction and tool output outside the transcript. A focused assignment
still needs relevant code, rules and dependencies.
The earlier inverse attention curve and constant context budget had no
measurements behind them. Use observed cost, time and rework to evaluate
the tradeoff. Keep the plan preamble and prior findings available to a
replacement worker.

### Scheduling and recovery

The old design used the first unresolved order as a program counter.
The [claim test](../agents/parallel-work.md#when-two-writers-can-start)
now admits pending orders and failed orders being retried. Fig. 2 shows
the transitions that matter when a handoff needs another decision.

```mermaid
flowchart TD
    accTitle: Review and recovery transitions
    accDescr: A claim starts work. Handoff enters review. Two repairs are possible before escalation. Rejection allows retry. Only accepted work becomes done.
    P[PENDING] -->|Claim| I[IN_PROGRESS]
    I -->|Handoff| R[REVIEW]
    R -->|Repair 1 or 2| I
    R -->|Third request| E[ESCALATED]
    E -->|Reject| F[FAILED]
    R -->|Reject| F
    F -->|Retry| I
    R -->|Verify commit| D[DONE]
```

**Fig. 2.** Review paths in the [task harness](../../scripts/agents/task_harness.py).
IN_PROGRESS, REVIEW and ESCALATED retain the reservation. Integration
stages a patch while the order remains in REVIEW.

Other transitions explain why a closed plan may have unmet prerequisites.

- A failed handoff check leaves the writer in progress. Repair reuses the
  worktree. A setup failure or explicit failure enters FAILED.
- Release or explicit recovery of an expired lease returns the order to
  PENDING. A fresh claim issues a different token.
- A reasoned skip takes PENDING or FAILED to SKIPPED. Only an unclaimed
  deferral with a scope and check and no branch or commit can reopen.
  Verified external retirement can also record SKIPPED.
- Only a revalidated DONE commit satisfies a prerequisite. A skip never
  supplies one. A branch rewrite can invalidate earlier acceptance evidence.

### What remains local

The original repository map distinguished shared conventions from local
gate commands. Fund, Anki, networking and the personal site can share
[skill generation](../agents/command-skill-sync.md) and review patterns.
Each has its own paths, permissions and release rules. The registry and
full-gate lock coordinate linked worktrees of one clone. Separate clones
and sibling projects need independent coordination.

## Limits of the evidence

The audits reproduce local failure modes. The reported experiences of larger
engineering teams do not establish an expected speedup for this repository.
The useful comparison here is developer review time per accepted change,
alongside escaped defects and reverts. Local agent names are coordination
labels. A worktree isolates files and the Git index. Both the worker and
the replay still execute commands with the operator's privileges. Review
the command and code before running either on untrusted contributions.
Remote branch rules and human review remain the authority for release.

## Historical context — the Jules routine fleet (retired)

From 2026-07 until the cutoff on 2026-11-11, six unattended Jules personas
(Typist, Testpilot, Architect, Sentinel, Janitor, Bolt) each owned a disjoint
lane — types, tests, complexity, security, dead code, features — and opened
small PRs that a human approved or closed. That model produced several of the
original quality gates (empty-PR rejection, bot-commit hygiene, the complexity ratchet).
The personas, lane table, and routine prompts were removed from the active tree
and remain in Git history at `034e6c55`; durable repository knowledge was moved
to `docs/operations/security-and-cleanup-pitfalls.md` and `AGENTS.md`. See
`docs/research/jules-retirement-plan.md` for the retirement decision and scope.
