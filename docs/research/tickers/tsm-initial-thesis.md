# TSM initial research dossier — 2026-12-21

## Scope and security identity

- **Company:** Taiwan Semiconductor Manufacturing Company Limited (TSMC).
- **Security:** NYSE ADR `TSM`; one American depositary share represents five common shares. Trading currency is USD; financial reporting currency is TWD. SEC CIK is `1046179`.
- **Decision:** zero-position watchlist onboarding. This is fundamental financial analysis of a foundry, not a political thesis.
- **Stage 0 result:** pass. TSMC is an understandable pure-play foundry whose economics depend on process yield, utilization, technology mix, pricing, capital intensity, and customer trust. `passed_tickers show --ticker TSM` returned no active rejection.
- **Independent confirmation:** Independent confirmation was a source-only local review; no subagent was used. SEC adapter confirmations passed at 60%–95% confidence for the core financial claims below. Facts read directly from filings but not independently matched by the adapter are labeled accordingly. Price-shock catalysts that could not be tied to a single primary event remain explicitly unverified.

## Executive summary

TSMC combines leading-node process technology, manufacturing yield, scale, advanced packaging, and a neutral-foundry customer relationship in one operating segment. FY2025 revenue was NT$3,809.1bn, gross margin 59.9%, operating margin 50.8%, and FCF NT$1,002.6bn. Q3 2026 accelerated to NT$1,494.2bn revenue, 66.4% gross margin, and 58.7% operating margin, while N2 reached 8% of wafer revenue and HPC reached 68% of revenue. [S1][S2][S3]

The underwriting problem is not whether AI demand is currently strong; official results and guidance establish that it is. The problem is how much of the current growth and margin structure survives a five-year period in which TSMC spends unprecedented capital, overseas fabs dilute gross margin, customers remain highly concentrated, and the market already capitalizes substantial growth. Base therefore reaches FY2027 consensus EPS but fades to 10% annual EPS growth in Years 3–5, rather than extrapolating the present ramp linearly.

The principal Bear case is a capital-cycle mismatch: AI accelerator demand or advanced-node pricing normalizes after fabs and packaging capacity have been committed, causing utilization and returns to fall while depreciation remains fixed. Customer concentration, N2/A14 execution, overseas cost dilution, and export or supply restrictions amplify that risk. Extreme supply interruption is treated as an unmodeled tail risk, not embedded again in Bear probability, growth, and exit multiple.

Initial stance is `WATCH`, zero shares, with a 5% maximum-weight constraint. No EPS override is warranted: the sum of official quarterly ADR EPS is US$15.54 versus Yahoo trailing EPS US$15.34, only −1.287% for the vendor series, plausibly reflecting FX conversion, rounding, and vendor timing. Forward EPS is not substituted for trailing EPS.

## Business and financial baseline

### Business model and moat

TSMC manufactures logic semiconductors for fabless designers and integrated device manufacturers. It reports one operating segment, foundry. Its economic advantage comes from the combination of:

1. **Process technology and yield:** leading-node design-in requires long customer lead times, manufacturing learning, and reliable volume yield.
2. **Scale and utilization:** a large installed base spreads R&D and fab fixed costs while cross-node capacity optimization supports output.
3. **Advanced packaging and integration:** leading-edge wafer and packaging capability supports larger AI and HPC systems.
4. **Customer trust and neutrality:** customers can share multi-year roadmaps with a foundry that does not market competing end products.

Q3 2026 wafer revenue mix was N2 8%, N3 33%, N5 28%, and N7 10%; technologies at 7nm and below were 79%. HPC was 68% of revenue and smartphones 21%. These are signs of strong leading-edge mix, but also increased dependence on one demand complex. [S3][S4]

### Historical financials

![TSMC FY2023-FY2025 revenue, CapEx, FCF, and Q3 2026 node mix](visuals/tsm-financials-mix.png)

_Fig. 1. TSMC capital-intensity profile and leading-node concentration from the FY2025 Form 20-F and Q3 2026 results [S1][S3]. (a) FY2023–FY2025 consolidated revenue, CapEx, and FCF in TWD billions. (b) Q3 2026 wafer revenue mix by process node (≤7nm = 79%; mature `>7nm` share of 21% is implied remainder)._

NT$bn except per-share figures; FY2025 Form 20-F consolidated statements. FCF here is operating cash flow less cash paid for property, plant and equipment. [S1]

| Metric                           |       2023 |       2024 |       2025 |
| -------------------------------- | ---------: | ---------: | ---------: |
| Revenue                          | 2,161.7358 | 2,894.3077 | 3,809.0543 |
| Gross profit                     | 1,175.1106 | 1,624.3536 | 2,281.2940 |
| Operating profit                 |   921.4656 | 1,322.0530 | 1,936.0917 |
| Parent net income                |   851.7400 | 1,158.3802 | 1,697.6040 |
| Diluted EPS / common share (NT$) |      32.85 |      44.67 |      65.47 |
| Diluted earnings / ADS (NT$)     |     164.24 |     223.37 |     327.34 |
| Operating cash flow              | 1,241.9673 | 1,826.1771 | 2,274.9756 |
| Capital expenditure              |   949.8168 |   956.0065 | 1,272.4105 |
| FCF                              |   292.1505 |   870.1706 | 1,002.5651 |

FY2025 derived metrics:

- Gross margin: `2,281.2940 / 3,809.0543 = 59.9%`.
- Operating margin: `1,936.0917 / 3,809.0543 = 50.8%`.
- FCF margin: `1,002.5651 / 3,809.0543 = 26.3%`.
- R&D: NT$246.4272bn, 6.5% of revenue.
- 2022 revenue was NT$2,263.891bn; 2022–2025 revenue CAGR was approximately 19.0%.
- Cash plus current marketable securities was NT$3,068.595bn; equity was NT$5,396.2192bn; PP&E was NT$3,691.8409bn; D&A was NT$688.0964bn.
- Debt inputs were noncurrent bonds NT$856.2275bn, current long-term liabilities NT$136.9257bn, noncurrent bank loans NT$39.8345bn, and leases NT$35.428bn, totaling NT$1,068.4157bn.
- Year-end invested capital, using equity + debt − current cash/securities, was NT$3,396.0399bn. Normalized 20% tax ROIC was `1,936.0917 × 0.8 / 3,396.0399 ≈ 45.6%`.
- Simple EBITDA was operating profit + D&A = NT$2,624.1881bn. Net debt/EBITDA was approximately −0.76×.

Customer A represented 19% and customer B 17% of 2025 revenue, versus 12% and 22% in 2024. In 2023, customer B was 25% and customer C 11%. North American customers represented 75% of 2025 revenue. The largest customers are economically material even though the filing does not identify them by name in the concentration table. [S1]

### Q3 2026 and latest official updates

- Q3 revenue was NT$1,494.24bn / US$46.72bn; parent net income was NT$763.06bn, +68.7% YoY. Diluted EPS was NT$29.43 per common share and US$4.60 per ADR. [S2][S3]
- Gross, operating, and net margins were 66.4%, 58.7%, and 51.1%. OCF was NT$919.77bn, CapEx NT$443.21bn, and FCF NT$476.56bn. [S2]
- Cash and marketable securities were NT$4,016.98bn, interest-bearing debt NT$1,031.58bn, and net cash NT$2,985.40bn. [S2]
- Q2 included NT$63.20bn of VIS disposal and mark-to-market gains; these should not be annualized. [S2]
- Q4 guidance was revenue US$52.3–54.3bn, gross margin 65%–67%, operating margin 56.5%–58.5%, at USD/TWD 31.8. [S3]
- Management expected FY2026 USD revenue growth around 44% and reiterated CapEx of US$60–64bn. [S4]
- Overseas fabs were expected to dilute FY2026 gross margin by closer to 2%, widening to 3–4 percentage points in the next few years. N2 annual capacity was expected to more than double in 2027; A14 risk production remained on track for 2027 and volume production for 2028. [S4]
- The comment that AI accelerator CAGR “probably will be higher” is not a new numerical guidance range. The prior formal 2024–2029 AI accelerator CAGR guide was mid-to-high-50s%; overall USD revenue CAGR was near 25%. [S4][S5]
- November revenue was NT$561.907bn, −4.3% MoM and +63.5% YoY. January–November revenue was NT$5,047.524bn, +45.3% YoY. [S6]
- A December 17 6-K disclosed estimated CapEx of US$22.6bn for a Texas 2nm fab; this reinforces the capital-intensity question rather than proving a return on that investment. [S7]

### Official ADR EPS reconciliation

| Quarter            | Official diluted ADR EPS |
| ------------------ | -----------------------: |
| Q4 2025            |                  US$3.14 |
| Q1 2026            |                  US$3.49 |
| Q2 2026            |                  US$4.31 |
| Q3 2026            |                  US$4.60 |
| **Trailing total** |             **US$15.54** |

Yahoo trailing EPS was US$15.34. The difference is `(15.34 / 15.54) − 1 = −1.287%`, too small to justify an override given ADR FX translation, quarterly rounding, and vendor timing. [S8][S9][S10][S3]

## Four-point footnote audit

### 1. Accounting-policy changes and revenue recognition

- IFRS 18 becomes effective January 1, 2027. The filing identifies new profit-or-loss categories/subtotals and operating profit as the indirect cash-flow starting point; other effects were still being evaluated. This is principally a presentation issue at this stage, not an assumed change to cash economics. [S1, Note 4, adapter/direct section read]
- Revenue is recognized when the customer obtains control, generally on delivery to the specified location. Estimated returns, rebates, and allowances reduce revenue and create refund liabilities. Normal payment terms are 30 days from invoice or 15 days from month-end. [S1, Note 21, direct read]
- Refund liabilities were NT$79.2934bn and temporary receipts NT$189.8582bn. The refund-liability amount is a direct-read fact, not separately adapter-confirmed; temporary receipts passed adapter confirmation at 80%. [S1]

### 2. SBC, dilution, and non-operating items

- FY2025 share-based payments were NT$1.5502bn: NT$1.2461bn equity-settled and NT$0.3041bn cash-settled. Diluted weighted-average common shares were 25.9306bn; potential dilution was small relative to the share base. [S1, Notes 27–29; adapter 80%/60%]
- Other losses were NT$7.7172bn, including an NT$8.0831bn net loss on financial instruments at FVTPL. These items belong in the GAAP-to-operating bridge but are not large enough to justify replacing the official trailing EPS series. [S1]
- Q2 2026's NT$63.20bn VIS disposal/mark-to-market gains are a separate, material non-operating item and are excluded from any run-rate interpretation. [S2]

### 3. Off-balance-sheet obligations, commitments, and covenants

- The filing states that there were no material off-balance-sheet arrangements; leases are recognized. Purchase, equipment, maintenance, waste-disposal, and energy agreements still create real future commitments. [S1, direct read]
- TSMC alone need not purchase more than 28% of SSMC capacity; no default had occurred. This 28% figure is direct-read only. Performance guarantees were NT$23.3752bn. [S1, Note 36]
- The Marlin patent contingency could not be reliably estimated. Some loan agreements contain covenants whose numerical thresholds are not disclosed; no covenant breach is inferred merely from that non-disclosure. [S1]

### 4. Segments, concentration, and related parties

- TSMC has one operating segment, foundry, so there is no hidden segment reclassification to reconcile. [S1, Note 38]
- Related-party sales were NT$33.2264bn and purchases NT$4.9916bn. Counterparties include VIS, SSMC, Xintec, and GUC; disclosed transaction terms were not significantly different from third-party terms. [S1, Note 34]
- Customer concentration remains economically important even within one reporting segment: the top two customers represented 36% of 2025 revenue. [S1]

## Direct-peer comparison

### Common conventions

- Fiscal 2025 figures come from each issuer's annual filing. TSM and UMC report in TWD; GFS reports in USD. Margins are comparable without FX conversion.
- Revenue CAGR is 2022–2025. FCF is OCF less PP&E purchases. ROIC uses operating profit × 80% divided by year-end equity + debt − current cash/current marketable or financial assets. Debt includes leases. UMC noncurrent strategic equity holdings are not subtracted; GFS noncurrent securities are not included in current liquidity.
- P/E is a dated December 21, 2026 vendor snapshot, not a filing metric. GFS trailing P/E is distorted by a very small EPS denominator. Yahoo enterprise-value ratios for TSM and UMC are rejected because their market caps are USD while EV fields are TWD.

| Ticker | 2022–25 revenue CAGR | 2025 gross / operating / FCF margin |   ROIC | Net debt / EBITDA | Trailing P/E | Moat edge versus TSM                                                                                            |
| ------ | -------------------: | ----------------------------------: | -----: | ----------------: | -----------: | --------------------------------------------------------------------------------------------------------------- |
| TSM    |               ~19.0% |               59.9% / 50.8% / 26.3% | ~45.6% |           ~−0.76× |        23.1× | Baseline: leading-node scale, yield, packaging, trust                                                           |
| GFS    |               ~−5.7% |               24.9% / 11.7% / 14.9% |  ~6.0% |           ~−0.64× |       114.6× | Specialty/geographic footprint, but lower returns and recurring disclosed ICFR material weaknesses in 2023–2025 |
| UMC    |               ~−5.2% |               29.0% / 18.5% / 20.8% | ~11.1% |           ~−0.48× |        12.5× | Cheaper mature-node exposure, but weaker growth, margins, and leading-edge moat                                 |

UMC invested capital was NT$316.516694bn, ROIC approximately 11.108%, and net debt/EBITDA approximately −0.479×. GFS invested capital was US$10,640m, ROIC approximately 5.99%, and net debt/EBITDA approximately −0.636×. [S11][S12]

**Better-rival check:** neither peer is a superior risk-adjusted substitute on moat durability and capital efficiency. UMC is cheaper but structurally lower-return; GFS has similar forward P/E on consensus but much weaker current profitability and controls history. TSM's premium must be justified by durable excess returns, not merely by being better than weaker foundries.

## Market reaction function

Two-year weekly shocks were identified mechanically; weekly volatility was 5.04%. Attribution uses cautious “coincided with” language because a price move alone does not establish causality. [S13]

| Period                  |    Move | Catalyst assessment                                                                                   | Noise versus thesis signal                                                     |
| ----------------------- | ------: | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| 2026-11-09 → 2026-11-16 | −20.07% | Coincided with a broad semiconductor/AI selloff; no single company-specific primary catalyst verified | Sentiment/positioning shock unless accompanied by demand or guidance cuts      |
| 2026-11-16 → 2026-11-23 | +10.87% | Coincided with the subsequent sector rebound                                                          | Reversal noise; not new fundamental evidence                                   |
| 2025-03-24 → 2025-03-31 | −11.16% | Coincided with tariff and end-demand concerns                                                         | Relevant only if customer orders or margins subsequently deteriorate           |
| 2025-05-05 → 2025-05-12 | +10.03% | Coincided with tariff relief                                                                          | Multiple/sentiment response, not a direct change to long-term owner earnings   |
| 2026-02-23 → 2026-03-02 |  −9.53% | Macro/sector co-movement; single catalyst unverified                                                  | Do not infer a thesis break from price alone                                   |
| 2026-03-30 → 2026-04-06 |  +9.31% | Macro/sector co-movement; single catalyst unverified                                                  | Do not infer fundamental acceleration from price alone                         |
| 2025-06-16 → 2025-06-23 |  +9.10% | Macro/sector co-movement; single catalyst unverified                                                  | Unattributed market move                                                       |
| 2026-06-08 → 2026-06-15 |  +9.01% | Coincided with higher-CapEx and AI supply-constraint narratives                                       | Watch whether higher investment earns returns; narrative alone is insufficient |

**Reaction rule:** quarterly guidance, leading-edge utilization, advanced packaging capacity, customer capex, FX, and overseas dilution drive short-term prices. Five-year owner earnings change only when technology share, sustainable price/mix, utilization, capital efficiency, customer concentration, or supply continuity changes. A large move without such evidence is noise, not an automatic Gate 1 event.

## Market and secondary valuation snapshot

Dated vendor inputs on December 21, 2026: price US$355.06, trailing EPS US$15.34, trailing P/E 23.146×, forward EPS US$23.42453, forward P/E 15.158×, ADR-equivalent shares 5.186472994bn, and USD/TWD 33.035999. FY2026 consensus EPS was US$17.50426; FY2027 was US$23.42453 (+33.82%, 13 analysts, range US$21.45–25.87). Consensus revenue was NT$5,589.904bn for FY2026 and NT$7,720.999bn for FY2027. [S13]

Unified-currency secondary check:

1. ADR-equivalent market cap = `355.06 × 5.186472994bn = US$1,841.509bn`.
2. Q3 net cash = `NT$2,985.40bn / 33.035999 = US$90.368bn`.
3. Enterprise value = `US$1,751.141bn`.
4. FY2025 FCF = `NT$1,002.5651bn / 33.035999 = US$30.3477bn`.
5. Static EV/FY2025 FCF = **57.70×**; FCF/EV = **1.733%**.

This is deliberately backward-looking and is **not** a normalized forward FCF yield during the 2026 CapEx ramp. It nevertheless warns against pairing aggressive EPS growth with an aggressive terminal multiple. It also avoids the vendor ADR currency mismatch.

## Variant perception

Consensus already recognizes current AI strength. The differentiated view is two-sided:

- **Against linear optimism:** current growth, margins, and capacity tightness should not simply be extrapolated through a period of sharply higher capital intensity. Base accepts FY2027 consensus, then fades EPS growth to 10%; Bear retains strong near-term growth before a mild decline rather than assuming an immediate collapse.
- **Against excessive skepticism:** TSMC's yield, scale, process roadmap, packaging, net cash, and returns are materially better than direct foundry peers. Unproven future AI upside is not assigned zero value; Bull receives 20% probability and a credible path near the current analyst-high Year-2 EPS.

The investment question is therefore the duration of excess returns relative to the entry price, not a binary “AI real or fake” judgment.

## Scenario calibration

Starting EPS is the pipeline's trailing US$15.34. Each scenario uses two years of near-term EPS CAGR followed by three years of stage-two EPS CAGR. No optional scenario `drivers` block is used.

| Scenario | Probability | Near-term EPS CAGR, 2Y | Years 3–5 EPS CAGR | Exit P/E | Year-2 EPS | Year-5 EPS | Terminal price |
| -------- | ----------: | ---------------------: | -----------------: | -------: | ---------: | ---------: | -------------: |
| Bull     |         20% |                  30.0% |              20.0% |      28× |    25.9246 |    44.7977 |       1,254.34 |
| Base     |         55% |         23.5727646436% |              10.0% |      22× |   23.42453 |    31.1780 |         685.92 |
| Bear     |         25% |                  15.0% |              −2.0% |      15× |    20.2872 |    19.0941 |         286.41 |

- Base near-term CAGR is exactly `sqrt(23.42453 / 15.34) − 1`, reaching the FY2027 consensus EPS level. The subsequent 10% fade is deliberate, not an oversight. At the December 2026 onboarding date, the engine labels Year 2 as FY2028, so this FY2027 vendor-consensus level is applied one year later at the FY2028 checkpoint.
- Bull Year-2 EPS is near the analyst high of US$25.87; 20% thereafter requires durable AI/HPC demand and capital efficiency without merely annualizing Q3.
- Bear allows 15% near-term growth before a −2% fade as overcapacity, price/mix pressure, overseas costs, and depreciation bite. It does not assume immediate demand collapse.
- Probability-weighted terminal price is approximately US$699.724; raw multiple 1.9707× and simple five-year annualized price return 14.53% before actual engine conventions and dividends. These scratch calculations are not synced outputs.
- Cross-sectional anchors: VT uses 20/60/20 probabilities, 8%/5%/2% growth, and 25×/20×/15× exits. NVDA uses 20/55/25 with 22%/2.96%/−5% stage-two growth and 28×/20×/15× exits. CLS uses 20/55/25 with 25%/−3.83%/−5% stage-two growth and 24×/17×/12× exits.
- TSM Base 22× is a modest premium to VT, supported by margins, returns, net cash, and moat. Bull 28× matches NVDA's upper anchor; Bear 15× matches VT/NVDA. Static 57.7× EV/FY2025 FCF argues against a more aggressive terminal assumption.
- Extreme supply interruption remains outside modeled Bear to avoid counting the same tail in probability, growth, and exit multiple.

`belief_state.thesis_intact_probability = 0.80` is assigned from the business and source review: strong moat and balance sheet support durability, while concentration, capital intensity, execution, and supply risks leave a material break hazard. It is independent of legacy probability, confidence, and scenario probabilities.

## Red-team case

1. **The market may be capitalizing a cyclical peak as a permanent regime.** Q3 2026 margins and FY2026 growth are exceptional. If AI accelerator orders digest after capacity arrives, high fixed costs and D&A can reverse operating leverage.
2. **Current demand evidence can be real and still be a bad five-year forecast.** Customer and cloud-provider conversations support near-term visibility but do not guarantee utilization or pricing in 2030–2031.
3. **Capital intensity can dilute owner earnings even as EPS grows.** FY2026 CapEx of US$60–64bn and the Texas investment make FCF conversion and incremental ROIC essential; EPS alone can hide the required capital base.
4. **Concentration gives large customers bargaining power.** Two customers represented 36% of 2025 revenue, and North American customers 75%. Multi-sourcing or internal silicon manufacturing can pressure price and mix even without total end-demand decline.
5. **Technology leadership is not immutable.** N2/A14 yield delays, advanced-packaging bottlenecks, or a competitor's successful roadmap can reduce share and terminal multiple simultaneously.
6. **Geographic expansion lowers cost efficiency.** Management already expects overseas-fab gross-margin dilution to widen to 3–4 percentage points. Larger scale may offset it, but that remains an execution claim.
7. **Non-operating gains and FX can distort ADR comparisons.** Q2 VIS gains must not be annualized; quarterly ADR EPS uses different translations and rounding. The official/vendor EPS gap is documented rather than silently “fixed.”
8. **Tail exposure is not diversified away by net cash.** A severe supply interruption could impair operations and customer relationships beyond the modeled Bear; the model does not pretend to price that precisely.

### Asymmetric-evidence review

Costs and headwinds are easier to document than future payoffs. The model does not erase unproven AI upside: Bull has 20% probability and 20% stage-two growth. Conversely, current customer enthusiasm and constrained supply are not treated as guaranteed five-year cash flows: Base fades to 10%, Bear fades to −2%, and exit multiples remain bounded. This is the intended asymmetry control.

## Claim-to-source map

| ID  | Primary source                                                                                           | Claims supported                                                       | Confirmation status                                                                                                                       |
| --- | -------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| S1  | [FY2025 Form 20-F][S1], filed 2026-04-16, `fil_0001628280-26-025362`                                     | FY2023–25 financials, balance sheet, customers, footnotes, one segment | Core financial and footnote claims adapter-confirmed at 60%–95%; SSMC 28%, refund liability, and no-material-off-BS statement direct-read |
| S2  | [Q3 2026 management report][S2]                                                                          | Cash flow, net cash, Q2 VIS gains, quarterly balance detail            | Official IR direct read                                                                                                                   |
| S3  | [Q3 2026 results][S3], 2026-10-15                                                                        | Q3 revenue/EPS/margins, node mix, Q4 guidance                          | Official IR direct read                                                                                                                   |
| S4  | [Q3 2026 transcript][S4]                                                                                 | FY2026 growth/CapEx, overseas dilution, N2/A14, AI commentary          | Official IR direct read; qualitative statements not converted into formal numeric guidance                                                |
| S5  | [Q4 2025 transcript][S5], 2026-01-15                                                                     | Initial 2026 outlook, long-term targets, formal AI accelerator guide   | Official IR direct read                                                                                                                   |
| S6  | [November 2026 revenue release][S6]                                                                      | November and January–November revenue                                  | Official IR direct read                                                                                                                   |
| S7  | [6-K filed 2026-12-17][S7], `fil_0001046179-26-000878`                                                   | Texas 2nm fab estimated CapEx US$22.6bn                                | SEC filing ingested/read; adapter 60%                                                                                                     |
| S8  | [Q4 2025 earnings exhibit][S8]                                                                           | Q4 2025 ADR EPS US$3.14                                                | SEC direct read                                                                                                                           |
| S9  | [Q1 2026 earnings exhibit][S9]                                                                           | Q1 ADR EPS US$3.49                                                     | SEC direct read                                                                                                                           |
| S10 | [Q2 2026 earnings exhibit][S10]                                                                          | Q2 ADR EPS US$4.31                                                     | SEC direct read                                                                                                                           |
| S11 | [GFS FY2025 20-F][S11], `fil_0001709048-26-000022`                                                       | Peer financials and ICFR history                                       | Direct filing calculations using stated conventions                                                                                       |
| S12 | [UMC FY2025 20-F][S12], `fil_0001193125-26-193757`                                                       | Peer financials                                                        | Direct filing calculations using stated conventions                                                                                       |
| S13 | Local snapshots `scratch/tsm_peer_market.json` and `scratch/tsm_price_shocks.json`, generated 2026-12-21 | Dated market/consensus inputs and weekly shocks                        | Vendor data; not primary filing evidence; catalyst limitations stated above                                                               |

Long-term investor-relations targets are also published at <https://investor.tsmc.com/english>: 2024–2029 USD revenue CAGR near 25%, through-cycle gross margin at least 56%, and high-20s% ROE.

## Open questions and unverified items

1. What incremental ROIC and FCF conversion will the 2026–2028 capacity wave earn after overseas dilution and N2/A14 depreciation?
2. How durable are leading-node price/mix and advanced-packaging margins if customers multi-source or AI accelerator orders digest?
3. Will N2 capacity more than double in 2027 without eroding the margin benefit of leading-node mix?
4. What customer identities, contract protections, and capacity commitments sit behind the 19%/17% concentration disclosures?
5. When exactly will Q4/FY2026 results be released? The financial calendar lists December sales on January 8, 2027 but no Q4 earnings date as of this review. January 22 is an internal review date after anticipated results, not an announced earnings date.
6. What will IFRS 18 change beyond presentation and the indirect cash-flow starting point?
7. What is the resolution and financial exposure of the Marlin patent contingency?
8. March/April 2026 and June 2025 weekly shocks lack a sufficiently verified single catalyst; they remain unattributed rather than being retrofitted to a narrative.

## Falsifiers and candidate dated predictions

| ID                                | Prospective claim                                                                                                   | Target date | Probability |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ----------: | ----------: |
| `tsm-q4-26-guidance`              | Q4 2026 official revenue is US$52.3–54.3bn AND gross margin is 65%–67%                                              |  2027-01-22 |        0.75 |
| `tsm-fy26-growth-capex`           | FY2026 official USD revenue growth is at least 40% AND CapEx is US$60–64bn                                          |  2027-01-22 |        0.75 |
| `tsm-n2-capacity-2027`            | FY2027 official disclosures confirm N2-family annual capacity more than doubled versus 2026                         |  2028-01-31 |        0.70 |
| `tsm-margin-durability-2027`      | FY2027 consolidated gross margin remains at least 56% despite overseas-fab dilution of at least 3 percentage points |  2028-01-31 |        0.65 |
| `tsm-a14-roadmap`                 | Official disclosures confirm A14 risk production in 2027 AND volume production starting in 2028                     |  2028-12-31 |        0.65 |
| `tsm-customer-concentration-2027` | FY2027 Form 20-F reports no customer above 25% of revenue and top-two customer share not above 40%                  |  2028-04-30 |        0.65 |

### Thesis-kill triggers

- Sustained leading-edge underutilization plus consolidated gross margin below 56% without a credible cyclical recovery path.
- N2/A14 execution failure that causes material leading-node share loss to a competing foundry.
- A major customer loss or adverse capacity renegotiation that structurally impairs growth and pricing.
- Capital spending remains elevated while FCF conversion and incremental ROIC deteriorate materially through the cycle.
- Gate 1 only if `thesis_intact_probability` falls below 0.15 after a fresh primary-source review; price volatility alone is insufficient.

## Initial action

Register TSM as a zero-share watchlist name with Bull/Base/Bear probabilities 20%/55%/25%, no EPS override, and next internal review on January 22, 2027. Reassess after anticipated Q4/FY2026 results, including actual CapEx, margin durability, customer concentration, N2 ramp, and updated 2027 capital plan. No purchase is authorized by this dossier.

[S1]: https://www.sec.gov/Archives/edgar/data/1046179/000162828026025362/tsm-20251231.htm
[S2]: https://investor.tsmc.com/chinese/encrypt/files/encrypt_file/reports/2026-10/f83780000ddc0c3b48e57a87eab6814c4ab35058/3Q26%20ManagementReport.pdf
[S3]: https://pr.tsmc.com/english/news/3346
[S4]: https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/eba4fac72873bf546b669bd2b5d973df5c93215d/TSMC%203Q26%20Transcript.pdf
[S5]: https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-01/51d09df96cd89ac19d65af39032b038dc2896a24/TSMC%204Q25%20Transcript.pdf
[S6]: https://pr.tsmc.com/english/news/3361
[S7]: https://www.sec.gov/Archives/edgar/data/1046179/000104617926000878/
[S8]: https://www.sec.gov/Archives/edgar/data/1046179/000104617926000008/a4q25e_withguidancexfinal.htm
[S9]: https://www.sec.gov/Archives/edgar/data/1046179/000104617926000199/a1q26e_withguidancexfinal.htm
[S10]: https://www.sec.gov/Archives/edgar/data/1046179/000104617926000451/a2q26e_withguidancexfinal.htm
[S11]: https://www.sec.gov/Archives/edgar/data/1709048/000170904826000022/gfs-20251231.htm
[S12]: https://www.sec.gov/Archives/edgar/data/1033767/000119312526193757/d91630d20f.htm
