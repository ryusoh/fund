# Agentic harness architecture

Keep the primary checkout available for human review. Give each concurrent
writer a linked worktree and one explicit write scope. Readers can inspect a
pinned commit or patch in parallel. One integrator owns the combined diff,
shared status document, generated outputs and full verification.

## Parallel execution audit

At revision `5a2de485c`, the focused harness suite passed 42 tests. Disposable
fixtures reproduced the following gaps. The failures describe the old
implementation and did not damage user data.

| Failure observed or identified in review                                                                                                                              | Required safeguard                                                                                           |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Two explicit Git adds in the same checkout shared one index. Shipping could collect pending work from another session.                                                | Separate worktrees, branch checks and explicit review before integration.                                    |
| A newer cache in `.agents/state` became the active task. Reconciliation replaced the fixture with an empty ledger.                                                    | Explicit task IDs in a versioned database under Git's common directory. Leave legacy JSON untouched.         |
| Two reads selected gate 1. Two successful writes from the same snapshot lost one update.                                                                              | Reserve work, paths and ports in a transaction. Reject stale attempts.                                       |
| Invalid SHAs passed verification. A failed gate appeared complete to two commands.                                                                                    | Use one completion rule, recorded checks and a reachable integration commit matching the submitted change.   |
| The parser accepted zero gates for 11 numbered orders in [the analysis pane plan](research/analysis-pane-visual-design.md). Multiple paths and checks were truncated. | Validate the entire plan before registration. Preserve each specification and its verification instructions. |
| Every worker could touch the same status document and regenerate Claude files.                                                                                        | Use a single integration owner and a read-only freshness check.                                              |
| The full fixer restored the transaction CSV from the index. Different clean revisions produced the same retry fingerprint.                                            | Remove the restore, include HEAD and serialize full local gates.                                             |
| Worktrees lacked a consistent dependency setup and reused fixed server ports.                                                                                         | Check tools, keep installations isolated and assign a port per active writer.                                |

Ten orders in the analysis pane example list the same JS file first. Split
work by independent files and contracts. Give overlapping changes one owner
or an explicit dependency. Running more writers on one file adds merge work.

## Operating model

`AGENTS.md` defines authorization. A task, lease, passing test or clean
worktree grants no permission to commit, push, merge or discard changes.
Substantive changes go through a branch and PR. The interactive developer
can inspect uncommitted work in VS Code.

### Start an isolated writer

Use `bin/agent` from any checkout of the same local clone. Each example uses
a fresh task ID. For a standalone change, list all writable paths including tests.

```sh
bin/agent status
bin/agent start calendar-label --owner worker-a --node \
    --files js/pages/calendar tests/js/pages/calendar \
    --verify 'make test-js FILE=tests/js/pages/calendar'
```

The command returns the new branch, pinned base SHA, sibling worktree path,
owner, port, lease token, expiry and setup notes as JSON. Open the returned
path in VS Code. Only committed contents of the local base are available.
Default base is `main`. Use `--base <local-branch>` at registration to change it.
Use an updated base for dependent work. A reader can inspect a pinned diff
without a write reservation.

- With matching requirements the worker links the primary Python venv. Treat
  shared dependencies as read-only. Use a private venv for dependency changes.
  `make install-dev` refuses to install into a shared venv from a linked checkout.
- `--node` runs `npm ci` in the new worktree for local binaries and Husky.
  Otherwise follow the returned setup notes before JS checks or commits.
- Use `make serve PORT=<port>` or `make screenshot URL=/terminal/ ARGS="--port <port>"`
  separately. Ports are assigned uniquely among active workers. An external
  process can still bind one before the server starts.
- Keep local identities, caches and private data in their original checkout.
  Never copy the entire `.agents/state` directory.

### Register a plan once

Use positive, unique order numbers. Omit Depends for independent orders.
List exact repository-relative files or directories, including test paths.
No globs. Include explicit prerequisites even for disjoint files when an
interface or generated artifact must land first.

```markdown
### Work Order 1: Document the launcher [docs]

- **Files:** `docs/agentic-harness-architecture.md`
- **Find:** `### Start an isolated writer`
- **Change:** Include a standalone example.
- **Verify:** `make docs-check`

### Work Order 2: Link the launcher [docs]

- **Depends:** 1
- **Files:** `docs/README.md`
- **Find:** `Agentic harness architecture`
- **Change:** Add a link to the example.
- **Verify:** `make docs-check`
```

```sh
bin/agent init guide path/to/plan.md
bin/agent status guide
bin/agent current guide
bin/agent start guide 1 --owner worker-b
bin/agent render-worker-prompt guide 1
```

Inspect the parsed count, paths and checks against the plan before dispatch.
The parser accepts numbered Work Order, Item and WO headings. Convert legacy
freeform plans to this template if validation fails. It stores the original
order body and verification text. Commands in Markdown are instructions for
review. The launcher never executes them automatically. Provide the preamble
separately if the source doc has uncommitted changes.

### Ownership, progress and recovery

A versioned SQLite database in `$(git rev-parse --git-common-dir)/fund-agents/`
coordinates linked worktrees on one machine. Separate clones require a shared
human coordinator. Old JSON ledgers remain untouched. Re-register a reviewed
plan under a new ID to migrate. The old implicit task and `--state-file` CLI
are retired. Use `bin/agent status [task]` to see owners, paths, age, checks,
branches, blockers and results.

- `current` is advisory. Only `start` claims an order. A transaction checks
  dependencies and overlapping paths, then records a new attempt. The registry
  coordinates cooperating agents. It cannot stop arbitrary edits by other tools.
- In the assigned checkout run `bin/agent renew guide 1` before the one-hour
  lease expires. Outside that checkout supply `--token <attempt-token>`
  for worker commands. Keep the token local.
- Use `release` to return an order to PENDING or `fail` for FAILED. Supply
  `--reason` to either. An expired lease keeps its reservation until an
  operator checks the old worktree and runs `bin/agent recover guide 1`.
  Retry with `start`. Preserve earlier worktrees for inspection. A new attempt
  gets its own directory and token. A setup failure is reported as FAILED.
- Use `bin/agent skip guide 1 --reason 'deferred'` only for an unclaimed
  order. A skip counts as resolved for dependencies. Check dependent orders
  for missing prerequisites before skipping.

### Handoff, review and integration

1. Run all scoped checks in the assigned worktree. Use the final check for
   `bin/agent handoff guide 1 --check make docs-check`. Put the check last.
   The launcher runs the supplied argument vector directly, records the command
   and exit status, and rejects empty, out-of-scope or changing patches.
   It uses a private Git index to include untracked files, leaving the worker
   index intact. The printed patch path is local to the clone. Reviewers must
   still check that the chosen test exercises the requirement.
2. REVIEW holds the write reservation. Inspect the patch. If changes are
   needed use `bin/agent reject guide 1 --reason 'explain the gap'` before
   starting a fresh attempt. No commit is needed for human review.
3. For authorized integration, create a clean linked integration branch
   (for example `git worktree add -b review/guide ../fund-review-guide main`).
   From that checkout run `bin/agent integrate guide 1`. It checks the local
   base and unchanged worker patch, then stages it without committing.
   Integrate each independent patch into a clean index. The integrator owns
   the shared status document and generated outputs. Run `make precommit-fix`
   solo, inspect all changes and follow the normal review and PR rules.
4. After acceptance and local base update, use
   `bin/agent record-commit guide 1 <accepted-sha>`. Use the final squash SHA
   if applicable. The commit must descend from the pinned base, be reachable
   from the registered branch and contain the exact submitted delta within
   the assigned paths. Rework a changed patch through a fresh review.
   `reconcile` and `verify-all` both recheck evidence and return nonzero
   until every order is DONE or SKIPPED.
5. From another checkout use `bin/agent cleanup guide 1` only after acceptance.
   Dirty or divergent worktrees are preserved. Local branches remain for
   separate review. Keep an uncommitted worker checkout until the developer
   has decided how to retain its edits.

### Verification boundaries

Full `make test`, `make verify`, `make precommit` and `make precommit-fix` runs
share a local advisory lock across worktrees. Scoped checks remain independent.
The lock does not cover unrelated shell commands or separate clones. The fixer
can rewrite files in its own checkout. Run it in an isolated integration tree
when other changes are pending. The retry fingerprint includes HEAD. Claude
freshness checks render into temporary directories. See the
[command sync guide](agents/command-skill-sync.md).

Unattended automation is limited to GitHub Actions workflows (data pipelines,
dependency bumps). They commit as `github-actions[bot]` and deploy through the
explicit Pages dispatch described in `docs/operations/pages-deploy.md`.

---

## Historical context — the Jules routine fleet (retired)

From 2026-07 until the cutoff on 2026-11-11, six unattended Jules personas
(Typist, Testpilot, Architect, Sentinel, Janitor, Bolt) each owned a disjoint
lane — types, tests, complexity, security, dead code, features — and opened
small PRs that a human approved or closed. That model produced several of the
gates below (empty-PR rejection, bot-commit hygiene, the complexity ratchet).
The personas, lane table, and routine prompts were removed from the active tree
and remain in Git history at `034e6c55`; durable repository knowledge was moved
to `docs/operations/security-and-cleanup-pitfalls.md` and `AGENTS.md`. See
`docs/research/jules-retirement-plan.md` for the retirement decision and scope.

---

## Quality gates

Scoped checks give workers feedback while the integration owner verifies the combined result.

```mermaid
graph TD
    subgraph Static_And_Hygiene["1. Static & Behavioral Hygiene Gates"]
        ThinkingCheck["Stream-of-Consciousness Scan<br/>(scripts/check_thinking_comments.py)"]
        BotHygiene["Bot Commit Hygiene Gate<br/>(scripts/agents/check_bot_pr_hygiene.py)"]
        CommitMsg["Commit Message Checker<br/>(scripts/agents/check_commit_message.py)"]
        GateGuard["Gate Guard Idempotency<br/>(scripts/agents/gate_guard.py)"]
        PriorPRs["Prior PR Deduplicator<br/>(scripts/agents/prior_prs.py)"]
    end

    subgraph Structural_And_Coverage["2. Structural, Coverage & Complexity Gates"]
        DiffCov["Diff-Coverage Gate (>= 90%)<br/>(.github/workflows/diff-coverage.yml)"]
        DepCruiser["Dependency-Cruiser Isolation<br/>(.dependency-cruiser.cjs)"]
        ComplexityRatchet["Complexity Ratchet<br/>(Xenon + ESLint Bulk Suppressions)"]
        MutationTesting["Mutation Testing Ratchet<br/>(StrykerJS + Mutmut)"]
        SchemaGate["Data Contracts<br/>(schemas/*.schema.json -> .d.ts)"]
        SecurityAST["AST Security & CVE Gates<br/>(ESLint + Ruff S + Bandit + pip/npm-audit)"]
        DocTruth["Doc-Truth & Context Budget<br/>(AGENTS.md <= 10KB, always-on <= 16KB)"]
    end

    subgraph CI_Composite["3. Composite CI Gates"]
        VerifyTarget["make verify<br/>(lint + type + sec + test)"]
        PrecommitFixTarget["make precommit-fix<br/>(web-ci CI Parity Gate: --max-warnings=0)"]
    end

    Static_And_Hygiene --> Structural_And_Coverage --> CI_Composite
```

### Detailed Gate Specifications

#### 1. Stream-of-Consciousness / Cognitive Leakage Guard (`make thinking-check`)

- **Script**: `scripts/check_thinking_comments.py`.
- **Purpose**: Scans all tracked py/js/ts/css files for model thinking-out-loud remnants (`Wait,`, `Ah,`, `Let me check`, `Oops,`, abandoned `pass`-only test bodies).
- **Invariant**: Code comments must state facts about behavior; reasoning trails belong in PR descriptions or scratch files.

#### 2. Bot PR Hygiene Gate (`make bot-pr-check`)

- **Script**: `scripts/agents/check_bot_pr_hygiene.py`.
- **Purpose**: Inspects all bot-authored commits in `origin/main..HEAD`.
- **Invariants**:
    - Rejects empty commits (zero changed files).
    - Rejects placeholder files (e.g. `dummy_file.txt` added and deleted).
    - Rejects line deletions in test files (bot lanes are strictly append-only in `tests/`).
    - Rejects stray bot artifacts (`pr_body.txt`, `pr_description.txt`, scratch files).
    - Enforces complexity ratchet integrity on `eslint-suppressions.json` (rejects new suppressions / count increases; lane-restricted to Architect `refactor` commits).

#### 3. Gate Guard Idempotency & Completion Markers (`scripts/agents/gate_guard.py`, `scripts/agents/runmark.py`)

- **Gate Guard (`gate_guard.py`)**: Prevents unattended or interactive sessions from wasting runs against an untouched worktree (`snapshot` / `check`), and exposes `record` to log compact gate outcomes to gitignored `.agents/state/gate_telemetry.jsonl` for `/retro` friction analysis.
- **Completion Markers (`runmark.py`)**: Reusable helper that atomically writes `.runmark.json` (`tmp` + `os.replace`) with `config_hash` / `inputs_hash` identity checks (`is_complete`) and human-readable invalidation reasons (`why_not`).

#### 4. Complexity Ratchet (Xenon + ESLint Bulk Suppressions)

- **Python**: `xenon --max-average C --max-modules F --max-absolute F scripts tests`.
- **JavaScript**: ESLint `complexity: ['error', { max: 20 }]` baselined via `eslint-suppressions.json`.
- **Ratcheting Mechanism**: Legacy code is baselined; newly added code cannot introduce high-complexity blocks. As functions are refactored, `npx eslint --prune-suppressions` permanently ratchets down the ceiling.

#### 5. Mutation Testing Ratchet (`make mutate-js`, `make mutate-py`)

- **Tools**: StrykerJS (`stryker.config.mjs`) and Mutmut.
- **Principle**: Coverage only proves code _ran_; mutation testing proves tests _assert_. Mutants injected into code must be killed by failing tests.

#### 6. Dependency Architecture & Boundary Gate (`make depcheck`)

- **Tool**: Dependency-Cruiser (`.dependency-cruiser.cjs`).
- **Invariants**: Prohibits circular dependencies and strictly forbids cross-page imports (e.g. terminal code importing from calendar or position pages).

#### 7. Shared Data Contracts (`make schema-check`, `make schema-types`)

- **Scripts**: `scripts/agents/validate_data_schemas.py` and `scripts/agents/generate_schema_types.py`.
- **Contract**: 22 JSON Schema Draft 2020-12 definitions under `schemas/` validate 45 generated/committed `data/` JSON files (`data/analysis/*.json`, `data/analysis/*.history.json`, `data/fund_data.json`, `data/holdings_details.json`, `data/fx_data.json`, `data/output/*.json`, `data/output/series/*.json`, `data/output/figures/*.json`).
- **JS Integration**: `generate_schema_types.py` deterministically emits `js/types/data-contracts.d.ts` (auto-loaded by `jsconfig.json`) for JSDoc `@type` checking in `js/pages/analysis/` and `js/services/dataService.js`. Freshness is gated in `make precommit` and `.github/workflows/analysis-sync.yml`.

#### 8. Native AST Security Ratchets & Dependency CVE Audits

- **ESLint (`eslint.config.cjs`)**: Enforces `no-eval`, `no-implied-eval`, `no-new-func` in app/worker code; bans `innerHTML` / `outerHTML` / `insertAdjacentHTML` and `Math.random()` in `js/**/*.js` (outside 4 decorative ambient/glass modules); bans `origin.endsWith(...)` in `worker/**/*.js` to enforce `URL` + exact `hostname` CORS matching.
- **Ruff `S` & Bandit**: `pyproject.toml` enables Ruff `S102`, `S110`, `S301`, `S307`, `S501`, `S602`, `S605`, `S608` (excluding vendored `scripts/filings/**`, `scripts/vendor/**`, and test harnesses), and `.pre-commit-config.yaml` runs `bandit -q -r scripts -lll` on `scripts/*.py` changes.
- **CVE Audits**: `.github/workflows/npm-audit.yml` runs `npm audit --omit=dev --audit-level=high` and `pip-audit -r requirements.txt -r requirements-dev.txt` on push, PR, and daily schedule (kept out of `make precommit-fix` so upstream advisory outages do not flake routine PRs).

#### 9. Doc-Truth, Context-Budget, and Toolchain Parity Gates

- **Context Budget & Command Truth (`tests/python/test_doc_tool_references.py`)**: Enforces `AGENTS.md <= 10,000` bytes (preventing harness auto-load truncation; verbose landmines live in `docs/agents/subsystem-landmines.md`) and verifies every backticked `` `make <target>` `` in agent docs and skills exists in `Makefile`.
- **Static Harness Validation (`scripts/agents/validate_harness.py`, run in `make sync-check`)**: Enforces the combined always-on byte cap (`AGENTS.md` + `.agents/rules/*.md <= 16,384` bytes), canonical skill frontmatter and `{{args}}` invariants, `scripts/`/`.agents/` references inside always-on markdown and skills, and `.agents/hooks.json` command-hook schema.
- **Toolchain Parity (`tests/python/test_ci_parity.py`)**: Verifies `.python-version` (`3.12`) and `.nvmrc` (`24`) match `.github/workflows/ci.yml`.

---

## Skills, reviewers and generated commands

The repository organizes reusable workflows into **Agent Skills** (`.agents/skills/`) and read-only **Subagent Definitions** (`.agents/agents/`):

```mermaid
graph TD
    SkillSource[".agents/skills/<name>/SKILL.md<br/>(Canonical Skills)"]
    AgentSource[".agents/agents/<role>.md<br/>(Canonical Read-Only Subagents)"]

    subgraph Compilation_Pipeline["Autonomous Compilation Pipeline"]
        SyncScript["scripts/sync_commands.py<br/>(Compilation Engine)"]
        ValidateHarness["scripts/agents/validate_harness.py<br/>(Budget, Refs & Hooks Schema)"]
        TestSkills["tests/python/test_skills.py<br/>(Skill & Subagent Validator)"]
    end

    subgraph Targets["Generated Targets & Discovery"]
        ClaudeCommands[".claude/commands/<name>.md<br/>(Claude Slash Commands)"]
        ClaudeAgents[".claude/agents/<role>.md<br/>(Claude Subagents)"]
        ClaudeConfig[".claude/rules/ & .claude/settings.json<br/>(Mirrored Rules & Settings)"]
        ClaudeSymlink[".claude/skills<br/>(Symlinked to ../.agents/skills)"]
    end

    subgraph CI_Gate["CI Freshness Verification"]
        SyncCheck["make sync-check<br/>(Fails if .claude/ is stale or validate_harness fails)"]
    end

    SkillSource --> SyncScript --> ClaudeCommands
    AgentSource --> SyncScript --> ClaudeAgents
    SyncScript --> ClaudeConfig
    SkillSource --> ClaudeSymlink
    SkillSource --> TestSkills
    AgentSource --> TestSkills
    ClaudeCommands --> SyncCheck
    ClaudeAgents --> SyncCheck
    ClaudeConfig --> SyncCheck
    ValidateHarness --> SyncCheck
```

### Canonical Read-Only Subagents (`.agents/agents/`)

Three strictly read-only roles (`disallowedTools: Edit, Write`) provide isolated context for recurring audit tasks without reproducing the retired unattended PR fleet:

| Role                    | Purpose                                                                                           |
| :---------------------- | :------------------------------------------------------------------------------------------------ |
| **`blind-verifier`**    | Independent verification of thesis claims, scenario checkpoints, and SEC filing citations.        |
| **`security-auditor`**  | Diff review against `docs/operations/security-and-cleanup-pitfalls.md` and repo-wide grep checks. |
| **`contract-reviewer`** | Cross-layer Python/JS GH-7 math parity, directional triggers, and `schemas/*.schema.json` checks. |

### Canonical Skills Registry

| Skill Name                   | Invocation                | Role & Operational Workflow                                                                                                                                                                          |
| :--------------------------- | :------------------------ | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **`action-items`**           | `/action-items`           | Compiles a research/findings document into mechanical, anchor-verified work orders for downstream execution.                                                                                         |
| **`implement-action-items`** | `/implement-action-items` | Executes sequential orders or coordinates isolated workers with scoped verification.                                                                                                                 |
| **`tdd`**                    | `/tdd`                    | Test-Driven Development red-green-refactor loop; generates failing tests first, implements minimal code, verifies, and refactors.                                                                    |
| **`ship`**                   | `/ship`                   | Final verification gate; runs full CI suite, squash-merges branch, deletes worktrees, and pushes to remote with user authorization.                                                                  |
| **`research`**               | `/research`               | Primary source research investigation against authoritative literature and specifications; emits cited findings doc.                                                                                 |
| **`retro`**                  | `/retro`                  | Retrospective compounding loop; separates `INV` vs `DOM` friction, applies `helped`/`hurt`/`no observed effect`/`confounded` attribution, and turns non-confounded lessons into durable rules/gates. |
| **`diagnosing-bugs`**        | `/diagnosing-bugs`        | Structured diagnosis loop for hard bugs and performance regressions; generates minimal reproductions before patching.                                                                                |
| **`sibling-repo-sync`**      | `/sibling-repo-sync`      | Propagates harness, tooling, and gate improvements across the four sibling repositories with perspective-flipped adaptations.                                                                        |
| **`sync-commands`**          | `/sync-commands`          | Compiles `.agents/skills/` into `.claude/commands/` and validates symlink integrity.                                                                                                                 |

---
