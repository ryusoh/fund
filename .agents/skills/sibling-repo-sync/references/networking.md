# networking

JS + Python; no `.pre-commit-config.yaml`. CI gate:
`make precommit` (on macOS: `make precommit-docker`, because raw-socket
tests fail on host; host `make test-py`/`lint`/`thinking-check` need
`PY=/Users/lz/dev/.venv/bin/python3` when system `python3` lacks
`pytest`/`xenon`; on host `make fmt-check` runs `prettier --check .` and
trips on `.mypy_cache/` once mypy has run, so invoke
`lint thinking-check bot-pr-check type test test-py sync-check` directly when
skipping Docker). `precommit-docker` exits 0 amid noisy logs — judge by
exit code; the image build reuses cached apt/pip/npm layers (it no longer
copies the source tree — the run bind-mounts it over /app), so only
dependency-manifest changes pay a multi-minute rebuild, and the gate run
itself takes a few minutes. `Dockerfile.precommit` installs
`requirements-dev.txt` + `npm ci`. `AGENTS.md` #6 restricts unrequested
dep/config edits (#5 pins jest v29); covers `adblock/` (no `gov_bypass/`).
No stylelint or `markdownlint-cli2` (Prettier via `make fmt-check` covers
CSS/MD; unanchored `research/` in `.prettierignore` also ignores
`.agents/skills/research/`). `tools/__tests__/test_doc_tool_references.py`
validates cited `tools/*.py`/`bin/*` paths and `test_docs_naming.py` enforces
kebab-case `docs/*.md`; `make docs-check` (`tools/doc_structure.py`, wired
into `lint`) audits structure, naming, and links across living docs, with
root `research/` courseware Markdown excluded from the link contract.
`ci.yml` already rejects empty PRs. `ship` uses
`<primary-branch>`/`<branch_name>` placeholders and asks before push.
Generated outputs: `coverage/`, `adblock/dist/`, `nas_proxy/out/`,
`.claude/commands/`, command logs. No `.agents/hooks.json` (hooks live in
`.agents/settings.json`), `xenon` excludes `tools/`, and `tools/` lacks
`__init__.py` (`mypy --explicit-package-bases` required). No HTML entrypoints,
no `visual-ui.md`, and single-agent `research-agent` (local courseware
search).
