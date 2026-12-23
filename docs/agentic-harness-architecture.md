# Agentic harness architecture

The developer describes an outcome and reviews evidence. Agents manage
assignments, worktrees, checks and handoffs. The developer can open a diff
in VS Code whenever a decision needs closer inspection.

## How a change moves through the system

```mermaid
flowchart LR
    A[Requested outcome] --> B[Acceptance criteria]
    B --> C[Isolated writers]
    C --> D[Patch replay and checks]
    D --> E[Review by risk]
    E -->|Repair| C
    E -->|Accepted| F[Integration and CI]
    F --> G[Authorized release]
    G --> H[Live checks and feedback]
```

## Who owns what

**Coordination.** The coordinating agent uses `bin/agent` to register work
and reserve paths. Each concurrent writer has its own Git index. A shared
SQLite registry in Git’s common directory tracks dependencies, leases and
write scopes across linked worktrees. The chat host launches interactive
agents. A supervised offline runner can also launch isolated builders,
checks and reviewers for self-contained orders. One integrator owns
generated outputs and the combined change.

**Verification.** Each assignment connects an observable outcome to an
explicit check. A clean checkout replays the patch and repeats that check.
The report binds the diff, results, screenshots and decisions to the patch.
A reviewer can send it back for repair. Full local gates run one at a time.
CI checks the combined change, including test coverage and data contracts.

**Decision authority.** Risk determines review depth. Mechanical documentation
edits need the least attention. Financial logic, deployment and the harness
itself require independent review and explicit human approval. A passing
check never grants permission to publish. [Repository rules](../AGENTS.md)
govern commits and releases.

**Evaluation.** Repository gates check the submitted code. Offline trials
and historical replays measure how agents perform on repeated tasks.
The dashboard saves a private `delivery.json` alongside its HTML report.
`bin/agent delivery` compares handoffs with local first-parent history.
It measures wall time from first claim to latest handoff and counts distinct
commits with identical changes on the submitted paths. Skipped orders can
supply separate evidence from a surviving worker branch. For each unique
match, `reversal` identifies the first later commit that exactly undid the
patch on those paths. A matching commit can predate submission, as flagged
by `predates_handoff`. Patch equivalence alone establishes neither authorship
nor a confirmed defect. Acceptance remains separate.
Agents report observed failures, repairs and review findings so the team
can improve both the harness and its tests.

**Shared tooling.** The canonical skills, reviewer roles and rules live in
`.agents/`. A generator produces Claude configuration. Session hooks
surface active assignments when the host enables them. Sibling repositories
adapt these conventions to their own tooling and release policies.

## Where to go next

- [Agent operating guide](agents/parallel-work.md) covers session setup, assignment, evidence, repair, recovery and metrics.
- [Gate design history](agents/agentic-quality-gates.md) and [command generation](agents/command-skill-sync.md) explain verification and configuration.
- [Subsystem constraints](agents/subsystem-landmines.md) and [deployment](operations/pages-deploy.md) cover repository-specific operational details.
- [Research and design history](research/agent-harness-review-design.md) covers the audits, reliability assumptions, state transitions and design tradeoffs.
