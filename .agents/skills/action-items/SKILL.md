---
name: action-items
description: Turn a findings/analysis doc into complete, anchor-verified work orders ready for implementation without guesswork. Use when the user asks to compile, distill, or convert findings/recommendations into action items for later implementation.
argument-hint: '[path/to/findings.md]'
---

# Action items

Convert the improvements in **{{args}}** (or the findings doc from this
conversation) into work orders in the open findings document. For a closed
study or living guide, start a separate plan. Prepare it for
`/implement-action-items`.

## Verify every anchor and design every item up front

- Read every target file right now and confirm every `Find` string, path, and
  snippet against current file contents — spend authoring tokens up front so
  the implementer pastes instead of searching or guessing.
- **You are the design authority — never punt design work to `[skip]`.** When
  an item requires new modules, architectural refactors, canvas/renderer
  geometry, or new test suites, fully design it right here (module boundaries,
  exported signatures, data contracts, rendering/algorithm details, edge cases,
  and test assertions) and tag it `[design]`. Reserve `[skip]` strictly for
  items that are genuinely blocked on external credentials, unresolved human
  product decisions, or intentionally deferred out of scope.

## Format

Use a dedicated plan section. Keep living guides and closed studies as references.
For reviewed research plans follow `docs/agents/parallel-work.md` and put
`**Plan state:** Active` on its own line before the first order. Leave
unreviewed proposals inactive. Write the action-items section as follows.

1. **Preamble for the implementer:** sequential by default, independent worktrees for concurrent writers; `Find` strings
   are unique anchors (report mismatches rather than improvising); line
   numbers may drift; exact format/lint commands; `data/` is pipeline output;
   have workers hand off locally. The coordinator updates each order's
   `- **Status:**` line, verifies the integrated diff and follows
   `/implement-action-items` and `AGENTS.md` for review PR delivery.
   Honor explicit local-only requests.
2. **Numbered work orders**, ranked by impact, each tagged:
    - `[trivial]` — markup, attribute, or deletion only (include paste-ready
      snippets)
    - `[low]` — small, localized logic change with verified anchor and tests
    - `[design]` — new module, complex renderer, or architectural refactor,
      fully specified inline (contracts, algorithms, DOM/data shapes, helper
      decomposition keeping every JS function at ESLint `complexity ≤ 20`, and
      test cases) so implementation needs no further design work
    - `[visual]` — requires human visual review afterward (`make screenshot`)
    - `[skip]` — blocked on external input / unresolved human decision /
      explicitly deferred out of scope (never used to punt design work)

    Each executable order specifies **Status** (`Pending`), **File**, **Find**
    (exact unique anchor), **Change** (complete spec or paste-ready snippet),
    **Verify** (one final scoped command, such as `make test-py FILE=<test>`).
    Put the other language checks in the preamble. Include a one-line
    **Guardrail** for each verified trap (fallback
    path, execution order, `sync_configs.ensure_structure` schema preservation
    when adding fields to `data/analysis/<SYM>.json`, hidden measurement, or
    data-unit quirk).

## Machine-readable work orders

Use a heading `### Work Order 1: Title [low]` and separate Markdown bullets
`- **Status:** Pending`, `- **Files:**`, `- **Find:**`, `- **Change:**`, `- **Accept:**` and `- **Verify:**`.
For critical behavior, name pre-existing acceptance tests under
`- **Protected:**` outside Files. Include them in Verify. If the oracle needs
to change, review that change separately before registering the implementation.
State observable outcomes under Accept for each caller. For a CLI with a
callable API, specify what the function returns or raises separately from the
process exit status and the output allowed on stdout and stderr. Include
a failure check with fallback data present when callers parse stdout.
Use one exact argument vector in
Verify for the final check, without pipes or chaining. Keep additional
checks in the preamble. Include a failure case that discriminates the
old behavior from the requested behavior. List
repository-relative paths separated by commas, including tests and generated
outputs owned by this order. Use `- **Depends:** 1, 2` for prerequisites and
omit the field for independent work. Order numbers are unique positive integers.
Keep the status document with the integrator. After formatting, compare the
parsed order count, write scopes, protected paths and dependencies with the
plan before dispatch. See `docs/agents/parallel-work.md`.

## Finish

Format the doc with Prettier and report where the work orders live, calling out
any `[visual]` items needing human review and any genuinely blocked `[skip]`
items.
