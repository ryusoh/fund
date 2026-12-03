---
name: consolidate-docs
description: Audit and consolidate repo Markdown docs — extract concise living specs under docs/, archive point-in-time findings and completed work orders to docs/research/, retire obsolete wrappers, update all cross-references and build ignores, and verify gates. Use when docs feel scattered, duplicated, or drifted from live code.
argument-hint: "[optional scope, e.g. 'valuation' or 'all']"
---

# Consolidate Docs (`/consolidate-docs`)

Keep `docs/` crisp under the repository's two-tier documentation structure:

- **`docs/` (top-level):** Lean living subsystem specs, operational runbooks,
  templates, and active `in progress` handoff docs.
- **`docs/research/`:** Point-in-time investigation findings, proposals,
  rejected issues, superseded design docs, and completed work-order history.

Optional scope from user: `{{args}}`.

## 1. Fast single-pass inventory

Run one in-memory Python scan over `git ls-files` instead of spawning per-file
`git grep` loops (keeps the audit `<1s`):

```bash
python3 -c '
import glob, os, subprocess
paths = sorted(glob.glob("docs/*.md") + glob.glob("docs/research/*.md"))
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

If `{{args}}` narrows the scope (e.g. a subsystem or directory), focus on the
matching cluster; otherwise audit all top-level `docs/*.md` files.

## 2. Classify into the two-tier architecture

1. **Keep at top-level `docs/`:** Focused living runbooks, schemas, templates,
   and active `in progress` handoffs.
2. **Extract / refresh a living spec:** When live behavior is split across
   stale drafts and large design/WO docs, write or update one concise canonical
   spec under `docs/` (`<topic>.md`). **Always verify live CLI commands, flags,
   exported symbol names, and constants directly against source code (`js/`,
   `scripts/`, `Makefile`)** — never copy draft commands or DOM layouts from
   design docs without checking the implementation.
3. **Archive to `docs/research/`:** Point-in-time investigations
   (`The question` / `Method`), rejected proposals, superseded designs, and
   completed work-order docs. Add or update a 2–3 line blockquote right below
   the `#` title linking to the canonical `../<spec>.md`.
4. **Retire (delete):** Shipped scratchpads marked deletable and legacy
   pre-skill prompt wrappers, after folding any durable invariants (e.g., CLI
   entry points, universe pruning, ownership rules) into a canonical spec or
   skill.

Present the classification table and confirm with the user before moving or
deleting files unless they already asked to execute directly.

## 3. Move, rewrite, and update every reference

- Use plain `mv` and `rm` (not `git mv` / `git rm`) when leaving changes unstaged
  for user review.
- Grep repo-wide for every moved or deleted filename (`git grep -n -E '<pat>'`),
  explicitly checking:
    - Build and lint configs (`.prettierignore`, `Makefile`, `.github/workflows/`)
    - Agent & design docs (`AGENTS.md`, `DESIGN.md`, `.agents/skills/*/SKILL.md`)
    - Active top-level `docs/*.md` and `tests/`
- Keep `docs/research/cursor-performance.md` listed in `.prettierignore` and
  `Makefile` (`PRETTIER_FILE_LIST`) so Prettier never corrupts its TeX
  subscripts.
- Run `venv/bin/python scripts/sync_commands.py` after any edit under
  `.agents/skills/` so `.claude/commands/` stays fresh.

## 4. Format and verify gates

- Format **only** created/edited Markdown files (never run repo-wide Prettier,
  and never pass `.prettierignore`-excluded TeX docs to Prettier):
    - `venv/bin/python -m scripts.agents.check_md_boxes --fix <files>`
    - `venv/bin/python -m scripts.agents.check_md_latex --fix <files>` (keep
      inline `$...$` math outside `**bold**` spans)
    - `npx prettier --write <files>`
    - `npx markdownlint-cli2 --fix <files>`
- Run targeted checks first:
    - `make sync-check`
    - `make design-check` (if `DESIGN.md` changed)
    - `venv/bin/pytest tests/python/test_doc_tool_references.py tests/python/test_skills.py -q`
- Run the full CI gate solo: `make precommit-fix` (confirm both Jest and Pytest
  pass).
- Check `git status --short` and list every added, modified, and deleted file
  before asking the user for commit acknowledgement.
