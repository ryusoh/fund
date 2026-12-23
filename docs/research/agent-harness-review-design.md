# From shared checkouts to evidence-based review

This design study covers the shared-checkout audit at `5a2de485c` and its
follow-up at `38795d5f6`. It updates the earlier design models and
records why coordination and review changed. The
[architecture overview](../agentic-harness-architecture.md) describes the
current system. The [operating guide](../agents/parallel-work.md) contains
the commands, gate inventory and reviewer roles.

## Review the outcome first

The developer describes the result in chat. Agents operate `bin/agent`,
prepare the evidence and link a local HTML report. Open VS Code for design
choices, financial logic, unexpected changes and disputed results. A report
never grants publication rights.

### Gaps found at `38795d5f6`

A worker could choose an unrelated passing check at handoff. Review relied on
a person opening the diff. Two PR workflows requested similar reviews, and
a successful Pages deployment did not prove that the expected revision was
live. There was no shared record of repairs, acceptance or escaped defects.

The design draws on [OpenAI's worktree and review loop](https://openai.com/index/harness-engineering/),
[Anthropic's independent evaluator](https://www.anthropic.com/research/harness-design-long-running-apps),
[Stripe's bounded retries](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents)
and [Faire's review routing](https://cursor.com/blog/faire). This repo keeps
the existing human approval boundary for publication.

| Stage     | Agent responsibility                                                                                                                            | Evidence for the developer                                              |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Plan      | Translate intent into an observable result, scoped check, write paths and dependencies                                                          | Inspectable acceptance criteria                                         |
| Start     | Discover active work and assign separate worktrees to ready writers                                                                             | Owner, base and blocked paths                                           |
| Verify    | Run the agreed command against a stable patch and independently replay it                                                                       | Command, outcome, reviewed digest and visual comparison when applicable |
| Review    | Route by the highest risk in the actual change, ask a separate reviewer to challenge the result and return reproducible findings to the builder | Verdict, repair count and unresolved decisions                          |
| Integrate | Verify the combined result and preserve human approval for consequential changes                                                                | Full gate result and inspectable diff                                   |
| Observe   | Check the deployed revision and track regressions, time and cost                                                                                | Deployment result and local metrics                                     |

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

```mermaid
flowchart TD
    Plan[Work orders and policy] --> Coordinator[Coordinating agent]
    Coordinator --> Registry[(Task registry in the common Git directory)]
    Registry -->|Disjoint scope A| A[Worktree A]
    Registry -->|Disjoint scope B| B[Worktree B]
    A --> Replay[Check patch against pinned base]
    B --> Replay
    Replay --> Reviewer[Review evidence and decide]
    Reviewer -->|Request repair| Coordinator
    Reviewer -->|Accept| Integrator[One integration owner]
    Integrator --> Git[Accepted Git history]
    Git -->|Verify completion| Registry
```

### Reliability and context

A useful thought experiment from the original design is a workflow of 15
independent steps, each with a 96% chance of success. If every step must
succeed on the first attempt, the chance of success is $0.96^{15}$, about
54%. That number is illustrative. A missing requirement can mislead every
worker and reviewer. A checkpoint reduces the cost of retrying an earlier
step, and an independent behavioral test can expose a shared mistake.
Neither guarantees success.

Replaying a growing transcript at every step can require reading a total
of $1 + 2 + \dots + N$ turns. A focused assignment can omit most of that
history. Its size still depends on the relevant code, rules and dependencies.
The earlier inverse attention curve and constant context budget had no
measurements behind them. Use observed cost, time and rework to evaluate
the tradeoff. Keep the plan preamble and prior findings available to a
replacement worker.

### Scheduling and recovery

The old design used the first unresolved order as a program counter. That
serialized independent work. The scheduler now considers every pending
order whose dependencies have been resolved and whose paths do not overlap
an active reservation. Readiness can change between inspection and claim.
The transaction that reserves the paths makes the final decision.

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> IN_PROGRESS: claim
    IN_PROGRESS --> PENDING: release or recover expired lease
    IN_PROGRESS --> FAILED: setup or worker failure
    FAILED --> IN_PROGRESS: retry
    IN_PROGRESS --> REVIEW: verified handoff
    REVIEW --> IN_PROGRESS: repair within budget
    REVIEW --> ESCALATED: repair budget exhausted
    ESCALATED --> FAILED: reject
    REVIEW --> FAILED: reject
    REVIEW --> DONE: verify accepted commit
    PENDING --> SKIPPED: explicit reason
    FAILED --> SKIPPED: explicit reason
```

A failed verification leaves the writer in progress. A repair keeps the
same worktree. A new attempt gets a new token so an old process cannot
submit a late result. A skipped order releases dependencies without
claiming implementation. Completion checks revalidate accepted commits
against Git. A branch rewrite can therefore invalidate an earlier result.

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
