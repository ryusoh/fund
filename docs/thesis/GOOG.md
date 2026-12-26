# GOOG – Investment Thesis

- **Ticker / Name**: GOOG – Alphabet Inc.
- **Date**: 2025-11-15
- **Last updated**: 2026-12-26 (corrected cash flows and refreshed sum of the parts, §8.2)
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5% (approx. long-run equity market return)
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [Cloud AI & Hyperscale Infrastructure](industry/cloud-ai-ecosystem.md)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 10000
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/GOOG.json` (`position` block, synced from holdings by `sync_configs`). Do not hand-copy numbers here.
    - Constraints: min 0.0, max 0.25
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/GOOG.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Google Services (Search, YouTube, Network, Android, Maps, Play, hardware, subscriptions)**
      Global search and advertising, online video (YouTube), mobile/desktop platforms (Android, Chrome), app store (Play), subscriptions (YouTube Premium, YouTube TV, Google One, Workspace consumer tiers), and first-party hardware (Pixel, Nest).
    - **Google Cloud (GCP + Workspace)**
      Infrastructure and platform cloud services (compute, storage, networking, data/analytics, ML/AI), plus SaaS (Workspace).
    - **Other Bets (Waymo, Verily, etc.)**
      Long-dated “moonshots” in autonomous driving, health/biology, logistics, and frontier tech.

- Geography / customer concentration:
    - Roughly half of revenue from the U.S., half from international markets.
    - Extremely diversified advertiser base; no material single-customer revenue dependence.
    - Some dependence on large distribution partners (e.g. Apple) for default search placement.

- Business model in one sentence:
    - Alphabet monetizes global attention, intent, and data via high-margin advertising, cloud/AI infrastructure, and subscription/platform services, reinvesting cash flows into AI, infra, and optionality bets.

### 1.2 Why this is in my universe

- Thesis type:
    - Quality compounder with AI/cloud growth and embedded options, priced like a mature mega-cap tech name.

- My edge / variant perception vs market:
    - Market still values Alphabet primarily as a maturing search/ads business; I see:
        - Under-appreciated **Cloud** earnings power and AI platform value.
        - **YouTube** as a structurally advantaged TV/streaming + subscription asset.
        - **Waymo/Other Bets** as cheap long-dated options with non-zero probability of becoming the next large leg.
        - Regulatory risk as serious but more likely to result in behavioral remedies and fines than value-destroying breakups.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/GOOG.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

Valuation-relevant context (as of thesis initiation, Nov 2025): net cash >$100B.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **Scale and data**: unmatched breadth and depth of search queries, web index, and user signals.
    - **Network effects**: more users → better results → better ROI for advertisers → more advertisers → better ads ecosystem.
    - **Distribution and defaults**: Android, Chrome, and paid default deals (e.g. Safari) keep Google front-and-center.
    - **AI and infra**: in-house TPUs, leading foundation models (Gemini, etc.), best-in-class data center infrastructure.
    - **Ecosystem**: Maps, Gmail, Drive, Photos, Docs, YouTube, Play Store – all reinforcing each other and increasing switching costs.
    - **Brand**: “Google” as a verb; strong trust/recognition in search, mail, maps, and video.

- Moat durability:
    - Likely durable over 10+ years:
        - User habit + default inertia + quality advantage in search and video.
        - Enormous AI/infra investments are hard to replicate.
    - Could be eroded by:
        - Regulation limiting defaults, bundling, or data use.
        - New AI interfaces/agents that bypass traditional search results pages.
        - Platform shifts (AR/VR, new OS layers) where Google fails to secure strong distribution.

### 2.2 Unit economics & returns

- Unit / contract economics (conceptual):
    - Ads:
        - Near-zero marginal cost per additional impression/click once infra/ranking systems are in place.
        - Very high incremental margins on additional ad revenue.
    - Cloud:
        - High upfront capex and R&D; strong operating leverage as utilization grows.
        - Margins scale into high-teens to ~30% range at mature scale.
    - Subscriptions:
        - High gross margin, relatively low incremental cost per subscriber.
    - Hardware:
        - Lower margins, but strategic to showcase AI and tightly integrate services.

- Returns on capital:
    - Very high ROIC in Services; reported ROIC diluted by heavy R&D and Other Bets losses.
    - Cloud ROIC rising as it scales and becomes consistently profitable.

- Cyclicality:
    - Ads: cyclical with macro and marketing budgets; can see declines in recessions.
    - Cloud: secular growth but can slow in downturns; typically more resilient than ads.
    - Other Bets: largely independent of macro (R&D-driven), but affect reported margins.

### 2.3 Management & capital allocation

- Management quality:
    - CEO Sundar Pichai: strong product/engineering background, has overseen the AI-first transition.
    - Experienced finance and product leadership; DeepMind and Google Research as AI “engines.”

- Capital allocation:
    - Historically large buybacks and a modest dividend, but the 2026 AI buildout has paused repurchases and introduced common/preferred equity and debt funding.
    - Heavy **R&D, capex, and TPU-system inventory** for AI and Cloud infra; per-share returns now depend on FCF recovery and realized infrastructure ROIC.
    - Buybacks are a residual use of cash after investment and dividends, not a permanent assumption.
    - M&A: mostly small/tuck-in deals; large deals limited by antitrust scrutiny.

- Alignment:
    - Dual-class shares with founder control; long-term orientation, but some governance discount.
    - Management incentives tied to long-term equity value.

**Management claim tracker** · [Q2 call](https://abc.xyz/investor/events/event-details/2026/2026-Q2-Earnings-Call-2026-GgTAq7Is0z/default.aspx) and [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx)

| Claim                   | Q2 2026                                                                 | Q3 2026                                                                                                         | Next test                                                                 |
| ----------------------- | ----------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| Infrastructure spending | Raised FY2026 capex guidance to $195–205B.                              | **Continued.** Reaffirmed the range and expected a further increase in 2027.                                    | Compare FY2026 cash purchases of property and equipment with the range.   |
| Cloud capacity          | Planned to rent more compute in Q3 and expected modest margin pressure. | **Narrowed.** Usage began late in Q3. Management expects more usage and margin pressure in Q4.                  | Test the 30% Cloud margin threshold alongside TPU sales and inventory.    |
| TPU systems             | Procurement follows customer commitments.                               | **Partly supported.** A filed lease identifies Google as seller. Annual deliveries and margin remain uncertain. | Compare Cloud growth with inventory, collections, returns and new equity. |

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - Continual growth in global digital ad spend and shift from offline → online.
    - Increases in **YouTube** consumption (especially CTV and Shorts).
    - Enterprise adoption of **Google Cloud** for data/analytics/AI workloads.
    - Growth in paid subscriptions (YouTube Premium/TV, Google One, Workspace).

- Price / mix:
    - Higher effective ad pricing via better AI targeting and optimization.
    - Mix shift toward higher-value ad formats (shopping ads, CTV, performance campaigns).
    - Cloud mix toward higher-margin platform and AI services vs commodity compute/storage.

- Margin drivers:
    - Operating leverage in Cloud and Services as revenue grows faster than core fixed costs.
    - Productivity and infra efficiency gains from AI (e.g. code gen, ops).
    - Opex discipline vs 2020–22 era (headcount/cost growth controlled).

- Balance sheet:
    - Substantial liquidity remains, but “net cash” alone no longer describes the funding regime: AI investment can exceed operating cash flow and require external financing.
    - FCF after capex, contractual commitments, depreciation, and diluted share count are the core per-share value drivers.

- Optionality:
    - **Waymo**: scalable robotaxi/logistics business.
    - Health/biology (Verily, Calico), logistics (Wing), other AI-native products.
    - External monetization of TPUs / AI infra to third parties.
    - Potential structural unlock (clearer segment disclosure or partial spin-outs).

### 3.2 Risk map and thesis killers

- Structural risks:
    - Antitrust and regulation:
        - Changes to default search deals, app bundling, or ad tech integration.
        - Possible structural remedies (forced divestitures) in the extreme.
    - AI disruption:
        - Agents or competing AI search experiences meaningfully displacing Google’s search funnel.
    - Platform shifts:
        - New OS/runtime layers (AR/VR, “super-apps”) where Google is not the default.

- Financial risks:
    - Deep or prolonged global ad recession.
    - Cloud price wars compressing margins and slowing growth.
    - Persistent high capex with underwhelming revenue/earnings response.

- Governance / headline risks:
    - Content moderation, misinformation, and brand safety issues on YouTube and Search.
    - Data privacy and security incidents.
    - Talent loss in AI/engineering.

- Explicit thesis-kill triggers:
    - Sustained global search share loss (e.g. <75%) or visible shift of ad spend to alternative AI/search channels.
    - Google Cloud revenue growth falling to low single digits for several years with no credible recovery path.
    - Major regulatory outcome that structurally breaks core integration (e.g. forced separation of ad tech and search) in a value-destructive way.
    - Multi-year EPS growth ≤3% without clear new growth drivers.

---

## 4. Scenario Design – Fermat–Pascal Three States

This section documents how the GOOG `scenarios` block is chosen and why.

### 4.1 Shared baseline assumptions

Use $11.22931 of normalized FY26 earnings. Start with $168.59B EBIT plus $2.60B net financing income, apply 19% tax and divide by 12.348B fully converted shares. Exclude volatile investment gains, including $127.282B through September. Reserve preferred payments in the financing bridge and avoid a second deduction on the converted basis. FY26 is an estimate. The next five years run through FY31, covering commissioning without assuming a second successful replacement cycle. Two growth stages reproduce FY28 and FY31 diluted EPS. Additional dilution is zero because issuance enters shares.

Start from a judgmental 20/60/20 prior. Shift five central points to downside because fixed commitments, concentrated ad earnings and financing needs interact. Shift five more to upside because customers can buy complete systems as well as rent compute. Classify joint success under hosted demand first. The five paths and their valuation tests appear in §8.2. Business survival remains a separate question.

For each path, value operating cash after FY31, add net cash after reserves and realizable outside stakes, then divide by closing shares. Weight these prices within each state. Fit the exit multiple to the resulting price and pooled FY31 EPS. Growth after FY33 depends on incremental returns through FY33. See the December 26 correction in §8.2 for the annual assumptions and rate sensitivity.

### 4.2 Bull Case – High utilization and system deliveries

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: 0.15922531
    - `growth.nearTermCagr`: 0.11955081 (`nearTermYears`: 2)
    - `valuation.exitPe`: 17.499479

- EPS CAGR rationale (15.922531%) — Cloud services reach $498.30B and systems $84B. At $1,213.41B sales, 23.15% net margin and 12.813B shares, FY31 EPS reaches $21.93.
- Exit PE rationale (17.499479x) — Operating flows through FY40 add $111.58 per share, residual value $257.78 and stakes $16.54. Deduct $2.23 for debt net of cash after reserves. The weighted exit is $383.68 before dividends.

### 4.3 Base Case – Two paths to cash recovery

- JSON mapping:
    - `prob`: 0.50
    - `growth.epsCagr`: 0.02085262
    - `growth.nearTermCagr`: 0.00716314 (`nearTermYears`: 2)
    - `valuation.exitPe`: 14.062855

- EPS CAGR rationale (2.085262%) — A 3 to 2 mix of continued building and restraint gives FY31 sales of $878.19B, including $362.47B Search, $269.50B Cloud services and $57B systems. At 17.23% net margin on 12.484B shares, EPS reaches $12.12.
- Exit PE rationale (14.062855x) — Cash flows contribute $76.50 per share, residual value $78.93 and stakes $16.99. Deduct $2.00 for funding and reserves. The weighted exit is $170.42.

### 4.4 Bear Case – Persistent underutilization

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: -0.18985753
    - `growth.nearTermCagr`: -0.24532067 (`nearTermYears`: 2)
    - `valuation.exitPe`: 13.924608

- EPS CAGR rationale (-18.985753%) — Erosion and idle compute leave a 10.66% EBIT margin. FY31 sales of $547.75B at 7.83% net margin on 12.610B shares give $3.40 EPS. Funding requires $52.4B new equity.
- Exit PE rationale (13.924608x) — Cash flows contribute $24.07 per share, residual value $20.81 and impaired stakes $8.41. Deduct $5.94 for funding and reserves. The exit is $47.35.

## 5. Quantitative Summary & Model Check

The canonical scenario engine uses diluted earnings, with zero additional dilution. Compare its return with the 6.5% benchmark and 12% hurdle. Check the dated cash bridge and sum-of-the-parts valuation in §8.2 before sizing. The sum of the parts uses the same 60/40 central forecast and separates hosted services from TPU sales. Its reconciliation isolates the effects of discounting, ownership, financing and scenario weights.

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

The December 26 stress breaches the single-name loss budget including the two-point tolerance. At the dated reference price in §8.2, an 83.63% loss before dividends limits weight to about 11.96% under the 10% NAV loss budget. This stress ceiling is separate from the 25% hard cap and zero scaled Kelly. Keep the trim decision under review. No trade or change in policy.

- Target weight range:
    - Normal target: 5–10% of portfolio.
    - Max allowed (constraints): 25% (`core_compounder` tier).
    - Model-justified max: pipeline-owned scaled Kelly, subject to the 25% constraint.

- Entry / add rules:
    - Consider adding / overweighting when:
        - Scenario-weighted 5-yr expected CAGR ≥ 10–12% (e.g. price corrects materially with thesis intact).
        - Multiple compresses (e.g. forward PE low-20s or below) without structural deterioration.
        - Evidence shifts probabilities toward Bull (Cloud/AI outperformance, Waymo/Other Bets traction).

- Trim / exit rules:
    - Trim when:
        - Expected CAGR falls near benchmark (~6–7%) due to price run-up without fundamental upgrade.
        - Position drifts above 15–20% due to outperformance.
        - Valuation stretches (e.g. >30x forward) without a clear acceleration in growth.
    - Consider major reduction/exit when:
        - One or more thesis-kill triggers in 3.2 are hit.
        - Bear-world dynamics clearly playing out (e.g. sustained search share loss, regulatory structural break).

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Mega-cap with enormous daily volume; capacity limits irrelevant for personal portfolio.
- Execution notes:
    - Prefer limit orders, especially around earnings/reg headlines.
    - Stagger entries on volatility spikes; avoid chasing short-term euphoria.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - Search query volume and market share by region.
    - YouTube watch time, Shorts engagement, CTV usage; YouTube ad and subscription revenue growth.
    - Google Cloud revenue growth, backlog, and operating margin.
    - Paid subscription counts (YouTube Premium/TV, Google One, Workspace).

- Financials:
    - Consolidated revenue and EPS growth vs guidance/Street; normalized operating EPS excluding equity-securities marks.
    - Operating margin trends by segment (Services, Cloud, Other Bets), including ex-TPU Cloud growth and product margins if disclosed.
    - TTM FCF, capex and depreciation as % of revenue, assets entering service, and realized infra ROI.
    - Fully diluted share count, preferred/common issuance, debt funding, and buyback pacing.

- Qualitative:
    - AI product progress and user adoption (Gemini, agents, AI features in Search/Workspace/Android).
    - Regulatory developments (DOJ, EU, other jurisdictions).
    - Competitive moves from Microsoft, Amazon, Meta, Apple, TikTok, etc.
    - Management commentary on capital allocation, cost discipline, and AI/Cloud strategy.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - Cloud consistently outgrows peers with rising margins and disclosed ex-TPU services strength.
    - Evidence that AI features increase user engagement, ad monetization, and contribution profit per query.
    - TTM FCF rises for four consecutive quarters while operating margin remains around or above 30%.
    - Waymo or other moonshots reaching commercial scale or high-valuation external funding.

- Signals toward Bear:
    - Sustained decline in search share or monetization.
    - Multi-year slowdown in Cloud to low single-digit growth; margin compression.
    - Prolonged near-zero/negative TTM FCF, rising depreciation faster than revenue, and continued net dilution.
    - Adverse structural regulatory outcomes (e.g. forced separation, strict targeting bans).

- Signals we remain in Base:
    - Search/YouTube growth roughly in line with digital ad market.
    - Cloud growing mid-teens with gradual margin improvement.
    - FCF gradually recovers and share count stabilizes without a return to the former buyback tailwind.
    - Regulatory noise but no game-changing remedies.

---

## 8. Evidence Log & Updates

Append-only log of new information and how it affects Bull/Base/Bear.
Machine-readable records: `data/analysis/GOOG.evidence.jsonl`.

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/GOOG.evidence.jsonl`
- Q3 2026 earnings dossier: `docs/research/tickers/goog-q3-2026-earnings.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-26 – Refreshed sum of the parts and reconciliation

**The central sum of the parts (SOTP) is $120.84 per diluted share.** The canonical method values the same two paths at **$126.26**. Of the **$22.13** gap to **$142.97**, valuation conventions explain **$5.42** and including the high and low outcomes explains **$16.71**. Keep the SOTP as a cross-check with no additional scenario weight. The research and loss-budget holds remain.

The previous $132.58 SOTP used an older mix and growth assumptions. The operating businesses after shared costs fall from $114.03 to $103.91 per share. Applying the old liquidity convention to the refreshed forecast gives $122.46. Reserving $20B for operations at FY26 close takes off a further $1.62. This comparison includes the full forecast revision, so changing Cloud sales alone will not reproduce it.

**Central forecast.** Run `venv/bin/python -m scripts.analysis.goog_sotp` for the [annual parts and reconciliation](../../scripts/analysis/goog_sotp.py). Calculate capacity, utilization, product costs and investment separately in the [annual model](../../scripts/analysis/goog_cash_flows.py). Then weight Build at 30/50 and Restraint at 20/50 in every year. USD billions. The last two columns show free cash flow to the firm (FCFF) with and without consolidated Other Bets. Both expense recurring awards and exclude financing flows.

| FY   | Cloud services | TPU sales | Total Cloud |   Capex |     D&A |    ΔWC | Group FCFF | Core FCFF |
| ---- | -------------: | --------: | ----------: | ------: | ------: | -----: | ---------: | --------: |
| 2027 |        146.242 |    31.360 |     177.602 | 261.000 |  53.583 | 10.172 |    -74.442 |   -65.194 |
| 2028 |        186.910 |    37.800 |     224.710 | 253.200 |  81.588 |  9.916 |    -35.006 |   -25.628 |
| 2029 |        219.418 |    43.680 |     263.098 | 234.400 | 109.940 |  8.975 |     15.705 |    25.105 |
| 2030 |        245.414 |    51.000 |     296.414 | 225.000 | 135.618 |  8.435 |     52.467 |    62.003 |
| 2031 |        269.502 |    57.000 |     326.502 | 221.000 | 157.522 |  7.805 |     82.946 |    92.698 |
| 2032 |        294.748 |    57.730 |     352.478 | 222.000 | 178.583 |  7.121 |    105.841 |   115.872 |
| 2033 |        318.600 |    58.080 |     376.680 | 221.000 | 188.621 |  7.043 |    130.756 |   141.081 |

**Operating values.** Discount year-end FCFF at 9% to FY26 close. Through FY33 use 80% of EBIT plus depreciation less capex and the increase in working capital. Build earns 3.51% on incremental capital and Restraint earns 6.76%. Both fall short of the 8.38% capital cost. Follow the corrected reinvestment rule from FY34 onward. Replacement capex equals depreciation, working capital stays flat and annual cash flow equals FY33 after-tax operating profit. For the group that is $170.18B versus $130.76B of FY33 FCFF while construction continues.

| Business                | PV FY27–33 | PV FY34 onward | Value ($B) | $/share |
| ----------------------- | ---------: | -------------: | ---------: | ------: |
| Search                  |     433.60 |         807.51 |    1241.10 |  100.51 |
| YouTube                 |       9.30 |          75.82 |      85.12 |    6.89 |
| Network                 |       3.00 |           7.21 |      10.21 |    0.83 |
| Platforms and devices   |     -11.10 |          26.37 |      15.27 |    1.24 |
| Cloud services          |     -54.47 |         413.24 |     358.78 |   29.05 |
| TPU systems             |      32.51 |          56.48 |      88.99 |    7.21 |
| Shared AI and corporate |    -224.39 |        -291.91 |    -516.30 |  -41.81 |
| Core after shared costs |     188.44 |        1094.73 |    1283.17 |  103.91 |

These business splits are estimates. Keep the earlier YouTube subscription share (23.5/57.585 of consumer sales) and the allocation table in the superseded SOTP below. Use 54%, 26%, 12% and 23% as relative pre-depreciation margins for the first four lines, rescaled together to match the 46% Services contribution each year. Allocate the first $32B of depreciation using FY26 shares and the balance using capex shares. Assign Cloud's infrastructure to services. Sold systems earn 20% after direct costs, carry their own inventory, payables and receivables, and receive no fleet capex or depreciation. Allocate only the remaining working capital by the earlier percentages. The split within core changes attribution while preserving consolidated cash flow.

**From operations to common equity.** Hold 12.348458B converted shares fixed. Opening net cash of −$9.316B already includes the November Anthropic purchase. Deduct the $20B operating reserve and $8B of Waymo cash once. Include the two restricted equity interests at their December marks after the same 30% and 15% block discounts and 21% tax reserve. Remove all consolidated Other Bets cash flows including their residual (combined PV of −$108.72B). Retain the earlier standalone Waymo assumptions, including 75% ownership, a 12% discount rate and FY29 funding. The remaining Bets cost $2B annually in FY27–32 with no residual. The superseded SOTP below documents the supporting filings and Waymo outcomes.

| Component                                         |  Value ($B) |    $/share |
| ------------------------------------------------- | ----------: | ---------: |
| Core after shared costs                           |     1283.17 |     103.91 |
| Net liquidity after reserves and Waymo separation |      -37.32 |      -3.02 |
| Anthropic                                         |      154.16 |      12.48 |
| SpaceX                                            |       57.83 |       4.68 |
| Waymo                                             |       43.35 |       3.51 |
| Remaining Other Bets                              |       -8.97 |      -0.73 |
| **Common equity**                                 | **1492.22** | **120.84** |

**Why the canonical value is higher.** Change one convention at a time, keeping the central operating paths fixed through the penultimate row. Attribution depends on order. Dollar changes and levels round independently.

| Step                                                                              | Change per share |  Fair value |
| --------------------------------------------------------------------------------- | ---------------: | ----------: |
| Central SOTP at 9%                                                                |                — |     $120.84 |
| Restore consolidated Bets and $8B cash, remove standalone values                  |          −$10.94 |     $109.90 |
| Use 8.38% throughout for operations                                               |          +$10.43 |     $120.33 |
| Use the 6.5% benchmark through FY31 and 8.38% thereafter                          |          +$10.10 |     $130.43 |
| Credit both stakes at unchanged nominal marks in FY31                             |           −$4.64 |     $125.79 |
| Replace opening liquidity and interim FCFF with funded FY31 net cash less reserve |           −$0.29 |     $125.50 |
| Divide by each path's closing shares before averaging                             |           −$1.12 |     $124.38 |
| Reinvest the dashboard's 0.30% annual dividend yield for five years               |           +$1.88 | **$126.26** |
| Use 25% Bull, 50% Base and 25% Bear                                               |          +$16.71 | **$142.97** |

Funded cash includes net interest, dividends paid, issuance and repurchases. The last row weights **$284.27 Bull**, **$126.26 Base** and **$35.08 Bear** in today's dollars. Moving a quarter of the weight from Base to Bull adds $39.50 and moving another quarter to Bear costs $22.79. The upside matters more because the high paths earn enough to keep expanding.

**Sensitivity.** FY34 onward contributes $88.65 of the $103.91 core value. At 8% and 10% the SOTP is $139.61 and $106.06, holding Waymo at 12% and keeping the same investment policy. Revisit replacement costs and the flat-profit assumption if realized utilization or returns move materially.

#### 2026-12-26 – Corrected cash flows and equity value

**Decision.** At the same $289.20 snapshot, the five-year model gives **$142.97 fair value, −7.50% mean-wealth CAGR and zero full and scaled Kelly**. The hurdle value is $111.15. The downside exit implies an 83.63% price loss. Keep the research and loss-budget holds. The previous private review covered a different model. This correction uses the public assumptions below and reconstructs missing annual inputs. It does not inherit that review.

**What changed.** The comparison starts at the actual merge base, `8ec4b671`. The $173.84 figure in the first draft was an intermediate calculation. It never represented the base branch. All rows use the same price, five years, 25/50/25 weights, 0.30% reinvested yield and 6.5% benchmark. The first three rows isolate the original draft's earnings and multiple changes. The remaining rows isolate this correction. Attribution depends on order.

| Calculation                                                                        |  Fair value |
| ---------------------------------------------------------------------------------- | ----------: |
| Main before this PR, 8.05% CAGR and 6.91% scaled Kelly                             |     $310.84 |
| Original draft earnings at main's 28/22/15× multiples                              |     $242.27 |
| Original draft at its own exit multiples                                           |     $167.25 |
| Rebuilt operating and funding paths with the draft's growth and returns, no stakes |     $154.27 |
| Limit reinvestment to demonstrated returns, still excluding stakes                 |     $132.05 |
| Add net Anthropic and SpaceX interests at exit                                     | **$142.97** |

**Five paths.** Figures are FY31 USD billions except percentages and per-share values. Issuance is cumulative FY27–31. Return measures the FY26–33 increase in after-tax operating profit divided by FY27–33 net investment. Exit is the FY31 ex-dividend share price. The [annual model](../../scripts/analysis/goog_cash_flows.py) contains each year's inputs. Run `venv/bin/python -m scripts.analysis.goog_cash_flows` to reproduce the scenario parameters. Run `venv/bin/python -m scripts.analysis.belief_gap --ticker GOOG --price 289.20` on this revision to check the dashboard return and Kelly. The prior high-path capacity and system pricing assumptions are retained.

| Path      | Weight | Cloud services | Systems | Paid hours | Capex |    D&A |   ΔWC |    FCF | Issuance |   EPS |  Return |   Exit |
| --------- | -----: | -------------: | ------: | ---------: | ----: | -----: | ----: | -----: | -------: | ----: | ------: | -----: |
| Hosted    |    15% |          508.6 |    60.0 |      88.0% |   360 | 193.25 | 13.01 | 173.93 |   150.14 | 21.99 |  13.83% | 388.62 |
| Systems   |    10% |          482.9 |   120.0 |      88.0% |   360 | 193.25 | 13.61 | 171.42 |   152.09 | 21.83 |  13.35% | 376.27 |
| Build     |    30% |          292.3 |    60.0 |      61.6% |   255 | 169.15 |  7.70 | 113.32 |   107.44 | 11.92 |   3.51% | 159.40 |
| Restraint |    20% |          235.3 |    52.5 |      50.9% |   170 | 140.08 |  7.96 | 163.53 |     0.00 | 12.43 |   6.76% | 186.94 |
| Erosion   |    25% |          160.9 |    28.8 |      42.5% |   125 | 131.27 |  5.16 |  84.00 |    52.40 |  3.40 | −25.30% |  47.35 |

**Why cash changes.** The [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) identifies six-year equipment lives, a longer facility life, inventory before shipment and near-term rental expense. Management does not disclose product margins or billed hours. The following estimates test the economics of the prior demand paths.

- Allocate 36% of prior capital spending to hosted AI in both high paths, 28% in Build, 24% in Restraint and 18% in Erosion. Use the same $48B/GW and rental schedule below. Cap paid hours at available capacity times 86%, 87.5%, then 88%. Apply 108%, 100%, 95%, 95% and 80% of the annual yield schedule respectively. For the two central paths, split previously forecast Cloud sales into other services, estimated transfers and residual hosted demand. Freeze that demand before testing price or volume. By FY31 this gives $135B of other services in both and $157.31B and $100.29B of hosted demand. These inputs are conditional on earlier forecasts.
- At normal loading, service contribution before depreciation rises from 46% to 56% including rentals and awards. For each dollar lost to idle capacity assume $0.20 of avoided variable costs. A price cut at unchanged volume saves nothing. Non-Cloud Services contributes 46–48% in the high paths, 46% centrally and 44% under erosion. In erosion Search loses 4% annually, other Cloud services grow 8%, and cash capex falls from $240B in FY27 to $125B in FY31. These are stress judgments.
- Charge 72% product cost plus 8% direct expense on systems transferred. Fund 45 days of product sales and 45 net days of forward product cost, holding cost flat after FY33. Add the change to other working capital uses. Sold systems never enter hosted hours, PP&E or depreciation. Cash investment in the group's fleet depreciates starting the next year with half charges at both ends of the six- and twenty-year lives. Build and Restraint both record $53.58B D&A in FY27. The FY31 saving under Restraint becomes $29.07B, down from $40.71B.
- Start every path with −$9.32B net cash after the November investment and preferred reserve. Use 20% tax, 3.2% cash yield and 4.6% on $141.118B debt. Pay the cash equivalent of recurring awards once and grow $0.88 dividends 4% a year, flat in Erosion. Raise equity at $325 in the high paths, $275 centrally and $200 in Erosion to maintain $35B closing cash. These are assumed placement prices. Interim funding must be arranged before the trough. Only Restraint repurchases shares, spending $12.00B, $49.68B and $7.82B in FY30–32 at $250 under the previous limits.
- At FY31 add net cash less one $20B operating reserve and the two restricted investments from the SOTP below. Hold the $211.98B after-tax, block-discounted value flat in nominal dollars. In Erosion use the SOTP's half-value stress because a compute bust can impair the equity portfolio too. No sale proceeds enter funding. No marks enter EPS. At full recovery in all five paths fair value is $144.53. Waymo and the other consolidated businesses remain in operations.

**After commissioning.** Discount FY32–40 operating cash at 8.38% back to FY31. During FY32–33 deduct capex less depreciation plus working capital from after-tax EBIT. Normalize FY26 EBIT to the same 20% tax for the return comparison. The return proxy includes Search and infrastructure still under construction, so it can understate future productivity and cannot establish standalone TPU returns.

In FY34–36 and FY37–40 the high paths reinvest 40% and 34.375% of profit. Limit returns to the lower of the previous stage assumptions and each path's measured return. The same limit applies to the 14% terminal return supporting 3% growth. Where the measured return falls below 8.38%, assume replacement capex equals depreciation, flat working capital and no nominal profit growth after FY33. This values expansion at zero incremental franchise value. Neither central path demonstrated the 17% return previously assumed. A later recovery from underutilization is the main upside risk. Restoring all prior growth and returns with revised operating paths and stakes gives **$165.18**.

Cash after FY40 supplies **56.5%** of weighted value, down from 69.9%. Varying only the perpetual discount rate to 7.38%, 8.38% and 9.38% gives **$158.35, $142.97 and $131.96**. These sensitivities hold interim discount factors and the investment policy fixed. The refreshed SOTP above replaces the earlier $132.58 estimate and receives no extra weight.

**Checks.** Test FY27 hosted demand against at least 85% paid hours and $4.50 realized per paid equivalent chip-hour (15%). Test transferred systems separately against $75B revenue (10%). Leave either unresolved if management does not disclose enough to measure it. Hosted clears its own test with $196.05B combined Cloud sales. Systems clears the old $200B sales and $275B capex thresholds with $235.35B of sales, and still clears them at $221.28B after ten points less utilization and a 10% price cut. That threshold measures scale alone. The FY31 $160B FCF test also admits Restraint.

The first two years of Base EPS grow 0.72% annually on the smoothed path. Operational FY27 EPS is about $11.44 versus vendor $15.47 on an uncertain basis. The FY27 demand and spending assumptions already produce $53.58B depreciation and idle capacity. Compare Base's later 2.09% growth and 14.06× multiple with VT's 4.92% and 18.36× and ANET's 16.95% and 27.64×. The Bull and Base multiples fall below historical P25 because exit value charges replacement and dilution. The trailing cash conversion screen also penalizes the build period. Do not apply it again. A five-year exit leaves later replacement economics inside discounted cash flows. Revisit the low growth assumption if billed hours or contribution margins materially exceed the path.

#### 2026-12-26 – Hosted compute and delivered TPU systems (superseded draft)

The correction above replaces this calculation, its utilization checkpoint and all earlier schedules for the current decision. The record below preserves the original assumptions.

**Decision.** At the same $289.20 snapshot, five-year fair value falls from $173.84 to **$167.25**. Expected annual return moves from −3.81% to −4.55% and scaled Kelly stays at zero. The previous valuation already assumed a large expansion. In the new upside, FY31 and FY32 FCF climb from $142.4B and $210.4B to $172.9B and $248.5B. Even so, the FY31 exit drops from $483.65 to $403.43. More shares and a shorter period of exceptional returns outweigh the faster cash recovery. Keep the loss-budget hold.

**Probability and price.** The earlier 20% upside allowed for rapid absorption. Split that judgment into 15 points for strong hosted pricing and five for a delivery-led outcome. Transfer another five from the previous 35% continued-build branch. The filed sale and lease chain makes the second route credible, but both need power, paying customers and funding. These are mutually exclusive classifications, with joint successes assigned to hosting. The weights are judgment calls. There is no reliable observed frequency. Prior discussions included external forecasts. The incremental capacity and hardware assumptions were developed separately and frozen before rerunning benchmark comparisons. This is a conditional extension of the prior work.

| Outcome                              | Weight | FY31 FCF ($B) | FY33 FCF ($B) | Discounted five-year proceeds per share |
| ------------------------------------ | -----: | ------------: | ------------: | --------------------------------------: |
| Higher hosted yield                  |    15% |         173.9 |         311.8 |                                 $299.78 |
| Faster system deliveries             |    10% |         171.4 |         306.7 |                                 $294.82 |
| Continued construction               |    30% |         125.4 |         167.1 |                                 $162.16 |
| Spending restraint, resilient Search |    20% |         173.4 |         185.1 |                                 $178.77 |
| Structural erosion                   |    25% |          73.8 |          70.2 |                                  $37.43 |

With previous operations, changing probabilities alone produces $183.28. With revised operations, holding the former 20/55/25 weights gives $160.69. The extra five points of upside therefore add $6.56 to the new valuation. At 15/60/25 the result is $154.13. At 30/50/20 it is $180.46. The $132.58 SOTP below remains a separate check on the earlier central forecast, including its non-operating assets. It carries no extra probability.

**Capacity.** The [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) supports rising orders, inventory ahead of delivery and a near-term cost from rented compute. Billed utilization and realized prices remain undisclosed. Start FY26 Cloud at $111.505B, including assumed systems of $10B, hosted AI of $31.505B and other services of $70B. The high case grows other services by 22/20/18/17/15/13/11% over FY27–33. Treat the other cases' split as illustrative. For instance, FY31 central systems of $57B come out of total Cloud revenue of $326.50B.

- Start with 1.05 GW of owned IT capacity. Commission 1.82 GW in FY27, then allocate 36% of prior-year group capex at $48B per installed GW including buildings and power. Use half-year averages. Retire 1.05 and 1.82 GW in FY32–33. Add temporary rentals of 0.37/0.42/0.33/0.20/0.10 GW in FY27–31.
- Use [Ironwood](https://blog.google/innovation-and-ai/infrastructure-and-cloud/google-cloud/ironwood-tpu-age-of-inference/) as a density proxy. Multiply average GW by 921,600 equivalent chips per GW, 8,760 hours, 86/87.5/88% paid hours from FY27 to FY29, then hold at 88%. The assumed net yield per chip-hour falls from $4.25 to $3.80 ($4.10/4.00/3.95/3.90/3.85 in between), with an 8% premium on the hosted path. Compare the [three-year list price](https://cloud.google.com/tpu/pricing) of $5.40. Pricing, installed costs and the mix premium are estimates.
- FY31 requires average capacity of 11.56 GW. At full load with 1.09 power usage effectiveness this implies about 110 TWh in a year. This is a physical feasibility test. Rental charges, power and recurring awards are inside the assumed pre-depreciation service contribution of 46/49/52/54/56/56/56%. In the two routes, FY31 AI service sales are $345.85B and $320.23B. Add $162.71B in other services in each.

**Hardware.** The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) recognizes hardware and embedded software upon transfer of control, net of estimated returns. Keep installation, support and extended warranty in services. Treat sold systems as inventory. Exclude them from hosted hours, plant investment and the depreciation schedule. The $6.6B maximum conditional repurchase exposure is a stress. The filing reports immaterial fair value.

[Anthropic's equipment lease](https://www.sec.gov/Archives/edgar/data/2130357/000162828026067168/exhibit1011-sx1.htm) identifies Google as the equipment seller. [Broadcom](https://www.sec.gov/Archives/edgar/data/1730168/000119312526144028/d87999d8k.htm) describes access to roughly 3.5 GW beginning in 2027. The [customer prospectus](https://www.sec.gov/Archives/edgar/data/2130357/000162828026074944/anthropicpbc-424b4.htm) distinguishes a $121.3B Google hosting minimum through July 2033 from an estimated $125–150B of additional compute payable through multiple possible channels. Count only the assumed deliveries and hosted billings. Adding lease payments, customer commitments or backlog again would duplicate demand.

- Assume FY27 Google deliveries via Broadcom of 0.6 or 2.1 GW, plus 0.4 GW from the [initial 500 MW partner project](https://www.blackstone.com/news/press-releases/blackstone-announces-joint-venture-with-google-to-create-new-tpu-cloud/) and 0.3 or 0.4 GW elsewhere. Net sold GW in FY27–33 are 1.30/1.55/1.80/2.10/2.50/2.65/2.80 or 2.90/3.00/3.60/4.30/5.00/5.25/5.50. These require additional contracts. No credit for partner equity.
- The $16.8B multiyear order divided by 0.5 GW implies $33.6B/GW only if the scopes match. Allocate five sixths to delivered systems as a proxy. Start at $28B/GW and lower by $1B annually. At 28% gross margin less 8% direct cost, FY31 deliveries of $60B or $120B generate $12B or $24B before tax. Hardware cost, integration and customer bargaining power limit the margin. The mix and margin remain unreported.
- Start with $6.05B of product working capital. Use 45 days of receivables plus 90 days of inventory less 45 days payable on next year's cost, holding FY33 cost flat for this purpose. Add the annual change to other working capital uses of $10/11/12/12/12/11/10B. Delivery timing matters even when orders are signed.

**High case by year.** USD billions except per-share items and percentages. The following tables weight the two routes 60/40. Search grows 10.5% fading by half a point annually. YouTube ads grow 14% fading to 9%, subscriptions and devices 15% to 10%, Network stays flat and Other Bets grows 15%. In FY31 these four smaller lines supply $82.40B, $109.40B, $29.23B and $3.15B. Services outside Cloud earn 46% before depreciation, rising to 48%. Deduct central costs of $24.76B growing 9% and Bets losses of $8B growing 4%. These contributions include recurring awards.

|   FY | Search | Cloud service | TPU sales | Group sales | EBIT % | Shares (B) |   EPS |
| ---: | -----: | ------------: | --------: | ----------: | -----: | ---------: | ----: |
| 2026 | 258.52 |        101.51 |     10.00 |      504.55 |  33.41 |     12.348 | 11.23 |
| 2027 | 285.66 |        157.45 |     54.32 |      647.29 |  29.96 |     12.374 | 12.39 |
| 2028 | 314.23 |        234.78 |     57.51 |      773.09 |  29.49 |     12.653 | 14.08 |
| 2029 | 344.08 |        316.52 |     65.52 |      910.75 |  29.24 |     12.812 | 16.29 |
| 2030 | 375.05 |        405.80 |     74.50 |     1059.23 |  29.07 |     12.812 | 18.89 |
| 2031 | 406.93 |        498.30 |     84.00 |     1213.41 |  29.35 |     12.812 | 21.93 |
| 2032 | 439.48 |        574.63 |     84.87 |     1343.91 |  28.45 |     12.812 | 23.73 |
| 2033 | 472.45 |        625.04 |     85.36 |     1448.61 |  27.95 |     12.812 | 25.45 |

|   FY |  Capex |    D&A | ΔWC use |    FCF | After awards and dividends | New equity¹ | Net cash |
| ---: | -----: | -----: | ------: | -----: | -------------------------: | ----------: | -------: |
| 2026 | 200.00 |  32.00 |   37.00 | -34.34 |                     -76.97 |        8.77 |    -9.32 |
| 2027 | 285.00 |  53.58 |   15.75 | -53.85 |                    -105.10 |        8.30 |  -106.12 |
| 2028 | 328.00 |  83.10 |   12.10 | -30.92 |                     -90.64 |       90.64 |  -106.12 |
| 2029 | 352.00 | 117.67 |   13.78 |  16.66 |                     -51.87 |       51.87 |  -106.12 |
| 2030 | 360.00 | 155.45 |   13.95 |  87.57 |                      10.38 |        0.00 |   -95.73 |
| 2031 | 360.00 | 193.25 |   13.25 | 172.92 |                      87.20 |        0.00 |    -8.53 |
| 2032 | 355.00 | 231.55 |   11.15 | 248.48 |                     155.21 |        0.00 |   146.68 |
| 2033 | 350.00 | 258.70 |   10.06 | 309.77 |                     209.94 |        0.00 |   356.62 |

¹ FY26 is an estimate anchored to reported nine-month cash flows. The FY26 equity line reconciles prior settlements and is already reflected in opening liquidity. Shares are year-end fully diluted equivalents. FY27–33 issuance settles at year-end in the annual model. EPS checkpoints in the dashboard smooth the path between FY26, FY28 and FY31.

**Accounting and funding.** Start FY27 depreciation on older assets at $41B then $40/36/31/24/17/10B. On FY26 and subsequent spend depreciate 65% over six years and 35% over twenty, starting the following year with a half-year charge. Apply 20% tax from FY27. Reported-style FCF equals earnings plus D&A and noncash awards less incremental working capital and capex. To estimate cash remaining, pay equivalent replacement awards ($40/48/56/64/72/79/85B) and dividends. Reported-style FCF turns positive in FY29. Cash after both charges turns positive in FY30. This branch retains the surplus to repair liquidity.

September liquid assets of $174.714B less $129.823B of debt give $44.891B. Deduct estimated Q4 cash burn of $29.531B, $8.662B of replacement awards, $2.705B common dividends, $3.309B preferred reserve and Google's $10B November placement per the prospectus and [closing report](https://www.sec.gov/Archives/edgar/data/2130357/000162828026075973/ant-20261119.htm). The nine-month $23.338B cash-flow addback differs from $23.9B total stock compensation expense. Estimated net cash is −$7.24B on December 26 and −$9.32B at year-end. Roll only five days into year-end. Treat remaining contingent investments separately. Exclude investment marks and avoid a second Waymo funding deduction while consolidated.

Hold gross debt at $141.118B with a 4.6% coupon and earn 3.2% on cash. Issue at a net $325 to maintain $35B gross cash. Deduct a single $20B operating reserve in the exit bridge. FY27–29 require **$150.81B** of equity or about 464M new shares, $123.21B beyond even full use of the $27.6B remaining September ATM program. This financing is hypothetical. Arrange it before the trough, since FY28 cash would reach −$55.64B before that year's issue. The discipline path alone spends $47.65B and $21.85B on discretionary buybacks in FY30 and FY31. Central issuance and repurchases average different paths.

**Returns and fade.** Divide incremental after-tax operating income from FY26 to FY31 by cumulative net investment in PP&E and working capital. The high case earns 12.9% against 5.8% centrally. The next two years add $39B on about $237B, or 16.5%. These are group proxies, with Search contributing, and cannot establish standalone TPU returns. FY33 EBIT grows only 5.9%. Even 8% subsequent growth at 20% marginal returns requires infrastructure reuse and stronger productivity. There is little support for retaining the old 11% growth at 23% returns once paid hours reach 88%.

For FY34–36 then FY37–40, use the following pairs of annual operating profit growth and incremental returns. Reinvestment equals growth divided by return times after-tax operating profit. The superseded perpetual growth and return assumptions were 3% at 14%, 2.5% at 11% and 2% at 8%, respectively.

| Case    | FY34–36     | FY37–40     |
| ------- | ----------- | ----------- |
| High    | 8% at 20%   | 5.5% at 16% |
| Central | 7.4% at 17% | 4.8% at 14% |
| Erosion | 4% at 10%   | 3% at 9%    |

**What could change the decision.** The high case alone discounts to $297.80 per share at 6.5% including dividends. Keeping the former 11% at 23% then 7% at 18% for the same remaining years gives $328.52 and raises the canonical weighted value to $175.05. Reducing billed utilization by ten points and realized yield by 10% cuts the high case to $234.91 and raises equity needs to $234.60B. Holding FY31–33 capex at $415B with the same depreciation and no incremental output cuts FY31 FCF to $117.92B and value to $288.20. At 20% product gross margin with 75/120/30 days receivables, inventory and payables the high case gives $289.96. Issuing at $200 while holding the dividend per share flat gives $291.11. Losing FY27 Broadcom deliveries only, with full recovery from FY28, gives $297.25. Each of these stresses changes the high branch alone. Even a two-outcome mix of high and central would require roughly 93% high to justify the reference price on dated cash flows. The residual supplies 71% of the high exit.

**Cross-checks.** Weighting the five dated paths gives $168.21. Aggregating to three before valuing gives $168.13, including explicit dividends over 5.013 years. The canonical $167.25 uses five full years with dividend yield reinvestment. At three, four and seven years the dated values are $162.13, $165.17 and $173.23. The direct operating DCF before potential equity proceeds gives $148.11. Its operating discount rate fades from 10.09% to 8.38%. The implied flat rate at the snapshot is 6.19%. Neither an extra haircut to the exit for trailing FCF nor a second dilution charge enters these figures.

For the earlier fiscal comparison at 9% and 3% perpetual growth, count FY26–30 as five full years. Central FCF is −$34.3/−29.7/15.8/69.9/112.1B against the archived public table's −$13.7/−45.4/−11.3/69.9/168.6B. That gives $106.89 versus $161.94. Historical cash economics give $182.51 and a sales-based proxy $217.73. Coverage of the public table is unverified. The sales proxy cannot substitute for contributor-level FCF estimates. Vendor FY27 EPS growth of 20.2% exceeds the smoothed central 5.37% because this model charges depreciation and financing as capacity ramps. The low multiple versus history reflects these requirements. The trailing conversion screen would also penalize the construction trough. Keep five years to include the first recovery without requiring a second profitable replacement cycle.

**Checkpoints.** In Q4 look for Cloud revenue of at least $35B alongside at least $15B of cash burn. In FY27 require $200B of Cloud revenue alongside at least $275B of cash capex to support higher utilization. In FY31 test FCF above $160B. Review earlier on a two-quarter commissioning delay, impaired collections or inability to secure equity. Require evidence of yield, deliveries and financing before shifting additional weight to upside.

#### 2026-12-26 – Sum of the parts and the cost of shared AI (superseded)

**Decision.** The sum-of-the-parts (SOTP) cross-check gives **$132.58 per diluted share**. Search supplies 68% of positive operating value before corporate costs. Cloud's value depends entirely on cash generated after 2036. Keep the scenario weights and sizing policy unchanged. The SOTP shares demand and investment assumptions with the central forecast, so averaging it into the scenarios would give those assumptions extra weight.

**Reconciliation.** At a $289.20 reference price, the December 25 generated snapshot valued the probability-weighted five-year outcomes at $173.84 using the 6.5% benchmark. The earlier $174.01 below used $288.295. For a closer comparison, value the central cash path alone at a flat 9% as of FY26 close. After FY32 use two four-year stages of 7.45% and 4.82% operating profit growth at incremental returns of 17% and 14%, then 2.5% at 11% in perpetuity. That gives $135.85, comprising $47.88 of cash flow through FY40, $87.15 of terminal value and $0.82 of net cash. The SOTP reduces FY27–32 operating PV by $2.42 and later PV by $18.58. Replacing the original net cash with the equity adjustments below adds $17.73. The resulting $3.27 difference is much smaller than the $41.26 gap to the scenario model, which also changes the discount rate, horizon, outcome mix and exit method.

**What each part contributes.** USD billions except per share. Year-end cash flows. Use FY26 close as a proxy for December 26. Figures may differ by rounding.

| Business              | FY26 sales | FY26 EBIT | FY32 sales | FY32 EBIT | FY32 FCFF | PV to FY32 | PV FY33–36 | PV FY37+ | Value   | $/share |
| --------------------- | ---------- | --------- | ---------- | --------- | --------- | ---------- | ---------- | -------- | ------- | ------- |
| Search & other        | 258.52     | 140.17    | 380.07     | 152.57    | 103.39    | 346.88     | 205.05     | 833.82   | 1385.75 | 112.22  |
| YouTube               | 69.65      | 13.93     | 114.11     | 14.16     | 6.11      | -4.12      | 15.77      | 81.24    | 92.88   | 7.52    |
| Network               | 29.23      | 3.51      | 26.67      | 1.58      | 0.55      | 2.10       | 2.45       | 5.95     | 10.50   | 0.85    |
| Platforms & devices   | 34.09      | 6.82      | 57.08      | 5.05      | -0.14     | -15.40     | 6.29       | 24.22    | 15.11   | 1.22    |
| Cloud                 | 111.51     | 37.91     | 355.23     | 86.76     | 32.72     | -53.16     | 48.39      | 535.91   | 531.14  | 43.01   |
| Shared AI & corporate | —          | -27.00    | —          | -54.14    | -48.66    | -197.79    | -91.98     | -337.49  | -627.27 | -50.80  |

| Enterprise to equity                    | Value   | $/share |
| --------------------------------------- | ------- | ------- |
| Operating businesses after shared costs | 1408.11 | 114.03  |
| Net liquidity after reserves            | -17.32  | -1.40   |
| Anthropic                               | 154.15  | 12.48   |
| SpaceX                                  | 57.83   | 4.68    |
| Waymo attributable to Alphabet          | 43.35   | 3.51    |
| Remaining Other Bets                    | -8.97   | -0.73   |
| Common equity on conversion             | 1637.16 | 132.58  |

**Annual inputs and cash recovery.** Use the central demand path, including both expansion policies. Sales columns use reported categories. Reclassify YouTube subscriptions before calculating margins. CapEx, depreciation and working capital cover the whole company. The final column excludes all Other Bets. It deducts stock compensation as an economic cost and excludes interest, so it differs from reported-style FCF. Positive operating cash after reinvestment returns in FY29, a year after central reported-style FCF.

| FY   | Search  | YT ads | Network | Consumer | Cloud   | Bets  | CapEx   | D&A     | ΔWC    | Core FCFF |
| ---- | ------- | ------ | ------- | -------- | ------- | ----- | ------- | ------- | ------ | --------- |
| 2026 | 258.520 | 46.145 | 29.229  | 57.585   | 111.505 | 1.565 | 200.000 | 32.000  | 37.000 | —         |
| 2027 | 280.303 | 50.598 | 28.614  | 63.628   | 177.874 | 1.753 | 261.364 | 54.771  | 14.000 | -64.18    |
| 2028 | 301.920 | 55.223 | 28.080  | 69.920   | 225.308 | 1.963 | 255.818 | 82.895  | 11.636 | -25.93    |
| 2029 | 323.048 | 59.988 | 27.624  | 76.409   | 264.268 | 2.199 | 238.000 | 107.983 | 9.636  | 19.90     |
| 2030 | 343.349 | 64.859 | 27.240  | 83.039   | 298.180 | 2.463 | 228.636 | 128.430 | 8.636  | 52.88     |
| 2031 | 362.473 | 69.795 | 26.925  | 89.740   | 328.849 | 2.758 | 224.091 | 146.197 | 8.636  | 77.46     |
| 2032 | 380.075 | 74.751 | 26.675  | 96.438   | 355.231 | 3.089 | 224.545 | 161.651 | 8.636  | 93.97     |

**Operating assumptions.** [September 10-Q, segment and revenue tables](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) gives nine-month Services and Cloud margins of 42.5% and 35.1% and $18.84B of Alphabet-level losses. Allow for rental expense and take 42%, 34% and $27B for FY26. Within Services, assume 20% EBIT margins for YouTube and the remaining consumer line, 12% for Network and solve for Search at 54.2%. [FY25 results](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000012/googexhibit991q42025.htm) put YouTube above $60B including $40.37B of ads. Assume $23.5B of FY26 subscriptions and transfer 23.5/57.585 of consumer sales to YouTube each year. Q4 expectations of $14B in video ads, $18B of consumer sales and $36B in Cloud remain demanding.

The following splits are estimates. Allocate more new capacity and receivables to Cloud as it scales. Include internal infrastructure in the businesses using it and charge unallocated research and corporate costs once. FY26 depreciation uses the first column. Allocate depreciation above $32B in proportion to CapEx. Interpolate each line's (EBIT + D&A) / sales from FY26 to the FY32 target. Grow shared costs before depreciation from $24.76B by 9% annually through FY32. Heavy replacement spending reduces margins even if pre-depreciation economics hold up.

| Line                  | FY26 D&A share | CapEx share | ΔWC share | FY32 pre-D&A margin | FY33–36 growth / return | FY37+ growth / return |
| --------------------- | -------------- | ----------- | --------- | ------------------- | ----------------------- | --------------------- |
| Search                | 39%            | 31%         | 20%       | 54%                 | 5% / 22%                | 2.5% / 16%            |
| YouTube               | 12%            | 9%          | 6%        | 26%                 | 7% / 18%                | 2.5% / 14%            |
| Network               | 1%             | 1%          | 1%        | 12%                 | 0% / —                  | 0% / —                |
| Platforms & devices   | 5%             | 5%          | 12%       | 23%                 | 4% / 15%                | 2% / 12%              |
| Cloud                 | 35%            | 45%         | 60%       | 44%                 | 10% / 14%               | 3% / 11%              |
| Shared AI & corporate | 7%             | 8%          | 0%        | —                   | 4% / —                  | 2.5% / —              |
| Other Bets, removed   | 1%             | 1%          | 1%        | —                   | —                       | —                     |

**Discounting.** From FY27 to FY32 use FCFF = 80% × EBIT + D&A − CapEx − ΔWC. Hold shares fixed at 12.294B plus 54.458M for full preferred conversion. Include each funding deficit once. Give no premium for future buybacks. Use a common nominal 9% hurdle between the earlier near-term 10.20% and mature 8.38% estimates. For FY33 onward grow after-tax operating profit at the indicated rate and retain growth divided by the incremental return. Cloud's rental and replacement burden supports a smaller return spread than Search's. Capitalize FY37 FCFF at the hurdle less perpetual growth at end FY36. After FY32 let shared costs grow at the indicated rates and assume depreciation covers replacement. Continuing the FY32 ratio of shared cash outflow to after-tax loss instead gives **$128.28**.

**Equity adjustments.** Use [September 10-Q, Notes 2–6, 11 and 15](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) and subsequent ownership filings.

- Begin with $56.334B cash plus $118.380B debt securities less $126.118B notes and $3.705B finance leases. Leave operating leases in costs. Deduct $29.531B Q4 cash burn (FY26 FCF of −$34.335B less nine-month −$4.804B), $8.662B of Q4 award replacement, $0.22 per common share, eleven quarters of preferred dividends at $1.203125B annually, the $10B November Anthropic purchase and an assumed $8B of Waymo cash. Treat later borrowing and proceeds as offsetting at issue. Exclude the separate $5B Waymo loan and its proceeds. Conversion replaces the preferred claim.
- Replace the historical equity portfolio with two identifiable stakes. Apply December 24 quotes to [1.775B Anthropic Class N shares](https://www.sec.gov/Archives/edgar/data/2130357/000162828026074944/anthropicpbc-424b4.htm) at [$157.05](https://finance.yahoo.com/quote/ANT/history/) and [555.044M SpaceX shares](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000086/xslForm13F_X02/information_table.xml) at [$155.15](https://finance.yahoo.com/quote/SPCX/history/). The first count includes the [November placement](https://www.sec.gov/Archives/edgar/data/2130357/000162828026075973/ant-20261119.htm). Assume one-for-one transfer economics, unchanged holdings and block-sale discounts of 30% and 15%, respectively. Reserve 21% of remaining gross proceeds, a conservative zero-basis assumption. Give other investments no credit. No second deferred tax deduction. Halving both marks gives $124.00 and removing both gives $115.41.
- For Waymo, start from [over 925,000 weekly rides](https://waymo.com/blog/2026/12/2026-year-in-review/). Assume 25% failure, 55% regional scale and 20% broad adoption. In FY35 use 0, 30 and 80 million weekly rides, respectively. Multiply by 52 and cash to equity of $0, $4 and $5 per ride after fleet replacement, tax and debt service. Multiples of 0, 22 and 25 times give equity values of $0, $137.28B and $520B. Discount Alphabet's assumed diluted 75% stake nine years at 12%, subtract respective parent funding of $2B, $8B and $12B discounted from FY29 and assume no interim payouts. The upside supplies 61% of expected value. The [February funding round](https://waymo.com/blog/2026/02/waymo-raises-usd16-billion-investment-round/) valued Waymo at $126B post-money. Use this only as context. Remaining Bets consume $2B annually after tax in FY27–32 with zero residual. This replaces all Bets economics, including minority claims.

**What would change the conclusion.** FY37 onward supplies 81% of net operating value. Moving ten percentage points of CapEx and matching incremental depreciation from Search to Cloud shifts their values to $127.56 and $27.75 per share, yet the total moves only to $132.66. At 8% and 10% the total is $162.51 and $111.29, holding Waymo at 12%. At 10%, halving both investment marks and cutting Search and Cloud FY32 pre-depreciation margins by five points each gives $81.58. At 8%, raising both margins five points with unchanged marks gives $193.47. These are stresses with no assigned probabilities. Revisit after disclosures on AI replacement cycles, Cloud cash conversion, asset sales or Waymo funding. A reported segment margin alone cannot resolve the cost allocation.

#### 2026-12-25 – Slower expansion with resilient Search

**Decision.** The [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) identifies volume and pricing flexibility in some contracts while guiding for substantially higher FY27 investment. The [September 10-Q, Note 11 and risk factors](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) reports $69.5B of unused repurchase authority, no year-to-date buybacks and potential suspension during equity offerings. The board can defer buying. The new branch assumes no further equity placement and keeps existing capacity productive.

I assign 20% to this joint outcome. Of the previous 50 points on continued investment, 15 move to a slowdown as management can defer marginal expansions. Of the former 30 downside points, only five move because procurement flexibility helps when Search holds up, but does little for a structural loss of ad demand. Retain 25% downside given power, leases and competitive commitments. Leave rapid absorption at 20% because flexibility does not increase end demand. These are judgments. At unchanged 30% downside, moving the full 20 points from continued investment gives $167.71 instead.

**Spending discipline, USD billions.** Annual cash available deducts the cash equivalent of employee awards and common dividends from FCF. Net cash includes debt and discretionary buybacks. The final two columns show the conditional average used in §4.3.

| FY   | Sales  | Cloud  | CapEx  | D&A    | EBIT % | FCF    | Available | Buybacks | Net cash | Shares B | EPS   | Central CapEx | Central FCF |
| ---- | ------ | ------ | ------ | ------ | ------ | ------ | --------- | -------- | -------- | -------- | ----- | ------------- | ----------- |
| 2026 | 504.55 | 111.50 | 200.00 | 32.00  | 33.41  | -34.34 | -76.97    | 0.00     | 10.10    | 12.35    | 11.23 | 200.00        | -34.34      |
| 2027 | 597.95 | 173.06 | 255.00 | 54.37  | 31.83  | -25.68 | -74.93    | 0.00     | -64.84   | 12.35    | 12.22 | 261.36        | -29.46      |
| 2028 | 671.97 | 214.87 | 210.00 | 79.21  | 29.26  | 54.27  | 0.57      | 0.00     | -64.27   | 12.35    | 12.48 | 255.82        | 13.97       |
| 2029 | 733.12 | 243.85 | 175.00 | 97.45  | 27.97  | 119.24 | 62.02     | 0.00     | -2.25    | 12.35    | 13.02 | 238.00        | 67.10       |
| 2030 | 788.23 | 267.29 | 165.00 | 109.93 | 27.47  | 156.54 | 95.83     | 47.92    | 45.67    | 12.16    | 14.12 | 228.64        | 109.66      |
| 2031 | 839.48 | 287.79 | 170.00 | 120.29 | 26.96  | 173.96 | 109.95    | 21.58    | 134.03   | 12.07    | 14.97 | 224.09        | 143.07      |
| 2032 | 888.10 | 307.07 | 180.00 | 129.54 | 26.39  | 184.89 | 117.45    | 0.00     | 251.48   | 12.07    | 15.69 | 224.55        | 168.21      |

**Operating assumptions.** FY27 investment rises 27.5% as construction already in progress enters service. FY28 returns near the FY26 budget. FY29–31 investment stays above depreciation to replace equipment and support new workloads. Cumulative FY27–31 spending falls $366B against continued investment. Avoided depreciation applies 65% divided by six years plus 35% divided by an assumed twenty years, half in the first year and fully thereafter. Unused capacity or write-downs would reduce these savings.

Keep the same Search, video, consumer, network and Bets paths. Cloud delivered volume grows 60%, 28%, 17%, 13% and 11% through FY31 with 3% annual price erosion. FY32 volume grows 10% under discipline versus 12% under continued investment. From October 2026 to September 2028, $36B plus $173.06B plus three quarters of $214.87B gives $370.2B against $308.4B of indicative backlog conversion. New business must supply about $62B. Lower scale and bridging rentals hold FY31 Cloud contribution before depreciation and awards to 66.5% versus 68.2%. Cash overhead reaches $168B versus $177B and awards $51B versus $55B. Working capital absorbs $50B over five years. FY31 EBIT margins still fall below FY26 despite lower investment.

**Capital allocation.** FY28 barely covers awards and dividends. Wait until purchases leave $20B net cash, spend at most half that year's available cash and cap cumulative discretionary purchases at today's authorization. Hold debt fixed and treat replacement awards as cash compensation outside the authorization. Actual share settlement can consume authority. At an illustrative $250 per share, $69.5B retires 278M shares by FY31. Use closing shares for run-rate EPS. At $200 and $350, FY31 ex-dividend equity values are $245.05 and $242.04 versus $243.64 at $250. Retaining cash gives $243.87. The improved economics come mainly from avoiding low-return projects and issuance.

**Present value.** A standalone discipline path gives $180.69 per share today versus $163.39 for continued building. A $220B annual spending floor with the same weaker Cloud sales gives $153.53. Another $10B in annual operating costs gives $170.62. A further 10% Cloud volume shortfall gives $161.30. These are separate stresses. Revisit on FY28 investment above $230B, weakening Search, or renewed equity issuance.

The four paths weight to $174.08. The three-state engine averages central dollar flows, shares and later growth rates before valuation. This gives $174.01, up from $164.25, and −3.73% expected annual return at $288.295. Scaled Kelly remains zero. Financing averages describe different policies across outcomes. No single path raises equity to repurchase stock. The bear risk breach remains open.

**Calendar check.** Use estimated FY26 closing balances as a six-day proxy for December 25. Exclude all FY26 dividends, including the December 14 payment. The operating DCF from that point is $154.82 or $110.96 at a flat 10%. Rolling the remaining business through FY33 at the registered rates, retaining the year's operating cash after net interest and holding shares fixed gives $279.80 weighted proceeds including FY27–32 dividends. Discounting 7.017 years at 6.5% gives $179.86. A FY33 distribution reduces ending cash dollar for dollar. The original registration counts FY26 as a full period, so its $167.27 seven-period result and $104.57 five-period cash screen are historical comparisons only.

#### 2026-12-25 – Cash returns after commissioning

The following is the earlier assessment. Its Base tables now describe only the 35% continued-build branch. The update above supersedes its probabilities and combined valuation.

The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) and [earnings call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) anchor the operating case. Q3 FCF was negative $9.1B. Alphabet spent $51.4B on capital investment. The cash trough reflects inventory, construction and the EC fine. Earnings absorb equipment cost over years. Approximately 65% of technical investment went to servers and networking with typical six-year lives. The rest has longer lives. With $145.3B awaiting service, depreciation can keep rising after investment peaks. The estimates below supersede December 24.

**Base forecast in USD billions**, with diluted shares in billions. WC is a cash use. FCF equals normalized net income plus depreciation and stock compensation less WC and CapEx. Replacement awards consume the SBC addback for owner cash.

| FY   | Search | Video ads | Cloud  | Network | Consumer | Bets | Sales  | EBIT % | Shares | EPS   |
| ---- | ------ | --------- | ------ | ------- | -------- | ---- | ------ | ------ | ------ | ----- |
| 2026 | 258.52 | 46.15     | 111.50 | 29.23   | 57.59    | 1.56 | 504.55 | 33.41  | 12.348 | 11.23 |
| 2027 | 280.30 | 50.60     | 180.63 | 28.61   | 63.63    | 1.75 | 605.52 | 32.14  | 12.348 | 12.50 |
| 2028 | 301.92 | 55.22     | 231.27 | 28.08   | 69.92    | 1.96 | 688.38 | 29.12  | 12.452 | 12.60 |
| 2029 | 323.05 | 59.99     | 275.93 | 27.62   | 76.41    | 2.20 | 765.20 | 26.89  | 12.533 | 12.79 |
| 2030 | 343.35 | 64.86     | 315.83 | 27.24   | 83.04    | 2.46 | 836.78 | 25.57  | 12.533 | 13.31 |
| 2031 | 362.47 | 69.80     | 352.31 | 26.92   | 89.74    | 2.76 | 904.00 | 24.51  | 12.533 | 13.84 |
| 2032 | 380.07 | 74.75     | 382.75 | 26.67   | 96.44    | 3.09 | 963.78 | 23.48  | 12.533 | 14.26 |

| FY   | Net income | Depreciation | SBC   | WC    | CapEx  | FCF    | FCF after SBC and dividends |
| ---- | ---------- | ------------ | ----- | ----- | ------ | ------ | --------------------------- |
| 2026 | 138.66     | 32.00        | 32.00 | 37.00 | 200.00 | -34.34 | -76.97                      |
| 2027 | 154.38     | 55.00        | 38.00 | 14.00 | 265.00 | -31.62 | -80.87                      |
| 2028 | 156.95     | 85.00        | 43.00 | 12.00 | 282.00 | -9.05  | -63.85                      |
| 2029 | 160.30     | 114.00       | 47.00 | 10.00 | 274.00 | 37.30  | -22.11                      |
| 2030 | 166.87     | 139.00       | 51.00 | 9.00  | 265.00 | 82.87  | 18.97                       |
| 2031 | 173.42     | 161.00       | 55.00 | 9.00  | 255.00 | 125.42 | 57.00                       |
| 2032 | 178.67     | 180.00       | 59.00 | 9.00  | 250.00 | 158.67 | 85.72                       |

**Utilization and returns.** The filing projects just over 55% conversion of $567.7B consolidated backlog within 24 months. Applying 55% to $560.8B Cloud orders as a proxy gives $308.4B. Compare October 2026 through September 2028 sales of $390.1B ($36B Q4, $180.63B FY27 and 75% of $231.27B FY28), leaving about $82B. Full fiscal 2027 and 2028 instead total $411.9B. Renewals, usage and new orders must fill the gap. Sold TPUs tie up inventory before shipment. Hosted TPUs retain power and replacement costs. At 60% utilization instead of 80%, fixed cost per active hour rises 33%. Neither realized utilization nor unit margin is public. From FY26 to FY31 incremental NOPAT of $40.7B on $787B net new PP&E plus $54B WC yields about 4.8%. This company-wide proxy includes ads and excludes lease capital. Reaching 11% mature returns requires better use of installed capacity.

**Funding.** The FY26 share bridge adds 206M common and 54.46M potential conversion shares up front. The synthetic $8.77B net financing adjustment reconciles award settlements, debt basis and reserved preferred payments. It is not an issue price. Base needs another 184M shares at $275 in FY28–29 to hold $35B cash. Of $50.62B required, $23.02B exceeds the remaining $27.6B ATM. Further authorization and execution are assumptions. No discretionary buybacks before replacement awards and dividends are covered in FY30. Reduce leverage first.

Correction to prior entries under MD&A Future Cash Commitments. $802.1B is a contract category. Of $924.4B, $213.4B falls due within twelve months and $711B later. Include equipment in CapEx, sale inventory in WC and hosting in expenses. Avoid adding the whole commitment or $130.5B uncommenced lease payments to funded debt. A separate $21.9B investment draw in FY28 would cut Bear liquidity to $13.1B or require about 110M further shares at $200.

**Delay and structural spending.** At 10% and 12.533B shares, delaying positive FY29–31 FCF by one or two years with zero interim cash and no catch-up credit after FY31 costs $6.83 or $11.12 per share today. Holding deferred cash recoverable after the exit reduces the loss. A 35% investment floor cuts FY31 FCF to $64.0B. At 40%, FY29–31 falls to $5.2B, $13.2B and $18.8B before replacement awards, requiring ongoing funding. These isolate spending at fixed depreciation and sales. If even the $61.4B annual gap at 35% persisted indefinitely with no incremental benefits, capitalizing it at 10% from FY32 costs a further $30.4 today. Do not stack this sensitivity onto Bear.

**Upside check.** Q3 Cloud incremental operating margin approached 48%. Applying that contribution to about $69B incremental FY27 Cloud sales gives $33B, already above the $26B consolidated EBIT increase before other segment growth. Rental, commissioning and corporate costs must absorb the difference in Base. Sustained leverage could invalidate that assumption. FY27 Bull operating EPS is $14.40 versus $13.43 on the smoothed path and $15.47 vendor EPS of uncertain comparability. Closing the operating gap requires another $16.6B EBIT at 20% tax. Carrying $1.07 through FY31 adds $3.40 to probability-weighted fair value at the Bull multiple. Crux orders overlap backlog. Do not add them separately.

The starting share count is common stock outstanding before issuance, avoiding duplication of interim preferred equivalents. A full combined $22.8B energy and TPU guarantee call at $200 implies 114M shares before dividends and recoveries. Contingent calls can overlap operating commitments. Give no separate option credit to Bets already in operations. Every $10B of realizable surplus investments after taxes, funding and debt adds roughly $0.80 per share before discounting. Private marks are not liquid funding.

**Independent comparison.** The original path was registered before benchmark reveal. The revised plan changes financing and settlement after checking the filings. The [public annual estimates](https://www.finanzen.net/schaetzungen/alphabet) observed December 24 imply FY26–30 FCF of −$13.7B, −$45.4B, −$11.3B, $69.9B and $168.6B. Base reaches positive cash the same year but trails by $85.7B in FY30. The public path assumes $1,040B sales and $380B EBIT versus $837B and $214B here. Common cash screens give $177.03 on public estimates, $236.20 using vendor sales, $197.94 on historical economics and $74.91 on the independent path. These are modeled values, not published price targets. The historical cash growth solve requires 28.85%. The longer operating DCF gives $135.80 or $96.61 at flat 10%. The market implies 6.10% on those flows.

The retrospective quarterly test beat flat 10% (39.6% versus 51.0% absolute percentage error) but materially trailed expanding median P/E (20.5%). All seven holdout observations were underpriced. This exercise cannot show prospective skill. Review again after FY26 results, especially if FY27 depreciation exceeds $65B or operating income for FY26 misses $160B.

#### 2026-12-24 – Funding the gap between profit and cash

**Base, USD billions except EPS and margins.** The [September filing](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) shows $121.0B operating income but only $127.1B OCF against $132.0B investment over nine months. Receivables and inventory alone absorbed $21.8B. The [October call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) supports the $200B spending midpoint, higher FY27 investment and a temporary rental burden.

| FY  | Search | YouTube ads | Cloud | Network + subscriptions, platforms and devices | Bets | Sales | EBIT margin | Diluted shares B | Core EPS |
| --- | -----: | ----------: | ----: | ---------------------------------------------: | ---: | ----: | ----------: | ---------------: | -------: |
| 26  |    260 |          45 |   112 |                                             86 |    2 |   505 |      31.96% |            12.35 |    10.42 |
| 27  |    286 |          50 |   180 |                                             93 |    3 |   612 |      29.02% |            12.55 |    10.98 |
| 28  |    309 |          55 |   252 |                                            101 |    4 |   721 |      28.79% |            12.72 |    12.51 |
| 29  |    331 |          60 |   320 |                                            109 |    6 |   826 |      29.20% |            12.86 |    14.41 |
| 30  |    351 |          65 |   380 |                                            117 |    9 |   922 |      29.80% |            12.93 |    16.44 |
| 31  |    372 |          70 |   437 |                                            125 |   13 |  1017 |      29.95% |            12.92 |    18.40 |

FY26 implies holiday-quarter Search of $73B, YouTube ads of $12.9B and Cloud of $36.5B. Search growth fades from 10% to 6% as AI traffic monetizes more slowly. Connected TV supports YouTube. Network declines from $29B to $27B while the subscription and device group grows from $57B to $98B. Assume neutral hedging. Cloud needs new orders as well as delivery. Just over 55% of $561B backlog implies roughly $309B over two years against about $406B modeled from Q4 through Q3 FY28 using even FY28 quarters. Some commitments involve supported counterparties.

| FY  |   EBIT | Core common profit | Depreciation | SBC | Working capital and other cash uses |    OCF | CapEx |    FCF |
| --- | -----: | -----------------: | -----------: | --: | ----------------------------------: | -----: | ----: | -----: |
| 26  | 161.39 |             128.73 |           32 |  32 |                                  20 | 172.73 |   200 | -27.27 |
| 27  | 177.60 |             137.86 |           54 |  38 |                                  30 | 199.86 |   265 | -65.14 |
| 28  | 207.60 |             159.16 |           82 |  43 |                                  22 | 262.16 |   276 | -13.84 |
| 29  | 241.20 |             185.37 |          111 |  48 |                                  17 | 327.37 |   265 |  62.37 |
| 30  | 274.80 |             212.59 |          138 |  52 |                                  15 | 387.59 |   249 | 138.59 |
| 31  | 304.64 |             237.76 |          158 |  56 |                                  14 | 437.76 |   239 | 198.76 |

Services earns 41% then 40%. Cloud earns 34/30/30/31/32/32% as rented capacity gives way to owned equipment. Deduct Bets losses of 8/9/10/10/9/8 and central costs of 29/39/44/48/51/54. Allow 19% normalized tax and 2/6/9/10/10/9 for after-tax net financing and preferred payouts through conversion. FY26 common profit includes an estimated additional $103B on a reported basis, approximately the nine-month $126.8B securities gain after tax. Assume no further marks. Exclude that amount from operating cash and normalized earnings.

Cash uses include assumed operating working capital of 25/27/21/17/15/14 and residual uses of -5/3/1/0/0/0 including tax timing and preferred dividend reclassification. FY26 assumes some Q4 collections after the nine-month build. TPU sales require inventory and transfer capacity to buyers. Hosted units retain power, depreciation and utilization risk. At the Q3 65/35 equipment and facility mix, six and assumed twenty-year lives imply about 12.6% annual depreciation on a commissioned dollar. Model net annual depreciation additions of $22–29B as the $145B construction pipeline and new purchases enter service, allowing for retirements. At 60% productive use versus 80%, fixed cost per productive hour rises one third. Neither fleet utilization nor TPU contribution margins are disclosed.

FY27–31 incremental NOPAT of $116B divided by $751B cumulative net PP&E investment plus $94B operating working capital implies roughly 14% incremental return across Alphabet. This includes Search growth and omits lease capital. It cannot establish TPU returns. FY27–28 needs $79B before common dividends, or about $101B including $11B annually. September liquid cash and debt securities of $174.7B cover that mechanically but leave less flexibility against $125.1B long-term debt. Exclude restricted and private marks. Purchase commitments and leases overlap future spending assumptions. Gross backstops are contingent, with the $48B credit exposure carried at about $0.6B liability. Do not sum these as funded debt.

Assume no material repurchases before recovery. Net issuance includes grants, external capital and roughly 50M conversion shares in 2029. FY29 leaves about $51B after common dividends before debt reduction, close to $48B SBC. Sustained shrinkage needs stronger cash conversion. At 35% minimum capital intensity FY30 FCF falls to $64.9B and FY31 to $81.8B. A 40% floor leaves FY29 cash flow negative.

**Decision.** At $285.48 the five-year model gives $311.15 fair and $241.90 at the hurdle, 8.35% expected CAGR and 7.73% scaled Kelly. The prior range test spans 0.4–16.8% against 18% held. Review concentration without changing the cap or executing a trade. A mechanical ten-year extension raises CAGR to 11.4% by carrying the recovery slope too far. VT, ANET and PDD Base growth/multiples are 5%/20x, 15%/30x and 12%/11.4x respectively. Alphabet lies between the index and the networking supplier, with lower policy discount than PDD.

FY27's smoothed checkpoint is $11.42 versus $10.98 operationally. Both paths meet in FY28. Vendor FY27 EPS of $15.47 would need roughly 38.7% operating margin at $639B under these tax and funding assumptions. The vendor basis is uncertain. No calibrated guidance hit rate is available. Recheck inventory and Cloud conversion on February 15, 2027.

#### 2026-12-24 – How much does earlier earnings growth justify?

**Base intact. Keep the TRIM recommendation toward 9–11% for review.** No trade occurred. At the $285.48 fund close ($285.50 synced quote), the 18.0% holding exceeds the 9.2% scaled Kelly weight by 8.8 points. The 25% cap is intact. The model puts GOOG in FAIR at a 9.21% mean-wealth CAGR (7.06% geometric), between the $221.88 buy and $367.11 fair-value thresholds.

**Revenue looks more achievable than earnings.** Services growing 11% from $383B, Cloud reaching $210.8B and Other Bets contributing $3B would deliver the Street's $638.9B for FY2027. Management expects to recognize just over 55% of Cloud backlog across 24 months, leaving the FY2027 share uncertain. Assuming 12.368B shares, $1.192B preferred dividends, 16.5% tax and $5.5B net interest expense, $15.47 EPS requires a 36.9% operating margin. Holding Q3's 31.8% yields $13.25. The vendor EPS basis is uncertain and there is no revenue guidance history to estimate a beat rate.

The [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm) and [Q3 10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) still support $10.68 of normalized starting EPS after stripping $129.584B of pretax equity gains and allowing for preferred dividends. The 44.8% gap to forward EPS is a level change. Growth from FY2026 to FY2027 consensus is 20.2%. Base reaches $12.82 in FY2027 and $15.38 in FY2028, one year behind the Street's level.

| Ten-year test at the fund close                                        | Mean-wealth CAGR | 0.35× Kelly |
| ---------------------------------------------------------------------- | ---------------: | ----------: |
| Current scenarios                                                      |            9.21% |        9.2% |
| Base earns $15.47 in FY2027, then grows 10% annually                   |            9.83% |       10.9% |
| Also give Bull the $18.28 high estimate in FY2027, then 15% growth     |           10.76% |       12.4% |
| Add the two equity-portfolio tax cases from Dec 22 to that faster path |     11.33–11.40% |  14.0–14.2% |

The tests leave Bear unchanged. Treating $15.47 as today's earnings and applying both growth years again gives a misleading 20.6% weight. Only the last row credits the equity portfolio. Restricted and private stakes may fall alongside the core business. Holding other inputs fixed, the current weight requires 24.8% volatility versus 34.3% observed, or 3.2 points more annual growth. Varying Bear probability by ±10 points and Base growth by ±3 points gives a wide 1.8–18.3% sizing range. The holding fits near its optimistic edge.

##### What to check by 2027-02-15

- The [official Q3 transcript](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) resolves the October sourcing question. Management reported lower AI Mode monetization alongside largely incremental queries. Contribution profit per query remains undisclosed.
- Q4 Cloud needs $38.495B ($114B less $75.505B through September), up 25.4% sequentially. Check the existing 30% margin test as rented capacity ramps. A revenue beat driven by hardware alone gives little evidence on recurring margins.
- Nine-month operating cash flow was $127.149B against $131.953B of capex. At the $200B guidance midpoint, Q4 operating cash flow must exceed $72.851B for positive annual free cash flow. The $5.2B European Commission payment hurt Q3 cash flow, while TPU inventory may continue to absorb cash. Keep scenarios and the 85% thesis-intact assessment unchanged pending these tests.

#### 2026-12-22 (Rebuild) – Clean-sheet bottom-up drivers model & Street FY27E steel-man

- What happened:
    - **Clean-sheet zero-base bottom-up `drivers` rebuild (`reanchor: true`):** Replacing the prior top-down anchor (where `parameter_proposals` echoed `authored_fade` as `Drift: none`), built a 6-leg FY2026E → FY2031E Base segment model directly from [Q3 2026 Form 10-Q Note 2 & Note 15](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm):

        | Segment                   |    FY26E Base |     5y CAGR |          FY31E | Anchor                                                            |
        | ------------------------- | ------------: | ----------: | -------------: | ----------------------------------------------------------------- |
        | Google Search & other     |     `$254.0B` |      `7.5%` |     `$364.65B` | 9M'26 `$187.020B` (`+15.8% YoY`)                                  |
        | YouTube ads               |      `$45.0B` |     `10.0%` |      `$72.47B` | 9M'26 `$32.145B` (`+10.9% YoY`)                                   |
        | Google Network            |      `$29.5B` |     `-1.0%` |      `$28.05B` | 9M'26 `$21.729B` (`-1.1% YoY`)                                    |
        | Subs, platforms & devices |      `$54.5B` |     `11.0%` |      `$91.84B` | 9M'26 `$39.585B` (`+14.9% YoY`)                                   |
        | Google Cloud              |     `$114.0B` |     `26.0%` |     `$362.04B` | Q3 `$30.709B` (`+102.6%`), `$560.8B` RPO (`>55%` in 24m)          |
        | Other Bets (Waymo, etc.)  |       `$2.0B` |     `40.0%` |      `$10.76B` | 9M'26 `$1.165B`                                                   |
        | **Total**                 | **`$499.0B`** | **`13.3%`** | **`$929.81B`** | **`32.2%` OPM / `26.42%` net margin / `12.0B` sh → `$20.47` EPS** |

    - **Street FY2027E Steel-Man:** Street's `$639.0B` (`+27.9%`) FY27E revenue is credibly explained by `Services +10–11%` (`~$422B`) + `Cloud +85%` (`~$211B`, supported by `>$308B` 24-month RPO). However, Street's `$15.47` FY27E EPS (`~30%` net margin / `~36.5%` OPM) appears aggressive vs Q3'26 `31.8%` OPM and rising depreciation on `$145.3B` assets not yet in service; our clean-sheet Base reaches `$15.38` in Year 2 (`FY2028`) and `$20.47` in Year 5 (`FY2031`).
    - **Post-rebuild valuation & SOTP (`$285.80` static_fund_data):** Zone **`FAIR`**, **`E[CAGR] = 9.20%`** (`Geo 7.05%`, up from `7.95%`), `V_buy = $221.88`, `V_fair = $367.11` (up from `$327.15`), `expectedMultiple = 2.4106`, `fullKelly = 26.28%`, **`0.35×K = 9.2%`** (up from `6.6%`; `Δ +9.0%` vs `18.2%` held; `Prior Sensitivity 7.1%–11.8%` / `scaledK 1.8%–18.3%` [FRAGILE]; `AI Capex` cluster `56.0%`). Read-only SOTP `--price` counterfactuals: 21% full-value tax (`$271.39`) → **`9.77%` / `10.8%` `0.35×K`**; actual `$27.833B` DTL (`$269.81`) → **`9.83%` / `11.0%` `0.35×K`**. `parameter_proposals` now reports `driver_reconciled_fade` (`Drift: none`). (Note: `belief_gap`'s `DRIVER_SCENARIO_DRIFT` compares 10y terminal EPS `$32.97` to 5y driver EPS `$20.47`; horizon-aligned `verify_thesis` `DRIVER_EPS_DRIFT` is `0.0%`.)
- Impact on scenarios and valuation:
    - Re-anchored **Base `nearTermCagr` `0.1506 → 0.20`** (`epsCagr 0.10` unchanged) and **Bull `nearTermCagr` `0.1906 → 0.26` / `epsCagr 0.14 → 0.15`**. Bear (`0.0128`, `σ 0.024`, `15x`), probs (`0.20 / 0.55 / 0.25`), exit P/Es (`25x / 20x / 15x`), `overrides.eps` (`$10.68`), `thesis_intact_probability` (`0.85`), and human-owned `maxWeight` (`0.25`) unchanged.
- Action & predictions:
    - **TRIM** (`reanchor: true`, `shares_changed = 0`, governance target raised from `~6.6%` to **`~9%–11%`**, modest trim vs `18.2%` held pending user execution).
    - Refreshed FY2027–FY2036 Base/Bull checkpoints (`FY2031` Base `$20.47`, Bull `$25.79`) and added `goog-cloud-rev-fy27` (`>= $175B`, `p = 0.70`, due **`2028-02-15`**). Next review remains **`2027-02-15`**.

#### 2026-12-22 – FEP belief-gap audit: Unanchored Sizing Drift, Q3 10-Q backstops & FTC COPPA settlement

- What happened:
    - **FEP belief-gap audit (`$285.80` static / `$285.87` live sync) — Regime: Unanchored Sizing Drift.** Following a fresh-context Blind Checker `REVISE` review, applied a structured Bayesian posterior update (`parameter_posteriors --apply`, `estimate = 0.0`, `SE = 0.04`) on Q3 2026 10-Q Note 3/10 contingent infrastructure backstops (`$101.903B` gross max notional), shifting Bear **`epsCagr` `0.02 → 0.0128`** (`epsCagrSigma` `0.03 → 0.024`). Post-posterior clean engine outputs remain in **`FAIR`**: `E[CAGR] = 7.95%` (`Geo 6.17%`), `V_buy = $197.73`, `V_fair = $327.15`, `expectedMultiple = 2.1482`, and `0.35×K = 6.6%` (`fullKelly = 18.78%`, `scaledKelly = 6.57%`) vs **`18.2%`** portfolio weight (**`+11.6%` sizing gap**; `Prior Sensitivity 5.8%–10.6%` / `scaledK 0.0%–15.4%` [FRAGILE]; `AI Capex` cluster `56.0%` near `60%` warn threshold). Implied expectations vs `20% / 55% / 25%` (`19.06%×2y→14.0%`, `15.06%×2y→10.0%`, `1.28%`; `25x / 20x / 15x`): `V_buy` requires `p_bear* = -23.1%`, `g_base* = 18.3%`, or `exitPe* = 35.9x`; `V_fair` requires `p_bear* = 38.7%`, `g_base* = 6.5%`, or `exitPe* = 15.5x`; sizing inversion requires `σ* = 21.0%` (vs `34.2%` vol) or `Δg_kelly* = +4.2%/yr`.
    - **Step 0A hygiene triage & counterfactuals:** `EPS_OVERRIDE_DRIFT` (`$10.68` vs `$19.38` GAAP, `-44.9%`) intentionally strips `$129.584B` pre-tax equity-securities marks; `FWD_EPS_DIVERGENCE` (`$15.40` `forwardEps`, `+44.2%`; refreshed FY+1 consensus `$15.47`, `n=25`, spread `29.4%`) reflects late-year FY2027 rollover already credited via the two-stage `nearTermCagr +15.06%×2y → +10.0%` path (**checkpoint level-vs-label lag:** engine Year 1 `$12.29` maps to `FY2027` and Year 2 `$14.14` maps to `FY2028`); `FCF_EPS_DIVERGENCE` (`55%` FCF/NI, `37%` SBC-adj FCF/EPS) reflects peak AI capex; `STREET_DISPERSION_WIDE` persists on FY0 (`62.8%`, `$11.26–$19.35`, `n=6`). Counterfactuals at `$285.80`: FY26E `$11.20` → `8.46%` `E[CAGR]` / `8.0%` `0.35×K`; `$11.50` → `8.75%` / `8.8%`; SOTP crediting `$225.614B` equity portfolio less 21% full-value tax (`$178.235B` / `$14.41/sh` on `12.368B` Q3 diluted shares, `$271.39` op price, eq. EPS `$11.25`) → `8.51%` / `8.1%`, or less actual `$27.833B` DTL (`$197.781B` / `$15.99/sh`, `$269.81` op price, eq. EPS `$11.31`) → `8.57%` / `8.3%`; FY27E `$15.40` → `12.0%` / `17.8%` (rejected as double-counting).
    - **Q3 2026 Form 10-Q Note 3 & Note 10 contingent infrastructure exposures & liquid-vs-equity separation ([goog-20260930.htm](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm)):** Gross maximum notionals reached **`$101.903B`** (with potential scenario overlap across Crux AI, data-center, and power backstops): **`$48.012B`** credit derivatives backstopping third-party data-center leases and energy costs (from `$16.940B` YE25, terms up to 15 years), **`$21.091B`** equity-derivative contingent funding commitments (from `$0` YE25, through 2030), up to **`$10.0B`** Crux AI JV backstop commitments, **`$16.2B`** power-equipment procurement guarantees (through Jan 2049), and **`$6.6B`** maximum potential TPU hardware/embedded-software repurchase guarantees. Current balance-sheet fair-value liabilities remain small (`$606M` credit derivatives, `$445M` equity derivatives vs `$579M` asset; power/TPU guarantees FV not material). Separate **liquid cash & marketable debt** totaled **`$174.714B`** (`$56.334B` cash/equiv + `$118.380B` debt securities) vs `$125.102B` LT debt (**`+$49.612B` liquid net cash** before `$19.0B` mandatory convertible preferred and Nov `€6B`/`C$6B` notes), distinct from **`$225.614B` concentrated equity securities** (`$90.384B` marketable incl. `$75.2B` restricted SpaceX shares + `$135.230B` non-marketable incl. `$128.169B` measurement-alternative primarily one private company with `$79.574B` net upward marks over `$48.595B` cost; against `$27.833B` non-current DTL), which are pro-cyclical in an AI-capex bust.
    - **FTC COPPA settlement ([2026-12-16 FTC release](https://www.ftc.gov/news-events/news/press-releases/2026/12/ftc-will-require-google-pay-record-1-billion-settle-charges-it-violated-childrens-privacy-law)):** Record **`$1.0B`** civil penalty over default-on Gemini AI features for children under 13, mandating a `"Google Search Web mode"` AI off-switch for K-12 schools and Family Link under-13 accounts and deletion of improperly collected child data. Immaterial financially (`~0.6%` of TTM ex-equity EBT) to 10-year EPS compounding, but confirms ongoing consumer-AI regulatory compliance friction.
    - **FTC/DOJ reverse-acquihire policy statement ([2026-12-17 FTC release](https://www.ftc.gov/news-events/news/press-releases/2026/12/ftc-doj-issue-antitrust-policy-statement-reverse-acquihires)):** Joint guidance treats license-and-hire deals combining IP license/transfer with key talent (founders, officers, 5%+ owners, or a majority of relevant technical staff) as HSR-reportable asset acquisitions subject to a 30-day waiting period when statutory thresholds apply. Raises AI talent/M&A compliance friction across hyperscalers; immaterial to 10-year quantitative scenarios.
- Impact on scenarios and valuation:
    - **Bear `epsCagr` updated `0.02 → 0.0128` (`epsCagrSigma` `0.03 → 0.024`) via `parameter_posteriors --apply`;** Bull (`19.06%×2y→14.0%`, `25x`), Base (`15.06%×2y→10.0%`, `20x`), Bear `exitPe` (`15x`), scenario probabilities (`0.20 / 0.55 / 0.25`), `overrides.eps` (`$10.68`), `thesis_intact_probability` (`0.85`), and human-owned `maxWeight` (`0.25`) unchanged. `parameter_proposals --ticker GOOG` confirmed zero drift (`ΔE[CAGR] = +0.0%`).
- Action & predictions:
    - **TRIM** logged in `decision_journal` (`shares_changed = 0`, **governance TRIM recommendation pending user execution; no trade executed**, trimming toward `~6.6%–7%` / `0.35×K`), clearing `JOURNAL_ACTION_CONFLICT`.
    - Added binary Q4 falsifier `goog-cloud-opm-q4-fy26` (Q4 2026 Google Cloud operating margin `>= 30%`, `p = 0.65`, due **`2027-02-15`**). Next review remains **`2027-02-15`**.

#### 2026-12-14 – Base EPS CAGR recalibration (8% → 10%)

- What happened:
    - Recalibrated Base `epsCagr` from `0.08` to `0.10` (keeping 10-year horizon, `0.20 / 0.60 / 0.20` scenario probabilities, and `25x / 20x / 15x` exit P/Es). Off the `$10.68` SEC-normalized operating EPS base (`forwardEps $15.41`), Q3 2026 Google Cloud revenue (`+103% YoY` to `$30.71B`, `36.2%` OPM) backed by `$560.8B` Cloud RPO (`>55%` within 24 months) and Search resilience (`+12% YoY`, `42.5%` 9M Services OPM) support ~10% 10-year compounding even after rising depreciation on `$145.3B` assets entering service and financing costs.
- Action:
    - **HOLD** (`0` shares changed). Scheduled review remains `2027-02-15` (FY2026 earnings & FCF/op-EPS falsifiers).

#### 2026-12-14 – Cross-ticker supply-chain read-through from CLS onboarding

- What happened:
    - Cross-ticker audit from the `CLS` watchlist onboarding ([cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md)) reviewed Celestica's [Q3 2026 Form 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) and primary Texas TPU-production expansion disclosures: `CCS Compute & Storage` grew `+242% YoY` to `$1,609.1M` (`35%` top CCS customer concentration), while `CLS` inventories doubled to `$4,509.7M` alongside `$1.5B–$2.0B` 2027 CapEx and an explicit `"net use of cash in 2027"` — corroborating rapid internal/external TPU hardware scaling alongside Alphabet's `$13.308B` TPU-heavy inventory while highlighting upstream ODM working-capital intensity and multi-sourcing across Foxconn, Quanta, and Inventec. Updated [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) §2.3 and §3.
- Impact on scenarios and valuation:
    - **Scenarios (`0.20 / 0.60 / 0.20`, `14% / 8% / 2%`, `25x / 20x / 15x`), `overrides.eps` (`$10.68`), and `thesis_intact_probability` (`0.85`) unchanged.** Added the upstream TPU ODM capacity/working-capital link to `belief_state.open_questions`; scheduled review remains `2027-02-15`.

#### 2026-12-02 – FEP belief-gap audit, Q3 2026 10-Q review & normalized operating EPS rebase

- What happened:
    - **FEP belief-gap audit (`$296.60`) diagnosed a basis-contamination mirage:** Leaving `model.preferences.overrides` empty caused the engine to run on raw TTM GAAP EPS (`$19.15` = Q4 2025 `$2.82` + 9M 2026 `$16.33`), inflating `E[CAGR]` to `12.34%` (`BUY`, `½K 28.3%`). Per the [Q3 2026 Form 10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) and [FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm), TTM GAAP pre-tax income (`$287.637B`) includes **`$129.584B` of net equity-securities gains** (`$2.302B` Q4 2025 + `$127.282B` 9M 2026). Stripping those marks at the 21% US statutory DTL rate (`$27.213B`, consistent with Balance Sheet DTL rising `+$26.914B` in 9M 2026) leaves `$158.053B` TTM ex-equity EBT, `$24.730B` operating tax (`15.65%` ETR), and `$133.323B` operating net income; deducting `$1.192B` annualized 6.25% mandatory convertible preferred dividends (`$298M × 4`) across `12,368M` Q3 diluted shares yields **`$10.68` normalized operating EPS** (cross-checks: `$10.73` if-converted with `54.5M` max conversion shares; `$10.68` Q3 annualized ex-equity run rate).
    - **Q3 2026 10-Q and 2026-11-24 8-K findings:**
        - **Moat / operating positives:** Total RPO reached **`$567.7B`** (`$560.8B` Google Cloud, `>55%` expected within 24 months, including `$16.8B` with unconsolidated JV Crux AI); Search paid clicks rose `+8%` YoY (`+11%` 9M) with CPC `+4%` YoY (`+4%` 9M) and 9M Google Services operating margin reached `42.5%`; in September 2026, the E.D. Virginia District Court denied DOJ structural divestitures in the ad tech remedies ruling, ordering behavioral remedies only.
        - **Capital intensity & financing:** PP&E not yet in service climbed to **`$145.270B`** (from `$122.814B` Q2 / `$78.592B` YE25); off-balance-sheet material purchase commitments reached **`$924.4B`** (`$802.1B` multi-year category, `$711B` beyond twelve months, corrected December 25) alongside **`$130.5B`** uncommenced leases (`+$45.3B` QoQ) and **`$13.308B`** inventory (up `5.46x` YTD, primarily TPU hardware/devices); 2026 external funding totaled `$42.9B` common (`$20.5B` public, `$10.0B` Berkshire private placement, `$12.4B` Q3 ATM), `$19.0B` 6.25% mandatory convertible preferred stock, `$125.102B` LT debt at Sept 30, plus `€6B` ([2026-11-05 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312526449835/d174184d8k.htm)) and `C$6B` ([2026-11-24 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312526475973/d91615d8k.htm)) senior notes.
- Impact on scenarios and valuation:
    - Pinned `model.preferences.overrides.eps = 10.68`. Held `scenarios` (`0.20 / 0.60 / 0.20`, `14% / 8% / 2%`, `25x / 20x / 15x`) and `thesis_intact_probability` (`0.85`) unchanged: RPO and Search resilience protect the moat, while massive multi-year commitments and dilution offset any upward CAGR revision.
    - At `$296.60`, clean engine outputs shift to **`RICH`**: `E[CAGR] = 5.96%` (`Geo 4.63%`), `V_buy = $170.43`, `V_fair = $281.99`, and `½K = 3.0%` vs `19.6%` current portfolio weight (`+16.6%` sizing gap; `σ* = 12.7%` vs `33.7%` vol). Counterfactuals: SOTP crediting `~$14.46/sh` after-tax equity portfolio (`$282.10` operating price) still yields `6.50%` `E[CAGR]` / `5.1%` `½K`; upgrading Bull/Base to `15% / 10% / 2%` yields `7.40%` `E[CAGR]` / `8.4%` `½K`; only rolled FY2027E consensus `forwardEps` (`$15.30`) reaches `9.84%` `E[CAGR]` / `18.4%` `½K`.
- Action & predictions:
    - **HOLD** in journal (`shares_changed = 0`), with an **active governance TRIM / sizing review flag** (`19.6%` sits at the top of §6.1's `15–20%` trim band and `~2×` the `5–10%` normal target while clean `E[CAGR]` is below the `6.5%` benchmark).
    - Added FY2026 falsifiers `goog-norm-op-eps-fy26` (`> $11.20`) and `goog-ttm-fcf-positive-fy26` (`> $0`), both due **`2027-02-15`**.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.85`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: Q3 2026 Search (`+12% YoY` to `$63.35B`) and Cloud (`+103%` to `$30.71B`, `36.2%` OPM; FY2025 Cloud OPM resolved `23.69%` in the 10-K) confirm the core monetization engine remains strong despite capex-driven negative FCF and zero YTD buybacks; ~15% hazard reflects DOJ/EU behavioral/structural antitrust remedies and multi-year gen-AI search displacement risk.
- Action:
    - **HOLD.** Next review remains `2026-11-30` (Q3 10-Q follow-up).

#### 2026-11-17 – FY2025 Cloud margin prediction resolved TRUE

- What happened:
    - The [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm) reported Google Cloud revenue of $58.705B and operating income of $13.910B. The calculated annual operating margin was 23.69%, exceeding the 12% prediction threshold (Note 15 / Segment Profitability; confirm pass 80% plus direct extraction).
    - The [2026-11-05 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312526449835/d174184d8k.htm) reported the closing of Alphabet's **€6B euro-denominated senior notes offering** (confirm pass 80%). This confirms the external-financing mechanism already documented in the Q3 review.
- Impact on predictions and scenarios:
    - Resolved `goog-cloud-margin-fy25` TRUE. Probabilities, EPS CAGRs, and exit multiples remain unchanged because the Q3 2026 thesis already incorporates stronger Cloud profitability and external financing.

#### 2026-10-29 – Q3 2026 earnings: operating strength, weaker per-share bridge

- What happened:
    - [Q3 Exhibit 99.1](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm) reported revenue of $127.577B, Search & other revenue of $63.350B (+12% YoY), and Cloud revenue of $30.709B (+103%). Cloud operating margin reached a calculated 36.214%.
    - Q3 FCF was negative $9.065B and YTD FCF was negative $4.804B. YTD repurchases were zero versus $39.810B a year earlier, while Q3 weighted-average diluted shares increased 1.352% YoY.
    - Net income declined despite higher operating income as other income (expense), net swung from +$12.759B to -$8.221B. Trailing GAAP EPS is therefore not a clean operating baseline.
    - Full claim-by-claim evidence and the fresh-context confirm record: `docs/research/tickers/goog-q3-2026-earnings.md`.
- Impact on scenarios:
    - Bull: probability remains 20%; EPS CAGR 15% → 14%. Search/Cloud results support the operating case, but buybacks retire ~10–15% rather than ~20–25% of shares over ten years.
    - Base: probability remains 60%; EPS CAGR 10% → 8%. Near-term dilution and FCF constraints replace the former 1.5–2% annual share-reduction assumption.
    - Bear: probability remains 20%; EPS CAGR 4% → 2%. Capital intensity and net dilution now join moat erosion as explicit mechanisms.
- Impact on assumptions:
    - Exit P/Es remain 25/20/15. Model horizon aligns from five to ten years; maximum position weight aligns to 25%.
    - Expected CAGR, expected multiple, fair value, and Kelly outputs remain pipeline-owned and are recomputed by `sync_configs`.
- Action:
    - HOLD; no shares changed. Do not add on headline Cloud growth before ex-TPU economics and FCF returns are clearer; do not trim solely on negative FCF while Search/Cloud operating growth remains strong.
- TODO:
    - Review the Q3 10-Q for updated RPO, commitments, leases, assets entering service, TPU inventory, and legal disclosures.
    - Build a four-quarter normalized operating-EPS bridge and monitor Search contribution economics, ex-TPU Cloud growth, TTM FCF, depreciation/revenue, and fully diluted shares.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - Long-run impact of generative AI and agents on search behavior, ad formats, and contribution profit per query.
    - Ex-TPU Cloud growth, TPU-system margins, inventory conversion, and fully loaded returns on shared AI infrastructure.
    - Whether TTM FCF can recover during the buildout and whether fully diluted shares resume declining.
    - Normalized operating EPS after securities marks, preferred dividends, financing costs, and potential conversion dilution.
    - True economic potential and timing for Waymo and Other Bets.
    - Magnitude and form of future regulatory remedies in the US/EU.

- Planned research:
    - Read each new 10-K/10-Q and official earnings call transcript; keep transcript-only claims unconfirmed until primary wording is available.
    - Track ad and cloud market reports from independent sources.
    - Follow technical analysis of AI model progress vs. peers.
    - Re-run the 10-year DCF + three-state model annually with updated inputs and probabilities.
