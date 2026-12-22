# NVDA (NVIDIA Corporation) — Initial Deep Research

**Date:** 2026-12-11
**Method:** `/watchlist-add NVDA` orchestrating `/deep-research NVDA` (SEC filings, internal repo state, primary web sources, and adversarial red team) + fresh-context confirm pass (`scripts.analysis.filings_adapter verify` and direct SEC EDGAR Exhibit 99.1/99.2/99.3 cross-checks).
**Status:** Findings dossier persisted prior to authoring canonical thesis (`docs/thesis/NVDA.md`), config (`data/analysis/NVDA.json`), and evidence log (`data/analysis/NVDA.evidence.jsonl`).

## Identification

- **Company:** NVIDIA Corporation (Delaware; CIK `0001045810`)
- **Ticker / Exchange / Currency / Security:** `NVDA` / Nasdaq Global Select Market (`NMS`) / `USD` / Common Stock (`$0.001` par)
- **Fiscal calendar:** 52- or 53-week fiscal year ending on the last Sunday of January. `FY2026` ended `2026-01-25`; `Q3 FY2027` ended `2026-10-25` (10-Q filed `2026-12-09` following a `2026-12-04` Form 12b-25). `Q4 FY2027` includes an additional (14th) week.

## Executive Summary

NVIDIA presents an acute late-2026 paradox: **unprecedented operational scale colliding with a ~48% equity drawdown from its October 2026 peak (`$243.37` → `$125.57` close on `2026-12-10`)**. Operationally, Q3 FY2027 revenue reached **`$115,844M` (`+103% YoY`, `+20% QoQ`)**, led by Compute & Networking (`$105,970M`, `+108% YoY`) and Data Center (`$107.6B`, `+110% YoY`), with GAAP gross margin of **`74.8%`**, operating income of **`$77,520M` (`66.9%` margin)**, and Operating Non-GAAP diluted EPS (which **includes** stock-based compensation starting Q1 FY27) of **`$2.68`**. Q4 FY2027 guidance calls for **`$130.0B ± 3%`** revenue (assuming zero China Data Center compute revenue) with GAAP/Non-GAAP gross margins stepping down to **`71.0%–72.0%`** during the Vera Rubin ramp.

Yet the drawdown is driven by four real structural and governance shocks rather than pure multiple noise:

1. **Governance, ICFR & Export-Control Crisis (Nov–Dec 2026):** CEO Jen-Hsun Huang resigned on `2026-11-11` for "lack of candor" amid a `2026-11-08` independent Board probe into undisclosed relationships (including with a former executive of Singapore-based Megaspeed International Pte. Ltd., employee relationships, and former EVP Ajay K. Puri's relationship with a former Super Micro sales leader) and export-control compliance. The Board reinstated Huang 11 days later (`2026-11-22`) at a `$1` base salary through FY28 after outside counsel relayed White House staff assurances, but the delayed `2026-12-09` Form 10-Q disclosed **"tone at the top" ICFR material weaknesses**, Speak Up Hotline escalation failures, **non-reliance on FY26 ICFR assertions and PwC's FY26 ICFR opinion** (without restating financial statements), a **December 2025 NDCA grand jury subpoena** on Megaspeed, concurrent **DOJ, SEC, Commerce, and state probes**, and a separate **Taiwan deliveries export-control review** carrying `"reasonably possible and could be material"` potential fines/penalties.
2. **Forced Business-Model Overhaul (Dec 10, 2026):** In House Intelligence Committee testimony on `2026-12-10`, Huang announced NVIDIA will stop outright sales to overseas regional cloud providers and transition new architectures (starting with Vera Rubin) to a **retained-ownership leasing/rental model** with _Fleet Intelligence_ tracking and physical inspections — tying up balance-sheet capital and deferring revenue/cash conversion.
3. **$668B Off-Balance-Sheet Commitment Wall & Deteriorating Cash Conversion:** Total future commitments (`$518B`, led by **`$390B` supply/capacity** with `$203B` in FY28 and `$92B` in FY29, plus `$74B`uncommenced 20-year DC leases), neocloud agreements (`$32B`), and maximum gross guarantees (**`$118.0B`**, led by **`$105.0B` SB Energy/OpenAI** 4.25 GW Ohio lease credit support) transform NVIDIA's former asset-light fabless flexibility into massive fixed-cost leverage. Meanwhile, 9M FY27 FCF conversion fell to **`69.2%`** of Non-GAAP net income (`$113.67B` vs `$164.37B`) on `-$61.0B`receivables/inventory absorption, and TTM GAAP net income (`$226.26B`) was inflated by **`+$30,965M`** of pre-tax equity-securities gains (`+$25,474M` in 9M FY27).
4. **Custom-ASIC Erosion & Portfolio `ai_capex` Overlap:** On `2026-12-09`, Broadcom guided FY2027 AI semiconductor revenue to **`$125B`** on expanding custom XPU adoption across four major customers (five by FY28), while Google scales external TPU access and AMD pushes MI400/Helios. Inside this fund, **`ANET` (`~33.6%`) and `GOOG` (`~18.7%`) already create `>52%` direct `ai_capex` cluster exposure** (before `VT` look-through), near `risk_policy.json`'s `0.60` warn cap.

**Onboarding stance:** Register NVDA as a **`WATCH` (0 shares)** watchlist holding anchored on **`$8.36` TTM Operating Non-GAAP EPS** (`overrides.eps`), conservative 5-year Fermat–Pascal scenarios (`Bull 20% @ +20%/24x`, `Base 50% @ +8%/18x`, `Bear 30% @ -10%/12x`), and strict regulatory/margin falsification checkpoints before considering capital commitment.

---

## Business & Financial Baseline

### Multi-Year Income Statement & Cash Flow Trajectory

![NVIDIA trailing four-quarter EPS bridge and off-balance-sheet obligations](visuals/nvda-eps-commitments.png)

_Fig. 1. NVIDIA earnings quality and off-balance-sheet obligation stack from FY2026 Form 10-K, Q3 FY2027 Form 10-Q, and Exhibits 99.1–99.3. (a) Trailing four-quarter GAAP diluted EPS vs. Operating Non-GAAP EPS (including SBC, stripping USD 30.97B pre-tax equity-securities marks). (b) Total off-balance-sheet commitments and maximum gross guarantees (USD 668B) vs. net liquid cash excluding equity securities (USD 21.1B) as of `2026-10-25`._

Sources: FY2026 Form 10-K (`fil_0001045810-26-000021`), Q3 FY2027 Form 10-Q (`fil_0001045810-26-000101`), and Q4 FY26 / Q3 FY27 SEC Exhibits 99.1/99.2/99.3.

| Metric ($ millions, except EPS)            |  FY2024 |   FY2025 |   FY2026 | 9M FY2026 | 9M FY2027 | Q3 FY2027 |
| ------------------------------------------ | ------: | -------: | -------: | --------: | --------: | --------: |
| **Revenue**                                | $60,922 | $130,497 | $215,938 |  $147,811 |  $293,681 |  $115,844 |
| Data Center (incl. Compute + Networking)   | $47,525 | $115,186 | $193,737 |         — |         — |  $107,610 |
| — Hyperscale (new FY27 split)              |       — |        — |        — |         — |         — |   $60,136 |
| — ACIE (AI Clouds, Industrial, Enterprise) |       — |        — |        — |         — |         — |   $47,474 |
| Compute & Networking (GAAP segment)        |       — |        — | $193,479 |  $131,828 |  $268,820 |  $105,970 |
| Graphics (GAAP segment)                    |       — |        — |  $22,459 |   $15,983 |   $24,861 |    $9,874 |
| **GAAP Gross Margin**                      |       — |    75.0% |    71.1% |     69.3% |     74.9% |     74.8% |
| **GAAP Operating Income**                  |       — |  $81,453 | $130,387 |   $86,088 |  $194,791 |   $77,520 |
| **Gains from Equity Securities, Net**      |       — |        — |        — |    $3,426 |   $25,474 |    $1,767 |
| **GAAP Net Income**                        |       — |  $72,880 | $120,067 |   $77,107 |  $183,297 |   $65,287 |
| **GAAP Diluted EPS**                       |       — |    $2.94 |    $4.90 |     $3.14 |     $7.55 |     $2.70 |
| **Operating Cash Flow (OCF)**              |       — |        — |        — |   $66,530 |  $122,675 |   $48,253 |
| **Free Cash Flow (FCF)**                   |       — |  $60,724 |  $96,575 |   $61,675 |  $113,672 |   $43,777 |

- **FY2026 Data Center sub-split (10-K Note 16):** Compute `$162,361M` (`+59% YoY`), Networking `$31,376M` (`+142% YoY`). In Q1 FY27 (last quarter under the legacy split, Ex. 99.1), Compute was `$60.4B` and Networking was `$14.8B` (`+199% YoY`, `+35% QoQ`).
- **Q4 FY2027 Guidance (14-week quarter; Ex. 99.1/99.2):** Revenue **`$130.0B ± 3%`** (assuming zero China Data Center compute revenue; Q3 included `$2.4B` Hopper shipments to China), GAAP & Non-GAAP gross margins **`71.0%–72.0%`**, GAAP OpEx **`~$11.0B`**, Non-GAAP OpEx **`~$10.7B`**, full-year FY27 tax rate `16.0%–18.0%`.

### 4-Quarter Operating Non-GAAP EPS Bridge (`$8.36` vs. GAAP `$9.31` / Vendor `$9.52`)

Per `data/analysis/lessons.jsonl` #2, when non-operating equity-securities mark-to-market gains inflate trailing GAAP EPS, we build a 4-quarter SEC operating-EPS bridge and pin normalized operating EPS in `model.preferences.overrides.eps`. Beginning Q1 FY27, NVIDIA's Non-GAAP financial measures **include stock-based compensation** (and Q4 FY26 comparative Non-GAAP EPS was recast from `$1.62` ex-SBC to **`$1.59` incl-SBC** in Q1 FY27 Ex. 99.2).

| Quarter (Ended)        | SEC Filing Exhibit                   | Revenue ($M) | GAAP Net Income ($M) | GAAP Diluted EPS | Equity Securities Pre-Tax Gains ($M) | Non-GAAP Operating Net Income ($M) | Operating Non-GAAP Diluted EPS (incl. SBC) |     FCF ($M) |
| ---------------------- | ------------------------------------ | -----------: | -------------------: | ---------------: | -----------------------------------: | ---------------------------------: | -----------------------------------------: | -----------: |
| Q4 FY26 (`2026-01-25`) | `0001045810-26-000051` Ex. 99.2      |      $68,127 |              $42,960 |            $1.76 |                               $5,491 |                            $38,969 |                                  **$1.59** |      $34,902 |
| Q1 FY27 (`2026-04-26`) | `0001045810-26-000051` Ex. 99.2      |      $81,615 |              $58,321 |            $2.39 |                              $15,936 |                            $45,548 |                                  **$1.87** |      $48,554 |
| Q2 FY27 (`2026-07-26`) | `0001045810-26-000073` Ex. 99.2      |      $96,221 |              $59,688 |            $2.46 |                               $7,771 |                            $53,954 |                                  **$2.22** |      $21,341 |
| Q3 FY27 (`2026-10-25`) | `0001045810-26-000088` Ex. 99.2/99.3 |     $115,844 |              $65,287 |            $2.70 |                               $1,767 |                            $64,870 |                                  **$2.68** |      $43,777 |
| **TTM Total (4Q)**     | Verified sum                         | **$361,807** |         **$226,256** |        **$9.31** |                          **$30,965** |                       **$203,341** |                                  **$8.36** | **$148,574** |

- **Why `$8.36` is pinned:** Over the trailing four quarters, pre-tax equity-securities mark-to-market gains added **`+$30,965M`** (`+$25,474M` in 9M FY27 alone) to GAAP pre-tax income. Stripping those correlated ecosystem valuation marks while **retaining SBC expense (`$6,042M` in 9M FY27)** yields **`$8.36`** — `12.2%` below Yahoo's `$9.52` `trailingEps` (`$9.31` 4Q GAAP sum).
- **Cash conversion check:** 9M FY27 FCF (`$113,672M`) equals **`69.2%`** of Non-GAAP net income (`$164,374M`), down from prior cycles as working capital consumed `~$61.0B` across receivables (`-$42,642M`) and inventories (`-$18,352M`).

### Balance Sheet, Commitments (`$668B`), M&A, and Capital Return (as of `2026-10-25`)

- **Liquidity & Debt:** Cash & cash equivalents `$29,089M` + marketable debt securities `$24,423M` = **`$53,512M`**. Long-term debt jumped from `$7,469M` (`2026-01-25`) to **`$32,371M`** following June 2026 `$25.0B` senior unsecured notes issuance (`$15B` due 1–5 yrs, `$7.5B` 5–10 yrs, `$10B` >10 yrs; `$25.0B` CP program unused; `$1.0B` short-term notes repaid in Q3). Net liquid cash (excluding equity investments) is **`+$21,141M`**.
- **Equity / VC Portfolio (`$109,747M`):** Marketable equity securities **`$44,219M`** (up from `$12,886M` at Jan 2026) + non-marketable securities **`$65,528M`** (up from `$22,251M`), driven by **`$58,100M` of equity purchases in 9M FY27** (`$15,696M` in Q3) and `$25,474M` of unrealized/net gains. Q3 alone saw `+$2.8B` public equity gains offset by `-$1.0B` net loss on private holdings (`$1.8B` impairment).
- **Working Capital:** Accounts receivable **`$81,033M`** (up from `$38,466M` at FYE26; DSO 60 → 64 days; two direct customers = `18%` and `17%` of AR). Inventories **`$39,724M`** (up from `$21,403M` at FYE26; raw materials surged **4.15×** from `$3,807M` to **`$15,802M`**).
- **Off-Balance-Sheet Commitments & Guarantees (`$668.0B` total):**
    - Future commitments **`$518B`** (Note 10): **`$390B`** supply & capacity (`$69B` rem. FY27, **`$203B` FY28**, **`$92B` FY29**, `$10B` FY30, `$8B` FY31, `$8B` FY32+), **`$74B`** uncommenced 20-year DC leases (`$63B` FY32+), **`$28B`** cloud service agreements, **`$20B`** equity investments, **`$6B`** CapEx.
    - Additional commitments: **`$32B`** neocloud agreements (FY28–FY32+, contingent on neocloud financing & capacity acceptance).
    - Maximum gross guarantees **`$118.0B`**: **`$105.0B`** SB Energy Corp. credit support for OpenAI `4.25 GW` Ohio campus (20-year leases commencing ~FY29, plus option for `3.8` additional GW), **`$9.5B`** power & systems credit support, **`$3.5B`** neocloud lease guarantees.
- **Strategic Deals & Licenses:** `Groq` (`2025-12`, non-exclusive LPU license + hires, `$17.0B` total consideration: `$13.0B` paid at closing + `$4.0B` payable within 1 yr, `$14.4B` goodwill, `$2.5B` intangible — DOJ antitrust inquiry); `Poolside` (`2026-08`, non-exclusive license + hires, `$6.6B` total consideration: `$4.0B` payable through Nov 2027, `$5.3B` goodwill, `$1.2B` intangible); pending `Hugging Face` (`2026-09`, `~$11.9B` cash purchase price + reported `~$1B` employee retention, subject to HSR/EU/DOJ regulatory review).
- **Capital Return:** `303M` shares repurchased in 9M FY27 for `$62.1B` (`100M` shares / `$22.2B` in Q3), `$227.3B` repurchase authorization remaining. Quarterly cash dividend raised 25× on `2026-05-18` from `$0.01` to **`$0.25/share`** (`$6.0B` paid in Q3, `$12.3B` in 9M).

### Internal Repo State & Portfolio Overlaps

- **Tracked universe prior to onboarding:** Zero `NVDA` artifacts in `docs/thesis/`, `data/analysis/NVDA*`, or `~/.cache/filings/portfolio/NVDA`. However, `NVDA` is already curated in `data/analysis/screener_universe.json` (`ai_networking_silicon`) and ranked **#4 (`FAT_PITCH`, composite `91.8`, quality `97.3`)** in `data/analysis/screener_public.json` (`2026-12-08`).
- **Existing portfolio `ai_capex` exposure (`ANET` + `GOOG`):** Per `data/holdings_details.json` and `data/fund_data.json`, `ANET` and `GOOG` together constitute `~52%` of total fund value (`VT` adds look-through mega-cap tech exposure), sitting just below `risk_policy.json`'s `ai_capex` cluster `warn: 0.60` (`critical: 0.75`).
- **Cross-ticker competitive read-throughs (follow-ups only; peer files untouched):**
    - `ANET`: NVIDIA Spectrum-X directly competes with Arista EtherLink inside AI back-end Ethernet fabrics, while `ANET.json` flags Q3 NVDA networking `>$21B` (which remains transcript-only in NVDA's own SEC filings; Q1 FY27 SEC Ex. 99.1 confirmed `$14.8B`).
    - `GOOG`: Alphabet's external TPU-system sales (Q3 Cloud `+103% YoY`, `$13.3B` TPU-heavy inventory) and Broadcom's `$125B` FY27 AI guidance directly challenge NVIDIA's hyperscaler merchant share, while both `GOOG` (`$924.4B` commitments) and `NVDA` (`$668B`) share correlated `ai_capex_bust` exposure.
    - `AEHR` / `CBRS`: AEHR supplies AI burn-in systems (unnamed second AI accelerator supplier FOX-XP evaluation cell); CBRS closed long (`CLOSE_LONG`) in Nov 2026 after OpenAI delivery shortfalls while NVDA expanded OpenAI lease credit guarantees (`$105B` SB Energy).

---

## Variant Perception & Fermat–Pascal Scenario Inputs

- **Core thesis:** The market is discounting a real governance/regulatory shock and cyclical margin peak (`74.8%` → `71–72%`), pushing NVDA into an optically cheap trailing valuation. However, unlike pure-play cyclical hardware vendors, CUDA + NVLink/NVSwitch + Vera Rubin + Spectrum-X create steep rack-scale switching costs across frontier training and sovereign/enterprise AI factories — **provided** DOJ/BIS/ICFR investigations resolve via monetary fines/monitorship rather than structural product bans or restatements, and **provided** `$390B` supply commitments do not collide with a sharp AI capex digestion cycle.
- **Starting EPS anchor (`overrides.eps: 8.36`):** TTM Operating Non-GAAP EPS (including SBC, stripping `$30.97B` equity marks).
- **Proposed 5-year scenarios (`macroState: ai_capex_*`):**
    - **Bull (`prob: 0.20`, `epsCagr: +0.20`, `exitPe: 24.0`):** Governance/ICFR remediated cleanly without material BIS/DOJ disruption; Vera Rubin & Rubin Ultra sustain `70%+` gross margins; Hugging Face/Groq inference stack compounds sovereign & enterprise adoption; FY32 EPS `~$20.80`, terminal price `~$499`.
    - **Base (`prob: 0.50`, `epsCagr: +0.08`, `exitPe: 18.0`):** Q4 FY27 & FY28 Rubin ramp delivers strong revenue, followed by steady deceleration (`+6%` Hyperscale CAGR, `+11%` ACIE/sovereign moderated by retained-ownership leasing, `+9%` Edge/Graphics → `$631.64B` FY32 revenue) as custom ASICs (TPU/Broadcom/Trainium) and AMD MI400 absorb inference share, gross margin normalizes to `~64–66%` (`45%` net margin), share buybacks shrink diluted shares modestly (`24,186M` → `23,150M`), and persistent regulatory/ICFR governance discount caps exit multiple at `18x`; FY32 EPS `$12.28`, terminal price `~$221`.
    - **Bear (`prob: 0.30`, `epsCagr: -0.10`, `exitPe: 12.0`):** AI capex digestion hits simultaneously with custom-ASIC pricing pressure (`GM < 62%`), overseas leasing locks up capital, and `$203B` FY28 supply commitments + `$105B` OpenAI/SB Energy guarantee + equity-book markdowns trigger severe negative operating leverage or material DOJ/export-control penalties/restatement; FY32 EPS `~$4.94`, terminal price `~$59`.

---

## Adversarial Red Team Case

An independent adversarial review argued why buying NVDA at `~15x` Operating EPS / `~7.5x` consensus forward EPS risk-adjusts into a **cyclical and governance value trap**:

1. **Peak-Cycle Cyclicality & `$668B` Negative Operating Leverage:** Consensus forward P/E embeds `~2x` TTM operating EPS at peak `~75%` gross margins. Yet NVDA is no longer fabless-agile: `$390B` supply/capacity commitments (`$203B` due FY28, `$92B` FY29), `$74B` uncommenced 20-year DC leases, `$39.72B` on-hand inventory (`4.15x` raw-material jump), and `$118B` guarantees invert operating leverage violently if hyperscaler or neocloud capex pauses even `25%`.
2. **Circular Vendor-Financing & `69.2%` Cash Conversion:** TTM GAAP net income includes `+$30.97B` pre-tax marks on correlated AI equities; 9M FCF lagged Non-GAAP net income by `$50.7B` (`-$42.6B` AR surge to `$81.03B`, 64 DSO, 35% of AR in two customers); net liquid cash ex-equities is only `+$21.14B` (`$53.51B` cash/debt securities minus `$32.37B` LT debt) after `$58.1B` in 9M equity/VC purchases (`$109.75B` total book) and `$61.2B` buybacks near highs. Meanwhile, ACIE (`+195% YoY`) and OpenAI indirect concentration are supported by NVDA's `$105B` SB Energy lease credit guarantee and `$32B` neocloud agreements.
3. **Governance Collapse, ICFR Material Weakness & Forced Leasing Overhaul:** Reinstating CEO Huang 11 days after accepting his resignation for "lack of candor" signals weak board independence; Speak Up Hotline escalation failures, PwC FY26 ICFR non-reliance, active NDCA grand jury subpoena / DOJ / SEC / Commerce probes, and `"reasonably possible and could be material"` Taiwan export-control penalties remain unresolved. Furthermore, the `2026-12-10` forced shift to retained-ownership overseas leasing converts upfront cash sales into capital-intensive, ratably recognized leases carrying 2–3 year hardware obsolescence risk.
4. **Gross Margin Inflection & Custom ASIC Erosion:** Q4 FY27 GM guidance already drops `~330 bps` to `71.0%–72.0%`. Broadcom (`$125B` FY27 AI guidance, Dec 9), Google external TPUs, AWS Trainium, and AMD MI400 directly attack inference cost-per-token where CUDA lock-in is weakest.
5. **Antitrust & Portfolio `ai_capex` Concentration Trap:** DOJ antitrust inquiries (`Groq $17B`, `Hugging Face $11.9B` HSR/EU/DOJ review, bundling) meet a fund that already holds `~52%` direct weight in `ANET` + `GOOG` — where NVDA competes with both holdings in good times and correlates toward `1.0` on the downside during `ai_capex_bust`.

**Load-bearing bull assumptions under attack:** (1) `$8.36` TTM EPS as trough rather than cycle peak; (2) ACIE `+195%` as independent rather than vendor-financed demand; (3) Nov 22 reinstatement as "crisis over"; (4) `75%` gross margin durability amid rack-scale BOM + Broadcom/TPU scaling; (5) `$227.3B` buyback authorization defending the stock when net liquid cash is `$21.1B` and leasing/commitments compete for cash.

---

## Claim-to-Source Map (Confirm-Pass Verified)

All 11 SEC claim groups **PASSED** independent `scripts.analysis.filings_adapter verify --ticker NVDA --doc <DOC>` at **80% confidence** (`numbers_anchored: True`; threshold `>= 0.60`), plus direct SEC EDGAR verification of Exhibits 99.1/99.2/99.3.

| Claim Group                         | Quantitative / Governance Anchor                                                                                                                                                                                                                                           | Primary Source & Locator                                                                      | Confirm Pass             |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | ------------------------ |
| **1. Q3/9M FY27 Revenue**           | Q3 `$115,844M` (`+103% YoY`); Compute & Net `$105,970M`; Graphics `$9,874M`; 9M `$293,681M` (`+99% YoY`)                                                                                                                                                                   | Q3 FY27 10-Q (`0001045810-26-000101`), `s_0002`, Note 13 `s_0002_c41`, MD&A `s_0003`          | PASS 80% (`True`)        |
| **2. Q3/9M Profitability & EPS**    | Q3 GM `74.8%` (9M `74.9%`), OpInc `$77,520M` (9M `$194,791M`), GAAP NI `$65,287M` (`$2.70` on `24,186M` sh; 9M `$183,297M` / `$7.55`)                                                                                                                                      | Q3 FY27 10-Q (`0001045810-26-000101`), `s_0002`, `s_0003_c17`                                 | PASS 80% (`True`)        |
| **3. Cash Flow & Equity Marks**     | 9M equity-sec gains `$25,474M` (`$1,767M` Q3); 9M OCF `$122,675M` (`$48,253M` Q3), CapEx `$8,856M` (`$4,422M` Q3), eq. purchases `$58,100M` (`$15,696M` Q3)                                                                                                                | Q3 FY27 10-Q `s_0002` + `0001045810-26-000088` Ex. 99.2/99.3 (Q3 standalone)                  | PASS 80% (`True`)        |
| **4. Oct 25 Balance Sheet & Debt**  | Cash/equiv `$29,089M`, mkt debt `$24,423M`, mkt eq `$44,219M`, non-mkt `$65,528M`, AR `$81,033M`, inv `$39,724M`, LT debt `$32,371M` (`$25B` Jun '26 notes), equity `$266,666M`                                                                                            | Q3 FY27 10-Q (`0001045810-26-000101`), `s_0002`, `s_0003_c20`                                 | PASS 80% (`True`)        |
| **5. Commitments & Guarantees**     | `$518B` commitments (`$390B` supply incl. `$203B` FY28 / `$92B` FY29, `$74B` leases, `$28B` cloud, `$20B` eq, `$6B` CapEx), `$32B` neocloud, `$118.0B` guarantees (`$105.0B` SB Energy/OpenAI `4.25 GW` + `3.8 GW` opt.)                                                   | Q3 FY27 10-Q (`0001045810-26-000101`), Note 10 `s_0002_c27–c32`                               | PASS 80% (`True`)        |
| **6. Customer Concentration**       | Q3 direct `14%/11%/11%`; 9M `13%/12%/12%/11%`; indirect note flags one AI research & deployment co. via cloud                                                                                                                                                              | Q3 FY27 10-Q (`0001045810-26-000101`), `s_0003_c15–c16`                                       | PASS 80% (`True`)        |
| **7. Poolside & Hugging Face**      | Poolside `$6.6B` Aug '26 (`$4.0B` payable, `$5.3B` GW, `$1.2B` intang.); pending Hugging Face `~$11.9B` cash (Sep '26)                                                                                                                                                     | Q3 FY27 10-Q (`0001045810-26-000101`), Notes 15–16 `s_0002_c44–c45`                           | PASS 80% (`True`)        |
| **8. Buybacks & Dividend**          | 9M `303M` shares / `$62.1B` (`100M` / `$22.2B` Q3), `$227.3B` auth left; dividend `$0.01 → $0.25/qtr` (`$6.0B` Q3, `$12.3B` 9M)                                                                                                                                            | Q3 FY27 10-Q (`0001045810-26-000101`), `s_0002_c40`, `s_0003_c19`                             | PASS 80% (`True`)        |
| **9. Governance, ICFR & Probes**    | Nov 8 probe (Megaspeed/Puri/export), Nov 11 resign, Nov 22 reinstate, Item 4 ICFR material weaknesses & PwC FY26 non-reliance (no restatement), Dec '25 NDCA grand jury, DOJ/SEC/Commerce/state probes, Taiwan export review ("reasonably possible and could be material") | Q3 FY27 10-Q (`0001045810-26-000101`), `s_0003_c07–c09`, `s_0005`, `s_0007`, `s_0002_c36–c37` | PASS 80% (`True`)        |
| **10. CEO/Exec Comp Restructuring** | Huang forfeited `~$189M` unvested equity; `$1` salary, no bonus/FY28 grant; `$15M` retention RSUs ×4 execs; Kress `$250K` stipend + `$20M` RSUs                                                                                                                            | Dec 9 8-K (`0001045810-26-000100`), Item 5.02 `s_0001`                                        | PASS 80% (`True`)        |
| **11. FY26 10-K & Groq Deal**       | FY26 rev `$215,938M` (DC `$193,737M`: Compute `$162,361M`, Net `$31,376M`); FY25 `$130,497M`; FY24 `$60,922M`; FY26 direct cust `22%/14%`; Groq `$17.0B` (`$13B+$4B`)                                                                                                      | FY2026 10-K (`0001045810-26-000021`), Note 2 `s_0022_c28`, Note 16 `s_0022_c56`               | PASS 80% (`True`)        |
| **12. 4Q Operating EPS & Q4 Guide** | Q4 FY26 `$1.59`, Q1 FY27 `$1.87`, Q2 FY27 `$2.22`, Q3 FY27 `$2.68` (`$8.36` TTM); Q3 Hyperscale `$60.1B`/ACIE `$47.5B`/Edge `$8.2B`; Q4 guide `$130B ± 3%`, GM `71–72%`, OpEx `$11.0B/$10.7B`, `$0` China DC compute                                                       | SEC EDGAR Ex. 99.1/99.2/99.3 (`0001045810-26-000019`, `-000051`, `-000073`, `-000088`)        | Direct SEC Exhibit Match |
| **13. Official Q3 IR Transcript**   | Q3 total networking `>$21B` (not Ethernet-only), Vera Rubin `~$20B` debut quarter, Lambda Photonics CPO `>10,000 GB300 GPUs`, pre-leasing FY28 outlook `~75% YoY` revenue growth & `72%–73%` GM recovery (`2026-11-17` call, prior to Dec 9/10 disclosures)                | Official IR Transcript PDF (`s201.q4cdn.com/.../NVDA-3Q27-Earnings-Transcript.pdf`)           | Verbatim PDF Match       |

**Primary Web Sources (non-SEC):**

- `2026-12-10` House Permanent Select Committee on Intelligence hearing coverage (AP/OPB/GVWire/SiliconANGLE): Huang announced transition for overseas regional cloud providers from outright sales to retained-ownership leasing with _Fleet Intelligence_ tracking and physical inspections starting with Vera Rubin.
- `2026-12-09` Broadcom Q4 FY2026 earnings release & call (`broadcom.com` / Futurum): FY26 Q4 AI semiconductor revenue `$22.3B` (`+245% YoY`), Q1 FY27 AI guide `$26.0B`, FY27 full-year AI revenue guide raised to `$125B` across four XPU/networking customers.

---

## Open Questions & Unverified Claims

1. **Pre-Leasing Nov 17 FY28 Outlook Durability (Transcript Quarantine Cleared):**
    - Verified verbatim in NVIDIA's official IR transcript PDF (`https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf`, `2026-11-17`): Q3 total networking exceeded `$21B` (InfiniBand + Spectrum-X Ethernet + NVLink + DPUs), Vera Rubin generated nearly `$20B` in its debut quarter, Lambda deployed `>10,000 GB300 GPUs` on NVIDIA Photonics CPO switches, and management guided FY28 revenue growth to `~75% YoY` with gross margins recovering to `72%–73%` after a Q4 trough (`71%–72%`). **Caveat:** the Nov 17 call predated the `2026-12-09` ICFR 10-Q and `2026-12-10` overseas retained-ownership leasing overhaul; it remains open whether management revises FY28 growth or GM guidance at Q4 FY27 earnings.
2. **Scope & Outcome of Federal / Board Probes:** Findings of the independent Board counsel probe, NDCA grand jury subpoena (Megaspeed), SEC/DOJ/Commerce/state probes, and exact size/timing of any fine or monitorship from the Taiwan deliveries export-control review (`"reasonably possible and could be material"`).
3. **ICFR Remediation Timeline:** How quickly NVIDIA remediates its `"tone at the top"` and Speak Up Hotline material weaknesses, and whether PwC issues an unqualified FY2027 ICFR opinion without discovering any accounting restatement.
4. **Overseas Leasing Accounting & Capital Intensity:** Exact GAAP revenue-recognition deferral, CapEx/PP&E balance-sheet expansion, depreciation schedule, and overseas customer retention under the `2026-12-10` regional-cloud leasing model.
5. **Counterparty Credit & Commitment Cancelability:** True standalone cash burn and funding visibility of OpenAI (`$105.0B` SB Energy Ohio guarantee + indirect revenue concentration) and neocloud partners (`$32B` commitments, `$109.75B` equity book), plus exact non-cancellable vs. adjustable terms inside the `$390B` supply commitment book.
6. **Antitrust Outcomes:** DOJ/EU HSR disposition of the `$11.9B` Hugging Face acquisition (H1 2027) and DOJ scrutiny of the `$17B` Groq license/acqui-hire and GPU/networking bundling.

---

## Falsifiers & Candidate Dated Predictions

| Prediction ID                       | Falsifiable Claim                                                                                                          | Target Date  | Initial Prob | Basis / Thesis Role                                                                     |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ------------ | -----------: | --------------------------------------------------------------------------------------- |
| `nvda-q4fy27-revenue-guide`         | Q4 FY2027 revenue lands `>= $126.1B` (low end of `$130.0B - 3%` 14-week guide)                                             | `2027-03-05` |       `0.75` | Tests near-term Rubin ramp execution and demand conversion                              |
| `nvda-icfr-no-restatement-2027`     | FY2027 Form 10-K is filed without any restatement of prior-period financial statements                                     | `2027-04-15` |       `0.80` | Tests whether ICFR material weaknesses stay contained to control/governance disclosures |
| `nvda-no-material-doj-monitor-2027` | Through CY2027, neither DOJ/BIS/SEC imposes `>= $5B` in fines/forfeitures nor forces a CEO removal or criminal guilty plea | `2027-12-31` |       `0.65` | Core regulatory/governance tail-risk falsifier                                          |
| `nvda-fy28-gm-floor`                | Full-year FY2028 GAAP gross margin stays `>= 67.0%`                                                                        | `2028-03-15` |       `0.60` | Base-driver falsifier; tests Rubin BOM + custom-ASIC pricing defense                    |
| `nvda-fcf-conversion-fy28`          | FY2028 Free Cash Flow is `>= 65%` of FY2028 Non-GAAP net income                                                            | `2028-03-15` |       `0.55` | Base-driver falsifier; tests AR/inventory + overseas leasing capital drag               |
| `nvda-dc-growth-fy28`               | FY2028 Data Center revenue grows `>= +15% YoY`                                                                             | `2028-03-15` |       `0.70` | Base-driver falsifier; tests whether `$203B` FY28 supply commitments clear              |

---

## Action Items

1. Register `NVDA` in `data/analysis/watchlist.json` (`["AEHR", "CBRS", "NVDA"]`).
2. Author `data/analysis/NVDA.json` (with `overrides.eps: 8.36`, `horizon: 5`, `position.shares: 0`, `maxWeight: 0.05`, `macroState: ai_capex_*`, `drivers` on `base` scenario, `WATCH` journal entry), `data/analysis/NVDA.evidence.jsonl` (with `confirm_confidence >= 0.60` on all SEC records), and `docs/thesis/NVDA.md` (with QMJ scorecard and matching scenarios).
3. Run `venv/bin/python -m scripts.analysis.sync_configs --ticker NVDA` to populate live `market`, `risk`, `derived`, `NVDA.history.json`, and `index.json`, then backfill the exact dated valuation snapshot into `decision_journal[0].situation` and thesis §8.2.
4. Run `verify_thesis --ticker NVDA --json`, `belief_gap --ticker NVDA`, `calibration_report --ticker NVDA`, the fresh-context Blind Checker pass, focused Jest/Pytest suites, and `make precommit-fix`.
5. **Cross-ticker follow-up (completed `2026-12-11`):** Added `"NVDA"` to `data/analysis/risk_policy.json` (`ai_capex` cluster, commit `5f35abceb`) and audited `ANET`'s Q3 NVDA networking `>$21B` / Lambda CPO `>10,000 GB300` citation against NVIDIA's official `q4cdn.com` Q3 FY27 transcript PDF (confirmed verbatim).
