# Agentic quality gates — "measure, don't read" (research findings)

For today's checks, start with the [gate inventory](parallel-work.md#quality-gates).
This study records why the repository adopted complexity limits, mutation
testing and dependency checks. The original audit addressed Robert C.
Martin's proposal to measure the quality of AI-generated code through
layered checks. Its recommendations below include later implementation notes.

## What changed since the original audit

- **Coverage.** The [CI workflow](../../.github/workflows/ci.yml) now checks
  both coverage reports in `web-ci` and publishes the result through
  `diff-coverage`. The [gate inventory](parallel-work.md#quality-gates)
  describes the current checks. The separate workflow below is historical.
- **Review.** The [Jules fleet retired](../research/jules-retirement-plan.md).
  The [risk workflow](../../.github/workflows/pr-risk-assessment.yml) classifies
  changes and can require a current approval. [Native Codex review](#native-codex-pr-review-setup)
  checks behavior. The [review policy](parallel-work.md#review-policy-and-reports)
  specifies when a separate evaluator and a human decision are required.
- **Merge eligibility after edits.** The read-only [title check](../../.github/workflows/commit-lint.yml)
  reruns when the PR title or body changes. Successful completion wakes the
  [merge sweep](../../.github/workflows/agent-merge.yml) on the default branch.
  Running the sweep directly on a PR edit can attach its own pending or
  cancelled job to the checks it must verify. Keep the sweep separate from
  those checks and retain the scheduled fallback.
- **Squash attribution.** The [scheduled merge](../../scripts/agents/auto_merge.py)
  and [local release](../../scripts/agents/release.py) preserve the body of
  a single matching head commit with a Git `Agent-Authored` trailer.
  Keep this trailer when merging manually too. A squash can change commit
  metadata while preserving the patch. For historical audits, compare
  original PR heads with their squashes before classifying authorship.
  Missing attribution alone cannot establish who wrote a change.
- **Browser evidence.** Each visual replay keeps its own before and after
  screenshots. When the browser supplies a fresh matching record, the local
  handoff report shows failed local requests, console errors, exceptions,
  elapsed time and available navigation timings beside each image. The
  harness saves only numeric summaries under the shared Git directory.
  Missing or ambiguous diagnostics appear as unavailable. A screenshot
  still requires human inspection.
- **Complexity and imports.** ESLint and Xenon check complexity.
  Dependency Cruiser checks the JavaScript module boundaries.
- **Test sensitivity.** [Mutation testing](../../.github/workflows/mutation-testing.yml)
  runs weekly or on demand. A scheduled Stryker run adds one unchanged
  [financial module](../../scripts/agents/mutation_diff_scope.py) in UTC week
  order when available. Manual scopes stay exact. The full precommit gate runs
  [financial mutations](../../tests/financial_mutations.py) with
  `make financial-mutations`. Each run checks the original numeric assertions
  first and changes one expression per isolated trial. A surviving error,
  missing target, timeout or test infrastructure failure blocks the gate.
  When refactoring a target, update its fault and confirm the designated
  assertion still detects it. The browser gate also runs the
  [ledger replay](../../tests/browser/financial_replay.test.mjs) against the
  calendar and terminal using the same external deposit and FX path.
- **Agent behavior.** The [historical pilot](../research/agent-harness-review-design.md#historical-pilot-at-56f72a69d)
  showed why a green result still needs scrutiny. An independent reviewer
  found a defect in a reference fix that passed the original grader.

## Recommendations, prioritized

Ordered by value-per-effort. Each is compatible with the existing
`make verify` / `make precommit-fix` gate; none requires reading AI code.

### 1. Automate the complexity gate (cheap, do first) — ✅ implemented

**Status (2026-07-25):** landed. JS: `complexity: ['error', { max: 20 }]` in
`eslint.config.cjs` with the 64 legacy violations baselined in
`eslint-suppressions.json` (ESLint bulk suppressions — error-severity only,
which is why the rule is `error`, not `warn`). Only NEW or worsened violations
fail; fix one, then `npx eslint --prune-suppressions` to ratchet the baseline
down. Python: `radon`/`xenon` in `requirements-dev.txt`, wired into `make lint`
and the pre-commit config (so it also runs in the CI gate `make precommit-fix`)
as `xenon --max-average C --max-modules F --max-absolute F scripts tests`
(current average is C 18.59, worst block F 77 — ceilings freeze today). Next
ratchet steps: prune the suppressions file toward empty, lower the ESLint
`max` toward 10, and tighten xenon ranks.

**Gotchas learned during implementation** (cost a full redesign to discover):

- Check `.pre-commit-config.yaml` before designing any warn-based ratchet — the
  eslint hook there runs `--max-warnings=0`, which silently kills any approach
  based on warning budgets. Bulk suppressions sidestep this because they are
  error-severity only (hence the rule must be `error`, not `warn`).
- When a file's violations exceed its suppressed count, ESLint reports **all**
  of that rule's violations in the file, not just the excess — touching a
  baselined file surfaces its whole backlog in the error output.
- A probe once erased an unrelated coverage change when a tracked file was
  restored. Use an isolated fixture under `scratch/` and capture the actual
  command exit status. Check a failing and a passing fixture. Follow the
  [current gate procedures](parallel-work.md#quality-gates).

**Gap closed:** Uncle Bob's "cyclomatic complexity" and "module size" metrics.
Today complexity is policed by a persona's manual labour, not by the gate.

- **JS:** add `'complexity': ['warn', { max: 20 }]` to `eslint.config.cjs`
  (20 is the ESLint default; tighten toward the Architect persona's 10 as the
  backlog burns down). Optionally `max-lines-per-function` as a warn-level
  module-size proxy. Source: [ESLint complexity rule](https://eslint.org/docs/latest/rules/complexity).
- **Python:** add `radon cc scripts -na -nb` (fail above grade B) or `xenon`
  to `make lint`; both are single-purpose CLI tools that fit the existing
  `venv/bin/` tooling pattern.
- **Wiring:** `make lint` (so it lands in both `make verify` and the CI gate
  `make precommit-fix` via `.github/workflows/ci.yml`). Start at `warn` and
  ratchet, per the threshold-philosophy lesson in
  [the Rails playbook](https://blog.codeminer42.com/stop-reading-ai-code-start-measuring-it-a-rails-playbook/):
  "if the threshold forces you to refactor working idioms just to pass, the
  threshold is wrong."
- **Effect on workflow:** Architect's mandate shifts from "find a function over
  10" to "fix what the gate flags" — the metric becomes the detector, the agent
  becomes the fixer. That is precisely the division of labour the approach
  prescribes.

### 2. Diff-scoped mutation testing, non-blocking then ratcheted (high value, real cost)

**Status (2026-12-21):** active, manual/scheduled-only. JS: StrykerJS
(`@stryker-mutator/core` + `jest-runner` 10.1.1, `stryker.config.mjs`,
`coverageAnalysis: 'perTest'`, incremental mode). Python: mutmut
(`>=3.6` locally / `3.10` in CI, `[tool.mutmut]` in `pyproject.toml`).
Wired as `make mutate-js MUTATE=js/utils/host.js` /
`make mutate-py SCOPE='scripts.utils.security_utils.*'` — **not** in
`make verify` / `make precommit-fix` — plus a weekly scheduled workflow
(`.github/workflows/mutation-testing.yml`, Sunday 04:42 UTC) split into
independent `mutation-js` and `mutation-py` jobs so a failure or timeout in one
ecosystem never blocks or freezes the other's cache. JS scopes to changed line
ranges via `scripts/agents/mutation_diff_scope.py` (7-day `git diff -U0`), uploads
`mutation-reports-js` / `mutation-reports-py` artifacts, and never gates PRs.
Ratchet: `mutation-ratchet.json` floors + `scripts/agents/check_mutation_ratchet.py`
(covered by `tests/python/test_check_mutation_ratchet.py`); floors are `null`
(report-only) until seeded from real scheduled runs via
`make mutate-ratchet-update`.

The scheduled jobs add a rotating financial module in each language
outside the recent diff when one is available. The manual overrides keep
their original scope. The two reports include `observations.json` for the
current scope. Filter by `riskDomain` to review performance, FX, portfolio
and valuation separately. Unclassified modules remain visible as `other`.
Cached history records the first survival and age by stable
identity. Missing coverage, skips and timeouts cannot clear an unresolved
survivor. A kill clears it. Changes to source identity or eviction can start
a new history. Check `historyAvailable` before inferring when a gap began.
The `singleTest` field identifies a single mapped or covering test. Confirm
the actual failing assertion before relying on it as the only protection.

The separate `make financial-mutations` PR gate exercises fixed financial
counterexamples from clean copies. Run the unchanged controls first. A
mutation must fail its designated numeric assertion. An exception, stale
target or unexecuted test cannot count as a kill. The controls cover
cash flows, stock units, ex-date income, yield windows, valuation thresholds,
risk units, expected shortfall, running peaks, correlation, factor residuals
and probability estimates. Keep the expected numbers independent of the
production implementation and include final reporting fields.

For Python, [the planner](../../scripts/agents/mutation_shards.py) generates
mutants and maps tests once. It applies the seven-day module filters or the
manual `mutate_py` override. The progress counter in an ordinary filtered
`mutmut run` includes unselected mutants. The planner counts only selected
names and distributes them by estimated test time across up to 16 shards
(7,500 mutants per shard before the cap, eight runners at a time). The shared
instrumentation uses the metadata format of the workflow's pinned mutmut
version. Verify generation, resume and export together when upgrading it.

Each shard stops after 78 minutes to leave time for diagnostics and a
checkpoint. On timeout, inspect `mutmut-part-*` and rerun failed jobs on the
same run to resume completed checks while the seven-day artifacts and cache
are available. A new run starts fresh verdicts. Test mappings are specific to the commit.
Only a complete set of matching mutant names and counts produces the
30-day `mutation-reports-py` artifact and a single combined ratchet check.

The JS scope includes the dashboard, `sw.js` and `worker/src/`. The Worker
suite uses Stryker's Node environment to preserve per-test coverage.
Before diff-cover, `make ci-diff-coverage` checks for changed production
sources missing from LCOV or the Python XML report. It excludes vendor files.
The mutmut score counts killed, surviving and untested mutants in the
denominator. Timeouts are reported separately. Both ratchets store and compare
percentages to two decimal places.

The scheduled Codex cloud task checks completed scheduled runs on `main`.
It investigates failed jobs first, including timeouts and missing reports.
On success it checks Stryker JSON and mutmut results for meaningful gaps in
changed code. A skipped empty scope needs no repair.
Keep the runner read-only and restore only incremental state. A previous
week's report must never count as a fresh result.

Verify a proposed test against the original and the mutant. Open at most one
PR on `codex/mutation-<run-id>` per run, including reruns. The cloud task
can automatically merge focused tests and low-risk runner repairs after
targeted mutation testing, CI and automated review pass on the verified
revision. Respect branch protections, holds and unresolved findings.
Keep assertions, mutation scope, score floors and gates intact. Report
suspected production defects and equivalent mutants for review.
Use the existing agent merge workflow for eligible PRs.

**Verified smoke runs (2026-07-25, this machine):**

- `TZ=UTC npx stryker run --mutate js/utils/host.js` → 62 mutants, **91.94%**
  (43 killed, 14 timeout, 5 survived), 3m05s cold, 44s incremental re-run,
  exit 0.
- `venv/bin/mutmut run 'scripts.utils.security_utils.*'` → 20 mutants,
  **19 killed / 1 survived (95%)**, 2.5s (after a one-time ~60s stats
  collection), exit 0. The survivor (`x_scrub_secrets__mutmut_20`) replaces
  the `"***"` literal in the `quote_plus` line — effectively equivalent for
  secrets without spaces (where `quote == quote_plus`), i.e. a real assertion
  gap the tests don't pin down.

**Gotchas learned during implementation** (each cost a failed run):

- npm `overrides.minimatch: ^3.1.2` broke Stryker's ESM `import { minimatch }`
  (v3 has no named export) — scoped exception added:
  `overrides["@stryker-mutator/core"].minimatch: ~10.2.4`.
- Stryker `coverageAnalysis: 'perTest'` requires tests to run under Stryker's
  wrapped `testEnvironment`. Six redundant `@jest-environment jsdom` docblocks
  were removed (`jsdom` is already the default in `package.json`), and the two
  `@jest-environment node` suites (`coreMountainFill.test.js`,
  `worker/index.test.js`) plus raw-source `cursor_init_timing.test.js` (which
  reads `js/cursor-init.js` with `fs.readFileSync` and breaks under Stryker
  instrumentation) are excluded via `jest.config.testPathIgnorePatterns` in
  `stryker.config.mjs`. Guarded by
  `tests/python/test_mutation_testing_workflow.py` (fails on new unignored
  `@jest-environment` docblocks).
- Whole-file diff scoping expanded active 7-day JS diffs (40–52 files) to
  24k–28k mutants and hit the 120-minute timeout under `'off'`.
  `scripts/agents/mutation_diff_scope.py` emits Stryker `file.js:start-end` hunks from
  `git diff -U0` (24,702 → 3,171 mutants on the same window; `perTest` runs
  ~1.3 tests/mutant vs the full suite).
- Stryker's sandbox dry run used to flake on
  `tests/js/transactions/terminal_core.test.js:400` (a
  `requestAnimationFrame`-vs-`setTimeout(0)` race that resolved differently
  under sandbox load). Fixed 2026-07-26: the test now awaits its own
  `requestAnimationFrame`, which is deterministic (rAF callbacks run FIFO
  within a frame). The single retry in `make mutate-js` and the workflow is
  kept as belt-and-braces for any future sandbox flake.
- mutmut 3.x needs explicit config: `source_paths = ["scripts"]`, and
  `also_copy` must include `pytest.ini` — otherwise pytest inside `mutants/`
  loses `testpaths` and `pythonpath`. The live scraper probes in
  `scripts/diagnostics/` are excluded from mutation runs. Their offline tests
  live in `tests/python/`. `also_copy` also lists the root
  files/dirs tests read relative to the copied sandbox root (`AGENTS.md`,
  `Makefile`, `package.json`, `.github/`, `data/`, `js/`, `schemas/` — the
  latter two for `test_analysis_math_parity.py` and `test_data_schemas.py`).
  The stats pass also reads HTML entry points, research and thesis documents,
  valuation assumptions, version pins, and agent configuration fixtures.
  Keep those fixture paths in `also_copy` when moving them. The mutation
  sandbox has no need for local agent state.
  A cold local `mutmut` run copies and instruments all of `scripts/` silently
  before running the filtered scope, so the first run can look hung for
  several minutes.
- Four test files patch `os.environ.get` globally; mutmut's trampoline reads
  `MUTANT_UNDER_TEST` through `os.environ.get` at call time and crashes under
  the patch. They are `--ignore`d in `[tool.mutmut]` (tests can't be edited
  for a tooling change); mutants in the modules they cover report as untested.
- mutmut run filters are dotted mutant-name globs
  (`scripts.utils.security_utils.*`), not file paths.
- Scratch dirs (`mutants/`, `reports/`, `.stryker-tmp/`) are gitignored and
  excluded from eslint/markdownlint/black so a local mutation run can't dirty
  the gates.

**Deferred (next steps, in plan order):** seed the ratchet floors from the
first 2–3 weekly runs (floors are per-tool, "don't get worse" on whatever the
run covered — interpret regressions against scope changes before acting);
only then consider stage 3, a PR-blocking diff-scoped check via `--mutate` on
changed files.

**Gap closed:** the diff-coverage gate proves changed lines are _executed_; it
cannot prove tests would _catch a bug_ in them. Mutation testing is the only
metric on Uncle Bob's list that measures assertion strength — the
[Rails playbook](https://blog.codeminer42.com/stop-reading-ai-code-start-measuring-it-a-rails-playbook/)
calls it "the truth detector" and notes AI-written tests can hit 100% line
coverage while asserting nothing important.

- **JS:** StrykerJS. Jest is fully supported, including `--incremental` mode,
  which re-runs mutation only on changed code/tests and caches the rest in
  `reports/stryker-incremental.json`; you can also scope with
  `--mutate <file>:<lines>` ([StrykerJS incremental docs](https://stryker-mutator.io/docs/stryker-js/incremental/)).
- **Python:** mutmut — "remembers work that has been done, so you can work
  incrementally" and re-tests only functions modified since the last run
  ([mutmut docs](https://mutmut.readthedocs.io/en/latest/)).
- **Cost honesty:** a full mutation run multiplies the test-suite runtime by
  the number of mutants (thousands). Do **not** put a full run in `make verify`.
  Suggested staging:
    1. A nightly/weekly scheduled workflow (model on the existing
       `.github/workflows/daily-forex-update.yml` pattern) that runs
       incrementally and posts the kill ratio as a report artifact.
    2. A ratchet file (like the Rails playbook's `quality_thresholds.yml`):
       first run sets the floor; the gate's rule is "don't get worse."
    3. Only consider a PR-blocking check later, diff-scoped via `--mutate` on
       changed files.
- **Where it wires in:** new `make mutate-js` / `make mutate-py` targets +
  one scheduled workflow; a one-line mention in `AGENTS.md`'s command table.

### 3. Dependency-structure checks (moderate value, cheap) — ✅ JS landed; Python skipped with evidence

**Status (2026-07-25):** JS side landed: `.dependency-cruiser.cjs` with three
rules — `no-circular`, `no-cross-page-imports` (AGENTS.md non-negotiable #6),
`not-to-vendor` — all measured **zero violations** on day one (124 modules,
371 dependencies), so no baseline was needed; the gate is purely preventive.
Wired as `make depcheck` (a `make lint` dependency, so it lands in
`make verify`) and as an `always_run` pre-commit hook (so it also runs in the
CI gate `make precommit-fix`). Alias resolution (`@js/` etc.) goes through a
webpack-config stub, `.dependency-cruiser.webpack.cjs` — deliberately not
`options.tsConfig`, which makes dependency-cruiser look for a typescript <7
compiler (the repo has v7) and print a spurious "missing-typescript-transpiler"
warning every run; keep the stub's aliases in sync with `jsconfig.json` paths.
The original study observed failures for a circular import and a cross-page import.
Python side **deliberately skipped after measuring**: `scripts/` is mostly
namespace packages (no `__init__.py` in `data/`, `twrr/`, `pnl/`, `portfolio/`,
`ratios/`), and grimp (import-linter's graph builder) has no namespace-package
support — the interesting edges (`commands → data`, `twrr → twrr.utils`) are
invisible to it, while among the four real packages there are **zero**
cross-imports, so a contract would gate an empty relation. Unblock condition:
add `__init__.py` to those dirs (a packaging change, not done here), then a
`layers` contract becomes meaningful. `import-linter` was uninstalled again;
nothing was wired in.

**Gap closed:** "dependency structure" is on Uncle Bob's metric list and is the
one with zero coverage in this repo today.

- **JS:** dependency-cruiser. Enforce rules the repo already believes in:
  no circular dependencies, `js/pages/**` must not import across pages
  (mirrors `AGENTS.md` non-negotiable #6, "page-scoped changes must not leak"),
  first-party code must not import `js/vendor/**` except through the import map.
  Source: [sverweij/dependency-cruiser](https://github.com/sverweij/dependency-cruiser).
- **Python:** import-linter `layers` contract over `scripts/` (e.g. `twrr` steps
  may not import from `commands/`). Source:
  [import-linter docs](https://import-linter.readthedocs.io/).
- **Wiring:** a `make depcheck` target added to `make verify`. Start with the
  no-cycles rule only — the Rails playbook author deliberately _skipped_ this
  metric on a small app and documented the skip rather than inventing a number;
  the same honesty applies here. Cycles + page isolation are the two rules that
  map to real pain in this repo.

### 4. Whole-suite coverage floor (trivial, optional) — ✅ implemented

**Status (2026-07-25):** landed. `package.json` `coverageThreshold.global` is
now `{ statements: 85, branches: 70, functions: 85, lines: 85 }` — measured on
landing day at 88.5 / 74.05 / 88.97 / 88.43, so the floor sits ~3-4 points
below reality (headroom for harmless fluctuation; branches has the most slack
because it's the noisiest metric). Verified: suite passes at the floor, and
raising `branches` to 75 makes jest fail with "does not meet global threshold".
The floor only ratchets UP — Testpilot raises it as coverage improves.

`package.json` has `"coverageThreshold": {}` — the only coverage enforcement is
the 90% **diff** gate. A low global floor (e.g. lines/branches at the current
measured value, ratcheted upward by Testpilot) would stop silent whole-suite
erosion that a diff gate can't see. One config stanza; zero runtime cost.

### 5. Acceptance-layer tests in domain language (defer; smallest concrete step only) — ✅ smallest step landed

**Status (2026-07-25):** the cheapest honest step landed as
`tests/python/test_twrr_acceptance.py` — five behaviour-level pytest cases
that chain the real pipeline functions (`step02.apply_split_adjustments` →
`step04.build_holdings` → `step05.compute_cashflows` →
`step06.compute_twrr`) over tiny hand-computable fixtures, with domain-name
tests, Given/When/Then comments, and expected values computed by hand in the
comments (e.g. a deposit of $100 at a flat price contributes a daily factor
of exactly 1.0, so the period TWRR equals the pure price return). Behaviours
pinned: buy-and-hold equals the price return; a deposit is not a return; a
2:1 split doubles the share count without changing the return; a withdrawal
distorts nothing; a zero-price (spin-off/gift) transaction is not an external
cashflow. This is the honest smallest step because the pre-existing step02
tests mock pandas/numpy and assert _calls_, not values — they execute lines
without pinning any number, so these five cases are the first tests that
would fail if the TWRR math actually broke. Coverage delta on
`scripts/twrr/`: `step02_apply_splits.py` 52% → 54% (the mock test already
_executed_ the split loop, so the line delta is only the empty-splits branch
— the value these tests add is assertion, not lines), and
`step04_compute_holdings.py` / `step05_cashflows.py` /
`step06_compute_twrr.py` go from unmeasured (never imported by any test) to
38% / 53% / 48% — the first real coverage of the pipeline core; `utils.py`
stays at 100%. What a fuller ATDD layer would still add later: more
behaviours from §5's list (delisted tickers keeping their last price,
multi-security portfolios, same-day flow conventions), fixtures driven
through the parquet checkpoints instead of in-memory chaining, and — only if
these prove their worth — a Gherkin runner.

Uncle Bob's ATDD-for-agents approach uses two test streams — acceptance and
unit — so the agent "can't just willy-nilly plop code around"
([quoted in the DAE repo](https://github.com/swingerman/disciplined-agentic-engineering)).
This repo has a strong unit stream (~44.5k LOC of tests, per
`docs/frontend/js-typing-strategy.md`) but no acceptance stream.

- **Do not** adopt a Gherkin runner wholesale (jest-cucumber / pytest-bdd) —
  the DAE methodology itself generates a project-specific pipeline instead of
  using stock Cucumber, and this repo's surface (static dashboards + a data
  pipeline) has thin acceptance-test seams.
- **Cheapest honest step:** for the Python TWRR pipeline (`scripts/twrr/`,
  already the `tdd` skill's home turf), write a handful of end-to-end
  pytest cases phrased as behaviours ("a split mid-holding does not change
  TWRR", "delisted tickers keep their last price"), independent of the unit
  tests' structure. That gives the two-stream constraint where the math is.
  Revisit Gherkin only if these prove their worth.

### 6. What _not_ to adopt

- **Do not add a full mutation run or a hard complexity ceiling to
  `make precommit-fix` on day one.** CI parity (`Makefile:84-86`) means every
  new check must run in GitHub Actions; slow or noisy gates there will get
  routed around, not obeyed.
- **Preserve both PR risk assessment and independent behavioral review.**
  `.github/workflows/pr-risk-assessment.yml` routes risk using the base
  branch policy; native Codex Code Review supplies independent findings
  using the Code Review Rules in `AGENTS.md`. Neither replaces CI checks
  or explicit human approval.

### Native Codex PR review setup

1. Connect `ryusoh/fund` to Codex at
   [Code review settings](https://chatgpt.com/codex/cloud/settings/code-review).
2. Prefer automatic review of your own PRs (or follow personal preferences
   with automatic review enabled); use the team scope if collaborators need
   coverage. Avoid all-PR scope unless external contributors also need review.
   Set the review trigger to every push where available.
3. Request `@codex review` on a representative PR and confirm that Codex
   acknowledges it and posts a review.
   Use the same comment to request an additional review on demand.

Routine Dependabot dependency updates can rely on the separate dependency
checks and risk assessment. Prefer author-scoped automatic review to avoid
reviewing bot PRs when possible; verify on the next Dependabot PR because
native settings do not document a Dependabot-specific exclusion. Request
manual review of major upgrades, workflow changes, or suspicious updates.

Native review uses the signed-in ChatGPT/Codex plan, not a GitHub Actions
API secret. Do not substitute an API-key-authenticated Codex Action solely
to spend promotional API credits: that usage is excluded from the
[ChatGPT API credits benefit](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions).
See the [official review setup guide](https://learn.chatgpt.com/docs/third-party/github).

## Gate inventory at the time of the original audit

Mapped against Uncle Bob's metric list from his 2026-04-14 post
([x.com/unclebobmartin/status/2044114698451476492](https://x.com/unclebobmartin/status/2044114698451476492),
as reported by [Codeminer42](https://blog.codeminer42.com/stop-reading-ai-code-start-measuring-it-a-rails-playbook/)):
coverage, dependency structure, cyclomatic complexity, module sizes, mutation
testing.

| Gate (Uncle Bob's list) | This repo today                                                                                                                              | Status           |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ---------------- |
| Unit tests              | Jest (`package.json` → `npm test`, TZ=UTC) + pytest with coverage; `make test-tz` runs the JS suite under UTC± zones                         | ✅ strong        |
| Coverage                | 90% **diff**-coverage gate on both JS and Python + whole-suite floor (stmts/funcs/lines 85, branches 70 — `coverageThreshold`, §4)           | ✅ diff + floor  |
| Acceptance tests (BDD)  | Gherkin still deferred; smallest step landed: `tests/python/test_twrr_acceptance.py` behaviour-level cases (§5)                              | ⚠️ partial       |
| Mutation testing        | Stryker + mutmut, diff-scoped, weekly scheduled non-blocking workflow + ratchet floors (`make mutate-js`/`mutate-py`; §2)                    | ✅ scheduled     |
| Cyclomatic complexity   | ESLint `complexity` error > 20 with `eslint-suppressions.json` baseline + xenon ranks, in `make lint` and pre-commit (§1)                    | ✅ gated         |
| …as a process           | Architect works the suppressions backlog / `radon` list — the metric finds, the agent fixes (`.jules/architect.md`)                          | ✅ metric-driven |
| Module size             | No limits (no `max-lines`)                                                                                                                   | ❌ missing       |
| Dependency structure    | dependency-cruiser: no-circular + no-cross-page-imports + not-to-vendor, via `make depcheck` + pre-commit (§3); Python skipped with evidence | ✅ JS gated      |
| Security/QA             | `bandit` (`make sec`), `npm-audit.yml`, Sentinel persona for error-handling                                                                  | ✅               |
| Spec stage              | `AGENTS.md` + per-subsystem `docs/` + subsystem landmines section; personas must read them before touching an area                           | ✅ partial       |

The following inventory describes the original audit revision. The retired\nJules roles and publication rules below are historical examples.

- `AGENTS.md` — PRs must be "self-evidently correct and approvable at a glance";
  the PR body must paste verification output; the human does a binary
  approve/close and never iterates.
- `Makefile` — `verify` (lint type sec test sync-check thinking-check),
  `precommit-fix` (the CI gate, called from `.github/workflows/ci.yml`),
  `sync-check` (generated-file drift detection — a gate the agent cannot talk
  its way past), `thinking-check` (deterministic stream-of-consciousness scan:
  thinking-out-loud comments + abandoned test bodies over all tracked
  py/js/ts/css — `scripts/agents/check_thinking_comments.py`; AGENTS.md
  non-negotiable #9).
- `.jules/` personas — Typist (strict JSDoc), Testpilot (coverage → 100%),
  Architect (complexity), Sentinel (security/error-handling), Janitor (dead
  code), Bolt (perf). These are, in effect, Uncle Bob's "refactor agent" and
  "architecture-review agent" instantiated as scheduled lanes.
- CI — `web-ci` (runs `make precommit-fix`, rejects empty PRs and bot-commit
  hygiene violations), `diff-coverage`, `commit-lint`, plus PR risk
  assessment and native Codex Code Review.
- Bot PR hygiene — `make bot-pr-check`
  (`python3 -m scripts.agents.check_bot_pr_hygiene`, in `make verify`,
  `precommit-fix`, and a dedicated PR step in `.github/workflows/ci.yml`)
  deterministically fails bot-authored commits in `origin/main..HEAD` that are
  empty, add zero-content placeholder files, remove tests or assertions,
  commit stray bot artifacts (`pr_body.txt`,
  `pr_description.txt`, scratch files), or touch `eslint-suppressions.json`
  from a non-refactor lane or increase suppressions (complexity ratchet
  violation). For Git-detected renames, the check compares the destination
  with the original tests and follows that baseline through later commits.
  Keep pytest and Jest files in their discovery paths and update explicit
  `node --test` commands when moving Node tests.
  Human commits are skipped — interactive agents may legitimately
  rewrite tests on request. The gate is **per-commit, not net-diff**: a
  violation reverted by a later commit still fails (PR #673, 2026-09 — a
  phantom reformat of `eslint-suppressions.json` touched-then-reverted kept
  the PR red). Recovery is to squash the branch into one commit and
  force-push (`git reset --soft $(git merge-base origin/main HEAD) && git
commit && git push --force-with-lease`); the gate's failure output prints
  this recipe.
- Phantom-reformat landmine (fixed 2026-09-13): the pre-commit/lint-staged
  prettier hook only formats **staged** files, so a repo-wide
  `prettier --write .` / `npm run format` used to dirty files the hook had
  never checked — including `eslint-suppressions.json` (2-space eslint JSON
  output vs the repo's 4-space prettier config), which turned any bot's
  format run into an instant Architect-lane violation.
  `eslint-suppressions.json`, `.import_linter_cache/`, and the vendored
  `cal-heatmap.scss` are now in `.prettierignore`, and `snapshots.js` /
  `screenshot.mjs` were brought in line with the pinned prettier, so
  `npx prettier --check .` is clean on main. Bots must still never run
  repo-wide formatters (AGENTS.md non-negotiable #10): format only files you
  touched, and if a gate run dirties unrelated files, revert them — never
  commit the fixer's output wholesale.
- Generated-data validation — `make twrr-validate`
  (`scripts/twrr/step_validate.py`, a step in `twrr-refresh.yaml` between the
  pipeline run and the bot's auto-commit) fails the run when regenerated data
  violates invariants: every held ticker must have a price within the last 7
  days, no ticker's non-null price count may drop vs the committed parquet,
  `delisted_tickers.csv` ∩ current holdings must be empty, and the historical
  series' tail must match the real-time balance within 10%. Motivated by the
  2026-09-02 incident where a flaky yfinance batch returned an all-NaN ANET
  column, silently zeroing the position in every historical series.

## Evidence, claim by claim

**Repo facts** (verified by direct inspection on 2026-07-25, the research day,
**pre-implementation** — several lines below are now historical; the inventory
table above and the per-recommendation status blocks are the living version):

- `AGENTS.md` — two audiences, lanes table, non-negotiables, 90% diff-coverage
  description, PR-proof rules.
- `Makefile:192` — `verify: lint type sec test sync-check`; `Makefile:87-103` —
  `precommit-fix` phases (format → lint-fix → test incl. `test-tz` → precommit).
- `.github/workflows/ci.yml` — web-ci job runs `make precommit-fix`; hard-fails
  on empty PR diffs.
- `.github/workflows/diff-coverage.yml` — `diff-cover --fail-under 90` on both
  `coverage/lcov.info` (JS) and `coverage.xml` (Python); `coverage-exempt` label
  skips it.
- `package.json:88` — `"coverageThreshold": {}` (empty).
- `eslint.config.cjs` — no `complexity`, no `max-lines` rules.
- `pyproject.toml:14-19` — ruff selects `E,F,I,B` only.
- `requirements-dev.txt` — pytest/pytest-cov/diff-cover/ruff/black/mypy/bandit;
  no mutation or complexity tools.
- Repo-wide grep for `stryker|mutmut|cosmic-ray|jest-cucumber|pytest-bdd|
dependency-cruiser|import-linter|radon|xenon` — no tooling hits.
- `.jules/architect.md` — mandate is one function from complexity > 10 to ≤ 10
  per run; `.jules/testpilot.md` — targets 100% coverage, least-covered first.

**External claims:**

- Uncle Bob's metric list (coverage, dependency structure, cyclomatic
  complexity, module sizes, mutation testing) comes from his 2026-04-14 X post,
  [x.com/unclebobmartin/status/2044114698451476492](https://x.com/unclebobmartin/status/2044114698451476492).
  I could not fetch x.com directly; the content is taken from a screenshot and
  discussion in
  [Codeminer42's Rails playbook](https://blog.codeminer42.com/stop-reading-ai-code-start-measuring-it-a-rails-playbook/)
  (2026-04-23), which links the post. **Secondhand but well-corroborated.**
- His O'Reilly live course page (primary source) confirms the discipline set:
  "acceptance testing, unit testing, mutation testing, and code quality
  analysis", with schedule segments for Dependency Checking, TDD with agents,
  and building from a static specification —
  [AI Agents for Clean Code](https://www.oreilly.com/live-events/ai-agents-for-clean-code-with-uncle-bob-martin/0642572376765/).
- The video series exists:
  [Clean AI: Agentic Discipline](https://www.oreilly.com/videos/clean-ai-agentic/9780135968819/)
  (O'Reilly lists episodes 1–3+; the page 403'd on full fetch, so episode
  contents are unverified).
- The two-test-streams rationale is quoted from him via the
  [Disciplined Agentic Engineering repo](https://github.com/swingerman/disciplined-agentic-engineering)
  (secondhand, quoting his empire-2025 writings): "The two different streams of
  tests cause Claude to think much more deeply about the structure of the code."
  And on specs: "Specs will be co-authored by the humans and the AI, but with
  final approval, ferociously defended, by the humans."
- The "Agentic Discipline" research framing (four months of research; testing,
  BDD, coverage, mutation, debugging strategy) is corroborated by
  [Ken Corey's write-up](https://kencorey.com/flippin-bits/your-ai-agent-gets-better-feedback-than-your-engineers)
  (2026-07-15).
- Tool docs cited above: [StrykerJS incremental](https://stryker-mutator.io/docs/stryker-js/incremental/),
  [mutmut](https://mutmut.readthedocs.io/en/latest/),
  [ESLint complexity](https://eslint.org/docs/latest/rules/complexity),
  [dependency-cruiser](https://github.com/sverweij/dependency-cruiser),
  [import-linter](https://import-linter.readthedocs.io/) — all fetched/verified
  this session.

## Open questions / what I couldn't verify

- **The exact 4-agent pipeline** (spec-agent → coding-agent → refactor-agent →
  architecture-review agent, "each stage more formal") as described in the
  research prompt: I found **no primary source** for that specific four-agent
  decomposition. The O'Reilly course page lists disciplines, not an agent
  pipeline; the DAE repo describes an 8-checkpoint methodology _inspired_ by
  Uncle Bob but is a third party's synthesis. Treat the 4-agent pipeline as
  **secondhand reporting** until the Clean AI video series (paywalled) or an
  Uncle Bob post confirming it is found. The recommendations above do not depend
  on it — they rest on the verified metric list and course disciplines.
- **The exact wording of the 2026-04-14 X post** — x.com is not fetchable
  without auth; wording here is paraphrased from the Codeminer42 screenshot
  description.
- **Clean AI: Agentic Discipline episode contents** — the O'Reilly page returns
  403 to non-authenticated fetches; only its existence and episode count were
  confirmed.
- **StrykerJS on this repo specifically** — the docs confirm jest support
  (including incremental mode's "Full" test reporting tier), but I did not run
  it; the jsdom + babel-jest + import-map setup may need config work (the
  `moduleNameMapper` vendor mocks in particular). Expect a setup session before
  the first kill ratio is trustworthy.
- **Whether automated behavioral review helps or merely adds noise**
  — out of scope for the original audit; worth a separate look at whether
  Codex review findings correlate with post-merge fixes.
