# Filings adapter — operational guide

How to drive the SEC filings stack (`scripts/filings/`, Apache-2.0 — see its
`PROVENANCE.md`) from this repo.
Design/evaluation context: `docs/research/external-filings-agent-evaluation.md`;
first appliance-test results: `docs/research/tickers/aehr-initial-thesis.md` (§Filings-layer
evaluation, 2026-10-12).

## Invocation

Always use the module form — the direct script path fails with
`ModuleNotFoundError: No module named 'scripts'`:

```bash
venv/bin/python -m scripts.analysis.filings_adapter {ingest,list,sections,read,export-manifest,verify,candidates} --ticker <T>
```

`read` requires a section ref as well as the filing document:
`venv/bin/python -m scripts.analysis.filings_adapter read --ticker <T> --ref <section-ref> --doc <document>`.

`sections` defaults to the first 25 items; filter or expand with `--filter "<keyword>"`, `--limit N`, or `--all`:
`venv/bin/python -m scripts.analysis.filings_adapter sections --ticker <T> --doc <document> --filter "<keyword>"` (or `--all`).

## Workspace resolution

`filings_adapter.resolve_workspace` (`scripts/analysis/filings_adapter.py:29`):

1. `--workspace <dir>` CLI override
2. `FILINGS_WORKSPACE` env var
3. `~/.cache/filings` (default)

The workspace is **not** in the repo; ingested filings live under
`<workspace>/portfolio/<TICKER>/filings/fil_<accession>/` and are machine-generated
(don't hand-edit, same rule as `data/`).

## Ingesting a new ticker

`list --ticker <T>` fails with `Financial Document Tools do not have this company`
until the ticker is ingested. Ingestion downloads the latest filing per form from
SEC EDGAR and registers the company:

```bash
SEC_USER_AGENT="Your Name contact@example.com" \
    venv/bin/python -m scripts.analysis.filings_adapter ingest --ticker <T>
# subset of forms: --forms 10-K
```

- SEC fair-access policy requires a real User-Agent; without `SEC_USER_AGENT` the
  downloader falls back with a warning and risks throttling.
- Ingest is **idempotent**: filings already in the workspace are updated in place,
  so re-running `ingest` is how you pick up a new 10-K/10-Q.
- Fiscal-year/period are inferred from `reportDate` against the year-end month of
  the latest 10-K — per-company fiscal calendars differ (AEHR's FY ends the Friday
  nearest May 31, June 30 from FY2027), so never assume calendar quarters.

### Proxy failures during ingest

Run `ingest` with the default environment first — macOS system proxies (e.g. `127.0.0.1:1082`) may be required to reach EDGAR; clear proxy variables only if `httpx.InvalidURL` is raised.

If ingest fails with `httpx.InvalidURL: Invalid port: ':1]'`, inspect all effective
proxy keys; a malformed `NO_PROXY` entry can remain after clearing only the HTTP,
HTTPS, and ALL proxy variables:

```bash
venv/bin/python -c 'import httpx._utils as u; print(list(u.get_environment_proxies().keys()))'
```

For the ANET ingest that exposed this failure, clearing both cases of every proxy
variable made the same command succeed:

```bash
HTTP_PROXY= HTTPS_PROXY= ALL_PROXY= NO_PROXY= http_proxy= https_proxy= all_proxy= no_proxy= venv/bin/python -m scripts.analysis.filings_adapter ingest --ticker ANET --forms 10-Q,8-K
```

## Local exhibits and structural indexes

Use the SEC filing index to save the complete submission text file for the
accession you reviewed. The offline `index` command also accepts a standalone
HTML/iXBRL prospectus or PDF slide deck. Give each run a fresh output
directory with an existing parent.

```bash
venv/bin/python -m scripts.analysis.filings_adapter index --source submission.txt --out release
venv/bin/python -m scripts.analysis.filings_adapter index --source prospectus.htm --out offering
venv/bin/python -m scripts.analysis.filings_adapter index --source deck.pdf --out slides
```

For an 8-K or 6-K, locate `EX-99.1` or the relevant exhibit by `type` in
`release/index.json`. Each numbered `.bin` contains the exact bytes inside
the document's `<TEXT>` tags, including whitespace and binary wrappers.
The receipt records the source SHA-256, each payload's SHA-256 and its
zero-based byte range `[start, end)`. The original filename is metadata
only. Treat all files as untrusted. A digest confirms byte identity but
does not authenticate an issuer.

Use `items` to locate HTML headings, anchors, paragraphs, table rows and
inline facts by source line and element ordinal, or PDF text by one-based
page. Confirm the wording, sign, scale, unit and context at the source.
The index previews text and does not calculate financial values or OCR
images. It decodes uuencoded PDF exhibits for indexing only. This local
operation leaves the ingested workspace and the `verify` score unchanged.

The command rejects malformed submission boundaries, files above 64 MiB
and submissions above 256 documents. It indexes at most 12,000 items per
run, 500,000 HTML elements or 128 PDF pages per document. Check each
document's `issues` for incomplete coverage, unsupported formats and
unreadable pages. A clipped preview shows at most 1,024 HTML characters or
4,096 PDF characters. A directory without `index.json` is incomplete.

## Confirm pass semantics

`verify --ticker <T> --claim "<text>"` returns PASS/FAIL with a confidence score;
the skills enforce **≥ 0.60**. Confidence is count/exactness-based (0.60/0.80/0.95),
but displayed spans are re-ranked so number-bearing matches lead, cover-page
sections are demoted, and a claim containing numerals is capped at 0.60 unless a
matched span actually contains one of its numbers (`numbers_anchored` field).
Because `verify` displays only the top-2 ranked spans, split multi-section
claims into atomic single-section `--claim` queries to confirm numeric anchoring
cleanly. `verify` also ranks by distinctive-term overlap (ignoring generic
corporate/date tokens), returns `term_coverage`, `matched_terms`, and
`missing_terms`, caps confidence at `0.40` (below the `0.60` confirm gate) when
non-exact matches cover `< 50%` of distinctive terms, and prints a `Warning:`
line in CLI output whenever any distinctive term is absent from the top-5 spans
or numerals are unanchored. Treat it as coarse grounding, not proof.

## Known gaps (found in the 2026-10-12 AEHR appliance test)

- None currently open. Fixed since the appliance test: `list` showed
  `form_type: N/A` (adapter now maps `document_type`); XBRL statement values
  returned empty (period-column suffix parsing, fixed 2026-10-12); `verify`
  spans were raw BM25 order (now numeric-anchored, see above).

## Known gaps (confirmed in the 2026-10-13 CBRS deep-research run)

- **`verify` silently defaults to the newest filing** when `--doc` is omitted.
  Claims sourced from an older filing then FAIL at 0%, and PASSes can anchor on
  non-number-bearing boilerplate spans. Always pass `--doc fil_<accession>`;
  check that matched spans actually contain the claim's numbers.
- **Large HTML prospectuses (S-1/424B4) fall back to `raw_html` chunking**:
  when `FinsToolService` raises `ValueError: no usable processor found`,
  `sections`, `read`, and `verify` now fall back to stripping and chunking the
  cached `.htm` files under
  `<workspace>/portfolio/<T>/filings/fil_<accession>/` (`fallback: "raw_html"`).
- `ingest` pulls only the **latest filing per form** — an original S-1 is not
  fetched once a refiled S-1 exists. For `8-K`, `ingest --forms 8-K` now also
  downloads `EX-99*` HTML exhibits (including Exhibit 99.1 earnings releases),
  and `verify` falls back to searching cached exhibit HTML when the 8-K cover
  sheet returns 0 matches.
- `sections --filter` matches section **titles** only (not body text). When
  `6-K` ingest is disabled/skipped, query
  `https://data.sec.gov/submissions/CIK<cik10>.json` directly.
  (`scripts/analysis/insider_activity.py` tracks both Form 4 trades and Form 144
  notices of proposed sales separately.)
