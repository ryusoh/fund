# MRVL – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: MRVL – Marvell Technology, Inc.
- **Date**: 2026-12-25
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5% (SP500)
- **Target CAGR (Hurdle)**: 12%
- **Findings docs**: [initial thesis](../research/tickers/mrvl-initial-thesis.md) (2026-12-22; source-only local independent confirmation; no subagent used)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 10000
    - Kelly scale: 0.35

- **Position**
    - Watchlist: 0 shares (tracked via `data/analysis/watchlist.json`); live portfolio data is pipeline-owned — see `data/analysis/MRVL.json`.
    - Constraints: min 0%, max 5%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/MRVL.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - One operating and reportable segment: fabless data-infrastructure semiconductors. Products include custom compute silicon, electro-optics and interconnect, switching, storage controllers, and communications infrastructure devices.
    - FY2026 revenue mix was data center US$6.1003bn / 74% and communications and other US$2.0943bn / 26%. Q3 FY2027 data center reached 84% of revenue.
- Geography / customer concentration:
    - Customer A represented 14% of FY2026 revenue and 22% in Q3 FY2027; distributor A represented 37% and 46%, respectively. Four customers represented 72% of Q3 gross accounts receivable.
    - China represented 43% of Q3 shipment destination, but the filing cautions that much reflects non-China customers' factories and contract manufacturers rather than final Chinese demand.
- Business model in one sentence:
    - Marvell converts mixed-signal, SerDes/DSP, optical, custom-silicon, and networking IP into design-win revenue while outsourcing most fabrication, assembly, and test.

### 1.2 Why this is in my universe

- Thesis type:
    - High-growth, cyclical data-infrastructure semiconductor company with custom-AI/optics operating leverage and acquisition/dilution complexity; zero-share `WATCH` onboarding.
- My edge / variant perception vs market:
    - The old model gave too much credit to the first ramp and too little to subsequent custom and optical wins. Cash conversion and the share count decide how much of either reaches owners.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/MRVL.json` (`market` auto-refreshed by `sync_configs`; `derived` recomputed from scenarios and market data) and the analysis lab. Dated prices, vendor multiples, and engine outputs belong strictly in §8.2 and `decision_journal`.

Valuation basis controls:

- `model.preferences.overrides.eps = 3.65` uses sourced trailing non-GAAP EPS: FY2026 US$2.84 − prior nine-month US$2.05 + current nine-month US$2.86. The trailing GAAP bridge is US$1.60, closely matching the vendor's US$1.59.
- FY2026 GAAP EPS includes the automotive Ethernet divestiture gain and is not a clean operating run rate. Non-GAAP EPS excludes recurring SBC and is not owner earnings; a separate FCF/SBC cross-check is mandatory.
- Vendor forward EPS is never substituted for trailing EPS because the scenarios already model the forward ramp.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **High-speed mixed-signal IP:** SerDes, DSP, electro-optics, analog, and networking engineering require specialized teams and long qualification cycles.
    - **Custom-silicon integration:** roadmap collaboration and software/design ecosystems can create design-win persistence, although large customers retain bargaining power.
    - **Interconnect breadth:** scale-up and scale-out connectivity benefits from rising bandwidth per accelerator and larger AI clusters.
    - **Reusable IP and R&D scale:** fabless manufacturing limits fab capital intensity, while shared IP can support multiple end markets.
- Moat durability / erosion paths:
    - Durability depends on executing custom programs, optical ramps, and acquisitions while preserving attractive economics after customer warrants and dilution.
    - Erosion could come from customer in-sourcing, Broadcom/Credo competition, program delays, export restrictions, poor acquisition integration, or supply commitments that outlast demand.

### 2.2 Unit economics & returns

- Unit / contract economics:
    - Design wins require substantial upfront R&D and may involve customer-specific consideration. Once qualified, volume, product mix, pricing, foundry costs, and warranty/obsolescence determine profitability.
    - Customer warrants can directly reduce reported revenue; headline design-win growth therefore does not automatically translate into attractive per-share economics.
- Returns on capital:
    - FY2026 gross margin was 51.02%, operating margin 16.14%, and FCF margin 17.04%. Normalized 15%-tax ROIC on average debt + equity − cash was approximately 6.88%; net debt/simple EBITDA was approximately 0.70×.
    - FY2026 OCF was US$1.7505bn and capex US$354.1m, giving US$1.3964bn FCF. TTM FCF rose to US$1.8153bn, but TTM SBC was US$976.2m.
- Cyclicality:
    - Customer capex, inventory, custom-program timing, product transitions, and foundry commitments can produce sharp revenue/margin swings. Purchase commitments and capacity reservations amplify both upside and downside operating leverage.
- QMJ Quality Scorecard:
    - **Profitability & cash conversion:** improving rapidly, but GAAP/non-GAAP gaps, SBC, factoring, intangible amortization, and acquisition effects require reconciliation.
    - **Profitability growth:** FY2023–FY2026 revenue CAGR was approximately 11.45%; Q3 FY2027 accelerated sharply. Five-year persistence and incremental ROIC remain unproved.
    - **Safety:** cash and FCF provide liquidity, but debt, purchase commitments, customer concentration, beta, and contingent deal fees reduce resilience.
    - **Payout & dilution discipline:** nine-month repurchases were US$600m / 3.3m shares and dividends US$161.6m, but SBC, acquisitions, preferred conversion, and warrants create substantial potential dilution.

#### Peer comparison

Common conventions: latest fully parsed annual statements (MRVL FY2026, AVGO FY2025, CRDO FY2026); FCF = OCF − capex; ROIC = operating income × 85% / average(debt + equity − cash − short-term investments); leases excluded; simple EBITDA includes acquired-intangible amortization. Periods are not perfectly synchronized. Dated peer multiples and vendor limitations are recorded in the research dossier rather than copied into this living thesis.

| Ticker | Rev CAGR (3Y) |  Gross / Op / FCF Margin |   ROIC | Net Debt / EBITDA | P/E basis              | Moat Edge vs. Subject                                                                     |
| ------ | ------------: | -----------------------: | -----: | ----------------: | ---------------------- | ----------------------------------------------------------------------------------------- |
| MRVL   |        11.45% | 51.02% / 16.14% / 17.04% |  6.88% |             0.70× | Pipeline-owned USD P/E | Custom silicon and broad interconnect; lower current returns and deal/dilution complexity |
| AVGO   |        24.38% | 67.77% / 39.89% / 42.13% | 16.91% |             1.43× | Pipeline-owned USD P/E | Superior scale, margins, FCF, software diversification, and customer franchise            |
| CRDO   |        93.53% | 68.04% / 33.33% / 30.48% | 86.90% |            −3.01× | Pipeline-owned USD P/E | Faster growth and excellent current economics, but smaller scale and narrower franchise   |

- Better-rival check:
    - Broadcom may be the superior core risk-adjusted investment on scale, margins, cash generation, and dated forward valuation despite higher leverage. Credo offers higher growth and net cash but has narrower concentration/execution risk. MRVL must earn a place through custom/interconnect execution and per-share value creation, not merely through AI exposure; it remains a higher-risk satellite/watchlist candidate.

### 2.3 Management & capital allocation

- Management quality:
    - Management has delivered a sharp data-center acceleration and raised its FY2028 outlook. Forecast credit must still be earned through Q4 resolution, FY2028 execution, normalized FCF, and acquisition integration.
- Capital allocation:
    - Capital is directed toward R&D, foundry capacity, technology licenses, Celestial/XConn, and the proposed all-stock Lumentum acquisition. Buybacks and dividends coexist with large potential issuance.
    - The key discipline test is per-share owner earnings after warrants/SBC and incremental ROIC, not revenue acquired or capacity reserved.
- Alignment / governance:
    - NVIDIA's US$2.0bn preferred financing aligns a major ecosystem participant but adds a convertible claim. Customer warrants can align volume incentives while transferring substantial economics to customers.

#### Cross-quarter management claim tracker

| Quarter / Event           | Operating Question    | Management Claim & Conditions                                                                                                    | Subsequent Actions & Verified Outcome                                                                    | Delta                        |
| ------------------------- | --------------------- | -------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- | ---------------------------- |
| 2026-Q1 / Q1 FY2027       | FY2027/FY2028 outlook | Management said it was significantly raising the FY2027/FY2028 outlook; Q2 revenue guide was US$2.7bn                            | Q3 FY2027 raised FY2028 revenue guidance to more than US$22bn and said non-GAAP EPS should approach US$9 | `strengthened`               |
| 2026-Q1 / Celestial close | Scale-up interconnect | Celestial expected to accelerate next-generation scale-up connectivity                                                           | Q3 disclosed Celestial revenue/earnings since acquisition were not material; future contribution pending | `continued`, outcome pending |
| 2026-Q3 / Q3 FY2027       | Q4 execution          | Q4 revenue US$3.900bn ±5%, non-GAAP EPS US$1.47 ±0.09, non-GAAP gross margin 59%–60%                                             | Future commitment; Q4 release not yet reviewed                                                           | `continued`, outcome pending |
| 2026-Q3 / Q3 FY2027       | FY2028 growth         | Revenue more than US$22bn and non-GAAP EPS approaching US$9                                                                      | Vendor FY2028 revenue consensus is consistent with the revenue level; actual execution and FCF pending   | `continued`, outcome pending |
| 2026-11/12 / Lumentum     | Strategic combination | All-stock combination adds optics/OCS and specialized compound-semiconductor manufacturing; cost and revenue synergies projected | S-4 filed; close, integration, dilution, and synergy realization pending                                 | `continued`, outcome pending |

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - Custom AI accelerator programs, optical interconnect content, scale-up/scale-out cluster deployments, switching/storage demand, and recovery in communications/other.
- Price / mix:
    - Custom silicon and optics mix, customer pricing, warrant revenue reductions, product transitions, and large-customer bargaining power.
- Margin drivers:
    - R&D operating leverage, foundry/test costs, utilization of reserved capacity, acquisition amortization, SBC, integration, and manufacturing execution after Lumentum.
- Balance sheet:
    - Cash generation supports investment, but debt, purchase commitments, contingent deal fees, and acquisition funding affect resilience. Buybacks must be assessed net of all issuance.
- Optionality:
    - Celestial photonics, XConn switching, Lumentum lasers/OCS/transceivers, and higher bandwidth per AI system. Optionality is scenario value, not separate hidden value added again.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Customer concentration and in-sourcing, Broadcom/Credo competition, AI capex digestion, custom-program delays, export restrictions, and rapid interconnect technology transitions.
- Financial risks:
    - US$12.0912bn foundry/test/assembly commitments, US$1.1062bn technology commitments, inventory growth, debt, SBC, warrants, convertible preferred, and acquisition issuance.
- Governance / headline risks:
    - Acquisition integration, unaudited S-4 projections, large termination fees, indemnities without maximum limits, and complex GAAP/non-GAAP reconciliation.
- Explicit thesis-kill triggers:
    - A major customer cancels, in-sources, or materially renegotiates a program, durably impairing owner earnings.
    - Warrant/SBC/acquisition dilution makes per-share economics materially trail headline progress without a credible correction.
    - Commitments and inventory remain elevated while orders, margins, and cash conversion deteriorate beyond a normal inventory correction.
    - Acquisition integration destroys value, requires materially greater dilution, or causes persistent manufacturing underperformance.
    - FY2028 guidance is missed materially without a credible cyclical recovery path or normalized FCF fails to approach the earnings narrative over time.

#### Market reaction function (historical shocks)

The mechanical two-year weekly screen identified the following moves; weekly volatility was 9.62%. Attribution is deliberately cautious. Full source limitations are in the research dossier.

| Period                  |    Move | Catalyst                                                                              | Noise vs. Thesis-Killer                                      |
| ----------------------- | ------: | ------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| 2026-05-25 → 2026-06-01 | +28.52% | Coincided with Q1 results, Q2 guide, and significantly raised FY2027/FY2028 outlook   | Fundamental guidance signal; do not annualize the price move |
| 2026-10-26 → 2026-11-02 | −28.11% | Coincided with all-stock Lumentum announcement                                        | Genuine deal/integration/dilution repricing                  |
| 2025-02-24 → 2025-03-03 | −22.85% | Single primary catalyst unverified                                                    | Unattributed; no thesis inference from price alone           |
| 2026-11-09 → 2026-11-16 | −22.00% | Routine board appointments do not explain the decline                                 | Unattributed market move                                     |
| 2025-03-24 → 2025-03-31 | −20.33% | Single primary catalyst unverified                                                    | Unattributed market move                                     |
| 2026-07-06 → 2026-07-13 | −19.99% | Single primary catalyst unverified                                                    | Unattributed market move                                     |
| 2026-03-30 → 2026-04-06 | +19.96% | Single primary catalyst unverified                                                    | Unattributed market move                                     |
| 2026-12-07 → 2026-12-14 | +17.69% | Followed Q3 results and raised FY2028 outlook; exact weekly contribution not isolated | Guidance-sensitive move, not proof of five-year cash flows   |

- Short-term price drivers vs. long-term fundamentals:
    - Prices react to custom-AI news, quarterly guidance, optics expectations, transactions, and risk appetite. Long-term owner earnings change only when design-win durability, customer economics after warrants, margins, integration, dilution, and cash returns change. Unattributed shocks are not automatic Gate 1 signals.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

First build standalone Marvell, then add Lumentum only on completion. Fiscal labels refer to the January year-end convention. The [December results](https://investor.marvell.com/sec-filings/all-sec-filings/content/0001104659-26-133339/tm2630963d1_ex99-1.htm) supply nine months of actuals. The [December call](https://investor.marvell.com/sec-filings/all-sec-filings/content/0001104659-26-133817/tm2630233d7_425.htm) distinguishes volume production from prospective wins. Management reports one segment. All product splits, units, prices and program shares below are estimates.

#### Revenue requirements

USD billions before customer consideration, except the last row. Allocate the discount to custom for scenario arithmetic only. Count bundled analog content once.

| Fiscal year                                         |    2027 |  2028 |  2029 |  2030 |  2031 |
| --------------------------------------------------- | ------: | ----: | ----: | ----: | ----: |
| Custom XPU and attach                               |    1.80 |  3.85 |  8.50 |    12 |    15 |
| Scale-out and coherent DSP                          |    6.10 |    11 |    14 |    17 |    20 |
| Discrete drivers, TIAs and scale-up optical engines |       1 |  1.90 |     3 |  4.40 |     6 |
| Switching and storage                               |    1.35 |  2.40 |  3.60 |     5 |  6.40 |
| Communications and other                            |  2.0123 |  2.10 |  2.20 |  2.30 |  2.40 |
| Warrant deduction                                   |    0.05 |  0.35 |  0.80 |  1.25 |  1.55 |
| Net sales                                           | 12.2123 | 20.90 | 30.50 | 39.45 | 48.25 |

- FY2027 starts at $8.3123B plus $3.9B. Five of seven quarters beat midpoint, with a shrunk uplift of only 0.5%. Q3 communications of $505M supports a flat exit. FY2028 needs $5.23B per quarter versus $3.9B exiting Q4. A roughly $4.4/4.9/5.5/6.1B sequence requires two successive production ramps. To exceed $22B requires another $1.1B, equivalent to 11M extra $100 DSP sockets.
- Custom gross splits into existing sockets, a new leading customer and attach. FY2028 assumes $2.4/0.55/0.9B, FY2029 $3/3.5/2B and FY2031 $4/7/4B. The new program needs 3.5M equivalents at $2,000 of recognized silicon each in FY2031. Getting above $12B total in FY2029 takes another 1.75M equivalents at that price. A generation delayed or reallocated to internal teams or Broadcom can remove the entire increment. [Broadcom's September release](https://investors.broadcom.com/static-files/9d426ddc-fa55-4fa1-8685-fc64642cbdad) guided to $21.7B quarterly AI sales across accelerators and networking, evidence of a scaled alternative.
- For DSP, assume 100M scale-out endpoints at $95 plus $1.5B coherent in FY2028, then 225M at $80 plus $2B in FY2031. Each endpoint is one module side. The $6B separate electro-optics leg requires $2B discrete analog and 20M scale-up engines at $200. Moving to integrated optics can cannibalize pluggables. Losing 20% of those $18B sockets erases $3.6B. Switching assumes $5B from 1M high-radix equivalents at $5,000 plus $1.4B storage. Legacy grows about 4.5% annually.
- Against the [October opportunity estimates](https://investor.marvell.com/_assets/_da667c3a8a3190ba2b293219dc0fb94d/marvell/db/3710/35393/presentation/marvell-investor-day-2026-presentaion-deck.pdf#page=139), gross custom, interconnect and network shares are 6.4%, 40% and 7.5% of $235/65/85B. A 25% smaller market needs 8.5%, 53% and 10%. The $80B target with $30B custom, $10B networking and $2.4B legacy needs $37.6B interconnect even before any incremental concessions, or 58% share.
- [October 10-Q](https://investor.marvell.com/sec-filings/all-sec-filings/content/0001835632-26-000034/mrvl-20261031.htm), concentration and receivables. Q3 direct A was 22% and distributor A 46%. Their end users can overlap. One $7B XPU buyer plus $3–7B connectivity implies 21–29% economic concentration. A 30% cut by that buyer costs $3–4.2B before inventory losses.

#### Lumentum underwriting

The [November results](https://www.investor.lumentum.com/financial-news-releases/news-details/2026/Lumentum-Announces-First-Quarter-of-Fiscal-Year-2027-Financial-Results/default.aspx) split September sales between components ($754.2M) and systems ($508.4M). Pump lasers and optical circuit switches led growth. The $1.6B midpoint for December implies a $6.4B annual pace. The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1633978/000162828026069615/lite-20260926.htm) shows $267.7M operating cash less $229.8M equipment purchases, leaving $37.9M. A reservation recorded as a $100M receivable and liability is neither collected cash nor earned revenue.

Use January-aligned annual equivalents for comparability. These are underwriting estimates in USD billions, not Lumentum’s June fiscal reports. The first column is a forward run-rate proxy because the September balance sheet is the starting point. Count four months of FY27 owner cash after September and one full FY28. This gives $1.586B net acquired in Base, or $1.15 per combined share.

| Target operations                  | 2027 | 2028 |  2029 |  2030 |  2031 |  2032 |  2033 |
| ---------------------------------- | ---: | ---: | ----: | ----: | ----: | ----: | ----: |
| External components before deal    | 3.70 | 4.85 |  5.80 |  6.80 |  7.80 |  8.60 |  9.30 |
| Modules and other systems          | 1.85 | 2.55 |  3.40 |  4.00 |  4.60 |  5.10 |  5.50 |
| Optical circuit switches           |  .75 | 1.40 |  2.20 |  3.20 |  4.10 |  4.80 |  5.40 |
| Sales                              | 6.30 | 8.80 | 11.40 | 14.00 | 16.50 | 18.50 | 20.20 |
| Operating profit after SBC         | 1.84 | 2.81 |  3.78 |  4.77 |  5.69 |  6.48 |  7.16 |
| Net income proxy                   | 1.57 | 2.39 |  3.22 |  4.09 |  4.92 |  5.66 |  6.33 |
| SBC                                |  .25 |  .35 |   .46 |   .56 |   .66 |   .74 |   .81 |
| OCF                                | 1.65 | 2.77 |  3.87 |  5.06 |  6.24 |  7.27 |  8.16 |
| Equipment                          | 1.13 | 1.50 |  1.71 |  1.82 |  1.82 |  1.85 |  1.92 |
| FCF                                |  .51 | 1.27 |  2.16 |  3.24 |  4.42 |  5.42 |  6.24 |
| FCF less SBC per diluted share ($) | 2.55 | 9.04 | 16.76 | 26.34 | 37.00 | 46.00 | 53.42 |

- Assume $40 component, $800 system and $100,000 switch equivalents. FY2031 requires 195M, 5.75M and 41,000 respectively. The switch estimate is particularly speculative. Even 100,000 industry shipments would require 41% share. At 25% share and unchanged price that costs $1.6B of sales. A 20% component ASP decline at unchanged shipments loses another $1.56B. Yield improvements, competing sources and customers adopting integrated optical engines determine how much stays merchant.
- Model contribution before separately charged depreciation at 57/39/63%, annual cash overhead $640M plus 4.7% of sales, and SBC 4%. September SBC of $132.5M included an unusual executive award modification. Depreciation rises from 4.3% to 6.4%, capex falls from 18% to 11% by FY2031 and working capital absorbs 16% of sales growth after $450M initially. Holding capex at 18% cuts target FCF by $1.16B. Seed with $1.980B liquid assets, $1.400B debt, 1.5% coupon and 101.7M diluted shares. The 6.5M note equivalents already in diluted shares and the debt balance overlap conservatively. Principal settlement and capped-call proceeds need a closing statement.
- Bear units fall to 57% of Base by FY2031 with nine points less contribution. Bull reaches 148% with three extra points. Standalone target sales span $9.41–24.42B and FCF $1.62–6.73B. Stronger OCS adoption can also raise internal use, constraining external sales. No automatic revenue synergy.

#### Deal mechanics and cash conversion

Assign 60% to closing by end-2027, another 15% to later completion and 25% to failure. The [announcement](https://investor.marvell.com/sec-filings/all-sec-filings/content/0001193125-26-442723/0001193125-26-442723.pdf#page=34) originally pointed to first-half 2028. Management subsequently sought an earlier close. These are judgmental weights given vertical complementarity, two shareholder votes and regulatory risk. Use the start of FY2029 as a common closing approximation. The standalone case assumes no fee. The [S-4](https://www.sec.gov/Archives/edgar/data/1835632/000110465926133358/tm2630233-1_s4.htm) specifies conditional $3.2B regulatory or $5.8B Marvell termination payments. Applicable failure cases lose $3.47 or $6.29 per Marvell share before time value. Do not stack them.

Apply 4.5 times 101.7M diluted equivalents, rounded to 458M additional shares versus the preliminary 408.2M common issuance. Existing 922.3M already include NVIDIA preferred equivalents and the closed Celestial and XConn deals. Combined shares reach 1,380.3M, about 33.2% target ownership. Issue consideration without financing proceeds. Add $2.985B liquid assets and $1.400B assumed debt at opening in Base, with a 1.5% target coupon. The stock transfer reprices the old owners’ claim on retained cash. Apply dilution only to subsequent cash and residual value. Eliminate 10% of component sales and the same cost of sales assuming inventory clears. Preserve gross dollars. Deduct $650M then $200M integration costs against annual savings of $300M, $750M and $1.15B by FY2031, rising to $1.4B in FY2033. Bear realizes 45% and Bull 160% of savings. Delaying the first year forfeits roughly $1.8B of incremental FCF but also postpones issuance.

| January year                              |  2027 |  2028 |  2029 |  2030 |  2031 |  2032 |  2033 |
| ----------------------------------------- | ----: | ----: | ----: | ----: | ----: | ----: | ----: |
| Standalone FCF                            |  2.36 |  4.29 |  7.29 | 10.73 | 14.06 | 17.03 | 19.57 |
| Close sales                               | 12.21 | 20.90 | 41.32 | 52.77 | 63.97 | 72.54 | 80.27 |
| Operating profit after SBC                |  2.34 |  6.35 | 13.49 | 18.84 | 23.91 | 27.42 | 30.57 |
| SBC                                       |  1.15 |  1.53 |  2.38 |  2.89 |  3.31 |  3.59 |  3.86 |
| OCF                                       |  3.05 |  5.42 | 12.36 | 18.05 | 23.43 | 27.87 | 31.68 |
| Capex                                     |  0.68 |  1.13 |  3.20 |  3.63 |  3.99 |  4.32 |  4.66 |
| Close FCF                                 |  2.36 |  4.29 |  9.16 | 14.41 | 19.44 | 23.55 | 27.02 |
| Net income before new purchase accounting |  1.84 |  5.22 | 11.31 | 15.94 | 20.43 | 23.71 | 26.77 |
| EPS before new purchase accounting ($)    |  2.00 |  5.66 |  8.20 | 11.55 | 14.80 | 17.18 | 19.40 |
| Standalone owner cash/share ($)           |  1.32 |  3.00 |  5.83 |  9.11 | 12.37 | 15.37 | 17.91 |
| Close owner cash/share ($)                |  1.32 |  3.00 |  4.91 |  8.35 | 11.68 | 14.46 | 16.78 |

The [October filing](https://www.sec.gov/Archives/edgar/data/1835632/000183563226000034/mrvl-20261031.htm) reports $3.922B cash and $4.9647B debt. Nine-month operating cash $2.0198B less equipment $463.9M and SBC $833.2M gives $722.7M. Estimate another $300M owner cash through December 25, roughly 60% of the remaining quarter, plus $127.3M after-tax net financing reversal for the elapsed period. Use $1.15B elapsed unlevered flow, $742.7M current net debt, $161.6M dividends paid and 36 days remaining. Ignore interim financing transactions pending the filing. Full-year EPS uses October gross balances as a proxy. Reserve $1B for operations plus $500M on completion, roughly a quarter of mature cash overhead. Discount available surpluses for one year at 12% with 2.5% yield. Charge deficits immediately. Q3 NVIDIA conversion equivalents of 21.8M are already inside 922.3M. The prior 990M endpoint allowed another 48M awards, 12M earnout and 8M warrants. Cash replacement removes the incremental award shares. We stress contingent claims separately. Holding income fixed, 990M would lower FY2031 standalone operating EPS to $14.70. The $15B custom opportunity is $13.45B after $1.55B consideration.

The 10% elimination is a stress assumption for vertical sourcing, not disclosed overlap. It removes $780M in FY2031. A 0–20% range moves consolidated sales by ±$780M while matching transfers at cost to the buyer leave profit unchanged. A 25% inventory deferral on the central transfer at 57% supplier contribution defers another $111M of profit. The combined share exchange uses September dilution as a proxy, not a binding closing count.

Standalone contribution assumptions are 41/63/58/60/54% in the order of the five sales lines. Cash overhead rises from $2.36B to $5.83B by FY2031. Working capital consumes 24.5% of incremental sales. Equipment fades to 4.5%. Include existing purchased amortization of $825/293/140/117/61M and cash-replace SBC once. Customer discounts stay in sales without a cash addback, so the modeled cash line understates statutory OCF if paid in equity. The separate 59M warrant at $206.58 adds 18.4M treasury equivalents at $300 if fully vested. The Celestial earnout can add 22.4M and $233M cash. Stress together at roughly 3% extra combined shares before any overlap. Neither is an automatic annual share increase.

Use 16% operating tax, 2.5% cash yield, 5% Marvell coupon and $0.24 annual dividends. Adjusted EPS adds back SBC and legacy purchased amortization, normalizes net expense to $150M and taxes at 11%, 13%, then 15%. FY2027 model EPS $4.02 trails the $4.33 nine-month plus guide bridge because modeled contribution is lower. For a GAAP sensitivity the S-4’s preliminary annual $4.96B amortization at 16% tax would subtract $3.02 per share, taking first full-year EPS to about $5.18 before step-up depreciation, inventory marks and other true-ups. This is not a final purchase allocation. Noncash amortization does not consume equipment cash again.

FY2031 owner cash needs $12.37 × 458M or $5.67B incremental to break even. The model delivers $4.71B. An extra $1.14B pretax savings or equivalent cash improvement closes the gap. The acquisition can win if it protects DSP sockets or captures enough optical content. Test $2.5B incremental external revenue at 50% contribution and 16% tax, worth $1.05B before extra investment. Even that leaves little room for new factories.

#### Optical integration test

The [deal deck, slide 6](https://investor.marvell.com/_assets/_5cb3debac6c9c676249c6ad7e2e179f8/marvell/files/654831/MRVL-LITE_Presentation_Deck_-_FINAL-12.1.2026.pdf#page=6) groups multiple opportunities in $11B. Give no blanket credit. Pairing Marvell engines with Lumentum continuous-wave lasers may shorten qualification. [NVIDIA’s nonexclusive agreement](https://nvidianews.nvidia.com/news/nvidia-announces-strategic-partnership-with-lumentum-to-develop-state-of-the-art-optics-technology) constrains assumptions about preferential access. Broadcom integration, Arista pluggable XPO and Celestica white boxes are alternative routes into the same deployments.

At 60M accelerator equivalents, four scale-out links each, two ends per link and 75% DSP penetration, 225M requires 62.5% share. Six scale-up links at 10% integrated yield 72M eligible ends. The existing 20M engines already take 28%. With another 48M integrated scale-out ends, two lasers each and 25% share, 60M laser equivalents are already inside the target’s 195M components. On 15 points faster CPO migration, lose $3.60B DSP sales at 63% contribution. Even 36M incremental external lasers at $40 and 57% replace only $821M of $2.27B lost contribution.

Bull requires more bandwidth or pricing. At $2B coherent and $80 per DSP, $29B needs 337.5M ends, 93.75% of the test pool and an impossible 117.2% after migration. At 62.5% share it requires 90M accelerator equivalents, or 112.5M with 60% DSP penetration. Alternatively 75M accelerators at 75% penetration, 75% share and $80 clear the hurdle. Reject Bull if deployments, topology and realized pricing together cannot supply that volume. At completion Bull also needs 288.6M component equivalents before eliminations and 60,680 optical switches, implying 61% of a hypothetical 100,000-unit market. Treat the 22% weight as a subjective upside regime, with correlated demand and qualification risk.

Separately, 8M new external packages at $200 and 50% contribution, less 5M displaced DSPs and 4M displaced lasers, add $1.04B sales and $457M pretax profit. After tax, $160M equipment and 16% working capital against an $800M gross ramp, owners gain $96M or seven cents per share. With those offsets fixed and half the gross ramp funded last year, roughly 26M incremental packages would be needed to cover the $960M shortfall. Require named qualifications, external orders, yields and net attach before crediting this. Exclude internal transfers, existing engines, OCS and the modeled overhead savings.

#### Cash-derived exits

Use a subjective one-in-four interruption prior plus three points for capacity exposure. About 30% of survivors break out. Hold those operating weights constant across branches. Extend FY2033 sales and operating expenses one year at 4.5/11/14.5%, reaching $67.71B standalone and $89.10B combined Base sales in FY2034. Grow operating profit for three more years at 4.5/11/14.5% on 16/28/35% incremental returns, then four years at 3.5/6.5/8% on 14/21/25%. Mature growth is 2.5/3/3.5% on 13/16/19% returns. Deduct growth divided by incremental return from distributable profit. Two more refresh cycles allow design reuse, while second sourcing limits long-run excess returns.

Start with December 24 equity beta 2.396 on $146.94B basic capitalization. Strip estimated net debt of $743M and fade over seven years toward the cash-adjusted AVGO and ANET median, a custom silicon and networking proxy. Use December 24 [Treasury](https://fred.stlouisfed.org/series/DGS10) 5.04% and a 4.465% premium proxy, fading rates over five years toward the [2023 and 2024 pairs](https://pages.stern.nyu.edu/~adamodar/pdfiles/country/val2dayEurope2026.pdf#page=43) of 3.88/4.60% and 4.48/4.33%. This short post-reset window is uncertain. Discount rates fall from 15.01% to 11.30%. Each exit equals subsequent discounted operations plus accumulated net cash. Add distributed dividends separately.

Compare FY2025 incremental returns from [Arista](https://www.sec.gov/Archives/edgar/data/1596532/000119312526158961/d65447dars.pdf) and [NXP](https://www.sec.gov/Archives/edgar/data/1413447/000141344726000027/nxp10-k2025.pdf). Use change in operating profit taxed at 16% including acquisitions. Divide by net equipment and intangible investment after D&A, plus receivable and inventory absorption less payable financing, plus net cash acquisitions. USD millions give $765.66 / ($46.9 + $898.4 + $300) or 61.5%, and −$310.8 / ($−295 + $401 + $1,175) or −24.3%. NXP groups other current assets and accruals with trade balances. Exclude deferred revenue funding. These cyclical extremes offer little precision for mature returns. The 16% Base assumption requires sustained design reuse above the cost of capital.

Keep the dashboard’s FY2031 adjusted EPS denominator. Within each regime average January 2032 equity plus distributions at 75% completion. Discount the extra 0.101 year at 12%, then divide by the engine’s five-year dividend factor and weighted FY2031 EPS. This equivalent multiple is specific to the five-year setting. The dashboard reproduces hurdle value but compresses event dispersion. Use dated outcomes for other horizons. The equivalent margin preserves expected EPS on weighted shares.

### 4.2 Bull Case – Custom AI & Optics Operating Leverage

- JSON mapping:
    - `prob`: 0.22
    - `growth.epsCagr`: 0.489476617 (Years 3–5, `nearTermCagr` 0.550950017 for 2 years)
    - `valuation.exitPe`: 19.244037

High optical content or more XPU sockets sustain share gains. Mix 75% completion and 25% standalone per share. The FY31 adjusted EPS denominator carries a five-year equivalent multiple from the dated FY32 total payoff. See §4.1. FY2031 adjusted EPS standalone / close is $31.07 / $28.33.

### 4.3 Base Case – FY2028 Ramp Then Per-Share Normalization

- JSON mapping:
    - `prob`: 0.5
    - `growth.epsCagr`: 0.311143306 (Years 3–5, `nearTermCagr` 0.439764125 for 2 years)
    - `valuation.exitPe`: 16.271992

Two optical ramps and design reuse, partly offset by foundry commitments. Mix 75% completion and 25% standalone per share. The FY31 adjusted EPS denominator carries a five-year equivalent multiple from the dated FY32 total payoff. See §4.1. FY2031 adjusted EPS standalone / close is $18.09 / $16.71.

### 4.4 Bear Case – Customer Economics & Cycle Digestion

- JSON mapping:
    - `prob`: 0.28
    - `growth.epsCagr`: -0.001461843 (Years 3–5, `nearTermCagr` 0.314106134 for 2 years)
    - `valuation.exitPe`: 12.893931

Dual sourcing and underutilized fabs cut gross profit. Mix 75% completion and 25% standalone per share. The FY31 adjusted EPS denominator carries a five-year equivalent multiple from the dated FY32 total payoff. See §4.1. FY2031 adjusted EPS standalone / close is $6.50 / $6.20.

---

## 5. Quantitative Summary & Model Check

Pipeline-owned outputs computed by `scripts/analysis/sync_configs.py --ticker MRVL` and the frontend decision engine — see `data/analysis/MRVL.json`:

- Expected annualized return: `derived.expectedCagr`
- Expected exit multiple: `derived.expectedMultiple`
- Fair value range: `derived.fairValueRange`; dated `V_buy` / `V_fair` outputs appear in §8.2 and `decision_journal`
- Kelly outputs: `derived.kelly.fullKelly` and `derived.kelly.scaledKelly`

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5% (`SP500`)
- Target (hurdle) CAGR: 12.0%
- Commentary:
    - Post-sync results are recorded only in §8.2 and `decision_journal`. Entry requires both valuation clearance and continued fundamental quality; a positive scratch expectation alone is not a purchase instruction.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 0% (`WATCH` — zero shares)
    - Max allowed: 5% (`position.constraints.maxWeight = 0.05`, probation watchlist tier)
    - Model-justified max: see `data/analysis/MRVL.json` `derived.kelly.scaledKelly`
- Entry / add rules:
    - Consider a starter only below the current Gate 2 `V_buy` with expected CAGR at least 12%, positive scaled Kelly, and no deterioration in customer economics, warrant/SBC-adjusted per-share results, purchase-commitment coverage, or acquisition execution.
    - Recalculate after Q4/FY2027 results rather than anchoring to the onboarding snapshot.
- Trim / exit rules:
    - Any future holding would be reassessed on a Gate 1 thesis break, structural customer loss, persistent per-share/cash-conversion deterioration, failed acquisition integration, or expected CAGR below the 6.5% benchmark.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Nasdaq common stock with large institutional trading volume; ordinary watchlist-sized orders should not face a capacity constraint. High beta and large weekly shocks argue against market orders during event volatility.
- Execution notes:
    - Not applicable while `WATCH` at zero shares. Any future order would use limit-based execution rather than chase a guidance or transaction rebound.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - Data-center and communications/other revenue, custom-program ramps, scale-up optics annualized run rate, customer/distributor concentration, Celestial/XConn contribution, and Lumentum milestones.
- Financials:
    - GAAP/non-GAAP gross and operating margins, EPS bridge, warrant revenue reductions, SBC, fully diluted shares, OCF, capex, FCF, factoring, inventory, purchase commitments, debt, and incremental ROIC.
- Qualitative:
    - Customer in-sourcing, export restrictions, competitive design wins, acquisition integration, ASU 2025-04, legal/indemnity developments, and official transaction outcomes.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - FY2028 revenue/EPS exceed the current outlook, scale-up optics exceeds its run-rate milestone, FCF conversion improves, and per-share growth remains strong after warrants/SBC and acquisition issuance.
- Signals toward Bear:
    - Guidance cuts, customer/program losses, adverse warrant economics, rising commitments with weaker orders, margin/FCF deterioration, or integration/dilution materially worse than expected.
- Signals we remain in Base:
    - FY2028 results near the current outlook followed by normalization, stable customer economics, competent integration, and gradually improving normalized cash conversion.

---

## 8. Evidence Log & Updates

Detailed evidence is maintained in `data/analysis/MRVL.evidence.jsonl`; the initial dossier is [mrvl-initial-thesis.md](../research/tickers/mrvl-initial-thesis.md).

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/MRVL.evidence.jsonl`
- Initial deep-research dossier: `docs/research/tickers/mrvl-initial-thesis.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-26 – First-year earnings checkpoints

Nine months of adjusted EPS of $2.86 plus Q4 guidance of $1.47 ± $0.09 gives $4.24, $4.33 and $4.42 in Bear, Base and Bull. The independent $4.02 cost build remains a downside comparison. Base needs about 75% growth from $4.33 to reach $7.57 in FY28. Bull reaches $8.78. Keep the transaction payoffs, probabilities and sizing hold unchanged.

#### 2026-12-25 – Lumentum completion and standalone cases

At the December 24 snapshot of $163.395, January 2032 is 5.101 years from the December 25 review. The 12% hurdle gives $171.74 standalone versus $159.31 on completion. Across six outcomes, 3/4/5/7-year hurdle values are $165.64/164.65/162.42/155.24. The five-year expected payoff implies 11.87% annualized and $209.98 at 6.5%. The dashboard yields $162.42 hurdle, $208.92 benchmark value and 11.87% expected CAGR. WATCH. No position change.

FY2028 $7.57 versus $8.67 Street reflects $20.90B versus $21.98B and less expense leverage. The automatic FY2027 checkpoint near $5.26 smooths the two-year path. Consensus cannot be inserted at time zero. The trailing GAAP multiple includes acquisition distortions. Cash-derived exits are below the historical lower quartile even in Bull. A one-point rate increase cuts the closing five-year benchmark value from $205.96 to $183.84. The public FY2031 $29.52B cash series still exceeds its own $21.35B OCF. The deal adds sales and factories together.

**Dated direct valuation.** The former $204.09 completion DCF omitted dilution. Correcting ownership alone gives $137.40 on that frozen fiscal-origin plan. Using the December stub, updated balance sheet, reserves and explicit eighth year gives $156.83 with closing versus $168.89 standalone, or $159.84 weighted. The price implies flat discount rates of 11.53% and 12.01% respectively. A higher mechanical benchmark value does not establish a margin of safety.

**Monitoring.** The smoothed FY2027 checkpoint would imply $2.40 Q4 after nine-month $2.86 versus $1.47 ± $0.09 guidance. Use explicit operating EPS before new purchase accounting. FY2028 thresholds $4.60/5.66/6.66 have exceedance probabilities 100/72/22% within the model. FY2031 thresholds $5.31/5.46/14.80/15.78/25.28/27.34 have probabilities 100/79/72/34.5/22/5.5%. Separate these from adjusted EPS. Joint sizing remains on hold without a qualifying quarterly history and independent validation.

#### 2026-12-24 – Independent five-year review

- At the December 23 snapshot of $160.35, expected wealth fell from 2.3489x to 2.0897x, annualized 18.62% to 15.88%. Geometric return is 9.33%. Hurdle value moved from $213.71 to $190.14 and benchmark value from $274.90 to $244.57. Full Kelly fell from 8.04% to 5.90%, scaled from 2.81% to 2.06% with a 0.8–3.6% sensitivity band. WATCH despite the engine BUY signal because the cash test is weaker. No risk-policy change.
- The frozen forecast used a provisional FY2027 starting level. The published engine retains the $3.65 trailing basis so Y2 and Y5 match FY2028 and FY2031. Its smoothed Y1 $5.30 exceeds the explicit $4.33 and must not be used as quarterly guidance. FY2028 management EPS of $9 on $22B would need 44.8% operating margin at 13% tax, $150M net expense and 939M shares. At 59.5% gross, opex must stay near $3.23B versus $3.87B modeled. FY2028 consensus of $8.67 on $21.98B requires about 43.2% operating margin on 939M shares at 13% tax versus modeled 40.5%. Historical trailing GAAP P25 of 31.21x and median 57.62x embed distorted earnings. Even Bull uses a lower multiple on adjusted profits.
- December 24 public fiscal estimates of $2.18/5.70/9.90/16.18/29.52B average $12.70B versus $8.43B independently. They imply FY2031 FCF of $29.52B versus $21.35B OCF. The series fails the positive-capex identity in both final years. At $80.3B revenue and 4.5% capex that FCF requires $33.13B OCF. Treat the series as unverified. At 12%/3%, the independent mechanical cash value is $128.23 versus $35.32 historical and $66.08 using vendor sales with historical conversion. The quote requires 65.7% annual per-share FCF growth from FY2026 versus 57.0% modeled. FY2026 historical FCF margin was 17.0%. The forecast reaches 31.4% as adjusted operating leverage improves and capex normalizes. The cash model assigns a full year to the nearly completed first period and drops immediately to mature growth after FY2031.

#### 2026-12-22 – Initial Watchlist Onboarding (`/watchlist-add MRVL`)

- What happened:
    - Completed the Stage 0 business gate, FY2026 10-K footnote audit, Q3 FY2027 filing/earnings review, Lumentum S-4/deck review, AVGO/CRDO peer comparison, price-shock reaction function, red team, and source-only local independent confirmation; no subagent was used.
    - The dated December 21 vendor snapshot was price US$171.8299, trailing GAAP EPS US$1.59, trailing P/E 108.07×, forward EPS US$8.66589, forward P/E 19.83×, market cap US$154.525bn, and EV US$155.235bn. These are historical inputs to this entry, not living assumptions elsewhere in the thesis.
    - EPS override is US$3.65 from trailing non-GAAP EPS; trailing GAAP EPS is US$1.60. FY2026 GAAP contains the automotive Ethernet gain, while non-GAAP excludes recurring SBC. Forward EPS is not substituted.
    - Static secondary valuation: TTM FCF US$1.8153bn gives EV/FCF approximately 85.5×; subtracting TTM SBC US$976.2m leaves US$839.1m and EV/(FCF−SBC) approximately 185.0×. These are backward-looking checks, not normalized forward yields.
    - Actual synced engine outputs at price **US$171.34**: **Zone BUY**, `expectedMultiple = 2.1982×`, `expectedCagr = 17.06%` (geometric 10.11%), `V_buy = US$213.71`,`V_fair = US$274.90`, `fullKelly = 6.69%`, and `scaledKelly = 3.34%`; recommended weight was 3.3%, below the 5.0% cap. `market.eps` remains vendor GAAP US$1.59 while the effective model EPS is the sourced US$3.65 override. `market.dividendYield = 0.14` is in percent, raw-close price basis was verified, and history EPS is point-in-time certified. Market data refreshed on 2026-12-21, but upstream `nextEarningsDate` remained stale at 2026-12-01.
    - Hygiene triage: `EPS_OVERRIDE_DRIFT` (+129.6% versus GAAP) is intentional and dated 2026-12-22; it replaces the divestiture-distorted GAAP basis with transparent trailing non-GAAP EPS, not owner earnings. `FWD_EPS_DIVERGENCE` (+137.4%) is rejected because forward substitution double-counts the modeled ramp. `FCF_EPS_DIVERGENCE` (FCF/NI 52%; SBC-adjusted FCF/EPS 25%) is a genuine quality warning addressed by the FCF/SBC cross-check and monitoring, not by bending scenarios. `STREET_REVISION_SHIFT` supports near-term momentum but does not justify automatic upside revisions.
    - Calibration triage: `SCENARIO_CONSENSUS_GAP` is explicit—Base reaches FY2028 consensus at Year 2, then fades to 18% because customer programs, warrants/SBC, integration, and cyclicality make the 54.08% near-term CAGR inappropriate for Years 3–5. `EXIT_PE_ANCHOR_DRIFT` is accepted: Bull 30× deliberately de-rates from the effective current multiple and sits near the GAAP-history P25; historical GAAP multiples are distorted by trough/negative earnings and are not directly comparable with normalized non-GAAP EPS. `TAIL_TRIPLE_COUNT` was resolved by correcting the initial 20%/50%/30% weights to repository-standard 20%/55%/25%; Bear growth and exit assumptions remain unchanged, and the correction is not new fundamental evidence or an attempt to create a BUY result.
    - `JOURNAL_ACTION_CONFLICT` is explicit: `/watchlist-add` mandates zero shares, so the model BUY zone is not an executed trade. No cap/Kelly breach occurred. The generated checkpoints label Base Year 1 as FY2027 US$5.62 and Year 2 as FY2028 US$8.67; the FY2028 label matches the vendor FY2028 consensus level, so there is **no level-versus-label lag**. The smooth two-year CAGR makes Year 1 differ from the lower FY2027 vendor estimate, which is an interpolation choice to monitor rather than a checkpoint-label error.
- Impact on scenarios:
    - Initialized Bull 0.20 (65% near-term / 45% fade / 30×), Base 0.55 (54.0849258804% near-term / 18% fade / 22×), and Bear 0.25 (35% near-term / −5% fade / 14×). Source-only independent review corrected the initial 20%/50%/30% weights to the repository-standard 20%/55%/25% to avoid stacking a 30% Bear probability on negative terminal growth and a low exit P/E; this is a calibration correction, not new fundamental evidence. `thesis_intact_probability = 0.72` came from explicit primary-source review, independently of legacy probability 0.60 and confidence 0.70.
- Impact on assumptions:
    - Base reaches dated FY2028 consensus EPS and then fades deliberately. S-4 standalone/combined projections are not treated as public guidance. Extreme catastrophes are outside modeled Bear where appropriate to avoid tail triple-counting.
- Action:
    - `WATCH` (0 shares); next internal review on 2027-03-15 after anticipated Q4/FY2027 results. March 15 is not represented as an announced earnings date.
- TODO:
    - Verify Q4 guidance, FY2028 outlook, warrant accounting, SBC/dilution, commitments, normalized FCF, customer concentration, and Lumentum closing conditions before any entry decision.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - Revenue, margin, and fully diluted per-share economics associated with each customer-warrant tranche; ASU 2025-04 transition effects.
    - Firm-order coverage and cancellation exposure behind the US$12.0912bn foundry/test/assembly commitment.
    - Celestial/XConn/Lumentum incremental ROIC, integration, dilution, and specialized-manufacturing execution.
    - Customer identities, program durations, second-source arrangements, and pricing behind concentration disclosures.
    - Normalized FCF and SBC-adjusted FCF that will accompany FY2028 non-GAAP EPS near management's outlook.
    - Six weekly price shocks remain unattributed; routine November board appointments do not explain the November decline.
    - The independent confirmation was source-only/local with no fresh-subagent Blind Checker.
- Planned research:
    - Read the Q4/FY2027 release, transcript, and annual filing when available; reconcile guidance, warrant accounting, SBC, dilution, cash flow, commitments, and scenario checkpoints.
    - Review Lumentum closing/integration disclosures and replace transaction-deck expectations with realized revenue, manufacturing, cost synergy, and FCF evidence.
    - Recalculate normalized EV/FCF and SBC-adjusted owner earnings after the FY2028 ramp rather than capitalizing trailing cash flow or non-GAAP EPS alone.
