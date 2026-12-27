# Research: AI-Native Repository Structure

> **How to use this study.** Sections 2, 7B, 11, 15 and 17 describe the
> principles used in retrospectives. Sections 18 and 19 preserve earlier
> work orders and the December 15 audit. Their instructions, counts and
> thresholds describe that snapshot. Follow [AGENTS.md](../../AGENTS.md)
> for current permissions and the [operating guide](../agents/parallel-work.md)
> for commands.

## What changed after the audit

| Earlier topic             | Verified at `1dcebcb9e`                                                                                                                                                                                                                                                                                                                                |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Context budget (§§15, 19) | [The documentation test](../../tests/python/test_doc_tool_references.py) caps `AGENTS.md` at 10,000 bytes. [Harness validation](../../scripts/agents/validate_harness.py) caps it together with the rules at 16,384 bytes. The earlier 20 KB planning threshold is obsolete.                                                                           |
| Evals (§10)               | [Offline trials](../agents/parallel-work.md#measuring-changes) and [historical replay](../agents/parallel-work.md#comparing-host-managed-agents-on-historical-tasks) supplement deterministic tests. The [first real-agent pilot](agent-harness-review-design.md#historical-pilot-at-56f72a69d) measured three tasks. Live model trials remain opt-in. |
| Isolation (§8)            | Git worktrees separate writes. [Supervised offline execution](../agents/parallel-work.md#supervised-offline-execution) runs selected jobs in bounded Docker containers. Ordinary host sessions retain their host permissions.                                                                                                                          |
| Coordination (§16)        | [Assignment and recovery](../agents/parallel-work.md#ownership-progress-and-recovery) use a transactional registry shared by linked worktrees. The [review roles](../agents/parallel-work.md#canonical-read-only-subagents-agentsagents) now include behavioral review.                                                                                |
| Feedback (§§14, 17)       | Full gates record local results automatically. The dashboard summarizes registered work, including repeated repairs. Human review time, later defects and cost still need observations.                                                                                                                                                                |

This document explores how frontier AI research labs structure their codebases and proposes a set of design principles and structural recommendations to transform a codebase into an **AI-Native Repository**—optimized for maximum efficiency, accuracy, and autonomy when edited by AI agents.

---

## 1. How Frontier Labs Structure Repositories

Frontier AI labs operate at the intersection of extreme-scale infrastructure, rapid scientific research, and production software engineering. Their repository architectures generally center around a few key paradigms:

### A. The Managed Monorepo (Bazel/Pants/Nx)

- **Scale**: Labs typically keep research, data pipelines, model training, evaluation harnesses, and web applications in a single monorepo.
- **Hermetic Builds**: They use build systems like **Bazel** (popular at Google/GDM) or **Pants** (popular in Python-heavy environments) to ensure builds are completely reproducible, hermetic, and cached.
- **Impact**: If a researcher changes a model architecture, the system knows exactly which downstream evaluation tasks and production endpoints are affected and triggers only those tests.

### B. First-Class Evaluation Directories (`/evals`)

- **Evals as a Contract**: Evals are not just unit tests; they measure model capability, behavioral drift, and safety regressions.
- **Structure**: Every core model or agent system has a sibling `/evals` or `/benchmarks` directory containing datasets, expected outputs, and scoring scripts. Model promotion in CI/CD is dependent on passing these evals.

### C. Rigid Separation of Training vs. Serving vs. Tooling

- **Training (`/train` or `/research`)**: Highly dynamic, historically messy, and notebook-heavy. However, modern labs enforce configuration frameworks (like **Hydra**, **Gin**, or typed configs) to separate code logic from hyperparameters.
- **Serving (`/serving` or `/inference`)**: Low-latency C++, Rust, or optimized Python (TGI, vLLM, TensorRT-LLM) with strict typing, rigorous memory profiling, and load testing.
- **Tooling/UI (`/playground` or `/apps`)**: Web interfaces, data labeling tools, and agent playgrounds. These are usually TypeScript/React apps communicating with the backend via strongly typed RPCs (like gRPC, Protocol Buffers, or OpenAPI schemas).

---

## 2. Core Constraints of AI Agents

To design an **AI-Native Repository**, we must design for the cognitive and technical constraints of LLM-based agents:

| Constraint                       | Description                                                                                                                                                                                              | AI-Native Mitigation                                                                        |
| :------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------ |
| **Context Economy**              | Modern context windows are large (200k–1M tokens), but context is priced per token and attention dilutes as it fills. The binding constraint is not "can the file fit" but "what else gets crowded out." | Single-responsibility files; load interfaces instead of implementations; stable summaries.  |
| **High Search & Discovery Cost** | Searching files, running ripgrep, and browsing directories takes time, tool calls, and tokens. Generic names (`utils.js`, `helpers.py`, `index.js` everywhere) make search results noisy.                | Self-documenting paths, distinctive file/function names, root-level maps.                   |
| **Imprecise Edits**              | Agents edit via exact-string or patch tools. Near-duplicate code blocks and repeated boilerplate cause edits to match the wrong site or fail outright.                                                   | Deduplicate aggressively; keep unique anchors (distinct names, comments) near edit targets. |
| **Indeterminacy of Environment** | Agents struggle when setup, building, linting, or testing commands are obscure or change frequently.                                                                                                     | Standardized task runner interfaces (e.g., `Makefile`).                                     |
| **Slow Feedback Loops**          | Agents work in tight edit→verify cycles, often dozens per task. A 10-minute test suite or a lint that can only run repo-wide multiplies every mistake's cost.                                            | Fast, _scoped_ verification: per-file lint, per-suite tests, incremental type-checking.     |
| **Loss of State Across Turns**   | Standard git commits don't explain _why_ an agent did something, and context is lost between chat sessions.                                                                                              | Auto-loaded context files (`AGENTS.md`/`CLAUDE.md`), memory dirs, task sheets (`task.md`).  |

---

## 3. Principles of an AI-Native Repository

An AI-Native Repository is optimized for a machine-in-the-loop workflow. It should follow five main principles:

1. **Self-Documenting & Navigable**: An agent should be able to read one or two root files and instantly understand where everything is and how the system fits together. Critically, this knowledge belongs in the file the harness **auto-loads** — `AGENTS.md` (the cross-tool standard adopted by Codex, Cursor, Zed, and others) or `CLAUDE.md` (Claude Code). A standalone `REPO_MAP.md` is only useful if the auto-loaded file points to it; otherwise the agent never knows it exists.
2. **Deterministic Interface (Unified Task Runner)**: The agent should not need to inspect `package.json` to find frontend commands and `pyproject.toml`/`Makefile` to find backend commands. There should be a single, unified command interface (e.g., `Makefile`).
3. **Low Context Footprint & Strict Boundaries**: Code should be highly modular. Interfaces between modules should be typed so that an agent editing module `A` does not need to read the implementation of module `B`—only its types/interfaces.
4. **Fast, Scoped Verification**: This is the highest-leverage property of all. Agents iterate edit→verify far more often than humans, and they verify _honestly_ only when verification is cheap: a single test file runnable in seconds (`make test FILE=...`), per-file lint, incremental type-checking, and machine-readable errors with paths and line numbers. A repo where the only check is "run everything for 10 minutes" trains agents (and humans) to skip checking.
5. **Explicit Agent State & Memory (State-Oriented Architecture, SDN Control Plane & Dynamic Routing)**: The repo should reserve directories for agents to store their execution states, tasks, and schemas (`.agents/state/`). Multi-step agent workflows should never rely on conversation token memory across transaction boundaries ($P = p^N$ degradation); progress should be persisted to disk-backed state ledgers (Arista EOS SysDB & Google Orion model), and large workflows should be partitioned into isolated, stateless gated subagent micro-contexts ($O(1)$ context) with dynamically routed toolsets (Google Jupiter OCS model) to eliminate autoregressive attention dilution.

---

## 4. Proposed Repository Structure for a Hybrid Project

Based on these principles, here is how a hybrid Python/JavaScript repository can be restructured to optimize it for AI agents:

```text
/fund (Repository Root)
├── .github/                  # CI/CD pipelines (agent run verifications)
├── .claude/ .gemini/ .cursor/  # Per-harness app dirs (skills, subagents, memory, rules)
├── AGENTS.md                 # Cross-tool agent context file (auto-loaded; the canonical entry)
├── CLAUDE.md                 # Claude Code context (or a one-line pointer to AGENTS.md)
├── REPO_MAP.md               # Detailed map, linked FROM AGENTS.md (not auto-loaded itself)
├── Makefile                  # The single source of truth for ALL commands
│
├── docs/                     # Architectural documents and design decisions
│   ├── architecture.md       # High-level system design
│   └── ai-native-repo-structure.md  # This document
│
├── frontend/                 # Unified JS/TS client
│   ├── package.json          # Dependencies for JS
│   ├── src/                  # Standardized source directory
│   │   ├── components/       # Highly modular, pure UI components
│   │   ├── hooks/            # State and side effects
│   │   └── index.tsx         # Entry point
│   ├── tsconfig.json         # Strict TypeScript settings
│   └── tests/                # Frontend unit and component tests
│
├── backend/                  # Unified Python engine
│   ├── pyproject.toml        # Unified Python dependencies and tool configs
│   ├── src/                  # Standardized Python source directory
│   │   ├── analysis/         # Analysis scripts
│   │   ├── position/         # Position engine
│   │   └── terminal/         # CLI / terminal interface
│   └── tests/                # Python pytest suite
│
├── schemas/                  # Shared contracts (OpenAPI, JSON schema, or Protobuf)
│   └── api.yaml              # The exact contract between backend and frontend
│
└── scripts/                  # Internal automation scripts
    └── bootstrap.sh          # One-click environment setup script
```

### Key Reorganization Concepts

#### 1. Move JavaScript/CSS into a unified `frontend/` directory

Grouping these into `/frontend` prevents the agent from getting confused by root-level config files. It separates the JS environment context entirely from the Python environment context.

#### 2. Move Python modules into a unified `backend/` directory

Nesting these under `/backend` (or `/core`) creates a clear logical separation. The agent immediately knows that anything under `backend/` is Python code governed by `pyproject.toml`.

#### 3. Introduce `AGENTS.md` at the Root (with `REPO_MAP.md` as its appendix)

`AGENTS.md` is the cheat sheet harnesses inject automatically at session start: directories, core technologies, key commands, and the locations of business logic. Keep it short (it is paid for in every conversation) and link out to `REPO_MAP.md`/`docs/` for depth. Note that `.cursorrules` is deprecated in favor of `.cursor/rules/`; prefer `AGENTS.md` as the shared layer with thin per-tool files pointing at it.

#### 4. The Unified `Makefile` Contract

The `Makefile` should map all agent operations. This allows the agent to run commands blindly but successfully. Examples of targets:

- `make bootstrap`
- `make lint`
- `make test`
- `make dev`

#### 5. Strict Interface Typing (`/schemas`)

Pydantic exported JSON schemas, OpenAPI specifications, or Protocol Buffers create a compile-time boundary. If the agent modifies the backend API, the frontend compile fails immediately, giving the agent a direct feedback loop to fix its own code.

---

## 5. URL and Routing Preservation (Decoupling Code vs. Delivery)

A common concern when moving static website entries (like `/terminal`, `/position`) into a subfolder like `/frontend` is that public URL endpoints will break or change to `/frontend/terminal` or `/frontend/position`.

This concern is resolved by **decoupling the physical repository layout from the public routing structure**. Repository structure is optimized for **AI developer ergonomics**, while deployment routing is optimized for **user navigation**.

There are two primary ways to manage this separation depending on the deployment strategy:

### A. Deploying Static Roots (Cloudflare Pages, Vercel, Netlify)

If the project is hosted on a static provider (e.g., Cloudflare Pages via `wrangler` or Vercel), the build configuration allows specifying a **Root Directory** or **Publish Directory**:

- **Root Directory (Source)**: Set to `frontend/`. The hosting provider treats this folder as the git root for builds.
- **Publish Directory (Output)**: Set to `frontend/` (or the build output like `frontend/dist`).
- **Result**: When deployed, `frontend/terminal/index.html` becomes the server root's `/terminal/index.html`. Users still visit `fund.lyeutsaon.com/terminal`, keeping URLs completely unchanged.

### B. Bundler-Based Rewrite Rules (Vite, Webpack, Next.js)

If using a modern frontend bundler inside `frontend/`, entry-point aliases or output path overrides can map folder paths to clean outputs:

- For MPA (Multi-Page Apps), configure Vite/Webpack to fetch inputs from `frontend/src/pages/` and output them as flat files:

    ```js
    // vite.config.js example
    export default {
        build: {
            rollupOptions: {
                input: {
                    main: 'index.html',
                    terminal: 'src/pages/terminal/index.html',
                    position: 'src/pages/position/index.html',
                },
            },
        },
    };
    ```

- The built artifact directory (e.g., `dist/`) is served at the domain root, so files are mapped back to their canonical URLs `/terminal` and `/position`.

### C. Server-Level Aliasing (Nginx, Apache, or dev_server.py)

If using a custom dev server (such as Python's `SimpleHTTPRequestHandler`), we can run the server with the root pointed to the `frontend/` directory instead of the project root:

```bash
# Old dev command:
python3 scripts/dev/dev_server.py 8000  # served root (included terminal/ at root)

# New dev command:
cd frontend && python3 ../scripts/dev/dev_server.py 8000  # serves frontend/ at root
```

This preserves `localhost:8000/terminal/` locally just as it is in production.

---

## 6. Restructuring Strategies & Migration Plan (Managing Risk)

Physical reorganizations of a live codebase run the risk of breaking paths, imports, and CI/CD pipelines. To manage this risk in a hybrid repository, two strategies are recommended:

### Strategy 1: The "Virtual" AI-Native Repo (Zero-Risk, High-Reward)

For codebases where physical file movement is too risky, we can construct a virtual layer that gives AI agents the same context and validation capabilities without altering any directory paths:

1. **Create `REPO_MAP.md` at the Root**: Map current paths to functional areas (e.g. `scripts/analysis/` -> backend engine, `js/pages/` -> page logic).
2. **Unified `Makefile`**: Bind all testing, formatting, and linting commands under a root `Makefile` so the agent has a single command interface.
3. **Agent Rules (`AGENTS.md` + `.agents/skills/`)**: Provide prompt-level rules to guide the agent through the codebase structure.

- **Impact**: Zero downtime, zero code changes, 90% of the developer experience benefits for AI agents.

### Strategy 2: Incremental, Test-Driven Restructuring (Controlled Physical Migration)

If a physical layout change is desired, it should be executed in discrete, tested stages instead of a single massive change:

```mermaid
graph TD
    A[Current Layout] --> B[Stage 1: Normalize JS Imports with Aliases]
    B --> C[Stage 2: Move Frontend & Update CI/CD]
    C --> D[Stage 3: Move Backend & Resolve Script Paths]
    D --> E[Clean AI-Native Layout]
```

- **Stage 1: Import Path Normalization (JS & Python)**
    - Replace relative JS imports (e.g., `../../utils.js`) with path aliases (e.g., `@utils/utils.js`) which are already configured in Jest. Once aliases are used, physical movement will not break imports.
- **Stage 2: Frontend Migration**
    - Create `/frontend` and move `js/`, `css/`, `package.json`, and page entrypoints.
    - Update the GitHub Pages workflow publish path from `.` to `frontend`.
    - Update `scripts/dev/dev_server.py` to serve the `frontend/` directory.
    - Run JS Jest tests and verify local UI.
- **Stage 3: Backend Migration**
    - Create `/backend` and move `scripts/analysis/`, `pyproject.toml`, and python tests.
    - Ensure python scripts resolve data paths (like `data/analysis/`) relative to their execution location or via an environment variable rather than hardcoded root paths.
    - Run python `pytest` and linters to verify.

---

## 7. Agentic Harness Engineering (Persona, Knowledge, Skills, Workflows)

An AI-native repository is not just a collection of directories; it is a **collaborative workspace** where the AI agent is a first-class developer. **Agentic Harness Engineering** is the practice of equipping the repository with the specific persona, knowledge, skills, and workflows the agent needs to operate with high autonomy and minimal errors.

```mermaid
graph LR
    H[Agentic Harness] --> P[Persona]
    H --> K[Knowledge]
    H --> S[Skills]
    H --> W[Workflows]

    P --> P1["agent.md / prompt rules"]
    K --> K1["docs/ / schemas/"]
    S --> S1["scripts/ / CLI tools"]
    W --> W1["task.md / CI checks"]
```

### A. Persona (Who the Agent Is)

To ensure the agent writes code aligned with your specific design standards, we define a repo-specific persona (in `AGENTS.md`/`CLAUDE.md`, which harnesses auto-load):

- **Context**: Explain the system's purpose (e.g., _"You are the Senior Quantitative Software Engineer managing the Fund Portfolio system"_).
- **Architecture Philosophy**: Specify strict guidelines (e.g., _"Minimize dependencies. Prefer pure mathematical functions. Always implement strict types in Python via Mypy/Ruff"_).
- **Rule Sets**: Set behavioral constraints (e.g., _"Never run git operations without user confirmation. List files to be committed before staging."_).

### B. Knowledge (What the Agent Knows)

Standard model weights do not know your private business rules or custom algorithms. We explicitly write down this knowledge inside the repository so the agent can reference it:

- **Mathematical Reference Sheets**: If the repo uses Fermat-Pascal-Kelly, we store the formula derivations, hyperparameter limits, and scaling criteria under `docs/fermat-pascal-kelly-system.md`.
- **API contracts**: We maintain `/schemas` (like OpenAPI or JSON Schema) so the agent knows the exact payload formats without looking at the backend code.
- **Architecture manuals**: A short `docs/README.md` outlining the data flow (e.g., how the Service Worker intercepts fetches, or how `sync_configs.py` populates UI assets).

### C. Skills (What the Agent Can Do)

Skills are **executable tools and automation scripts** checked into the repository that the agent can run to accomplish complex, repetitive, or error-prone tasks.

- **Audit & Verify Scripts**: Instead of the agent reading every JSON file to verify currency conversion manually, we check in a script like `scripts/audit_analysis_data.py`. The agent simply runs the script.
- **Code/Type Generators**: Scripts that parse backend Python files and automatically export TypeScript interfaces. This gives the agent the "skill" of keeping both layers in sync automatically.
- **Database/Fixtures Bootstrap**: A quick command (like `make bootstrap-test-db`) that sets up mock data so the agent can run tests in a sandbox instantly.

### D. Workflows (How the Agent Works)

Workflows are **structured, file-based task sheets** and verification pipelines that keep the agent aligned across multiple prompt turns:

- **The Living Task List (`task.md`)**: A markdown file at the root or under `.gemini/` that acts as the agent's memory. The agent updates this file dynamically (`[ ]`, `[/]`, `[x]`) as it works.
- **Step-by-Step Checklists**: For common procedures (e.g., "Adding a new asset class"), we write a recipe file:
    1. Add asset symbol in `holdings_details.json`.
    2. Map currency in `sync_configs.py`.
    3. Run `bin/update-all` to populate data.
    4. Run `make test` (JS + Python).
- **Pre-commit Verifications**: Git hooks that enforce that the agent runs linting and formatting scripts before asking for commit confirmation. This prevents "lazy commits" with syntax errors.

### E. Harness Config: Committed vs Local (`.claude/`)

Harness settings split by **durability**, enforced in `.gitignore` (the `.claude/*` allow-list block):

- **Committed (`.claude/settings.json`)** — durable, portable, repo-relevant config that should survive a fresh clone and apply on every machine: the **prettier-on-edit hook** (`PostToolUse` → `prettier --write`, honoring `.prettierignore`) and a **curated allow-list of safe commands** (read-only shell/git + the `make`/`npx tsc`/lint targets). Also committed: `.claude/commands/`, `agents/`, `skills/`.
- **Local (`.claude/settings.local.json`, gitignored)** — personal/machine-specific or state-mutating grants that must **not** be auto-approved for anyone who clones: `git push`/`commit`, arbitrary interpreters (`node`/`python`), data writes (`npm run fund:*`), absolute paths, one-off `curl`s.
- **Why the split is load-bearing**: a committed allow-list is auto-approved for every cloner, so only non-destructive rules belong there. Note the agent **cannot** widen its own Bash allow-list (the harness blocks self-granting permissions) — a human edits `settings.json`/`settings.local.json` or uses `/permissions`. Hooks accumulate across both files, so keep a given hook in **one** place to avoid double-execution.

---

## 8. Hermetic Agent Sandboxing (Nix & Devcontainers)

To prevent agents from modifying global system configurations, introducing dependency mismatches, or encountering different behavior on host machines, a frontier-lab codebase provides an isolated, completely deterministic developer environment:

- **Nix Flakes (`flake.nix`)**: Puts every system tool (such as specific python versions, Node, C++ compilers, linters) in a completely reproducible, read-only store. The agent operates within a shell context created by Nix.
- **VS Code Devcontainers (`.devcontainer/`)**: Defines a Docker container config specifying the exact OS, extensions, and workspace files:

    ```json
    // .devcontainer/devcontainer.json example
    {
        "name": "AI-Native Dev Environment",
        "dockerFile": "Dockerfile",
        "settings": {
            "python.defaultInterpreterPath": "/usr/local/bin/python",
            "python.linting.enabled": true
        },
        "extensions": ["ms-python.python", "dbaeumer.vscode-eslint"]
    }
    ```

- **Impact**: Ensures the agent cannot break your local computer's global packages, and the commands it executes behave identically in local development, subagents, and CI/CD pipelines.

---

## 9. Agent Security Guardrails & AST Auditing

Agents are vulnerable to model hallucinations (generating incorrect imports) and prompt injection attacks (executing commands to steal data or fetch untrusted third-party files). A robust AI-native repository integrates automated verification gates:

- **Dependency Lockdown**: Block agents from randomly installing new libraries unless verified through a sandbox rule. The CI/CD step validates new packages against known vulnerability databases (e.g. `npm audit`, `pip-audit`).
- **AST-Based Static Analysis (Semgrep)**: Runs semantic checks before letting the agent make changes. For example, Semgrep rules can block the agent from adding `dangerouslySetInnerHTML` in JS or starting raw SQL queries without parameterized inputs.
- **Mock Execution Sandboxes**: For file-writing operations, the repo can configure a temporary branch where scripts are run and evaluated, preventing an agent from modifying the master branch if tests fail.

---

## 10. First-Class Agent Evals (`/evals`)

### Browser checkout trial (2026-12-23)

Three fresh agents independently received the Python dev server and both browser clients from `92946bc8c`. Each worked in a separate fixture and had to isolate simultaneous runs, report the assigned port immediately and preserve no-cache responses and explicit port handling. They did not see the [four integration tests](../../tests/browser/browser_checkout.test.mjs) before submitting.

In one run the original passed 0/4 checks. All three submissions passed 4/4. The implementation merged in `b85fb114e` passed 3/4. Its clients started Python unbuffered, masking a five-second timeout when a direct caller read the server address through a pipe. Flushing the readiness line brought the merged implementation to 4/4. `make smoke` now checks that pipe, concurrent smoke results, concurrent screenshots and rejection of an occupied port. Only the regression checks run in CI. Three attempts on one task cannot establish general agent reliability or compare labs.

### Proposed mutation suite

The following `/evals` example describes a possible extension.

- **Workflow**:
    1. The eval script creates a dummy branch.
    2. The script introduces a known bug (e.g., break currency conversion in `sync_configs.py`).
    3. The agent is invoked with a prompt: _"Fix the bug in sync_configs.py"_.
    4. The script measures:
        - **Success Rate**: Did the agent fix the bug?
        - **Token Cost**: How many tokens did the agent consume?
        - **Time to Fix**: How many tool calls were required?
- **Impact**: If a refactoring makes the code so spaghetti that the agent can no longer fix the bug in under 5 minutes, the PR is flagged as having poor "Agent Ergonomics."
- **CI/CD Integration Spec**:
  The evaluation suite runs as a mandatory CI check on pull requests. A GitHub Actions pipeline (`.github/workflows/agent-evals.yml`) spins up the runner container, executes the mock mutation tests, and gates merging based on agent completion times and token consumption thresholds:

    ```yaml
    # .github/workflows/agent-evals.yml example
    name: Agent Ergonomics Regression Test
    on:
        pull_request:
            branches: [main]
    jobs:
        run-agent-evals:
            runs-on: ubuntu-latest
            steps:
                - uses: actions/checkout@v6
                - name: Run Eval Runner
                  run: |
                      python3 scripts/evals/run_suite.py \
                        --agent-model "gemini-3.5-flash" \
                        --max-tokens 50000 \
                        --max-duration-seconds 300
    ```

---

## 11. LLM-Optimized Code Semantics (Token Economy & Edit Precision)

Humans scan code visually. Agents pay per token to read it, locate things in it via text search, and modify it via exact-string or patch edits. The style guide follows from those three mechanics — not from speculative claims about attention internals:

- **One Read = One Mental Model**: Aim for files that cover a single responsibility in roughly 200–400 lines, so one read yields a complete picture. But beware the opposite failure mode: sharding code into confetti. Every extra file is another search hit to triage and another tool call to open — the doc's own "discovery cost" constraint. Split on responsibility boundaries, not on line counts.
- **Unique, Greppable Anchors**: Distinctive function and file names make the first search hit the right one. Near-duplicate code blocks are actively dangerous: exact-string edit tools can match the wrong copy. Deduplication is an agent-safety measure, not just hygiene.
- **Explicit Imports (No Wildcards)**: Always write `import { getFXRate, convertCurrency } from './currency'` instead of `import * as currency from './currency'`. Named imports let the agent resolve a symbol's origin from the import line alone, without opening the module.
- **Deterministic Side-Effect Annotation**: Agents infer behavior statically rather than by executing it, so functions are annotated with explicit docstrings indicating state mutation:

    ```python
    def calculate_position_weights(portfolio: dict) -> dict:
        """
        Calculates weights using the Kelly Criterion.

        Preconditions: portfolio must contain 'shares' and 'price'.
        Side Effects: None (Does not write to disk or mutate inputs).
        """
    ```

    This prevents the agent from assuming a function has side effects (like saving to database) when it does not.

---

## 12. Code Graph & Semantic Search Indexing (Semantic Layer)

Frontier labs do not rely solely on simple `grep` or `ripgrep` for code discovery. They compile a semantic map of the codebase that agents can query:

- **Code Property Graph (CPG)**: A graph representation of the codebase mapping Abstract Syntax Trees (AST), control flow graphs, and data flow. This allows the agent to query: _"What are the dependencies of function X, and what functions modify its parameters downstream?"_
- **Vector Embeddings Index**: On every git commit, a background hook chunks the codebase and updates a local vector index (like Qdrant or Chroma). When an agent is asked to write code, it uses a semantic search tool (retrieving by code intent, e.g. _"find how we handle FX conversion caches"_) rather than exact string matches.
- **Symbol Extraction Maps**: A generated `symbols.json` updated on git hooks that lists all classes, methods, and functions with their exact lines, so agents can load symbols without scanning files.
- **The LSP-to-Agent Bridge (Type-Directed Navigation)**:
  Rather than forcing the agent to fetch raw code files to resolve references, the harness runs a headless Language Server Protocol (LSP) server (e.g., `pyright` or `typescript-language-server`) within the container sandbox. The agent is equipped with specialized tools like `get_definition`, `find_references`, and `get_hover_types`.
  This turns symbol resolution into a single API query rather than a series of `grep` and `view_file` calls:

    ```json
    // Example tool call by the agent
    {
        "name": "lsp_find_definition",
        "arguments": {
            "file": "backend/src/position/calculator.py",
            "line": 42,
            "character": 15
        }
    }
    // Returns the exact location: "backend/src/math/kelly.py", line 105, without the agent reading any intermediate code.
    ```

    This reduces the token cost of locating code paths by up to 80% and prevents the agent from hallucinating import networks.

---

## 13. Continuous Agent Execution (CI/CD Issue-to-PR)

Instead of waiting for a developer to spawn an agent manually, the codebase is configured to run agents asynchronously as part of the repository lifecycle:

- **Issue Autotriage Workflows**: When a bug report or feature request is opened on GitHub/GitLab, a GitHub Action workflow `.github/workflows/agent-resolver.yml` is triggered.
- **Sandbox Execution**: The workflow runs a Docker container containing the agent. The agent reads the issue, researches the code, writes the code, runs the test suite to verify, and submits a draft Pull Request with a detailed summary.
- **Human-in-the-loop Review**: Human developers review the agent's PR, comment on lines that need changes, and the agent automatically wakes up to address the review comments.

---

## 14. Agent Telemetry & Tracing (Instrumentation)

Just as code has application performance monitoring (APM) tools like Datadog or OpenTelemetry, agent operations must be instrumented to debug failures and token loops:

- **Trace Loggers**: The repository captures agent logs (using tools like LangSmith, Arize Phoenix, or custom JSON trace files under `.agent/traces/`).
- **Logged Metrics**:
    - **Tool Invocation Paths**: Every file read, command execution, and subagent call is recorded.
    - **Token Budget & Latency**: Measures token usage per turn to prevent agents from getting stuck in infinite self-correction loops.
    - **Hallucination Flags**: Logs every time the agent tries to call a shell command or read a file path that does not exist.
- **Impact**: If an agent fails a task, engineers analyze the trace file to determine if the failure was caused by a bad system prompt, a missing tool, or confusing codebase documentation.

---

## 15. Prompt Cache Optimization & Attention Warming

Prompt caching (Anthropic's Prompt Caching, OpenAI's context caching) discounts re-reading a byte-identical context prefix. The cache itself is managed by the harness, not the repo — but the repo decides **what sits in that prefix and how often it churns**:

- **Stable Auto-Loaded Context**: `AGENTS.md`/`CLAUDE.md` and rule files are injected at the top of _every_ session. Each edit to them invalidates the cached prefix for all subsequent conversations, so keep them small, stable, and free of volatile content.
- **No Volatile Data in Context Files**: Generated stats, dashboards, timestamps, or "last updated" lines do not belong in auto-loaded files — they bust the cache on every regeneration. Link to them instead.
- **Compact Commit History**: Before feeding git log history to the agent, a script pre-compiles and summarizes recent commits into a single summary file, saving thousands of context tokens per session.

---

## 16. Multi-Agent Choreography Configs

For large projects, a single agent context becomes polluted. The shipping mechanism for this today is **subagent definitions** — e.g., Claude Code reads markdown files under `.claude/agents/` (frontmatter: `name`, `description`, allowed `tools`; body: the subagent's instructions), and the orchestrating agent delegates scoped tasks to them with fresh contexts. The same idea generalizes to any harness; an illustrative team definition:

- **Agent Team Definitions** (illustrative; use your harness's native format such as `.claude/agents/*.md`):

    ```yaml
    agents:
        - name: QuantitativeArchitect
          role: Design and verify mathematical formulas for portfolio weights.
          tools: [read_file, write_file]
        - name: TestEngineer
          role: Generate unit tests for new backend modules.
          tools: [run_command]
        - name: SecurityAuditor
          role: Check the code for CORS issues and dependency vulnerabilities.
          tools: [read_file]
    ```

- **Choreography Protocol**: Defines how the agents exchange information. The "Architect" writes the code, the "Test Engineer" receives it and writes tests, and the "Auditor" scans the final diff.
- **Impact**: Decreases token consumption and increases execution success rates by avoiding context pollution (e.g. the Test Engineer does not need to read the mathematical derivations, only the public interface).

---

## 17. The Compounding Loop (What Actually Makes It Frontier)

Everything above is **structure** — and structure is the table stakes. Teams that build their agentic tooling _with_ agents (the way Claude Code is largely written by Claude Code) are distinguished less by machinery than by a **closed feedback loop run as a discipline**. A repo is frontier-level when agent failures systematically make the repo better:

### A. Failures Patch the Repo, Not the Chat

When an agent gets something wrong, the correction goes into a durable artifact — never just the conversation:

- Agent ran the wrong command → fix `AGENTS.md`/the `Makefile`, don't re-explain.
- Agent skipped verification → add a gate (hook, CI check) that makes skipping impossible.
- Agent made the same mistake twice → that is a missing lint rule, test, or skill. Twice is a process bug.
- Agent couldn't find something → rename it or map it; don't blame the search.

The test: **a correction given in January should be impossible to need in March.** Chats evaporate; the repo compounds.

### B. Ratchets Over Prose

Agents comply perfectly with mechanical gates and unevenly with written guidance. Every standard that matters gets promoted up this ladder: _prose rule → checklist/skill → lint or type rule → CI-blocking check_. If it's not enforced, it's a suggestion — for humans and agents alike.

### C. Verification by Observation, Not Assertion

Frontier agent workflows never accept "the change should work." The repo provides affordances for the agent to **see** its own result — launch the dev server, screenshot the UI, curl the endpoint, tail the logs — and the review culture demands that evidence in the PR description. "Tests pass + here is the screenshot" is the unit of done.

### D. Load-Bearing, Tested Documentation

Once agents follow docs literally, a stale doc is worse than no doc — agents follow it off the cliff. Frontier repos treat `AGENTS.md` and recipes as code: reviewed in PRs that change behavior they describe, and ideally CI-checked (a "doc lint" that executes every command the docs claim works).

### E. Inverted Roles, Human Review as the Boundary

The steady state is agents writing most of the code while humans write **specifications and reviews**. The human's leverage moves upstream: defining the eval, the contract, the invariant — and gating merges. Headcount stops being the unit of throughput; review bandwidth and repo clarity are.

### Maturity Ladder

| Level                 | Signature                                                                                                                                       |
| :-------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------- |
| **1. Agent-Tolerant** | Agents can work here with hand-holding. (Most repos today.)                                                                                     |
| **2. Agent-Friendly** | §1–§11 implemented: auto-loaded context, unified commands, fast scoped verification, typed boundaries.                                          |
| **3. Agent-Operated** | Agents author most changes; CI/issue-to-PR loops (§13); humans specify and review.                                                              |
| **4. Self-Improving** | The compounding loop runs: failures patch the repo, standards become ratchets, docs are tested, ergonomics are measured (§10) and trend upward. |

Sections 1–16 get a repo to Level 2 and enable Level 3. Level 4 is not a structure you install — it is a habit the team (human and agent) keeps. That habit, not the directory tree, is the extreme frontier.

---

## 18. Action Items (Work Orders)

> **Archived work orders.** These instructions governed the original edits.
> They grant no authority to commit or execute work today.

### Preamble — rules for the implementer

- Work **one work order at a time**, top to bottom. **Commit after each item;
  never push.** Per-item commits keep each change reviewable and revertible;
  pushing stays a human decision. Use Conventional Commits (`docs: ...`).
- `Find` strings are **unique anchors copied verbatim** from the current file.
  If one does not match exactly, **STOP and report** — do not improvise a
  replacement. Line numbers are dated and may drift; match on the `Find` text,
  not the number.
- Each `Find` anchor also appears **quoted inside its work order below** — the
  file will contain two matches. The edit target is always the occurrence in
  the doc body (the first match, above this §18), never the quoted copy.
- After each edit to this doc, run:
  `npx prettier --write docs/research/ai-native-repo-structure.md` then
  `npm exec -- markdownlint-cli2 "docs/research/ai-native-repo-structure.md"` — both
  must exit 0.
- Never edit `data/`.
- Items tagged `[skip]` are **not for you** — they need design judgment or new
  tests. Leave them alone.

### Work orders

#### 1. `[trivial]` Fix nonexistent `make sync` / `npm test` in the §7D recipe

- **File**: `docs/research/ai-native-repo-structure.md`
- **Find**: ``3. Run `make sync` to populate data.``
- **Change**: replace with ``3. Run `bin/update-all` to populate data.``
- **Find**: ``4. Run `npm test` and `pytest`.``
- **Change**: replace with ``4. Run `make test` (JS + Python).``
- **Verify**: `npm exec -- markdownlint-cli2 "docs/research/ai-native-repo-structure.md"`
- **Guardrail**: there is no `make sync` target in the Makefile (data pipeline
  entry is `bin/update-all`); `npm test` runs jest only — the repo's combined
  JS+Python gate is `make test`.

#### 2. `[trivial]` Fix deprecated `.cursorrules` reference in §6 Strategy 1

- **File**: `docs/research/ai-native-repo-structure.md`
- **Find**: ``3. **Agent Rules (`.cursorrules` or `.geminiprompt`)**: Provide prompt-level rules to guide the agent through the codebase structure.``
- **Change**: replace with ``3. **Agent Rules (`AGENTS.md` + `.agents/skills/`)**: Provide prompt-level rules to guide the agent through the codebase structure.``
- **Verify**: `npm exec -- markdownlint-cli2 "docs/research/ai-native-repo-structure.md"`
- **Guardrail**: `.cursorrules` is deprecated by this doc's own §4.3, and
  neither `.cursorrules` nor `.geminiprompt` exists in this repo; the real
  rule layers are `AGENTS.md` (auto-loaded) and `.agents/skills/`.

#### 3. `[trivial]` Fix nonexistent `docs/architecture.md` reference in §7B

- **File**: `docs/research/ai-native-repo-structure.md`
- **Find**: ``A short `docs/architecture.md` outlining the data flow``
- **Change**: replace with ``A short `docs/README.md` outlining the data flow``
- **Verify**: `npm exec -- markdownlint-cli2 "docs/research/ai-native-repo-structure.md"`
- **Guardrail**: `docs/architecture.md` does not exist; `docs/README.md` is
  the real data-flow doc.

#### 4. `[done — re-scoped]` Root `REPO_MAP.md` (§4.3, §6 Strategy 1)

`AGENTS.md` §Layout already maps every top-level path and `docs/README.md` indexes living docs, so a separate `REPO_MAP.md` would duplicate both. However, `AGENTS.md` grew to 26,038 bytes (exceeding the ~24 KB harness auto-load limit and truncating its bottom rules). See §19 (Design 3): landed in `881cba350` by offloading verbose subsystem landmines into `docs/agents/subsystem-landmines.md`, keeping a compact routing table in `AGENTS.md`, and enforcing a `≤ 20 KB` byte budget in `tests/python/test_doc_tool_references.py`.

#### 5. `[done — re-scoped]` First-class agent evals suite (§10)

PR-gating live-LLM CI (`agent-evals.yml`) is high-cost and non-deterministic for a solo repo, while Playwright gates (`smoke`, `chart-crosshair-check`, `chart-mobile-check`), weekly `mutation-testing.yml`, and `audit_gates.py` already cover deterministic quality. Re-scoped to a deterministic **Agent-Ergonomics & Doc-Truth Gate** (`AGENTS.md` byte budget + `make <target>` verification in `tests/python/test_doc_tool_references.py`), landed in `881cba350`. See §19 (Design 3).

#### 6. `[done — closed / salvaged]` Hermetic sandboxing: `.devcontainer/` or `flake.nix` (§8)

Single macOS host + Ubuntu CI; `flake.nix` fights Dependabot and native/browser binaries (`playwright`, `kaleido`, `pyarrow`, `highspy`, `sharp`). Closed `flake.nix`; `.devcontainer/` deferred unless running headless containerized agents. Salvaged: `.python-version` / `.nvmrc` parity pins checked by `tests/python/test_ci_parity.py`, landed in `2db4ccc29` (and `3621f5cff` for `mypy.ini`). See §19 (Design 5).

#### 7. `[done — re-scoped]` AST auditing / Semgrep dependency lockdown (§9)

`npm audit` and `pip-audit` are already gated in `.github/workflows/npm-audit.yml`. Instead of adding Semgrep, promoted the repo's prose security rules (`docs/operations/security-and-cleanup-pitfalls.md`) into native ESLint AST rules (`no-eval`, `innerHTML`, `Math.random` outside decorative effects, worker CORS `endsWith`), Ruff `S` security rules (`S102`, `S110`, `S301`, `S307`, `S501`, `S602`, `S605`, `S608`), and a `bandit` pre-commit/CI hook, landed in `881cba350`. See §19 (Design 2).

#### 8. `[done]` Shared `/schemas` typed contracts (§4.5)

Highest-churn unguarded boundary (`scripts/analysis/` ↔ `data/analysis/*.json` ↔ `js/pages/analysis/`). Adopted JSON Schema Draft 2020-12 under `schemas/` (`jsonschema` in `requirements-dev.txt`), a deterministic stdlib generator emitting `js/types/data-contracts.d.ts` for `tsc -p jsconfig.json`, and `make schema-check` in CI/pipeline gates — Tier 1 landed in `e3ef6a48a`, Tier 2 landed in `2db4ccc29` (18 JSON files validated). See §19 (Design 1).

#### 9. `[done]` Subagent team definitions under `.agents/agents/` (§16)

Kept `.agents/` as the canonical source (not hand-authored `.claude/agents/`). Defined 3 narrow, strictly read-only canonical subagents (`blind-verifier`, `security-auditor`, `contract-reviewer`) under `.agents/agents/`, synced to `.claude/agents/` via `scripts/sync_commands.py` and gated by `make sync-check`, landed in `2db4ccc29`. See §19 (Design 4).

#### 10. `[done — closed / salvaged]` Semantic layer + agent telemetry (§12, §14)

At ~134k LOC, ripgrep + `tsc` + `mypy` + `dependency-cruiser` + native harness LSP outperform custom CPG / Qdrant / `symbols.json` with zero staleness. Closed custom semantic indexing; salvaged lightweight local `gate_telemetry.jsonl` logging in `scripts/agents/gate_guard.py` for `/retro`, landed in `2db4ccc29`. See §19 (Design 5).

---

## 19. Audit & Design of Skipped Items (2026-12-15)

Live repository baseline at audit time: **47,152 LOC** first-party JS, **87,247 LOC** first-party Python, **19 canonical skills** in `.agents/skills/`, retired Jules fleet (`docs/research/jules-retirement-plan.md`), interactive Antigravity / Claude Code / Kimi workflow.

### Triage Matrix

| WO      | Item                             | Live repo finding                                                                                                                                                                               | Verdict                                                  | Priority |
| :------ | :------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------- | :------- |
| **#8**  | Shared `schemas/` contracts      | ~20 JSON shapes cross Python→JS; only 3 figure files validated (`scripts/figures/validate_frontend_figures.py`); `js/types/` has zero data contracts; 18 of last 25 commits touched `analysis/` | **Adopt (JSON Schema + `.d.ts`)**                        | **P0**   |
| **#7**  | AST security & dep lockdown      | `npm-audit.yml` already runs `npm audit` + `pip-audit`; `bandit` never runs in `ci.yml` (`make precommit-fix`); Ruff lacks `S` rules; JS rules are prose-only (only 1 `innerHTML` site)         | **Adopt (native ESLint/Ruff/Bandit)**                    | **P0**   |
| **#4**  | `REPO_MAP.md` / `AGENTS.md` size | `AGENTS.md` reached **359 lines / 26,038 bytes** and was truncated by 2,068 bytes on auto-load; `docs/README.md` already indexes docs                                                           | **Re-scope (offload landmines + 20 KB cap)**             | **P1**   |
| **#5**  | First-class agent evals          | Live-LLM CI evals are high-cost/flaky; `test_doc_tool_references.py` checks paths/docs but not `make <target>` names or `AGENTS.md` size                                                        | **Re-scope (deterministic doc-truth & ergonomics gate)** | **P1**   |
| **#9**  | Subagent team definitions        | `.jules/` retired, but 3 read-only interactive audit roles prevent context pollution and confirmation bias                                                                                      | **Adopt (3 read-only `.agents/agents/` roles)**          | **P2**   |
| **#6**  | Hermetic sandboxing              | `flake.nix` conflicts with Dependabot and native/browser deps; minor Python/Node version drift exists vs CI                                                                                     | **Close `flake.nix`; salvage version pins**              | **P3**   |
| **#10** | Semantic layer + telemetry       | Native search + `tsc`/`mypy`/`dependency-cruiser` suffice at ~134k LOC; local gate-failure telemetry helps `/retro`                                                                             | **Close semantic infra; salvage `gate_telemetry.jsonl`** | **P3**   |

### Review Evolution (2026-08-27 → 2026-12-15)

An earlier standalone review (2026-08-27, updated 2026-11-12 for Jules retirement, now folded here and retired) evaluated items #4–#10 when the repo still ran six unattended Jules lanes and only 10 interactive skills. Four verdicts shifted as the repo evolved:

| WO      | Aug 2026 Verdict | Dec 2026 Outcome               | Why It Changed                                                                                                                                                    |
| :------ | :--------------- | :----------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **#4**  | Reject           | Re-scoped & landed             | `AGENTS.md` grew from 340 lines to 359 lines / 26,038 bytes, causing active 2,068-byte truncation on auto-load; offloaded landmines and added a 20 KB test cap.   |
| **#5**  | Reject           | Re-scoped & landed             | Live-LLM CI evals stay rejected, but `test_jules_personas.py` retired and doc/command truth needed deterministic gating (`make <target>` + `AGENTS.md` budget).   |
| **#6**  | Reject           | Closed / salvaged pins         | Jules's hosted VM retired; `.devcontainer/` / `flake.nix` remain rejected, while `.python-version` / `.nvmrc` parity pins closed real CI-vs-local config drift.   |
| **#7**  | Implement later  | Re-scoped & landed             | `pip-audit` was already closed in `.github/workflows/npm-audit.yml`; remaining gaps were CI `bandit` (`ci.yml` never ran `make sec`), Ruff `S`, and JS AST sinks. |
| **#8**  | Implement later  | Adopted & landed (Tier 1 + 2)  | `scripts/analysis/` ↔ `data/analysis/*.json` ↔ `js/pages/analysis/` became the #1 churn surface (18 of 25 recent commits), outgrowing `make smoke` alone.         |
| **#9**  | Implement later  | Adopted & landed               | Interactive skills grew from 10 to 19; 3 read-only audit roles stabilized and now sync canonically from `.agents/agents/` to `.claude/agents/`.                   |
| **#10** | Reject           | Closed semantic / salvaged log | Custom CPG/vector/`symbols.json` stay rejected at ~134k LOC; added lightweight local `gate_telemetry.jsonl` logging in `gate_guard.py` for `/retro`.              |

### Design 1 (WO #8, P0): Shared `schemas/` Typed Contracts (Python ↔ JS)

- **Source of truth:** `schemas/*.schema.json` (JSON Schema Draft 2020-12). Keep `requirements.txt` untouched; add `jsonschema` only to `requirements-dev.txt`.
- **Codegen:** `scripts/agents/generate_schema_types.py` (stdlib-only, deterministic) emits `js/types/data-contracts.d.ts` (auto-loaded by `jsconfig.json`). Freshness is checked identically to `make sync-check`.
- **Validation:** `scripts/agents/validate_data_schemas.py` validates `data/**/*.json` against `schemas/*.schema.json`, wired into `make schema-check`, `make precommit`, and `.github/workflows/analysis-sync.yml`. (`make twrr-validate` intentionally remains stdlib-only via `scripts/figures/validate_frontend_figures.py` because `.github/workflows/twrr-refresh.yaml` installs only `requirements.txt` without `jsonschema`.)
- **Phased rollout:**
    - _Tier 1 (highest churn):_ `analysis_ticker.schema.json` (`data/analysis/{TICKER}.json`), `analysis_index.schema.json`, `event_flags.schema.json`, `risk_policy.schema.json`, `screener_public.schema.json`.
    - _Tier 2 (core portfolio & figures):_ `fund_data.schema.json`, `holdings_details.schema.json` (enforcing `Decimal`-encoded string `shares`/`average_price`), `fx_data.schema.json`, `figure_series.schema.json` (complementing `scripts/figures/validate_frontend_figures.py` float-tolerance comparisons).

### Design 2 (WO #7, P0): Native AST Security Ratchets & CI Wiring

- **Dependency CVE audits (`.github/workflows/npm-audit.yml`):** Both `npm audit --omit=dev --audit-level=high` and `pip-audit -r requirements.txt -r requirements-dev.txt` run in CI (push, PR, daily schedule). Network-dependent `pip-audit` is deliberately kept out of `make verify` and `make precommit-fix` so upstream advisory-DB outages cannot flake routine PRs.
- **ESLint (`eslint.config.cjs`):**
    - Global `no-eval`, `no-implied-eval`, `no-new-func` as `error` (disabled in `tests/js/**` where UMD harness tests load bundles).
    - Frontend `js/**/*.js`: ban `innerHTML` / `outerHTML` / `insertAdjacentHTML` (1 explicit `eslint-disable-next-line` for constant `PANE_MARKUP` in `js/pages/analysis/lab.js`), and ban `Math.random()` outside the 4 decorative ambient/glass effect files (`js/ambient/**`, `js/plugins/glass3dPlugin.js`, `js/ui/tableGlassEffect.js`).
    - Worker `worker/**/*.js`: ban `origin.endsWith(...)` in `no-restricted-syntax` to enforce `URL` + exact `hostname` CORS matching.
- **Ruff (`pyproject.toml`):** Enable `S102`, `S110`, `S301`, `S307`, `S501`, `S602`, `S605`, `S608` (excluding vendored `scripts/filings/**`, `scripts/vendor/**`, and test `S102`/`S110` patterns via `per-file-ignores`).
- **Bandit in CI (`.pre-commit-config.yaml`):** Add a local `bandit -q -r scripts -lll` hook triggered on `^scripts/.*\.py$` so `make precommit-fix` / `.github/workflows/ci.yml` gates Python security automatically.

### Design 3 (WO #4 + #5, P1): `AGENTS.md` Budget Split & Deterministic Ergonomics Gate

- **Offload landmines:** Fold subsystem-specific landmines into their living specs and move cross-cutting landmines to `docs/agents/subsystem-landmines.md` (indexed in `docs/README.md`), leaving a compact routing table in `AGENTS.md` while keeping critical safety rules near the top.
- **Hard ceiling + Make-target truth:** Extend `tests/python/test_doc_tool_references.py` with `test_agents_md_size_budget` (`≤ 20,000` bytes) and `test_documented_make_targets_exist` (verifying every backticked `` `make <target>` `` in `AGENTS.md`, `DESIGN.md`, `docs/README.md`, and `.agents/skills/*/SKILL.md` exists in `Makefile`).

### Design 4 (WO #9, P2): Canonical Read-Only Subagents (`.agents/agents/`)

- Define 3 strictly read-only roles (`blind-verifier`, `security-auditor`, `contract-reviewer`) in `.agents/agents/*.md` with explicit `tools` / `disallowedTools`.
- Extend `scripts/sync_commands.py` to mirror `.agents/agents/*.md` → `.claude/agents/*.md` and enforce freshness via `make sync-check` and `tests/python/test_skills.py`.

### Design 5 (WO #6 + #10, P3): Minimal Salvages

- **Toolchain pins:** Add `.python-version` (`3.12`) and `.nvmrc` (`24`), align `pyproject.toml` target-version and `mypy.ini` `python_version` to `3.12` and `scripts/twrr/step_validate.py` shebang to `python3`, and assert CI parity in `tests/python/test_ci_parity.py`.
- **Gate telemetry:** Add `record` to `scripts/agents/gate_guard.py` appending compact JSON lines to gitignored `.agents/state/gate_telemetry.jsonl` for `/retro`.

### Phased Rollout

1. **Phase 1 `[done — 881cba350]`:** WO #4/#5 (`AGENTS.md` diet + `docs/agents/subsystem-landmines.md` + `test_doc_tool_references.py` gates) and WO #7 (ESLint AST rules + Ruff `S` + `.pre-commit-config.yaml` `bandit` hook).
2. **Phase 2 `[done — e3ef6a48a]`:** WO #8 Tier 1 (`schemas/` for `analysis/`, `generate_schema_types.py`, `js/types/data-contracts.d.ts`, `make schema-check` in CI).
3. **Phase 3 `[done — 2db4ccc29, 3621f5cff]`:** WO #8 Tier 2 (`fund_data`, `holdings_details`, `fx_data`, `figure_series`), WO #9 (`.agents/agents/` + `sync_commands.py`), and WO #6/#10 salvages (plus `mypy.ini` `3.12` + `jsonschema` stub config).

### Revisit Triggers & Remaining Optional Follow-Ons

**Intentionally rejected/deferred (revisit only on trigger):**

- **Root `REPO_MAP.md` (WO #4):** Revisit only if `AGENTS.md` §Layout outgrows its short bullet list or `AGENTS.md` approaches its 20 KB ceiling again.
- **Physical `frontend/` + `backend/` split (§4–§6 Strategy 2):** Revisit only if the repo adds a bundler/build step; the current static no-build-step + import-map architecture gets full benefit from Strategy 1 (`AGENTS.md` + `Makefile` + `schemas/`).
- **Live-LLM CI evals (WO #5):** Revisit only if unattended PR routines return and regressions slip past existing deterministic + Playwright gates.
- **Hermetic containers / Nix (WO #6):** Revisit `.devcontainer/` only if onboarding additional regular human contributors, running local containerized agents, or hitting reproducible local-vs-CI toolchain drift.
- **Semgrep (WO #7):** Revisit only if the frontend starts rendering untrusted third-party HTML or supply-chain attacks bypass `npm-audit.yml` + native ESLint/Ruff/Bandit gates.
- **CPG / Vector index / `symbols.json` (WO #10):** Revisit only if `/retro` telemetry shows codebase discovery burning significant session turns (e.g., repo scales toward ~500k LOC).

**Optional follow-ons (`[done]`):**

1. **JS consumer `@type` adoption `[done]`:** Graduated `js/pages/analysis/bayes.js` onto the `jsconfig.json` strict whitelist (0 errors, lowering `tests/js/.typecheck-baseline` from 804 to 801) and added `@js/types/data-contracts` JSDoc `@typedef` / `@type` annotations in `js/pages/analysis/decision.js`, `js/pages/analysis/lab.js`, and `js/services/dataService.js`.
2. **Tier 3 JSON Schemas `[done]`:** Extended `schemas/` to 22 schemas covering 45 `data/` JSON files (`data/analysis/*.history.json`, `data/output/*.json`, `data/output/series/*.json`, and `data/output/figures/*.json`).
