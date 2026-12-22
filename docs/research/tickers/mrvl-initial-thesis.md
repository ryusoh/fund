# MRVL initial research dossier — 2026-12-22

## Scope and security identity

- **Company:** Marvell Technology, Inc. (`MRVL`), SEC CIK `1835632`.
- **Security:** operating common stock listed on Nasdaq; trading and financial reporting currency are USD. Marvell is incorporated in Delaware, reports under SIC 3674, and its fiscal year ends on the Saturday nearest January 31.
- **Decision:** zero-position watchlist onboarding with a 5% maximum-weight constraint. This is fundamental analysis of a fabless data-infrastructure semiconductor company, not an authorization to buy.
- **Stage 0 result:** pass. The business is understandable through data-center interconnect, custom silicon, networking, storage, and communications products. R&D intensity, customer concentration, acquisition accounting, semiconductor cyclicality, and customer warrants require scrutiny rather than a fast-kill. `passed_tickers show --ticker MRVL` returned no active rejection.
- **Independent confirmation:** independent confirmation was a source-only local review; **no subagent was used**. Core SEC claims were checked with the filings adapter, always with an explicit filing document. Facts read directly from filings but lacking a clean automated match are labeled accordingly. The SEC plugin's latest-quarter full-statement call returned no parsed `statement_data` for accession `0001835632-26-000034`, so XBRL and direct filing reads supplied the fallback. Broadcom's latest FY2026 full-statement parsing also failed; FY2025 statements and FY2026 XBRL revenue were available. These are coverage limitations, not claims that the filings lack data.

## Executive summary

Marvell is a fabless data-infrastructure semiconductor supplier whose FY2026 revenue was US$8.1946bn, 74% from data center. Q3 FY2027 accelerated to US$3.1552bn, +52.1% YoY, with data center at US$2.6504bn, +75%, and 84% of revenue. Q4 guidance implies another step-up to US$3.900bn ±5%, while management raised its FY2028 revenue outlook to more than US$22bn and said non-GAAP EPS should approach US$9. [S1][S2][S3][S4]

The central underwriting question is not whether near-term AI infrastructure demand is strong; official results establish that it is. It is whether custom silicon and interconnect growth can produce durable per-share owner earnings after customer warrants, recurring stock compensation, acquisition dilution, supply commitments, integration risk, and customer concentration. The customer warrant alone covers 59.0m shares at US$206.58, carries an US$8.1bn grant-date fair value, and is recognized as a reduction of revenue as qualifying revenue milestones vest. [S2]

FY2026 GAAP net income and EPS are not a clean run rate because the US$2.5bn automotive Ethernet sale produced an US$1.8304bn pretax gain. A four-quarter bridge gives trailing GAAP EPS of US$1.60 and trailing non-GAAP EPS of US$3.65. The latter is the proposed model override, explicitly accepting that it excludes recurring SBC; vendor forward EPS is not substituted for trailing EPS. [S1][S2][S3]

Initial stance is `WATCH`, zero shares, with Bull/Base/Bear probabilities 20%/55%/25%. Base reaches the dated FY2028 vendor consensus EPS of US$8.66589 over two years, then fades to 18% annual EPS growth and a 22× terminal P/E. Bear permits 35% near-term growth before a −5% fade and a 14× exit. The strongest Bear case is that the market capitalizes a customer-financed, acquisition-assisted AI ramp as durable earnings while warrants reduce revenue, dilution offsets buybacks, and exceptional supply commitments meet a normalizing cycle. Broadcom may be the better core risk-adjusted investment on current scale, margins, cash generation, and dated forward valuation; MRVL remains a higher-risk satellite/watchlist candidate.

## Business and financial baseline

### Business model and moat

Marvell designs and sells data-infrastructure semiconductors while outsourcing most wafer fabrication, assembly, and test. Its products include custom compute silicon, electro-optics and interconnect, switching, storage controllers, and communications infrastructure devices. FY2026 end-market presentation changed in Q4: enterprise networking, carrier infrastructure, consumer, and automotive/industrial were consolidated into “communications and other.” One operating and reportable segment remains; internal segment-expense classifications are not necessarily peer-comparable. [S1][S2]

The potential moat is a combination of:

1. **High-speed analog, DSP, SerDes, optical, and mixed-signal IP:** difficult engineering and long qualification cycles can support design-win persistence.
2. **Custom-silicon customer integration:** close roadmap collaboration and software/design ecosystems can create switching costs, but also increase customer bargaining power.
3. **Broad interconnect portfolio:** scale-up and scale-out connectivity can benefit from higher bandwidth per accelerator and larger clusters.
4. **R&D scale and reusable IP:** fabless manufacturing limits fabrication capital intensity, but foundry capacity reservations and technology licenses still create substantial commitments.

This is not a winner-take-all franchise. Broadcom has greater scale and cash generation; Credo has faster recent growth and stronger current margins. Marvell must prove that acquisitions and customer-specific programs create attractive per-share returns rather than merely adding revenue.

### Historical financials

![Marvell revenue, FCF, SBC, and unconditional commitments jump](visuals/mrvl-ramp-commitments.png)

_Fig. 1. Marvell cash-generation profile and supply-commitment inflection from the FY2026 Form 10-K and Q3 FY2027 Form 10-Q [S1][S2]. (a) Annual revenue and FCF (FY2024–FY2026), FY2026 SBC, and Q3 FY2027 trailing-twelve-month FCF vs. SBC (`*`cash flow only). (b) Unconditional purchase commitments at FY2026 year-end vs. Q3 FY2027._

US$ millions except per-share figures; FY2026 Form 10-K consolidated statements. FCF is operating cash flow less purchases of property and equipment. [S1]

| Metric              |  FY2024 |  FY2025 |  FY2026 |
| ------------------- | ------: | ------: | ------: |
| Revenue             | 5,507.7 | 5,767.3 | 8,194.6 |
| Gross profit        | 2,293.6 | 2,382.2 | 4,180.7 |
| Operating income    |  −567.7 |  −720.3 | 1,322.9 |
| GAAP net income     |  −933.4 |  −885.0 | 2,670.1 |
| Diluted EPS (US$)   |   −1.08 |   −1.02 |    3.07 |
| Operating cash flow | 1,370.5 | 1,681.2 | 1,750.5 |
| Capital expenditure |   336.3 |   284.6 |   354.1 |
| FCF                 | 1,034.2 | 1,396.6 | 1,396.4 |

FY2026 derived metrics:

- Revenue mix was data center US$6.1003bn / 74% and communications and other US$2.0943bn / 26%.
- FY2023 revenue was US$5.9196bn, implying FY2023–FY2026 revenue CAGR of approximately **11.45%**.
- Gross margin was **51.02%**, operating margin **16.14%**, and FCF margin **17.04%**.
- OCF was US$1.7505bn and capex US$354.1m, giving FCF of US$1.3964bn. SBC was US$590.8m, a direct-read filing value whose adapter query returned only 40% confidence.
- Cash was US$2.6388bn; short-term debt was US$499.8m and long-term debt US$3.9708bn; equity was US$14.3084bn.
- Customer A represented 14% of revenue and distributor A 37%. These are material channel/end-customer dependencies even though the filing does not name them in the concentration table.

### Q3 FY2027 and latest official updates

- Q3 revenue was US$3.1552bn, +52.1% YoY. Data center was US$2.6504bn, +75%, and communications/other US$504.8m, −9%. [S2][S3]
- GAAP gross and operating margins were 52.8% and 20.4%; GAAP net income was US$693.1m and diluted EPS US$0.75. Non-GAAP gross and operating margins were 58.4% and 37.5%; non-GAAP net income was US$1.0245bn and diluted EPS US$1.11. [S3]
- Nine-month revenue was US$8.3123bn, GAAP EPS US$1.14, and non-GAAP EPS US$2.86. OCF was US$2.0198bn, capex US$463.9m, SBC US$833.2m, and acquired-intangible amortization US$633.6m. [S2][S3]
- At October 31, cash was US$3.9220bn, debt US$4.9647bn, equity US$19.0652bn, goodwill US$13.9789bn, and acquired intangibles US$2.1531bn. Inventory increased to US$1.6407bn from US$1.3880bn at FY2026 year-end. [S2]
- Customer A was 22% of Q3 revenue and distributor A 46%; four customers represented 72% of gross accounts receivable. China represented 43% of shipment destination, but the filing cautions that much of this reflects non-China customers' factories and contract manufacturers rather than final Chinese demand. [S2]
- Q4 guidance is revenue US$3.900bn ±5%, GAAP EPS US$0.89 ±0.09, non-GAAP EPS US$1.47 ±0.09, and non-GAAP gross margin 59%–60%. [S3]
- Management raised FY2028 revenue guidance to more than US$22bn and said non-GAAP EPS should approach US$9. This is a forward commitment, not an achieved result. [S4]
- The December 10 8-K was a routine US$0.06 quarterly dividend declaration, not a new fundamental catalyst. [S12]

### EPS, SBC, and FCF bridge

Official non-GAAP EPS was US$2.84 in FY2026 and US$2.05 in the first nine months of FY2026; the comparable FY2027 nine-month figure was US$2.86. GAAP EPS was US$3.07 in FY2026, US$2.61 in the first nine months of FY2026, and US$1.14 in the first nine months of FY2027. [S1][S2][S3]

| Bridge                      | Calculation                   |      Result |
| --------------------------- | ----------------------------- | ----------: |
| Trailing GAAP EPS           | `3.07 − 2.61 + 1.14`          |     US$1.60 |
| Trailing non-GAAP EPS       | `2.84 − 2.05 + 2.86`          |     US$3.65 |
| Implied FY2027 non-GAAP EPS | `2.86 + 1.47`                 |     US$4.33 |
| TTM SBC                     | `590.8 − 447.8 + 833.2`       |   US$976.2m |
| TTM OCF                     | `1,750.5 − 1,376.8 + 2,019.8` | US$2,393.5m |
| TTM capex                   | `354.1 − 239.8 + 463.9`       |   US$578.2m |
| TTM FCF                     | `2,393.5 − 578.2`             | US$1,815.3m |
| TTM FCF less SBC            | `1,815.3 − 976.2`             |   US$839.1m |

The trailing GAAP EPS bridge closely matches Yahoo's US$1.59. The proposed `model.preferences.overrides.eps = 3.65` deliberately uses sourced trailing non-GAAP EPS rather than the vendor's much higher forward EPS. This is not owner earnings: recurring SBC and customer-warrant economics require separate scrutiny.

## Four-point footnote audit

### 1. Accounting-policy changes and revenue recognition

- Marvell recognizes product revenue when control transfers and records variable consideration such as returns, rebates, and price adjustments. Customer warrants introduce a second revenue issue: qualifying warrant vesting is recognized as a **reduction of revenue**, not merely as conventional compensation expense. [S1][S2]
- Beginning in Q4 FY2026, several end markets were consolidated into communications and other. Historical end-market comparisons must use recast figures rather than mixing old and new categories. [S1]
- ASU 2025-04 on share-based consideration payable to customers is not yet effective and is directly relevant to the customer-warrant accounting. No transition benefit is assumed. [S1]
- Annual receivables sold through non-recourse factoring were US$735.5m; Q3 and nine-month FY2027 sales were US$80.2m and US$492.3m, with proceeds in OCF. This is a working-capital quality adjustment to monitor, not evidence of fictitious revenue. [S1][S2]

### 2. SBC, dilution, and non-operating items

- FY2026 SBC was US$590.8m; nine-month FY2027 SBC rose to US$833.2m. TTM SBC is therefore US$976.2m, or roughly 54% of TTM FCF before SBC. The annual and nine-month amortization figures had weak adapter matches and were directly read from statements/segment-expense tables. [S1][S2]
- The Q3 FY2027 customer warrant covers 59.0m shares at US$206.58, with a seven-year term and 6.5-year vesting term. Its grant-date fair value was US$8.1bn; none had vested at October 31. Vesting depends primarily on customer revenue milestones. Earlier warrants add another 5.2m potential shares. Warrant size/exercise price passed at 80%; fair-value and none-vested queries reached 60%–80%, but displayed spans were incomplete or poorly ranked, so the exact footnote was also directly inspected. [S2]
- NVIDIA purchased US$2.0bn of Series A convertible preferred stock. It is initially convertible into at most approximately 21.8m common shares at about US$91.84. The US$2.0bn issuance had an exact 80% adapter span; conversion-price/share queries were weaker and required direct reading. [S2]
- Celestial AI consideration was US$3.5337bn: US$1.2760bn cash, 24.5m shares valued at US$1.9290bn, US$12.9m replacement awards, and US$315.8m contingent consideration. Goodwill was US$2.3942bn and intangibles US$951.0m. Revenue and earnings since acquisition were not material. The total-consideration query passed at 80%, but its displayed span rounded to US$3.5bn; the exact components were directly read. [S2]
- XConn cost approximately US$280m cash plus 2.1m shares. Nine-month repurchases were US$600m / 3.3m shares and dividends US$161.6m, while SBC, acquisitions, preferred stock, and warrants create substantial potential dilution. Buybacks alone are not evidence of shrinking fully diluted claims. [S2]
- The US$1.8304bn pretax automotive Ethernet gain is non-operating for run-rate purposes. FY2026 GAAP EPS must not be annualized. [S1]

### 3. Off-balance-sheet obligations, commitments, debt, and contingencies

- Recognized leases do not capture all economic commitments. At Q3 FY2027, unconditional commitments were US$12.0912bn to foundries/test/assembly partners, US$1.1062bn for technology services/licenses, and US$505.2m for capex. Annual comparatives were US$2.6658bn, US$635.3m, and US$152.0m. The surge may support a genuine demand ramp, but also increases cycle and cancellation exposure. [S1][S2]
- Adapter confirmation was weak for annual SBC, annual technology commitments, Q3 foundry/technology commitments, and acquired-intangible amortization. Annual technology/capex queries returned 60% but weak spans; Q3 capex ultimately passed at 80% with an exact span. All other weak values above were directly read in commitment and segment footnotes and are not represented as clean automated confirmations.
- Debt was US$4.9647bn at Q3 against US$3.9220bn cash. FY2026 simple net debt/EBITDA was modest at approximately 0.70× under the common peer convention, but acquisition and purchase commitments matter beyond static leverage. [S1][S2]
- Indemnities can have indefinite duration and no maximum payment limit; generally no liability is recorded because losses are not probable or estimable. Pending legal matters are not expected by management to be materially adverse, but outcomes cannot be assured. [S1][S2]
- The Lumentum merger agreement can require Marvell termination fees of US$5.8bn or a regulatory fee of US$3.2bn; Lumentum's fee can be US$2.9bn. These contingent amounts make deal completion and strategic fit material to downside analysis. [S5][S6]

### 4. Segments, concentration, and related parties

- Marvell has one operating and reportable segment. The CODM's significant-expense classifications are not necessarily comparable with peers, so peer calculations use consolidated financial statements rather than segment-profit allocations. [S1][S2]
- Customer A increased from 14% of FY2026 revenue to 22% in Q3 FY2027; distributor A increased from 37% to 46%. Four customers represented 72% of gross AR. These concentrations tie growth, receivables, and bargaining power to a small set of counterparties. [S1][S2]
- The FY2026 end-market consolidation is a presentation change, not evidence of a new operating segment. Data-center growth should not be compared blindly with the former enterprise/carrier/consumer categories. [S1]
- No standalone related-party footnote was located by section-title filtering. This is a **search limitation**, not proof that no related-party transactions exist. [S1][S2]

## Direct-peer comparison

### Common conventions and limitations

- USD millions; latest fully parsed annual statements are MRVL FY2026, AVGO FY2025, and CRDO FY2026. Periods are not perfectly synchronized. FCF = OCF − capex.
- ROIC = operating income × 85% / average(debt + equity − cash − short-term investments), using beginning/end balance sheets and a normalized 15% tax rate. Leases are excluded from debt. Simple EBITDA = operating income + D&A, including acquired-intangible amortization.
- Dated forward P/E is a December 21, 2026 vendor snapshot, not a filing metric. Consensus EPS bases can differ across companies, so it is a contextual check rather than a precision ranking. [S8]

| Ticker | 3Y revenue CAGR | Gross / operating / FCF margin |   ROIC | Net debt / simple EBITDA | Dated forward P/E | Moat edge versus MRVL                                                                                  |
| ------ | --------------: | -----------------------------: | -----: | -----------------------: | ----------------: | ------------------------------------------------------------------------------------------------------ |
| MRVL   |          11.45% |       51.02% / 16.14% / 17.04% |  6.88% |                    0.70× |            19.83× | Custom silicon plus broad interconnect; lower current returns and substantial deal/dilution complexity |
| AVGO   |          24.38% |       67.77% / 39.89% / 42.13% | 16.91% |                    1.43× |            12.81× | Superior scale, margins, FCF, software diversification, and customer franchise                         |
| CRDO   |          93.53% |       68.04% / 33.33% / 30.48% | 86.90% |                   −3.01× |             9.91× | Faster growth and excellent current economics, but smaller scale and concentration/execution risk      |

Broadcom FY2026 full-statement parsing was unavailable, so its table uses FY2025 statements; FY2026 XBRL revenue was available but is not silently mixed into the FY2025 margin/ROIC calculation. Credo's unusually high ROIC partly reflects its small beginning capital base and should not be extrapolated. [S9][S10]

**Better-rival check:** Broadcom may be the superior core risk-adjusted investment: it has greater scale, substantially better margins and cash generation, and a lower dated forward P/E despite higher leverage. Credo offers higher growth and net cash but is a narrower, smaller franchise. MRVL must earn a place through custom/interconnect execution and per-share value creation, not simply through AI exposure. It is suitable only as a higher-risk satellite/watchlist candidate at this stage.

## Market reaction function

Two-year weekly shocks were identified mechanically; weekly volatility was 9.62%. “Coincided with” does not prove causation. [S8]

| Period                  |    Move | Catalyst assessment                                                                                                                                                             | Noise versus thesis signal                                                    |
| ----------------------- | ------: | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| 2026-05-25 → 2026-06-01 | +28.52% | Coincided with the May 27 Q1 release: revenue US$2.418bn, +28%; non-GAAP EPS US$0.80; Q2 revenue guide US$2.7bn; management said it significantly raised FY2027/FY2028 outlooks | Fundamental guidance signal, but do not annualize the price move              |
| 2026-10-26 → 2026-11-02 | −28.11% | Coincided with the all-stock Lumentum transaction announcement                                                                                                                  | Genuine deal/integration/dilution repricing; not automatically a thesis break |
| 2025-02-24 → 2025-03-03 | −22.85% | Single primary catalyst not verified                                                                                                                                            | Unattributed; require demand/guidance evidence before changing thesis         |
| 2026-11-09 → 2026-11-16 | −22.00% | Included routine November 12 board appointments, which do not explain the decline                                                                                               | Unattributed; governance event alone is not a causal explanation              |
| 2025-03-24 → 2025-03-31 | −20.33% | Single primary catalyst not verified                                                                                                                                            | Unattributed market move                                                      |
| 2026-07-06 → 2026-07-13 | −19.99% | Single primary catalyst not verified                                                                                                                                            | Unattributed market move                                                      |
| 2026-03-30 → 2026-04-06 | +19.96% | Single primary catalyst not verified                                                                                                                                            | Unattributed market move                                                      |
| 2026-12-07 → 2026-12-14 | +17.69% | Followed Q3 results and the raised FY2028 outlook, but the exact weekly contribution is not isolated                                                                            | Guidance-sensitive move; not proof of five-year cash flows                    |

**Reaction rule:** the market reacts immediately to custom-AI program news, quarterly guidance, optics/interconnect expectations, acquisition announcements, and risk appetite. Long-term owner earnings change only when design-win durability, customer economics after warrants, sustainable margins, integration, dilution, and cash returns change. Unattributed shocks are not retrofitted to a story.

## Market and secondary valuation snapshot

Dated December 21, 2026 vendor inputs: price US$171.8299, trailing GAAP EPS US$1.59, trailing P/E 108.07×, forward EPS US$8.66589, forward P/E 19.83×, market cap US$154.525bn, enterprise value US$155.235bn, beta 2.396, and 52-week range US$70.69–329.88. Vendor FY2027/FY2028 EPS estimates were US$4.34378/US$8.66589; FY2028 revenue consensus was US$21.980bn. [S8]

Static cash-flow cross-check:

1. TTM FCF = US$1.8153bn from the bridge above.
2. Dated EV / TTM FCF = `155.235 / 1.8153 ≈ 85.5×`.
3. TTM FCF less SBC = US$839.1m.
4. Dated EV / (TTM FCF − SBC) = `155.235 / 0.8391 ≈ 185.0×`.

These are deliberately backward-looking checks, not normalized forward FCF estimates during a rapid AI ramp. They nevertheless argue against aggressive terminal multiples and show why non-GAAP EPS cannot be treated as owner earnings without an SBC and warrant adjustment.

## Variant perception

Consensus already capitalizes substantial AI/custom-silicon and optics growth. The differentiated view is two-sided:

- **Against linear optimism:** reaching FY2028 consensus does not prove durable per-share owner earnings. Warrants reduce revenue, SBC is recurring, acquisitions add shares/intangibles, and purchase commitments amplify downside if customer programs normalize. Base fades to 18% after the near-term ramp, not the current 50%+ growth rate.
- **Against excessive skepticism:** the official Q4 guide and FY2028 outlook establish substantial near-term momentum, and Celestial/XConn plus Lumentum create real interconnect optionality. Unproved payoffs are not set to zero: Bull has a 20% probability and a credible path above consensus, while Base still reaches the FY2028 consensus EPS level.
- **Against GAAP/non-GAAP confusion:** FY2026 GAAP EPS contains a divestiture gain, while non-GAAP EPS excludes recurring SBC. The model uses a transparent trailing non-GAAP bridge and a separate cash-flow cross-check rather than presenting either GAAP or non-GAAP as complete economic truth.

## Scenario calibration

Starting EPS is sourced trailing non-GAAP EPS of US$3.65. Each scenario applies two years of near-term EPS CAGR followed by three years of stage-two EPS CAGR. No optional `drivers` block is used. Calculations below are scratch outputs before ticker-scoped engine sync.

| Scenario | Probability | Near-term EPS CAGR, 2Y | Years 3–5 EPS CAGR | Exit P/E | Year-2 EPS | Year-5 EPS | Terminal price |
| -------- | ----------: | ---------------------: | -----------------: | -------: | ---------: | ---------: | -------------: |
| Bull     |         20% |                  65.0% |              45.0% |      30× |     9.9371 |    30.2946 |         908.84 |
| Base     |         55% |         54.0849258804% |              18.0% |      22× |    8.66589 |    14.2383 |         313.24 |
| Bear     |         25% |                  35.0% |              −5.0% |      14× |     6.6521 |     5.7034 |          79.85 |

- Base near-term CAGR is exactly `sqrt(8.66589 / 3.65) − 1`, reaching dated FY2028 vendor consensus. The subsequent 18% fade is a deliberate normalization assumption, not a claim that FY2029–FY2031 consensus exists.
- Bull Year-2 EPS of US$9.9371 exceeds the dated analyst high of US$9.17 and requires upside beyond the current FY2028 outlook, strong scale-up optics/custom execution, and substantial operating leverage. The 45% fade and 30× exit require still-exceptional growth at the horizon.
- Bear retains 35% near-term growth before a −5% fade; it does not assume an immediate collapse. It models a cycle in which customer programs, pricing, or integration disappoint after commitments are made.
- Probability-weighted terminal price is approximately US$374.013, raw multiple 2.1766×, and mean-wealth five-year annualized price return 16.83% before actual engine dividends and risk conventions. These are not synced outputs or a purchase instruction.
- **Independent-review probability correction:** the initial draft used 20%/50%/30%. Source-only local review and the deterministic live-repository smoke gate identified tail triple-counting from combining a 30% Bear weight with negative terminal growth and a low exit P/E. Final weights use the repository-standard 20%/55%/25%; growth and exit assumptions are unchanged. This is a calibration correction, not new fundamental evidence or an attempt to create a BUY result.
- Cross-sectional anchors: VT uses 20/60/20 probabilities, 8%/5%/2% growth, and 25×/20×/15× exits. ANET uses 20/55/25 with 25%/8.83%/5% stage-two growth and 48×/32×/20× exits. NVDA uses 20/55/25 with 22%/2.96%/−5% stage-two growth and 28×/20×/15× exits. TSM uses 20/55/25 with 20%/10%/−2% stage-two growth and 28×/22×/15× exits.
- MRVL Base 22× matches TSM but requires stronger growth than TSM's Base to offset weaker current returns and higher dilution/deal complexity. Bull 30× is a small premium to NVDA/TSM and must be justified by exceptional terminal growth. Bear 14× is below VT/NVDA/TSM to reflect lower quality and potential cycle/deal disappointment. The 85.5× static EV/FCF check argues against a higher terminal set.
- Catastrophic customer loss, broad export restrictions, or severe transaction failure remain outside ordinary Bear where appropriate to avoid counting the same tail repeatedly in probability, growth, and exit multiple.

`belief_state.thesis_intact_probability = 0.72` is assigned from explicit primary-source review: strong demand, interconnect IP, and balance-sheet liquidity support durability, while customer concentration, warrants, dilution, acquisition integration, commitments, and cyclicality leave a material break hazard. It is independent of legacy probability, confidence, and scenario probabilities.

## Red-team case

1. **AI revenue can be real while per-share economics disappoint.** Customer warrants reduce reported revenue and can add 59.0m shares; SBC and acquisition shares can outweigh repurchases. Headline revenue and non-GAAP EPS do not settle owner-earnings quality.
2. **The customer warrant may signal bargaining power rather than free upside.** An US$8.1bn grant-date fair value tied primarily to customer revenue milestones is economically material. A design win with expensive consideration is not equivalent to an unencumbered high-margin franchise.
3. **The commitment surge can reverse from visibility to cyclical exposure.** Q3 foundry/test/assembly commitments rose to US$12.0912bn from US$2.6658bn at year-end. If customer demand shifts, capacity reservations and inventory can compress margins and cash conversion.
4. **Concentration is increasing during the ramp.** Customer A reached 22%, distributor A 46%, and four customers 72% of gross AR. A program delay or in-sourcing decision can affect revenue, receivables, utilization, and valuation simultaneously.
5. **Acquisition-led growth adds execution and accounting risk.** Celestial had not contributed material revenue/earnings by Q3; goodwill and intangibles are large. Lumentum adds specialized compound-semiconductor manufacturing to a historically fabless model and requires substantial share issuance.
6. **The Lumentum projections are not a reliable underwriting base.** The S-4's US$115.0bn combined FY2031 revenue and US$10bn incremental non-GAAP operating income from synergies are unaudited management projections, not public guidance or targets, and were not examined by independent accountants.
7. **Non-GAAP EPS can hide recurring economic costs.** TTM SBC is US$976.2m; static EV/(FCF−SBC) is approximately 185×. Excluding SBC may be useful for basis-matched consensus modeling but not for declaring the stock cheap.
8. **Broadcom may simply be the better investment.** It has superior current margins, cash generation, scale, and a lower dated forward P/E. MRVL's higher-risk growth must overcome an attractive direct alternative.
9. **Shipment geography does not eliminate China/export risk.** The 43% China shipment share includes non-China customers' factories, but export controls, supply-chain restrictions, and geopolitical disruption can still affect end customers and manufacturing.
10. **The starting valuation leaves little room for execution error.** High trailing GAAP P/E and static cash-flow multiples coexist with beta 2.396 and large weekly shocks. Even good operating results can produce poor returns if expectations outrun cash realization.

### Asymmetric-evidence review

Costs and headwinds are easier to document than future payoffs. The model does not erase unproved upside: Bull receives 20% probability, 65% near-term growth, and 45% stage-two growth; Base reaches the FY2028 consensus EPS level and then compounds at 18%. Conversely, management's projections and customer enthusiasm are not treated as guaranteed cash flows: Bear retains 25% probability after the anti-tail-stacking correction, the cash-flow cross-check explicitly subtracts SBC, and terminal multiples remain bounded. Acquisition synergies and warrant benefits receive no separate hidden value outside the scenarios.

## Claim-to-source map

| ID  | Primary source                                                                                                                      | Claims supported                                                                                                | Confirmation status                                                                                                              |
| --- | ----------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| S1  | [FY2026 Form 10-K][S1], filed 2026-03-11, `fil_0001835632-26-000011`                                                                | Annual financials, mix, divestiture, customers, commitments, segment and policy footnotes                       | Most core financial claims adapter-confirmed at 80%; SBC and some commitment/amortization figures direct-read after weak matches |
| S2  | [Q3 FY2027 Form 10-Q][S2], filed 2026-12-01, `fil_0001835632-26-000034`                                                             | Quarterly/nine-month statements, concentration, warrant, NVIDIA preferred, acquisitions, commitments, factoring | Core statements generally 80%; warrant size 80%; direct-read exceptions documented above                                         |
| S3  | [Q3 FY2027 earnings Exhibit 99.1][S3], filed 2026-12-01                                                                             | GAAP/non-GAAP results, Q4 guidance, EPS reconciliation inputs                                                   | Official SEC exhibit direct read                                                                                                 |
| S4  | [Official proofread Q3 transcript][S4], furnished 2026-12-01                                                                        | Raised FY2028 outlook, management intent and capital-allocation commentary                                      | Official SEC-furnished transcript direct read; forward claims not treated as achieved                                            |
| S5  | [December 1 Form S-4][S5]                                                                                                           | Lumentum terms, projections, synergies, termination fees, projection caveats                                    | SEC filing direct read; management projections explicitly unaudited and not guidance                                             |
| S6  | [December transaction presentation][S6]                                                                                             | Lumentum strategic rationale, ownership, premium, synergies, specialized manufacturing                          | Official IR deck direct read                                                                                                     |
| S7  | [Q1 FY2027 earnings Exhibit 99.1][S7], filed 2026-05-27                                                                             | Q1 results, Q2 guidance, price-shock catalyst                                                                   | Official SEC exhibit direct read                                                                                                 |
| S8  | Local snapshots `scratch/mrvl-research/market-snapshot.json`, `price-shocks.json`, and `calculations.json`, generated 2026-12-21/22 | Dated market/consensus inputs, weekly shocks, peer/scenario arithmetic                                          | Vendor data and deterministic local calculations, not primary filing evidence                                                    |
| S9  | [Broadcom FY2025 Form 10-K][S9]                                                                                                     | AVGO peer statement inputs                                                                                      | Direct filing calculations under stated common conventions; FY2026 full-statement parsing unavailable                            |
| S10 | [Credo FY2026 Form 10-K][S10]                                                                                                       | CRDO peer statement inputs                                                                                      | Direct filing calculations under stated common conventions                                                                       |
| S11 | [November 12 8-K][S11]                                                                                                              | Routine board appointments during an otherwise unattributed price shock                                         | SEC event reviewed; no causal inference made                                                                                     |
| S12 | [December 10 8-K][S12]                                                                                                              | Routine US$0.06 quarterly dividend                                                                              | SEC filing reviewed; no thesis change                                                                                            |

## Open questions and unverified items

1. What revenue, gross margin, and fully diluted per-share economics are associated with each customer-warrant tranche, and how will ASU 2025-04 change presentation?
2. How much of the US$12.0912bn foundry/test/assembly commitment is noncancelable, covered by firm customer orders, or exposed to program delays?
3. Can Celestial AI and XConn move from immaterial contribution to attractive incremental ROIC without further large equity issuance?
4. What customer identities, program durations, second-source arrangements, and pricing terms sit behind the 22% customer and 46% distributor concentrations?
5. Will Lumentum close on the expected terms, and can Marvell integrate specialized manufacturing without impairing its fabless capital efficiency?
6. How much weight, if any, should be assigned to S-4 projections that reach US$79.3bn standalone and US$115.0bn combined FY2031 revenue, given their explicit non-guidance status?
7. What normalized FCF and SBC-adjusted FCF will accompany FY2028 non-GAAP EPS near US$9?
8. Can the business reduce customer/distributor concentration while sustaining data-center growth?
9. Six weekly price shocks remain unattributed to a sufficiently verified single primary catalyst. The November 9–16 decline is not explained by routine board appointments.
10. No fresh-subagent Blind Checker was used; source-only local independent review is a process limitation to carry into handoff.

## Falsifiers and candidate dated predictions

| ID                             | Prospective claim                                                                                                                                      | Target date | Probability |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------- | ----------: |
| `mrvl-q4-fy27-guidance`        | Q4 FY2027 official revenue is US$3.705–4.095bn AND non-GAAP EPS is US$1.38–1.56                                                                        | 2027-03-15  |        0.80 |
| `mrvl-fy28-revenue-eps`        | FY2028 official revenue is at least US$22bn AND non-GAAP EPS is at least US$8.50                                                                       | 2028-03-31  |        0.55 |
| `mrvl-scale-up-optics-fy28`    | Official FY2028 disclosures confirm scale-up optics revenue exceeded US$1bn annualized run rate by fiscal year-end                                     | 2028-03-31  |        0.60 |
| `mrvl-lumentum-close-2027`     | The Lumentum transaction officially closes by December 31, 2027                                                                                        | 2027-12-31  |        0.60 |
| `mrvl-lumentum-cost-synergies` | If Lumentum closes by March 31, 2028, official disclosures within four quarters after close confirm at least US$1bn annualized run-rate cost synergies | 2029-03-31  |        0.55 |

### Thesis-kill triggers

- A major custom-silicon or interconnect customer cancels, in-sources, or materially renegotiates a program, causing a durable reduction in expected owner earnings.
- Customer-warrant vesting, SBC, acquisition issuance, and preferred conversion produce per-share economics materially below headline revenue/non-GAAP EPS progress without a credible correction.
- Purchase commitments and inventory remain elevated while orders, margins, and cash conversion deteriorate beyond a normal short inventory correction.
- Celestial/XConn/Lumentum integration destroys value, requires materially greater dilution, or creates persistent manufacturing/execution underperformance.
- FY2028 revenue/EPS guidance is missed materially without a credible cyclical recovery path, or normalized FCF fails to approach the earnings narrative over time.
- Gate 1 only if `thesis_intact_probability` falls below 0.15 after a fresh primary-source review; price volatility alone is insufficient.

## Initial action

Register MRVL as a zero-share watchlist name with an EPS override of US$3.65, Bull/Base/Bear probabilities 20%/55%/25%, and next internal review on March 15, 2027 after anticipated Q4/FY2027 results. March 15 is an internal review date, **not an announced earnings date**. Reassess guidance resolution, warrant accounting, SBC/dilution, purchase commitments, normalized FCF, customer concentration, and Lumentum closing conditions before any entry decision. No purchase is authorized by this dossier.

[S1]: https://www.sec.gov/Archives/edgar/data/1835632/000183563226000011/mrvl-20260131.htm
[S2]: https://www.sec.gov/Archives/edgar/data/1835632/000183563226000034/mrvl-20261031.htm
[S3]: https://www.sec.gov/Archives/edgar/data/1835632/000110465926133339/tm2630963d1_ex99-1.htm
[S4]: https://www.sec.gov/Archives/edgar/data/1835632/000110465926133817/tm2630233d7_425.htm
[S5]: https://www.sec.gov/Archives/edgar/data/1835632/000110465926133358/tm2630233-1_s4.htm
[S6]: https://investor.marvell.com/_assets/_5cb3debac6c9c676249c6ad7e2e179f8/marvell/files/654831/MRVL-LITE_Presentation_Deck_-_FINAL-12.1.2026.pdf
[S7]: https://www.sec.gov/Archives/edgar/data/1835632/000183563226000014/q127_8kx522026ex-991.htm
[S9]: https://www.sec.gov/Archives/edgar/data/1730168/000173016825000121/avgo-20251102.htm
[S10]: https://www.sec.gov/Archives/edgar/data/1807794/000162828026043303/crdo-20260502.htm
[S11]: https://www.sec.gov/Archives/edgar/data/1835632/000183563226000026/mrvl-20261111.htm
[S12]: https://www.sec.gov/Archives/edgar/data/1835632/000162828026078397/mrvl-20261210.htm
