---
name: research
description: Investigate a question against primary sources and write a cited Markdown findings doc. Use when the user asks you to research, investigate, or gather authoritative background on a topic.
---

# Research

Investigate a question thoroughly against **primary sources** and capture the
findings as a single cited Markdown file, so the answer is durable and
re-checkable instead of living only in chat.

For an investment thesis, valuation audit or alpha blind spot, follow
`deep-research` and the independent underwriting steps in `thesis-update`.
Use the ticker dossier and keep a research-only request read-only with
respect to live forecasts.

## Run it in the background

Delegate the investigation to a background subagent so you can keep working
while it runs. Give it the question, the primary sources to prefer, and the
output location decided below.

## Investigate

- Consult **official documentation, source code, specifications, and first-party
  APIs**, tracing every claim to its authoritative origin rather than to
  secondary write-ups.
- For this repo's own subsystems, the primary source is the code under `js/` /
  `scripts/` plus the governing doc under `docs/` (AGENTS.md maps them).

## Document

Fold follow-up findings into the existing evaluation when the question is
the same. Date new observations and preserve earlier results. Omit names and
links for repositories used only as inspiration. Keep factual citations and
required attribution.

Compile findings into **one Markdown file** with a source citation for each
claim (URL, file path, or spec section). Structure: the question, the answer,
then claim-by-claim evidence with citations, and an explicit "open questions /
what I couldn't verify" section. For dense quantitative findings or structural
diagrams, optionally invoke `/research-visuals` (writes IEEE-standard PNGs under
`docs/research/visuals/`, keeping tables native Markdown).

## Store

Save following this repo's two-tier convention:

- **Point-in-time findings, proposals, and action-item plans:** save under
  `docs/research/<topic>.md` so top-level `docs/` stays reserved for lean
  living subsystem specs and operational runbooks.
- **Durable subsystem knowledge:** if a finding extends an existing subsystem
  runbook, update it in place. Put new guides in the appropriate
  `docs/<category>/<topic>.md` and link them in `docs/README.md`.
  Preserve dated findings. Follow the document lifecycle in that index.
  Research is reference material until explicitly designated an active plan.

If the user asks for ranked action items, put them in a section of the same
findings doc (e.g. `## Action items`) rather than spawning a second file. Only
create a separate action-item doc if explicitly requested, and consolidate it
back into the primary findings doc once implementation is complete. For
throwaway investigation that doesn't belong in version control, use the session
scratchpad instead.

## Verify

Before reporting completion, run `make precommit-fix` on the final worktree.
Scoped Markdownlint and Prettier checks are useful during editing but are not a
substitute for the CI gate: they omit pre-commit hooks such as
`trailing-whitespace`. If the full gate was not run, say so explicitly rather
than presenting scoped checks as complete verification.

## Output constraints

- Quote verbatim source language sparingly — **max ~125 characters** per quote,
  in quotation marks; paraphrase otherwise.
- Respect open-source licenses; don't reproduce whole files or long passages.
- Report what you found and what you couldn't verify — no legal interpretation,
  no filling gaps with plausible-sounding guesses.
