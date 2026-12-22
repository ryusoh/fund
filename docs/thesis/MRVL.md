# MRVL – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: MRVL – Marvell Technology, Inc.
- **Date**: 2026-12-22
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
    - Official results establish strong near-term AI demand; the differentiated view concerns per-share owner earnings. Base reaches the dated FY2028 consensus EPS ramp and then fades to 18%, rather than extrapolating current growth or unaudited S-4 projections. Bear explicitly models customer-warrant revenue reductions, SBC, acquisition dilution, concentration, and supply commitments. Conversely, unproved custom/optics and acquisition upside is not set to zero: Bull retains a credible above-consensus path.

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

This section documents the JSON `scenarios` block. Each scenario applies a two-year near-term EPS CAGR followed by a three-year fade. No optional `drivers` block is used.

### 4.1 Shared baseline assumptions

- Starting EPS: `model.preferences.overrides.eps = 3.65`, sourced trailing non-GAAP EPS. This intentionally excludes recurring SBC; trailing GAAP EPS and FCF/SBC checks remain explicit.
- Starting PE: computed by the engine from live pipeline price and effective EPS; dated snapshots belong only in §8.2.
- Time horizon: 5 years.
- Balance sheet / share count:
    - No material net share-count reduction is assumed. Customer warrants, SBC, acquisition shares, NVIDIA preferred conversion, and the proposed Lumentum issuance must be assessed against buybacks.
- Macro / regime assumptions:
    - AI infrastructure remains the main incremental driver, while customer capex, inventory, export rules, interest rates, and communications demand affect the cycle.
- Secondary valuation cross-check:
    - Static dated EV/TTM FCF and EV/(TTM FCF − SBC) are recorded in §8.2. They are backward-looking, not normalized forward yields during the AI ramp, but they warn against aggressive terminal multiples and treating non-GAAP EPS as owner earnings.

### 4.2 Bull Case – Custom AI & Optics Operating Leverage

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.45 (Years 3–5; `nearTermCagr` 0.65 for 2 years)
    - `valuation.exitPe`: 30

#### 4.2.1 Narrative (world description)

- Custom AI and scale-up/scale-out optics exceed the current FY2028 outlook. Celestial, XConn, and Lumentum execute, Marvell preserves attractive customer economics, and R&D/operating leverage produces durable per-share growth despite warrants and SBC.

#### 4.2.2 Key assumptions

- Revenue / volume: custom programs and optics outperform, scale-up optics surpasses its annualized revenue milestone, and communications/other stabilizes.
- Margin structure: mix, utilization, and opex leverage more than offset warrant revenue reductions, integration costs, and SBC.
- Capital allocation: acquisitions produce strong incremental ROIC without materially greater issuance than currently disclosed.
- Optionality realized: photonics, switching, OCS, and specialized optical manufacturing expand the franchise and cash flows.

#### 4.2.3 Why these numbers are reasonable

- EPS CAGR rationale: 65% near-term growth produces Year-2 EPS above the dated analyst high, requiring upside beyond the current FY2028 outlook. A 45% fade credits durable adoption and operating leverage without merely annualizing Q3.
- Exit PE rationale: 30× is a small premium to NVDA/TSM Bull anchors and requires still-exceptional terminal growth and returns. It is not justified by current momentum alone.

#### 4.2.4 Evidence & supporting material (Bull)

- Q3 acceleration, Q4 guidance, raised FY2028 outlook, custom/interconnect IP, acquisition optionality, and strong near-term liquidity. See `data/analysis/MRVL.evidence.jsonl` and the [research dossier](../research/tickers/mrvl-initial-thesis.md).

### 4.3 Base Case – FY2028 Ramp Then Per-Share Normalization

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.18 (Years 3–5; `nearTermCagr` 0.540849258804 for 2 years)
    - `valuation.exitPe`: 22

#### 4.3.1 Narrative (world description)

- Marvell reaches the dated FY2028 consensus earnings ramp, then custom/optics growth normalizes. Execution remains sound, but warrants, SBC, acquisition dilution, customer concentration, and supply commitments prevent peak headline growth from becoming permanent per-share growth.

#### 4.3.2 Key assumptions

- Revenue / volume: FY2028 revenue is at least management's current outlook region; growth normalizes thereafter without a severe downturn.
- Margin structure: non-GAAP operating leverage remains strong, while FCF and SBC-adjusted conversion improve more gradually than headline EPS.
- Capital allocation: Lumentum closes and integration is broadly competent; no extreme synergy assumption is required.

#### 4.3.3 Why these numbers are reasonable

- EPS CAGR rationale: the exact near-term CAGR is `sqrt(FY2028 consensus EPS / trailing non-GAAP EPS) − 1`; the 18% stage-two fade is an explicit alternative to linear extrapolation. It recognizes franchise growth while allowing normalization after the current ramp.
- Exit PE rationale: 22× matches TSM's Base anchor and is a modest premium to VT/NVDA for higher modeled growth, but remains bounded by weaker current returns, dilution/deal complexity, and the static cash-flow cross-check.

#### 4.3.4 Evidence & supporting material (Base)

- FY2026 baseline, Q3/Q4 trajectory, FY2028 outlook, dated consensus, cash generation, and explicit warrant/SBC/commitment adjustments. See `data/analysis/MRVL.evidence.jsonl` and the [research dossier](../research/tickers/mrvl-initial-thesis.md).

### 4.4 Bear Case – Customer Economics & Cycle Digestion

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: -0.05 (Years 3–5; `nearTermCagr` 0.35 for 2 years)
    - `valuation.exitPe`: 14

#### 4.4.1 Narrative (world description)

- Near-term demand remains firm, but customer programs, pricing, or integration disappoint after capacity is committed. Warrant revenue reductions, SBC, dilution, and customer concentration weaken per-share economics while supply commitments and inventory pressure margins and cash conversion.

#### 4.4.2 Key assumptions

- Revenue / volume: growth slows materially after the near-term ramp as customers digest, delay, dual-source, or in-source programs.
- Margin structure: pricing/mix, underutilized commitments, integration costs, and recurring SBC compress owner earnings.
- Capital allocation: buybacks do not offset dilution; acquisitions fail to earn expected returns and capital returns become constrained.

#### 4.4.3 Why these numbers are reasonable

- EPS CAGR rationale: 35% near-term growth avoids assuming an immediate collapse; −5% thereafter models digestion and operating deleverage. This is adverse but non-apocalyptic.
- Exit PE rationale: 14× is below VT/NVDA/TSM Bear anchors and reflects lower-quality, more diluted earnings after a cycle or deal disappointment. It is not an extreme crisis multiple.

#### 4.4.4 Evidence & supporting material (Bear)

- Customer/distributor concentration, US$8.1bn warrant fair value, TTM SBC, purchase-commitment surge, acquisition integration, static EV/FCF checks, and Broadcom's stronger current economics. See `data/analysis/MRVL.evidence.jsonl` and the [research dossier](../research/tickers/mrvl-initial-thesis.md).

#### 4.4.5 Tail risks beyond modeled Bear

- Catastrophic customer loss, broad export restrictions, severe transaction failure, major litigation/indemnity loss, or a technology discontinuity beyond normal cycle digestion. These are not embedded again in Bear probability, growth, and exit multiple, avoiding tail triple-counting.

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
