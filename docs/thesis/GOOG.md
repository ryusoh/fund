# GOOG – Investment Thesis

- **Ticker / Name**: GOOG – Alphabet Inc.
- **Date**: 2025-11-15
- **Last updated**: 2026-12-26 (Search monetization, TPU pricing and customer economics in §8.2)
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
    - **Google Cloud (GCP + Workspace + Wiz + TPU systems)**
      Infrastructure and platform cloud services (compute, storage, networking, data/analytics, ML/AI), SaaS (Workspace), multicloud security (Wiz, closed March 2026), and direct external TPU systems sales, supported by co-located clean energy development (Intersect Power, closed March 2026).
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
    - Quality compounder with capital-intensive Cloud growth and embedded options.

- My edge / variant perception vs market:
    - AI Mode can turn follow-up questions into paid clicks while better ad matching supports bids. The size of the gain depends on whether the extra traffic persists after the initial rollout and earns more than it costs to serve.
    - Test whether profitable AI queries, recurring Cloud orders or customer-financed TPU deployments can beat the expectations implied by the price. The latest reverse valuation is in §8.2.
    - Measure YouTube subscription contribution after content costs. Value Waymo separately after ownership dilution and funding.
    - Watch for behavioral remedies that change distribution economics even if regulators leave the company intact.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/GOOG.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

Valuation-relevant context (as of thesis initiation, Nov 2025): net cash >$100B.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

**Search.** Query history, habitual use and repeated conversion measurement connect high-intent traffic to a deep advertiser auction. A new interface can win attention before it can match advertiser returns. Google can take existing campaigns into AI answers, Maps and shopping. The risk is that answer engines intercept commercial intent or require more costly inference per paid action. Monitor desktop and mobile separately. Android and Chrome help Google reach users. US remedies limit exclusivity and compel certain data sharing and syndication.

**YouTube and the ecosystem.** A large audience attracts creators, whose content can bring viewers back across mobile and connected TV. Shared advertising tools and subscriptions give Google more ways to earn from that attention. Test the economics after creator payouts and content costs before assuming that added viewing time raises profit.

**Cloud.** A workload tied to proprietary data, security permissions, analytics and staff training is costlier to move than rented accelerators. TPUs can improve cost per useful task, while a common software interface also makes competing chips easier to adopt. Credit durable economics only where collected customer revenue pays for power, bridging rentals, software support and hardware renewal.

**Duration.** The [evidence on Search referrals, paid clicks and Cloud share](../research/tickers/goog-upside-underwriting.md#how-long-can-google-keep-earning-excess-returns) supports a longer period of excess returns in Bull. The forecast distinguishes the time to replace equipment from the time competitors need to erode profit. In Base, uncertain pricing on replacement capacity and weaker US desktop distribution bring forward the fade.

### 2.2 Unit economics & returns

- Unit / contract economics (conceptual):
    - Ads:
        - Separate paid volume from auction pricing. Incremental AI queries require inference and capacity even when they generate no click.
        - Test contribution after TAC, inference costs and the capital needed to serve traffic.
    - Cloud:
        - High upfront capex and R&D; strong operating leverage as utilization grows.
        - Track Cloud EBIT after rental and depreciation costs. The central path exceeds Q3 FY26’s 36.2% margin early on. Test a 30% ceiling and the reported margin independently in §8.2.
    - Subscriptions:
        - High gross margin, relatively low incremental cost per subscriber.
    - Hardware:
        - Lower margins, but strategic to showcase AI and tightly integrate services.

- Returns on capital:
    - Services generates substantial operating profit. Shared AI research and infrastructure make standalone capital returns uncertain.
    - Measure collected Cloud cash against installed capital, rentals, inventory and replacements. The segment disclosure omits the invested asset base.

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

| Claim                   | Q2 2026                                                                          | Q3 2026                                                                                                                     | Next test                                                                 |
| ----------------------- | -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| Search monetization     | AI Max reached half a million advertisers while AI Mode formats were in testing. | **Strengthened.** Multi-turn and international expansion announced. AI Mode still monetized below traditional Search.       | Compare paid clicks, CPC, Search TAC and margins with the prior curves.   |
| Cloud demand            | Existing customers exceeded commitments by over 50%.                             | **Continued.** Customers using Gemini Enterprise a year earlier more than quadrupled spend with Google. The cohorts differ. | Reconcile hosted billings, deliveries and collections.                    |
| Infrastructure spending | Raised FY2026 capex guidance to $195–205B.                                       | **Continued.** Reaffirmed the range and expected a further increase in 2027.                                                | Compare FY2026 cash purchases of property and equipment with the range.   |
| Cloud capacity          | Planned to rent more compute in Q3 and expected modest margin pressure.          | **Narrowed.** Usage began late in Q3. Management expects more usage and margin pressure in Q4.                              | Test the 30% Cloud margin threshold alongside TPU sales and inventory.    |
| TPU systems             | Procurement follows customer commitments.                                        | **Partly supported.** A filed lease identifies Google as seller. Annual deliveries and margin remain uncertain.             | Compare Cloud growth with inventory, collections, returns and new equity. |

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
    - **Waymo**: scalable robotaxi/logistics business (>925k weekly paid rides, $126B Feb 2026 funding round).
    - **Consumer AI (Gemini 1B+ MAU)**: paid AI subscriptions, Workspace AI attach, and agentic commerce.
    - Health/biology (Verily, Calico), logistics (Wing), and non-operating public equity stakes (Anthropic, SpaceX).
    - External monetization of TPUs / AI infra to third parties (Anthropic/Broadcom, Crux AI/Blackstone, Meta, enterprise) plus multicloud security attach (Wiz) and behind-the-meter power (Intersect Power).
    - Potential structural unlock (clearer segment disclosure or partial spin-outs such as GFiber).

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

Use $11.22931 of normalized FY26 earnings. Start with $168.59B EBIT plus $2.60B net financing income, apply 19% tax and divide by 12.348B fully converted shares. Exclude volatile investment gains, including $127.282B through September. Reserve preferred payments in the financing bridge and avoid a second deduction on the converted basis. FY26 is an estimate. The next five years run through FY31, covering the initial commissioning period. Two growth stages reproduce FY28 and FY31 diluted EPS. Additional dilution is zero because issuance enters shares.

GOOG uses 20% boom, 58% Normal and 22% Bear. The shared AI stress in `data/analysis/risk_policy.json` remains 20/55/25. The three-point difference reflects the [issuer-specific cash spending test](../research/tickers/goog-cycle-calibration.md). Keep the shared regime labels for portfolio stress. Within boom, allocate 60% to hosted demand and 40% to higher TPU transfers. Within Normal, independently cross a 60% chance of continued construction with a 60% chance of stronger orders. Each split expresses a modest tilt toward management’s capacity and backlog outlook. They are judgments without empirical joint frequencies. Re-estimate the dependence when contract-specific minimum builds and collections become visible.

Limit paid hours to the smaller of explicit orders and 85% of available chip-hours. Price transfers separately at delivery. Deduct internal server replacements, inventory, cash taxes and the cost of offsetting stock awards. Capitalize funded core cash flows after FY31. Add net liquidity after a $20B reserve, equity stakes and attributable Waymo less remaining Bets. Divide by each path’s closing shares after financing. Aggregate prices within each state and solve the exit P/E using pooled FY31 income and shares. §8.2 reconciles the ten paths and the value of unproven assumptions.

The [auction and pricing study](../research/tickers/goog-monetization.md) links paid clicks to CPC across the cycle. Use explicit growth through FY33. Reprice one third of retained hosted hours each year at a 14.645% assumed discount. Index incremental hours to the change in annualized system, facility and operating cost for a buyer. Protect neither net price nor utilization on the strength of backlog alone. Keep expense per hour independent of changes in the selling price. Incremental volume at old CPC bears ten additional points of serving expense against 54% pre-depreciation contribution and fifteen points of capital budget. Auction gains alone add no traffic cost. Strong hosted requests rise for two years, then retain two-thirds and one-third of that increment in FY29–30. Bill only available hours. Keep weak orders, delivery schedules and the joint loss stress intact.

Model a 40% or greater annual cut in cash PP&E with 11% probability in FY28 and another 11% first in FY29. Within either timing use 71% funded resilience and 29% Search erosion. These are smoothed judgments from few comparable periods. The event measures owned spending. Low utilization can persist without a cut and a customer can take ownership even while demand grows. Track both mechanisms separately.

The FY31 exit P/E follows from cash flows. Charge reinvestment before crediting growth, limiting returns to the lower of commissioned capital productivity and the scenario ceiling. In Bull, retain 26.56% of core operating profit in FY34–45 targeting 8.5% growth at up to 32% returns. Fade over FY46–52 toward perpetual growth of 3.5% on 14% returns from FY53. Base retains 24% in FY34–39 targeting 6% at up to 25%, then fades over FY40–46 toward 3% on 12% from FY47. In Bear the earned return is negative. Allow no growth premium. The [operating hurdle](../../scripts/analysis/goog_capital.py) uses a five-year median of paired nominal Treasury rates and implied equity premiums.

### 4.2 Bull Case – Hosted demand or system deliveries

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.16951340
    - `growth.nearTermCagr`: 0.33130977 (`nearTermYears`: 2)
    - `valuation.exitPe`: 25.562477

- EPS CAGR rationale (16.951340%) — Paid clicks and CPC start at 11% and 4%, the nine-month changes. Click growth declines one point a year. CPC holds four years before fading. Hosted requests rise 20% above the original curve for two years before fading to 91B hours in FY31. Systems transfers 5.2 GW in FY31 while requesting 47B hosted hours. Neither path issues common equity. FY28 EPS is $19.90. FY31 Search reaches $481.41B, Cloud services $443.06B and systems $96.00B. Sales of $1,264.65B at a 31.09% net margin on 12.3485B shares imply $31.84 EPS.
- Exit PE rationale (25.562477x) — At 9.25% operating WACC, core flows through FY52 contribute $410.28 per share, the residual $285.34, liquidity $69.72, stakes $37.30 and Waymo net of remaining Bets $11.19. The FY31 exit is $813.82 before dividends.

### 4.3 Base Case – Four combinations of spending and orders

- JSON mapping:
    - `prob`: 0.58
    - `growth.epsCagr`: 0.11400209
    - `growth.nearTermCagr`: 0.22760822 (`nearTermYears`: 2)
    - `valuation.exitPe`: 18.992490

- EPS CAGR rationale (11.400209%) — Paid clicks start at the 7% post-reopening trend and fade to 3.5%. CPC starts at 4% and fades to 2.5%. Build and Tight request 10% more hours for two years before fading. Build and Overbuild share a spending plan. Tight and Restraint share the lean plan and may repurchase stock at discounted intrinsic value. Orders vary independently. FY28 EPS is $16.92. FY31 Search reaches $408.91B, Cloud services $319.49B and systems $68.16B. Sales of $993.77B at a 28.92% net margin on 12.2829B shares imply $23.40 EPS.
- Exit PE rationale (18.992490x) — At 9.25% operating WACC, core flows through FY46 contribute $194.56 per share, the residual $151.49, liquidity $57.55, stakes $30.98 and Waymo net of remaining Bets $9.76. The FY31 exit is $444.34 before dividends.

### 4.4 Bear Case – Weak Cloud utilization with two Search outcomes

- JSON mapping:
    - `prob`: 0.22
    - `growth.epsCagr`: -0.04746040
    - `growth.nearTermCagr`: -0.06674516 (`nearTermYears`: 2)
    - `valuation.exitPe`: 15.182924

- EPS CAGR rationale (-4.746040%) — Erosion loses 4% of Search sales annually. Resilient funds 4% paid-click growth in FY27 and 2% thereafter at flat CPC. Each cut date carries 3.19% Erosion and 7.81% Resilient. Both fund one or two years of Build spending before incremental traffic charges, pay sticky leases and absorb $25B of calls. Conditional FY28 EPS is $9.78. FY31 Search reaches $267.76B, Cloud services $162.61B and systems $27.60B. Sales of $601.96B at 17.34% net margin on 12.3485B shares imply $8.453 EPS.
- Exit PE rationale (15.182924x) — At 10.75% operating WACC, cash flows through FY40 contribute $48.83 per share, the residual $34.81, liquidity $23.15, stakes $13.32 and Waymo net of remaining Bets $8.23. Negative earned returns preclude a growth premium. The conditional exit is $128.34. Use the separate delayed losses in §8.2.

## 5. Quantitative Summary & Model Check

The canonical scenario engine uses diluted earnings, with zero additional dilution. Compare its return with the 6.5% benchmark and 12% hurdle. Check the dated cash bridge and sum-of-the-parts valuation in §8.2 before sizing. The sum of the parts uses the same four conditional Base forecasts and separates hosted services from TPU sales. Its reconciliation isolates the effects of discounting, ownership, financing and scenario weights.

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

Keep the governance trim review open. Test the actual portfolio weight and the permitted maximum separately against the 10% NAV loss budget and 12% tolerance. Use Erosion and delayed spending cuts for the loss tests. Averaging the four bust paths understates the severe loss. A breach under slower spending cuts requires review of commitments and financing before sizing. The dated tests in §8.2 authorize no trade or cap change.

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
    - Search query volume and share by region, paid clicks, CPC, Search TAC and Services margin after depreciation. Compare actuals with both the prior and revised forecasts.
    - Paid hours within powered capacity, net realized yield and service collections excluding systems. Separate renewal activity from new deployments.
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
    - Two consecutive declines in Search sales while Microsoft ex-TAC ad sales and Meta pricing grow suggest substitution. Test erosion even in a capacity boom.
    - Track a capacity cut with stable Search separately. Compare contracts, price per billed hour and cash conversion to total investment.
    - Multi-year slowdown in Cloud to low single-digit growth; margin compression.
    - Prolonged near-zero/negative TTM FCF, rising depreciation faster than revenue, and continued net dilution.
    - Adverse structural regulatory outcomes (e.g. forced separation, strict targeting bans).

- Signals we remain in Base:
    - Search/YouTube growth roughly in line with digital ad market.
    - FY27 Cloud around $186B (+67% on the FY26 estimate), including about $38B of transferred systems. Revisit the thesis if rented compute and depreciation prevent the modeled margin or inventory fails to turn into cash.
    - FCF gradually recovers and share count stabilizes without a return to the former buyback tailwind.
    - Regulatory noise but no game-changing remedies.

---

## 8. Evidence Log & Updates

Append-only log of new information and how it affects Bull/Base/Bear.
Machine-readable records: `valuation/evidence/GOOG.jsonl`.

### 8.1 Log index

- Confirmed primary evidence JSONL: `valuation/evidence/GOOG.jsonl`
- Q3 2026 earnings dossier: `docs/research/tickers/goog-q3-2026-earnings.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-26 – Search monetization and hosted TPU prices

**Decision.** Keep the research hold and trim review. The [24-filing study](../research/tickers/goog-monetization.md) supports a longer paid-click and CPC growth path. The Cloud evidence is weaker. A minimum commitment protects some demand while leaving price, utilization, mix and ownership open. Keep the 20/58/22 weights, both cut dates and 29% conditional Search decline. Keep 9.25% operating WACC and the 1.5-point Bear spread. This replaces the operating assumptions and valuation below.

| Measure                                             |          Previous |           Revised |
| --------------------------------------------------- | ----------------: | ----------------: |
| Base annual Search growth through FY33              |             7.71% |             8.66% |
| Annual erosion of Build revenue per billed hour     |             4.97% |             4.26% |
| FY31 Base Search sales / Cloud services, USD B      |   390.36 / 313.77 |   408.91 / 319.49 |
| FY31 Base EPS / funded exit                         |  $22.26 / $416.28 |  $23.40 / $444.34 |
| Direct operating DCF / benchmark today              | $275.02 / $310.57 | $294.09 / $332.45 |
| One year forward / annualized return on mean wealth |   $329.77 / 8.03% |   $353.00 / 9.51% |

**Cash conversion.** Four post-reopening changes imply 6.98% click growth and 3.44% CPC. All three two-year auction growth rates through Q3 exceed 13%. Lower AI Mode monetization argues for a fade. For Cloud, flat on-demand schedules coexist with a 14.65% decline in the median of 23 matched machine-region spot medians. Assume one third of existing volume resets each year. New orders follow buyer cost, retaining an unverified initial premium of 68% in Build. Expense does not fall with a price concession. Keep customer commitments inside existing capacity and delivery assumptions.

**Value.** The [sensitivity figure](../research/tickers/visuals/goog-monetization.png) shows both valuation methods. Split the interaction equally for $14.42 of Search upside and $7.46 of Cloud upside. FY31 expected free cash flow rises $12.21B. With 8% clicks and 4% CPC growth through FY33 outside Bear, the one-year comparison rises to $380.81. Add 2.5% annual hourly erosion and it reaches $397.80, above the $389.20 Class C mean. At 4.83% uniform erosion alone direct DCF falls to the $289.20 close. Halving the premium to buyer ownership gives $261.02 on direct DCF. Keep separate valuations for each risk.

**Sizing and verification.** At 4% cash, grouped scaled Kelly is 7.93% versus 7.72% unpooled. The $97.29 delayed Erosion exit still risks 12.01% of NAV at the dated 18.10% exposure. Preserve the 25% cap. The $258.45 entry at 12% lies below the quote. The 9.51% return on expected wealth differs from 5.92% across path log returns. No trade.

**Tests.** Review Q4 on February 15, 2027. Obtain two renewals matched on region, generation and terms. Revisit at declines above 9% or margin below 30%. The Q1 2027 tests cover two-year annualized paid clicks and CPC of at least 7% and 4%, and segment margin of at least 36.2%. Compare with competitors and separate rental pressure from hardware mix. Retain earlier registered forecasts, including the $287.578B FY27 Search estimate. The new Base is $287.68B. Refreshed smoothed EPS checkpoints differ from annual operating EPS of $14.17, $16.92, $19.44, $21.63 and $23.40 in Base and $15.63, $19.90, $24.71, $28.78 and $31.84 in Bull.

#### 2026-12-26 – Recalibrating the timing of a spending reversal

**Decision.** This replaces the equal split and eight-path valuation below. The [cycle study](../research/tickers/goog-cycle-calibration.md) finds zero immediate and one delayed severe cut in seven clustered starts. With uniform smoothing that gives 11% in FY28 and 22% cumulatively by FY29. The existing 25% was the shared AI stress prior. Leave that portfolio test intact. Applying start-year rates to a mature run is a judgment. Only one historical run reached a third consecutive doubling with complete follow-up.

Three half-weight analogues support 29% conditional Search loss. Google cut spending 65.7% in FY09 while owned-site ads rose 9.1%. That older measure includes more than Search. The two chip comparisons have weaker exposure matching. Allow the same conditional split at both dates. The seven-year decline is a severe loss assumption. A return to the prior 50/50 split at today's timing takes value to $309.35.

| Measure                               |             Prior |           Current |
| ------------------------------------- | ----------------: | ----------------: |
| Sharp cut in FY28 / by FY29           |         25% / 25% |         11% / 22% |
| Cut with erosion across either year   |             12.5% |             6.38% |
| FY31 conditional Bear price           |           $126.51 |           $128.34 |
| Benchmark value / one-year comparison | $303.83 / $322.61 | $310.57 / $329.77 |
| Direct DCF / return on mean wealth    |   $268.97 / 7.56% |   $275.02 / 8.03% |

**What moved value.** Change the Search split first (+$1.39), reduce cumulative risk by three points (+$6.27), then pay for a second year of spending in half of Bear (−$0.92). The [funded paths](../../scripts/analysis/goog_cash_flows.py) produce $144.38 and $108.64 for FY28 cuts versus $133.03 and $97.29 after another year of committed spending. Putting all delayed cases in Base instead gives $334.50 today. Customer minimums support deliveries while their timing, external financing and ownership terms leave utilization and collections uncertain.

**Comparison.** The [one-year bridge](../research/tickers/goog-cycle-calibration.md#valuation-bridge-and-opposing-cases) still leaves $59.43 to the $389.20 Class C reference. Sustaining Q3 Search economics and slowing the decline in billed-hour yield to 2.5% annually outside Bear reaches $397.80 in one year. No change to the 9.25% WACC, distress spread, funded duration or price assumptions. The 12% annual hurdle would require $372.00 benchmark value at the $289.20 close.

**Sizing and measurement.** Keep the trim review and research hold. The dashboard's 4.40% scaled Kelly at 4% cash falls to 4.16% across individual paths. At 4.46% cash these are 3.10% and 2.86%. Across individual paths geometric return is 4.75%. At the rounded 18.10% weight, using exit prices before dividends, the two-year Erosion delay consumes 12.01% of NAV and three years 12.62%. The budget is 10% with 12% tolerance. No change to holdings or the 25% limit.

**Tests.** Review commitments on February 15, 2027. Identify any binding FY28 PP&E schedule over 60% of actual FY27 spending. Monitor customer ownership, inventory, utilization, cash collection and rival auction metrics. Two quarters of falling Search against healthy rival ads challenge resilience even if spending keeps rising. Keep the original 25% cut and 12.5% joint-growth registrations. The current joint FY28 rise and decline probabilities are 7.81% and 3.19%. New two-year forecasts share their group. The FY27 deficit weight is now 6.38%. Refreshed EPS checkpoints interpolate between FY28 and FY31. The Base threshold uses 78% and Bull uses 20%. Annual Bear operating EPS is $11.29, $9.78, $8.63, $8.30 and $8.45.

#### 2026-12-26 – A Cloud spending bust can leave Search profitable

**Decision.** Supersede the seven-path valuation below. Keep the shared 20% boom, 55% Normal and 25% bust. The [independent evidence and probability tests](../research/tickers/goog-search-and-capital.md) support removing certainty of Search erosion in a bust. Split bust evenly as an uncalibrated judgment. Preserve every other path and the full Erosion loss. The existing trim review and research hold continue.

**What changed.** Alphabet bought fewer servers in 2019 while Search grew 15%. Q3 FY26 clicks and CPC imply 12.32% growth compared with reported 11.99%. These observations challenge automatic collapse. Lower AI Mode monetization and the cost of inference constrain the upside. Both busts retain weak Cloud orders, higher funding costs and no long-term growth premium. Incremental traffic bears operating and capital costs before funding the exit.

| December 24 close of $289.20                              |          Previous |           Revised |
| --------------------------------------------------------- | ----------------: | ----------------: |
| Probability of spending bust and sustained Search erosion |               25% |             12.5% |
| FY31 conditional bust exit                                |           $108.64 |           $126.51 |
| Expected FY31 exit before dividends                       |           $405.62 |           $410.09 |
| Benchmark value / one-year comparison                     | $300.52 / $319.10 | $303.83 / $322.61 |
| Direct operating DCF including net assets                 |           $266.24 |           $268.97 |
| Mean-wealth CAGR / 12% entry                              |   7.32% / $233.63 |   7.56% / $236.21 |

**Comparison series.** Preserve the original December 26 observation of $310.84. The separate [restated history](../../data/analysis/GOOG.history.json) applies the new assumptions to the original $10.4231 EPS and gives $282.02. The live valuation uses normalized $11.22931. The driver and historical comparisons give 8.29% and 8.34%, respectively, on their own growth assumptions.

**The larger disagreement.** Moving 12.5% of mass from $108.64 to $144.38 and discounting at the benchmark adds $3.31 today. Holding boom fixed and shifting weight from Normal puts the benchmark crossing at 31.82% bust odds. A 7.55% shortfall in realized hosted prices also erases the premium. Cloud's 36.2% margin predates the full rental ramp. Applying it as a ceiling gives $288.84. Faster paid Search growth with slower hosted yield declines gives $388.13 in one year. The [sensitivity model](../../scripts/analysis/goog_sensitivities.py) prices the two mechanisms separately.

**Capital and comparables.** Incremental nine-month operating income after tax over net cash PP&E plus acquisitions and intangible purchases is 16.1%. Operating cash after PP&E and the stock compensation addback is negative on a trailing basis. Review utilization after commissioning before extending returns. The unchanged 18.70× Base exit sits near the 18.72× weekly lower quartile and below the 23.69× annual lower quartile. Historical GAAP includes large investment marks. The normalized EPS path earns 22.06% in its first two years and 9.99% thereafter. No matching two-year normalized consensus series was available. The five-year horizon matches the operating exit. Extending it mechanically to ten years gives 9.5% on mean wealth without fresh operating evidence.

| December 26 model comparison          | Bull / Base / Bear weights | Later EPS growth      | Exit multiples         |
| ------------------------------------- | -------------------------- | --------------------- | ---------------------- |
| GOOG                                  | 20 / 55 / 25%              | 14.92 / 9.99 / −4.25% | 24.99 / 18.70 / 15.11× |
| [NVDA](../../data/analysis/NVDA.json) | 20 / 55 / 25%              | 18.02 / 8.66 / −5.40% | 28 / 20 / 17×          |
| [AVGO](../../data/analysis/AVGO.json) | 20 / 55 / 25%              | 11.68 / 5.31 / −6.74% | 27 / 19.5 / 14×        |
| [VT](../../data/analysis/VT.json)     | 25 / 50 / 25%              | 7.41 / 4.92 / 0.35%   | 23.46 / 18.36 / 13.26× |

Common spending risk across suppliers and buyers can produce different earnings outcomes. Alphabet retains the Search auction and assumes capital risk on hosted machines. VT diversifies firm-specific losses. Use the actual cash return on the next fleet to revisit the multiples.

**Sizing.** At a rounded 18.1% weight, Erosion costs 11.30% of NAV and three years of delayed spending cuts cost 12.62%. At the 25% limit those losses rise to 15.61% and 17.43%. The dashboard reports 2.33% scaled Kelly at 4% cash versus 2.08% before grouping. With 4.46% cash these are 1.05% and 0.80%. Keep the hold. No trade or limit change.

**Prospective checks.** Review the FY27 budget and Search metrics by February 15, 2027. Preserve the original 25% FY27 cash-deficit record even though the revised paths imply 12.5%. Reconcile the FY27 Cloud margin with 36.2%. Record a FY28 cash capex cut of at least 40% and the subset accompanied by growing Search sales in one evidence group. The FY27–31 automatic checkpoints cover Base and Bull. They interpolate FY28 and FY31 EPS and omit the lowest scenario.

#### 2026-12-26 – What would justify a $390 Class C target?

**Base unchanged.** The [seven operating paths](../../scripts/analysis/goog_cash_flows.py) imply **$319.10** on a 12-month basis. The strongest case for paying more is that advertisers keep bidding for AI traffic and Google keeps more revenue per hour of compute. The strongest objection to our own forecast is how quickly we expect cash spending to fall. Keep the existing trim review and the research hold. No trade.

**Compare the same dates.** At the December 24 close of $289.20, the [GOOG snapshot](../../data/analysis/GOOG.json) showed $389.20 from 15 analysts ($320–460). [S&P Global via Stock Analysis](https://stockanalysis.com/stocks/goog/forecast/) showed $391.76 from 61, median $388.50, range $300–500 and Strong Buy, with a December 16 update date. [Finanzen’s Class C table](https://www.finanzen.net/schaetzungen/alphabet) showed $384.18 from 60 when checked December 26. Providers can share contributors. Use each panel separately and exclude Class A.

The direct DCF of $266.24 discounts operating cash at business risk. The $233.63 entry threshold requires a 12% return. For the analyst comparison, roll the $300.52 benchmark value forward by 1.065 / 1.003, removing one year of reinvested dividends. This holds assumptions constant. The 0.3% dividend convention removes $0.96 from the weighted comparison and $1.19 from the conditional one. Equivalently, multiply each FY31 exit before dividends by (1.003 / 1.065)⁴.

| Path     | Weight | FY31 exit | Implied price in one year |
| -------- | -----: | --------: | ------------------------: |
| Bull     |    20% |   $747.55 |                   $588.09 |
| Base     |    55% |   $416.28 |                   $327.48 |
| Erosion  |    25% |   $108.64 |                    $85.47 |
| Weighted |   100% |   $405.62 |               **$319.10** |

**Two ways to explain the $72.66 gap to $391.76.** These are alternative calculations. The targets do not disclose each analyst’s assumptions.

1. **Risk.** Keeping Bull and Base in their 20:55 ratio and excluding Erosion gives **$396.98**. With the same payoffs and ratio, $389.20–391.76 would imply only 2.5% and 1.7% Erosion weight respectively. The 25% comes from a shared AI spending regime. Assigning the entire bust to seven years of 4% annual Search declines, idle capacity and $25B of calls may overstate the joint risk. Restoring ordinary Search growth **and funding the traffic** during a bust lifts $319.10 to just $333.62. The rest of the damage survives. Keep the stress for loss limits, and seek evidence on dependence before changing its weight.
2. **Earnings and valuation.** Moving from the weighted price to Base adds $8.38. Base implies 19.58× its $16.73 FY28 operating EPS at end-2027. Substituting the public $18.42 FY28 reported estimate at the same multiple adds $33.10. Moving to 21.27× adds the remaining $31.18. This sequence uses unrounded inputs. Reported and normalized EPS can differ, so $33.10 includes any basis difference. The 21.27× is a one-year-forward ratio in 2027. The fund’s 18.70× is on FY31 earnings at the FY31 exit.

**Check the denominator.** At $289.20, 15.1× uses about $19.15 trailing GAAP EPS, inflated by investment marks. The [September filing](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) shows $126.755B of net debt and equity gains in nine months. The 22.5× quote uses the smaller vendor FY26 estimate of $12.87. FY27 at $15.47 gives 18.7× today. The model starts with $11.23 of normalized FY26 EPS. Its FY27 operating forecast is $14.15, above the smoothed $13.71 checkpoint. Starting today at $15.47 and compounding through FY27 again would count growth twice.

##### Where sales and cash disagree

USD billions. Public figures are the December 26 Class C fiscal table linked above. Coverage and free cash flow definitions can differ across rows. Public estimates are indicative and cannot be attributed to the 61 target contributors.

| Fiscal year | Base sales | Public sales | Base EBIT | Public EBIT | Base FCF | Public FCF |
| ----------- | ---------: | -----------: | --------: | ----------: | -------: | ---------: |
| 2027        |     619.57 |       636.80 |    212.79 |      217.41 |    43.53 |     −45.80 |
| 2028        |     736.81 |       785.19 |    251.22 |      273.32 |   156.83 |     −11.33 |
| 2030        |     908.23 |     1,040.31 |    301.25 |      379.75 |   267.34 |     168.59 |

**Our sales may be low.** FY27 EBIT margins are already close at 34.3% versus 34.1%. Holding other sales fixed, Cloud would need $203.0B versus Base $185.8B and Bull $215.1B to match public group revenue. By FY30 the public margin reaches 36.5% versus our 33.2%. That requires durable operating leverage as new assets enter service. The [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) described lower AI Mode monetization, a rental ramp after minimal Q3 impact and no separate TPU margin. A 36.2% ceiling on Cloud margin throughout the forecast lowers the one-year comparison to $303.18.

**Our cash recovery may be early.** Base FY27–28 FCF totals **+$200.36B** versus **−$57.13B** in the public table. Even Erosion has positive FY28 FCF. Base cash capex falls from $223.36B to $164.11B. Public operating cash less public FCF implies $322.66B and $372.61B of outlays if the definitions and samples match. These residuals are not capex guidance. The CFO reaffirmed $195–205B for FY26 and a significant increase in FY27. Reconcile collections, depreciation, leases and replacement spending before crediting the higher sales. The [paired investment test](../research/tickers/goog-upside-underwriting.md#five-year-outcomes-at-fixed-odds) translates to $331.23 in one year with higher sales alone and $294.95 with the associated spending. The cash model charges stock awards once. The dashboard’s low cash-conversion diagnostic does not set the exit multiple.

##### What could close the gap with all three scenarios intact?

The [sensitivity calculations](../../scripts/analysis/goog_sensitivities.py) hold weights, financing rules and operating discount rates fixed. Each row includes the one above. FY31 core cash equals core after-tax operating profit less net investment plus deferred tax, weighted across paths.

| Assumption outside Erosion                             | FY31 core cash | Value today at 6.5% | One-year comparison |
| ------------------------------------------------------ | -------------: | ------------------: | ------------------: |
| Existing forecast                                      |        $231.4B |             $300.52 |             $319.10 |
| Q3 paid clicks +8% and CPC +4% every year through FY33 |        $245.0B |             $340.30 |             $361.33 |
| Hosted yield falls 2.5% annually instead of about 5%   |        $258.2B |             $362.23 |             $384.62 |
| Replace 2.5% with a 1.80% decline                      |        $262.1B |             $368.95 |             $391.76 |

The Search case pays for incremental traffic and equipment. The yield case keeps paid hours capped and assumes pricing improves without extra cost per hour. Reject the extension if paid growth fades, Services margin falls below 40%, or rebates and inference costs absorb the gain. With unchanged operations, the same target instead needs about **7.97%** operating WACC versus 9.25% today, keeping the Bear spread. Do not add these approaches together.

**New customer evidence.** [Anthropic’s November 19 prospectus, pp. 179–180](https://www.sec.gov/Archives/edgar/data/2130357/000162828026074944/anthropicpbc-424b4.htm) discloses a Google hosting minimum of about $121.3B over April 2026–July 2033 with a qualified true-up. Separate 2028–31 TPU capacity has estimated payments of $125–150B without a fixed dollar commitment. The route can be hosted, purchased directly or supplied through third parties. September Cloud backlog of $560.8B predates some amendments. Base already includes $617B of hosted AI revenue and $234B of system sales in FY28–31. Overlap and Alphabet’s share are unknown. **Book $0 incremental today.**

For scale, suppose half the $137.5B midpoint reaches Google and half of that is incremental. Four equal, externally financed transfers generate $8.59B annual sales. A 45% gross margin less eight points of expenses and 17% tax gives $2.64B annual cash profit. Fund 45 days each of sales and product cost up front ($1.64B), release it in FY31 and discount FY28–31 receipts at 9.25%. That adds **$0.59 per share** on 12.348B shares before any renewal. At 28% gross margin it adds $0.30. Withdraw the example if Alphabet finances the customer or those deliveries displace existing orders. The larger opportunity is repeat demand at attractive prices.

**Check the exit multiples.** The weekly reported P/E lower quartile is 18.72×. The 2004–25 annual lower quartile and median are 23.69× and 27.46×. Our normalized 18.70× Base and 24.99× Bull use cash after replacement. Extending Base by six years adds $9.41 today. Cutting Bull to six years costs $12.47. Extending Bull to eighteen adds $11.85. The five-year exit still includes the later cash flows. The earlier review cut Bear growth from +2% to reflect persistent underutilization. This review leaves its −7.50% fade intact pending evidence on the joint loss.

A one-year check divides the annual EBIT increase after 17% tax by cash capex less depreciation plus the cash acquisition and intangible purchase line. Using each latest annual filing gives [Alphabet FY25](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm) 19.2%, [Meta FY25](https://www.sec.gov/Archives/edgar/data/1326801/000162828026003942/meta-20251231.htm) 20.6% and [Microsoft FY26](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm) 26.6%. June and December year ends differ. This rough check omits working capital and commissioning lags. It gives little support for assuming Bull’s 32% reinvestment ceiling persists indefinitely.

**Decision and tests.** The independent operating forecast gave $215.16 at the benchmark. Replacing its blended TPU growth with explicit deliveries, working capital and spending raised it to $224.65. It carries 30% downside, a shorter growth period and no separate equity stakes or Waymo valuation. Its reviewed FY31 Base EPS is $19.95 versus $22.26 here. Keep the more detailed seven paths at $300.52 pending validation. No change to probabilities, EPS, exit multiples or limits. The prior sensitivity range of 4.3–10.7% annualized still falls short of 12%. No paired first filings are available to score.

Review Q4 clicks and CPC together by February 15, 2027. Compare FY27 operating income with $217B and annual operating cash less cash PP&E with zero. An earnings beat alongside a cash deficit would support faster deployment while challenging our funding schedule. Revisit renewal assumptions when the economics of commissioned cohorts are observable.

#### 2026-12-26 – Investment required for higher sales

[Annual forecast and cash-flow review](../research/tickers/goog-upside-underwriting.md#how-much-of-the-new-capacity-must-alphabet-sell) · Keep the published 7.32% expected CAGR and 0.57% scaled Kelly at $289.20 pending the FY27 budget. S&P Global and FactSet both show roughly $786B FY28 sales with negative free cash flow. Higher sales alone lift CAGR to 8.13%. Using the S&P cash-flow spread as an investment proxy lowers CAGR to 5.64% and scaled Kelly to zero.

At S&P sales, [equal FY27 and FY28 capital budgets](../research/tickers/goog-upside-underwriting.md#what-to-look-for-in-the-next-budget) of about $245B a year absorb the entire return gain. Under the higher spending implied by the cash-flow spread, setting a 75.23% minimum for paid utilization in every Base path in FY29–33 restores the published return. Check the spending schedule, customer equipment transfers and collections at the next call.

#### 2026-12-26 – How long the moat can last and what capital costs

**Decision.** Allow two six-year intervals of profitable reinvestment after FY33 in Bull and one in Base. Keep 9.25% operating WACC plus 150 bp in Erosion. At the December 24 close of $289.20, expected FY31 wealth including reinvested dividends rises to **$411.74**. That implies **7.32% annualized**, above the 6.5% benchmark and below the 12% hurdle. The price for 12% is**$233.63**. The stock clears the benchmark only by $11.32 and remains above the $266.24 direct operating valuation.

**Why change Bull?** The old rule used management's six-year useful life as the limit on high returns. That measures replacement timing. The [moat study](../research/tickers/goog-upside-underwriting.md#how-long-can-google-keep-earning-excess-returns) finds almost thirteen years of global referral resilience and independent evidence of Cloud share gains. In the two successful paths, assume advertiser returns and workflows tied to customer data survive two hardware changes. Keep paying for the replacements. Hold FY27–33 economics, 20/55/25 probabilities, non-operating assets and perpetual assumptions fixed. This is a price-aware scenario judgment. Neither contracts nor market share establish a precise expiry date.

| Scope of the extra six years                              |   Bull P/E |   Base P/E | Value at 6.5% |  Direct DCF |
| --------------------------------------------------------- | ---------: | ---------: | ------------: | ----------: |
| None, prior revision                                      |     22.18× |     18.70× |       $288.05 |     $255.42 |
| Bull Services after shared costs, approximate attribution |          — |     18.70× |       $294.22 |     $260.77 |
| **All Bull core profits**                                 | **24.99×** | **18.70×** |   **$300.52** | **$266.24** |
| All Bull and Base core profits                            |     24.99× |     19.74× |       $309.93 |     $274.40 |

**What has to persist.** The 12% Hosted path earns 34.80% on commissioned capital, capped at 32%. The 8% Systems path earns 29.65%. Investing 26.56% of profit therefore funds 8.50% and 7.88% growth. The two FY31 exits rise to $819.75 and $639.24. Direct DCFs are $533.41 and $417.63. No shares change hands in either path. The new Bull multiple of 24.9944× nearly matches the proposed 25× and the 2018–25 year-end median of 25.04×. It remains below the 27.46× since-IPO median. Base at 18.70× sits just below the weekly lower quartile of 18.72×. Greater capital intensity and thin evidence on renewed pricing justify that discount for now. Base needs 32 years of elevated returns or an 8.12% operating hurdle to support 22×, varying one input at a time.

**Is WACC too high?** The [rate reconstruction](../research/tickers/goog-upside-underwriting.md#what-should-equity-and-debt-cost) puts the five-year median at 9.26%, the December 24 estimate at 9.57% and a longer-history beta case at 8.81% through the cycle. At 9.57% benchmark value falls to $287.69. At 8.81% it rises to $320.55, or $308.23 if the lower rate first applies to perpetual cash flows. Keep the moat benefit in cash flows. Lower the rate only with evidence of less exposure to systematic risk or a persistently cheaper market cost of capital.

**Reconciliation.** The [seven-path bridge](../../scripts/analysis/goog_sotp.py) starts at $266.24 direct, subtracts $2.85 for timing, financing and ownership, adds $1.17 for taking the Bear spread off the first five years and adds $35.97 for switching those years to 6.5%. Rounding accounts for a cent. The $300.52 comprises $136.35 of explicit cash flows including tax runoff, $100.32 of perpetuities, $36.08 of liquidity, $20.62 of stakes and $7.16 of net Bets value. The conditional Base SOTP still matches its direct DCF at $276.23. Keep the five-year dashboard horizon for FY31 financing comparability. The detailed cash model runs through the fade, addressing the risk that a short horizon misses later compounding. The restated historical series uses its own $10.4231 EPS and gives $278.95. Preserve the published historical series separately.

**What would change the decision.** Review paid clicks, CPC, acquisition costs, inference costs and Cloud collections on February 15, 2027 and each quarter thereafter. Fall back to the Services-only case if paid demand or realized Cloud returns fail at replacement. Remove the second interval if Search also loses contribution after acquisition costs. Test Base upside if a full replacement cohort still earns 25% after all costs. Holding the other paths fixed, weaker Search growth by four points in boom brings benchmark value to $279.15. Sustained Q3 paid metrics through FY33 and 2.5% annual non-Bear hosted yield declines would give $362.23 and 11.41% annualized.

**Sizing.** With a 4% cash rate, full Kelly is 1.62% and scaled Kelly is 0.57%. At the daily 4.46% cash rate, scaled Kelly remains zero. Both valuations use the same odds and price. Erosion at $108.64 still costs 11.24% of NAV at 18% exposure versus a 10% budget. Delaying spending cuts for three years raises that loss to 12.55%, above the 12% tolerance. Retain the governance trim and financing review. No trade or change in policy, holdings or limits.

#### 2026-12-26 – What Alphabet earns after the first equipment refresh (superseded valuation)

**Decision.** At $289.20, one additional cycle of profitable reinvestment raises five-year benchmark value from $259.18 to **$288.05**, direct operating DCF from $230.39 to **$255.42** and annualized expected wealth from 4.19% to **6.42%**. Expected proceeds including reinvested dividends reach $394.66 versus $396.23 required for 6.5%. That small gap is within model uncertainty. The 12% entry price is **$223.94**. Full and scaled Kelly remain zero. Retain the loss-budget and financing review. No trade, odds, policy or holding change.

**Where the upside comes from.** The [filing reconciliation and investment schedules](../research/tickers/goog-upside-underwriting.md#how-much-growth-must-the-next-fleet-earn) support higher incremental returns. They also show why timing matters. In the [cash model](../../scripts/analysis/goog_cash_flows.py) the FY26 build contributes to FY27 earnings, while FY33 construction first contributes in FY34. Aligning capital with these earnings reduces the return estimate. The greatest change is allowing the firm to renew its advantage once before it fades. There is no change to the explicit order curves or perpetual economics.

| Cumulative change from `1b06dd932`                        |   Bull P/E |   Base P/E | Five-year value |  Direct DCF |
| --------------------------------------------------------- | ---------: | ---------: | --------------: | ----------: |
| Prior                                                     |     18.97× |     17.08× |         $259.18 |     $230.39 |
| Raise opening return ceilings from 25% / 16% to 32% / 25% |     19.22× |     17.48× |         $263.97 |     $234.54 |
| Match returns to commissioned capital                     |     19.22× |     17.43× |         $263.45 |     $234.08 |
| Retain those economics for six years before fading        | **22.18×** | **18.70×** |     **$288.05** | **$255.42** |

**Are 25× Bull and 22× Base justified?** Roughly 25× is plausible with two successful renewal cycles in Bull. After the same twelve years Base reaches 19.74×. With six years of reinvestment, hitting the pair would require core growth targets of 11.49% and 11.36% before each path's return cap. That consumes 35.9% and 45.4% of profit. Alternatively, holding growth fixed requires separate operating discount rates of 8.54% and 8.12%. Today's evidence supports neither a three-decade Base advantage nor that lower cost of capital. The growth sensitivity yields $330.31 and 9.37% annualized after repricing buybacks. Exclude it from the central forecast. The [reverse calculations](../../scripts/analysis/goog_sensitivities.py) test one change at a time.

| FY31 path | Weight | Core return, FY26–33 | Price before dividends | Direct DCF today |
| --------- | -----: | -------------------: | ---------------------: | ---------------: |
| Hosted    |    12% |               34.80% |                $721.68 |          $470.39 |
| Systems   |     8% |               29.65% |                $575.95 |          $376.97 |
| Build     |  19.8% |               23.58% |                $425.26 |          $281.84 |
| Restraint |   8.8% |               26.66% |                $425.35 |          $282.35 |
| Overbuild |  13.2% |               18.51% |                $362.57 |          $241.14 |
| Tight     |  13.2% |               29.73% |                $450.46 |          $298.83 |
| Erosion   |    25% |              -14.45% |                $108.64 |           $67.56 |

The [parts](../../scripts/analysis/goog_sotp.py) and central direct DCF both give $276.23 at 9.25%. Search contributes $146.43, Cloud services $80.72 and systems $20.28. Across all paths the $255.42 direct DCF changes by −$3.01 for timing, financing and ownership, +$1.17 for removing the Bear spread on the first five years and +$34.47 for using the 6.5% five-year benchmark. The $288.05 total comprises $121.80 of explicit operating flows and tax runoff, $102.40 of continuing value, $36.08 of liquidity, $20.62 of stakes and $7.16 of Waymo net of other Bets. Rounded components can differ by a cent.

**What remains conservative.** Across 22 fiscal year-ends since IPO, reported P/E had a 23.69× lower quartile and 27.46× median. The six-year normalized proxy had an 18.35× low in 2022 and a 27.08× median. Our Bull exit still falls below both historical medians. Base is close to the normalized low. Even the 105-observation weekly P25 of 18.72× is slightly higher. These warnings are intentional. Higher replacement spending, 9.25% capital costs and limited visibility into future net pricing justify a discount. Stronger returns after replacing the initial fleet would narrow it.

| Experiment                                                                           |   Benchmark value |        Direct DCF |
| ------------------------------------------------------------------------------------ | ----------------: | ----------------: |
| Three / twelve years before the fade                                                 | $276.12 / $309.93 | $245.07 / $274.40 |
| Two points less / more target growth through renewal                                 | $272.16 / $306.10 | $241.64 / $271.08 |
| Q3 paid Search growth through FY33 and 2.5% annual hosted yield erosion outside Bear |           $346.64 |           $306.40 |
| Cloud EBIT capped at Q3's 36.2%                                                      |           $275.73 |           $244.44 |
| Four-year server replacements                                                        |           $271.69 |           $241.15 |
| Prior Normal Search during AI bust with traffic funded                               |           $301.73 |           $266.71 |

**Updating the estimate.** Compare FY27–33 results with the dated operating schedules below. Higher repurchase prices in the two lean paths leave 12.2794B conditional Base shares in FY31. The pooled Base operating EPS series is $14.15 / $16.73 / $18.98 / $20.80 / $22.26. Smoothed checkpoints are $13.71 / $16.73 / $18.40 / $20.24 / $22.26. Preserve the published $310.84 historical observation. Replaying that date with its original $10.4231 EPS yields $267.37. Current normalized EPS is $11.22931.

Review after each major renewal. Extend toward two cycles if paid usage survives replacement, cohort collections cover full refresh costs and marginal returns still approach 32% Bull or 25% Base over a cycle. Shorten toward three years if returns regress toward 25% Bull or 16% Base, idle machines persist or serving costs rise faster than paid yield. Reconcile unit economics separately for Search, hosted services and system deliveries. A quarter of backlog growth alone cannot settle duration. Keep the February 15, 2027 review. The $108.64 Bear exit still costs 11.24% of NAV at 18% exposure versus the 10% budget. Three years of delayed spending cuts still exceed 12% tolerance. This revision was price-aware.

#### 2026-12-26 – More monetized Search traffic and higher paid Cloud usage (superseded valuation)

**Upside revision.** At the $289.20 reference, benchmark value rises from $250.95 to $259.18. Direct DCF rises from $223.06 to $230.39. Both the fundamental and automatic estimates retain the original 20/55/25 odds. The evidence log marks the new observations as incorporated to avoid a second probability adjustment. Expected FY31 wealth including dividends rises from $343.82 to $355.10. Annualized return improves from 3.52% to **4.19%**, just above the 4% cash assumption. The average of the seven individual annualized returns is 1.81%. The 6.5% benchmark and 12% target still require $396.23 and $509.67 of wealth. The 12% entry price is $201.50. Both Kelly outputs remain zero.

**What changed.** The [upside review](../research/tickers/goog-upside-underwriting.md) links each observation to a forecast assumption and a reversal test. The [cash model](../../scripts/analysis/goog_cash_flows.py) keeps the seven-path prior in `PRIOR_PATHS`. The [sensitivity report](../../scripts/analysis/goog_sensitivities.py) attributes the change across all six possible update orders. Holding probabilities, asset marks, capital costs and tail rules fixed gives the following changes.

| Mechanism | Operating evidence and underwriting                                                                                                                   | Benchmark change | Direct change |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------: | ------------: |
| Clicks    | 13%, 13% and 8% growth in the first three quarters. Multi-turn and international ads expand eligible queries. Charge the added traffic costs in §4.1. |           +$4.66 |        +$4.11 |
| CPC       | 5%, 3% and 4% growth. Stable Search TAC and advertiser returns support bids. Exclude a separate conversion uplift.                                    |           +$3.04 |        +$2.69 |
| Cloud     | Q2 and Q3 backlog changes plus sales were $76.37B and $77.61B. Existing customers exceeded commitments, but availability limits new billings.         |           +$0.53 |        +$0.53 |

The unrounded gain is $8.24 at the benchmark and $7.33 direct. Applying the same input distances in reverse gives $242.76 and $215.69. Rounding affects the totals. Reversing the change is a diagnostic of model behavior. It has no probability weight.

**Search is the larger opportunity.** [Q1 p. 41](https://abc.xyz/files/doc_financials/2026/q1/GOOG-10-Q-Q1-2026.pdf#page=41), [Q2 p. 48](https://abc.xyz/files/doc_financials/2026/q2/GOOG-10-Q-Q2-2026.pdf#page=48) and [Q3 pp. 51–52](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf#page=51) put both prior Base starting rates below every reported quarter. [Google’s rollout](https://blog.google/products/ads-commerce/ads-in-ai-mode-global/) extends ads to follow-ups in the US and ten new markets internationally. [Management](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) describes mostly incremental AI Mode queries, weaker monetization and an FX drag. Base FY27 Search rises $7.52B to $287.58B. Added traffic alone requires $0.53B serving expense on top of existing costs and $0.79B investment. FY27 Base FCF increases $1.76B to $43.53B. By FY31 the larger Search base lifts revenue by $22.53B and Base group FCF reaches $302.25B.

**Cloud can grow into the fleet.** Applying the group 55% recognition proxy to $560.8B of Cloud backlog gives $308.44B through September 2028. The revised Base needs $418.16B and Bull $487.07B, leaving $109.72B and $178.63B respectively. FY27 strong-order paths already hit the paid-hour ceiling. Filling spare hours adds $5.98B of Base FY28 hosted revenue. Base Cloud EBIT margins including systems reach 39.5% in FY27 and 38.0% in FY31 on the 53% incremental depreciation allocation. Capping margins at the Q3 36.2% gives $249.93 benchmark value. Monitor utilization after rentals, depreciation, rebates and hardware mix. Signed systems enter backlog ahead of inventory and customer transfer. Count each deployment once. Leave the $8B Base and $20B Bull consumer AI uplift, Waymo and equity marks unchanged.

##### Updated paths and reconciliation

Capex spans FY27–33 in billions. Paid utilization, EPS and exits before dividends refer to FY31. Core ROIC compares FY26–33 incremental after-tax operating profit with cumulative net investment.

| Path      | Weight | Capex |  Paid | Core ROIC |    EPS |    Exit | Direct DCF |
| --------- | -----: | ----: | ----: | --------: | -----: | ------: | ---------: |
| Hosted    |    12% | 1,442 | 78.1% |     42.8% | $32.68 | $611.47 |    $399.59 |
| Systems   |     8% | 1,205 | 57.4% |     38.1% | $25.75 | $501.12 |    $328.89 |
| Build     |  19.8% | 1,149 | 70.8% |     31.2% | $22.63 | $386.13 |    $256.70 |
| Restraint |   8.8% |   984 | 73.3% |     37.3% | $22.15 | $382.05 |    $254.54 |
| Overbuild |  13.2% | 1,149 | 57.4% |     24.5% | $20.26 | $346.19 |    $230.61 |
| Tight     |  13.2% |   984 | 85.0% |     41.5% | $23.86 | $404.75 |    $269.46 |
| Erosion   |    25% |   835 | 34.2% |    -24.4% |  $7.10 | $108.64 |     $67.56 |

The [segment DCF](../../scripts/analysis/goog_sotp.py) gives $253.16 for the four central paths, including $133.90 Search, $72.56 Cloud services and $18.55 systems. The allocation applies group capital shares, so individual parts are estimates. Holding all other parts fixed would require $127.15 from Cloud and systems to reach the quote. All seven paths give $230.39 direct. Moving to five-year shareholder proceeds changes value by −$3.39, removing the Bear spread for those five years adds $1.17 and discounting proceeds at 6.5% adds $31.02. On unrounded numbers this yields $259.18. Core FY32–40 flows including tax runoff contribute $77.67, FY41 onward $117.63, net liquidity $36.09, stakes $20.63 and Waymo net of remaining Bets $7.16.

| EPS series               |   FY27 |   FY28 |   FY29 |   FY30 |   FY31 |
| ------------------------ | -----: | -----: | -----: | -----: | -----: |
| Base operating forecast  | $14.15 | $16.73 | $18.98 | $20.82 | $22.28 |
| Base smoothed checkpoint | $13.71 | $16.73 | $18.40 | $20.25 | $22.28 |
| Bull operating forecast  | $15.63 | $19.71 | $24.05 | $27.43 | $29.91 |
| Bull smoothed checkpoint | $14.88 | $19.71 | $22.65 | $26.03 | $29.91 |

The [December 26 consensus snapshot](../../data/analysis/GOOG.json) gives $638.94B sales and $15.47 EPS if FY1 means FY27. Weighted sales are $606.39B and normalized EPS $13.62. Base gives $619.57B and $14.15. Matching Street sales with unchanged Base non-Cloud revenue needs about $205B Cloud, between Base and Bull. Verify the period, equity gains and share basis before reading the EPS gap as operating upside. Preserve the published $310.84 point-in-time value. The separate restatement on the original $10.4231 EPS gives $240.58. This review uses normalized $11.22931 EPS.

##### What could beat the benchmark?

| Experiment, all else fixed                                         |         Benchmark |            Direct |
| ------------------------------------------------------------------ | ----------------: | ----------------: |
| Search returns to its former revenue level in FY30                 |           $251.90 |           $224.06 |
| Q3 paid clicks and CPC growth through FY33 outside Bear            |           $288.60 |           $255.97 |
| Non-Bear hosted yield falls 2.5% annually                          |           $277.00 |           $245.93 |
| Both sustained Search and slower yield erosion                     |       **$306.41** |       **$271.52** |
| Non-Bear hosted yield stays flat                                   |           $297.33 |           $263.66 |
| Prior Normal Search in a bust, including incremental traffic costs |           $272.92 |           $241.72 |
| Two points less / more annual Search growth across all paths       | $240.94 / $279.40 | $214.50 / $247.97 |
| 28% TPU margin and 72% internal cost                               |           $242.72 |           $215.39 |
| Four / seven years of server life                                  | $245.38 / $266.66 | $218.34 / $236.78 |

The combined case earns **7.74%** annualized. At the reference price, any one of 2.90 extra points of annual Search growth, 21.98% more realized hosted price, 8.43% operating WACC or 41.67% Bull weight drawn from Base reaches the benchmark. The direct DCF needs 7.98% WACC. The 12% target would require 101.44% Bull with Bear fixed. None of these reverse calculations sets a forecast input.

**What would change the view.** Test longer persistence after two prints at ≥8% clicks and ≥4% CPC with stable Search TAC and ≥40% Services margin. Two prints below the previous 6% and 2.2% starting points, or persistent margin losses, call for a reset. Require realized yield per comparable paid hour and ex-system collections before crediting customer price-performance to Google. The original prediction probabilities remain on record. Hosted and Systems now exceed $240B FY27 capex, giving 20% modeled versus 65% registered. All seven paths imply positive FY28 operating cash less capex ($116–181B before award offsets) versus 30% registered. Check the lean $205B spending plan, inventory and accelerated deductions at the next release.

**Prospective tests.** Register FY27 Search & other of at least $285B at 75% and FY28 Cloud below $265B at 47%. The former rises from 20% and the latter falls from 80% in the frozen seven-path comparison. Compare signed and absolute dollar errors on both sets of assumptions at the first comparable annual release. Preserve earlier manual predictions. The [process audit](../research/tickers/goog-upside-underwriting.md#can-the-review-process-detect-a-downward-bias) explains why passing the shared checks alone cannot rule out under-crediting.

**Relative assumptions.** The December 26 configurations for [VT](../../data/analysis/VT.json), [NVDA](../../data/analysis/NVDA.json) and [ANET](../../data/analysis/ANET.json) place Base later-stage EPS growth at 4.92%, 8.66% and 16.95% and terminal multiples at 18.36×, 20.00× and 27.64×. VT uses a single growth stage. GOOG’s 10.02% fade and 17.08× reflect its own working capital, replacements and depreciation. Equipment suppliers have different capital needs. A verified like-for-like two-year consensus anchor remains unavailable.

**Risk and decision.** AI retrenchment does not establish seven consecutive annual Search declines. With funded prior Normal Search in the bust, the exit rises to $182.81. Keep the $108.64 joint loss scenario visible under the original 25% regime weight pending evidence on conditional ad performance. At an illustrative 18% weight, the original one-year spending delay implies 11.24% NAV loss versus a 10% budget. Three years imply 12.55% versus 12% tolerance. The spending commitment excludes the extra traffic budget. The [loss table below](#funding-commitments-and-loss-limits) remains applicable. Keep the trim and financing reviews open through the February 15, 2027 review. This price-aware revision leaves the independent underwriting archive outstanding. No trade or change to constraints.

#### 2026-12-26 – Orders, replacement spending and the loss budget (superseded valuation)

**Decision. Keep the trim review open.** At the December 25 reference of $289.20, the model gives **$250.95** at the 6.5% benchmark, **$223.06** on the direct operating DCF and **$195.09** at the 12% hurdle. Mean five-year wealth of $343.82 implies **3.52% annualized**, below the 4% cash assumption. Averaging the seven individual annualized returns gives 1.26%. The dashboard uses three grouped returns for Kelly, with both full and scaled Kelly at zero. The reference price exceeds the $282.60 cash-return boundary. No trade, cap or risk-policy change. Review the FY26 results and commitments by February 15, 2027. The independent forecast archive and specialist financing review remain outstanding before sizing.

**Which price series to use.** The December 26 automated refresh published $310.84 on the earlier $10.4231 EPS basis before this revision. Preserve that observation in the point-in-time history. The pipeline’s separate restatement applies the revised assumptions to the original EPS and gives $232.93. Use the revised $11.22931 normalized EPS and $250.95 fair value for this decision. The market feed reports $19.16 trailing EPS including investment marks. Its consensus period and earnings basis still need confirmation.

**What could the market be right about?** The central allocation values Cloud services at $72.68 and TPU systems at $18.55 per share. Holding the rest of the $245.62 central DCF fixed, $289.20 requires $134.81 from Cloud and systems, almost 48% more. A lower discount rate, higher Search contribution or higher equity marks could also explain the premium. Price alone cannot identify a market view on AI.

At $289.20 the benchmark needs $396.23 of FY31 wealth and the hurdle needs $509.67. Holding the other inputs fixed, each of the following changes independently reaches the benchmark.

| Input                            | Current case               | Break-even assumption                           |
| -------------------------------- | -------------------------- | ----------------------------------------------- |
| Annual Search revenue growth     | Paid clicks × CPC by state | +3.80 percentage points annually via CPC        |
| Hosted realized price            | $4.08 per FY27 Base hour   | +28.15% every year, or $5.23 in FY27 Base       |
| Operating WACC with Bear spread  | 9.25%                      | 8.22% for five-year value, 7.83% for direct DCF |
| Bull probability drawn from Base | 20%                        | 49.65%, holding Bear at 25%                     |

The 12% hurdle would require 113.8% Bull on the same arithmetic. Even transferring all 55 points of Base to Bull cannot fund it. These are diagnostics. The portfolio probabilities stay fixed. The [Iowa three-year Ironwood list price](https://cloud.google.com/tpu/pricing) of $5.40 gives limited headroom at the break-even realization after discounts, availability and vintage mix. A public configuration or contract duration supplies no fleet-wide paid-hour observation.

##### Search can diverge from Cloud

The [Q3 filing](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf) reports paid clicks up 8% and CPC up 4%. On the [earnings call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx), management described mostly incremental AI Mode queries, lower monetization, expanding ads, currency pressure and tougher Q4 comparisons. Count monetized clicks separately from total queries. Model annual paid-click growth fading from 8% to 5% in Bull and 6% to 3% in Base through FY33, with 2.3% and 2.2% CPC growth respectively. Bear combines 2% click declines with about 2.04% lower CPC. Mix and ad load enter realized CPC. Measure incremental traffic acquisition and inference costs after those embedded in the assumed 54% pre-depreciation Search margin. The other Services businesses retain the residual margin that reconciles to 46% in FY26.

Flat Search during Erosion raises that exit from $108.64 to **$135.34**. Slowing Search growth four points only during the infrastructure boom cuts weighted fair value to $241.92. Moving annual Search growth two points either way across all paths gives $233.64–270.15. Adding one point of traffic acquisition and two of inference costs as a share of Search revenue gives $241.81. Track paid clicks, commercial mix, CPC and contribution per query together.

##### Orders, installed capacity and capital returns

Read [the cash model](../../scripts/analysis/goog_cash_flows.py) with the [segment allocation](../../scripts/analysis/goog_sotp.py). Each row funds its own working capital and replacements before weighting. Capex covers FY27–33. Paid hours, earnings and the ex-dividend exit refer to FY31. ROIC measures incremental **group core** after-tax profit over cumulative net investment from FY26 to FY33.

| Path      | Weight | Capex $B | Paid utilization | Core ROIC |    EPS |    Exit | Direct DCF |
| --------- | -----: | -------: | ---------------: | --------: | -----: | ------: | ---------: |
| Hosted    |    12% |    1,424 |            78.1% |     41.2% | $31.34 | $586.21 |    $382.92 |
| Systems   |     8% |    1,187 |            57.4% |     35.9% | $24.47 | $478.43 |    $314.05 |
| Build     |  19.8% |    1,137 |            70.8% |     29.9% | $21.90 | $373.87 |    $248.54 |
| Overbuild |  13.2% |    1,137 |            57.4% |     23.1% | $19.56 | $335.54 |    $223.64 |
| Tight     |  13.2% |      972 |            85.0% |     40.1% | $23.15 | $393.38 |    $261.94 |
| Restraint |   8.8% |      972 |            73.3% |     35.8% | $21.45 | $371.41 |    $247.56 |
| Erosion   |    25% |      835 |            34.2% |    −24.4% |  $7.10 | $108.64 |     $67.56 |

**The next dollar of construction needs a customer.** Holding requested hours and transfers fixed, the lean plan beats Build by $13.40 per share on stronger demand and $23.92 on softer demand. The group earns returns on existing Search and other franchises. Those returns cannot establish the profitability of a new GW. Check contracted minimum capacity, incremental revenue, power, idle time, replacement cost and collections before crediting a higher build rate.

Hosted targets 16/36/59/76/91/102/109B paid hours over FY27–33, tapering as the fleet scales. Systems uses the leaner order curve for hosting and the Build fleet, with $81.2B of FY27 transfers. The [Anthropic announcement](https://www.anthropic.com/news/google-broadcom-partnership-compute) supports capacity coming online from 2027. [Blackstone’s venture](https://www.blackstone.com/news/press-releases/blackstone-announces-joint-venture-with-google-to-create-new-tpu-cloud/) supports third-party deployment. Neither validates billable hours, yield or margin. Substituting Build hosted demand in both boom paths gives $241.49. Halving all transfers after FY27 gives $241.74. [Page 47](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf#page=47) places the significant majority of revenue from the limited agreements signed to date in FY27. Renewal and follow-on orders remain unproven. Track control transfer, return rights, collections and support separately.

**Booked business.** [Note 2](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf#page=15) reports $560.8B of Cloud backlog within $567.7B total, including shorter contracts since Q1. Management expects just over 55% of the total within 24 months. That implies over $305.3B of Cloud if all $6.9B outside Cloud converts promptly. Applying 55% directly to Cloud gives a $308.44B proxy. Add $36B Q4 FY26 to FY27 and three quarters of evenly phased FY28. Base needs $413.67B and Bull $483.65B, leaving about $105B and $175B respectively to faster conversion, usage, renewals or new orders. Bear’s $302.84B assumes some slippage even against management’s lower implied amount. Avoid adding orders twice. [Crux](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf#page=19) accounts for $16.8B within backlog alongside $10B of possible support.

**Margin check.** FY27 Base Cloud of $185.80B includes $83.00B other services, $64.44B hosted AI and $38.36B of systems. The assumed share of incremental D&A is 53%. Cloud EBIT margins including systems are 39.5% in FY27 and 38.1% in FY31. Q3 was 36.2% before material bridging rentals. Management expects pressure from rentals, energy and depreciation, declined to quantify hardware margins and expects cycle returns above cost of capital. Independently capping the segment margin each year at 36.2% or 30% before funding and fade gives **$241.73 or $225.99**. Require ex-hardware growth and evidence on rental costs before relying on early leverage.

##### Funding, commitments and loss limits

[Note 10](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf#page=33) and [pages 58–59](https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf#page=58) give the following September 30 exposures. A one-year spending delay is a scenario judgment. The filing provides neither a calendar FY27 capex floor nor a cut date.

| Exposure                                       | Timing and treatment                                                                                                                                                                                                                                                                                                                         |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| $924.4B purchases                              | $213.4B due October 2026–September 2027 and $711B later. The overlapping $802.1B multiyear subset includes equipment, inventory, energy and content. Supply maxima run through 2032 with most payments through 2031. Some orders permit partial reductions. Separate fixed units, pricing bands and open orders before assigning cash capex. |
| Energy, content and $130.5B uncommenced leases | Energy includes take-or-pay and termination costs through 2054. Content runs through 2031. Leases start in 2026–31 for 1–26 years. Treat the modeled $3–9B annual lease expense as incremental to fleet running costs. Check overlap with rental invoices.                                                                                   |
| $21.9B equity funding                          | Separate from cash capex and guarantees. Reconcile commitments to subsequent placements, including the $10B already deducted in the Q4 bridge, before adding any new calls.                                                                                                                                                                  |
| $75.7B backstops and $22.8B guarantees         | $48B executed and $27.7B future backstops include Crux. Guarantees include $16.2B of procurement and $6.6B of TPU repurchases. Avoid re-adding derivative notionals. Bear pays $12.5B twice as a stress assumption.                                                                                                                          |

The model pays for stock awards to keep the share count flat before other issuance and repurchases. Fully converted opening shares of 12.348B include preferred conversion. Only Tight and Restraint use the $69.5B repurchase authority after the liquidity and debt tests. They retire 193M and 204M shares respectively, or 79M averaged across Base. Base ends at 12.269B shares. Recheck actual dilution and available authorization. Distress suspends dividends, borrows subject to the leverage ceiling, sells liquid stakes before issuing equity and reduces exit assets for any sales.

| Years at Build spending in Bear | Exit before dividends | NAV loss at 18% | Weight at 10% budget | Weight at 12% tolerance |
| ------------------------------- | --------------------: | --------------: | -------------------: | ----------------------: |
| 0                               |               $124.00 |          10.28% |               17.51% |                  21.01% |
| 1, modeled                      |               $108.64 |          11.24% |               16.02% |                  19.22% |
| 2                               |                $97.29 |          11.94% |               15.07% |                  18.08% |
| 3                               |                $87.52 |      **12.55%** |               14.34% |                  17.21% |

At 18% the minimum exit for tolerance is **$96.40**. The snapshot weight of 18.1004% implies 11.30% loss for one year and **12.0112% for two years**, just over tolerance. Use the unrounded weight on review. The modeled Bear loses 62.43% before dividends, or 15.61% of NAV at the 25% cap. The dashboard’s two-stage alert uses reinvested 0.30% yield for comparability across tickers. Its $110.28 terminal wealth implies 11.14% loss at 18% and 15.47% at the cap. This convention differs from the cash forecast’s dividend pause. Neither test captures interim drawdowns.

##### Replacement costs and cash taxes

Hold the operating fleet fixed in useful-life tests. Replace retirements as needed, reuse powered space up to the prior peak and charge fixed operating costs on active capacity. The 65% internal server budget must at least replace retiring FY26 and later purchases at original dollars. In Build, FY26 non-hosted servers are $87.78B and FY27 servers $84.50B. The $172.28B refresh over FY32–33 raises the seven-year non-hosted budget from $769B to $808.68B. The funded budget includes $367.25B of other server additions. Legacy depreciation covers earlier assets whose exact refresh dates and workload productivity are unavailable. Check whether the remaining budget can serve Search, Gemini and video.

Apply the assumed 65% domestic eligibility and 21% federal rate only to servers [placed in service](https://www.irs.gov/instructions/i4562) the year after purchase. The eligibility assumption is independent of the CFO’s server share of spending. Against 17% operating tax, Base receives $39.36B of cumulative temporary cash benefit through FY33. Commission FY33 purchases in FY34, then unwind the outstanding differences through FY40. Subsequent cohorts receive no perpetual financing credit. Discount the runoff once in each valuation.

| Sensitivity, all other assumptions held fixed        | Fair value | Bear exit | NAV loss at 18% |
| ---------------------------------------------------- | ---------: | --------: | --------------: |
| 45% external TPU gross margin, 55% internal pod cost |    $250.95 |   $108.64 |          11.24% |
| 28% external margin only                             |    $241.66 |   $104.04 |          11.52% |
| 28% external margin and 72% internal cost            |    $234.48 |   $100.08 |          11.77% |
| 55% external margin and 45% internal cost            |    $260.73 |   $114.22 |          10.89% |
| Earlier non-hosted budgets, including $955B Build    |    $234.65 |    $92.92 |          12.22% |
| Earlier budgets with 28% / 72% economics             |    $217.25 |    $83.43 |          12.81% |
| Two years at Build spending with 28% / 72% economics |    $232.02 |    $86.79 |          12.60% |
| 8% annual hosted price decay at unchanged unit cost  |    $230.51 |   $101.12 |          11.91% |
| Four-year server lives                               |    $237.01 |    $94.35 |          12.13% |
| Seven-year server lives                              |    $258.52 |   $116.16 |          10.77% |

The [sensitivity script](../../scripts/analysis/goog_sensitivities.py) restores earlier budgets from `4da3a3742` as a stress. Dollar cost per paid hour follows the original cost curve even under faster sales price declines. Re-run with `python -m scripts.analysis.goog_sensitivities`. The other two commands are `python -m scripts.analysis.goog_cash_flows` and `python -m scripts.analysis.goog_sotp`.

##### Valuation reconciliation and falsifiers

The central SOTP and direct central DCF share cash flows and path-specific fade assumptions. Equality tests the allocation. Search contributes $126.05, YouTube $25.37, Network $2.21, platforms and devices $11.71, Cloud and systems $91.23 and shared AI and corporate costs −$35.00. Net liquidity after reserve and Waymo separation, after-tax investments and standalone Bets bring the total to **$245.62** at 9.25%, versus $278.22 at 8.5% and $220.08 at 10%. The equity marks, capital allocation shares and funding outcomes are estimates.

| All seven paths                                                                                                                    | Change per share |       Value |
| ---------------------------------------------------------------------------------------------------------------------------------- | ---------------: | ----------: |
| Direct DCF, 9.25% Bull/Base and 10.75% Bear                                                                                        |                — |     $223.06 |
| Use five-year shareholder proceeds at the same state rates, including financing, cash retention, ownership and dividend convention |           −$3.31 |     $219.75 |
| Remove Bear spread from first five years only                                                                                      |           +$1.17 |     $220.91 |
| Discount those proceeds at the 6.5% benchmark                                                                                      |          +$30.03 | **$250.95** |

Rounded changes may differ by a cent. Of benchmark value, $75.19 comes from FY32–40 core flows including tax runoff, **$113.76 from FY41 onward**, $34.20 from liquidity, $20.63 from stakes and $7.16 from Waymo net of other Bets. Changing only the perpetual discount rate to 8.25% or 10.25% gives $273.92 or $235.86. Removing public stakes gives $230.40. Base’s 17.11× implied P/E sits below the historical 18.72× lower quartile. The cash model already funds reinvestment. Avoid a second FCF haircut. The five-year dashboard horizon aligns with FY31 financing and preserves comparisons. Extending those growth rates mechanically to ten years ignores the modeled fade.

| Normalized EPS or smoothed dashboard checkpoint |   FY27 |   FY28 |   FY29 |   FY30 |   FY31 |
| ----------------------------------------------- | -----: | -----: | -----: | -----: | -----: |
| Base operating forecast                         | $13.91 | $15.94 | $18.09 | $20.02 | $21.56 |
| Base checkpoint                                 | $13.38 | $15.94 | $17.63 | $19.50 | $21.56 |
| Bull operating forecast                         | $15.22 | $18.65 | $22.40 | $25.55 | $28.59 |
| Bull checkpoint                                 | $14.47 | $18.65 | $21.50 | $24.79 | $28.59 |

- **Consensus.** The December 26 [yfinance snapshot](../../data/analysis/GOOG.json) in `market.consensus.fy1` gives $638.94B sales (53 analysts) and $15.47 EPS (25). Assuming FY27, weighted sales are $599.69B and normalized EPS $13.41. Base has $612.05B and $13.91. Holding Base non-Cloud sales fixed requires about $213B Cloud to match Street sales, near Bull’s $215B. Verify the fiscal period and treatment of equity gains, tax and preferred conversion before interpreting the EPS gap. FY28 is a different period.
- **Q4 FY26.** Nine-month Cloud of $75.505B and capex of $131.953B require $36B and $68.05B to reach the model’s annual estimates. The CFO’s $195–205B FY26 capex range implies $63.05–73.05B in Q4. Management expects a significant FY27 increase without a quantified target. The $204B lean plan needs particular scrutiny.
- **Forecast integrity.** Keep the original probabilities for scoring. Only Hosted crosses $240B FY27 capex (12% modeled versus 65% registered). All paths deliver positive FY28 cash from operations less capex ($116–172B before offsetting awards versus 30% registered probability of positive FCF). This divergence reflects assumed lower non-hosted outlays, operating leverage and accelerated deductions. No new guidance confirms that recovery. Check depreciation, inventory cash use and lease expense. A miss requires re-estimating the cash path. The hosted billing and systems thresholds have 12% and 8% modeled frequencies versus the original 15% and 10%. Insufficient disclosures leave billing tests unresolved.

#### 2026-12-26 – Two-sided alpha-audit recalibration: physical hosted opex, realistic WACC and Bear discipline (superseded)

**Decision.** At $289.20, five-year fair value rises from $214.96 to **$269.36** at the 6.5% benchmark (**$238.89** single-rate Direct Operating DCF across all five paths at 9.25% Bull/Base WACC and 10.75% Bear WACC). Expected wealth is 1.2761× including the 0.30% reinvested yield, or **+5.00% annualized** (**RICH** zone, between $269.36 fair and $303.33 at the 4% risk-free rate). The 12% hurdle buy price is **$209.41**. Full and scaled Kelly remain zero. The recalibrated Bear exit (**$114.90**, −60.27% pre-dividend loss) lifts the 10% NAV loss-budget ceiling from 12.09% to **16.59% (19.91% with tolerance)**, placing the ~18% holding within policy tolerance while keeping a modest governance trim review open. No trade or change to holdings, caps or risk policy. This entry supersedes all earlier December 26 drafts below.

**What the alpha audit fixed (two-sided).**

1. **Physical hosted-AI opex and sticky Note 4 leases:** Replaced the blended `SERVICE_MARGIN` formula (which charged $11.78B–$15.75B/GW/yr of cash opex before D&A and compressed Cloud Services EBIT margin down from Q3's 36.2% to 25.9% at $319B scale) with physical owned-silicon fixed opex ($3.60B/GW/yr covering power, DC O&M and Cloud SRE/S&M), $10.0B/GW bridging rentals, 18% variable cost on reference yield and **$3.0B→$9.0B/yr of sticky operating lease opex** for [Q3 2026 10-Q Note 4](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm)'s $130.5B uncommenced 1-to-26-year data-center/energy leases. Core non-AI Cloud (GCP, Workspace and Wiz multicloud security) scales 48%→55% pre-D&A, grounded in Q3 10-Q Note 15 (Cloud employee comp fell to 23.1% of revenue with 48.4% incremental GAAP EBIT margin).
2. **Planned GW pacing, monotonic unit economics and normalized non-AI CapEx:** Replaced hardcoded dollar `ai_capex` (which built 41%–51% dark capacity in Base and caused cheaper TPUs or longer server lives to destroy value in Base/Bear) with planned GW additions (`ai_gw_adds`). Base paid utilization now stays rational (70.8% Build, 73.3% Restraint — higher under Restraint), and cheaper TPUs, longer server lives, higher TPU margins, slower price decay and lower WACC are strictly monotonic across all five paths. Normalized `non_ai_capex` to $135B→$112B (High), $130B→$102B (Build), $122B→$90B (Restraint) and $115B→$68B (Erosion) while crediting modest Gemini 1B+ MAU consumer AI monetization ($8B Base / $20B Bull by FY31) and Wiz/Intersect Power integration (Q3 10-Q Note 8).
3. **TPU hardware margins and realistic −5%/yr AI yield deflation:** Raised external TPU gross margin from 28% (which implied $21.9k/chip own-ASIC COGS) to **45%** (37% EBIT margin after 8% direct cost; consistent 55% internal pod COGS) and modestly lifted Base deliveries (1.37→2.84 GW) to reflect Anthropic/Broadcom, Crux AI/Blackstone and enterprise ramps. Simultaneously replaced the near-flat −1.8%/yr hosted yield with **−5.0%/yr net AI compute deflation** ($4.25→$3.13/chip-hr across FY27–33) to capture vintage obsolescence and hyperscaler competition.
4. **Market-consistent WACC (9.25% / 10.75% Bear) and Fisher-consistent terminal fade:** Raised operating WACC from 8.38% to **9.25%** against Dec 24 Treasury yields (5.04% 10Y / 5.46% 20Y) and added a **+150 bps Bear distress spread (10.75%)** in structural Erosion. Aligned nominal Base perpetual growth to 3.0% at 12% ROI (Bull 3.5% at 14%) for Fisher consistency with 5.25% nominal Treasuries.
5. **Actual operating tax rate (17%) and self-reversing OBBBA bonus-depreciation float:** Anchored operating tax to 17.0% ([FY2025 10-K Note 14](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm): 13.9%–16.8% GAAP ETR; ~16.9% ex-equity in 9M 2026) and modeled the July 4, 2025 US tax law (OBBBA) 100% bonus depreciation on ~65% US servers (`+17.1B` FY27 Central float reversing to `−$0.8B/−$1.4B` in FY32–33 and `−$2.8B` in FY31 Erosion).
6. **Symmetric non-operating assets, omitted 10-Q balance-sheet items and realistic Erosion discipline:** Added Q3 10-Q Note 8 GFiber proceeds (+$3.5B cash/note) and deducted Note 7 accrued legal fines (−$13.807B) from opening net cash (−$8.34B). Updated public Anthropic ($204.30B at 12% orderly-exit discount), SpaceX ($62.59B at 8% discount) and Note 3 other marketable equities ($10.80B) with symmetric state correlation (Anthropic +12%/yr in Bull, 50% in Bear; SpaceX/other uncorrelated at 85% in Bear). Re-anchored Waymo ($64.50B FY26 PV; 1.15× Bull / 0.85× Bear) and stripped non-cash Waymo valuation comp from consolidated Bets cash loss ($5.5B/yr vs. $8B+ growing). In Erosion, matched committed spending to Q3 10-Q's 12-month $213.4B commitments (1-year delay), raised contingent backstop calls to **$25B** ($12.5B each in FY28–29), tied non-product WC to positive revenue growth (5%), froze corporate overhead at 0% (vs. +5% Base / +8% Bull), and enforced real corporate financing priority (dividend pause → 1× EBITDA bridge debt → up to 50% liquid stake sales → self-consistent equity issuance; Restraint buybacks priced at discounted intrinsic value).
7. **Portfolio macro coherence (`20/55/25`):** Aligned GOOG's `ai_capex_*` weights to `data/analysis/risk_policy.json` (20% boom: 12% Hosted / 8% Systems; 55% normal: 33% Build / 22% Restraint; 25% bust: Erosion), eliminating `MACRO_STATE_PROB_DRIFT` while capturing GOOG's TPU-systems and Waymo/Gemini optionality inside state payoffs.

**Spending-delay sensitivity in Erosion.** The 1-year delay matches Q3 10-Q's 12-month $213.4B purchase commitments. Zero- and two-year delays are sensitivities with no extra weight.

| Years at Build spending | FY27 / FY28 CapEx | Bear exit | Loss before dividends | Weight at 10% NAV loss | With tolerance |
| ----------------------- | ----------------: | --------: | --------------------: | ---------------------: | -------------: |
| 0                       |     $163B / $114B |   $129.61 |                55.18% |                 18.12% |         21.75% |
| 1 (base Erosion)        |     $235B / $114B |   $114.90 |                60.27% |                 16.59% |         19.91% |
| 2                       |     $235B / $177B |   $103.64 |                64.16% |                 15.59% |         18.70% |

**Five paths.** Run `python -m scripts.analysis.goog_cash_flows` for the [cash-flow model](../../scripts/analysis/goog_cash_flows.py). FY31 figures in USD billions except ratios and per-share values. FCF includes the OBBBA deferred-tax float and noncash award addback. Issuance, stake sales and peak leverage cover FY27–31. Return measures FY26–33 incremental core NOPAT over cumulative net core investment.

| Path      | Weight | Cloud services | TPU sales |  Paid | CapEx |    D&A |  ΔWC |    DT |    FCF | Issued | Peak net debt / EBITDA |   EPS |  Return |   Exit | Direct DCF |
| --------- | -----: | -------------: | --------: | ----: | ----: | -----: | ---: | ----: | -----: | -----: | ---------------------: | ----: | ------: | -----: | ---------: |
| Hosted    |    12% |          534.1 |      76.8 | 85.0% | 177.5 | 136.56 | 7.22 |  1.79 | 430.07 |   0.00 |                  0.18× | 34.38 |  50.99% | 654.18 |     426.93 |
| Systems   |     8% |          506.6 |     124.8 | 85.0% | 177.5 | 136.56 | 7.74 |  1.79 | 421.17 |   0.00 |                  0.17× | 33.70 |  48.77% | 640.60 |     418.16 |
| Build     |    33% |          331.2 |      72.0 | 70.8% | 132.5 | 118.34 | 3.72 |  0.44 | 298.39 |   0.00 |                  0.09× | 21.77 |  32.09% | 373.78 |     248.44 |
| Restraint |    22% |          294.6 |      62.4 | 73.3% | 111.8 | 105.35 | 3.22 |  0.21 | 292.44 |   0.00 |                  0.00× | 21.32 |  40.24% | 371.56 |     247.58 |
| Erosion   |    25% |          162.6 |      27.6 | 34.2% |  74.8 | 100.36 | 0.06 | -2.82 | 145.03 |   0.00 |                  0.24× |  6.91 | -35.43% | 114.90 |      71.01 |

**Central operating forecast.** Weight annual Build and Restraint figures 60/40. FCFF deducts replacement compensation, includes the reversible OBBBA deferred-tax float (`DT`) and excludes financing. USD billions.

| FY   | Cloud services | TPU sales | Total Cloud |   CapEx |     D&A |   ΔWC |     DT | Group FCFF | Core FCFF |
| ---- | -------------: | --------: | ----------: | ------: | ------: | ----: | -----: | ---------: | --------: |
| 2027 |        147.437 |    38.360 |     185.797 | 222.564 |  47.083 | 5.852 | 17.072 |      9.568 |    16.148 |
| 2028 |        208.586 |    47.250 |     255.836 | 162.524 |  69.659 | 6.395 |  9.234 |    108.938 |   114.965 |
| 2029 |        260.299 |    55.380 |     315.679 | 140.325 |  88.584 | 5.776 |  4.718 |    169.761 |   175.574 |
| 2030 |        293.542 |    62.750 |     356.292 | 129.314 | 102.117 | 4.602 |  1.660 |    211.022 |   216.723 |
| 2031 |        316.552 |    68.160 |     384.712 | 124.227 | 113.146 | 3.523 |  0.347 |    241.185 |   246.824 |
| 2032 |        331.526 |    69.460 |     400.986 | 125.714 | 123.633 | 2.520 | -0.793 |    259.530 |   265.173 |
| 2033 |        338.884 |    70.400 |     409.284 | 124.264 | 125.769 | 1.995 | -1.394 |    273.561 |   279.187 |

**Sum of the parts.** Run `python -m scripts.analysis.goog_sotp` for the [business values and reconciliation](../../scripts/analysis/goog_sotp.py). Apply each path’s return cap and discount its cash flows before weighting Build and Restraint 60/40. At the 9.25% operating WACC, USD billions except per-share amounts. Keep the SOTP as a cross-check without extra weight.

| Business                | PV FY27–33 | PV FY34 onward |   Total | Per share |
| ----------------------- | ---------: | -------------: | ------: | --------: |
| Search                  |     591.36 |        1053.63 | 1644.99 |    133.21 |
| YouTube                 |      88.01 |         154.50 |  242.51 |     19.64 |
| Network                 |       7.82 |          12.02 |   19.85 |      1.61 |
| Platforms and devices   |      37.66 |          73.81 |  111.47 |      9.03 |
| Cloud services          |     232.32 |         714.14 |  946.47 |     76.65 |
| TPU systems             |      81.31 |         146.45 |  227.76 |     18.44 |
| Shared AI and corporate |    -175.77 |        -250.66 | -426.43 |    -34.53 |
| Core after shared costs |     862.71 |        1903.90 | 2766.61 |    224.05 |

After reserves, GFiber proceeds (+$3.5B), accrued legal fines (−$13.81B) and Waymo separation (−$8.0B), deduct $36.34B of net liquidity deficit. Add $204.30B of Anthropic, $62.59B of SpaceX, $10.80B of other marketable equities and $64.50B of Waymo. Deduct $8.91B of remaining Bets costs. This gives $3,063.55B of common equity on 12.348458B converted shares (**$248.09/sh at 9.25% WACC**, matching Central Direct Operating DCF identically; **$280.81 at 8.5%** and **$222.43 at 10.0%**).

**What changes between methods?** At 9.25% WACC both central methods equal $248.09 per share. Across all five paths (with 10.75% Bear WACC), Direct Operating DCF is $238.89. Isolating the discount-rate wedge on $369.05 of expected five-year proceeds:

| Valuation step                                                                 |   Per share |
| ------------------------------------------------------------------------------ | ----------: |
| Central SOTP and central direct DCF at 9.25%                                   |     $248.09 |
| Direct DCF across five paths (9.25% Bull/Base, 10.75% Bear)                    |     $238.89 |
| Five-year proceeds discounted at 9.25% (cash-flow and ownership effect −$1.76) |     $237.13 |
| Same proceeds discounted at 6.5% (rate effect +$32.24)                         | **$269.36** |

**Sensitivities and checkpoints.** Moving WACC to 8.25% or 10.25% gives canonical fair values of **$309.18** or **$240.78** (terminal rate alone: $294.18 / $253.03). Faster −8%/yr AI yield deflation cuts fair value to **$249.90**; 4-year server economic lives cut it to **$261.02**; 28% TPU hardware GM cuts it to **$260.25**; stripping all public stakes gives **$248.81**; cheaper internal TPU silicon (`cost_ratio = 0.45`) raises it to **$273.82**. Base exit P/E of 17.27× remains below the 18.72× historical lower quartile while clearing `Bear (16.62×) <= Base (17.27×) <= Bull (19.02×)`. Both Bull paths clear the FY27 scale check ($200B Cloud / $275B CapEx), Hosted alone clears paid utilization/yield (12%) and Systems alone clears $75B TPU transfers (8%). Preserve all original registered prediction probabilities unchanged for calibration scoring.

#### 2026-12-26 – Spending commitments, funded growth and reconciled valuation (superseded)

**Decision.** At $289.20, five-year fair value falls from $226.16 to **$214.96** at the 6.5% benchmark. Expected wealth is 1.0184× including the 0.30% reinvested yield, or **+0.36% annualized**. The 12% hurdle price is **$167.11**. Full and scaled Kelly remain zero. The position remains overvalued and above the loss budget. Keep the hold pending human review. No trade. This entry supersedes the earlier December 26 calculations below.

**How much spending can be deferred?** The [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) anticipates higher FY27 investment. The [10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) reports $213.4B of purchase commitments due within twelve months. These include equipment, inventory and services, with flexibility on some agreements. Count them through plant purchases, product working capital and expenses. The two-year delay tests the risk of slower cancellations. The filing does not quantify how quickly Alphabet can cut spending. Within the existing 25% Erosion path, use Build spending for FY27–28, then Erosion’s original FY29–33 amounts. Hold all other path weights and operating assumptions fixed. The shorter delays below are sensitivities with no extra weight.

| Years at Build spending | FY27 / FY28 CapEx | Bear exit | Loss before dividends | Weight at 10% NAV loss | With tolerance |
| ----------------------- | ----------------: | --------: | --------------------: | ---------------------: | -------------: |
| 0                       |     $190B / $145B |    $76.68 |                73.48% |                 13.61% |         16.33% |
| 1                       |     $230B / $145B |    $65.36 |                77.40% |                 12.92% |         15.50% |
| 2                       |     $230B / $205B |    $49.90 |                82.75% |                 12.09% |         14.50% |

**Five paths.** Run `python -m scripts.analysis.goog_cash_flows` for the [cash-flow model](../../scripts/analysis/goog_cash_flows.py). FY31 figures in USD billions except ratios and per-share values. FCF includes the noncash award addback. Owner cash deducts replacement awards, common dividends and any guarantee payments. Issuance and peak leverage cover FY27–31. Return measures the FY26–33 increase in core after-tax operating profit (NOPAT) divided by cumulative net core investment.

| Path      | Weight | Cloud services | TPU sales |  Paid | CapEx |    D&A |   ΔWC |    FCF | Issued | Peak net debt / EBITDA |   EPS |  Return |   Exit | Direct DCF |
| --------- | -----: | -------------: | --------: | ----: | ----: | -----: | ----: | -----: | -----: | ---------------------: | ----: | ------: | -----: | ---------: |
| Hosted    |    15% |          521.9 |      60.0 | 85.0% |   238 | 151.30 | 13.01 | 288.28 |   0.00 |                  0.37× | 27.21 |  29.34% | 583.48 |     395.78 |
| Systems   |    10% |          495.3 |     120.0 | 85.0% |   238 | 151.30 | 13.61 | 275.32 |   0.00 |                  0.39× | 26.21 |  27.04% | 557.90 |     378.48 |
| Build     |    30% |          292.3 |      60.0 | 58.9% |   175 | 130.22 |  7.70 | 177.60 |   0.00 |                  0.25× | 14.83 |  11.32% | 268.79 |     185.29 |
| Restraint |    20% |          235.3 |      52.5 | 49.1% |   138 | 114.52 |  7.96 | 182.39 |   0.00 |                  0.16× | 14.15 |  12.46% | 268.52 |     185.73 |
| Erosion   |    25% |          160.9 |      28.8 | 30.6% |   100 | 117.03 |  5.16 |  83.38 |   6.67 |                  1.00× |  2.76 | -29.85% |  49.90 |      35.70 |

##### Operating and financing assumptions

- Freeze the original demand estimates in chip-hours. Cap billed hours at 85% even under positive shocks. Fixed hosted costs depend on installed hours at the common reference yield and target contribution margin. Variable cost equals 20% of the reference yield per paid hour. A change in realized price now flows through to EBIT at fixed volume. Transferred systems remain separate, with a 28% gross margin less 8% direct costs and their own working capital.
- The same purchases determine commissioning and depreciation. Refreshes reuse surviving shells and add only six-year server basis. New capacity adds a $14B/GW shell depreciated over 20 years. Retain 65/35 for FY26 and non-hosted purchases. Commissioning starts the following year with half charges at both ends.
- Maintain at least $35B of gross cash and retest the 1× net debt / EBITDA limit every year. Pay down temporary debt before discretionary repurchases. In Erosion, FY29 requires $6.67B at $40.36 per new share, about 165M shares. Price any new equity at 95% of the path’s WACC-discounted exit, solving again for dilution in each sensitivity. Flag infeasible funding or nonconvergence for restructuring review. No assumed placement floor.
- Remove all Other Bets depreciation, investment and non-product working capital at the same 1% share when valuing core operations. Consolidated funding absorbs Bets through FY31. At exit, value standalone Waymo and deduct the remaining $2B FY32 cost at present value. The direct valuation separates Waymo at FY26, deducts its $8B cash and parent funding, and charges remaining Bets through FY32. Erosion halves public stakes and Waymo proceeds while retaining those costs.
- FY33 investment funds FY34 incremental profit. Hosted invests $55.48B net in core assets, supporting $13.87B of additional FY34 NOPAT at 25%. From FY34 each year funds the next year’s growth. Retain target growth divided by target incremental return, with realized returns capped by earned core returns. The Bull growth and return targets fade from 8% and 25% in FY34 to 3% and 14% in FY41. Base fades from 5.5% and 14% to 2.5% and 11%. Stop new growth investment when returns fail to clear the discount rate. Erosion maintains flat profit with replacement investment.

**Central operating forecast.** Weight annual Build and Restraint figures 60/40. Free cash flow to the firm (FCFF) deducts replacement compensation and excludes financing. USD billions.

| FY   | Cloud services | TPU sales | Total Cloud |   CapEx |     D&A |    ΔWC | Group FCFF | Core FCFF |
| ---- | -------------: | --------: | ----------: | ------: | ------: | -----: | ---------: | --------: |
| 2027 |        145.957 |    31.360 |     177.317 | 222.000 |  47.083 | 10.172 |    -38.181 |   -29.309 |
| 2028 |        186.910 |    37.800 |     224.710 | 189.000 |  70.025 |  9.916 |     23.901 |    32.659 |
| 2029 |        219.418 |    43.680 |     263.098 | 172.000 |  91.168 |  8.975 |     69.972 |    78.785 |
| 2030 |        245.414 |    51.000 |     296.414 | 162.000 | 108.662 |  8.435 |    105.894 |   114.854 |
| 2031 |        269.502 |    57.000 |     326.502 | 160.200 | 123.943 |  7.805 |    133.502 |   142.713 |
| 2032 |        294.748 |    57.730 |     352.478 | 163.000 | 138.955 |  7.121 |    152.773 |   162.293 |
| 2033 |        318.600 |    58.080 |     376.680 | 165.000 | 145.962 |  7.043 |    171.513 |   181.363 |

**Sum of the parts.** Run `python -m scripts.analysis.goog_sotp` for the [business values and reconciliation](../../scripts/analysis/goog_sotp.py). Apply each path’s return cap and discount its cash flows before weighting the two valuations. At 9%, the following values use USD billions except per-share amounts. Keep the SOTP as a cross-check without extra weight.

| Business                | PV FY27–33 | PV FY34 onward |   Total | Per share |
| ----------------------- | ---------: | -------------: | ------: | --------: |
| Search                  |     515.54 |         968.24 | 1483.78 |    120.16 |
| YouTube                 |      74.87 |         135.71 |  210.58 |     17.05 |
| Network                 |       5.65 |          10.31 |   15.96 |      1.29 |
| Platforms and devices   |      27.18 |          59.27 |   86.45 |      7.00 |
| Cloud services          |     -20.97 |         467.44 |  446.47 |     36.16 |
| TPU systems             |      32.51 |          62.68 |   95.19 |      7.71 |
| Shared AI and corporate |    -203.25 |        -305.67 | -508.91 |    -41.21 |
| Core after shared costs |     431.54 |        1397.98 | 1829.52 |    148.16 |

After reserves and Waymo separation, deduct $26.03B of net debt. Add $164.66B of Anthropic, $57.83B of SpaceX and $43.35B of Waymo. Deduct $8.97B of remaining Bets costs. This gives $2,060.35B of common equity on 12.348458B converted shares. Central SOTP is **$199.00 at 8%, $166.85 at 9% and $143.49 at 10%**. Hold Waymo at 12%.

**What changes between methods?** At 8.38% WACC both central methods give $185.46 per share. The direct DCF discounts operating cash flows as they arise. The five-year calculation carries liquidity to exit, uses closing shares, reflects funding and the different timing of non-operating assets, and reinvests dividends at the dashboard yield. Isolate the rate change by holding expected proceeds fixed at $294.51.

| Valuation step                                                                 |   Per share |
| ------------------------------------------------------------------------------ | ----------: |
| Central SOTP and central direct DCF at 8.38%                                   |     $185.46 |
| Direct DCF across five paths at 8.38%                                          |     $198.87 |
| Five-year proceeds discounted at 8.38% (cash-flow and ownership effect −$1.92) |     $196.95 |
| Same proceeds discounted at 6.5% (rate effect +$18.01)                         | **$214.96** |

**Sensitivities and checkpoints.** Moving only the perpetual discount rate to 7.38% or 9.38% gives $240.58 or $197.06. Full recovery of public stakes and Waymo in Erosion gives $217.27. Removing public stakes gives $199.48. Base exit P/E of 18.45× falls below the historical 18.72× lower quartile. The cash-flow valuation sets that multiple. Check FY27 billed hours and pricing separately from TPU transfer revenue. All five paths clear $50B FY29 reported-style FCF and the four non-erosion paths clear $160B FY31 FCF. Preserve the original registered probabilities for scoring.

#### 2026-12-26 – Refreshed sum of the parts and reconciliation (superseded)

**The central sum of the parts (SOTP) is $173.47 per diluted share at a 9% hurdle ($193.09 at the 8.38% WACC).** The single-rate Direct Operating DCF at 8.38% gives **$191.48** centrally and **$208.93** across all five paths. The canonical five-year engine discounts exits at the 6.5% benchmark to give **$206.32** centrally and **$226.16** across all five paths (`+$17.23/sh` from the 8.38%-vs.-6.5% two-rate discounting wedge). Keep the SOTP as a cross-check with no additional scenario weight. The loss-budget hold remains.

The refreshed SOTP corrects three distortions in the prior versions: (1) it allocates AI data-center capex realistically rather than burdening YouTube (reduced from 9% to 4%) and Platforms & Devices (5% to 2%), shifting 8 points to Cloud services (53%); (2) it applies the same smooth post-FY33 linear fade multiplier across core businesses (guaranteeing exact linearity to consolidated Core DCF); and (3) it carries the audit-corrected Build/Restraint CapEx, Note 7 legacy D&A, Q4 OCF addbacks and $50B Anthropic tax basis.

**Central forecast.** Run `venv/bin/python -m scripts.analysis.goog_sotp` for the [annual parts and reconciliation](../../scripts/analysis/goog_sotp.py). Calculate capacity, utilization, product costs and investment separately in the [annual model](../../scripts/analysis/goog_cash_flows.py). Then weight Build at 30/50 and Restraint at 20/50 in every year. USD billions. The last two columns show free cash flow to the firm (FCFF) with and without consolidated Other Bets. Both expense recurring awards and exclude financing flows.

| FY   | Cloud services | TPU sales | Total Cloud |   Capex |     D&A |    ΔWC | Group FCFF | Core FCFF |
| ---- | -------------: | --------: | ----------: | ------: | ------: | -----: | ---------: | --------: |
| 2027 |        145.957 |    31.360 |     177.317 | 222.000 |  47.083 | 10.172 |    -36.718 |   -27.846 |
| 2028 |        186.910 |    37.800 |     224.710 | 189.000 |  70.134 |  9.916 |     26.175 |    34.933 |
| 2029 |        219.418 |    43.680 |     263.098 | 172.000 |  91.493 |  8.975 |     72.755 |    81.567 |
| 2030 |        245.414 |    51.000 |     296.414 | 162.000 | 109.206 |  8.435 |    109.020 |   117.979 |
| 2031 |        269.502 |    57.000 |     326.502 | 160.200 | 124.720 |  7.805 |    136.869 |   146.078 |
| 2032 |        294.748 |    57.730 |     352.478 | 163.000 | 139.492 |  7.121 |    156.358 |   165.877 |
| 2033 |        318.600 |    58.080 |     376.680 | 165.000 | 145.493 |  7.043 |    175.052 |   184.903 |

**Operating values.** Discount year-end FCFF at 9% to FY26 close. Build earns 11.80% on FY26–33 incremental Core capital and Restraint earns 12.92% (weighted 12.25%), both clearing the 8.38% WACC. From FY34 onward apply the smooth linear fade from 5.5% growth at 14% incremental return (capped at earned 12.25%) to 2.5% perpetual growth at 11% return in FY41.

| Business                | PV FY27–33 | PV FY34 onward | Value ($B) | $/share |
| ----------------------- | ---------: | -------------: | ---------: | ------: |
| Search                  |     515.62 |         996.35 |    1511.97 |  122.44 |
| YouTube                 |      74.88 |         139.64 |     214.52 |   17.37 |
| Network                 |       5.65 |          10.63 |      16.27 |    1.32 |
| Platforms and devices   |      27.19 |          60.99 |      88.18 |    7.14 |
| Cloud services          |      -7.21 |         507.87 |     500.67 |   40.54 |
| TPU systems             |      32.51 |          64.50 |      97.01 |    7.86 |
| Shared AI and corporate |    -203.23 |        -314.18 |    -517.40 |  -41.90 |
| Core after shared costs |     445.41 |        1465.81 |    1911.22 |  154.77 |

These business splits preserve consolidated totals in every year. Keep the YouTube subscription share (23.5/57.585 of consumer sales) and relative Services pre-D&A margins (54/26/12/23%) rescaled to 46% Services contribution. Allocate the first $32B of depreciation using FY26 shares and the balance using updated CapEx shares (Search 31%, YouTube 4%, Network 1%, Platforms & Devices 2%, Cloud services 53%, Shared AI & corporate 8%, Other Bets 1%). Sold TPU systems earn 20% after direct costs, carry their own inventory/receivables/payables and receive zero fleet CapEx or depreciation.

**From operations to common equity.** Hold 12.348458B converted shares fixed. Opening net cash of +$1.967B reflects Q3 10-Q cash flows ($11.283B of 9M non-equity deferred-tax and Other non-cash addbacks restored to the Q4 OCF bridge, reducing Q4 burn from $29.531B to $18.248B) and already deducts the $10B November Anthropic placement and $3.309B preferred reserve. Deduct the $20B operating reserve and $8B Waymo cash once (net liquidity −$26.03B). Value Anthropic at $164.66B after a 30% block discount and 21% tax on gains above a conservative $50B cost basis (Q3 10-Q Note 3 discloses $48.595B measurement-alternative cost plus the $10B November placement), and SpaceX at $57.83B after a 15% discount and 21% zero-basis tax. Replace consolidated Other Bets (−$103.98B PV) with standalone Waymo ($43.35B) less remaining Bets (−$8.97B).

| Component                                         |  Value ($B) |    $/share |
| ------------------------------------------------- | ----------: | ---------: |
| Core after shared costs                           |     1911.22 |     154.77 |
| Net liquidity after reserves and Waymo separation |      -26.03 |      -2.11 |
| Anthropic                                         |      164.66 |      13.33 |
| SpaceX                                            |       57.83 |       4.68 |
| Waymo                                             |       43.35 |       3.51 |
| Remaining Other Bets                              |       -8.97 |      -0.73 |
| **Common equity**                                 | **2142.05** | **173.47** |

**Reconciliation: SOTP, Direct WACC DCF and Canonical Five-Year Value.** Isolates the discount-rate wedge between the 8.38% operating WACC and the dashboard's 6.5% benchmark (20Y Treasury stood at 5.46% on December 24).

| Valuation convention                                        | Value per share |
| ----------------------------------------------------------- | --------------: |
| Central SOTP at 9.0% hurdle                                 |         $173.47 |
| Central SOTP at 8.38% WACC                                  |         $193.09 |
| Central Direct Operating DCF at 8.38% WACC (no 6.5% wedge)  |         $191.48 |
| All-five-paths Direct Operating DCF at 8.38% WACC           |     **$208.93** |
| Central five-year exit discounted at 6.5% ex-dividend       |         $203.26 |
| Central canonical (five-year exit + 0.30% reinvested yield) |         $206.32 |
| All-five-paths canonical fair value at 6.5% benchmark       |     **$226.16** |

At 8% and 10% hurdles, the central SOTP is **$207.37** and **$148.87**, holding Waymo at 12%.

#### 2026-12-26 – Audit-corrected cash flows and equity value (superseded)

**Decision.** At the same $289.20 snapshot, the audit-corrected five-year model gives **$226.16 canonical fair value** (and **$208.93** single-rate Direct Operating DCF at 8.38% WACC), **+1.39% mean-wealth CAGR** (`1.0714×` expected multiple) and **zero full and scaled Kelly**. The 12% hurdle buy price is **$175.82**. The Bear exit (`$86.79`) implies a **69.99% pre-dividend loss**, capping weight at **14.29%** under the 10% NAV loss budget (`17.15%` with tolerance). Keep the trim stance and loss-budget hold; no trade.

**What the audit fixed.** Compared with the earlier December 26 drafts (`$167.25` initial draft, `$142.97` first correction), this revision fixes eight modeling defects directly in [scripts/analysis/goog_cash_flows.py](../../scripts/analysis/goog_cash_flows.py) and [scripts/analysis/goog_sotp.py](../../scripts/analysis/goog_sotp.py):

1. **Eliminated non-AI CapEx leakage:** Split `capex` into explicit hosted AI CapEx and non-AI CapEx (`$150B–$165B/yr` High, `$130B–$154B/yr` Build, `$110B–$148B/yr` Restraint, `$85B–$142B/yr` Erosion) instead of letting 64%–76% of exogenous CapEx surge to `$230B/yr` with no matching revenue build.
2. **Aligned hosted GW cost with own TPU COGS and 20-year building reuse:** Replaced flat `$48B/GW` (which implied `$31.2B/GW` internal server cost forever versus `$20.16B→$15.84B/GW` external TPU pod COGS) with `0.72 × 1.15 × ($28B→$22B)` server/host/storage cost plus a `$14B/GW` 20-year building/power shell (`$37.18B→$32.22B/GW` greenfield). Retired 6-year fleets in FY32–33 reuse surviving 20-year shells at server-only replacement cost (`$19.0B→$18.2B/GW`).
3. **Capped legacy D&A to Q3 10-Q Note 7 book value:** Replaced `LEGACY_DA = (41..10)` (`$231B` total FY26–33 D&A out of `$246.60B` YE25 Net PP&E, leaving `$15.6B` for `$157.33B` gross land, offices and buildings) with `(34.5, 31.0, 26.5, 21.5, 16.0, 10.5, 7.0)` (`$179B` total, leaving `$67.6B` NBV in 2033).
4. **Restored `$11.283B` of 9M actual non-cash OCF addbacks:** Q3 10-Q 9M OCF (`$127.149B`) included `+$6.458B` non-equity deferred taxes and `+$4.825B` Other addbacks omitted from the simplified FY26 OCF bridge, cutting Q4 burn from `$29.531B` to `$18.248B` and lifting opening net cash from `−$9.316B` to `+$1.967B`. (Note 7 also shows unpaid accrued PP&E rose `+$12.52B` YTD; FY27 non-AI CapEx absorbs that cash timing.)
5. **Replaced debt freeze and phantom equity subsidies with `1.0×` EBITDA bridge debt and self-consistent pricing:** Borrowing temporary bridge debt at 5.0% up to `1.0×` net debt/EBITDA (repaid first from surplus cash) avoids issuing `$150B` of permanent equity at `0.37×` EBITDA in High while eliminating the `+$42B` Bear (`$200` issue vs. `$35` intrinsic) and `+$25B` Base (`$275` issue) phantom subsidies. Whenever a stress exceeds bridge debt capacity, a fixed-point solver issues equity at `0.95 × PV_WACC(exit, t)`.
6. **Aligned non-operating stakes and Waymo across SOTP and exits:** Credited `$50B` Anthropic cost basis (Q3 10-Q Note 3 `$48.595B` plus `$10B` Nov placement → `$164.66B` Anthropic + `$57.83B` SpaceX = `$222.48B` today), compounded public stakes at `6.5%` to FY31 in Bull/Base (`50%` impaired in Bear) to stop destroying `$4.64/sh` via a `0%` nominal freeze, stripped perpetual Other Bets losses out of post-FY31 operating perpetuity, and added standalone FY31 Waymo (`$85.56B` less `$2B` discounted remaining Bets; `50%` in Bear).
7. **Grounded utilization, SBC scaling and Bear backstops:** Capped peak paid utilization at `85%` (down from `88%`), scaled replacement awards at `~9.5%` CAGR in High (`$36B→$60B`, aligned with Note 15 employee-comp scaling instead of `$85B`), smoothed the FY34–40 fade linearly to remove step cliffs, and added `$15B` of correlated credit/repurchase guarantee calls (`$7.5B` each in FY28–29) in Erosion per Note 10 and Anthropic Exhibit 10.11.
8. **Exposed the two-rate discounting wedge:** Reported the single-rate `8.38%` Direct Operating DCF (`$208.93`) alongside the `6.5%` canonical value (`$226.16`).

**Five paths.** Figures are FY31 USD billions except percentages and per-share values. Issuance is cumulative FY27–31; `Max ND/EB` is peak FY27–31 net debt to EBITDA. Return measures the FY26–33 increase in Core after-tax operating profit divided by FY27–33 net investment. Run `venv/bin/python -m scripts.analysis.goog_cash_flows` to reproduce every parameter.

| Path      | Weight | Cloud services | Systems | Paid hours | Capex |    D&A |   ΔWC |    FCF | Issuance | Max ND/EB |   EPS |  Return |   Exit | Direct DCF (8.38%) |
| --------- | -----: | -------------: | ------: | ---------: | ----: | -----: | ----: | -----: | -------: | --------: | ----: | ------: | -----: | -----------------: |
| Hosted    |    15% |          521.9 |    60.0 |      85.0% |   238 | 152.78 | 13.01 | 278.67 |     0.00 |     0.38× | 26.31 |  27.71% | 580.61 |             392.94 |
| Systems   |    10% |          495.3 |   120.0 |      85.0% |   238 | 152.78 | 13.61 | 275.63 |     0.00 |     0.39× | 26.11 |  26.73% | 572.24 |             387.29 |
| Build     |    30% |          292.3 |    60.0 |      58.9% |   175 | 131.14 |  7.70 | 181.67 |     0.00 |     0.24× | 15.08 |  11.80% | 279.18 |             191.71 |
| Restraint |    20% |          235.3 |    52.5 |      49.1% |   138 | 115.09 |  7.96 | 185.30 |     0.00 |     0.16× | 14.35 |  12.92% | 277.43 |             191.13 |
| Erosion   |    25% |          160.9 |    28.8 |      39.5% |   100 | 105.09 |  5.16 | 102.26 |     0.00 |     0.30× |  5.29 | −24.63% |  86.79 |              62.09 |

**Sensitivities.** Varying only the perpetual terminal discount rate to `7.38%`, `8.38%` and `9.38%` gives canonical five-year fair values of **$252.94, $226.16 and $207.43**. Crediting 100% Bear recovery on stakes and Waymo gives **$228.46**; stripping public equity stakes entirely gives **$210.69**.

**Checkpoints.** FY27 operational tests remain unchanged: Hosted clears `>= 85%` paid hours and `>= $4.50/hr` realized yield (`15%`); Systems clears `>= $75B` transferred TPU revenue (`10%`) and the `>= $200B` Cloud / `>= $275B` CapEx scale check (`10%`). Registered predictions `goog-fcf-fy29` (`0.55`) and `goog-util-cash-31` (`0.45`) keep their original probabilities unmodified for calibration scoring, with notes recording that corrected CapEx lifts FY29/FY31 FCF across the four non-erosion paths.

Base EPS grows 4.75% annually through FY28 and 6.28% in FY29–31 (`$14.79` FY31 EPS, `18.83×` exit P/E — above historical P25 `18.72×`). Bull reaches `$26.23` EPS at `22.01×` exit P/E. Despite the upward fair-value revision from `$142.97` to `$226.16` (and `$208.93` Direct WACC DCF), `$289.20` remains `OVERVALUED` relative to both the 6.5% benchmark and 12% hurdle with zero scaled Kelly and an active loss-budget breach.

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
    - Alphabet’s [December 29 Form 8-K, Item 1.05](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000091/goog-20261224.htm) reports that an intruder copied code from two widely available Gemini models in a standalone test environment. Alphabet reported normal operations and no signs of access to customer, user or training data. The investigation remains open. Revisit Cloud renewals, competitive effects and remediation costs if later disclosures establish a wider impact.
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
