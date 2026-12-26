# Alphabet | What would make the stock outperform?

**26 December 2026 · GOOG · PR #977 · USD per share unless specified.** The comparison fixes the seven paths in `03d4a661f`, the 20/55/25 macro odds, capital costs, stake marks and dividend policy. The analyst has seen the price. Evidence and forecast judgments are separated below.

## Executive summary

**Paid Search is the largest omission.** The prior Base assumed clicks and price both slowed immediately below their weakest readings of 2026. More commercial surfaces are opening while advertiser economics have held up. Let some of the improvement persist, pay for the traffic and test losing that lead. Cloud orders deserve a smaller update because power and installed machines limit billable usage.

| Change from frozen prior                                 | FY31 proceeds discounted at 6.5% | Direct operating DCF |
| -------------------------------------------------------- | -------------------------------: | -------------------: |
| Prior                                                    |                          250.948 |              223.055 |
| Paid volume after traffic costs                          |                           +4.664 |               +4.113 |
| Auction price and mix                                    |                           +3.036 |               +2.693 |
| Hosted usage within existing fleet                       |                           +0.535 |               +0.526 |
| **Updated**                                              |                      **259.183** |          **230.387** |
| Equal input changes in the opposite direction from prior |                          242.760 |              215.690 |

Run `python -m scripts.analysis.goog_sensitivities` for the bridge, cases and hurdles. Each contribution averages marginal dollars across all six orders of applying the three updates. That allocates funding, repurchase and terminal interactions once. Differences in the last decimal reflect rounding. Reverse the signed distances from each old input to its new level with the same cost and utilization rules. The two changes are +8.24 and −8.19 on unrounded figures. Similar magnitude checks the plumbing. It cannot establish that the estimates are unbiased.

At the frozen 289.20 quote, expected proceeds imply **4.19% annualized** including dividends. The 12% entry price is 201.50. The interesting upside is **duration plus pricing**. Sustaining Q3 paid metrics through FY33 and halving the pace of hosted yield erosion produces 306.41 at the benchmark, 271.52 direct and a 7.74% annualized return. This clears one hurdle. Neither customer commitments nor chip benchmarks establish both conditions.

## Baseline and new evidence

### Paid Search | volume and auction clearing price

| Year-over-year metrics     | Paid clicks |      CPC | Source and locator               |
| -------------------------- | ----------: | -------: | -------------------------------- |
| Q1 2026                    |         13% |       5% | [Q1 10-Q p. 41][q1]              |
| Q2                         |         13% |       3% | [Q2 10-Q p. 48][q2]              |
| Q3                         |          8% |       4% | [Q3 10-Q p. 51][q3]              |
| Nine months                |         11% |       4% | [Same table][q3]                 |
| FY27 Base, prior → revised |      6 → 8% | 2.2 → 3% | Lowest reading on each dimension |
| FY27 Bull, prior → revised |     8 → 11% | 2.3 → 4% | Nine-month readings              |

The [Q2 call][call2] (Schindler, advertiser tools) reports half a million AI Max adopters and about 15% higher conversions **or value** at similar ROAS for adopters of campaigns like AI Max or PMax. Selection, mix and shared attribution preclude multiplying ad revenue by 1.15. The [Q3 call][call] (Schindler, Search and Q&A) says the majority of AI Mode queries are incremental. Management cites FX as the biggest deceleration driver and also acknowledges weaker AI Mode monetization. [Google's October 28 launch][ads] adds ten countries and US follow-up ads. Similar sponsored and organic product-list click rates refer to a short US sample inside AI Mode. They do not measure revenue parity with traditional Search.

This creates inventory and bidding opportunities. Count monetized demand only through clicks × CPC. The Q3 proxy grows 12.32% versus reported Search & other growth of 12% ([Q3 slides][deck], earnings highlights). Definitions span properties and exclude some revenue, so treat this as a proxy ([Q3 pp. 46, 50–52][q3]). Search TAC rate was broadly stable. The [Q2 call][call2] (Pichai, Search) cites the lowest AI Mode response costs since launch. Aggregate inference spending can still rise.

- Apply 100%, two-thirds and one-third of the gap between each year's old rate and the target by FY27–29. Resume old rates in FY30. This preserves the larger customer and revenue base. Three years is an underwriting assumption. Resetting the **level** in FY30 cuts value to 251.90, erasing 7.28 of the 8.24 gain. This is the most important test.
- Retain 54% pre-depreciation Search contribution on auction growth. Charge an additional ten cents of serving expense per dollar of traffic growth measured at the old price curve. This leaves 44% on incremental volume before D&A. Compare cautiously to 40.7% reported Q3 Services operating margin after D&A ([CFO segment review][call]). There is no disclosed standalone margin.
- Budget fifteen cents of additional annual investment per incremental volume dollar. This approximates a rough FY26 capital intensity of 46% × 132.3B in non-hosted spend divided by 391.5B Services sales. The 46% scaling factor borrows the residual after Cloud and Bets in the SOTP capital allocation. Alphabet does not disclose the split. Apply the standard 65/35 server/building split, replacement floor, commissioning lag and depreciation. The first year uses installed capacity. Tight headroom or lower returns require revisiting this estimate.
- FY27 Base Search rises from 280.06B to 287.58B. Extra traffic at the old CPC accounts for 5.28B. EBIT rises 3.53B, capex 0.79B and FCF 1.76B after other cash effects. By FY31 Base Search rises from 367.83B to 390.36B, net income from 264.52B to 273.36B and FCF from 295.00B to 302.25B. Bull Search rises from 406.20B to 446.36B. These are model outputs from `goog_cash_flows.forecast` with `PRIOR_PATHS` and `PATHS`.

### Cloud | replenish contracted demand, then bill only usable hours

| USD billions                                    | Cloud backlog | Group backlog | Expected group conversion in 24 months | Quarterly Cloud sales | Δ Cloud backlog + sales |
| ----------------------------------------------- | ------------: | ------------: | -------------------------------------: | --------------------: | ----------------------: |
| [March, Note 2 p. 12][q1]                       |         462.3 |         467.6 |                          Just over 50% |                     — |                       — |
| [June, Note 2 p. 15 and segment table][q2]      |         513.9 |         519.5 |                          Just over 50% |                24.768 |                  76.368 |
| [September, Note 2 p. 15 and segment table][q3] |         560.8 |         567.7 |                          Just over 55% |                30.709 |                  77.609 |

The last column is a replenishment proxy. FX, contract revisions, usage outside backlog and acquisition mix can all move it. Q1 expanded the perimeter to contracts of a year or less. Even deducting all 16.8B of related-party Crux group backlog from the September Cloud proxy leaves 60.81B. Applying 55% mechanically to Cloud yields 308.44B. Base needs 418.16B through September 2028 (36B Q4 estimate + 185.80B FY27 + 75% of 261.81B FY28), leaving 109.72B to earn through usage, shorter deals and new deliveries. Bull needs 487.07B. Group timing cannot guarantee Cloud timing.

[Kurian in Q2][call2] reported existing customers exceeding commitments by over 50%. [Q3 prepared remarks and Cloud Q&A][call] describe more than 2,600 customers using at least 100B tokens over twelve months, over 4× spending with Google among the year-ago Gemini Enterprise cohort and over 100M knowledge-work seats across AI services. Cohort selection and bundled seats limit inference. Agents also consume storage, databases and security. [December retail deployments][shop] and [Salesforce integration][sales] corroborate distribution without establishing paid incremental dollars.

Credit only strong hosted orders. Assume one-fifth of the 50% excess translates to incremental requests in Build and Tight, two-fifths in Hosted. The 10/20% choices discount unrelated products and demand already modeled. These are scenario judgments. Apply the full increase for two years, then two-thirds and one-third before disappearing in FY31. Cap paid hours at 85%, retain the variable cost per hour and existing leases, and leave the installed fleet unchanged. In FY27 the three strong books already hit the ceiling. Incremental FY28 paid hours are 2.95B Build, 2.00B Tight and 1.74B Hosted. Conditional Base FY28 hosted revenue rises from 112.09B to 118.06B. Weak orders and customer-hosted Systems receive zero incremental usage.

### Where upside is already paid for

| Evidence                                                            | Existing credit and decision                                                                                                                                                                                                                                                                                                                    |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Broadcom 8-K, Item 8.01][avgo] and [Anthropic][anth]               | Roughly 3.5 GW via Broadcom beginning in 2027, conditional on commercial success. [Oracle][oci] supplies power, cooling and datacenter networking. [Blackstone][bx] targets 500 MW initially. Delivery channels may overlap. Preserve FY27 Systems transfers of 2.9 GW and separate hosted hours. No second revenue line or free shell savings. |
| [November TPU release][chips]                                       | Up to 80% better 8i inference price-performance is a customer metric. Throughput, power, product mix and discounts determine retained economics. Model slower net yield decay separately. Leave chip density, hardware transfer price, refresh cost and gross margin unchanged.                                                                 |
| [Q3 highlights][deck] and [subscription commentary][call]           | 1B+ Gemini monthly users and 150M YouTube Music and Premium subscribers including trials. Base and Bull already add 8B and 20B to FY31 consumer revenue. At 1B users that requires about 0.67 and 1.67 per month across the whole base. Wait for paid mix, retention, bundled discounts and creator costs before adding more.                   |
| [Q3 Notes 3, 11 and pp. 58–59][q3] and [prior underwriting][thesis] | Existing Waymo and equity proceeds remain separate from operating cash flow. No second mark on portfolio gains, no free gain from share authorization. 69.5B remained authorized with no repurchases through Q3.                                                                                                                                |

## Red team and conditions for changing the forecast

| One experiment at a time from the revision                            | Benchmark | Direct | What would change the decision                                                           |
| --------------------------------------------------------------------- | --------: | -----: | ---------------------------------------------------------------------------------------- |
| Old Search level by FY30                                              |    251.90 | 224.06 | Test loss of share and reversal of ad density after rollout                              |
| 1 point higher TAC and 2 higher inference expense on all Search sales |    249.48 | 221.74 | Reconcile distribution renewals, depreciation and serving costs                          |
| Non-Bear Q3 clicks and CPC every year through FY33                    |    288.60 | 255.97 | Require durable paid growth and margins across cycles                                    |
| Non-Bear annual hosted yield erosion of 2.5%                          |    277.00 | 245.93 | Track realized revenue per comparable productive hour, net of rebates                    |
| Flat non-Bear hosted yield                                            |    297.33 | 263.66 | Require proof of retained productivity after mix and costs                               |
| Persistent Search plus 2.5% erosion                                   |    306.41 | 271.52 | Both independent conditions must hold                                                    |
| Flat Search in AI bust                                                |    264.13 | 234.49 | Test ad resilience during infrastructure retrenchment                                    |
| Prior Normal Search in AI bust                                        |    275.77 | 244.12 | Hold Erosion capex fixed as a diagnostic only, then check whether it can support traffic |

Charging the same incremental traffic opex and capex as in the main revision lowers the Normal-in-bust diagnostic to **272.92 benchmark, 241.72 direct and a 182.81 Bear exit**. The resulting 13.74 per share of potential benchmark upside depends on Search resilience, with all other stresses retained.

The last two diagnostics expose a structural assumption. The entire 25% bust bucket carries seven annual 4% declines in Search. A regime probability does not prove a joint failure probability. Restoring prior Normal traffic raises the Bear exit from 108.64 to 198.19 before funding additional traffic. Retain the joint loss stress for risk review. Estimate a conditional ad split separately when evidence supports it. Do not silently use the loss test to set the most likely operating forecast.

## Accounting and peer checks

[Alphabet Q3 10-Q][q3] Notes 1–3, 4–6, 10–13 and 15 and MD&A pp. 47, 58–59 provide the following controls.

- Consumption follows use, subscriptions follow the service term and hardware follows transfer, net of expected returns. Allocate distinct obligations and defer support. [CFO TPU Q&A][call] confirms signed systems enter backlog before inventory and billing. Check inventory, receivables and collections together.
- Nine-month equity gains of 127.282B stay outside recurring earnings. SBC expense of 23.9B differs from the 23.338B cash-flow addback. Awards consume cash or shares. Q3 diluted and basic denominators were 12.368B and 12.256B. Shared AI research, the March 11 Wiz acquisition and related-party Crux complicate standalone margins.
- Uncommenced leases of 130.5B, 924.4B of mixed purchase commitments (213.4B due within a year), 75.7B backstops and 22.8B guarantees (including 6.6B of TPU exposure) have different timing and contingencies. Keep the 1× net debt/EBITDA model limit distinct from any contractual covenant. Check fixed cash dates before increasing utilization or removing costs.

| September 2026 quarter         | Sales, B |    YoY | Added sales, B | EBIT margin | Incremental EBIT / added sales |
| ------------------------------ | -------: | -----: | -------------: | ----------: | -----------------------------: |
| [Google Cloud][g26]            |   30.709 | 102.6% |         15.552 |       36.2% |                          48.4% |
| [AWS, segment results][am26]   |   45.984 |  39.3% |         12.978 |       38.7% |                          48.8% |
| [Azure, product revenue][ms26] |   33.165 |  48.2% |         10.781 | Undisclosed |                    Undisclosed |

Cloud added more quarterly revenue than either rival with incremental profitability close to AWS. Workspace, acquired security and system transfers distort that comparison. Capping modeled Cloud EBIT at 36.2% takes benchmark value to 249.93. Look for ex-system growth with realized cash margins.

| Group             | Q3 sales YoY | TTM gross / operating / FCF margins | ROIC proxy | Net LT debt / EBIT |  EV/EBITDA |
| ----------------- | -----------: | ----------------------------------- | ---------: | -----------------: | ---------: |
| [Alphabet][g26]   |        24.7% | 60.9 / 33.3 / 4.2%                  |      30.4% |             −0.89× |     18.64× |
| [Microsoft][ms26] |        18.8% | 67.7 / 47.1 / 17.3%                 |      35.7% |             −0.20× | Unverified |
| [Amazon][am26]    |        12.1% | 51.4 / 13.1 / −5.9%                 |      16.2% |              0.56× | Unverified |

Use income, cash flow and balance sheet tables through September with [Alphabet FY25][g25], [Alphabet Q3 2025][gq], [Microsoft June][msj], [Microsoft prior September][msp], [Amazon FY25][am25] and [Amazon prior September][amp]. FCF subtracts gross cash capex. ROIC divides trailing EBIT after group effective tax by average September equity plus long-term debt less cash and current securities. Current borrowings, leases, investment marks and differing expense classifications limit comparison. EV/EBITDA uses the frozen GOOG JSON market fields (3,458.68B / 185.52B). This multiple ignores the cash replacement burden. Microsoft has the stronger current cash conversion. Without same-date peer valuations the evidence cannot establish relative expected return.

## Price shocks and open questions

Weekly labels from the GOOG and VT history files, returns in percent. Event windows are prompts for research. Attribution remains unverified.

| Week       | GOOG / VT      | Reaction                                                                                   |
| ---------- | -------------- | ------------------------------------------------------------------------------------------ |
| 2026-10-26 | −12.31 / −0.37 | Q3 week. Reconcile capex and delivery economics before treating it as permanent impairment |
| 2026-04-27 | +11.95 / +0.73 | Q1 week. Adjust for the change in backlog definition                                       |
| 2026-07-27 | +11.77 / +1.08 | Follows Q2. Verify paid demand through collections                                         |
| 2025-09-01 | +10.13 / +0.46 | Possible remedies repricing. Revisit distribution TAC on binding changes                   |
| 2026-11-16 | −9.75 / −8.51  | Broad selloff. Check rates before changing operating inputs                                |
| 2025-02-03 | −8.98 / +0.18  | Possible earnings reaction. Repeated deterioration in paid share would matter              |

**Next review by February 15, 2027.** Recalculate paid metrics on each release. Two consecutive prints at or above 8% clicks and 4% CPC with stable Search TAC and Services margin ≥40% warrant testing another year of carry. Two below 6% and 2.2% respectively, or persistent margin loss, warrant unwinding it. Require evidence of billed volume beyond existing orders, replenishment excluding related parties and collections before extending usage. Remove the overlay if commitments rise while comparable paid usage stalls. Ask for comparable yield after mix, powered capacity, and cash cost per query. When unavailable, leave repricing conditional. Issuer copies were used. EDGAR adapter confirmation and a fresh price-blind run remain outstanding.

## Can the review process detect a downward bias?

As of December 26 the [calibration report](../../../scripts/analysis/calibration_report.py) has **zero eligible manual resolutions** for GOOG and for the portfolio. It excludes seven portfolio resolutions lacking usable timing or verification. This identifies a measurement gap. It gives no estimate of realized portfolio bias.

A separate historical check asks how often a forecast **moved**, irrespective of eventual accuracy. On the first-parent history of `3360ef5e3` since September 1, 2026, compare each changed ticker evidence file to its parent. Require an existing Base scenario on both dates. Keep newly added claims with strength ≥0.50, no end date and a bullish or bearish direction. Drop mixed-sign sets. Compare Base near-term EPS growth, falling back to the single-stage rate, with changes rounded to one basis point.

| New evidence in a ticker and commit | Higher growth | Unchanged | Lower growth |
| ----------------------------------- | ------------: | --------: | -----------: |
| Bullish only, 14 observations       |             5 |         7 |            2 |
| Bearish only, 12 observations       |             0 |         8 |            4 |

Growth moved with the signal 5/14 versus 4/12 times. These similar rates give little evidence of a universal tilt. The two opposite moves after favorable evidence ([AVGO](https://github.com/ryusoh/fund/commit/dbe73c928) and [PDD](https://github.com/ryusoh/fund/commit/3cf98e0f2)) are candidates for review. Evidence can also affect margins, duration, multiples or risk. Multiple commits per issuer, changes of fiscal basis, bundled revisions and missing attribution to individual agents prevent a causal inference. The [December 22 and 23 lessons](../../../data/analysis/lessons.jsonl) also identify conservative starting assumptions and excessive conditions on Bull outcomes. These are recurring failure modes worth testing individually.

Two controlled checks on the [existing thesis verifier](../../../scripts/analysis/verify_thesis.py) explain how an asymmetric review can pass.

- In `check_calibration_overconfidence`, ten hypothetical eligible forecasts of 80% with no occurrences give +80 percentage points of event-probability error and a warning. Ten at 20% with all occurring give −80 points and pass. Both have a 0.64 Brier score. Flipping the event from a beat to a shortfall leaves the check unchanged. This check had no scorable observations in GOOG, so it did not drive this revision.
- In `check_unabsorbed_evidence_inertia`, appending this evidence to an unchanged forecast warns. Changing only Bear exit P/E by −0.01× clears that warning with no change in Search or Cloud. A parameter edit alone cannot establish that the specific omission was fixed.

Treat these as workflow limitations. For prospective monitoring, compute **sign × (outcome − original probability)** where the sign is +1 for a favorable event and −1 for an adverse event. Positive values mean outcomes were better than expected. The [proposal code](../../../scripts/analysis/parameter_proposals.py) already does this for signed events. Group correlated observations, show sample sizes and flag large errors of either sign. Keep unsigned legacy forecasts separate. A direction mismatch between evidence and revisions should require a reason and a dollar reconciliation, never an automatic uplift or a target price. No shared gate thresholds or portfolio rules change here.

Register two public tests now. The thresholds sit between the old and new levels in the affected paths. The probabilities are sums of scenario weights, not empirically calibrated frequencies.

| Event and source for resolution                            | Direction | Prior → revised probability | Prior → revised Base level |
| ---------------------------------------------------------- | --------- | --------------------------: | -------------------------: |
| FY27 Search & other ≥285B, annual revenue table            | Favorable |                    20 → 75% |         280.060 → 287.578B |
| FY28 Cloud <265B including transfers, annual segment table | Adverse   |                    80 → 47% |         255.836 → 261.814B |

Only Bull exceeded the Search threshold before. All four central paths now do too. Build and Tight move above the Cloud threshold, removing 33 points of shortfall probability. Retain the original point forecasts and score both vintages at the first comparable release. Changes in reported sales alone cannot identify traffic quality or hosted yield.

## Repeatable review against directional bias

1. Save the original forecast, evidence cutoff and already credited dollars before looking at the quote. Mark a price-aware revision as such.
2. Ask independently what could produce more **and** less cash than that prior. For each sign record the observation, baseline, mechanism, overlap, costs, duration, dollars per share and reversal trigger. Apply the same proof threshold to speculative costs and speculative savings. Quarantine both if the link is missing.
3. Separate the operating forecast from the portfolio loss limit. Cross independent business outcomes before combining them. Identify any forced correlations and rerun them separately.
4. Replay zero, signed reverse and candidate changes. Verify accounting identities, price-independent inputs, unchanged odds and exact attribution. A blind reviewer should challenge omitted upside and unsupported downside explicitly. Similar output magnitudes are never a target.
5. Freeze predictions at publication. At the next print compare signed errors in clicks, CPC, paid usage, margins and FCF against both vintages. Across names track mean signed error, absolute error and the fraction of equally supported proposals incorporated by sign. Correct persistent optimistic or pessimistic errors at the driver level. One case cannot establish a system-wide tendency.

[q1]: https://abc.xyz/files/doc_financials/2026/q1/GOOG-10-Q-Q1-2026.pdf
[q2]: https://abc.xyz/files/doc_financials/2026/q2/GOOG-10-Q-Q2-2026.pdf
[q3]: https://abc.xyz/files/doc_financials/2026/q3/GOOG-10-Q-Q3-2026.pdf
[call2]: https://abc.xyz/investor/events/event-details/2026/2026-Q2-Earnings-Call-2026-GgTAq7Is0z/default.aspx
[call]: https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx
[deck]: https://s206.q4cdn.com/479360582/files/doc_financials/2026/q3/2026q3-alphabet-earnings-slides.pdf
[ads]: https://blog.google/products/ads-commerce/ads-in-ai-mode-global/
[shop]: https://www.googlecloudpresscorner.com/2026-12-15-12-Days-of-Agentic-Shopping-How-Global-Retailers-Use-Google-Clouds-Gemini-for-Customer-Experience-to-Reinvent-the-Holiday-Customer-Journey
[sales]: https://www.googlecloudpresscorner.com/2026-12-09-Google-Cloud-and-Salesforce-Launch-Geminiforce-so-Sellers-Can-Prep,-Pitch,-and-Follow-Up-Without-Switching-Apps
[avgo]: https://investors.broadcom.com/static-files/c906d370-921b-4bc2-bb7b-57877dfcf1ae#page=2
[anth]: https://www.anthropic.com/news/google-broadcom-partnership-compute
[oci]: https://www.googlecloudpresscorner.com/2026-10-27-Oracle-Brings-Google-TPUs-to-Oracle-Cloud-Infrastructure
[bx]: https://www.blackstone.com/news/press-releases/blackstone-announces-joint-venture-with-google-to-create-new-tpu-cloud/
[chips]: https://cloud.google.com/blog/topics/ai-infrastructure/tpu-8tx-and-tpu-8i-max
[thesis]: ../../thesis/GOOG.md
[g26]: https://s206.q4cdn.com/479360582/files/doc_financials/2026/q3/2026q3-alphabet-earnings-release.pdf
[g25]: https://s206.q4cdn.com/479360582/files/doc_financials/2025/q4/2025q4-alphabet-earnings-release.pdf
[gq]: https://abc.xyz/files/doc_financials/2025/q3/2025q3-alphabet-earnings-release.pdf
[am26]: https://s2.q4cdn.com/299287126/files/doc_earnings/2026/q3/earnings-result/AMZN-Q3-2026-Earnings-Release.pdf
[am25]: https://s2.q4cdn.com/299287126/files/doc_earnings/2025/q4/earnings-result/AMZN-Q4-2025-Earnings-Release.pdf
[amp]: https://ir.aboutamazon.com/news-release/news-release-details/2025/Amazon-com-Announces-Third-Quarter-Results/default.aspx
[ms26]: https://www.microsoft.com/en-us/investor/earnings/fy-2027-q1/press-release-webcast
[msj]: https://www.microsoft.com/en-us/investor/earnings/fy-2026-q4/press-release-webcast
[msp]: https://www.microsoft.com/en-us/investor/earnings/fy-2026-q1/press-release-webcast
