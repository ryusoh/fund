# PLAB – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: PLAB – Photronics, Inc.
- **Date**: 2026-12-24
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5% (SP500)
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: none yet; no sufficiently specific existing industry thesis
- **Findings docs**: [initial thesis](../research/tickers/plab-initial-thesis.md) (2026-12-23; four research tracks plus fresh-context direct-source review of 13 claim groups and orchestrator filing-adapter reproduction)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Watchlist: 0 shares (tracked via `data/analysis/watchlist.json`); live portfolio data is pipeline-owned — see `data/analysis/PLAB.json`.
    - Constraints: min 0%, max 5%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/PLAB.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **IC photomasks:** high-end (28 nm and smaller) and mainstream (32 nm and above) masks used in semiconductor lithography. FY2026 IC revenue was USD 625.696M, with high-end IC at USD 268.636M and mainstream IC at USD 357.060M.
    - **FPD photomasks:** high-end G10.5+, AMOLED and LTPS masks plus mainstream display masks. FY2026 FPD revenue was USD 245.688M.
    - Photronics operates as one reportable segment and a pure-play merchant supplier. Its value proposition is qualified manufacturing, confidential design handling, rapid delivery, process learning, and regional customer service rather than upstream mask-blank ownership.
- Geography / customer concentration:
    - FY2026 revenue origin: Taiwan 31.6%, China 26.9%, Korea 19.6%, US 17.3%.
    - Customer A/B represented approximately 16%/13% of revenue; the top five approximately 49%. Customer A represented 25% of net AR.
    - A related-party customer generated USD 141.0M of revenue and USD 46.6M of related AR; the filing does not explicitly map it to Customer A or B.
- Business model in one sentence:
    - Manufactures customized, design-specific photomasks whose demand follows customer design releases, node migrations, capacity expansions, and qualification wins, with high fixed costs amplifying utilization changes.

### 1.2 Why this is in my universe

- Thesis type:
    - Watchlist cyclical/capital-intensity underwriting: a real high-end merchant-mask franchise undergoing a large expansion while growth, margins, and FCF move in the wrong direction.
- My edge / variant perception vs market:
    - The market can be right about the near-term earnings reset yet too dismissive of qualification barriers and identifiable capacity ramps. Conversely, low headline P/E and consolidated net cash can overstate attributable shareholder economics because of JV/NCI ownership and investment-year cash demands.
    - The key distinction is **high-end revenue growth versus returns on the enlarged capital base**. Record high-end revenue alone is not a buy signal if depreciation, overhead, underutilization, and customer design timing prevent per-share value creation.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/PLAB.json` (`market` auto-refreshed by `sync_configs`; `derived` recomputed from scenarios and market data) and the analysis lab. Dated prices and valuations belong only in §8.2 and `decision_journal`.

Valuation-relevant accounting basis:

- `model.preferences.overrides.eps` is pinned to **USD 2.09**, FY2026 GAAP and non-GAAP diluted EPS. The initial read-only Yahoo trailing-EPS field of USD 2.84 conflicted with the filing-based result and is not used as the model base.
- Consolidated cash and EBITDA are not treated as wholly attributable to PLAB shareholders. NCI received USD 55.352M of FY2026 net income and carried USD 474.422M of equity; the Q4 release associated USD 528.8M of USD 639.9M cash plus short-term investments with 50.01%-owned JVs.
- No consolidated net-cash-per-share addition is made to scenario terminal values. JV cash is not assumed inaccessible, but ownership attribution and jurisdiction remain unresolved enough to withhold that credit.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **Qualification and correlation:** customer-specific process qualification, confidential design handling, yield learning, and process-of-record status create switching friction.
    - **Delivery and local service:** short order-to-shipment windows and regional facilities favor suppliers embedded near customers.
    - **Manufacturing breadth:** eleven facilities span high-end/mainstream IC and FPD masks, offering a broad merchant footprint.
- Moat durability / erosion paths:
    - Customers commonly multi-source, captive fabs retain strategic masks, and pricing is individually negotiated. The company itself cites continuing price pressure.
    - Proprietary know-how matters more than patent exclusivity; competitors can independently develop similar processes.
    - “High-end IC” means 28 nm and smaller, including mature 22/28 nm production. It does not establish EUV-volume revenue or leading-edge materials control.

### 2.2 Unit economics & returns

- Unit / contract economics:
    - Mask ASPs generally rise with technical complexity, but writers, inspection, repair, cleanrooms, qualification, labor, and depreciation can absorb that benefit.
    - Most contracts recognize revenue over time using cost-based input estimates. FY2026 contract assets were modest at USD 12.884M; clean audits do not support an aggressive-accounting thesis.
- Returns on capital:
    - FY2024–FY2026 revenue was nearly flat, while operating income declined 15.1% and capex nearly doubled. FY2026 net PP&E rose 25.3% to USD 1.071B against 2.6% revenue growth.
    - FY2026 conventional FCF was USD 44.666M and FCF after SBC USD 30.507M. FY2027 capex guidance of USD 300–350M can make investment-year FCF negative.
- Cyclicality:
    - Demand follows new designs and capacity expansions more than wafer volume alone, but typical backlog is short and current-quarter orders dominate. High fixed costs amplify delayed design releases and underutilization.
- QMJ Quality Scorecard:
    - **Profitability & cash conversion:** FY2026 operating margin was 21.6%, but FCF conversion deteriorated sharply as capex rose; SBC is not added back in the company’s non-GAAP bridge.
    - **Profitability growth:** high-end IC grew 12.4%, but total operating income and margins declined; mix growth has not yet produced economic leverage.
    - **Safety:** substantial cash/investments, low lease debt, and undrawn facilities reduce forced-financing risk; JV/NCI attribution and Taiwan/China concentration limit the apparent cushion.
    - **Payout & dilution discipline:** FY2025 repurchases were USD 97.4M, but FY2026 had none and shares outstanding rose. The remaining USD 27.6M authorization is not a near-term catalyst by itself.

#### Peer comparison (3 direct competitors)

Latest complete fiscal years are used where possible; TMC uses 9M26. ROIC/proxy definitions and valuation dates differ as labeled in the [research dossier](../research/tickers/plab-initial-thesis.md).

| Company  |                     Revenue CAGR |   Gross / Op / FCF Margin |                       ROIC or proxy |    Net Debt / EBITDA | P/B / P/E         | Moat Edge vs. PLAB                                                                 |
| -------- | -------------------------------: | ------------------------: | ----------------------------------: | -------------------: | ----------------- | ---------------------------------------------------------------------------------- |
| **PLAB** |                 **0.3% FY24–26** |  **32.9% / 21.6% / 5.1%** |           **12.4% calculated ROIC** |           **−1.88×** | **0.82× / 8.9×**  | Pure-play merchant breadth, 11 facilities, qualification/local service.            |
| **HOYA** |                **11.5% FY24–26** |   **N/D / 30.1% / 23.4%** |       **21.1% disclosed FY25 ROIC** |           **−1.55×** | **8.08× / 32.6×** | Stronger upstream EUV blanks, low-defect/phase-shift products, High-NA validation. |
| **DNP**  |                 **3.0% FY24–26** |  **24.2% / 6.7% / −1.3%** |              **8.9% disclosed ROE** |            **0.13×** | **0.95× / 10.9×** | EUV development and 1 nm-generation imec cooperation; mask returns undisclosed.    |
| **TMC**  | **Not verified; 9M26 −2.7% YoY** | **12.4% / −5.0% / 12.0%** | **Negative operating-return proxy** | **4.55× annualized** | **1.55× / NM**    | Regional mature-node niche; no leading-edge materials advantage.                   |

- Better-rival check:
    - HOYA has superior technology and returns at a much richer valuation. DNP is closer on headline multiples but not pure-play; TMC’s operating losses, leverage, and disposal gains make it a poor anchor. No rival is an obvious same-price, same-purity substitute.

### 2.3 Management & capital allocation

- Management quality:
    - Q2 FY2026 missed guidance as design releases slipped; Q3 recovered some delays and beat guidance; Q4 landed within guidance. This supports a mixed but responsive execution record rather than either infallibility or persistent failure.
    - Management consistently sustained high-end investment through the slowdown, but tight memory conditions and capacity/infrastructure spending now weigh on visibility and margins.
- Capital allocation:
    - Capex rose at a 9.7% CAGR versus 1.3% revenue CAGR over FY2019–FY2026. Allen, Korea, Boise, Taiwan, and display projects are identifiable, but project-level ROIC is undisclosed.
    - FY2025’s USD 97.4M repurchase shows willingness to return capital; FY2026’s pause is defensible only if organic projects earn adequate returns.
- Alignment:
    - The related-party customer is disclosed and described as arm’s-length, but dependence and negotiating leverage remain watch items. The executive incentive framework uses gross margin and operating income rather than an explicit ROIC/FCF hurdle.

#### Cross-quarter management claim tracker

| Quarter / Event | Operating Question           | Management Claim & Conditions                                                                                                  | Subsequent Actions & Verified Outcome                                        | Delta                                                         |
| --------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------- | ------------------------------------------------------------- |
| Q1 FY2026       | High-end and expansion       | Second consecutive high-end-IC record; expansions on track.                                                                    | Q2 high-end narrative continued but revenue/EPS missed guidance.             | `continued` operationally, weakened near-term                 |
| Q2 FY2026       | Design-release timing        | Utilization, launch timing, memory constraints, OEM costs, and geopolitics delayed releases; long-term demand remained strong. | Q3 disclosed recovery of some delayed releases.                              | `narrowed` as a temporary-timing explanation gained support   |
| Q3 FY2026       | High-end mix and execution   | Some delayed releases recovered; high-end IC reached 44% of IC; US/Korea investments on track.                                 | Q4 high-end IC reached USD 72.2M and revenue exceeded the guidance midpoint. | `strengthened` for revenue, not margin                        |
| Q4 FY2026       | FY2027 visibility and US mix | Memory constraints reduce visibility; Allen shipments and Boise positioning should lift US share during FY2027.                | Q1 guide reset to 14–18% operating margin; US-share prediction remains open. | `continued` on investment, `unverified` on US revenue outcome |

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - High-end IC design releases and node migration, especially conversion of Allen/Korea/Boise/Taiwan projects into utilized, qualified production.
    - Mainstream IC stabilization and FPD resilience.
    - US regionalization and customer diversification beyond the largest accounts.
- Price / mix:
    - High-end IC growing faster than mainstream, with actual pricing-versus-mix discipline rather than assuming the “high-end” label guarantees rents.
- Margin drivers:
    - Utilization absorption of depreciation, overhead, labor, enterprise infrastructure, and end-of-life tool upgrades.
- Balance sheet:
    - Parent-accessible liquidity, JV dividend upstreaming, and disciplined funding of USD 300–350M FY2027 capex.
- Optionality:
    - Silicon photonics, storage, ≤8 nm capability, initial EUV investment, and advanced displays. None receives quantified revenue credit before disclosure.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Inadequate returns on a much larger fixed-asset base.
    - Customer multi-sourcing, captive-mask retention, and limited pricing power.
    - Customer A/B and related-party concentration; Taiwan/China operational and cash-access exposure.
- Financial risks:
    - Negative investment-year FCF, unpaid capex, and depreciation/overhead absorption.
    - Consolidated EBITDA/cash/FCF partly attributable to NCI rather than PLAB shareholders.
    - Capital commitments and accrued equipment liabilities limiting flexibility.
- Governance / headline risks:
    - Related-party dependence and incentives that do not explicitly charge management for capital employed.
    - Cooper shareholder class action: no accrued liability and no estimable range; monitor without alleging misconduct.
    - Xiamen facility expiry inconsistency and unreviewed revolver covenants.
- Explicit thesis-kill triggers:
    - High-end revenue grows while gross/operating margins remain structurally depressed and FY2027–FY2028 FCF fails to recover.
    - A major customer loss or related-party receivable deterioration coincides with underutilized new capacity.
    - Material impairment/restatement, adverse control opinion, or evidence that capacity expansions lack customer-backed demand.
    - Cross-strait or export-control events that materially impair production, cash access, or asset recoverability.

#### Market reaction function (historical shocks)

| Period     |   Move | Catalyst                                                                             | Noise vs. Thesis-Killer                                                   |
| ---------- | -----: | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- |
| 2025-05-28 | −15.6% | Q2 weakness, lower Q3 guide, immediate CEO transition.                               | Cyclical reset, not franchise-killer.                                     |
| 2025-08-27 |  +7.6% | Q3 exceeded expectations; Q4 guide did not accelerate.                               | Mostly relief/noise.                                                      |
| 2025-12-10 | +45.4% | Record high-end revenue and stronger Q1 revenue guide despite mixed FY fundamentals. | Large rerating outlier.                                                   |
| 2026-02-25 | +14.7% | Q1 growth and high-end record; Q2 guide implied normalization.                       | Positive reaction vulnerable to reversal.                                 |
| 2026-02-26 | −11.3% | Reversal without a new company primary catalyst.                                     | Noise/post-earnings reversal.                                             |
| 2026-05-28 | −36.4% | Q2 slowdown, delayed designs, memory constraints, lower margin guide.                | Thesis-warning; permanent-damage reading later weakened.                  |
| 2026-12-09 | −22.9% | Strong Q4/high-end revenue but weak Q1 margin/EPS guide.                             | Kills automatic near-term mix-to-margin linkage, not the whole franchise. |

- Short-term price drivers vs. long-term fundamentals:
    - Forward operating-margin guidance dominates record-high-end headlines. Long-term value depends on whether high-end growth offsets utilization, depreciation/overhead, and customer design-release timing.

---

## 4. Scenario Design – Fermat–Pascal Three States

> **Base-rate check:** PLAB’s durable franchise and clean balance sheet support a meaningful Base/Bull union, while nearly flat two-year revenue, falling margins, high fixed costs, concentration, geopolitical exposure, and the capex step-change justify a 30% Bear state. Probabilities were set before final price/Kelly inspection rather than copied from the 20/55/25 template.

### 4.1 Shared baseline assumptions

- Starting EPS: **USD 2.09** (`model.preferences.overrides.eps`), FY2026 GAAP and non-GAAP diluted EPS.
- Starting PE: calculated by the engine from live pipeline price and the EPS override; dated values are logged only in §8.2.
- Time horizon: five years, with one near-term annual stage followed by a four-year fade.
- Balance sheet / share count:
    - No consolidated net-cash-per-share addition. No explicit future buyback or dilution benefit is assumed; per-share outcomes must be supported by actual EPS.
- Macro / regime assumptions:
    - Global expansion/normal/recession states proxy the semiconductor/design cycle. PLAB is not forced into an AI-only regime because its AI and advanced-packaging exposure is unquantified.
- Secondary valuation cross-check:
    - Use EV/EBITDA including book NCI alongside market-cap/FCF and filing-EPS P/E. This catches the optical cheapness of consolidated EBITDA while exposing weak FCF conversion. The dated arithmetic is logged in §8.2; no additional FCF multiple penalty is stacked onto the scenario terminal values.

### 4.2 Bull Case – High-End Ramp Earns Returns

- JSON mapping:
    - `prob`: 0.20
    - `growth.nearTermCagr`: -0.10 for 1.0 year
    - `growth.epsCagr`: 0.13 for the remaining four years
    - `valuation.exitPe`: 18

#### 4.2.1 Narrative (world description)

- Q1 FY2027 proves cyclical rather than structural. Allen, Korea, Boise, Taiwan, and display investments convert into utilized high-end capacity; not every project must succeed.
- High-end IC continues outgrowing mainstream, margins recover as depreciation/overhead is absorbed, and FCF inflects after the buildout.

#### 4.2.2 Key assumptions

- Revenue / volume: identifiable silicon-photonics, storage, regionalization, ≤8 nm capability, and display ramps produce real customer demand.
- Margin structure: high-end mix plus utilization restores economic leverage without requiring disclosed EUV leadership.
- Capital allocation: liquidity funds the buildout without forced financing; later FCF permits renewed per-share capital returns.

#### 4.2.3 Why these numbers are reasonable

- EPS CAGR rationale (13%): Year-1 −10% assumes substantial recovery after the weak Q1 guide; +13% thereafter reflects high-end growth and operating leverage. Terminal EPS is approximately **USD 3.0669**.
- Exit PE rationale (18x): 18× credits a durable qualified franchise and recovery, below higher-quality upstream/AI beneficiaries but above a cyclical no-recovery multiple. Terminal value is approximately **USD 55.2046**.

#### 4.2.4 Evidence & supporting material (Bull)

- FY2026 high-end IC +12.4%, Q4 high-end IC USD 72.2M, strong liquidity, clean audits, identifiable expansion paths, and FY2025 repurchases. See `data/analysis/PLAB.evidence.jsonl` and the [initial dossier](../research/tickers/plab-initial-thesis.md).

---

### 4.3 Base Case – Investment Digestion and Gradual Recovery

- JSON mapping:
    - `prob`: 0.50
    - `growth.nearTermCagr`: -0.20 for 1.0 year
    - `growth.epsCagr`: 0.07 for the remaining four years
    - `valuation.exitPe`: 14

#### 4.3.1 Narrative (world description)

- Q1 is the earnings low point, followed by partial recovery. High-end grows faster than mainstream, new capacity is absorbed gradually, and shareholder returns remain constrained by capital intensity.

#### 4.3.2 Key assumptions

- Revenue / volume: no heroic AI/EUV attribution; existing high-end trajectory and regional projects support moderate growth.
- Margin structure: later-quarter recovery avoids annualizing Q1’s trough economics, but margins do not immediately return to FY2024 levels.
- Capital allocation: capex remains elevated, FCF recovery is gradual, and buybacks stay secondary to organic funding.

#### 4.3.3 Why these numbers are reasonable

- EPS CAGR rationale (7%): Year-1 −20% sits between annualizing the Q1 reset and assuming immediate full recovery; +7% thereafter is above VT’s mature 5% Base but well below high-growth semiconductor peers. Terminal EPS is approximately **USD 2.1917**.
- Exit PE rationale (14x): 14× reflects moderate growth and real franchise value alongside customer concentration and capital intensity. Terminal value is approximately **USD 30.6831**.
- Explicit analyst bridge, not company guidance:
    - FY2027 revenue of roughly **USD 850–890M** and operating margin of **17–19%** define the reset year after the weak Q1 guide.
    - FY2028–FY2031 revenue growth of **3–5%**, operating-margin recovery toward **22–24%** (below FY2024’s 25.6%), stable diluted shares, and no worse NCI attribution support 7% attributable-EPS growth.
    - FY2027 OCF may remain below capex. Terminal conventional FCF conversion recovers only toward **60–70%**, without a separate net-cash addition.
    - The 14× exit is a **recovered-franchise assumption** near the historical P75 of 13.79×, not a multiple justified by current FCF. §5.2 tests lower multiples rather than hiding this optimism.

#### 4.3.4 Evidence & supporting material (Base)

- Q2 delay/Q3 recovery sequence, FY2026 high-end mix, Q1 FY2027 guidance, capex plan, and mixed management guidance record. See the [initial dossier](../research/tickers/plab-initial-thesis.md).

---

### 4.4 Bear Case – Capital Intensity Outruns Mask Economics

- JSON mapping:
    - `prob`: 0.30
    - `growth.nearTermCagr`: -0.35 for 1.0 year
    - `growth.epsCagr`: -0.02 for the remaining four years
    - `valuation.exitPe`: 10

#### 4.4.1 Narrative (world description)

- Customer design delays, low growth, underutilization, depreciation, overhead, and limited pricing power keep returns below the cost of the enlarged asset base.

#### 4.4.2 Key assumptions

- Revenue / volume: high-end growth is insufficient to offset mainstream weakness and customer timing; new projects reach inadequate utilization.
- Margin structure: Q1-like economics persist longer, with no quick return to prior margins.
- Capital allocation: capex and commitments absorb cash, buybacks remain paused, and NCI limits the benefit of consolidated liquidity.

#### 4.4.3 Why these numbers are reasonable

- EPS CAGR rationale (-2%): Year-1 −35% approximates the severity implied by annualizing weak Q1 guidance; −2% thereafter represents prolonged inadequate returns rather than business extinction. Terminal EPS is approximately **USD 1.2530**.
- Exit PE rationale (10x): 10× is a cyclical capital-intensive multiple, not a distress/fraud assumption. Terminal value is approximately **USD 12.5304**.

#### 4.4.4 Evidence & supporting material (Bear)

- FY2024–FY2026 margin/FCF decline, FY2027 capex and Q1 guidance, customer/geographic concentration, NCI attribution, and historical margin-guided price shocks. See the [initial dossier](../research/tickers/plab-initial-thesis.md).

#### 4.4.5 Tail risks beyond modeled Bear

- Cross-strait conflict, severe earthquakes, export restrictions, customer-related governance shocks, or asset impairment materially impairing production and cash access.

---

## 5. Quantitative Summary & Model Check

Pipeline-owned outputs computed by `scripts/analysis/sync_configs.py --ticker PLAB` and the frontend decision engine:

- Expected annualized return (CAGR): see `data/analysis/PLAB.json` `derived.expectedCagr`.
- Expected exit multiple: see `data/analysis/PLAB.json` `derived.expectedMultiple`.
- Fair value range today: see `data/analysis/PLAB.json` `derived.fairValueRange` and the dated §8.2 snapshot.
- Kelly outputs: see `data/analysis/PLAB.json` `derived.kelly.fullKelly` and `derived.kelly.scaledKelly`.

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5% (SP500).
- Target (hurdle) CAGR: 12%.
- Commentary:
    - `WATCH` requires both a sufficient expected return and evidence that expansion can earn adequate per-share returns. The 2026-12-23 initial expected CAGR of 10.03% is below the 12% hurdle; the dated result and sensitivity range are recorded in §8.2.
    - Low headline multiples do not override NCI attribution, FY2027 cash demands, or scenario dispersion.

### 5.2 Terminal-multiple and attributable-cash sensitivities

The terminal-multiple test uses the same engine, price, EPS, horizon, and scenario probabilities while uniformly scaling all three exit multiples so the Base exit equals the stated anchor. This preserves the Bull/Base/Bear relative premiums and exposes how much the live result depends on the recovered-franchise multiple.

| Base exit anchor         | Bull / Base / Bear exit P/E | Expected CAGR | Geometric CAGR | V_buy | V_fair | Full / scaled Kelly | Zone       |
| ------------------------ | --------------------------: | ------------: | -------------: | ----: | -----: | ------------------: | ---------- |
| Live recovered case      |       18.00 / 14.00 / 10.00 |        10.03% |          7.13% | 17.10 |  22.00 |       5.00% / 1.75% | FAIR       |
| Historical median 11.21× |        14.41 / 11.21 / 8.01 |         5.25% |          2.48% | 13.69 |  17.62 |             0% / 0% | RICH       |
| H-model upper 11.20×     |        14.40 / 11.20 / 8.00 |         5.23% |          2.46% | 13.68 |  17.60 |             0% / 0% | RICH       |
| H-model central 8.90×    |         11.44 / 8.90 / 6.36 |         0.50% |         −2.15% | 10.87 |  13.99 |             0% / 0% | OVERVALUED |
| H-model lower 6.70×      |          8.61 / 6.70 / 4.79 |        −5.05% |         −7.55% |  8.19 |  10.53 |             0% / 0% | OVERVALUED |

The live Base exit is therefore an explicit recovery assumption, not a conservative floor. Lower-multiple cases strengthen rather than overturn the zero-share decision.

The cash test distinguishes ownership and capital uses instead of adding all consolidated liquidity:

- Q4’s rounded USD 639.9M cash plus short-term investments less USD 528.8M identified as JV-associated leaves **USD 111.1M**, or **USD 1.90/share** on 58.624M FY2026 diluted shares. “Not JV-associated” does not by itself prove parent-level distributability.
- An illustrative 50.01% economic share of JV-associated cash is **USD 264.45288M**, or **USD 4.51/share**. Together with the non-JV-associated amount, this gives **USD 375.55288M**, or **USD 6.41/share**, before capital uses. NCI equity is not subtracted again after taking the 50.01% share.
- No specific blocked-cash amount was verified, but foreign subsidiaries held USD 504.4M, including USD 409.9M at Taiwan/China JVs. This is an attribution, tax, and jurisdiction uncertainty—not an assertion that all JV cash is inaccessible.
- Subtracting the full consolidated FY2027 capex guide leaves only **USD 25.55288–75.55288M**, or **USD 0.44–1.29/share**, before OCF, other uses, repatriation effects, and NCI funding shares. This residual is an illustrative sensitivity, not verified excess cash.

| Terminal cash add/share | Capital-use assumption | Expected CAGR | V_buy | V_fair | Full / scaled Kelly |
| ----------------------: | ---------------------- | ------------: | ----: | -----: | ------------------: |
|                    0.00 | Live model             |        10.03% | 17.10 |  22.00 |       5.00% / 1.75% |
|                    0.44 | USD 350M FY2027 capex  |        10.35% | 17.35 |  22.32 |       5.54% / 1.94% |
|                    1.29 | USD 300M FY2027 capex  |        10.96% | 17.83 |  22.94 |       6.57% / 2.30% |

The live model retains zero separate terminal-cash credit because the residual is not verified excess/distributable cash and the EPS scenarios already underwrite returns on reinvestment. The sensitivity addresses missed-upside risk without double-counting that reinvestment; even the larger residual case remains below the 12% hurdle.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 0% (`WATCH`, zero shares).
    - Max allowed: 5% (`position.constraints.maxWeight = 0.05`, probation-watchlist discipline; human-owned cap unchanged).
    - Model-justified max: see `data/analysis/PLAB.json` `derived.kelly.scaledKelly`.
- Entry / add rules:
    - Consider entry only when the price is below the engine’s 12%-hurdle boundary **and** high-end growth coincides with margin recovery and credible post-capex cash generation.
    - Any add requires favorable resolution of Q1/FY2027 predictions and evidence of project-level utilization/ROIC rather than record-high-end headlines alone.
- Trim / exit rules:
    - No current holding. Any future position would be exited on Gate 1 thesis break, structural margin/cash-flow failure, major customer/asset impairment, or expected CAGR falling below the benchmark.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - PLAB is NASDAQ-listed with adequate observed share turnover for watchlist-scale execution; check current spread/ADV before any future trade.
- Execution notes:
    - Not applicable at zero shares. Avoid chasing high-end-record gaps because historical reversals and guidance-driven downside are substantial.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - High-end IC revenue, mainstream IC stabilization, FPD revenue, and US revenue share.
    - Allen/Boise/Korea/Taiwan project qualification, shipments, utilization, and any disclosed ≤8 nm/EUV revenue.
    - Customer concentration, related-party revenue/AR, and customer design-release timing.
- Financials:
    - Gross/operating margin, depreciation/overhead absorption, OCF, capex, conventional and SBC-adjusted FCF.
    - Unpaid capex, customer prepayments, JV dividends, NCI share of earnings/cash, and buybacks.
- Qualitative:
    - Memory-supply visibility, export controls, Taiwan/China developments, revolver terms, litigation, audit/control status, and impairment disclosures.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - Q1 beats the guide followed by another sequential margin increase; high-end IC grows at least 15% with gross margin recovering toward 34%; positive investment-year FCF.
    - Disclosed customer-backed ≤8 nm/EUV revenue and JV dividends/buybacks without weakening parent liquidity.
- Signals toward Bear:
    - Q1 misses the guide, high-end IC falls below USD 70M, capex rises above plan, or margins remain depressed as new capacity enters service.
    - OCF remains below capex, major customer/AR deterioration emerges, or impairment/control issues appear.
- Signals we remain in Base:
    - Q1 lands within guidance, high-end IC remains at least USD 70M, capex stays within USD 300–350M, and subsequent quarters recover only gradually.

---

## 8. Evidence Log & Updates

Machine-readable records live in `data/analysis/PLAB.evidence.jsonl`; the dated research record is [plab-initial-thesis.md](../research/tickers/plab-initial-thesis.md).

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/PLAB.evidence.jsonl`
- Initial deep-research dossier: `docs/research/tickers/plab-initial-thesis.md`
- Dated manual predictions: `plab-q1fy27-guide`, `plab-q1fy27-high-end-ic`, `plab-fy27-capex-range`, `plab-fy27-ocf-exceeds-capex`, `plab-fy27-us-share`, and `plab-fy27-bear-eps`.

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-24 – December 9 filing review

**Neutral · WATCH at zero shares.** The [8-K, Items 2.02 and 9.01](https://www.sec.gov/Archives/edgar/data/810136/000114036126047453/plab-20261209.htm) furnished the [release](https://www.sec.gov/Archives/edgar/data/810136/000114036126047453/ef20087395_ex99-1.htm) and [slides](https://www.sec.gov/Archives/edgar/data/810136/000114036126047453/ef20087395_ex99-2.htm) already counted on December 23. The parent filing adds no guidance. The Q1 margin reset and the US revenue-share test in §2.3 remain open.

- **Earnings basis.** FX, tax and noncontrolling-interest adjustments raised Q4 diluted EPS from USD 0.33 to USD 0.55. For FY2026 the adjustments nearly offset, leaving both measures at USD 2.09. Keep that starting point. The refreshed vendor trailing figure of USD 2.84 conflicts with the filing. Its forward field moved from USD 1.73 to USD 2.0767, but the two estimates for the year ending October 2027 still average USD 1.71, down 17.4% over 90 days. Compare that estimate with Year 1 Base of USD 1.67, allowing for uncertain GAAP comparability. The disappearance of `FWD_EPS_DIVERGENCE` gives no evidence of a recovery.
- **Cash conversion.** The [10-K, Items 7 and 8](https://www.sec.gov/Archives/edgar/data/810136/000114036126048501/ef20083462_10k.htm) attributes USD 52.4M of the USD 54.4M rise in operating cash flow to working capital, including unpaid equipment, customer prepayments and FX effects. For the year ended October 31, USD 302.249M of OCF less USD 257.583M of cash capex leaves USD 44.666M, or USD 30.507M after SBC. These amounts represent 25.1% and 17.1% of consolidated net income of USD 178.055M. The dashboard's higher 36.4% and 24.9% ratios compare consolidated cash flows with USD 122.703M of parent earnings. Neither ratio measures cash available to PLAB shareholders.
- **Insider activity.** The [September 24 sale](https://www.sec.gov/Archives/edgar/data/810136/000114036126037873/form4.xml) of 7,500 shares rolled out of the 90-day window. The [September 25](https://www.sec.gov/Archives/edgar/data/810136/000114036126038036/form4.xml) and [September 29](https://www.sec.gov/Archives/edgar/data/810136/000114036126038315/form4.xml) sales total 19,500 shares, with no open-market purchases. The two matching Form 144 notices describe proposed sales and add no executed volume. The dashboard limits annual retrieval to 25 Forms 4 and 15 notices. Across all 64 Forms 4 and 42 notices in [EDGAR submissions](https://data.sec.gov/submissions/CIK0000810136.json) over 365 days, there were 43 open-market sale transactions totaling 506,894 shares and no purchases.
- **Probability decision.** Retain Bull/Base/Bear at 20/50/30. The macro proposal moves ten points from Bear to Base while the evidence signal is slightly negative. No project return or utilization outcome warrants that transfer. Even at 20/60/20, expected CAGR rises only to 10.9%, below the 12% hurdle.
- **Sizing.** At the December 23 close of USD 19.05, the model gives FAIR, 9.61% expected CAGR, 6.73% geometric CAGR, a USD 17.10 hurdle price and USD 22.00 fair value. Varying Bear weight by ±10 points and Base growth by ±3 points gives 6.9–12.9% expected CAGR and 0.1–3.4% scaled Kelly. The central 1.54% sizing estimate does not clear the entry rules in §6.1.
- **Next test.** Review by March 15, 2027. Check Q1 high-end IC revenue against USD 70M and operating margin against 14–18%. A revenue beat with weak margins would leave the return on new capacity unresolved. All six manual forecasts remain open.

#### 2026-12-23 – Initial Watchlist Onboarding

- What happened:
    - Completed four-track initial research and a fresh-context direct-source confirm pass over 13 core claim groups. The filing adapter was reproduced locally; composite-query retrieval scores are disclosed in the dossier rather than overstated.
    - Established the EPS override at USD 2.09, explicit thesis-intact probability at 0.68 from the primary-source business review, and six dated manual predictions. The intact probability is a judgment supported by the strengthened two-sided evidence, not an empirically calibrated frequency.
- Impact on scenarios:
    - Initialized Bull 0.20 / Base 0.50 / Bear 0.30 with one-year near-term CAGRs of −10% / −20% / −35%, four-year fade CAGRs of +13% / +7% / −2%, and exit P/Es of 18× / 14× / 10×.
- Impact on assumptions:
    - Withheld consolidated net-cash-per-share credit because of JV/NCI attribution and jurisdictional uncertainty. No unquantified AI, advanced-packaging, EUV, pricing, buyback, or dilution benefit is included.
- Action:
    - `WATCH`, zero shares. At the generated price of **USD 18.69** (market data timestamp 2026-12-22T19:36:21.889538+00:00), the engine returned **FAIR**, expected multiple **1.6127×**, expected CAGR **10.03%**, geometric CAGR **7.13%**, **V_buy USD 17.10**, and **V_fair USD 22.00**.
    - Full Kelly was **5.00%**, scaled Kelly **1.75%**, and recommended weight **1.7%** against the 5% watchlist cap. Prior sensitivity produced expected CAGR of **7.3%–13.3%** and scaled Kelly of **0.3%–3.6%** (`ROBUST`). Expected CAGR remains below the 12% hurdle, so the model recommendation does not trigger an entry.
    - The same dated snapshot and EPS-override rationale are stored in `decision_journal`; generated history contains 105 price observations from 2024-12-23 through 2026-12-21.
    - Two-sided blind-review revisions added claim-level SEC excerpts and bullish structured evidence, the Base recovery bridge, terminal-multiple and attributable-cash sensitivities, and explicit checkpoint semantics. §5.2 shows that the WATCH decision does not depend on the optimistic recovered-franchise multiple or on adding consolidated cash.
- Checkpoint and calibration semantics:
    - All automatic annual checkpoints resolve from the corresponding 10-K **GAAP diluted EPS attributable to Photronics shareholders**. The 70% Base and 20% Bull values are unconditional tail weights (Base-or-better and Bull), not conditional path probabilities or calibrated hit rates; automatic checkpoints are excluded from Brier scoring.
    - `plab-fy27-bear-eps` adds an explicit 30% unconditional Bear-path test: FY2027 GAAP diluted EPS attributable to Photronics shareholders ≤ USD 1.36.
    - `plab-q1fy27-guide` uses a judgmental 50% joint probability, reduced from 65%. Of the three populated FY2026 quarters, only Q4 landed strictly within all ranges; Q2 missed and Q3 exceeded all ranges, which fails the strict “within” event.
    - No manual predictions have resolved, so Brier score, bias, and hit rate are `n/a`. `CALIBRATION_OVERCONFIDENCE: PASS` is not empirical evidence of reliability.
- Verification limits:
    - Only two FY+1 EPS analysts are available, so `SCENARIO_CONSENSUS_GAP` is skipped; Base FY2027 EPS of USD 1.67 is nevertheless close to the displayed USD 1.71 consensus.
    - No scenario revenue-drivers block exists, so `REV_HORIZON_INVERSION` is skipped. §4.3.3 supplies explicit analyst revenue/margin assumptions for later falsification rather than implying that a revenue-path gate passed.
    - `POSITION_CAP_IMMUTABLE` has no baseline comparison for a new file; the static 5% cap matches `probation_watchlist`, and no existing human-owned cap was edited.
    - Initial adapter output included weak composite-query spans. The dossier now carries direct claim-level SEC excerpts; low adapter retrieval scores are not presented as independent confirmation.
- TODO:
    - Resolve Q1 FY2027 predictions by 2027-03-15; track margins, high-end IC, capex/OCF, US mix, project returns, customer concentration, and JV cash upstreaming.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - Customer A/B identities and any mapping to the USD 141.0M related-party customer.
    - Project-level revenue, utilization, depreciation, and ROIC for Allen, Boise, Korea, Taiwan, and display investments.
    - Whether high-end growth can restore gross margin to at least 34% during elevated capex.
    - FY2027 recovery beyond Q1 in the absence of official full-year revenue/EPS guidance.
    - Pricing/mix and quantified AI, advanced-packaging, EUV, silicon-photonics, or ≤8 nm revenue.
    - JV dividend upstreaming, renewed buybacks, revolver covenants, and the Xiamen expiry inconsistency.
    - Comparable two-year TMC revenue CAGR from a complete annual filing.
- Planned research:
    - Review the Q1 FY2027 release and 10-Q against the two next-quarter predictions.
    - Rebuild the capital-return case from project-level disclosure and FY2027 cash conversion rather than adding consolidated net cash mechanically.
    - Refresh the peer comparison and price-shock function after the next earnings event.
