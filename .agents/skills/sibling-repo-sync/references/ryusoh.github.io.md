# ryusoh.github.io

JS-only static site (plain `<script>`, no ES
modules, no Python data pipeline); Python tooling lives under
`tools/sync_commands.py` + `tools/__tests__/` (pytest via
`/Users/lz/dev/.venv`, wired into a pre-push hook `pytest -q || [ $? -eq 5 ]`,
unwired in Makefile; mypy requires `--explicit-package-bases` on `tools/`
because `tools/` lacks `__init__.py` and collides with legacy
`scripts/sync_commands.py`; no `pyproject.toml` or black hook, so
`ruff format` defaults to 88-col). Default branch:
**`master`**. CI gate: `make precommit-fix` (runs `.pre-commit-config.yaml`
hooks with `--hook-stage manual` while CI runs the default `pre-commit` stage,
so local hooks need `stages: [pre-commit, manual]`; also runs `sync-check`,
`bot-pr-check`, Jest+coverage, and `git add -u` — use `make gate`, which
includes `design-check`, `sync-pages-check`, and `thinking-check`, while
iterating or with dirty trees; `.pre-commit-config.yaml` includes
`design-md-lint` for `DESIGN.md`). `lint-js` uses `--max-warnings=0`;
prettier runs via `./scripts/run-npx.sh prettier` (under `npm@12`,
`git commit` from an agent PTY needs `< /dev/null` so the `prettier@3.8.1`
hook does not stall on open stdin). `tests/js/doc-tool-references.test.js`
verifies bare `scripts/`/`tools/`/`bin/` paths in `AGENTS.md` and skills, so
prefix cross-repo paths with `~/dev/<repo>/`. `package-lock.json` is
authoritative (`pnpm-lock.yaml` drifts out-of-band). `make docs-check`
(`tools/doc_structure.py`, wired into `lint`) audits the two-tier docs
layout, kebab-case names, and repo-local Markdown links; after editing
`.agents/skills/`, regenerate `.claude/commands/` with the repo's own
`python3 tools/sync_commands.py` — hand-copied or cross-repo-staged
generated files drift (its formatter canonicalizes them, and `sync-check`
fails on the difference). Its `ship` skill is a
single `master` flow (`make check` + `make test`, asks before push). No
screenshot/smoke/serve targets. `tools/__tests__/test_mobile_invariants.py`
guards `viewport-fit=cover` and `/assets/fonts/syne-latin.woff2` preload
across `index.html`, `about/index.html`,
`scripts/templates/portfolio-shell.html`, and `p1`–`p6/index.html` (generated
via `make sync-pages`).
