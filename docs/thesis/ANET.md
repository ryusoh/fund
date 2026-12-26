# ANET – Investment Thesis

- **Ticker / Name**: ANET – Arista Networks
- **Date**: 2025-11-14
- **Time Horizon**: 7 years
- **Benchmark (annual)**: 6.5%
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [AI Data Center Networking](industry/ai-networking.md)

- **Model Settings**
    - Engine: fermat-pascal-v1
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/ANET.json` (`position` block, synced from holdings by `sync_configs`) and the analysis lab. Do not hand-copy numbers here.
    - Constraints: min 0%, max 25%
    - Max Kelly weight (model): see §5 — scaled Kelly is a model output, not a fixed number.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Cloud / Data Center Switching (Classic Cloud)**
      High-performance Ethernet switches and routing platforms for hyperscale and large enterprise data centers (100G/200G/400G/800G).
    - **AI Networking (Back-End Fabrics)**
      Ultra-high-bandwidth Ethernet fabrics for GPU/accelerator clusters used in AI training and inference.
    - **Campus & Enterprise Networking**
      Campus/LAN switching, Wi-Fi, and CloudVision management for enterprises (“client-to-cloud” solutions).

- Geography / customer concentration:
    - Revenue predominantly from North America and other developed markets.
    - Strong concentration in a few hyperscalers (e.g. Microsoft, Meta), each often >10% of revenue.
    - Thousands of enterprise/campus customers, still smaller share vs cloud titans.

- Business model in one sentence:
    - Sells high-performance network hardware tightly integrated with EOS software and support, monetizing initial deployments plus ongoing support/maintenance.

### 1.2 Why this is in my universe

- Thesis type:
    - Quality compounder with cyclical exposure to capex cycles, plus secular AI/cloud growth and campus/routing optionality.

- My edge / variant perception vs market:
    - View Arista as:
        - Software-levered AI infrastructure, not just a generic box vendor.
        - Key beneficiary of Ethernet winning AI fabrics over time.
        - A business where classic cloud + campus provide a cash-flow base, while AI networking is a high-convexity call option.
    - Market may:
        - Overfocus on near-term AI hype or single customers, underweight long-term EOS/platform stickiness.
        - Underestimate non-NVDA accelerator ecosystems (AMD, TPUs, custom ASICs) where Arista can be default fabric.
        - Underprice execution and cyclicality risk in position sizing.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document**:

- `data/analysis/ANET.json` and the analysis lab carry the current numbers:
    - `market` block (price, EPS, P/E, forward P/E, EV/EBITDA, market cap, 52-week range) — auto-refreshed by `sync_configs` from the realtime data pipeline.
    - `risk.volatility` — auto-refreshed from historical prices.
    - `derived` block (expectedCagr, expectedMultiple) — auto-recomputed by `sync_configs` from scenarios + market data using the lab.js engine formula.
- Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries, where they are historical records of what was known at the time.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **EOS (Extensible Operating System)**
      Single, modular network OS across all platforms; reliable, programmable, loved by operators.
    - **Cloud Titan relationships**
      Deep co-design with hyperscalers on architectures, features, and roadmaps; design-in status on new fabrics.
    - **High-end segment focus & first-mover on speeds**
      Early on 100G/400G/800G+; large share of fast ports in DC → default choice for demanding workloads.
    - **Merchant-silicon leverage**
      Broadcom alignment: fast time-to-market and scale while focusing differentiation on EOS and system design.
    - **Operational excellence**
      Lean org, high revenue and profit per employee, strong execution record.

- Moat durability:
    - EOS + tooling (CloudVision, telemetry, automation) creates switching costs via scripts, playbooks, and culture.
    - Hyperscaler relationships are multi-year and operationally risky to unwind.
    - Moat could erode if:
        - White-box + open NOS (SONiC, FBOSS) become good enough at hyperscale.
        - Hyperscalers fully vertically integrate networking.
        - NVDA or others succeed with tightly bundled “AI factory” stacks that displace merchant-silicon + EOS.

### 2.2 Unit economics & returns

- Unit / contract economics (conceptual):
    - High ASP switches with mid-60s gross margins; very high incremental margin once EOS is built.
    - Support and software subscriptions are high-margin recurring revenue.
    - Capex intensity is low; fabless, outsourced manufacturing.

- Returns on capital:
    - Very high ROIC: minimal physical assets, strong margins, material inventory funding needs.
    - Cash pile plus buybacks → capital-light compounding.

- Cyclicality:
    - Revenue sensitive to cloud capex cycles and upgrade transitions (100→400→800G, AI islands).
    - Less tied to consumer macro; more to enterprise/cloud IT budgets and AI phases.
    - Risk of multi-quarter digestion periods after big build-outs.

### 2.3 Management & capital allocation

- Management quality:
    - CEO Jayshree Ullal and founding team are highly respected in networking.
    - Conservative external guidance, strong history of hitting/raising numbers.
    - Culture: engineering-driven, focused, non-bureaucratic.

- Capital allocation:
    - No debt; large net cash.
    - Uses cash for R&D, tuck-in M&A (campus/SD-WAN/security — incl. the `~$300M` VeloCloud SD-WAN carve-out from Broadcom closed `2025-07-01`), and share buybacks.
    - No dividend so far.

- Alignment:
    - Significant insider ownership, long-tenured leadership.
    - Tendency to under-promise and over-deliver.

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - AI cluster build-outs → demand for 400G/800G/1.6T Ethernet fabrics.
    - Ongoing cloud DC upgrades for non-AI workloads.
    - Campus wins in large enterprises, universities, healthcare, etc.

- Price / mix:
    - Shift toward higher-speed ports and AI-optimized platforms.
    - Higher software and services mix (CloudVision, telemetry, automation).

- Margin drivers:
    - Premium pricing based on performance and reliability.
    - Scale in R&D and support vs opex growth.
    - Mix of AI + software vs lower-margin campus or highly competitive deals.

- Balance sheet:
    - Growing cash, ongoing buybacks.
    - No leverage risk; room for opportunistic deployment.

- Optionality:
    - Default AI Ethernet fabric for non-NVDA accelerators.
    - Expansion in routing, SD-WAN, security, observability.
    - More software/subscription revenue on top of EOS footprint.

### 3.2 Risk map and thesis killers

- Structural risks:
    - OCP/white-box + SONiC/FBOSS displace branded switches at hyperscale.
    - NVDA Spectrum-X bundling (GPUs + DPUs + switches) crowds out Arista.
    - AI capex cannibalizes classic DC and campus networking budgets more than expected.
    - Export controls or policy shocks impacting key customers.

- Financial risks:
    - Sharp slowdown in hyperscaler capex → multi-year stagnation.
    - Gross margin compression from price competition vs Cisco/NVDA/ODMs.
    - Buybacks concentrated at peak multiples.

- Governance / headline risks:
    - Key-man risk (Jayshree or core founders).
    - Major EOS bug/outage causing widespread downtime at a top customer.
    - Customer concentration incidents (loss or scaling back of a top-2 account).

- Explicit thesis-kill triggers:
    - Clear evidence that major hyperscalers standardize on NVDA/ODMs or in-house switches for new AI fabrics.
    - Sustained YoY revenue growth < mid-single digits with no credible new drivers.
    - Gross margin structurally in high-50s, with no path back.
    - Data showing Ethernet losing share to alternatives for AI.

---

## 4. Scenario Design – Fermat–Pascal Three States

This section documents how the JSON `scenarios` block maps to the thesis and why.

### 4.1 Shared baseline assumptions

**December 25, 2026 [optical market check](industry/ai-networking.md).** FY31 scale-out and scale-up need $11.52B and $4.80B, or 12% and 8% of $96B and $60B. A 25% spending cut raises those hurdles to 16% and 10.7%. Exclude $5.20B inter-site. Track customer reorders of serviceable XPO systems against integrated alternatives. Count no automatic share gain from a change of laser supplier.

FY2026E is time zero. The five-year operating forecast covers FY2027–31. Two explicit extension years take the investment horizon to FY2033. The first five fiscal periods required by the filing comparison are FY2026–30. FY2026 is almost complete. Treating it as the first full forward year understates value.

[Arista Q3 financial tables, pp. 3–6](https://s21.q4cdn.com/861911615/files/doc_news/Arista-Networks-Inc--Reports-Third-Quarter-2026-Financial-Results-2026.pdf) show nine-month net income of $3.7962B. Add Q4 sales of $3.95B at 44.5% operating margin plus $110M interest, taxed at 21%. On 1,277M diluted shares this yields $4.13 GAAP. Remove the $143.3M nine-month investment gain at 21% tax to get **$4.04**. Keep SBC and amortization expensed. The printed p. 4 reconciliation in millions is 3,796.2 + 379.4 + 45.9 − 143.3 − 105.3 − 32.2 = 3,940.7 adjusted. Revisit award tax benefits at the annual print.

#### Guidance calibration

Each linked cell gives prior guidance / actual revenue in USD millions, using the release's headline precision and the Q3 2026 financial table. The preceding release supplies guidance, starting with the [Q4 2018 outlook](https://www.sec.gov/Archives/edgar/data/1596532/000159653219000023/ex991earningsreleaseq418.htm). Use midpoints for ranges and the stated amount for approximate targets. Keep this quarterly series separate from the annual rolling window.

| Fiscal year | Q1                                                                                                                                                                                                 | Q2                                                                                                                                                                                                  | Q3                                                                                                                                                                                                 | Q4                                                                                                                                                                                                                 |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2019        | [588–598 / 595.4](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2019/Arista-Networks-Inc-Reports-First-Quarter-2019-Financial-Results/default.aspx)   | [600–610 / 608.3](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2019/Arista-Networks-Inc-Reports-Second-Quarter-2019-Financial-Results/)               | [647–657 / 654.4](https://www.arista.com/zh/company/news/press-release/8757-pr-20191031)                                                                                                           | [540–560 / 552.5](https://www.arista.com/en/company/news/press-release/10107-pr-20200213)                                                                                                                          |
| 2020        | [522–532 / 523](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc-Reports-First-Quarter-2020-Financial-Results/)                 | [520–540 / 540.6](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc.-Reports-Second-Quarter-2020-Financial-Results/default.aspx)  | [570–590 / 605.4](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc.-Reports-Third-Quarter-2020-Financial-Results/default.aspx)  | [615–635 / 648.5](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2020-Financial-Results/)                |
| 2021        | [630–650 / 667.6](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-First-Quarter-2021-Financial-Results/)              | [675–695 / 707.3](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-Second-Quarter-2021-Financial-Results/default.aspx)  | [725–745 / 748.7](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-Third-Quarter-2021-Financial-Results/default.aspx)  | [775–795 / 824.5](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2021-Financial-Results/)                |
| 2022        | [840–860 / 877.1](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-First-Quarter-2022-Financial-Results/default.aspx)  | [950–1000 / 1052](https://www.arista.com/en/company/news/press-release/15867-pr-20220801)                                                                                                           | [1025–1075 / 1177](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-Third-Quarter-2022-Financial-Results/default.aspx) | [1175–1200 / 1275.6](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2023/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2022-Financial-Results/default.aspx) |
| 2023        | [1275–1325 / 1351](https://www.arista.com/jp/company/news/press-release/17252-pr-20230501)                                                                                                         | [1350–1400 / 1459](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2023/Arista-Networks-Inc.-Reports-Second-Quarter-2023-Financial-Results/default.aspx) | [1450–1500 / 1509](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2023/Arista-Networks-Inc.-Reports-Third-Quarter-2023-Financial-Results/default.aspx) | [1500–1550 / 1540.4](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2024/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2023-Financial-Results/default.aspx) |
| 2024        | [1520–1560 / 1571](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2024/Arista-Networks-Inc.-Reports-First-Quarter-2024-Financial-Results/default.aspx) | [1620–1650 / 1690](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2024/Arista-Networks-Inc.-Reports-Second-Quarter-2024-Financial-Results/default.aspx) | [1720–1750 / 1811](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2024/Arista-Networks-Inc.-Reports-Third-Quarter-2024-Financial-Results/default.aspx) | [1850–1900 / 1930](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2025/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2024-Financial-Results/default.aspx)   |
| 2025        | [1930–1970 / 2005](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2025/Arista-Networks-Inc--Reports-First-Quarter-2025-Financial-Results/default.aspx) | [~2100 / 2205](https://www.arista.com/en/company/news/press-release/22035-pr-20250805)                                                                                                              | [~2250 / 2308](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2025/Arista-Networks-Inc--Reports-Third-Quarter-2025-Financial-Results/)                 | [2300–2400 / 2488](https://www.arista.com/en/company/news/press-release/23416-pr-20260212)                                                                                                                         |
| 2026        | [~2600 / 2709](https://www.arista.com/company/news/press-release/24017-pr-20260505)                                                                                                                | [~2800 / 3036](https://www.arista.com/company/news/press-release/24401-pr-20260804)                                                                                                                 | [~3300 / 3657.6](https://www.arista.com/en/company/news/press-release/25025-pr-20261103)                                                                                                           | Pending                                                                                                                                                                                                            |

From Q1 2019 through Q3 2026 revenue exceeded the midpoint or point estimate 30 times in 31 quarters, including 20 above 26 upper bounds. Q1 2020 missed by 0.76%. The simple mean of actual divided by guidance less one was 3.93%, the median 3.36%. The mean was 3.51% through FY2022 and 4.38% thereafter. Common customers and shared budget cycles limit independence. This supports a forecasting bias without establishing intent.

The initial annual revenue references in the ledger for FY2023–25 imply beats of 7.00%, 7.66% and 10.86%, averaging 8.51%. Exclude unfinished FY2026. Weight the quarterly mean by eight calendar cohorts and the annual mean by three complete years. This judgmental blend gives (8 × 3.9349% + 3 × 8.5078%) / 11 = 5.18%. It limits the influence of overlapping quarters and treats partial 2026 as one cohort. It is neither a count of independent trials nor a second uplift on top of the dashboard calibration. The quarterly mean alone gives $19.23B, the annual mean alone $20.07B.

Apply the blended factor once to $18.50B for **$19.46B**. Relative to the unadjusted build, incremental $0.55B fabrics, $0.10B campus and $0.31B other sales require $0.16B extra working capital and $0.02B incremental CapEx. Extra revenue halves to $0.48B then $0.24B and expires in FY2030. This allows for earlier acceptance without assuming durable share gains. Bull reaches $20.5B, roughly the largest completed annual beat. Bear allows a miss.

#### Annual operating model

USD billions except diluted shares in millions and EPS in dollars. WC is incremental cash absorbed by working capital, including taxes. FY2026 EPS is reported-basis estimated earnings before the normalization above.

| FY    | Revenue | GAAP operating margin | Net income |   EPS |    SBC | Shares |     WC |   OCF |  CapEx |   FCF | FCF less SBC/share |
| ----- | ------: | --------------------: | ---------: | ----: | -----: | -----: | -----: | ----: | -----: | ----: | -----------------: |
| 2026E |   13.35 |                44.45% |       5.27 |  4.13 |   .525 |   1277 |   .740 |  5.38 |    .26 |  5.12 |               3.60 |
| 2027E |   19.46 |                44.83% |       7.28 |  5.67 | 0.7500 |   1284 | 1.0000 |  7.20 | 0.4100 |  6.79 |               4.70 |
| 2028E |   23.88 |                44.56% |       8.96 |  6.94 | 0.9038 |   1291 | 0.7000 |  9.38 | 0.4728 |  8.91 |               6.20 |
| 2029E |   29.16 |                44.14% |      10.94 |  8.43 | 1.0771 |   1298 | 0.7530 | 11.54 | 0.5287 | 11.02 |               7.66 |
| 2030E |   35.28 |                43.69% |      13.22 | 10.13 | 1.2993 |   1305 | 0.8340 | 14.02 | 0.5897 | 13.43 |               9.30 |
| 2031E |   40.37 |                43.56% |      15.28 | 11.65 | 1.4757 |   1312 | 0.6335 | 16.52 | 0.6503 | 15.87 |              10.97 |
| 2032E |   44.96 |                43.65% |      17.26 | 13.09 | 1.6370 |   1319 | 0.5385 | 18.82 | 0.7198 | 18.10 |              12.48 |
| 2033E |   49.50 |                43.56% |      19.24 | 14.51 | 1.7782 |   1326 | 0.5285 | 21.01 | 0.7892 | 20.22 |              13.91 |

Nine-month OCF of $3.9774B includes $1.4671B of deferred revenue inflows against $962.8M of inventory builds and $440.9M of receivables growth. Q4 adds $1.476B earnings, $145.6M SBC and $29.7M depreciation/other less $250M WC. A slowdown in acceptance can strand inventory even with high RPO. The $11.4B procurement exposure overlaps planned cost of sales. Charging it again as debt would overstate leverage.

Forecast OCF equals net income plus SBC and depreciation/other noncash items of $0.17/0.22/0.28/0.34/0.39/0.46/0.52B less WC use. Supplier terms and maturing inventory turns reduce that use from 16% to 11% of incremental revenue. No repeat of the nine-month $369M deferred tax add-back. Labs and validation require 1.6% of sales by FY2033. Allow 7M additional diluted shares a year. FCF less SBC is a separate replacement-cost stress. Deducting that cost from retained cash as well as modeling dilution would charge twice.

#### Treasury and operating margins

September cash and marketable securities of $14.36B plus Q4 FCF near $1.33B suggest roughly $15.7B. Use $15.8B as a rounded starting estimate including $0.11B of assumed other net inflows. With no nine-month repurchases, model full FCF retention, no acquisitions, no new borrowing or distributions and a 3.1% yield on opening balances. This is a transparent capital-allocation scenario with substantial uncertainty. Tax operating profit and interest at 21%.

| FY   | Product GM | Service sales ($B) | Blended GM | OpEx / sales | Interest ($B) | Closing liquidity ($B) |
| ---- | ---------: | -----------------: | ---------: | -----------: | ------------: | ---------------------: |
| 2027 |     60.00% |               2.19 |     62.53% |        17.7% |          0.49 |                  22.59 |
| 2028 |     59.64% |               2.63 |     62.16% |        17.6% |          0.70 |                  31.50 |
| 2029 |     59.14% |               3.12 |     61.64% |        17.5% |          0.98 |                  42.51 |
| 2030 |     58.62% |               3.65 |     61.09% |        17.4% |          1.32 |                  55.95 |
| 2031 |     58.39% |               4.25 |     60.93% |        17.3% |          1.73 |                  71.81 |
| 2032 |     58.20% |               4.90 |     60.85% |        17.2% |          2.23 |                  89.92 |
| 2033 |     58.02% |               5.55 |     60.76% |        17.2% |          2.79 |                 110.13 |

Nine-month product and service gross margins were 59.73% and 82.64%. Keep service at 82.5% and model gross profit separately on all product sales. [Management at UBS in 2025](https://stockanalysis.com/stocks/anet/transcripts/422398-ubs-s-2025-global-technology-and-ai-conference/) linked stronger campus margins to enterprise mix. [At UBS in 2026](https://stockanalysis.com/stocks/anet/transcripts/801108-30th-annual-ubs-global-technology-and-ai-conference/) management described demand for full EOS and monitoring even among customers considering a third-party NOS. The [SU-144 discussion on the Q3 call](https://stockanalysis.com/stocks/anet/transcripts/723971-q3-2026/) reaffirmed a consolidated range. None of these disclosures supplies segment margins.

Use 60% FY2027 product gross margin as the reference. For a product costing $40 per $100 of reference sales, an equivalent net price of $83.33 gives 52% gross margin and $114.29 gives 65%. These price and cost relationships illustrate the assumptions. Bid data is unavailable. Use **52% for scale-up** given hyperscaler bargaining power, cooling and integration costs, with telemetry mitigating some pressure. Use **65% for campus** for smaller enterprise deals and easier patch management. Channel selling and support can absorb part of this advantage below gross profit. Both estimates are assumptions. FY2027 campus contributes $2.10B at 65%, so the other $15.17B of products must earn 59.31% to match the reference. Erode that residual alone by 20 bp annually for price pressure. Do not apply a second mix discount.

FY2033 gross profit equals $6.40B × 52% + $5.10B × 65% + $32.45B × 58.11% + $5.55B × 82.5%. Relative to earning the residual margin on both categories, scale-up costs 79 bp and campus adds 71 bp of company gross margin. The result is 60.76%. Nine-month R&D, sales and administration were 12.54%, 4.77% and 1.14% of sales. Model 12%, 4.2% and 1% at exit. Operating margin is 43.56% and net margin 38.86%, including interest. A further two-point product margin loss costs $0.52 per share before treasury effects.

| FY2028–33 margin sensitivity | Scale-up GM | Campus GM | FY2033 operating margin | FY2033 EPS |
| ---------------------------- | ----------: | --------: | ----------------------: | ---------: |
| Higher discounts             |         47% |       62% |                  42.61% |     $14.21 |
| Base                         |         52% |       65% |                  43.56% |     $14.51 |
| Strong software demand       |         57% |       68% |                  44.52% |     $14.81 |

Keep volumes and expense ratios fixed in this test. Each additional $100M of gross profit yields $79M of earnings at a 21% tax rate before interest. Relative to original combined fabric, scale-up and campus sales of $12.05/14.53/16.90/19.40/22.05/24.65B for FY2028–33, include SBC of 3.6% within operating costs and 1.6% CapEx on added revenue. Reserve 15% of the annual change in added sales for WC.

### 4.2 Bull Case – AI Ethernet champion

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.20808675
    - `valuation.exitPe`: 32.24734

This path requires repeated orders across accelerator generations and continued use of EOS for operations, fault isolation and telemetry. The §4.3 market sizes stay fixed. Arista wins more of the available spend. [At Barclays on December 10](https://www.investing.com/news/transcripts/arista-networks-at-barclays-conference-growth-stays-strong-but-eases-93CH-5080174), CTO Ken Duda described the need to demonstrate ESUN interoperability in 2027. [Maia and Raptor engineering work](https://solutions.arista.com/rack-scale-architectures-for-scale-up-and-scale-out-ai-fabrics-quotes) supplies two possible paths. Neither establishes an allocation. The upside depends on moving from trials to multiple production programs, then defending them against integrated NVIDIA systems and merchant hardware running customers' own software.

| FY   | Scale-out | Across | Scale-up | Campus | Other incl. service | Of which service | Total | OpEx / sales |
| ---- | --------: | -----: | -------: | -----: | ------------------: | ---------------: | ----: | -----------: |
| 2027 |      5.50 |   2.60 |        0 |   2.20 |               10.20 |             2.30 | 20.50 |        17.5% |
| 2028 |      7.40 |   3.30 |     0.90 |   2.90 |               11.30 |             2.85 | 25.80 |        17.3% |
| 2029 |      9.80 |   4.10 |     2.80 |   3.50 |               12.40 |             3.50 | 32.60 |        17.1% |
| 2030 |     12.60 |   5.00 |     5.50 |   4.10 |               13.50 |             4.20 | 40.70 |        16.9% |
| 2031 |     14.64 |   5.90 |     7.20 |   4.80 |               15.00 |             4.95 | 47.54 |        16.7% |
| 2032 |     16.74 |   6.70 |     9.10 |   5.40 |               16.55 |             5.70 | 54.49 |        16.6% |
| 2033 |     19.20 |   7.50 |    11.20 |   6.00 |               18.10 |             6.45 | 62.00 |        16.5% |

Amounts in USD billions. Count service once. Relative to the $49.50B base in FY2033, scale-out and scale-up each add $4.8B, across adds $1.3B, campus $0.9B and the remaining portfolio $0.7B.

- **Scale-out.** From a 12.25% proxy, require 15% of $84B by FY2030 and 16% of $120B by FY2033. A sustained gain of roughly three points followed by one more needs multiple customers retaining EOS across fabric upgrades. The reported quarterly two-point gain covers a broader market. It is evidence of competitive movement only. Do not add it mechanically. Across stays near 28% of out plus across, consistent with the starting mix.
- **Scale-up.** Assume two thirds of scale-out penetration in FY2030, rising to seven eighths by FY2033 as more designs qualify. This gives 10% of $55B and 14% of $80B, equivalent to 55,000 and 112,000 racks at $100k each. A separate XPO revenue stream would double count hardware. Fall back to shared growth if silicon slips, a second customer fails to ship or repeat orders go to white boxes. Returning both Ethernet shares to base removes $9.6B in FY2033 before secondary effects.
- **Margins.** [At Wells Fargo](https://ca.investing.com/news/stock-market-news/arista-networks-at-wells-fargo-tmt-summit-ai-campus-growth-drive-outlook-93CH-4999937) management described lower gross margin but stronger operating leverage on large accounts. Use 54% for scale-up with better integration yield than base, 65% campus, 82.5% services and 59% remaining hardware. These are estimates. OpEx including SBC falls one point of sales as volume spreads fixed engineering expense. The mix implies 61.12% gross and 44.62% operating margins in FY2033. A five-point shortfall on scale-up gross margin alone costs $560M of operating profit or $0.34 of EPS before interest.
- **Duration.** Hold shares and margin flat after FY2033. Assume five years at 13% growth in scale-out and across, 15% scale-up, 12% campus and 8% other. The two AI switching rates roughly extend the FY2030–33 market growth rates of 12.6% and 13.3%, with faster rack adoption. Campus slows as the refresh matures. Compounding each segment gives 11.92% consolidated growth, rounded to 12% for operating profit. Fade to 8% for the next five years as open interfaces facilitate substitution, then 5.8% and 4.7% for five years each before 3.6% in perpetuity (§5.2). This replaces a 15%/10% extension that would require more gains even after the higher FY2033 share. These are scenario assumptions beyond the published industry forecast.

### 4.3 Base Case – Shared AI growth

- JSON mapping:
    - `prob`: 0.60
    - `growth.epsCagr`: 0.169538
    - `valuation.exitPe`: 27.63532

| FY    | Scale-out and inter-site | Scale-up | Campus | Front-end, other routing and service |
| ----- | -----------------------: | -------: | -----: | -----------------------------------: |
| 2026E |                     3.50 |        0 |   1.30 |                                 8.55 |
| 2027E |                     7.45 |     0.00 |   2.10 |                                 9.91 |
| 2028E |                     9.60 |     0.60 |   2.65 |                                11.03 |
| 2029E |                    11.90 |     1.90 |   3.15 |                                12.21 |
| 2030E |                    14.38 |     3.85 |   3.65 |                                13.40 |
| 2031E |                    16.72 |     4.80 |   4.15 |                                14.70 |
| 2032E |                    18.66 |     5.60 |   4.65 |                                16.05 |
| 2033E |                    20.60 |     6.40 |   5.10 |                                17.40 |

These are mutually exclusive estimates. [Management’s targets, slides 15–16](https://s21.q4cdn.com/861911615/files/doc_financials/2026/q3/ANET_Earnings_Presentation_Q326.pdf) imply roughly $7B AI and $2B campus in 2027. The FY2027 estimate gives $4.97B to scale-out and $2.48B to inter-site.

#### Matching the market to the revenue

[Celestica Investor Day, slide 32, sourcing Dell’Oro](https://celestica.gcs-web.com/static-files/eae1cdfa-c5fe-40df-84d4-fa8f145491aa#page=32) shows annual data center Ethernet switch revenue. In 2026 the $44B total comprises $23B front-end, $20B scale-out and $1B scale-up. In 2030 the $173B forecast comprises $34B, $84B and $55B respectively. Scale-up is 40% of the $139B Ethernet back end. [Dell’Oro’s broader forecast](https://www.delloro.com/newsroom/ai-back-end-switch-sales-to-approach-1-trillion-over-the-next-five-years/) covers multiple protocols and quotes cumulative spending over five years. Its forecast that scale-up exceeds half by 2030 uses a different denominator. NVLink and native UALink already fall outside Ethernet. Count competition from NVIDIA Ethernet and white boxes once through direct share.

[Arista’s Q3 call](https://stockanalysis.com/stocks/anet/transcripts/723971-q3-2026/) put the 2026 mix near 70/30. Applying it to the $3.5B AI target gives $2.45B scale-out, or 12.25% of $20B. This proxy compares guidance to an industry forecast. Recognition timing, optics and product scope can differ. Use only in-cluster switches for scale-out. Model inter-site routing separately and count no order twice. The slide does not specify the treatment of inter-site switches. If all our inter-site sales were in scope, implied broad shares would be 17.5% in 2026 and 17.1% in 2030. Those are upper-bound comparisons only.

| FY    | Scale-out | Inter-site | Scale-up | Scale-out share | Scale-up share |
| ----- | --------: | ---------: | -------: | --------------: | -------------: |
| 2026E |      2.45 |       1.05 |        0 |          12.25% |             0% |
| 2027E |      4.97 |       2.48 |        0 |               — |              — |
| 2028E |      6.50 |       3.10 |     0.60 |               — |              — |
| 2029E |      8.20 |       3.70 |     1.90 |               — |              — |
| 2030E |     10.08 |       4.30 |     3.85 |             12% |             7% |
| 2031E |     11.52 |       5.20 |     4.80 |             12% |              — |
| 2032E |     12.96 |       5.70 |     5.60 |             12% |              — |
| 2033E |     14.40 |       6.20 |     6.40 |             12% |             8% |

#### What the partnerships establish

[OpenAI’s MRC paper, p. 2](https://cdn.openai.com/pdf/resilient-ai-supercomputer-networking-using-mrc-and-srv6.pdf#page=2) identifies Arista’s role in implementing SRv6 in EOS on Tomahawk 5. It also describes competing NVIDIA implementations. The NIC handles multipath transport. [OpenAI’s production deployments](https://openai.com/index/mrc-supercomputer-networking/) validate the architecture, while supplier allocations remain undisclosed. [Arista’s partner statements](https://solutions.arista.com/rack-scale-architectures-for-scale-up-and-scale-out-ai-fabrics-quotes) tie Meta to 102.4T scale-out and AMD to Pensando NIC integration. These provide evidence of access to multiple designs, with potential price pressure from open interfaces.

For scale-out, hold the 12.25% proxy approximately flat at 12% instead of assuming erosion to 11%. Engineering participation and the recent two-point back-end share gain make retention plausible. The gain covers the wider back end, so do not add it to the proxy. Keep FY2027 fixed. FY2028–30 scale-out sales rise by $0.20/0.50/0.84B over the preceding path, requiring 26.6% annual growth from FY2027. The $84B industry forecast requires 43.2% from 2026, including the initial ramp. Add $12B annually to that market after 2030, reaching an assumed $120B in FY2033. A sustained loss of adoption or price realization would favor the prior path. Require volume or allocation evidence before modeling gains beyond the starting proxy.

**Google TPU bundle check, December 24.** [Alphabet’s Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) confirms that TPU systems include networking. [Broadcom’s April disclosure, p. 2](https://investors.broadcom.com/static-files/c906d370-921b-4bc2-bb7b-57877dfcf1ae#page=2) covers component supply. [Anthropic’s agreement](https://www.anthropic.com/news/google-broadcom-partnership-compute) concerns capacity beginning in 2027. [Arista’s MRC paper, p. 3](https://www.arista.com/assets/data/pdf/Whitepapers/MRC-Whitepaper.pdf#page=3) lists the 7060XE7 as a supported platform. None establishes a 7060XE switch bundle, unit content or Arista allocation. Assign zero incremental TPU bundle revenue. Reopen on a named bill of materials, supplier confirmation or attributable orders. Count only volume beyond existing share assumptions. [Anthropic’s separate work with Arista](https://www.arista.com/company/news/press-release/25025-pr-20261103) relates to software security.

[Dell’Oro’s Q3 ranking](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/) puts Arista third, gaining two points despite deferrals. NVIDIA bundles Spectrum-X with accelerators. Celestica lets large buyers pair merchant silicon with their own NOS. Both can win Ethernet ports. EOS saves engineering effort across heterogeneous estates, while hyperscalers can amortize an internal stack across millions of ports. FY2025’s two largest end customers represented 42% together. Losing half of the larger account at a similar mix would cost 13% of sales before operating leverage.

#### Which scale-up sales can Arista win?

[Etherlink SU-144](https://www.arista.com/en/company/news/press-release/24818-pr-20261007) competes with NVLink for future rack designs. Existing NVLink systems do not become switch orders. [Marvell’s Q3 FY2027 call](https://stockanalysis.com/stocks/mrvl/transcripts/740045-q3-2027/) describes moving customers toward UALink over Ethernet. That broadens the potential Ethernet market. SU-144 interoperability and customer awards remain unverified. [Arista at UBS](https://www.investing.com/news/transcripts/arista-networks-at-ubs-tech-conference-ai-growth-plan-stays-bold-93CH-5059355) targeted second-half 2027 silicon before trials. Allow $0.60B in FY2028 and $1.90B in FY2029, equivalent to 6,000 and 19,000 racks at an assumed $100k of switching per rack. A year of slippage removes $600M from FY2028 and about $0.13 of EPS before any cost of idle capacity.

Microsoft identifies Maia scale-up co-design, d-Matrix describes a 128-XPU Raptor ESUN design and Broadcom confirms ESUN collaboration in the partner statements above. These reduce the risk of having no eligible designs. Neither purchase volumes nor repeat deployments are disclosed. [Celestica’s qualified Helios switch](https://cls.celestica.com/hardware-platforms/ds6010/) shows that competing suppliers can qualify early. Retain 7% in FY2030. As a check, 60% of spending reaching qualification times 12% penetration within that subset gives 7.2%. This is a judgment about timing, independent of the number of partners. The $3.85B target needs 38,500 rack equivalents. At 4% sales would be $2.20B, at parity $6.60B. Reassess on silicon timing, actual Maia and Raptor shipments and repeat orders. Keep UALink over Ethernet and ESUN inside one market.

Extend scale-up spending to an assumed $80B by FY2033. A broader set of qualified designs supports two thirds of scale-out penetration, or 8%. The bull needs $11.2B or 14%, approaching the bull scale-out share of 16%. [Arista’s XPO initiative](https://www.arista.com/en/company/news/press-release/23697-pr-20260311) gives it early experience integrating liquid cooling and dense optics. EOS telemetry and a choice of NOS can help qualification. Copper links need no XPO, the standard is open and a one-year shipping lead remains unverified. Count each switch once. Require production qualification in 2028 and a second customer before underwriting the bull. If deployments slip, revisit the spending curve and share separately.

#### Campus refresh and security

[Arista’s CFO at Citi](https://www.investing.com/news/transcripts/arista-at-citis-2026-global-tmt-conference-ai-growth-stays-strong-93CH-4896672) described roughly 5% share, $1.25B of campus sales targeted for FY2026 and five to nine years between upgrades. These imply a rough $25B starting pool if the definitions align. Grow it 5% nominally per year, far below the [18% Q3 switch price jump](https://www.delloro.com/newsroom/campus-switch-market-record-revenue-2027/). The calibrated $2.10B FY2027 implies 8% share. Assume roughly one point of share gain a year through 2030 and slower gains thereafter. $3.65B in FY2030 and $5.10B in FY2033 require 12.0% and 14.5%. The former $4.50B assumed 12.8% share of the same FY2033 market. An additional 1.7 percentage points on $35.2B explains the $600M revision. Holding share at 8% gives just $2.81B in FY2033. Check reported campus sales against $2.65B in FY2028 and separate price effects from new accounts.

Security concerns around AI-enabled threats make patching a dispersed fleet more important. One EOS across sites can help win replacements during scheduled refreshes. [Arista’s post-quantum readiness guide, p. 1](https://www.arista.com/assets/data/pdf/Arista-PQC-Readiness.pdf) says EOS and CloudVision software upgrades can deliver CNSA 2.0 compliance. No forced universal hardware swap, separate security revenue or second service uplift is assumed. Revisit if customers disclose hardware retirements or separate paid subscriptions.

Scale-up reaches 56,000 then 64,000 equivalent racks in FY2032–33. Campus adds $0.50B then $0.45B. Other hardware and services add $0.70B and $0.65B each year, respectively.

FY2027 sales grow 45.7%. Management's 49% adjusted operating target less 3.85 points of SBC and roughly 0.32 points of amortization implies 44.83% GAAP. The engine fits FY2027 and FY2033 in base and bull. Base EPS grows 40.325% then 16.9538% for six years. Calendar checkpoints smooth the ramp ($6.63 in FY2028 versus $6.94 in the operating build). Bull fits 47.724745% then 20.808675% over six years. Its FY2029/30/31 smoothed checkpoints of $8.71/$10.52/$12.71 differ from the direct operating values of $9.55/$11.92/$14.06 used at sale. Bear retains the two-year 6.01% rate followed by 4.66% as customer substitution can interrupt execution.

### 4.4 Bear Case – Acceptance delays and share loss

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.0466
    - `valuation.exitPe`: 21.91299

Customer substitution cuts operating margin to 34%. FY2031 fabrics of $7B and other sales of $15B grow by $1B annually in other sales alone, with no scale-up wins. The cash balance cushions this scenario. Major inventory losses or capital destruction could produce a lower floor.

#### Extension years in the tails

USD billions except EPS and shares in millions. For reproducibility, §4.2 supplies the annual bull segments and cost structure. Bear sales are 16.5/17.5/18.8/20.4 at 44/39/36/35% on 1,290/1,305/1,320/1,330M shares. Use the same yield and taxes throughout. Bull cash flow adds 1.2% of sales to earnings after investment, versus base 2.0% in FY2033, allowing faster deployment to absorb more working capital. Bear deducts 1% for slower inventory turns.

| Case | FY   | Sales | Operating margin | Shares |   EPS |   FCF | Closing liquidity |
| ---- | ---- | ----: | ---------------: | -----: | ----: | ----: | ----------------: |
| Bull | 2027 | 20.50 |           44.78% |   1280 |  5.97 |  7.89 |             23.69 |
| Bull | 2028 | 25.80 |           44.80% |   1285 |  7.56 | 10.02 |             33.71 |
| Bull | 2029 | 32.60 |           44.64% |   1290 |  9.55 | 12.71 |             46.42 |
| Bull | 2030 | 40.70 |           44.45% |   1295 | 11.92 | 15.92 |             62.34 |
| Bull | 2031 | 47.54 |           44.60% |   1300 | 14.06 | 18.85 |             81.18 |
| Bull | 2032 | 54.49 |           44.62% |   1307 | 16.22 | 21.85 |            103.03 |
| Bull | 2033 | 62.00 |           44.62% |   1314 | 18.55 | 25.12 |            128.15 |
| Bear | 2031 |    22 |              34% |   1340 |  5.13 |  6.66 |             46.25 |
| Bear | 2032 |    23 |              34% |   1350 |  5.42 |  7.08 |             53.33 |
| Bear | 2033 |    24 |              34% |   1360 |  5.70 |  7.51 |             60.84 |

#### Probability and terminal economics

The outside evidence supports a shared market. [Ethernet took about two-thirds of Q1 AI cluster switch sales](https://www.delloro.com/newsroom/ethernet-extends-lead-in-ai-scale-out-networks-despite-strong-infiniband-rebound/) and two rivals still led in Q3. Three completed annual beats and the quarterly record support execution but cannot estimate a seven-year win rate. Center 60% on shared growth and split residual uncertainty equally. Reduce the former 25% bear weight given adoption and order visibility. Reserve the bull for simultaneous rack qualification and durable pricing. These are judgmental probabilities. Margin loss sits inside the scenarios. No additional concentration haircut applies to the discount rate.

[Cisco FY2026](https://newsroom.cisco.com/c/r/newsroom/en/us/a/y2026/m08/cisco-reports-fourth-quarter-earnings.html) earned 24.3% GAAP operating margin versus 34.8% adjusted. The modeled margins still require substantial differentiation. For the operating DCF, value operating profit after tax (NOPAT) independently of treasury. For each year after FY2033, grow NOPAT and deduct reinvestment equal to that year's NOPAT times growth divided by incremental ROIC. Discount annually on the calendar schedule in §5.2. For ten years assume 130% incremental ROIC, below the FY2033 operating proxy of about 192% ($1.53B additional NOPAT on $0.80B incremental WC and net CapEx). From FY2044 use the mature capital returns in §5.2 even during the remaining fade, then a Gordon terminal value.

| Case | FY34–38 | FY39–43 | FY44–48 | FY49–53 | Perpetual | FY33 EV/NOPAT | FY33 equity P/E |
| ---- | ------: | ------: | ------: | ------: | --------: | ------------: | --------------: |
| Bull |     12% |      8% |    5.8% |    4.7% |      3.6% |         30.11 |           32.25 |
| Base |    9.5% |    6.5% |   5.05% |    3.6% |      3.6% |         24.74 |           27.64 |
| Bear |      4% |    3.5% |    3.5% |    3.5% |      3.5% |         16.91 |           21.91 |

Base growth remains near the FY2033 sales pace for one refresh cycle, then fades as penetration saturates. Bull retains its higher rack penetration as adoption expands. Bear converges to nominal economic growth. Convert to equity P/E by adding closing liquidity to the operating valuation and dividing by net income including interest. Base is (24.743 × $17.035B + $110.13B) / $19.237B. Cash is counted once. A large unproductive cash balance is the biggest capital-allocation sensitivity. Exit assumes all accumulated cash is accessible to owners.

#### Pre-AI quarterly pricing test (historical diagnostic)

Use all 28 March, June, September and December [split-adjusted closes](https://www.digrin.com/stocks/detail/ANET/price) in 2016–22. Divide by trailing diluted GAAP EPS from [Arista filings](https://www.sec.gov/edgar/browse/?CIK=1596532) in the filing-dated ANET history. The available column uses the last filing by the close. The matched column uses earnings through the quarter just ended, published later. Only the matched series has the same denominator as a modeled fiscal close divided by that fiscal year's EPS. Never use contemporaneous matched earnings as known inputs.

Keep SBC. Approximate each discrete adjustment in dollars per share by dividing USD millions by 1,280M split-adjusted diluted shares, then carry it for four trailing windows from the affected period. Use the filing date for the available series. [FY18 reconciliation](https://www.sec.gov/Archives/edgar/data/1596532/000159653219000023/ex991earningsreleaseq418.htm) gives Q4 2017 +51.812, Q2 2018 +405 × 79% for the settlement at an assumed 21% tax rate, and Q4 2018 −12.632. [FY19 reconciliation](https://www.sec.gov/Archives/edgar/data/1596532/000159653220000019/ex991q419-earningsrele.htm) gives Q2 2019 +9.781 for Altera and Q4 2019 −85.819 for the IP transfer. FY18 reported EPS of $4.06 before the two four-for-one splits implies about 51.9× at $13.17, correcting the prior vendor figure of 54.2×.

Each cell lists Q1 through Q4. Start the available series with FY15 EPS of $0.1044. Each subsequent available denominator is the prior quarter's matched EPS. Round only for display.

| FY   | Close ($)                     | Matched normalized EPS ($)        | Available P/E             | Matched P/E               |
| ---- | ----------------------------- | --------------------------------- | ------------------------- | ------------------------- |
| 2016 | 3.94 / 4.02 / 5.32 / 6.05     | 0.1131 / 0.1256 / 0.1444 / 0.1562 | 37.7 / 35.5 / 42.4 / 41.9 | 34.8 / 32.0 / 36.8 / 38.7 |
| 2017 | 8.27 / 9.36 / 11.85 / 14.72   | 0.1931 / 0.2413 / 0.3031 / 0.3749 | 52.9 / 48.5 / 49.1 / 48.6 | 42.8 / 38.8 / 39.1 / 39.3 |
| 2018 | 15.96 / 16.09 / 16.62 / 13.17 | 0.4199 / 0.4679 / 0.4929 / 0.4938 | 42.6 / 38.3 / 35.5 / 26.7 | 38.0 / 34.4 / 33.7 / 26.7 |
| 2019 | 19.65 / 16.23 / 14.93 / 12.71 | 0.5363 / 0.5603 / 0.5909 / 0.6050 | 39.8 / 30.3 / 26.6 / 21.5 | 36.6 / 29.0 / 25.3 / 21.0 |
| 2020 | 12.66 / 13.13 / 12.93 / 18.16 | 0.5587 / 0.5199 / 0.4911 / 0.4994 | 20.9 / 23.5 / 24.9 / 37.0 | 22.7 / 25.3 / 26.3 / 36.4 |
| 2021 | 18.87 / 22.64 / 21.48 / 35.94 | 0.5331 / 0.5725 / 0.6156 / 0.6575 | 37.8 / 42.5 / 37.5 / 58.4 | 35.4 / 39.5 / 34.9 / 54.7 |
| 2022 | 34.74 / 23.44 / 28.22 / 30.34 | 0.7281 / 0.8119 / 0.9163 / 1.0675 | 52.8 / 32.2 / 34.8 / 33.1 | 47.7 / 28.9 / 30.8 / 28.4 |

The median available multiple falls from 42.13× reported to 37.63× normalized. Matched normalized P10/P25/P50/P75 are 25.26/28.76/34.86/38.75×. Omitting any one calendar year leaves a 34.1–35.1× median. Four adjacent observations share much of the same earnings. Seven calendar years include one pronounced cloud slowdown.

**Growth and visibility.** Use the lower of next-year EPS growth and two-year EPS CAGR. This limits credit for an initial surge that fades. Among the 20 observations with both years completed by FY22, growth below 10%, 10–20% and at least 20% corresponds to median matched P/Es of 27.82×, 31.63× and 37.79× (8, 2 and 10 observations). These are retrospective outcomes. The middle group is too small for a precise regression.

Use a coarse rule. Assign 0%, 5%, 15% and 25% growth to percentiles 10, 25, 50 and 75. The positive knots represent low, medium and rapid growth. Reserve the lower tail for stagnation. Interpolate the percentile linearly, clip outside the knots, then take the empirical quantile by linear interpolation at index (N − 1) × percentile expressed as a fraction. Round the final P/E to a whole turn. These knots are judgments informed by the sample. They do not estimate a universal growth premium.

**Walk-forward check.** At each 2019–22 close use the previously published current-quarter revenue outlook midpoint divided by prior-year same-quarter sales less one as a public growth proxy. See the guidance table above. FY18 comparables are $472.5/519.8/563.3/595.7M. This tests the ranking rule using an observable signal. Archived two-year EPS expectations were unavailable. Revenue guidance can differ from sustainable EPS growth, especially during margin changes.

Rebuild the distribution each quarter from 2016 onward. Use prior closes for available P/E and through two quarters earlier for matched P/E, excluding results still unreported. Compare unrounded predictions to that quarter's multiple against an expanding median with the same cutoff. Mean absolute errors in P/E turns follow.

| Test           |   N | Available rule | Available median | Matched rule | Matched median |
| -------------- | --: | -------------: | ---------------: | -----------: | -------------: |
| 2019–22        |  16 |           7.24 |             9.23 |         6.39 |           7.99 |
| 2021–22 subset |   8 |           8.02 |             6.79 |         7.55 |           7.00 |
| 2022 subset    |   4 |           9.48 |             7.07 |         9.39 |           7.60 |

The rule overpredicted matched P/E by 2.28 turns on average. The improvement depends on the slowdown. In 2022 accelerating guidance coexisted with multiple compression. A separate test using only prior matched medians for the same guidance bracket (negative, 0–20%, ≥20%, fallback to all eligible quarters) scored 7.96× over 16 quarters. A rule calibrated directly on subsequent one-year EPS buckets scored 8.72× using the same guidance proxy and only fully reported training outcomes. These comparisons are exploratory, with choices evaluated on the same sample. There is no independent holdout, no reconstruction of historical analyst consensus and no demonstrated trading advantage. Keep the rank rule as a historical diagnostic. Section 5.2 determines the active exits.

#### Pre-AI quarterly cash-flow backtest

Reconstruct 28 fiscal quarter-end valuations from 2016 through 2022. Each actual price below links to the preceding public earnings release used as input. The price source is the split-adjusted series above. The goal is to compare discount rules on identical operations. The original long-range forecasts do not exist for these dates. This is a retrospective proxy, with modern model conventions and revised historical series, not a prospective trading record.

- Use the latest available trailing operating income including SBC, excluding the one-off $405M settlement once it enters the trailing results. Apply a uniform 25% tax assumption. Divide by latest diluted shares and add cash and marketable securities per share separately, assuming no financial debt. Adjust historical shares for the two splits.
- Use next-quarter sales guidance midpoint versus the year-earlier quarter as a proxy for year-one operating growth. Hold margins and shares flat. Fade the excess over 3.5% linearly to zero by year eleven, with a 50% incremental return. Discount 27 annual flows plus year 28 onward. These fixed historical assumptions isolate the rates. A single quarter is a poor multi-year forecast, particularly near cycle turns.
- Estimate beta against [SPY](https://www.digrin.com/stocks/detail/SPY/price) with 20–60 available monthly returns ending the prior month, removing cash using the prior close. Use the previous month's [GS10](https://fred.stlouisfed.org/series/GS10), prior December implied premium and the prior 20 completed year-end pairs. No current-quarter earnings or later stock returns enter the estimates. The 1.20 and 1.10 endpoints are retrospective policy parameters. The same monthly starts isolate the rate rules because five years of weekly observations are unavailable for early quarters.

| Year | Market Q1 / Q2 / Q3 / Q4 ($)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Recalibrated DCF Q1 / Q2 / Q3 / Q4 ($) |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------- |
| 2016 | [3.94](https://www.sec.gov/Archives/edgar/data/1596532/000159653216000240/ex991q42015.htm) / [4.02](https://www.sec.gov/Archives/edgar/data/1596532/000159653216000253/ex991q116.htm) / [5.32](https://www.sec.gov/Archives/edgar/data/1596532/000159653216000289/ex991q216-earnings.htm) / [6.05](https://www.sec.gov/Archives/edgar/data/1596532/000159653216000329/ex991q316-earnings.htm)                                                                                                                                                                                                                                                                                                                                                                                              | 4.93 / 6.66 / 6.29 / 6.68              |
| 2017 | [8.27](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2017/Arista-Networks-Inc-Reports-Fourth-Quarter-and-Full-Year-2016-Financial-Results/default.aspx) / [9.36](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2017/Arista-Networks-Inc-Reports-First-Quarter-2017-Financial-Results/default.aspx) / [11.85](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2017/Arista-Networks-Inc-Reports-Second-Quarter-2017-Financial-Results/default.aspx) / [14.72](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2017/Arista-Networks-Inc-Reports-Third-Quarter-2017-Financial-Results/default.aspx)            | 8.83 / 9.29 / 15.50 / 16.74            |
| 2018 | [15.96](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2018/Arista-Networks-Inc-Reports-Fourth-Quarter-and-Full-Year-2017-Financial-Results/default.aspx) / [16.09](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2018/Arista-Networks-Inc-Reports-First-Quarter-2018-Financial-Results/default.aspx) / [16.62](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2018/Arista-Networks-Inc-Reports-Second-Quarter-2018-Financial-Results-with-Record-Earnings/) / [13.17](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2018/Arista-Networks-Inc-Reports-Third-Quarter-2018-Financial-Results/default.aspx) | 17.27 / 12.81 / 13.85 / 14.37          |
| 2019 | [19.65](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2019/Arista-Networks-Inc-Reports-Fourth-Quarter-and-Full-Year-2018-Financial-Results/) / [16.23](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2019/Arista-Networks-Inc-Reports-First-Quarter-2019-Financial-Results/default.aspx) / [14.93](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2019/Arista-Networks-Inc-Reports-Second-Quarter-2019-Financial-Results/) / [12.71](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2019/Arista-Networks-Inc-Reports-Third-Quarter-2019-Financial-Results/default.aspx)                                  | 15.07 / 11.45 / 12.24 / 6.32           |
| 2020 | [12.66](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc-Reports-Fourth-Quarter-and-Year-End-2019-Financial-Results/default.aspx) / [13.13](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc-Reports-First-Quarter-2020-Financial-Results/) / [12.93](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc.-Reports-Second-Quarter-2020-Financial-Results/default.aspx) / [18.16](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2020/Arista-Networks-Inc.-Reports-Third-Quarter-2020-Financial-Results/default.aspx)                     | 6.02 / 6.21 / 6.45 / 12.61             |
| 2021 | [18.87](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2020-Financial-Results/default.aspx) / [22.64](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-First-Quarter-2021-Financial-Results/default.aspx) / [21.48](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-Second-Quarter-2021-Financial-Results/default.aspx) / [35.94](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Inc.-Reports-Third-Quarter-2021-Financial-Results/default.aspx)       | 18.70 / 22.72 / 20.54 / 21.20          |
| 2022 | [34.74](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2021-Financial-Results/default.aspx) / [23.44](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-First-Quarter-2022-Financial-Results/default.aspx) / [28.22](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-Second-Quarter-2022-Financial-Results/default.aspx) / [30.34](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2022/Arista-Networks-Inc.-Reports-Third-Quarter-2022-Financial-Results/default.aspx)       | 29.07 / 42.36 / 52.54 / 69.02          |

Mean absolute percentage error compares estimated price with observed price. P/E error uses only earnings available by the close. The last 12 quarters are a later-period check. The historical prices were already known when designing this study.

| Rule                                      | 28-quarter absolute error | Signed bias | P/E mean absolute error | 2020–22 absolute error |
| ----------------------------------------- | ------------------------: | ----------: | ----------------------: | ---------------------: |
| Hold vintage yields and ERP, beta to 1.10 |                    41.82% |     +23.39% |                  14.84× |                 64.12% |
| Hold vintage yields and ERP, beta to 1.20 |                    35.71% |     +12.99% |                  12.31× |                 55.31% |
| Normalize both, beta to 1.20              |                    31.79% |      +2.69% |                  10.86× |                 45.27% |
| Flat 10%                                  |                    29.10% |      −8.52% |                  10.06× |                 45.37% |

The new curve cuts bias versus holding rates fixed. Flat 10% wins on full-sample absolute error. Over 2019–22 the expanding historical P/E median beats both at 31.50% versus 41.52% normalized and 41.20% flat. A five-year fade instead of ten shifts the full-sample ranking toward the old rule (24.95% versus 31.16% normalized). FY2022 Q4 illustrates the problem. Extending roughly 44% guidance growth yields $69.02 versus $30.34 observed. During the 2020 contraction the same rule undervalued recovery. Overlapping quarters and operating errors limit inference. Use the independent curve for scenario economics and keep flat 10% visible. This test does not prove better return prediction.

---

## 5. Quantitative Summary & Model Check

- Expected annualized return (CAGR): live value in `derived.expectedCagr` (`data/analysis/ANET.json`, auto-recomputed by `sync_configs` from refreshed price, EPS and scenario parameters).
- Use the current hurdle and benchmark values from the belief gap report.
- Kelly outputs:
    - Full Kelly weight: live value in `derived.kelly.fullKelly`.
    - Scaled Kelly weight (× kellyScale = 0.35): live value in `derived.kelly.scaledKelly`.

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5%
- Target (hurdle) CAGR: 12%

- Commentary:
    - Compare the live `derived.expectedCagr` against the 6.5% benchmark and 12% hurdle after every market-data refresh; do not carry a pre-earnings expected return forward after new actuals.
    - Check operating value against observed market multiples. Higher ratings require sustained earnings growth and repeated qualifications.
    - The bear multiple depends on customer retention. The downside stresses in §8.2 exceed the portfolio loss budget.

### 5.2 What earnings can a buyer still see at exit?

Compare fiscal closes in 2029, 2030, 2031 and 2033 from the same FY2026 starting point. Use the annual operating estimates in §4, including the annual sales, margins, share counts and retained cash for both tails. The dashboard's generic horizon sensitivity holds exit multiples fixed and smooths intermediate EPS. Here both earnings and multiples depend on the sale date. Keep seven years as the configured holding period. These are alternative exits on the same paths.

[Management’s Q3 discussion of visibility](https://stockanalysis.com/stocks/anet/transcripts/723971-q3-2026/) distinguishes two quarters of order visibility from several years of design work. [Maia and Raptor](https://solutions.arista.com/rack-scale-architectures-for-scale-up-and-scale-out-ai-fabrics-quotes) support engineering access. Purchase volumes remain uncertain. The following assumes a buyer observes the stated scenario through the sale date. Future cash flows are conditional estimates. No contract covers the modeled runway.

- **FY2029.** A buyer has four explicit years left. Base EPS grows 20.2% the next year if scale-up expands from $1.90B to $3.85B alongside campus renewals and scale-out upgrades. The premium depends on repeat orders after qualification.
- **FY2030.** Three years remain. The forecast now needs proof of 12% scale-out and 7% scale-up share. Base EPS growth slows to 15.0% the next year. A large share of the initial rack opportunity is already in current earnings.
- **FY2031.** Two years remain. Base EPS growth slows to 12.3% the next year. Sales rely more heavily on continued deployments and the assumed market extension beyond the 2030 industry forecast. The campus refresh still contributes.
- **FY2033.** The segment forecast ends here. Twenty annual cash flows remain before the terminal value. Use the remaining growth stages in §4 for after-tax operating profit. The base begins at 9.5%. The bull must retain its gains through at least one further refresh. The bear reflects lost allocation, with cash supporting more of the later multiple.

#### One buyer model for all twelve exits

At each fiscal close value every remaining annual operating cash flow through FY2053 and the perpetuity starting in FY2054. Add only net cash available on the sale date. This gives the modeled future equity price. Discount probability-weighted proceeds separately at the portfolio benchmark of 6.5% to get the dashboard fair value. The 12% hurdle is an entry test.

**Operating discount rates.** Use the same nominal dollar schedule for all scenarios. No modeled financial borrowing, so discount operations at an asset cost of capital. Volume losses, margin compression and adoption failures already enter earnings. There is insufficient evidence for a separate scenario-specific systematic premium.

- **Market inputs.** [Damodaran’s December 1, 2026 update](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm) pairs a 4.96% Treasury yield and 4.62% implied premium using trailing adjusted payouts. Use the same 20 completed [year-end observations](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html) for both series. The 2006–25 arithmetic means are 2.880% and 5.158%, a combined market return of 8.038%. This window spans the financial crisis, low-rate years and subsequent tightening. It can understate a lasting shift in yields. Ten years alone give 2.842% and 4.999%. Normalize both linearly over a decade, the benchmark bond tenor. This is an assumption about future buyer pricing. It is not the current forward curve.
- **Operating beta.** Regress ANET month-end simple returns on the S&P 500 with an intercept using 60 observations through November 2026 in `data/historical_prices.json` at dbe73c928. Equity beta 1.600 (standard error 0.279) agrees with [ANET statistics](https://stockanalysis.com/stocks/anet/statistics/). Removing the 4.78% cash fraction gives 1.68. Use monthly data for comparability with the pre-AI test. Weekly equity beta of 1.684 implies 1.77 for operations. Both estimates are noisy.
- **Peers.** Approximate operating beta as five-year equity beta × market cap / enterprise value, treating cash and debt betas as zero. Use a median to limit extreme capital structures. The sample covers switching, application delivery, servers and optics. The December 24 cross-section below uses USD billions. It mixes businesses and uses current capital structures against historical betas. Rounded median 1.20 exceeds the former broad industry midpoint of 1.10. Assume customer diversification reduces systematic risk only gradually through the two high-return reinvestment periods ending in FY2043. No separate volatility surcharge.

| Peer                                                       | Equity beta | Market cap |     EV | Operating beta |
| ---------------------------------------------------------- | ----------: | ---------: | -----: | -------------: |
| [Cisco](https://stockanalysis.com/stocks/csco/statistics/) |        1.01 |     525.25 | 540.86 |          0.981 |
| [F5](https://stockanalysis.com/stocks/ffiv/statistics/)    |        1.09 |      25.63 |  24.28 |          1.151 |
| [HPE](https://stockanalysis.com/stocks/hpe/statistics/)    |        1.52 |      66.89 |  81.70 |          1.244 |
| [Ciena](https://stockanalysis.com/stocks/cien/statistics/) |        1.39 |      37.90 |  38.87 |          1.355 |

For j years after FY2026 use w = min(j / 10, 1), beta = 1.68 − 0.48 × min(j / 17, 1) and r = 4.96% − 2.08% × w + beta × (4.62% + 0.538% × w). The first discounted rates after FY2029/30/31/33 sales are 11.71%, 11.44%, 11.18% and 10.64%. All paths reach 9.80% in FY2038 and 9.0696% from FY2043. Retain a flat 10% comparison because of its lower full-sample pricing error.

**Mature networking reference.** [Cisco fiscal year-end EV/EBIT](https://stockanalysis.com/stocks/csco/financials/ratios/) was 12.71, 12.73, 15.63, 22.88 and 29.00× in FY2022–26. A full five-year median limits dependence on the recent AI rerating. Apply the same 21% normalized tax as ANET. The median of 15.63× EBIT is 19.785× after-tax operating profit (NOPAT). [Standardized Cisco operating income](https://stockanalysis.com/stocks/csco/financials/) grew from $14.024B to $16.079B over four intervals, or 3.48% annually. That includes acquisitions and changing margins. It cannot identify organic growth.

**Cisco on a comparable operating perimeter.** Include Splunk throughout to remove the discontinuity in reported sales. Figures in USD billions use [Cisco FY2024](https://www.sec.gov/Archives/edgar/data/858877/000085887724000017/csco-20240727.htm) and [FY2026](https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm), revenue tables and acquisition notes.

| Fiscal year | Reported | With Splunk throughout | Reported change | Comparable change |
| ----------- | -------: | ---------------------: | --------------: | ----------------: |
| 2022        |   51.557 |                 54.596 |               — |                 — |
| 2023        |   56.998 |                 60.841 |          10.55% |            11.44% |
| 2024        |   53.803 |                 56.761 |          −5.61% |            −6.71% |
| 2025        |   56.654 |                 56.654 |           5.30% |            −0.19% |
| 2026        |   63.325 |                 63.325 |          11.77% |            11.77% |
| CAGR        |          |                        |           5.27% |             3.78% |

FY2022 approximates consolidated sales by adding Splunk's July trailing year, [January FY2022](https://www.sec.gov/Archives/edgar/data/1353283/000135328322000006/a1312022ex-991.htm) 2.673664 plus [July six months](https://www.sec.gov/Archives/edgar/data/1353283/000135328322000026/a7312022ex-991.htm) 1.472834 less 1.107794 a year earlier. Minor calendar differences and possible intercompany sales remain. FY2023–24 use Cisco’s disclosed unaudited combined figures. FY2025–26 already consolidate Splunk for both full years. Cisco deemed other FY2024–26 deals immaterial for separate pro forma disclosure. This method retains acquired businesses' subsequent growth. It cannot recover standalone Cisco EBIT or fully remove smaller deals. From FY2023 the comparable CAGR is only 1.34%. The FY2026 rebound also makes extrapolating FY2025 stagnation misleading.

**Terminal growth and duration.** Anchor nominal growth to [CBO's 2025–55 real GDP estimate](https://www.cbo.gov/system/files/2025-03/61187-Long-Term-Outlook-2025.pdf) of 1.6% and the [Fed's longer-run PCE projection](https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm) of 2%, or 3.63% compounded, rounded to 3.6%. US demand and consumer inflation are imperfect proxies for global switching in dollars. At stable share and margins, higher bandwidth volumes must offset lower prices per bit. Comparable Cisco growth is a reasonableness check. Use 3.6% for the peer and for Arista after its gains end. Bear holds the existing 3.5% second-stage pace to avoid assuming reacceleration after displacement. The ten-basis-point gap is a modeling convention.

[Crehan's high-speed data center series in Arista's FY2025 deck](https://s21.q4cdn.com/861911615/files/doc_financials/2025/q4/ANET_Investor_Presentation_Q425.pdf#page=23) shows both dollar and port gains since 2012. That narrower market supports persistence across generations. The broader IDC data below temper extrapolation. Operational tooling is costly to replace but hardware generations create opportunities to switch. Use five-year planning intervals, not contracted backlog. From FY2044 halve the remaining excess over 3.6% per interval.

- **Base.** One further renewal interval for installed fabrics and campus. Half of the 2.9-point excess gives 5.05% through FY2048, then parity. That adds roughly 7% to operating earnings versus immediate convergence.
- **Bull.** Repeated rack wins plus scale-out and campus coverage provide two overlapping renewal opportunities. Half of 4.4 points gives 5.8%, then 4.7% through FY2053. This requires roughly 17% cumulative excess earnings versus parity.
- **Bear.** No further premium after substitution. The 3.5% floor remains optimistic if earnings contract.

These durations are conditional judgments. The 2012–25 record cannot establish a further two decades of gains. Cut the extra intervals if same-segment port share and revenue share deteriorate over a refresh, customers qualify alternative operating systems at scale or service margins erode. Longer duration needs repeat wins across independent buyers.

The standardized series best fits an operating forecast without explicit restructuring. FY2024 EV of $206.594B divided by $13.219B standardized operating income reproduces the median. [Cisco's FY2026 annual report, consolidated statements of operations](https://www.cisco.com/c/dam/en_us/about/annual-report/2026-cisco-full-annual-report.pdf#page=76) shows $12.181B FY2024 operating income after $789M restructuring and other charges. Restructuring explains only part of the difference. Using reported earnings gives 16.96× for that year. Peer multiples serve as checks on the derived valuation.

**How much more than Cisco?** At identical risk and growth the capital return advantage supports about 2.95% more EV/EBIT (93.69% / 90.99% − 1). The DCF uses Arista's independently estimated risk. It does not require a premium to Cisco's traded multiple.

- **EOS.** Replacing a fleet requires revalidating automation, monitoring and incident response. This favors repeat purchases. [Arista's license terms](https://www.arista.com/en/support/product-documentation/eos-feature-licensing/eos-platform-licensing) distinguish perpetual per-system EOS from CloudVision subscriptions. [FY2025 service](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2026/Arista-Networks-Inc--Reports-Fourth-Quarter-and-Year-End-2025-Financial-Results/default.aspx) earned 81.9% gross margin but accounted for 15.9% of sales versus 16.0% in FY2024. That category includes support. We lack standalone renewal economics for EOS. Cisco also sells software. No additional subscription multiple.
- **Share.** From [IDC Q4 2025](https://www.idc.com/resource-center/blog/ethernet-switch-market-size-and-growth-datacenter-segment-surges-60-in-q4-as-ai-workloads-expand/) to [Q3 2026](https://www.idc.com/resource-center/blog/ethernet-switch-market-surges-51-4-to-22-3b-in-3q26-as-ai-infrastructure-demand-drives-record-datacenter-spending/), total Ethernet switching revenue share rose from 12.6% to 13.9% while data center share slipped from 19.0% to 18.5%, ahead of Cisco at 17.6% and behind NVIDIA at 20.3%. Faster data center growth lifts the blended share. Dell’Oro’s narrower AI back-end gains support the explicit runway. Neither comparison establishes permanent outgrowth. Concentrated buyers can switch suppliers or adopt white boxes.
- **Capital.** Compare the last two common fiscal years (December and July ends differ). Use standardized [Arista balances](https://stockanalysis.com/stocks/anet/financials/balance-sheet/) and [income](https://stockanalysis.com/stocks/anet/financials/) alongside [Cisco balances](https://stockanalysis.com/stocks/csco/financials/balance-sheet/) and operating income above. Exclude goodwill to avoid charging Cisco for past acquisition premiums. Keep wasting identifiable intangibles and expense R&D. Add back all current and long-term unearned revenue including deposits to avoid assuming that customers permanently fund expansion.

In USD millions, K = equity − net cash − goodwill + unearned revenue. Net debt is negative net cash. Use the sum of two annual averages as the denominator.

| Company |  K FY23 |  K FY24 |  K FY25 | Sum of averages | EBIT FY24 + FY25 | 79% × EBIT / capital |
| ------- | ------: | ------: | ------: | --------------: | ---------------: | -------------------: |
| Arista  | 3647.91 | 4374.50 | 6924.90 |        9660.905 |      2945 + 3856 |               55.61% |
| Cisco   |   14486 |   28911 |   29456 |           50882 |    13219 + 12516 |               39.96% |

A three-year R&D asset (current spending plus two thirds of last year's and one third of the prior year's) yields 44.16% versus 27.63% after adding average assets to K and the change in assets to EBIT. FY2021–25 spending was 587/728/855/997/1237 and 6549/6774/7551/7983/9300 respectively, rounded. See Arista [2022](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2023/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2022-Financial-Results/default.aspx), [2024](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2025/Arista-Networks-Inc.-Reports-Fourth-Quarter-and-Year-End-2024-Financial-Results/) and 2025 above, Cisco [2022](https://www.cisco.com/c/dam/en_us/about/annual-report/cisco-annual-report-2022.pdf#page=80), [2024](https://www.cisco.com/c/dam/en_us/about/annual-report/2024-cisco-full-annual-report.pdf#page=62) and 2026 above. Conversely, excluding other intangibles too reduces the denominators by 250.785 and 16715.5. Returns then reach 57.10% and 59.50%. Acquisition accounting can explain the entire advantage.

Use Arista turnover (7003 + 9006) / 9660.905 = 1.657× times each FY2033 operating margin times 79% as a proxy for the return R on mature reinvestment. Hold Cisco at 39.96%. Cisco's median 15.63× implies 3.6% + 0.79 × 1.036 × (1 − 0.036 / R Cisco) / 15.63 = 8.3646% under the constant-growth model. This comparison rate embeds peer pricing. Use the independent 9.0696% mature rate for Arista. Mature EV/NOPAT = (1 + g) × (1 − g / R) / (0.090696 − g). Lower reinvestment needs alone cannot offset the difference in required returns.

| Case | Mature R | EV/EBIT | Mature EV/NOPAT |
| ---- | -------: | ------: | --------------: |
| Bull |   58.41% |  14.041 |          17.774 |
| Base |   57.03% |  14.019 |          17.745 |
| Bear |   44.51% |  13.526 |          17.122 |

These are average-capital proxies for incremental returns. Sustained inventory growth or slower acceptance can break the assumption. At the base margin the advantage disappears below 1.16× turnover. Recheck after each refresh cycle.

**Cash and dilution.** [Arista's September 2026 balance sheet](https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2026/Arista-Networks-Inc--Reports-Third-Quarter-2026-Financial-Results/) lists $2.2881B cash and $12.0709B marketable securities with no separate borrowings line. The model assumes zero financial debt and treats operating leases as operating costs. Start at the §4 FY2026 estimate of $15.8B, retain annual FCF including earned interest through the sale and subtract any financial debt. No separate subtraction for operating liabilities already reflected in working capital. Full cash availability is an assumption. Test 75% accessibility below.

Let N be operating profit × 79% per diluted share and F be FCF less 3.1% × opening liquidity × 79%, divided by that year's diluted shares. Through FY2033 use the operating tables. Thereafter hold shares flat, compound N at §4 growth and let F = N × (1 − growth / incremental return). Use 130% through FY2043 and the mature returns above from FY2044. SBC remains expensed. No additional pre-sale distribution is assumed.

1. For an exit at t, start the discount factor at one. Divide it by 1 + r(y) each year from t+1 through FY2053. Multiply each annual F by its own cumulative factor and sum.
2. Compute the FY2053 continuation as FY2053 N times the mature EV/NOPAT above. This starts with FY2054 operating FCF. Discount it using the FY2053 factor. There is no intermediate resale or separate growth premium.
3. Add net cash per share at t once. Divide by total EPS including interest only to encode the equivalent trailing P/E. The dashboard stores five decimals. Recompute after any operating revision.

Each row below is per share at the sale date. Flow PV covers 24, 23, 22 or 20 annual payments. Tail PV covers FY2054 onward. Components use unrounded inputs.

| Exit | Case | Flow PV | Tail PV | Operations | Net cash | Equity | Equity P/E |
| ---- | ---- | ------: | ------: | ---------: | -------: | -----: | ---------: |
| 2029 | Bull |  231.79 |  137.53 |     369.33 |    35.98 | 405.31 |      42.43 |
| 2029 | Base |  161.39 |   80.87 |     242.26 |    32.75 | 275.01 |      32.63 |
| 2029 | Bear |   47.64 |   17.82 |      65.45 |    25.26 |  90.71 |      19.89 |
| 2030 | Bull |  247.51 |  153.63 |     401.14 |    48.14 | 449.28 |      37.71 |
| 2030 | Base |  170.78 |   90.33 |     261.12 |    42.87 | 303.99 |      30.01 |
| 2030 | Bear |   49.12 |   19.90 |      69.03 |    29.77 |  98.80 |      20.35 |
| 2031 | Bull |  262.51 |  171.21 |     433.72 |    62.45 | 496.17 |      35.30 |
| 2031 | Base |  179.28 |  100.67 |     279.95 |    54.74 | 334.68 |      28.73 |
| 2031 | Bear |   50.50 |   22.18 |      72.68 |    34.52 | 107.20 |      20.88 |
| 2033 | Bull |  289.65 |  211.12 |     500.77 |    97.53 | 598.30 |      32.25 |
| 2033 | Base |  193.74 |  124.13 |     317.87 |    83.06 | 400.93 |      27.64 |
| 2033 | Bear |   52.82 |   27.35 |      80.17 |    44.74 | 124.91 |      21.91 |

**FY2033 base example.** Twenty annual flows contribute $193.74 and the FY2054 onward perpetuity adds $124.13, or 39.1% of operations. Add $83.06 cash to $317.87 for $400.93 on $14.508 EPS, or 27.64×. FY2029 bull at 42.43× is above the matched pre-AI 90th percentile. FY2033 base is slightly below the historical lower quartile of 28.76×. Sustained share gains could still outrun the fade.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 2–4% of portfolio.
    - Discretionary risk cap: 10–15% (well above the model).
    - Hard constraint: 25% (`position.constraints.maxWeight` in the JSON; `core_compounder` tier + `10%` single-name bear NAV-loss budget).
    - Model-justified max: live `derived.kelly.scaledKelly`, not a fixed percentage.

- Entry / add rules:
    - Add or overweight when:
        - Expected 5-year CAGR ≥ 12–15%.
        - Price trades well below base-case fair value (e.g., < ~100) without thesis-kill evidence.
        - New information shifts probability toward Bull (big AI wins, Ethernet wins vs NVDA/IB).

- Trim / exit rules:
    - Trim when:
        - Expected 5-year CAGR drops near/below benchmark due to price run-up.
        - Price trades far above bull-case value without fundamentals catching up.
        - Position drifts above risk cap (15%).
    - Exit or major downsize when:
        - Thesis-kill triggers: structural share loss, margin collapse, structural AI/Ethernet disappointments.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Large-cap, ample daily volume.
    - Easy to move several % of portfolio with low market impact.

- Execution notes:
    - Stagger entries across volatility events (earnings, macro).
    - Use pullbacks during AI/tech sentiment scares to add, if thesis intact.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - AI networking revenue and growth.
    - Port mix (100G vs 400G vs 800G+).
    - Campus and enterprise revenue growth, notable logos.
    - Customer concentration (MSFT/META share).

- Financials:
    - Revenue growth by segment where disclosed.
    - Gross and operating margin trends.
    - FCF and cash balance.
    - R&D and S&M as % of revenue.

- Qualitative:
    - Cloud titan commentary on networking architectures.
    - NVDA, Cisco, ODM announcements on AI networking.
    - EOS/CloudVision feature roadmap, routing/SD-WAN/security expansions.
    - Management and board changes, capital allocation moves.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - AI networking beat-and-raise pattern.
    - Large AI fabric wins, especially with non-NVDA accelerators.
    - Evidence of Ethernet clearly beating InfiniBand for large clusters.
    - Campus growth >25–30% with marquee deployments.

- Signals toward Bear:
    - Material slowdown in hyperscaler orders.
    - NVDA/ODM share growing faster than Arista’s in AI/DC switching.
    - Step-down and persistence in gross margin.
    - Clear hyperscaler pivot to in-house or white-box.

- Signals we remain in Base:
    - Arista hitting guidance with moderate beats.
    - Healthy but not explosive AI share; active but not dominant competition.
    - Double-digit but not hyper growth in campus.
    - Margins stable within a narrow range.

---

## 8. Evidence Log & Updates

Append-only log of new information and how it affects Bull/Base/Bear.
Machine-readable records: `data/analysis/ANET.evidence.jsonl`.

### 8.1 Consolidated bear evidence (folded from retired `ANET-bear-evidence.md`)

- **2026-10-28 – First red-team pass** (source: `docs/research/tickers/anet-deep-research-2026-10.md`, multi-agent red-team subagent + independent confirm pass, 12/12 claims verified; ranked by thesis-killing potential):
    1. **Position sizing vs. own model:** Expected CAGR ~8.0% vs 12% hurdle; fair value $100–130 vs price ~$177; scaled Kelly ~3% vs ~26% actual weight (~9–13× model-justified size). October drawdown (−18% from 2026-10-09 high of $216.74, below 50-day average) attributed to AI-infrastructure-financing fears (risk carried at 0.1 the week before). Falsifier: Q3 print (2026-11-03) below ~$3.3B guide or GAAP GM below 62% (`anet-q3-fy26-print` / `anet-fy26-gm-guide`).
    2. **Spectrum-X IS Ethernet:** NVIDIA Spectrum-X Ethernet grew 2.6× YoY (CFO Kress, NVDA Q2 FY27 call, 2026-08-26, primary transcript). NVIDIA networking was ~$31B in FY2026 (>3× Arista's total revenue; Ethernet alone >$10B annualized as of Nov 2025). NVLink Fusion opened to third-party XPUs (incl. AWS Trainium); Meta/Microsoft/Oracle named as Spectrum-X adopters. Falsifier: Dell'Oro/IDC 2026 share showing Spectrum-X ahead of EtherLink in AI back-end builds; a named neocloud standardizing end-to-end on Spectrum-X.
    3. **Live margin erosion:** GAAP GM 62.9% in Q2'26 vs 65.2% YoY (non-GAAP 63.4% vs 65.6%) on large-customer discount mix; FY guide 62–64% includes memory/silicon cost inflation (10-Q escalated supply-risk language from memory-only to memory and silicon with pass-through timing mismatches). Driver build holds 39% net margin flat to 2030. Steelman: non-GAAP op-margin target was raised to 48–49% (opex leverage offsetting GM pressure so far).
    4. **Rising concentration with exit ramps:** Top-2 = 42% of FY2025 revenue, up from 35% (`anet-top2-cust-conc-fy25` resolved FALSE). Meta extended Broadcom custom silicon through 2029 (multi-GW); Microsoft SONiC added 800GbE; white-box growing ~18.5% CAGR (Quanta/Celestica ToR). Steelman: concentration rose because anchors grew fastest; custom accelerators still need merchant-silicon Ethernet fabrics. Falsifier: FY2026 10-K top-2 ≥45% or no third ≥10% customer (`anet-third-10pct-customer-fy26`).
    5. **Acceptance clauses + 3× purchase commitments (bullwhip):** Product deferrals +$600M QoQ on customer acceptance clauses; ~$9.7B purchase commitments (~3× YoY, memory secured into 2027). The $12.6B guide is a supply-delivery forecast, not booked demand. Falsifier: deferred-revenue growth stalls/reverses while inventory/commitments climb; acceptance-timing miss.
    6. **Unaudited AI IR constructs:** Arista never discloses AI revenue in SEC filings; the ≥$3.5B AI-fabrics goal exists only in earnings calls. $45B 2030 TAM is secondary-sourced; $15–20B scale-across TAM is management's figure. Falsifier: FY2026 call reports AI fabrics <$3.5B or drops the goal (`anet-ai-fabrics-fy26`).
    7. **Credit-financed AI capex cycle:** AI-related debt issuance forecast to roughly double to ~$570B in 2026; OpenAI credit deterioration and capex-freeze signals hit Oracle hard in 2026. At ~35× forward earnings with 42% two-customer concentration and $9.7B locked supply, Arista is high-beta to AI credit. Falsifier: any top-4 hyperscaler guides 2027 capex flat/down (Jan–Feb 2027 calls) or widening neocloud credit spreads; kills bear if all four guide double-digit 2027 capex growth with named Ethernet expansions.
- **2026-11-04 – Q3 FY2026 reconciliation** (source: `docs/research/tickers/anet-q3-2026-deep-research.md`, SEC Exhibit 99.1, official decks/webcast captions, independent confirm pass):
    - **Near-term bear branch failed:** Revenue $3,657.6M beat ~$3.3B guide by 10.8%; GAAP/non-GAAP GM 63.6%/64.0%; FY2026 guide ~$13.3B, FY2027 opened at ~$18.5B (`anet-q3-fy26-print` resolved TRUE).
    - **Bullwhip watch triggered, bear not confirmed:** Inventory +26.6% QoQ to $3,209.8M and purchase commitments +17.5% to $11.4B while deferred revenue slipped 0.4% to $6,839.5M (still +27.3% vs FY2025 year-end; no acceptance miss).
    - **Margin pressure persists:** GM recovered sequentially but remained down YoY (Q3'25 GAAP/non-GAAP 64.6%/65.2%); FY2027 non-GAAP GM guide stays 62–64%.
    - **Concentration unresolved:** Management expects 3–4 10% customers conditional on shipments through Dec 31; wait for FY2026 10-K.
    - **AI evidence strengthened without proving share:** FY2027 targets ~$7B AI fabrics and ~$2B campus; scale-up has no material FY2027 revenue (2028+); independent EtherLink vs Spectrum-X share evidence remains absent.
    - **Capital-return assumption falsified:** Zero 9M repurchases; replaced 1–2%/yr share shrink with approximately flat diluted shares.
    - **Scenario response:** Retained 0.35/0.50/0.15 at the time; escalate bear toward 0.25 only on another product-deferral decline plus rising inventory/commitments, acceptance miss/reserve, FY2027 guide cut, or confirmed hyperscaler share loss.
- **Process notes (as of 2026-10-28):** The former `ANET-bear-evidence.md` was an empty stub until 2026-10-28 (predating red-team review, 0.10 bear weight was an assertion rather than evidence-weighted); prediction track record at that time was 0-for-2 resolved, both bear-direction.

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-25 – Discount-rate recalibration and historical comparison

Keep explicit annual flows unchanged, including reinvestment and the FY2054 perpetuity. Retain 20/60/20, 6.5% benchmark, 12% hurdle, 0.35 Kelly scale and the config snapshot of $235.20. Q3 liquidity of $14.359B divided by snapshot equity using 1.277B shares gives 4.78%. At the separate $234.54 daily close, seven-year CAGR and scaled Kelly are 7.34% and 1.52%. Use the snapshot for comparability. Prior refers to the local explicit model. Published refers to 0d9a862b.

| Years | Published fair | Prior fair | Flat 10% | Revised fair | Expected exit | CAGR prior → revised | Full Kelly | Scaled Kelly | Entry at 12% |
| ----: | -------------: | ---------: | -------: | -----------: | ------------: | -------------------: | ---------: | -----------: | -----------: |
|     3 |        $275.29 |    $185.97 |  $208.90 |      $218.73 |       $264.21 |       −1.52% → 3.95% |         0% |           0% |      $188.06 |
|     4 |        $277.10 |    $193.68 |  $213.76 |      $226.98 |       $292.01 |        1.45% → 5.56% |         0% |           0% |      $185.58 |
|     5 |        $278.78 |    $200.99 |  $218.34 |      $234.65 |       $321.48 |        3.20% → 6.45% |      1.56% |        0.54% |      $182.42 |
|     7 |        $281.70 |    $214.13 |  $226.55 |      $247.88 |       $385.20 |        5.08% → 7.30% |      4.23% |        1.48% |      $174.24 |

CAGR annualizes expected wealth. Kelly consumes scenario CAGRs averaging 1.75%, 3.59%, 4.70% and 5.88%. Only the last two exceed 4% cash. With zero eligible calibration pairs the probabilities remain judgments. The previous explicit model gave zero Kelly throughout.

**Rate risk.** A parallel 35 bp increase almost removes the seven-year premium to spot. Discounting the weighted unlevered flows directly from FY2026, including $15.8B initial cash, solves to a constant 8.99% at spot. This reverse DCF differs from discounting future sale prices at the portfolio benchmark. The 8.36% Cisco comparison uses a historical median multiple. Neither implied rate sets the curve.

The [CBO ten-year yield outlook](https://www.cbo.gov/publication/62809) averages 4.3% over 2026–36. [Ten-year](https://fred.stlouisfed.org/series/DGS10) and [twenty-year](https://fred.stlouisfed.org/series/DGS20) Treasury yields on December 22 were 5.02% and 5.44%. These par yields cannot identify expected future short rates. They challenge the historical low-rate endpoint. At 4.3% mature Treasury and unchanged 5.158% mature ERP, seven-year fair falls to $204.61. Pair 4.3% with 4.62% instead for $222.68. Holding both December 1 inputs fixed gives $205.04. A twenty-year transition gives $240.52. Using weekly starting beta gives $245.91. A ±100 bp shift yields $214.95 to $295.87.

Crediting only 75% of cash gives $235.28. A 13× bear exit cuts seven-year fair to $241.34 and scaled Kelly to 0.44%. Even the standard bear assumes continued growth. Bear NAV losses at 31.2% exposure reach 19.17/18.09/16.98/14.63%. At the 25% cap they remain 15.36/14.50/13.61/11.72% versus a 10% budget. No trade, exception or policy change.

#### 2026-12-25 – Annual cash flows through FY2053

Hold operating paths, 20/60/20 probabilities and the December 24 config snapshot of $235.20 fixed. Q3 liquidity of $14.359B divided by ($235.20 × 1.277B FY2026 diluted shares) gives a 4.78% cash fraction. Daily history ends at $234.54. The feed difference remains unresolved. That alternative gives 5.12% seven-year CAGR and the same zero Kelly across horizons.

The first change replaces the relative growth shortcut with annual cash flows at the old 10% for five years and 8.3646% thereafter. The next column isolates a constant 10%. The new valuation uses the §5.2 calendar rates. The discount rate accounts for most of the reduction.

| Years | Prior fair | Old rates, explicit | Flat 10% | New fair | Expected exit | CAGR before → after | Scaled Kelly before → after | Entry at 12% |
| ----: | ---------: | ------------------: | -------: | -------: | ------------: | ------------------: | --------------------------: | -----------: |
|     3 |    $275.29 |             $264.52 |  $208.90 |  $185.97 |       $224.65 |     12.24% → −1.52% |                  4.53% → 0% |      $159.90 |
|     4 |    $277.10 |             $268.07 |  $213.76 |  $193.68 |       $249.17 |      10.96% → 1.45% |                  3.75% → 0% |      $158.35 |
|     5 |    $278.78 |             $271.35 |  $218.34 |  $200.99 |       $275.37 |      10.18% → 3.20% |                  3.37% → 0% |      $156.25 |
|     7 |    $281.70 |             $276.97 |  $226.55 |  $214.13 |       $332.76 |       9.28% → 5.08% |                  2.98% → 0% |      $150.52 |

CAGR annualizes expected exit wealth. GH-7 instead consumes scenario CAGRs whose weighted means are −3.45%, −0.30%, 1.62% and 3.77%. All fall below the 4% cash rate. Both full and 0.35-scaled long-only Kelly are zero. No eligible calibration outcomes support changing the probabilities.

Seven-year fair reaches $246.99 at 100 bp lower rates (7.25% CAGR and 1.44% scaled Kelly), or $190.28 at 100 bp higher rates. A 3.55% normalized ERP gives $257.35. Using mature betas of 0.89 and 1.32 gives $241.77 and $192.90. Convergence in FY2033 or FY2053 gives $225.29 or $201.05. Holding beta at 1.77 gives $163.57. Terminal growth of 3% or 4% across paths gives $209.72 or $217.61. Crediting only 75% of liquidity gives $201.54. A 13× bear exit gives $209.17.

At 31.2% exposure bear NAV losses are 20.43/19.45/18.43/16.26%. At the 25% cap they remain 16.37/15.59/14.77/13.03%, all above the 10% budget plus two points of tolerance. Bear still assumes positive growth and accessible cash. No trade or human limit change.

#### 2026-12-25 – Organic growth and calendar duration

Retain the December 24 price of $235.20, FY2027–33 operations, 20/60/20 weights and risk policy. The old rolling cutoff discarded modeled earnings growth after year ten for earlier sellers. The middle column restores the calendar through FY2043 and updates mature assumptions, with immediate convergence thereafter. The final value includes the extra renewal intervals. Discount expected exits at 6.5% for fair value. CAGR annualizes expected exit proceeds. Scale full Kelly by 0.35.

| Years | Prior fair | Through FY43 | New fair | Expected exit | CAGR before → after | Full Kelly | Scaled before → after | DCF fair | Entry at 12% |
| ----: | ---------: | -----------: | -------: | ------------: | ------------------: | ---------: | --------------------: | -------: | -----------: |
|     3 |    $240.38 |      $261.62 |  $275.29 |       $332.53 |      7.28% → 12.24% |     12.94% |         0.95% → 4.53% |  $208.90 |      $236.69 |
|     4 |    $247.29 |      $263.20 |  $277.10 |       $356.48 |      7.84% → 10.96% |     10.72% |         1.57% → 3.75% |  $213.76 |      $226.55 |
|     5 |    $254.20 |      $264.64 |  $278.78 |       $381.96 |      8.17% → 10.18% |      9.62% |         1.98% → 3.37% |  $218.34 |      $216.73 |
|     7 |    $267.95 |      $267.05 |  $281.70 |       $437.75 |       8.50% → 9.28% |      8.51% |         2.47% → 2.98% |  $226.55 |      $198.02 |

Only the three-year estimate clears 12%, and only narrowly. Replacing the relative growth rule for years six to ten with the same cash-flow recursion as later years gives fair values of $264.52/$268.07/$271.35/$276.97 and CAGRs of 10.75/10.04/9.59/9.02%. No horizon then clears 12%. The earlier exit depends most on the market recognizing distant earnings.

Seven-year fair is $265.81/$295.02 at 3%/4% terminal growth for all Arista paths holding peer pricing and intermediate growth fixed. Another halving interval for both winning paths gives $285.57. Raising the peer-implied return for continuation by 25 bp gives $271.79. Equal mature reinvestment returns with Cisco give $275.47. Crediting 75% of cash gives $269.10. A 13× bear exit gives $273.98 and 1.75% scaled Kelly. Permanent impairment could be worse.

Bear NAV losses are 17.49/16.54/15.54/13.42% at 31.2% exposure, still 14.02/13.25/12.46/10.75% at the 25% cap against a 10% budget. Zero eligible resolutions leave the probabilities judgmental. No trade or policy change.

#### 2026-12-25 – Mature reinvestment premium

At the same December 24 snapshot of $235.20, change only the mature pricing bridge in §5.2 and align the perpetual DCF return assumptions. Keep operating paths, 20/60/20 weights, treasury treatment and human limits. Zero eligible calibration outcomes leave probabilities judgmental. Fair discounts expected proceeds at 6.5%. CAGR annualizes the probability-weighted exit value relative to the snapshot price. Kelly uses the repository's 0.35 scale.

| Years | Fair before → after | Expected exit | CAGR before → after | Full Kelly | Scaled before → after | DCF fair | Entry at 12% |
| ----: | ------------------: | ------------: | ------------------: | ---------: | --------------------: | -------: | -----------: |
|     3 |   $235.45 → $240.38 |       $290.37 |       6.54% → 7.28% |      2.71% |         0.41% → 0.95% |  $201.08 |      $206.68 |
|     4 |   $242.35 → $247.29 |       $318.13 |       7.30% → 7.84% |      4.49% |         1.17% → 1.57% |  $205.68 |      $202.18 |
|     5 |   $249.24 → $254.20 |       $348.28 |       7.74% → 8.17% |      5.66% |         1.67% → 1.98% |  $210.00 |      $197.63 |
|     7 |   $262.94 → $267.95 |       $416.39 |       8.21% → 8.50% |      7.06% |         2.26% → 2.47% |  $217.65 |      $188.35 |

Seven-year fair is $262.68 excluding identifiable intangibles too and $313.33 retaining goodwill. The latter burdens Cisco disproportionately. Adding 25 bp to Arista's implied mature capitalization spread (79% × 1.035 × Cisco payout / 15.63) reduces fair to $258.88. A flat 20× mature EBIT would give $312.46 but needs a lower required return or faster perpetual growth. Even zero reinvestment at matched risk and growth supports only 17.13×. The premium is fragile.

Shortening the second growth window to three years gives $256.80. Removing it gives $241.47. Crediting 75% of liquidity gives $255.35. A 13× bear equity exit gives $260.01 and 1.23% scaled Kelly. Neither stress includes permanent earnings impairment. The standard bear implies NAV losses of 17.37/16.40/15.38/13.19% at 31.2% exposure, or 13.92/13.14/12.32/10.57% at the 25% cap. All exceed the 10% budget. No trade or limit change.

#### 2026-12-25 – Common five-year operating valuation

Reprice all three paths under §5.2. Supersede the previous asymmetric exits in the next log entry. The operating builds from the bull review, 20/60/20 probabilities, seven-year dashboard horizon and human limits are unchanged. The live quote refresh failed. Compare both revisions on the verified December 24 analysis snapshot of $235.20. Prior values use the same annual estimates.

| Years |  Prior → new fair | Expected exit | Entry at 12% | Prior → new CAGR | Geometric CAGR | Full Kelly | Prior → new scaled Kelly |
| ----: | ----------------: | ------------: | -----------: | ---------------: | -------------: | ---------: | -----------------------: |
|     3 | $235.25 → $235.45 |       $284.42 |      $202.44 |     6.51 → 6.54% |          3.30% |      1.17% |             0.56 → 0.41% |
|     4 | $257.54 → $242.35 |       $311.77 |      $198.14 |     8.94 → 7.30% |          4.74% |      3.34% |             2.51 → 1.17% |
|     5 | $271.47 → $249.24 |       $341.48 |      $193.76 |     9.60 → 7.74% |          5.60% |      4.77% |             3.11 → 1.67% |
|     7 | $282.82 → $262.94 |       $408.60 |      $184.83 |     9.34 → 8.21% |          6.54% |      6.45% |             3.10 → 2.26% |

Annualize expected exit wealth. Geometric CAGR uses weighted log returns. Discount expected exits at 6.5% for fair value. Run GH-7 separately on each distribution using 60.19% volatility, 4% risk-free and 0.35 scaling. Alternative horizons are mutually exclusive. The seven-year case leads on expected CAGR but only narrowly beats 6.5% geometrically. All four miss 12%. The three-year mean is nearly unchanged while weaker bear proceeds reduce Kelly.

| Years | DCF fair | Three years of durability after resale | 75% of net cash | Peer P25–P75 fair | FY24 reported basis | Base P/E needed for 12% |
| ----: | -------: | -------------------------------------: | --------------: | ----------------: | ------------------: | ----------------------: |
|     3 |  $201.81 |                                $220.19 |         $228.85 |    $202.97–316.67 |             $250.36 |                  44.70× |
|     4 |  $206.44 |                                $231.71 |         $234.32 |    $209.77–323.79 |             $257.29 |                  42.02× |
|     5 |  $210.78 |                                $238.54 |         $239.71 |    $216.57–330.91 |             $264.22 |                  41.28× |
|     7 |  $218.49 |                                $252.11 |         $250.34 |    $230.08–345.09 |             $278.01 |                  42.32× |

Vary one assumption at a time. The duration test uses only years six through eight for the relative growth factor. The peer range uses 12.73× and 22.88× EBIT across every case. The reported basis substitutes 16.96×. At seven years immediate convergence at resale yields $237.21, compared with $262.94 if competitive differences persist for the full following cycle. The dominant uncertainty is the operating multiple available at resale. No resolved paired forecasts establish its accuracy.

The bear implies 17.46/16.48/15.46/13.28% losses of NAV at 31.2% exposure, versus 13.99/13.21/12.39/10.64% at the unchanged 25% cap. All exceed the 10% budget. A 13× bear equity exit cuts seven-year fair value to $255.09 and scaled Kelly to 1.03%. This stress overrides the full bear equity value, so cash is not added again. No trade.

#### 2026-12-25 – Bull earnings and duration review

At the same December 24 snapshot of $235.20, replace the constant 35× bull exit with the relative five-year calculation in §5.2. A live refresh failed. Retain verified history. Only the bull operating path, its pricing and associated checkpoints change. Simultaneous adoption, share gains and pricing remain necessary for the 20% tail. Design access was already known. No volume disclosure warrants changing 20/60/20 probabilities or narrowing uncertainty. The base and bear retain the previous market assumptions.

FY2033 bull sales rise from $55B to $62B, operating margin falls from 45.5% to 44.62%, EPS rises from $16.92 to $18.55 and FCF from $22.89B to $25.12B. FY2029 bull EPS falls from $9.71 to $9.55 despite higher sales. Use the annual build for earlier exits. The dashboard's fitted FY2027–33 growth rates smooth the intervening years.

| Years |  Prior → new fair | Expected exit | 12% entry | Prior → new expected CAGR | Geometric CAGR | Full Kelly | Prior → new scaled Kelly |
| ----: | ----------------: | ------------: | --------: | ------------------------: | -------------: | ---------: | -----------------------: |
|     3 | $225.09 → $235.25 |       $284.17 |   $202.27 |              4.95 → 6.51% |          3.62% |      1.59% |             0.00 → 0.56% |
|     4 | $245.57 → $257.54 |       $331.32 |   $210.56 |              7.65 → 8.94% |          6.37% |      7.16% |             1.66 → 2.51% |
|     5 | $258.86 → $271.47 |       $371.94 |   $211.05 |              8.56 → 9.60% |          7.31% |      8.89% |             2.45 → 3.11% |
|     7 | $273.07 → $282.82 |       $439.50 |   $198.81 |              8.80 → 9.34% |          7.53% |      8.86% |             2.77 → 3.10% |

Discount expected wealth at 6.5% for fair value. Size each alternative separately with GH-7 at 60.19% volatility, 4% risk-free rate and 0.35 multiplier. These are raw outputs. The configured maxKellyWeight remains 3% and the reported scaled weights can exceed it. Five years leads in expected wealth CAGR and hurdle entry. Seven leads in geometric CAGR. All four miss the 12% hurdle.

| Years | Updated earnings at 35× bull, fair | Three-year premium, bull P/E | Three-year premium, expected CAGR | DCF fair | DCF CAGR | Base P/E needed for 12% |
| ----: | ---------------------------------: | ---------------------------: | --------------------------------: | -------: | -------: | ----------------------: |
|     3 |                            $224.18 |                          39× |                             5.79% |  $201.81 |    1.20% |                  45.15× |
|     4 |                            $248.28 |                          38× |                             8.55% |  $206.44 |    3.08% |                  41.38× |
|     5 |                            $263.26 |                          37× |                             9.27% |  $210.78 |    4.19% |                  40.09× |
|     7 |                            $280.43 |                          34× |                             9.08% |  $218.49 |    5.38% |                  41.24× |

The early valuation improvement depends on premium pricing. At seven years $7.36 of the $9.75 increase comes from earnings alone. Removing excess post-FY2033 growth lowers seven-year fair value to $273.27. The DCF cross-check declines because the slower maturity assumptions reduce terminal value. At five years, lowering all three P/Es by five turns cuts fair value to $231.95 and scaled Kelly to 0.25%.

No trade. Exposure of 31.2% exceeds the unchanged 25% cap. The unchanged seven-year bear at 24× implies a 13.1% NAV loss, or 10.5% even at the cap, above the 10% budget. At a 13× bear exit, seven-year fair value is $274.75 and scaled Kelly 1.83%. See the preceding review below for the full bear comparison.

#### 2026-12-25 – Quarterly exit repricing

At the unchanged December 24 analysis snapshot of $235.20, replace equal weights on seven historical closes and DCF with the quarterly growth rule in §4–5. A live refresh failed. Retain the verified price series. Use identical operating paths, 20/60/20 probabilities, 6.5% benchmark, 12% hurdle and seven-year dashboard default. The FY2033 fitted dashboard and annual calculation both round to $273.07 fair value.

| Years | Prior fair | Revised fair | Expected exit | 12% entry | Prior → revised CAGR | Geometric CAGR | Full Kelly | Prior → scaled Kelly |
| ----: | ---------: | -----------: | ------------: | --------: | -------------------: | -------------: | ---------: | -------------------: |
|     3 |    $224.84 |      $225.09 |       $271.89 |   $193.53 |         4.91 → 4.95% |          2.48% |      0.00% |         0.00 → 0.00% |
|     4 |    $241.18 |      $245.57 |       $315.92 |   $200.77 |         7.17 → 7.65% |          5.43% |      4.75% |         0.81 → 1.66% |
|     5 |    $252.50 |      $258.86 |       $354.67 |   $201.25 |         8.02 → 8.56% |          6.57% |      6.99% |         1.61 → 2.45% |
|     7 |    $272.26 |      $273.07 |       $424.34 |   $191.95 |         8.75 → 8.80% |          7.16% |      7.92% |         2.44 → 2.77% |

Annualize probability-weighted exit wealth. Separately exponentiate weighted log returns for geometric CAGR. Kelly uses GH-7, 60.19% volatility, 4% risk-free rate and a 0.35 multiplier. Each row is a separate alternative. The spread narrows as the bull already earns more by exit and the bear retains a profitable installed base. Five years offers the highest hurdle entry. Seven years adds only 0.24 percentage points of expected CAGR over five.

| Years | DCF fair | DCF CAGR | All exits −5 turns, fair | Bear 13×, fair | Base P/E needed for 12% |
| ----: | -------: | -------: | -----------------------: | -------------: | ----------------------: |
|     3 |  $205.38 |    1.79% |                  $192.34 |        $216.78 |                  47.58× |
|     4 |  $210.11 |    3.54% |                  $209.30 |        $237.27 |                  43.91× |
|     5 |  $214.57 |    4.56% |                  $219.98 |        $250.62 |                  42.56× |
|     7 |  $222.56 |    5.66% |                  $230.50 |        $265.00 |                  42.98× |

The DCF row uses unrounded scenario multiples from annual cash flows. The earlier 5.88% DCF estimate below is superseded. A 47.1× base exit (recent P25, holding the tails fixed for sensitivity only) yields 13.07% at seven years. That exceeds the pre-AI matched P75 of 38.75×. Verify repeat deployments, guidance and margin retention before assuming that rerating.

At 31.2% exposure, bear exits of $109.46/$116.52/$123.20/$136.81 imply 16.7/15.7/14.9/13.1% losses of NAV. At seven years, 24/21/13× on $5.70 implies losses of 13.1/15.3/21.4% at current exposure and 10.5/12.3/17.1% at the 25% cap. All exceed the 10% budget. At 13× scaled Kelly drops to 1.50%. No trade or policy change.

#### 2026-12-25 – Alternative exit dates

Use the December 24 analysis snapshot of $235.20. A live quote refresh failed. The prior PR’s $231.80 produced 8.98% expected CAGR and 2.62% scaled Kelly for seven years. At the updated quote the same investment case yields 8.75% and 2.44%. The separate fund snapshot at $234.605 gives 8.79% and 2.47%. FY2033 annual EPS versus the dashboard's fitted growth rates explains the one-cent fair value difference ($272.26 versus $272.27).

For each row, weight the three terminal prices at 20/60/20%, then annualize the expected wealth multiple. Geometric CAGR uses weighted log returns. Discount expected terminal wealth at 6.5% for fair value and 12% for the hurdle entry. Apply repository GH-7 Kelly independently to the three annualized returns with 60.19% volatility, a 4% risk-free rate and 0.35 sizing multiplier. These alternative allocations are mutually exclusive.

| Years | Expected exit ($) | Fair ($) | Hurdle ($) | Expected CAGR | Geometric CAGR | Full Kelly | Scaled Kelly |
| ----: | ----------------: | -------: | ---------: | ------------: | -------------: | ---------: | -----------: |
|     3 |            271.59 |   224.84 |     193.31 |         4.91% |          1.34% |      0.00% |        0.00% |
|     4 |            310.27 |   241.18 |     197.18 |         7.17% |          4.16% |      2.33% |        0.81% |
|     5 |            345.94 |   252.50 |     196.30 |         8.02% |          5.40% |      4.59% |        1.61% |
|     7 |            423.09 |   272.26 |     191.39 |         8.75% |          6.68% |      6.97% |        2.44% |

With the FY2033 multiples held fixed on the annual EPS paths, fair values are $207.03, $230.04, $247.43 and $272.26. Giving credit for the remaining runway helps the shortest exit most. Using only cash-backed multiples yields $205.38, $210.11, $214.57 and $222.56. Cutting only the base multiple by five turns gives $203.90, $217.56, $226.99 and $244.25. Differences reflect the assumed sale date and discount rates. They are not independent estimates to average.

The three-year case misses the benchmark. Seven years produces the highest expected CAGR, but all four miss 12%. The four-year exit has the highest entry price compatible with that hurdle. Bear exit prices of $93.50, $99.53, $105.24 and $119.71 would cost roughly 19%, 18%, 17% and 15% of NAV at approximately 31% exposure, above the 10% budget. Exposure also exceeds the unchanged 25% cap. No trade.

#### 2026-12-24 – Guidance and exit valuation review

- **Partnership review.** At cached $231.80, scale-out retention raises FY2033 revenue from $48.30B to $49.50B and EPS from $14.19 to $14.51. Fair value rises from $268.58 to $272.27, hurdle price from $188.80 to $191.39, expected CAGR from 8.76% to 8.98%, geometric CAGR from 6.71% to 6.91%, full Kelly from 7.00% to 7.49% and scaled Kelly from 2.45% to 2.62%. No new scale-up volumes, Google allocation, incremental margin premium or probability uplift. Retain 20/60/20 weights and 39.5/30.5/21× exits.
- With tails fixed, phase in relative changes to both Ethernet sales paths in equal steps over FY2028–30, then maintain through FY2033. A 20% market miss yields $260.14 fair and 8.27% CAGR. Scaling by 11/12 and 4/7 gives $261.53 and 8.35%. Scaling by 13/12 and 9/7 gives $280.65 and 9.45%. The previous 11% scale-out path alone, with unchanged scale-up, gives $268.58.
- Benchmark and hurdle require 23.3× and 40.8× respectively in base holding tails fixed. A historical-only 47/36.4/20.95× distribution gives roughly $322 and 11.60%. The operating DCF multiples alone give $223 and 5.88%. At 13× in bear, fair value falls to $266.40. Flat bear EPS at $4.04 and 13× lowers it to $263.62. The modeled $119.7 bear exit implies 15.0% NAV loss at 31% exposure and 12.1% at the unchanged 25% cap. A 10% budget alone implies about 20.7% exposure. No trade.

- The frozen fiscal comparison covered FY2026–30. The revised path corrects the rounded FY2026 baseline and uses service mix, explicit expenses and interest on retained liquidity. Each fiscal row maps to a scenario one year earlier than the automated comparison. This is a revision after benchmark disclosure. The original registration remains unchanged.
- FY2027 revenue exceeds the cached 28-analyst $18.74B mean by 3.9%. At 49% adjusted operating margin the EPS bridge gives $6.17 versus the vendor's $6.07 with unverified basis. The post-SBC model uses $5.67.
- [Public fiscal estimates](https://www.finanzen.net/schaetzungen/arista_networks) observed December 24 imply FY2026–29 FCF of $5.40/7.33/9.05/10.59B. Our estimates differ by roughly −5/−7/−2/+4% given WC and reinvestment. FY2030 FCF and contributor counts are absent. No verified consensus DCF. At 10%/3.5% the FY2026–30 proxy is $127.16 versus $99.65 historical and $125.10 sales-based. FY2027–31 gives $150.99 or $136.54 after removing after-tax interest and SBC and adding starting liquidity once. The frozen $232.18 quote requires 42.5% annual FCF/share growth under immediate maturity.

#### 2026-12-22 – Clean-sheet re-underwrite (Option A): 6-leg FY2031 drivers, `45x / 30x / 18x` exit P/Es, TTM FCF fix (`FAIR`, `10.05%` E[CAGR])

- What happened:
    - Executed the revised **Option A** clean-sheet re-underwrite (`"reanchor": true`), integrating verified pre-AI growth (`25.4%` rev / `39.4%` NI CAGR FY2016–FY2022; `25.9% / 38.8%` FY2016–FY2025), Jayshree Ullal's 4-year initial-guidance sandbagging track record (`FY23 +7.0%`, `FY24 +7.7%`, `FY25 +10.9%`, `FY26E +18.4%` rev beats), 10-year trailing P/E history (`~37–41x` median, `~27.6x` 2022 bear average), and the pipeline XBRL `q_fcf` period-mismatch fix (`xbrl_fundamentals.py` + `belief_gap.py`).
    - Direct SEC reconciliation from the [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000013/anet-20251231.htm) (`s_0012`) and [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) (`s_0002`, `s_0002_c17`, `s_0003_c06`; confirm pass **80%**): **TTM Q3'26 OCF `$5,239.3M`**, **CapEx `$221.9M`**, **FCF `$5,017.4M`** (**`105.6%`** of NI, **`$3.93/sh`**), **SBC `$512.5M`**, **SBC-adjusted FCF `$4,504.9M`** (**`$3.53/sh`**, **`94.8%`** of NI).
    - Rebuilt Base `drivers` to a 6-leg **FY2031** model (`horizonYears: 5.0`, §4.3.2a): `ai-scale-out` (`$7.87B`), `ai-scale-across` (`$5.04B`), `ai-scale-up-xpo` (`$3.00B`), `classic-dc` (`$11.44B`), `campus-security` (`$3.80B`), and `service` (`$3.70B`) = **`$34.850B`** revenue × **38.5%** net margin ÷ **1,285M** shares = **`$10.44` EPS**.
    - Refreshed synced valuation at static **$230.655** (vendor EPS **$3.84**, vol **60.2%**, horizon **7y**): **FAIR**, **E[CAGR] `10.05%`** (**Geo `5.34%`**), **`V_buy` `$204.00`**, **`V_fair` `$290.21`**, **Rec wt `1.7%` (`0.35×K` `1.7%`)**, Prior Sensitivity **E[CAGR] `7.7%–12.7%` / `0.35×K` `0.0%–5.0%`**, FY+1 `$6.07` counterfactual **`17.5%` / `0.35×K` `7.8%`**. On refreshed intraday **`market.price = $223.10`** (`P/E 58.1x`), `derived` reads **E[CAGR] `10.58%` / `0.35×K` `2.1%`**, and **`CAP_POLICY_DRIFT`** reads **`15.5%`** Bear NAV hit (`25% × -61.9%`; `15.8%` at `$230.66`) vs `10% + 2%`. **`TERMINAL_PEG_CONSISTENCY` PASS** (Base `30.0x` / PEG `2.00` vs H-model `27.8x` [`20.8x–34.7x`], `q_fcf = 95%`), **`SCENARIO_CONSENSUS_GAP` PASS** (Y2 `$6.79` vs Street `$6.07`, `-10.7%`), **`DRIVER_EPS_DRIFT` PASS** (`+1.1%`), and **`BEAR_FLOOR_OPTIMISM` PASS**. **`CAP_BREACH`** persists (**`31.1%`** vs `25% + 2.5%`).
- Impact on scenarios:
    - Probabilities unchanged at **`0.20 / 0.55 / 0.25`** (`thesis_intact_probability` **`0.80`**). Re-anchored growth and exit P/Es: **Bull `42%×2y→24%` / `45x`**, **Base `33%×2y→15%` / `30x`**, **Bear `3%` / `18x`**; weighted exit P/E **`30.0x`**. Added binary falsifier `anet-fy26-sbc-fcf-conversion` (`≥80%` SBC-adjusted FCF/NI in FY26 10-K) and linked `anet-esun-scaleup-pilots-2027` in `drivers.falsifiers`. `EXIT_PE_ANCHOR_DRIFT` remains an accepted warning (`Bull 45x` vs 105-week AI-boom `P25 47.2x`).
- Action:
    - **TRIM (governance recommendation logged, `shares_changed: 0`, pending user execution).** Human-owned `maxWeight` (`25%`) and `risk_policy.json` remain untouched; `CAP_POLICY_DRIFT` requires user sign-off. Scheduled review remains **2027-02-15**.

#### 2026-12-22 – FEP belief-gap audit: FAIR on 7y, CAP_BREACH persists (`31.1%` vs `0.0%` `0.35×K`)

- What happened:
    - Scoped `sync_configs` refreshed ANET to **$230.67** (`data/fund_data.json` **$230.655**), vendor TTM EPS **$3.84**, and realized volatility **60.2%**. On the current **7y** horizon, `belief_gap` reports **FAIR** but below the 12% hurdle: **E[CAGR] 7.48%**, **Geo 3.15%**, **V_buy $172.87**, **V_fair $245.93**, **Rec wt 0.0%**, **`0.35×K` 0.0%**. Horizon sensitivity is **-2.3% / 4.2% / 10.4%** at **3y / 5y / 10y**. The position remains **31.1%**, breaching the human-owned **25% + 2.5%** band; `risk_alerts` also flags **`CAP_POLICY_DRIFT`** because even the 25% cap permits a **13.3% Bear NAV hit** versus the **10% + 2%** budget. Joint BRB (capped) assigns **0.0% ANET**, and the `ai_capex` cluster is **56.1%**.
    - **EPS-basis counterfactuals at $230.655:** SEC TTM GAAP **$3.73** → **7.03% E[CAGR] / 0.0% `0.35×K`**; TTM Non-GAAP **$3.91** → **7.76% / 0.0%**; FY2026E **$4.38** → **9.52% / 1.3%**; FY2027E **$6.07** → **BUY, 14.73% / 5.6%**, but this double-counts roughly one year of growth and trips **`FCF_EPS_DIVERGENCE`** at **43%** SBC-adjusted FCF/EPS. Even the last, deliberately generous basis leaves a **+25.5pp** sizing gap. At the 12% `V_buy` hurdle, the market requires **`p_bear* -10.0%`** (versus 25%), **`g_base* 22.7%`** (versus the 8.8% fade), or **`exitPe* 58.2x`** (versus 32x); **`Δg_kelly* +32.6%/yr`**. Prior Sensitivity scaled Kelly is only **0.0%–2.3%**.
    - **Hygiene triage:** `DRIVER_SCENARIO_DRIFT` (**+18.4%**) compares 7y scenario terminal EPS **$8.87** against fixed FY2030 driver EPS **$7.49**; at the declared `drivers.horizonYears = 5`, the scenario checkpoint is **$7.49**, matching the driver build. `SCENARIO_CONSENSUS_GAP` compares FY+1 Street **$6.07** with Base Y2 **$5.81** (**+4.4%**, Street above Base Y2), while checkpoint labels map Y1 to **FY2027 $4.72** and Y2 to **FY2028 $5.81**—the dollar gap is modest, while the one-year timing lag is real. The implied **~7.9% Y3–7 fade** is intentional and reconciles to post-2027 driver normalization: AI fabrics **$7B → $9B** (**~8.74% CAGR**), campus **3.2%**, classic DC **11%**, and services **15%**.
    - **Terminal-multiple warning retained, not hidden:** `parameter_proposals` suggested probabilities **18%/55%/27%** and exit P/Es **34.7x/23.1x/14.4x**, which would cut E[CAGR] to **1.9%**. Rejected a mechanical re-underwrite with no new primary evidence. **`TERMINAL_PEG_CONSISTENCY` remains open:** Base **32x / PEG 3.62** exceeds the H-model **14.2x / 10.7x–17.8x** band at **q_fcf 68%**. Strong profitability and net cash argue against a blanket one-day reset; working-capital intensity and SBC remain explicit quality-of-earnings risks.
    - **Primary-source check:** No new ANET 10-K, 10-Q, or 8-K was ingested. Re-review of the [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) reconfirmed 9M diluted EPS **$2.98**, RPO **$8.6B** with **~91%** due within two years, and inventory **$3,209.8M** including **$874.3M** evaluation stock (adapter confirm **80%**). These are previously logged demand-visibility and bullwhip mechanisms, not new scenario evidence.
- Impact on scenarios:
    - **Bull / Base / Bear probabilities `0.20 / 0.55 / 0.25`, two-stage growth assumptions, exit P/Es `48x / 32x / 20x`, Base drivers, and `thesis_intact_probability` `0.80` unchanged.** Street's **38.6%** FY+1 growth is accepted as a plausible near-term Bull/high-end path, not promoted into Base after a one-day price move and no new filing. Gap regime remains **Unanchored Sizing Drift**.
- Action:
    - **TRIM (governance recommendation logged, `shares_changed: 0`, pending user execution).** The 7y view is only FAIR and below the 12% hurdle; defensible EPS bases support **0.0%–1.3%** scaled Kelly, and even rolled FY2027E supports only **5.6%** versus **31.1%** held. Human-owned `maxWeight` remains untouched; `CAP_POLICY_DRIFT` still requires user sign-off. Scheduled review remains **2027-02-15**.

#### 2026-12-21 – FEP belief-gap audit: OVERVALUED + CAP_BREACH (`30.9%` vs `0.0%` ½K), Unanchored Sizing Drift

- What happened:
    - Ran `/thesis-update ANET gap` (`belief_gap --ticker ANET`, `risk_alerts`, `portfolio_kelly`) at **$226.20** (`data/fund_data.json`; Friday `sync_configs` **$219.67** on `2026-12-18`), following a `+15.88%` (`+2.05σ`) weekly jump (`2026-12-07 → 2026-12-14`) alongside `CBRS` (`+34.4%`), `AEHR` (`+22.9%`), and `CLS` (`+18.3%`).
    - **Zone & Sizing:** `OVERVALUED` (`E[CAGR] 3.23%`, `Geo -0.14%`, `V_buy $150.44`, `V_fair $193.51`, `Rec wt 0.0%`, `½K 0.0%`) at **30.9%** weight — tripping **`CAP_BREACH`** (`> 25.0% + 2.5%`), **`CAP_POLICY_DRIFT`** (even the `25%` human-owned cap implies `14.2%–14.5%` bear NAV hit at `-56.7%` to `-57.9%` vs `$95.21` bear terminal, breaching `risk_policy.json` `10% + 2%`; max weight `≤ 17.3%–20.7%` at `$226.20`), and **`JOURNAL_ACTION_CONFLICT`** (`HOLD` vs `+30.9%` sizing gap). Portfolio `ai_capex` cluster stands at **55.8%** (near `60%` warn cap; `-33.9%` vs Base in `ai_capex_bust`), and Joint BRB (capped) allocates **0.0% ANET / 15.0% NVDA / 30.0% VT / 35.5% CASH**.
    - **Step 0 hygiene triage & 4-quarter SEC operating-EPS bridge:**
        - `FWD_EPS_DIVERGENCE` (`$6.07` vs `$3.73`, `+62.6%`): Q3 10-Q Note 6 (`s_0002_c18`) confirms TTM GAAP diluted EPS **$3.73** (`Q4'25 $0.75 + 9M'26 $2.98`); MD&A (`s_0003_c04`) confirms 9M'26 `Other` income jumped to **$144.1M** (`$135.8M` Q3) from strategic-investment gains (`~$0.09/sh` after-tax at `19.1%` ETR → **operating GAAP EPS `~$3.64`**). Counterfactuals at `$226.20`: TTM Non-GAAP `$3.91` (`RICH`, `4.20%`, `½K 0.0%`), FY2026E `$4.38` (`FAIR`, `6.60%`, `½K 0.0%`), FY2027E `forwardEps` `$6.07` (`BUY`, `13.79%`, `½K 8.0%` — rejected: double-counts `~13m` growth and trips `FCF_EPS_DIVERGENCE` at `43%` SBC-adj FCF/EPS).
        - `STREET_REVISION_SHIFT` (`FY+1 +17.5% 90d, 28↑/0↓ 30d`): Reflects Q3'26 print repricing (`~$18.5B` FY27 guide), not new Dec 2026 revisions (`FY+1 30d = +0.48%`, `FY0 30d = -0.01%`).
        - **Implied market expectations** (on `$3.73` GAAP vs `20/55/25`, `25/15/5%`, `48/32/20x`): `V_buy` (`12%`) requires `p_bear* -33.9%`, `g_base* 32.2%`, or `exitPe* 64.4x`; `V_fair` (`6.5%`) requires `p_bear* 5.2%`, `g_base* 21.9%`, or `exitPe* 42.9x`; `σ* = n/a` and `Δg_kelly* = +27.2%/yr`.
    - **External catalysts & insider check (Dec 2026):** No new Arista 8-K/10-K/10-Q. At Wells Fargo TMT Summit (`2026-12-07`), CFO reiterated FY2027 `38–40%` / `~$18.5B` guide, `$7B` AI fabrics, `62–64%` GM, `~49%` op margin (scale-up excluded from 2027). Broadcom Q4 FY2026 (`2026-12-09`) reported `$35.44B` revenue (`+97% YoY`), `$22.3B` AI semi (`+245% YoY`), fastest-ever Tomahawk 6 (`100T`) ramp, and `$125B` FY2027 AI guide — reinforcing broad AI-Ethernet beta. Form 4 `90d 0B/121S` (`-2,297,471` sh) reflects scheduled Rule 10b5-1 sales (Bechtolsheim trust 300k sh Dec 3 + 300k sh Dec 15 under Feb 20, 2026 plan, `>178M` sh retained; COO Todd Nightingale 1,250 sh mid-Dec under Sep 11, 2026 plan).
- Impact on scenarios:
    - **Bull `0.20` / Base `0.55` / Bear `0.25`, EPS CAGRs (`25%/15%/5%`), exit P/Es (`48x/32x/20x`), Base `drivers`, and `thesis_intact_probability` (`0.80`) unchanged.** Gap regime classified as **Unanchored Sizing Drift**. Reconciled stale prose in §4.2.3, §4.3.2a, §4.3.3, §4.4.3, and §5 to match `ANET.json` (`32.2x` weighted exit P/E).
- Action:
    - **TRIM (governance recommendation logged, `shares_changed: 0`, pending user execution).** Every defensible EPS basis yields `½K = 0.0%` at `$226.20` while weight breaches both `maxWeight` (`25%`) and `risk_policy` bear-NAV-loss budget (`10% + 2%`). User decision required on trim size and whether to lower human-owned `maxWeight` (`CAP_POLICY_DRIFT`). Scheduled review remains `2027-02-15`.

#### 2026-12-14 – Scenario calibration audit & Base driver drift reconciliation

- What happened:
    - Cross-sectional audit (`verify_thesis.py`) flagged `DRIVER_EPS_DRIFT` (`-12.2%`, `driverEPS $7.49` vs `18%` CAGR `$8.53`), `PROB_SKEW_GUARD` (`35/50/15` bull-skew), and `EXIT_PE_ANCHOR_DRIFT` (`Bull 38x` well below current `50.8x` and historical P25 `47.2x`).
- Impact on scenarios:
    - Aligned scenarios to Bull `0.25` (`25%` / `48x`), Base `0.55` (`15%` / `32x`, reconciling with existing `$7.49` `derivedEps` to `-0.1%` drift), and Bear `0.20` (`5%` / `20x`). Follow-on recalibration (`f57bf8020`) shifted Bull `0.25 → 0.20` and Bear `0.20 → 0.25` to match live §4.2–4.4 and `ANET.json`.

#### 2026-12-14 – Cross-ticker read-through from CLS onboarding (Dell'Oro 3Q 2026 & 1.6T HPS/scale-up competition)

- What happened:
    - Cross-ticker audit from the `CLS` watchlist onboarding ([cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md)) verified primary [Dell'Oro 3Q 2026](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/) AI back-end Ethernet switch tracking: **Celestica (ODM)** and **NVIDIA (Spectrum-X)** tied for `#1` globally ahead of **Arista (`#3`)** (`+2pp` share gain, tempered by deferred revenue) and Cisco (`#4`, strongest quarterly share gain), as AI back-end switch sales more than doubled YoY and `1.6Tbps` ports crossed `1M` units.
    - Verified via [Celestica's Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) and primary IR releases that `CCS Networking` scaled to `$3,263.2M` in Q3 2026 (`+68% YoY`, `HPS ~$2.3B`), alongside 2026 Tomahawk 6 `1.6TbE` (`DS6000`/`DS6001`), Co-Packaged Optics (`DS6005` Davisson CPO), and `204.8 Tbps` `UALoE/UEC` scale-up switches (`DS6010` for AMD `Helios`). Updated [ai-networking](industry/ai-networking.md) §2.2 and §5.
- Impact on scenarios:
    - **Bull `0.35` / Base `0.50` / Bear `0.15`, EPS CAGRs (`28%/18%/8%`), exit P/Es (`38x/28x/20x`), Base `drivers`, and `thesis_intact_probability` (`0.80`) unchanged.** Competitive OEM/ODM ceiling is already embedded in the Bear/Base assumptions; scheduled review remains `2027-02-15`.

#### 2026-12-02 – FEP belief-gap audit: CAP_BREACH tripped at $195.71 (`33.2%` vs `3.8%` ½K)

- What happened:
    - Ran `/thesis-update ANET gap` at **$195.71** (`+7.5%` vs `2026-12-01`) on pipeline-refreshed SEC TTM GAAP EPS **$3.73** and `59.8%` realized volatility. Portfolio weight rose to **33.2%**, tripping **`CAP_BREACH`** (`> 30.0%` hard cap + `3.0%` deadband), while valuation shifted into **`FAIR`** (`E[CAGR] 9.38%`, `Geo 6.86%`, `V_buy $173.84`, `ln(P0/V_buy) +11.9%`, implied `p_bear* -1.7%` vs `15%`, `g_base* 24.8%` vs `18.0%`, `exitPe* 37.0x` vs `28.0x`) and GH-7 Half-Kelly dropped to **3.8%** (`+29.3%` sizing gap; `σ* 20.9%` vs `59.8%`; `Δg_kelly* +24.4%/yr`). Counterfactual `½K` remains well below held weight across all EPS bases: `5.0%` on TTM Non-GAAP (`$3.91`), `8.0%` on FY2026E (`$4.38`), and `16.9%` even on double-counted FY2027E (`$6.04`).
    - **Primary catalyst check since 2026-12-01:** No new SEC filing. At the **30th Annual UBS Global Technology & AI Conference** (`2026-12-01`), CFO Chantelle Breithaupt reaffirmed the `~$18.5B` (`38–40%`) FY2027 revenue outlook, `$7B` AI fabrics target, `62–64%` GM, and `~49%` op margin while clarifying that scale-up Ethernet revenue will be _de minimis_ in FY2027.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15, EPS CAGRs (28%/18%/8%), exit P/Es (38x/28x/20x), and `thesis_intact_probability` (0.80) unchanged.** The UBS remarks reiterate prior Q3 guidance rather than introducing new fundamental upside, and existing moats do not justify suppressing realized `59.8%` volatility.
- Action:
    - **HOLD (logged pending user trim execution; active `CAP_BREACH` governance `TRIM` flag).** Unlike `2026-12-01` (when price sat near `V_buy`), ANET now trades `+11.9%` above `V_buy` at `9.38%` `E[CAGR]` while breaching `maxWeight + deadband` (`33.2% > 33.0%`). Flagged for user trim at least back below `30.0%` (and toward the `15%` §6.1 risk cap). Scheduled review remains `2027-02-15`.

#### 2026-12-01 – FEP belief-gap audit: zero price surprisal, structural Kelly/cap override (+24.4%)

- What happened:
    - Ran `/thesis-update ANET gap` (`sync_configs --ticker ANET` + `belief_gap --ticker ANET`) at **$182.13** (`31.8%` portfolio weight vs `30.0%` hard cap, `15.0%` §6.1 discretionary risk cap, and `7.4%` GH-7 Half-Kelly). Ingested and directly read the [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) (`fil_0001596532-26-000254`).
    - **Step 0 hygiene triage:**
        - `FWD_EPS_DIVERGENCE` (`$6.04` vs `$3.97`, `+52.1%`): Verified EPS ladder — SEC TTM GAAP diluted EPS **$3.73** (Q3 10-Q Note 6 `s_0002_c18`: 9M'26 `$2.98` + Q4'25 `$0.75`), TTM Non-GAAP **$3.91** (`$0.82+$0.87+$1.02+$1.20`), Yahoo Finance vendor `market.eps` **$3.97**, FY2026E consensus **$4.38**, and `forwardEps` **$6.04** = late-year rolled **FY2027E** consensus. Rejected overriding with `$6.04` (double-counts ~1.25y growth).
        - `DRIVER_SCENARIO_DRIFT` (`$9.08` vs `$7.49`, `+21.3%`): Primarily a horizon offset — `drivers` models **FY2030** (`4.25y` from Q3'26), whereas the engine compounds 5.0 rolling years (`$3.97 × 1.18⁵ = $9.08`, late FY2031). Aligned to the same 4.25-year FY2030 window on SEC GAAP `$3.73`, `$3.73 × 1.18^4.25 = $7.54` vs `$7.49` (`+0.7%`).
        - `JOURNAL_ACTION_CONFLICT` (`+24.4%` sizing gap): **Genuine revealed-preference surprisal.** Price-vs-value surprisal is near zero (`V_buy $185.02`, `E[CAGR] 12.35%`, `ln(P0/V_buy) -1.6%`, `p_bear* 17.1%` vs `15%`, `g_base* 17.0%` vs `18.0%`; on SEC GAAP `$3.73`, `V_buy $173.84`, `E[CAGR] 10.96%`, `½K 5.7%`). By contrast, `31.8%` held breaches the `30%` hard cap (`+1.8%`) and cannot be justified by any EPS basis (`½K(fwdEps) = 19.3%` even on double-counted FY2027E `$6.04`; `σ* = 29.8%` vs actual `59.4%` vol; `Δg_kelly* = +20.2%/yr`), compounded by shared AI-capex factor correlation with GOOG (`docs/thesis/industry/ai-networking.md` §5).
    - **New primary evidence since 2026-11-17 (offsetting):**
        - **Bullish / reassuring:** Q3 10-Q Note 3 (`s_0002_c10`) deferred-revenue roll-forward showed $1,715.0M recognized from beginning balance (2.45× Q3'25's $699.7M) and $1,688.6M in new Q3 deferrals (+27.5% YoY), confirming Q3's -0.4% ending dip reflected faster customer acceptances rather than an order stall. Inventory breakdown verified ($1,137.9M raw materials, $2,071.9M finished goods incl. $874.3M evaluation; `s_0002_c08`); zero 9M buybacks confirmed ($817.9M authorization remaining; `s_0002_c15`). Mid-Nov expansion of EtherLink R4 5nm routing platforms for distributed AI inference.
        - **Bearish / competitive:** NVIDIA Q3 FY27 (reported 2026-11-17) networking revenue exceeded **$21B** in a single quarter (>$84B run rate), with **Meta** expanding deployments of Vera Rubin systems using **NVIDIA Spectrum-X Ethernet** and BlueField-4 DPUs, and NVIDIA Photonics CPO switches live in production at Lambda (>10,000 GB300 GPUs). Dell'Oro 2026 AI back-end Ethernet switch tracking ranks **Celestica (ODM)** and **NVIDIA (Spectrum-X)** #1/#2 with **Arista #3** (narrower gap adjusting for deferred revenue) and Cisco #4 gaining sequential share.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15, EPS CAGRs (28%/18%/8%), exit P/Es (38x/28x/20x), and `thesis_intact_probability` (0.80) unchanged.** Positive Q3 10-Q deferred-revenue conversion offsets incremental competitive evidence from NVIDIA Q3 FY27 and Dell'Oro rankings; added prediction `anet-q4-fy26-deferred-rev` to test year-end deferred revenue vs `$5,372.4M` without inventory reserves.
- Action:
    - **HOLD (logged pending user trim decision; explicit governance flag).** Operating thesis and fair valuation are intact, so the only live tension is position sizing (`31.8%` vs `30%` hard cap / `15%` §6.1 discretionary cap / `5.7–7.4%` ½K). Any trim is a pure risk-budget / cap-compliance decision, not a valuation call. Scheduled review remains `2027-02-15`.
- TODO:
    - User decision: trim ANET back inside the `30%` hard cap (and evaluate path toward `15%` §6.1 risk cap / correlated Kelly budget alongside GOOG).
    - Roll the FY2030 driver build forward to FY2031 upon FY2026 10-K publication (Feb 2027) to eliminate the `DRIVER_SCENARIO_DRIFT` horizon offset.
    - Obtain exact Dell'Oro/Crehan percentage shares (including deferred-revenue-adjusted share) and Meta's Vera Rubin Spectrum-X vs EtherLink networking split.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.80`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: Q3 2026 SEC filings (`$3,657.6M`, `+58.5% YoY`, `63.6%/64.0%` GAAP/non-GAAP GM, `$8.6B` RPO, `$13.3B` FY26 guide) confirm strong EOS + hyperscale demand execution; ~20% break hazard captures NVIDIA Spectrum-X Ethernet bundling, top-2 custom-silicon/SONiC substitution risk (`42%`), and `$11.4B` purchase-commitment / `$874.3M` evaluation-inventory bullwhip exposure.
- Action:
    - **HOLD.** Scheduled review remains `2027-02-15`.

#### 2026-11-17 – Q3 10-Q: demand visibility and bullwhip exposure confirmed

- What happened:
    - The [Q3 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) reported remaining performance obligations of **$8.6B**, with approximately **91%** expected to be recognized within two years. Deferred revenue ended at **$6,839.5M**.
    - Evaluation inventory reached **$874.3M**, versus **$403.7M** at FY2025 year-end. Non-cancellable purchase commitments were **$11.4B**, including **$9.3B** expected within 12 months. Adapter confirm passes returned 80% for the RPO and evaluation-inventory claims.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15 unchanged; EPS CAGRs, exit P/Es, and driver inputs unchanged.** The filing confirms the existing demand-visibility and bullwhip mechanisms rather than adding a new scenario.
- Action:
    - **HOLD.** Acknowledge both the Q3 10-Q and the previously reviewed earnings 8-K; no position, decision-journal, or review-date change.
- TODO:
    - Track RPO conversion, customer acceptance, evaluation-inventory conversion, and cash returns on the near-term purchase commitments.

#### 2026-11-04 – Q3 FY2026 beat-and-raise; drivers rebased, scenarios unchanged

- What happened:
    - Full Q3 deep-research run ([findings doc](../research/tickers/anet-q3-2026-deep-research.md)); fresh-context confirm pass verified 10/10 factual and arithmetic claim groups against the SEC exhibit, official decks/captions, and filings-adapter checks where applicable.
    - Q3 revenue **$3,657.6M (+58.5% YoY, +20.5% QoQ)** beat the ~$3.3B guide by **10.8%**; GAAP/non-GAAP GM **63.6%/64.0%**, op margin **44.9%/49.1%**, diluted EPS **$1.22/$1.20**. `anet-q3-fy26-print` resolved **TRUE**.
    - FY2026 revenue guidance raised a fourth time to **~$13.3B / +48%**. Initial FY2027 outlook: **38–40% / ~$18.5B**, AI fabrics **~$7B**, campus **~$2B**, non-GAAP GM **62–64%**, op margin **~49%** (guidance, not actuals).
    - Red team preserved: inventory **+26.6% QoQ** to $3,209.8M and purchase commitments **+17.5%** to $11.4B while deferred revenue slipped **0.4%** to $6,839.5M; zero 9M buybacks; strategic-investment gains of $134.5M flattered GAAP EPS; concentration and independent EtherLink share remain unresolved.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15 unchanged; EPS CAGRs 28%/18%/8% and exit P/Es unchanged.** The near-term supply-miss branch failed, but FY2027 figures are guidance and the Q3 10-Q must still clarify deferred-revenue churn and inventory exposure.
- Impact on assumptions:
    - Base drivers rebased from **$23.5B / $7.18 EPS** to **$24.585B / $7.49 EPS** (§4.3.2a). FY2026 service and the core residual are analytical estimates; the FY2027 AI/campus anchors are official targets.
    - The driver-implied ~22.2% FY2025→FY2030 EPS CAGR remains a cross-check, not the engine's rolling-five-year assumption; base `epsCagr` stays **18%**. FY2025 diluted EPS corrected to **$2.75** from $2.74.
    - Share-count assumption changed from 1–2% annual shrink to approximately flat. Added FY2027 total-revenue, AI-fabrics and campus predictions; clarified that the FY GM prediction is non-GAAP.
- Action:
    - **HOLD.** Do not resize from stale pre-print valuation fields; `sync_configs` owns the market and derived refresh. The discretionary position-size override remains separate from operating validation.
    - The scoped sync produced `derived.expectedCagr` **8.91%**, but its market feed still carried pre-Q3 EPS **$3.17** and the pre-release close. This is not a post-print valuation signal; reassess only after the pipeline ingests Q3 actuals and a post-print price.
- TODO:
    - On Q3 10-Q publication, inspect deferred-revenue roll-forward, RPO, purchase-commitment maturities, inventory composition, strategic-investment gains and Part II repurchases.
    - Resolve FY2026 actuals and third-customer disclosure in Feb–Mar 2027; obtain independent Spectrum-X versus EtherLink share evidence.

#### 2026-10-28 – Deep-research synthesis: bear weight raised, sizing override documented

- What happened:
    - Full multi-agent deep-research run ([findings doc](../research/tickers/anet-deep-research-2026-10.md)); confirm pass verified 12/12 load-bearing claims (7 via filings adapter at 0.80 confidence, 5 via direct source fetch).
    - Operations confirmed: Q2'26 $3,035.7M (+37.7%), RPO **$8.4B** at 2026-06-30 (belief_state corrected — the $6.1B it carried was the FY25 year-end figure), deferred revenue $6.87B, Q3 guide ~$3.3B for the **2026-11-03** print.
    - Red team landed structural hits: Spectrum-X **is** Ethernet (+2.6x YoY, NVDA Q2 FY27 call) — the "Ethernet wins ⇒ Arista wins" bull syllogism is broken; GAAP GM 62.9% vs 65.2% on large-customer mix + memory/silicon inflation; zero buybacks H1'26; top-2 at 42% with Meta-Broadcom custom silicon extended through 2029 and Microsoft SONiC at 800GbE.
    - Log hygiene: two evidence-log entries marked superseded (`valid_to` 2026-10-28): the 2026-02-15 "$850M AI revenue" entry (irreconcilable with filings — Arista discloses no AI revenue line) and the 2026-07-20 "Spectrum-X launch" entry (launched 2024, misdated).
- Impact on scenarios:
    - **Bull 0.40 → 0.35, Bear 0.10 → 0.15** (Base 0.50 unchanged). Two resolved predictions went bear-direction and the 0.10 bear weight contradicted this thesis's own evidence_against list; evidence-weighted honesty argues for moving now rather than waiting for the Q3 print. Not raised higher: no bear leg is yet _confirmed_ (GM declining within guide; no observed Arista share loss; credit-financing fear is sentiment, not orders).
    - `epsCagr` / `exitPe` unchanged in all scenarios — the driver build's first reconciliation is the Q3 print.
- Impact on assumptions:
    - Derived block recomputed (lab.js engine: trailing EPS $3.17, price $177.24, horizon 5): expectedMultiple 1.469, expectedCagr **8.0%** (stored 7.28% was stale — old weights on refreshed market data would have read 9.29%), weighted exit P/E 30.3x. Kelly ≈ unchanged (full 6% / scaled 3%).
    - New predictions registered: `anet-q3-fy26-print` (Q3 ≥ $3.3B, resolves ~2026-11-03) and `anet-fy26-gm-guide` (FY26 GM inside 62–64%).
- Action:
    - **HOLD.** The ~26% position vs ~3% scaled Kelly is now explicitly documented in the decision journal as a discretionary override with kill conditions, not silently carried. Red-team bear evidence populated (folded into §8.1 on 2026-12-21 when ticker subdirectories were retired).
- TODO:
    - Q3 print 2026-11-03 after close: revenue vs ~$3.3B, GAAP GM vs 62–64% guide, deferred-revenue trajectory, purchase commitments, 4th FY raise?, third ≥10% customer language → reconcile against decision-journal expected outcomes (review date 2026-11-04).
    - Get third-party AI-Ethernet share data (Dell'Oro/Crehan/IDC) for Spectrum-X vs EtherLink in 2026 builds.

#### 2026-10-23 – Driver-model pilot (WO-4c) + prediction housekeeping

- What happened:
    - Ingested ANET into the filings workspace (FY2025 10-K `fil_0001596532-26-000013`, Q2 FY2026 10-Q `fil_0001596532-26-000175`) and built the base scenario's four-driver revenue model (§4.3.2a) from verified anchors: FY2025 revenue $9,005.7M (+28.6%), GM 64.1%, net income $3.5B [10-K, confirm pass 80%]; Q2'26 revenue $3,035.7M (+37.7%), H1 op margin 44.1% [10-Q]; FY2026 guide raised 3x to $12.6B with AI fabrics ≥$3.5B and campus ≥$1.25B goals [Q2'26 earnings call 2026-08-04, primary].
    - Resolved two stale predictions FALSE: `anet-top2-cust-conc-fy25` (FY2025 top-2 = 42%, up from 35% — concentration rose, 10-K `s_0003_c09`) and `anet-ai-rev-fy25` (mis-specified: Arista never discloses AI revenue in SEC filings; superseded by `anet-ai-fabrics-fy26`).
    - Registered four dated falsification-driver predictions; aligned the stale §4.2/4.3/4.4 JSON-mapping lines and §1.3 snapshot with `ANET.json` (bull 0.4/0.28/38, base 0.5/0.18/28, bear 0.1/0.08/20; price $184.33).
- Impact on scenarios:
    - Unchanged: Bull 0.4 / Base 0.5 / Bear 0.1. The driver build implies ~21% base EPS CAGR vs the scenario's 18% — held as documented upside, not promoted, until the build survives one quarterly reconciliation (Q3 print ~early Nov 2026, then FY2026 call ~Feb 2027).
- Impact on assumptions:
    - None to scenario parameters. Belief state refreshed (guide raises, backlog/deferred-revenue evidence, supply-securement; concentration rose to 42%).
- Action:
    - HOLD. Next reconciliation: Q3 FY2026 print (~early Nov 2026) — check revenue vs ~$3.3B guide, GM vs ~63%, and any AI-fabrics trajectory language.
- TODO:
    - Watch for the third ≥10% customer disclosure (Q4 2026 / FY2026 10-K); 1.6T trials H2 2026 → production 2027; supply-chain commentary vs the "~2028" industry-tightness framing.

#### 2025-11-04 – Arista R4 family (7800R4 etc.) for AI-scale and scale-across networks

- What happened:
    - The Next Platform and Arista’s own news/blogs detailed the launch of the R4 family (7020R4/7280R4/7700R4/7800R4) using Broadcom Jericho 3-AI/3+ with deep buffers and 3.2 Tbps HyperPorts, aimed at building large two-tier Clos networks and scale-across interconnects for 50k–100k+ GPU/XPUs clusters and cross-datacenter AI fabrics.

- Impact on scenarios:
    - Bull: Qualitatively strengthens the “AI Ethernet champion” path; no explicit change to numeric probability yet.
    - Base: Consistent with expectations for Arista to be a key AI Ethernet vendor; no change.
    - Bear: Slightly weakens the argument that Ethernet cannot scale technically, but competitive and share risks remain.

- Impact on assumptions:
    - Confirms that current EPS CAGRs and exit P/Es in Bull/Base are technically plausible given Arista’s platform roadmap; no changes made.

- Action:
    - Hold; continue to monitor customer adoption (clouds, neoclouds, AI-specialist SPs) and commentary on AI-scale deployments.

- TODO:
    - Track follow-on customer announcements and deployments using 7800R4/HyperPorts; watch 2026–2027 commentary on Ethernet AI fabrics vs InfiniBand/NVSwitch/Spectrum-X.

#### {{YYYY-MM-DD}} – {{Event title}}

- What happened:
    - {{Short description + link / source}}
- Impact on scenarios:
    - Bull: {{e.g., probability +5% → 0.30, or no change}}
    - Base: {{…}}
    - Bear: {{…}}
- Impact on assumptions:
    - {{Changes to epsCagr / exitPe in any scenario?}}
- Action:
    - {{Hold / add / trim / exit / no action}}
- TODO:
    - {{Further research, data to watch next quarter}}

(Repeat a block like this for each new material event.)

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - ESUN scale-up Ethernet (`Etherlink SU-144`): will H2 2027 pilots convert to 2028+ branded EOS orders above 62% GM, or accrue mainly to `NVLink Fusion`, `UALink`, and Broadcom+ODM white-box racks (`Celestica DS6010`)? Tracked by `anet-esun-scaleup-pilots-2027`.
    - Optical architecture (`LPO / XPO / CPO`): will the Arista-led **XPO** liquid-cooled pluggable MSA (`12.8 Tbps/module`, `204.8 Tbps` in `1OU`, launched March 2026) defend branded switch chassis share and serviceability against Broadcom `Tomahawk 6-Davisson` / NVIDIA Photonics **CPO** (note: optical-module BOM accrues to transceiver/DSP suppliers, not Arista)?
    - VeloCloud integration & enterprise security bundling (`AGNI` / `Awake NDR` / `MSS`): can Arista resolve post-Broadcom MSP contract friction and sustain `Cognitive Campus` expansion past ~5% share?
    - Durability of Arista’s AI share vs NVDA/ODMs over a full cycle.
    - Realistic campus/enterprise scale by 2030+.
    - Whether Ethernet fully dominates AI fabrics or alternative architectures gain share.
    - Extent of hyperscaler push toward white-box and open NOS.

- Planned research:
    - Latest Arista 10-K/10-Q and AI-focused investor materials.
    - Dell’Oro / IDC on DC/AI Ethernet and NVDA/ODM share.
    - Hyperscaler earnings calls on networking choices.
    - Technical deep-dive on NVDA Spectrum-X and alternative fabrics.
