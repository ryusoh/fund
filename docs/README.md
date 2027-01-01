# Fund documentation

Curated documentation hub for the Fund dashboard, data/valuation pipelines, and
agentic tooling.

Working across checkouts? Run `./siblings` from the repository root for Git
status across all four repos. See [sibling commands](operations/cli-commands.md#sibling-checkouts)
for setup, search and verification.

## Documentation architecture

`make docs-check` (`scripts/agents/doc_structure.py`) enforces the layout below:
every top-level living doc and every guide under a living category directory
must be linked here, all prose filenames use lowercase kebab-case (`README.md`
and thesis ticker files excepted), and repo-local Markdown links must
resolve.

### Repo-root specifications

- [AGENTS.md](../AGENTS.md) — canonical agent guidance, workflow rules,
  verification commands (`make` targets), and subsystem landmines.
- [DESIGN.md](../DESIGN.md) — canonical visual system (dark-only palette,
  typography, spacing, Canvas chart grammar, page-scoping, and liquid-glass
  conventions).

### Core references (`docs/`)

- [Fermat–Pascal–Kelly investment system](fermat-pascal-kelly-system.md) —
  start with the system map, then follow a worked valuation through sizing and the three decision gates.
- [Valuation research and forecast evaluation](operations/valuation-research.md) —
  study map, daily run, reproducible scores, missing outcomes and weekly review.
- [Monitor comment actions](operations/monitor-actions.md) — daily reconciliation and public evidence history.
- [Maintaining the financial model](agents/financial-maintenance.md) —
  agent context, decision traces, change comparisons and design decisions.
- [Agentic harness architecture](agentic-harness-architecture.md) — canonical
  agent-control and automation architecture.
- [Testing notes](testing-notes.md) — cross-cutting JavaScript and Python
  testing guidance.
- [Investment thesis template](thesis-template.md) — shared authoring template
  for `docs/thesis/` documents.

### Living subsystem guides

| Category      | Guides                                                                                                                                                                                                                                                                                                                                                               |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Data          | [TWRR pipeline](data/twrr-data-pipeline.md), [forward P/E pipeline](data/pe-forward-pe-pipeline.md), [SEC filings adapter](data/filings-adapter.md)                                                                                                                                                                                                                  |
| Frontend      | [Terminal data readiness](frontend/terminal-data-readiness.md), [JavaScript typing strategy](frontend/js-typing-strategy.md)                                                                                                                                                                                                                                         |
| UI            | [Analysis UI](ui/analysis-ui.md), [liquid glass](ui/liquid-glass.md), [chart crosshair layout](ui/chart-crosshair-layout.md), [Y-axis tick algorithm](ui/y-axis-tick-algorithm.md), [calendar renderer migration](ui/calendar-renderer-migration.md)                                                                                                                 |
| Operations    | [CLI commands](operations/cli-commands.md), [Pages deployment](operations/pages-deploy.md), [Git sync notes](operations/git-sync-notes.md), [security and cleanup pitfalls](operations/security-and-cleanup-pitfalls.md), [GitHub Actions run triage](operations/github-actions-run-triage.md), [polyrepo sharing strategy](operations/polyrepo-sharing-strategy.md) |
| Agent tooling | [Agent operating guide](agents/parallel-work.md), [feedback and evaluation](agents/feedback.md), [quality gate design history](agents/agentic-quality-gates.md), [command and skill sync](agents/command-skill-sync.md), [subsystem landmines](agents/subsystem-landmines.md)                                                                                        |

### Document lifecycle

Start with `bin/agent context --files <paths>`. Follow the returned sections,
check the owning implementation and run the relevant scoped tests. If an
interface changes, update the owning guide and its behavioral test together.
The handoff lists affected guides for review. Explain unchanged contracts
there. Keep the shared index and generated mirrors with one integrator.

| Material                     | Owner and maintenance                                                                                                                                                           | Registration            |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------- |
| Living guides                | The indexed references above own current contracts and procedures. Skills select a workflow and link to its details.                                                            | Reference only          |
| Living investment theses     | Edit `docs/thesis/<TICKER>.md` in place. Check against `data/analysis/<TICKER>.json` with `scripts/analysis/verify_thesis.py`. Sector notes live under `docs/thesis/industry/`. | Reference only          |
| Research                     | Preserve dated findings under `docs/research/`, including ticker studies in `tickers/`. Add dated follow-ups without rewriting past observations.                               | Reference by default    |
| Active plan                  | For a reviewed research plan, follow the [registration example](agents/parallel-work.md#register-a-plan-once). Mark the plan Active and executable orders Pending.              | Explicit selection only |
| Completed or superseded plan | Change the plan state to Completed or Superseded, date the outcome and link to the current guide. Keep the original evidence.                                                   | Historical only         |

The index omits individual research and thesis documents. [Valuation inputs](../valuation/)
include per-ticker assumptions, event plans, evidence logs
(`valuation/evidence/<TICKER>.jsonl`), lessons and the forecast registry.
Keep private plans and evidence local. The assignment registry owns execution
state. Only verified accepted commits satisfy prerequisites.

## System map

| Path                                                                | Role                                                                                                 |
| ------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `index.html`, `terminal/`, `position/`, `calendar/`                 | Static HTML page entries (no build step; ES modules loaded via import maps)                          |
| `js/`, `css/`                                                       | Frontend ES modules (`js/pages/<page>/`, `js/ui/`, `js/config.js`) and page-scoped stylesheets       |
| `scripts/data/`, `scripts/pnl/`, `scripts/twrr/`, `scripts/ratios/` | Data fetchers, daily P&L/history, TWRR pipeline, and valuation ratio generators                      |
| `scripts/figures/`, `scripts/frontend/`                             | Chart generation and validation, historical prices and per-ticker shards                             |
| `scripts/analysis/`, `scripts/filings/`                             | Kelly sizing, screener, Anki prior, belief-gap, thesis verification, and vendored SEC filings engine |
| `scripts/portfolio/`, `scripts/commands/`, `bin/`                   | Holdings/transaction ledger, `fund` CLI subcommands, and local launchers                             |
| `scripts/agents/`                                                   | Worktree coordination, patch review, agent evaluations, quality gates and documentation checks       |
| `scripts/build/`, `scripts/dev/`                                    | Asset builds, local server and shell aliases                                                         |
| `scripts/browser/`, `scripts/diagnostics/`                          | Browser tools, live data probes and latency measurements                                             |
| `schemas/`                                                          | JSON Schemas for `data/` artifacts (`make schema-check`, `make schema-types`)                        |
| `data/`                                                             | Pipeline-generated JSON/CSV read by the frontend (never hand-edit)                                   |
| `worker/`                                                           | Cloudflare Worker (`api.lyeutsaon.com`)                                                              |
| `tests/js/`, `tests/python/`, `tests/browser/`                      | Jest, pytest and browser checks (`AGENTS.md` / `Makefile` list verification targets)                 |
