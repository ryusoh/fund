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
