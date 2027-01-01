---
name: consolidate-docs
description: Audit and consolidate repo Markdown docs — keep the curated docs/README.md index and living category guides current, archive point-in-time findings and completed work orders to docs/research/, move docs with deterministic reference rewriting, enforce naming and links, and verify gates. Use when docs feel scattered, duplicated, or drifted from live code.
argument-hint: "[optional scope, e.g. 'valuation' or 'all']"
---

# Consolidate Docs (`/consolidate-docs`)

Keep `docs/` navigable, canonical, and mechanically checked. `docs/README.md` is
the curated documentation hub: every top-level living doc and every living doc
under a category directory must be linked there. Historical material does not
need index coverage.

Optional scope from user: `{{args}}`.

## 1. Audit the current structure

Run the deterministic audit before editing:

```bash
make docs-check
python3 -m scripts.agents.doc_structure audit
```

Review the active research orders, routing gaps and remaining instruction budget.
Follow the lifecycle in `docs/README.md`. The check validates approved categories and top-level docs, lowercase kebab-case
filenames, README coverage, repo-local Markdown links, and literal `docs/*.md`
references in living and agent-facing documentation. Prose filenames use
lowercase kebab-case; `README.md` and thesis ticker/evidence files are the only
exceptions. External HTTP URLs and historical research prose are not treated as
live path contracts, but their relative Markdown links must still resolve.

For content inventory, run one in-memory Python scan over `git ls-files` instead
of spawning per-file `git grep` loops:

```bash
python3 -c '
import glob, os, subprocess
paths = sorted(glob.glob("docs/**/*.md", recursive=True))
tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.splitlines()
corpus = {}
for t in tracked:
    if t.endswith((".md", ".py", ".js", ".mjs", ".yml", ".yaml", ".json", "Makefile", ".prettierignore")) and not t.startswith("data/"):
        try:
            with open(t, errors="ignore") as f:
                corpus[t] = f.read()
        except OSError:
            pass
for p in paths:
    with open(p) as f:
        lines = f.readlines()
    title = next((l.strip() for l in lines if l.startswith("#")), "")
    meta = [l.strip() for l in lines[:18] if any(k in l.lower() for k in ["status", "superseded", "moved", "date:", "working doc", "findings", "executed", "in-progress", "canonical", "all slices shipped"])]
    bn = os.path.basename(p)
    refs = [t for t, txt in corpus.items() if t != p and bn in txt]
    print(f"{p:56} | {os.path.getsize(p)//1024:3d}KB | {len(refs):2d} refs | {title[:60]}")
    if meta:
        print(f"    META: {meta[0][:100]}")
'
```

If `{{args}}` narrows the scope, focus on the matching cluster; otherwise audit
the complete tree.

## 2. Classify by lifetime and audience

Use the existing structure rather than promoting every detailed guide to the
top level:

- **Top-level `docs/`:** The curated hub and approved cross-cutting
  references listed in `docs/README.md`. Use the index to identify what
  each reference owns.
- **`docs/ui/`:** User-interface behavior, rendering contracts, and visual
  subsystem details.
- **`docs/data/`:** Data acquisition, transformation, valuation, and filings
  pipelines.
- **`docs/frontend/`:** Frontend architecture and cross-page implementation
  contracts that are not UI rendering details.
- **`docs/operations/`:** Deployment, repository synchronization, security, and
  operational runbooks.
- **`docs/agents/`:** Agent workflows, command generation, and quality gates.
- **`docs/thesis/`:** Investment theses and their evidence.
- **`docs/research/`:** Point-in-time investigations, proposals, rejected or
  superseded designs, and completed work-order history.

Before shortening a reference, map each section to what stays, what moves
and what is obsolete or duplicated. Keep canonical material in place.
For example, a formula belongs in the specification that defines it even
when the study comparing alternatives lives in `docs/research/`. Check
removed headings against the diff, link to relocated material and verify
that useful diagrams and invariants remain accessible.

Extract or refresh one concise canonical living guide when behavior is split
across stale drafts and large design documents. Verify live CLI commands, flags,
exported symbols, and constants directly against source code; never copy draft
commands or DOM layouts without checking the implementation. When archiving,
add a short blockquote below the title linking to the canonical living guide.
Delete shipped scratchpads only after preserving durable invariants elsewhere.
When a run stages sibling-repo checkouts under
`.agents/state/sibling-consolidate-sync/` for diffing or probing, delete
that staging dir when the run finishes — the copies are regenerable, and
whole-repo linters and formatters must never see them (see the
sibling-repo-sync skill's cache-lint note). Stale leftovers across all four
checkouts are pruned by `make prune-sync-caches`.

Present the classification table and confirm with the user before moving or
deleting files unless they already asked to execute directly.

## 3. Move with deterministic reference rewriting

Do not hand-edit references one file at a time. Preview each move, review the
reported files, then apply it:

```bash
venv/bin/python -m scripts.agents.doc_structure move OLD_PATH NEW_PATH
venv/bin/python -m scripts.agents.doc_structure move OLD_PATH NEW_PATH --apply
```

Use full repository-relative paths, with sources and destinations under the
approved documentation categories. Start with a tracked source. The utility moves it without staging,
rewrites tracked text references and relative Markdown links, handles legacy
root aliases and unique basenames, and rebases links inside the moved guide.
Review ambiguous names and untracked drafts separately. The utility skips
generated mirrors. Regenerate them from canonical sources after the move.
For deletions, use plain `rm`, deliberately preserve durable content, then run
`make docs-check` and inspect every reported stale reference.

Update `docs/README.md` whenever living documentation is added, moved, renamed,
or retired. Keep `docs/research/cursor-performance.md` in `.prettierignore` and
`Makefile` (`PRETTIER_FILE_LIST`) so Prettier never corrupts its TeX subscripts.
Run `python3 scripts/sync_commands.py` after canonical skill edits so generated
`.claude/commands/` files stay fresh.

## 4. Verify the complete contract

Format only created/edited Markdown files (never run repo-wide Prettier, and
never pass `.prettierignore`-excluded TeX docs to Prettier):

```bash
venv/bin/python -m scripts.agents.check_md_boxes --fix <files>
venv/bin/python -m scripts.agents.check_md_latex --fix <files>
npx prettier --write <files>
npx markdownlint-cli2 --fix <files>
```

Run focused checks first, including utility tests whenever its behavior changed:

```bash
make docs-check
make sync-check
make test-py FILE=tests/python/test_doc_structure.py COV=scripts/agents/doc_structure.py
make test-py FILE=tests/python/test_doc_tool_references.py
make test-py FILE=tests/python/test_skills.py
make design-check
```

`make design-check` is required only when `DESIGN.md` changed. Run the full CI
gate solo with `make precommit-fix`, confirm both Jest and Pytest pass, then
inspect `git diff --check`, `git status --short`, and the complete diff. List
all added, modified, renamed, and deleted files when handing work back; leave
commits to the user unless explicitly authorized.
