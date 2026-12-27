---
name: sibling-repo-sync
description: Propagate a tooling/gate improvement from this repo to the sibling repos (ryusoh.github.io, anki, networking) — adapt, don't copy
argument-hint: "[what to sync, e.g. 'the complexity gate' or 'depcheck']"
---

## Choose targets once

For automatic runs, use the verified task diff and known stacks first. Skip
application logic, research, cosmetic edits, generated output and repo-specific
fixes. Respect local-only requests, read-only work and approval requirements.
Manual runs use the requested scope. Never forward an incoming sync.

Read only matching profiles under `.agents/skills/sibling-repo-sync/references/`
in the source checkout, then verify the live target's AGENTS.md and Makefile.

- `anki.md` covers JS and Python addons.
- `networking.md` covers JS and Python services.
- `ryusoh.github.io.md` covers the static JS site and Python tooling.

Skip equivalent implementations and targets without a matching workflow.
For example, a shared skill fix can apply to all three while a Python package
gate needs a matching package layout. Stop if none qualify.

## Shared sibling traits vs. fund-only quirks

- **All three siblings** generate `.claude/{commands,rules,settings.json}`
  from `.agents/` via `tools/sync_commands.py` (no `.claude/agents/` in any
  sibling today) with a naive `content.split("---", 2)` parser for skills — omit
  `---` horizontal rules in skill bodies (anki also expects single-line
  `description`/`argument-hint` frontmatter). All four repos enforce
  `AGENTS.md <= 10,000` bytes in their doc-tool reference tests (fund:
  `<= 20,000` bytes) AND run `validate_harness` (`tools/validate_harness.py` in
  siblings; `scripts/agents/validate_harness.py` in fund) inside
  `make sync-check` to enforce a combined `AGENTS.md` + `.agents/rules/*.md`
  cap of `16,384` bytes, skill frontmatter/`{{args}}`, script/module refs, and
  optional `.agents/hooks.json` schema.
- **Fund-only (absent in all siblings):** `.husky/pre-push`
  fast-forward/deletion guard, `.github/workflows/commit-lint.yml` +
  `scripts/agents/check_commit_message.py` (keep commit-title guidance generic
  per target `AGENTS.md`). Jules routines and `bot-pr-rescue` are retired
  across all four repos.
- **Lint targets must never include gitignored cache dirs** (`.agents/state/`
  holds sibling-repo sync copies; a gate that globs them lints another repo's
  files). Current protections: fund — `.markdownlint-cli2.jsonc` with
  `gitignore: true` (CLI2 does not read `.markdownlintignore`), plus
  `.agents/state/**` in `eslint.config.cjs`/`.stylelintignore`; ryusoh.github.io
  — CLI-glob `"#.agents/state/**"`, same eslint ignore, `.agents/state/` in
  `.prettierignore`; anki — all md tools take `git ls-files` lists and prettier
  runs with `--ignore-path .gitignore`; networking — no md linter, but
  `.prettierignore` lists caches without `.agents/` (no state dir today).
  When adding a gate to any repo, prefer gitignore-aware targeting or an
  explicit ignore entry for `.agents/state/`. Staging dirs themselves
  (`sibling-sync`, `sibling-consolidate-sync`) must be deleted when a run
  finishes; fund's `make prune-sync-caches` prunes stale ones across all four
  checkouts.
- This skill exists in all four repos with perspective flipped to the home
  repo; adapt skill changes only for selected targets in the originating run.
- **`research-visuals` (all 4 repos):** IEEE-default HTML/SVG renderer lives
  solely at `~/dev/fund/scripts/browser/render_research_visual.mjs` (no `playwright`
  devDep in any sibling); all three siblings call it locally for interactive
  doc figures.

## Process

Delegate one subagent per selected sibling (mark the assignment as an incoming sync) to research, edit, and run scoped fast
checks in parallel, **but serialize `npm install` / uncached `npx` calls
(shared `~/.npm` cache lock) and the final full-repo CI-parity gate (one repo
at a time) to avoid cache-lock hangs and CPU oversubscription on the shared
host**. When installing npm devDependencies, pass `--prefer-offline --no-audit
--no-fund` with a bounded timeout. Brief each with:

1. **Reference implementation:** concrete files in `~/dev/fund` carrying the
   pattern (config, Makefile target, hook, doc).
2. **Adapt to the target:** measure rules/ceilings against the target's own
   structure and `AGENTS.md` — drop decorative rules that match nothing it
   cares about, and enable checks that fit (e.g. `no-cross-page-imports`
   dropped where no `js/pages/` exists; Python import-linter enabled in `anki`
   where real packages exist).
3. **Wire into the real CI gate:** read `.github/workflows`, `Makefile`, and
   `.pre-commit-config.yaml` first so the check runs in the actual CI path.
4. **Baselines and ratchets:** for legacy violations, pair error severity with
   a shrink-only baseline (ESLint bulk suppressions model); zero violations
   ships baseline-free.
5. **Probe protocol:** for new gates, use an isolated probe, confirm failure,
   remove only the probe and confirm success. Preserve existing edits.
6. **Dependency-cruiser alias proof:** wire aliases via a webpack-config stub
   (avoids TS v7's `missing-typescript-transpiler` warning on
   `options.tsConfig`; `enhancedResolveOptions` rejects alias keys). Prove
   resolution by comparing `"N modules, M dependencies"` with and without
   aliases — identical dependency counts and no inflated external-node count.
   Skip stubs when a repo has no aliases.
7. **Python import-linter:** `grimp` lacks PEP 420 namespace-package support,
   so check `__init__.py` and edge visibility first; if invisible, document
   the skip with measurements and unblock criteria. Invoke via the click entry
   point (`python -m importlinter.cli` silently no-ops) and gitignore/delete
   `.grimp_cache/`.
8. **Finish per repo:** iterate with scoped checks, then run the full
   CI-parity gate once at the end sequentially across repos after parallel
   scoped edits finish (for docs-only changes in `networking`, decide whether the
   10-min container run is warranted first). Format new config files, update the repo's `AGENTS.md` and gate docs, leave changes
   uncommitted for the coordinator, and report: violation counts, resolution proof, files changed,
   probe exit codes, gate result, and evidenced skip decisions.

## After the sync & resilience

- Update the sibling profiles in references/ with any newly discovered drift; keep
  repo-specific docs inside each sibling repo.
- Because each subagent is isolated to its own repo, if a provider error kills
  parallel workers mid-flight, resume each failed worker to audit `git status`
  / `git log` and continue. Any parallel work touching `~/dev/fund` follows
  AGENTS.md "Shared checkout".
