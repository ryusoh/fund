# Research agents and filings — adoption evaluation

**Decision updated 2026-12-27.** Keep Fund’s SEC readers and research
workflow. Make each material claim reproducible from the exact filing and
exhibit before adding more parsers. Then test the **6-K results** and
**DEF 14A proxy** parsers on real filings. Retain the existing 8-K default.
An early cross-reference misled the alternative parser in a controlled test.

**Beyond filings**, [start with the management claim trackers](#9-what-can-fund-reuse-beyond-filings).
An agent reviewing fresh results could retrieve commitments still awaiting
evidence, then investigate the one most likely to change the forecast.
The Markdown reader worked with Fund's existing processor interfaces.
Searching table cells and preserving the original rows need more work.

The [original September assessment](https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/docs/research/external-filings-agent-evaluation.md)
informed the [research engine study](compounding-research-engine.md).
The December review checked the resulting workflow against the
[evidence ledger](#5-what-can-a-reviewer-reproduce) and tested
[four more parsers](#parser-comparison). The [integration plan](#6-recommended-integration-path)
separates proposed changes from features Fund already uses.

## 1. What Fund adopted

The 2026-09-30 ANET trial established the value of section navigation and
structured facts. Fund imported the SEC download and read path that day
and moved it to [scripts/filings](../../scripts/filings/PROVENANCE.md) on
2026-10-12. It includes local storage, dedicated 10-K, 10-Q and 20-F
processors, a generic SEC reader and [nine read tools][tools].

The [research inbox](../agentic-harness-architecture.md) coordinates
assignments and review. The [valuation system](../fermat-pascal-kelly-system.md)
owns scenario calculations and sizing. Keep the filings layer focused on
finding and reading evidence. The proposed additions need no separate
model runner, session store, messaging service or report renderer.

## 2. Evidence review

The original evaluation proposed requiring a source, document ID, date
and locator for each claim. A separate pass would investigate suspected
errors, propose a more precise citation within the same filing and
recheck each correction. Grouping sources for a bibliography would leave
the claim-level locators intact.

Fund now requires an [independent confirmation pass](../../.agents/skills/deep-research/SKILL.md)
for quantitative SEC claims. The [thesis workflow](../../.agents/skills/thesis-update/SKILL.md)
asks the reviewer to inspect direct support. The remaining gap is making
the exact passage, table cell or calculation easy to reproduce.

## 3. Primary data sources

| Market                    | Source                                  | Coverage decision                                                                              |
| ------------------------- | --------------------------------------- | ---------------------------------------------------------------------------------------------- |
| US and foreign SEC filers | [SEC EDGAR](../data/filings-adapter.md) | Use HTML and XBRL. The offline index also handles saved submissions and PDF text.              |
| Mainland Chinese peers    | [CNINFO](https://www.cninfo.com.cn/)    | Evaluate official report discovery and distinguish original filings, amendments and summaries. |
| Hong Kong peers           | [HKEXnews](https://www.hkexnews.hk/)    | Check language variants and reporting periods before selecting a PDF.                          |

## 4. Maintenance and adoption criteria

The September assessment identified concentrated maintenance, a failing
Windows check, persistent credential setup and substantial optional
dependencies for the full runtime. Keep new processors independently
testable. Preserve the local parsing and search fixes. Follow the
[provenance procedure](../../scripts/filings/PROVENANCE.md) for any code
import, including the source revision, LICENSE, NOTICE and a record of
modifications. Keep external agent instructions outside the import.

## 5. What can a reviewer reproduce?

The 2026-12-27 audit parsed 309 JSON records from the [evidence logs][ledger]
at Fund revision `83652751c`. Of 304 with missing or null `valid_to`, **146**
matched Fund's [SEC source rule][gate]. Of those, **134** had a path through
the issuer's CIK, an 18-digit accession and a file within the SEC archive.
The other **12** comprised ten EDGAR landing or search links, one workspace
reference and one accession directory. The check covered URL structure only.

- **A calculation can span several filings.** [PDD line 5][pdd] names
  three 6-K accessions. The URL identifies the meeting exhibit. Rechecking
  trailing earnings per ADS requires both earnings releases, separate
  GAAP and adjusted inputs, and the calculation. The [thesis][pdd-thesis]
  separates the results and meeting. The figures themselves remain untested.
- **One accession can contain multiple relevant files.** The 134 rows span
  52 issuer/accession pairs. Three reference more than one file within a pair.
  [NVDA][nvda] uses CFO commentary and the press release, [PLAB][plab] uses
  Exhibits 99.1 and 99.2, and [CBRS][cbrs] uses a report and a rendered table.
  Group citations by document in the bibliography. Keep the full file path and locator
  for each underlying claim.
- **A search hit can clear the numeric threshold.** Fund's [backlog test][backlog]
  explicitly expects a 0.60 score with none of the requested numbers present.
  The [scorer][scorer] also counts any numeric substring in the first ten
  hits, so a year can satisfy the anchor check. [SEC_CONFIRM_GATE][gate-check]
  checks the recorded score against 0.60. A reviewer still needs to compare the
  claimed amount with the source.

### Parser comparison

Six offline cases compared the [Fund registry][registry] with the same
registry plus one specialized Beautiful Soup parser at priority 200.
The four parser pairs loaded against the existing `scripts.filings`
namespace after adjusting absolute imports in an isolated directory.
Each test used local HTML with one paragraph per heading or sentence,
called `list_sections` and read each returned reference. Versions were
Python 3.12, Beautiful Soup 4.15.0 and edgartools 6.8.0.

| Synthetic HTML                                             | Current registry                     | Specialized parser                                                                                  |
| ---------------------------------------------------------- | ------------------------------------ | --------------------------------------------------------------------------------------------------- |
| 6-K earnings exhibit                                       | No matching processor                | Four sections including highlights, conference call and safe harbor                                 |
| 6-K cover referring to attached results                    | No matching processor                | Two sections, including a results heading without any figures                                       |
| DEF 14A with executive pay and two proposals               | One untitled section                 | Six sections including compensation and both proposals. The word “Directors” also split a proposal. |
| SC 13D with Items 1, 2, 4 and 5                            | One untitled section                 | Five sections including transaction purpose and ownership                                           |
| 8-K with Items 2.02, 9.01 and signatures                   | All three found                      | All three found                                                                                     |
| Same 8-K preceded by “See Item 9.01 for the exhibit list.” | Item 9.01 contained the exhibit list | Item 9.01 contained only “for the exhibit list.”                                                    |

The [generic processor][skip-six] declines 6-K, so the [adapter][raw]
can search cached HTML. A new parser that finds a weak match on the cover
could suppress that fallback and hide the release. The
[PDD research log](tickers/pdd-2026q3-earnings.md) records a past need to
locate exhibits manually. For 8-K, the candidate's first-occurrence rule
in `eight_k_form_common.py` treated the cross-reference as the heading and
skipped the actual exhibit section. Keep this case as a regression test.

## 6. Recommended integration path

### 6.1 Validate each addition against the original trial

Use the ANET checks in §8.1 as the baseline for existing behavior.
Run the [import smoke test](../../tests/python/test_filings_import.py)
and compare new and existing parsers on the same inputs.

### 6.2 Select the filing and file before parsing

Extend the [adapter's latest-per-form selection][ingest] with explicit
accession and file selection. Use the [existing 6-K downloader][download]
and [8-K exhibit collection][eight-download]. For historical sweeps, bound
the date range and deduplicate by accession. Enforce the [inclusive UTC
cutoff](../../.agents/skills/deep-research/SKILL.md) using publication time.
A filing date alone cannot resolve a release around market close. Quarantine
undated sources and amendments published after the cutoff. Report a missing requested file
explicitly.

Preserve the [scanner's primary URL][scanner] for acknowledging the event.
Cite the exhibit URL for the fact. Use document classification and the
number of extractable income and balance sheet rows to suggest files.
In a separate headline test, the 6-K classifier distinguished a results
release from a scheduled release and an AGM notice, but returned
`NO_MATCH` for a monthly revenue headline. Keep all those events visible
for [TSM](../../valuation/evidence/TSM.jsonl) and [PDD][pdd].

The [local fiscal heuristic][calendar] assigns a quarter to a dated 6-K
or 8-K and assumes December when no 10-K is selected. Prefer issuer fiscal
metadata and leave unsupported periods unknown. Test an October 8-K
announcing Q3 and a standalone 10-Q from a non-December issuer.

### 6.3 Give the independent reviewer a reproducible claim

Expose the [existing service methods][service] through the adapter. Route
financial statement claims to `get_financial_statement` and its
[row and period locator][locator], tagged figures to `query_xbrl_facts`,
and footnotes to `get_table` or `read_section`. Both
[deep research](../../.agents/skills/deep-research/SKILL.md) and
[filings capture](../../.agents/skills/filings-capture/SKILL.md) currently
show verification without `--doc`. Pin it explicitly. The [default][default]
prefers an annual report even when a more recent interim filing exists.

Retain the independent check of every material number. Extend the
[existing source and claim fields][outlook] in a private review artifact,
using the [inbox receipt][inbox] where applicable.

- Capture the exact source, publication time, content digest when available,
  locator, period, signed amount, scale, currency and share basis. For
  derived figures, link each input and recompute the formula.
- Distinguish direct support, imprecise location, support elsewhere in the
  same filing and missing support. Keep unavailable sources pending. A
  corrected locator needs a fresh read. A changed accession, value or basis
  requires a fresh review. Return proposed corrections to the analyst.
  Keep model assumptions and position sizes outside this tool.
- Test the same year with a wrong amount, Q3 versus nine months, RMB per
  ordinary share versus USD per ADS, and a correct derived margin whose
  percentage never appears in the filing. Keep retrieval scores separate
  from evidence strength and scenario probabilities. Start with new claims
  and leave historical ledger entries intact.

### 6.4 Measure the result on filings that matter to Fund

- **6-K first.** Test `bs_six_k_processor.py` and `six_k_form_common.py`
  on a PDD release with a newer meeting notice and a TSM monthly report.
  Require the right file, period, unit and value. The cover alone must
  remain unconfirmed.
- **DEF 14A next.** Test `bs_def14a_processor.py` and
  `def14a_form_common.py` against the [AVGO pay award](tickers/avgo-initial-thesis.md).
  Verify the metric, vesting period and thresholds in the proposal body.
- **Defer SC 13D/G** until the ownership workflow needs it. Use the
  [party lookup][roles] to check that the tracked issuer is the subject
  and another party is the filer. Flag unknown roles. A beneficial ownership
  filing is distinct from an insider trade or a proposed sale.

Save small offline examples and reviewed expected answers. Record correct
file selection, incorrect confirmations and abstentions separately.
A nonempty snippet with a section reference can miss the requested metric.
Replay the 8-K negative control and existing 10-K, 10-Q and 20-F tests
before changing any default.

Use [company profiles and evidence requirements][profiles] to prioritize
additional questions, such as capacity utilization for manufacturers and
take rates for platforms. Keep the accounting, competitive and downside
checks for every issuer.

## 7. Filings and Anki capture

1. [Filings capture](../../.agents/skills/filings-capture/SKILL.md) now uses
   a section manifest. Check that raw reads and [manifest export][export]
   refer to the same file. The exporter calls the service directly and skips
   failed reads. Report missing coverage before selecting cards.
2. Keep a committed Fund document as the citation target and the exact
   filing as its supporting evidence. Reuse the claim review in §6.3 before
   importing any quantitative card. Preserve the external source URL,
   retrieval date, claim and section reference.
3. [Knowledge graph ranking](cross-repo-anki-synergy.md) can help select
   useful sections from long filings. Keep private deck material local.
   The value of adding prior card context to financial Q&A remains untested.

## 8. Evidence and open questions

### 8.1 Original ANET trial, 2026-09-30

The September trial downloaded five ANET 10-Ks for FY2021–FY2025,
including HTML and XBRL, in about 19 seconds without failures.

- The FY2025 filing exposed Item 1's customer subsection as `s_0002_c06`.
  Reading it returned the accession, date, fiscal year, heading and two
  customer shares of 26% and 16%. The plain Item 1 text spanned about
  39,500 characters.
- Searching for Microsoft returned no matches in FY2025. The raw HTML
  confirmed that the disclosure had stopped naming the customer.
- The table inventory included headers, dimensions and section references.
  The fact query returned FY2025 product revenue of USD 7.5769 billion
  with the unit, precision and period. The underlying XBRL reader already
  supported the fact lookup.

The trial also rejected `income_statement` for the statement reader.
The [current method map][methods] uses `income`. The original trial did
not exercise PDD's 20-F or establish its per-share and per-ADS conversions.

### 8.2 What remains unverified

The December comparison used synthetic HTML only. No live filings were
fetched for it. Real exhibit recall, table accuracy, amended forms,
XML ownership filings and reviewer time savings remain unmeasured.
The [import record](../../scripts/filings/PROVENANCE.md) gives a date but
no exact source revision.

For China and Hong Kong peers, trial CNINFO and HKEXnews discovery with
the existing [PDF index](../data/filings-adapter.md#local-exhibits-and-structural-indexes).
Measure language coverage, amendment selection and unreadable pages
before adding a heavier PDF conversion pipeline.

## 9. What can Fund reuse beyond filings?

The 2026-12-27 review tested three Python modules offline against Fund
`83652751c`. Module paths below are relative to the inspected package at
`2115c86d5`. The review also examined the writing workflow and prompts.

**Implementation, 2026-12-27.** The [private research workflow](../operations/valuation-research.md#resume-a-private-research-run)
now covers the five recommendations. The observations below describe the
original trials. Fund's implementation differs in the following ways.

1. [Note search](../../scripts/analysis/research_notes.py) reads committed
   text and table rows. On Fund `d84ea818e` it found 25 tracker rows across
   five issuers. It retained the raw text and warned on seven rows with
   unnamed columns in the AEHR dossier and six TSM operating rows with a
   mismatched separator. No milestone closes automatically.
2. [Question ranking](../../scripts/analysis/research_challenge.py) adds
   business checks to the analyst's display. Analysts specify the model.
3. [Review](../../scripts/analysis/research_review.py) locates objections
   and extracts a reviewed overview and a research decision. Analysts
   remain responsible for corrections and the truth of the claims.
4. [Private checkpoints](../../scripts/analysis/research_run.py) track
   dependencies and revalidate generated evidence at inbox intake.
5. [News collection](../../scripts/analysis/watchlist_news.py) reports
   clear access screens as gaps. The coordinator can record repeated
   tool calls and receive warnings without suppressing evidence.

The Markdown and repeated-call adaptations use source revision
`2115c86d5a9027bb51cbbc8a4d0175080732e4e6`. Their module headers record
the source paths and modifications. Redistribute them with the unmodified
[Apache 2.0 license](../../scripts/filings/LICENSE) and
[notice](../../scripts/filings/NOTICE). Both files matched the source
revision byte for byte. Fund maintains the modules under its Python gates.

### 9.1 Check management commitments against subsequent results

Start with a read-only search across [theses][theses] and [ticker
dossiers][dossiers]. For a quarterly review, return the original claim,
its date and conditions, the latest recorded outcome and the primary
source still needed. For example, the [TSM tracker][tracker] separates
A14 risk production in 2027 from volume production in 2028. Evidence of
the first milestone would leave the second open. Keep both separate from
[annual revenue guidance calibration][calibration].

The offline trial loaded `engine/processors/markdown_processor.py` with
Fund's [processor interfaces][processor] and local paths. Across all
**35 tracked Markdown files** in both directories, the reader listed
**950 sections and 225 tables**. Every reference opened. The TSM tracker
returned six records. Three checks show why counts alone cannot establish
accuracy.

- Searching section `s_0011` for “N2 execution” returned zero hits.
  The reader substitutes a table marker in the text. Reading `t_0002`
  returned the phrase in row three. Search both prose and table cells.
  Include [GOOG][goog-tracker] in the test set. Its tracker uses a bold
  label and quarter columns, so matching a heading alone would miss it.
- Inserting a heading above the thesis moved the tracker to `s_0012`.
  Cite the Git revision, path, heading and original lines. Resolve the
  reference again after an edit.
- In a two-column test, an escaped pipe inside the first cell split
  “A | B” in two. The reader returned “B” for the amount and lost 42.
  Preserve the raw row and reject ambiguous column counts. Require exact
  row recovery on these cases before using extracted values.

Use old notes to plan follow-up checks after the [blind forecast][blind]
is frozen. Verify outcomes against dated primary sources. A prior thesis
cannot independently confirm its own claim.

### 9.2 Decide what to research next

1. **Tailor the question.** Apply the business model filters from
   `services/internal/write_pipeline/company_facets.py` to Fund's
   [ranked questions][rank]. Ask a foundry about utilization and yield,
   a marketplace about take rates and subsidies. A shared regulatory
   constraint alone cannot justify a bank checklist. Keep the
   [required evidence][profiles] for every issuer. Flag an unmatched
   business for review instead of taking the first available rules.
2. **Close the loop.** Adapt `config/prompts/tasks/write_research_decision.md`
   to the [private inbox note][note]. Recommend continuing, pausing or
   ending the investigation. Mark the choice tentative if sources conflict.
   Give the strongest reason, the main blocker and one observation that
   would change that choice. For A14, pause until
   the issuer reports risk production or revises the timetable. A delay
   reopens the capacity assumption. Keep the [existing inbox states][inbox],
   holds and owner decisions. The recommendation concerns research time only.
3. **Repair the specific claim.** For each objection, identify the
   section and exact passage as in `repair_executor.py`. Correct the
   citation, withdraw the unsupported statement or [reopen the affected
   driver][reconcile]. Leave ambiguous matches unresolved. Recheck the
   change independently and rebuild the overview from reviewed material
   only (`config/prompts/tasks/fill_overview.md`). The second pass in
   `chapter_audit_coordinator.py` examines flagged evidence violations.
   Keep Fund's independent checks on all required claims.

### 9.3 Resume interrupted reviews safely

Save completed [research roles][roles-research] privately as they finish.
The writing pipeline's `artifact_store.py` saves chapter results, but
`pipeline.py::_build_signature` omits the evidence cutoff and source
contents. Bind each result to the issuer, role, question version, allowed
inputs, source digests, `as_of` and UTC cutoff. Follow Fund's [review
replay checks][replay]. If one role times out, retry that role. If a source
changes, invalidate dependent answers, synthesis and review. Test both
cases before enabling reuse. Keep earlier forecasts out of blind assignments.

The working history and episode summaries in `host/conversation_memory.py`
can shorten a handoff. The default durable store and retrieval index do
nothing. Keep the [private receipts][inbox] and evidence ledger authoritative.

### 9.4 Two safeguards to adapt before use

- **Investor relations coverage.** The trial supplied four synthetic
  HTTP 200 pages to [watchlist news][news]. Each produced one candidate and no
  coverage gap. The detector in `engine/tools/web_challenge_detection.py`
  caught a human verification page and accepted ordinary results. It missed
  a sign-in page and flagged an issuer statement about “unusual activity”
  in its stock. Record clear access screens as gaps. Send ambiguous pages
  to [quote review][news-review] so legitimate announcements survive.
- **Repeated tool calls.** With a repeat limit of two,
  `engine/duplicate_call_guard.py` warned on the second identical result
  and requested a stop on the third. It allowed three pending polls using
  Fund's [polling contract][poll]. Three different results with only a
  `text` field also triggered a stop because the guard ignores that field.
  Wrapping each under `value` preserved all three. Start with warnings per
  worker and evidence version. Never suppress an independent verification.

### 9.5 What remains unverified outside filings

Measure missed and incorrectly closed commitments against a human review of
the same quarters. Compare reviewer time with ordinary text search. The
trials did not measure live site coverage, agent costs or forecast quality.
The inspected release lists call transcription, separation of questions
from answers and presentation extraction as unfinished (`README.md`,
lines 32–33). Keep the [quarterly source sweep][sweep] in place.

[theses]: https://github.com/ryusoh/fund/tree/83652751c71cf89c9a9fea551176a1076f9a21d9/docs/thesis
[dossiers]: https://github.com/ryusoh/fund/tree/83652751c71cf89c9a9fea551176a1076f9a21d9/docs/research/tickers
[tracker]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/docs/thesis/TSM.md#L106-L115
[goog-tracker]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/docs/thesis/GOOG.md#L113-L119
[calibration]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/guidance_calibration.py#L1-L13
[processor]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/engine/processors/base.py#L1-L96
[blind]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/.agents/skills/research-inbox/SKILL.md#L99-L107
[rank]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/research_challenge.py#L129-L161
[note]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/.agents/skills/research-inbox/SKILL.md#L124-L138
[reconcile]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/research_challenge.py#L245-L268
[roles-research]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/.agents/skills/deep-research/SKILL.md#L25-L80
[replay]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/underwriting_review.py#L194-L249
[news]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/watchlist_news.py#L113-L186
[news-review]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/watchlist_news.py#L230-L300
[poll]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/engine/tool_contracts.py#L121-L162
[sweep]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/.agents/skills/deep-research/SKILL.md#L112-L121
[tools]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/tools/fins_tools.py#L83-L100
[ledger]: https://github.com/ryusoh/fund/tree/83652751c71cf89c9a9fea551176a1076f9a21d9/valuation/evidence
[gate]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/verify_thesis.py#L711-L733
[pdd]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/valuation/evidence/PDD.jsonl#L5
[pdd-thesis]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/docs/thesis/PDD.md#L565-L567
[nvda]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/valuation/evidence/NVDA.jsonl#L2-L3
[plab]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/valuation/evidence/PLAB.jsonl#L2-L4
[cbrs]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/valuation/evidence/CBRS.jsonl#L23-L27
[backlog]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/tests/python/test_filings_adapter.py#L300-L340
[scorer]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L680-L805
[gate-check]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/verify_thesis.py#L844-L875
[registry]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/processors/registry.py#L27-L91
[skip-six]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/processors/sec_processor.py#L277-L288
[raw]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L695-L721
[ingest]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L165-L214
[download]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/downloaders/sec_downloader.py#L1138-L1162
[eight-download]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L119-L151
[scanner]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/event_scanner.py#L96-L162
[calendar]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L97-L116
[service]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/tools/service.py#L801-L1145
[locator]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/processors/sec_xbrl_query.py#L320-L360
[default]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L290-L297
[outlook]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/valuation_anchors.py#L480-L561
[inbox]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/research_inbox.py#L180-L222
[roles]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/downloaders/sec_downloader.py#L1043-L1085
[profiles]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/underwriting.py#L336-L458
[export]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/analysis/filings_adapter.py#L500-L550
[methods]: https://github.com/ryusoh/fund/blob/83652751c71cf89c9a9fea551176a1076f9a21d9/scripts/filings/fins/processors/sec_xbrl_query.py#L31-L37
