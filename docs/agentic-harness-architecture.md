# Agentic harness architecture

The developer describes the outcome and decides on protected changes. The
coordinating agent runs `bin/agent`, assigns work and brings back a diff,
test results and any decisions that need human judgment. The developer can
inspect the diff in VS Code or start with the private review report.

## How a change moves through the system

A **work order** specifies an observable result, writable paths, prerequisites
and a check. A **handoff** is a saved patch with evidence against a particular
base commit. Fig. 1 shows how two independent orders can proceed at once.

```mermaid
flowchart TD
    accTitle: Parallel work and integration
    accDescr: One coordinator reserves two disjoint scopes. Each worker submits a separately checked patch. One integrator checks the combined change.
    C[Coordinator] --> R[(Shared task registry)]
    R -->|Scope A| A[Worktree A]
    R -->|Scope B| B[Worktree B]
    A --> X[Replay and review A]
    B --> Y[Replay and review B]
    X --> I[One integrator]
    Y --> I
    I --> G[Combined checks]
    G --> P[Pull request]
```

**Fig. 1.** Two writers share a registry and use separate Git indexes. Each
worker submits a separate patch for replay before integration.

For example, one writer can change a parser and its tests while another
updates an unrelated guide. If the guide needs the new parser contract,
declare a dependency. Disjoint files prevent write collisions but cannot
establish that two changes work together.

## Who owns what

| Owner       | Responsibility                                                            | Evidence to inspect                                                                       |
| ----------- | ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Coordinator | Choose scopes, check prerequisites and recover interrupted work           | Plan, base commit, lease and reservation in the [registry](../scripts/agents/registry.py) |
| Worker      | Implement the order and run its check                                     | Patch and result from the assigned worktree                                               |
| Reviewer    | Check behavior, edge cases and whether the test proves the requirement    | [Replay and verdict](../scripts/agents/review.py) tied to the patch digest                |
| Integrator  | Combine reviewed changes, regenerate shared outputs and run the full gate | Integrated diff and private `scratch/agent-review.html`                                   |
| Developer   | Decide protected changes and authorize deployment separately              | Current diff, review, checks and any browser evidence                                     |

The chat host launches interactive workers. The [supervised offline runner](agents/parallel-work.md#supervised-offline-execution)
can instead run builders, checks and reviewers in separate containers.
Linked worktrees share a SQLite registry in Git’s common directory and a
lock for full local gates. Scoped checks can run concurrently. Separate
clones need their own coordination.

The reviewer can submit [structured findings](agents/parallel-work.md#structured-repairs)
against the verified patch. The coordinator validates the batch, carries open
items into repairs and records the resolving digest after a fresh pass.
The [live dashboard](agents/feedback.md#live-progress-and-recovery) derives
next steps from assignment changes, interruptions and lease expiry. Session
hooks and the local event stream expose those suggestions without changing
review or publication authority.

## From a monitor alert to a verified fix

The [analysis workflow](../.github/workflows/analysis-sync.yml) owns the rolling
monitor issue. Its committed alert snapshots drive the private
[research inbox](../.agents/skills/research-inbox/SKILL.md). A successful
publication can precede later ticker edits, so the coordinator reads the
valuation inputs at the commit that published the alerts. It checks the
valuation digest there and rechecks current research before proposing a patch.

The [replay code](../scripts/analysis/triage_brief.py) follows first-parent
history. Each assignment pairs a publication commit with a scope. Issuer
diagnostics can share one investigation while cap decisions, insider evidence
and shared macro regimes have their own scopes. The private SQLite transaction
saves assignments and the cursor together. A one-time backfill can include
the baseline. The journal and supporting notes require durable private storage
outside the checkout. A preview needs only Git history.

The [coordinator](../scripts/analysis/research_inbox.py) records evidence
receipts and links a case to its PR. The [PR maintenance coordinator](agents/parallel-work.md#local-pr-repair)
handles eligible repairs. A supported disagreement can finish research while
the warning stays visible. Verifying a fix requires the linked merge into
main, a later comparable publication and clearance of the original conditions.
Missing observations leave verification pending. Price-shock cases require
a recent, measurable move in the ticker history at the publication commit.
Gate 1 and position limits remain owner decisions. The inbox commands
neither schedule runs nor publish to GitHub.

For [insider coverage](../scripts/analysis/insider_activity.py), check the
filing window separately from the corporate event scan. After a repair, match
a successful analysis sync to its published inputs and the rolling report.
For each affected issuer, require fresh, complete insider data and confirm
the coverage warning is absent in both places. Other input concerns can
keep the issuer review open.

### Routing recurring warnings

The [warning policy](../scripts/analysis/monitor_warnings.py) is shared by
the issue renderer and the daily read-only `research_inbox warnings`
command. It groups matching fiscal or fund-basis diagnostics under one
issuer row. Every original ID remains visible. Counts, transitions and the
journal still use the individual conditions. A pending observation keeps
its own row. No grouping can clear an alert.

The daily coordinator checks all active warnings against a validated
publication, including those unchanged since the last research slot.
`OWNER_DECISION` routes limits and unknowns to the owner. `AUTO_FIX` sends
stale data to pipeline diagnosis. `RESEARCH_PENDING` queues source checks.
`MONITOR` retains model comparisons for new evidence. These routes grant
no authority.

### Publishing review progress

The coordinator updates [public review metadata](../valuation/monitor_reviews.json)
after checking the evidence. Use one dedicated review PR for changed records
per pass. Follow the same branch, independent review, checks, holds and ready
handoff as for resolver repairs. Verify the result on the next successful
analysis sync. Never post directly on the issue or publish notes, journal
contents, evidence paths, balances or free text.

1. Run `research_inbox warnings` on the pinned publication. Match individual
   warning IDs and their `fingerprints` even when grouped together. Recheck
   sources on changed evidence even when the public wording stays the same.
2. For each investigated ID record its `fingerprint`, UTC investigation date
   (`checked`), next UTC review date (`next`, within 30 days), `status` and
   primary `blocker` from the [allowed values](../scripts/analysis/monitor_reviews.py).
   Use `INVESTIGATING` for unfinished work, `WAITING_FOR_EVIDENCE` for missing
   observations and `RESEARCHED_NO_CHANGE` for a supported difference. Retain
   `HUMAN_DECISION` and `PR_OPEN` where appropriate. Never advance dates on a
   quiet poll, a missed run or a failed check. The report flags due reviews
   and requests a recheck when the alert changes. These dates do not advance
   the private follow-up clock.
3. Only after the private journal verifies the fix, replace the record with
   `status` of `VERIFIED_FIXED`, `checked` and the merged PR number (`pr`).
   Remove stale records after 30 days. The issue shows these receipts for
   30 days while the ID is absent. Missing or invalid metadata cannot
   suppress an alert. A resolution-only publication sends a transition
   comment even when no new alert appears. A cleared ID alone cannot prove
   a repair.

### Parallel research for pending warnings

The scheduled Codex Cloud coordinator follows the
[research procedure](../.agents/skills/research-inbox/SKILL.md) for every
`RESEARCH_PENDING` case and follow-up. At each research slot it pins the
publication and divides new and due work among read-only workers. Workers
run in parallel in waves as capacity allows. They can reuse evidence for
one issuer while keeping each alert and reason distinct. A later pass
resumes unfinished checks from the private handoff. The two-issuer and
one-draft limits apply only to other research. The pipeline repair limit
is independent.

Workers receive scoped inputs and return dated evidence and open questions.
Only the coordinator accesses credentials and the private journal. It
checks primary sources, saves evidence and runs the full gates serially.
Each independent verified correction gets a dedicated branch and draft PR.
For example, one parser defect affecting several issuers gets one PR.
An unrelated fiscal-period correction gets its own PR. Overlapping edits
wait for revalidation against the latest main.

Each journal assignment can link to one PR. The private handoff maps any
additional PRs to their reasons without replacing that link. For each
fix, verify the merge in a successful analysis sync and compare fresh
inputs, the publication digest and the live issue. Report partial
recoveries separately. The case stays open while any original condition
remains unresolved or lacks comparable evidence.

### Independent follow-up after thesis closure

The daily coordinator runs capture on weekends and on unchanged publications.
It reads `followups.queue` separately from the alert queue. The
[discovery rules](../scripts/analysis/research_watch.py) examine every issuer
in the validated publication for Gate 1 conditions and historical
`CLOSE_LONG` or `EXIT` decisions. The private roster retains previously
enrolled issuers across coverage gaps. No ticker list, active position,
warning or new publication is required. An explicit purchase separates
closure episodes. Reaffirming a close leaves the original date intact.

The [follow-up journal](../scripts/analysis/research_followup.py) maintains
a separate clock and version history for each issuer. Discovery makes the
first review due immediately. On every pass check issuer, customer and
filing sources, including on `TRACK` days. Register material changes once
before evaluating the queue again. A new filing, change in a prediction,
dated review or earlier deadline can bring work forward. Preserve both the
original and postponed deadlines. A quiet check cannot move the deadline
past 30 calendar days from the confirmed version’s frozen UTC date.

For `IN_PROGRESS`, resume the frozen packet and request only missing work.
For `DUE`, follow the [independent review procedure](operations/valuation-research.md#independent-research-after-thesis-closure).
Run the strongest new business case and downside analysis in separate blind
contexts. Freeze both before disclosing prior assumptions. A third reviewer
checks the exact draft and primary evidence. Only confirmation advances
the version. Carry unresolved milestones into the next review. Evidence
arriving after the freeze remains pending. Research stays private and
shadow-only. It cannot reopen the old thesis or authorize trades or sizing.

The coordinator holds one lock across the production pass. Compare the
read-only journal, verified backup and prior handoff before capture.
After capture and every change, back up and verify the complete ordered
follow-up history, including changes confined to SQLite. Reconcile each
issuer’s `history` and `list` with the stored receipt, evidence hashes and
dated next-check note. Check intermediate rows for duplicate starts even
when the final version count is unchanged. Record earlier triggers separately
from the date computed at confirmation. On disposable copies, replay quiet
days through the deadline and verify that an earlier event wakes only the
affected issuer. Preserve the production clock and all unrelated cursors.
Missing evidence, lost continuity or failed isolation blocks completion.

### Verified prediction outcomes

The daily coordinator checks due and overdue manual predictions and
scenario checkpoints in UTC. A deadline starts research. Only a public
observation that settles the entire original claim can supply an answer.
Record the evidence and independent assessment privately. Use the
[settlement procedure](agents/parallel-work.md#prediction-settlement-procedure)
only for unambiguous outcomes established by a primary publisher. Eligible
sources include SEC filings, issuer earnings releases, quarterly reports,
fund sponsor documents and original regulator or statistics agency releases.
Use the first public disclosure that settles the claim. A later filing may
confirm an earlier announcement. Conflicts, unknown publishers, research
holds and changes requiring judgment stay under review.

The [outcome verifier](../scripts/agents/outcome_review.py) rebuilds the
allowed patch from the reviewed answer and main. The coordinator attests
to the evidence. Independent Codex code review, green checks and the
trusted merge workflow remain separate requirements. The verifier checks
the change, chronology and publisher. Issuer sites and filing identifiers
are tied to the issuer. For government sources, the reviewers must also
establish the agency’s authority over the specific fact. The generator records
the reviewed document's SHA-256 alongside the public URL. The private
archive retains the exact evidence. The independent reviewer verifies
the content. The merge job never fetches a PR-supplied URL.

A workflow-token squash can skip push-triggered jobs. Wait for a successful
analysis sync containing the merge, including the scheduled 07:45 UTC
weekday run if necessary. Verify the exact prediction and dates in the
published ticker, snapshot digest, open and overdue lists and live issue.
Recompute the expected counts with other changes included. The open count
includes checkpoints. The headline Brier sample excludes checkpoints and
unscorable claims. Report delivery only once those checks agree.

### When a pipeline fails before publication

The [failure watcher](../.github/workflows/pipeline-failure-alert.yml) posts
to the same rolling issue. A separate [pipeline repair coordinator](operations/github-actions-run-triage.md#7-scheduled-pipeline-repair)
checks the six producers and watchdog directly through Actions. This path
can run even when the research cursor has no new snapshot. The inventory
pins the run, attempt, commit and failed step. Codex can propose a tested
PR for an isolated, reproducible defect when authorized. It waits for
in-flight work and the scheduled TWRR recovery window, and routes approval
or provider problems to the operator. Recovery requires a subsequent
successful run and verification of the expected output on main.

## What can reach main

Fig. 2 separates a request for review from permission to merge. The
coordinator checks both the changed paths and their effects. The highest
path tier sets the minimum review depth. A public style change may need a
human decision even at a low tier.

```mermaid
flowchart TD
    accTitle: Pull request decisions
    accDescr: Ready changes receive review. Open findings require repair. Protected changes require human judgment. Only eligible heads enter integration testing.
    D[Verified draft] --> R[Ready for review]
    R --> V[Review current head]
    V -->|Open finding| F[Repair and recheck]
    F --> V
    V -->|Cleared| Q{Auto-merge eligible?}
    Q -->|Yes| E[Enroll reviewed commit]
    E --> T[Test with current main]
    T -->|Recheck passes| S[Trusted squash job]
    Q -->|Protected change| H[Human decision]
    Q -->|On hold| W[Wait]
```

**Fig. 2.** Pull request decisions. A new commit needs fresh evidence.
A human decision follows the repository’s approval process. It does not
enroll a protected change in the automatic merger.

The [review policy](agents/parallel-work.md#review-policy-and-reports)
requires independent review for R2 and R3 handoffs and for every automatic
merge. Eligible nonvisual financial and harness changes can merge after
regression checks. Private report styling can qualify. Public interface
changes, uncertain effects, deployment, permissions, review or merge
safeguards and protected paths require human sign-off. The [merge workflow](../.github/workflows/agent-merge.yml)
tests a preview with read-only access. Only its separate write job can
squash automatically. [Deployment](operations/pages-deploy.md) has its own
authorization and live checks.

## What the evidence establishes

- **Acceptance** means the registered branch contains the verified order
  delta and the coordinator recorded it as `DONE`. A skip closes an order
  without satisfying its dependents.
- **Delivery** means a change can be traced to Git history. An external
  squash can deliver a patch while its reservation still needs reconciliation.
  A patch match alone proves neither approval nor authorship.
- **Quality** requires inspection. The private dashboard links outcomes,
  repair history and follow-ups. [Paired experiments](agents/feedback.md#compare-pinned-workflows)
  compare workflows under controlled inputs. Their results inform future
  assignments without changing permissions.

## Where to go next

- [Operating guide](agents/parallel-work.md) for dispatch, repair, recovery, local gates and merge criteria.
- [Feedback and evaluation](agents/feedback.md) for measurement definitions, adaptive routing and experiments.
- [Command generation](agents/command-skill-sync.md) for canonical skills, roles and rules in `.agents/` and generated Claude configuration.
- [Repository rules](../AGENTS.md) and [subsystem constraints](agents/subsystem-landmines.md) for local authority and exceptions in this repository.
- [Design study](research/agent-harness-review-design.md) and [gate history](agents/agentic-quality-gates.md) for audits, assumptions and tradeoffs.
