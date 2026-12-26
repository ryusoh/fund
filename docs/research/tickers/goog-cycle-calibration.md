# Alphabet | How often does a spending boom reverse?

GOOG · December 26, 2026 · USD per Class C share

The [subsequent monetization study](goog-monetization.md) updates Search and Cloud prices while retaining the probabilities below.

## Executive summary

**Use 11% for a sharp FY28 cut and 22% for a cut by FY29.** The old 25% came from the [portfolio stress policy][policy]. The [previous review][prior] put all of that risk in FY28 and split Search evenly because dependence was unknown. It conflated the timing of equipment purchases, the economics of the build and the health of the ad auction.

I estimate **29% for an annual decline in Search & other conditional on a severe cut**, leaving 71% for resilience. Only three indirect comparisons inform that split. The joint FY28 probability is 3.19%. Across either cut date the severe Search path carries 6.38%, down from 12.5%. Treat seven consecutive declines as a severity assumption. The evidence cannot estimate their frequency.

**Benchmark value rises from $303.83 to $310.57.** Direct DCF rises from $268.97 to $275.02. At the [December 24 close][config] of $289.20 the annual return on mean five-year wealth is 8.03%, below the 12% hurdle. Keep the research hold and trim review. Delaying a cut can worsen the loss even as the chance of an immediate cut falls.

## Baseline and new evidence

The initial screen fixed a two-year doubling and a one-year nominal decline of at least 40% in consolidated cash purchases of PP&E. Use positive cash outflows, exclude new noncash leases and compare within each issuer. Keep fiscal end years, including different year ends. The initial window was FY13–25 with investment years FY15–24. FY25 through FY27 is the relevant ramp. Alphabet spent USD 91.447B in FY25. The [Q3 call][call] guided to 195–205B for FY26 and indicated significant further growth in FY27. Every live FY27 plan exceeds twice FY25.

| Annual cash PP&E screen   | Eligible issuer years | Next-year cuts ≥40% | Interpretation                                                                                                          |
| ------------------------- | --------------------: | ------------------: | ----------------------------------------------------------------------------------------------------------------------- |
| GOOG / MSFT / META / ORCL |         1 / 0 / 5 / 4 |              0 / 10 | Meta FY16–19 is one continuous build. Oracle FY23 to FY24 was the largest percentage decline among qualifiers at 21.0%. |
| INTC / MU / TXN           |             0 / 2 / 4 |               0 / 6 | More cyclical, different ownership economics. Excluded from the cloud denominator.                                      |

The [annual inputs][cycles] use the SEC Companyfacts tag `PaymentsToAcquirePropertyPlantAndEquipment`, 10-K duration 350–380 days, latest available comparative for each end year through FY25. AMZN, T, VZ, DLR and EQIX lack the full common series under this exact tag. Excluding them limits generality, particularly for leasing. Missing years never become zero. All accepted observations have statement locators below.

### Timing changed the estimate

**The initial test missed Google's 2009 reversal.** [FY07][old07] spending reached USD 2.403B, up from 0.838B in FY05. It plateaued at 2.358B in FY08 and then fell to 0.810B, down 65.7% in [FY09][old09]. This observation prompted a second-year test and an extension of Google's own series back to FY05. Both choices follow inspection and can overweight a salient event.

Take the first qualifying year of each uninterrupted doubling run, require two full follow-up years and count concurrent starts once. Use the earliest year-over-year 40% cut among simultaneous starts. This estimates the probability of a reversal in an exposed cohort. A multi-firm cohort can overstate single-name risk. Fiscal years and adjacent windows still share macro shocks. In particular the FY11 and FY13 windows share a boundary year. Oracle FY15 is the first observable start and its run could have begun earlier.

| Start year | Issuer          | First severe cut in next two years |
| ---------- | --------------- | ---------------------------------- |
| 2007       | Google          | 2009                               |
| 2011, 2013 | Google          | None                               |
| 2015       | Oracle          | None                               |
| 2016       | Meta            | None                               |
| 2018       | Alphabet        | None                               |
| 2022       | Meta and Oracle | None                               |

The [estimator][cycles] smooths each cumulative binary event with a uniform Beta(1,1) prior. For k events in n starts, use (k + 1) / (n + 2), then round to whole percentage points. The prior keeps zero observed immediate cuts from eliminating a plausible shock. The intervals are central 90% beta quantiles under independent trials. Dependence, selection and a new technology make true uncertainty wider.

| Event                 | Evidence                     | Mean before rounding | 90% interval | Live |
| --------------------- | ---------------------------- | -------------------: | -----------: | ---: |
| Cut in year one       | 0 of 7                       |                11.1% |    0.6–31.2% |  11% |
| Cut in either year    | 1 of 7                       |                22.2% |    4.6–47.1% |  22% |
| Search down given cut | 0 of 3 half-weight analogues |                28.6% |    2.0–69.8% |  29% |

The 11 points left for FY29 are the difference between cumulative estimates. They imply a 12.4% conditional hazard after no FY28 cut. The equal timing weights come from smoothing one delayed event and zero early events. They have little precision.

- **Sampling.** The initial ten raw cloud windows give 8.3% immediate with smoothing. Restrict to the four clustered modern starts and it becomes 16.7%. Using 1.5× or 2.5× in the extended test gives eight or five starts, immediate 10.0% or 14.3% and cumulative 20.0% or 28.6%. Jeffreys smoothing on seven starts gives 6.25% and 18.75%. A broader 25% remains plausible.
- **Age of the build.** FY25 already qualifies against FY23. FY26 guidance and the FY27 plans imply a third consecutive qualifying year. Only Meta FY18 reaches year three with two follow-ups. Its zero cuts imply 33% at either horizon under the same smoothing. Using that one-year cohort alone would discard most of the evidence. Applying first-start lags to FY27 is a timing assumption. Among the six repeat observations in the extended window with an annual follow-up (Google FY14, Meta FY17–19, Oracle FY16 and FY23), none produced an immediate severe cut. This is an overlapping sensitivity. The seven starts provide a common basis for the two horizons.
- **Boundaries.** An inflationary build, a modern hardware mix and shifts to customer ownership can all break comparability. This is an Alphabet-specific proxy. An industry glut can occur while owned spending stays high for longer, and a change of ownership can produce a cut with healthy demand. Leave the shared portfolio stress unchanged.

### Search dependence

[Alphabet's FY19][search19], [FY22][search22] and [FY25][search25] disaggregated revenue tables show no annual Search & other declines in eight comparisons from FY17 to FY25. Counting those as eight busts would be misleading. Use only the following weak controls, once per fiscal year.

| Stress and anchor                                               | Annual auction evidence                                   | Limitation                                    |
| --------------------------------------------------------------- | --------------------------------------------------------- | --------------------------------------------- |
| Google FY09 cash cut, [cash flows and revenue by source][old09] | Owned-site ads rose from USD 14.414B to 15.722B, up 9.1%. | Actual Google cut, broader legacy ad measure. |
| Micron FY23 PP&E down 36.4%, from USD 12.067B to 7.676B         | Search grew 7.7% from 162.450B to 175.033B.               | Memory supply correction.                     |
| Intel FY25 PP&E down 38.8%, from USD 23.944B to 14.646B         | Search grew 13.4% from 198.084B to 224.532B.              | Firm-specific restructuring can dominate.     |

The two chip observations are every annual decline of at least 30% in the three chip series with a matching Search comparison. This looser threshold is a proxy choice after finding no exact modern match. Each comparison gets half weight because either the exposure or the outcome differs. This judgment yields 1 / (2 + 1.5). Full weight gives 20%, the legacy comparison alone at half weight gives 40%, and excluding all proxies returns 50%. A common macro or substitution shock can push the probability higher still. Neither the 29% estimate nor its interval identifies causality.

Google's own milder 2019 server cut alongside 15% Search growth supports the direction, as do [Q3 paid clicks and CPC][q3] up 8% and 4%. They receive no extra votes. Management acknowledged lower AI Mode monetization on the [call][call]. Preserve the adverse path. A single year of declining sales need not imply seven years at −4%. Applying that severity to every negative outcome is conservative within Bear. Concentrating persistent losses there can also miss disruption outside a bust. Reducing annual Search growth by four points in Boom alone brings value to $289.20 in [the sensitivity model][stress].

## Customer commitments and cash consequences

| Claim and primary locator                                                                                                                                                                                                        | Constraint on the forecast                                                                                                                                                                                                                                                |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Alphabet Q3 10-Q][q3], Notes 1–2. Total backlog USD 567.7B, Cloud 560.8B and related-party Crux AI 16.8B. Just over 55% of total expected within 24 months. Short contracts entered the measure in Q1.                          | Roughly 312B through September 2028 at 55%. Delivery or usage and collections matter. The figure includes hardware, has no FY28 spending schedule and cannot be allocated entirely to Cloud hosting.                                                                      |
| [Anthropic 424B4][ant], pp. 178–181. Google hosting minimum about USD 121.3B through July 2033 with true-ups and exceptions. Fixed long-term purchase obligations across suppliers rise from 28.424B in FY27 to 43.473B in FY28. | The 53% rise supports near-term delivery demand. Google's allocation is undisclosed. The separate 125–150B estimate for 2028–31 TPU deliveries spans hosting, purchase and third parties. Avoid adding it to backlog or treating delivery dates as cash collection dates. |
| [Q3 10-Q][q3], Notes 7 and 10 and pp. 58–59. USD 924.4B purchase commitments, 213.4B within a year, 145.270B of PP&E awaiting service.                                                                                           | The residual 711B spans years, inventory, content and energy. Some supplies use maximum volumes and prices with flexibility. Capacity can come from work already funded.                                                                                                  |
| [Q3 CFO comments and TPU Q&A][call]. Technical infrastructure was about 65% servers and networking, 35% data centers. Customer systems enter inventory.                                                                          | At fixed building dollars a 40% technical cut requires 61.5% lower server dollars. With buildings down 20%, servers must fall 50.8%. This mix is illustrative. Moving hardware to inventory can lower PP&E while consuming operating cash.                                |

**Decision rule.** On the two distressed FY27 plans of USD 234.64–236.92B, a non-deferrable FY28 cash PP&E floor above 140.79–142.15B would preclude a 40% cut on the corresponding path. That would require about one fifth of the entire residual to bind that year in this category alone. No such floor is disclosed. The commitments support retaining a second funded year in part of the downside. They supply neither an independent observation nor a defensible numerical haircut. With that binding floor and all 22% delayed, [reprice][model] using `cycle_paths(early=0)`, giving $309.65. Revisit the timing when the actual FY27 denominator becomes available.

## Valuation bridge and opposing cases

Independent readers supplied 8% / 25% and 11.6% / 52.7% for immediate cut / conditional Search decline before seeing price or the existing estimates. The first emphasized minimum payments and the second a common ad and credit shock. Neither set of judgments enters the counts. The separate five-year operating check has its own 20/50/30 weights. Even its Bear spends USD 225B then about 154B with positive Search growth. That case provides no direct frequency estimate. The coordinator knew the market comparison. No adjustment targets a price.

| Change in order                               | Benchmark today |    One year |  Direct DCF |
| --------------------------------------------- | --------------: | ----------: | ----------: |
| Prior 25% immediate, 50% erosion              |         $303.83 |     $322.61 |     $268.97 |
| Only change Search to 29% erosion             |         $305.22 |     $324.09 |     $270.12 |
| Reduce cumulative risk to 22%, all early      |         $311.50 |     $330.75 |     $275.92 |
| **Delay 11 points into FY29**                 |     **$310.57** | **$329.77** | **$275.02** |
| Keep 25% total, 11% early                     |         $304.05 |     $322.84 |     $268.98 |
| Drop all delayed cases into Base              |         $334.50 |     $355.18 |     $297.16 |
| Raise total to 35%, 11% early and 50% erosion |         $280.35 |     $297.68 |     $247.24 |

Reproduce with `venv/bin/python -m scripts.analysis.goog_sensitivities` under `cycles`. Apply 1.065 / 1.003 to today's benchmark value for the one-year comparison. Direct DCF discounts financed operations at 9.25% with 150 additional basis points in distress. Boom stays 20%, Base grows to 58% at its prior conditional mix. Each 11% cut date carries 7.81% Resilient and 3.19% Erosion. Assume the same conditional risk at either date. Both pay leases and USD 25B of calls. The delayed paths keep the Build budget through FY28 despite weak orders.

| [Cash-flow path][model] | FY27 / FY28 / FY29 PP&E, USD B | FY28 FCF, USD B | FY31 exit | Direct DCF |
| ----------------------- | ------------------------------ | --------------: | --------: | ---------: |
| Resilient               | 236.92 / 117.49 / 98.83        |          125.54 |   $144.38 |     $89.44 |
| Erosion                 | 234.64 / 113.75 / 93.70        |          115.64 |   $108.64 |     $67.56 |
| Delayed Resilient       | 236.92 / 180.78 / 98.83        |           62.24 |   $133.03 |     $81.28 |
| Delayed Erosion         | 234.64 / 177.05 / 93.70        |           52.35 |    $97.29 |     $59.40 |

**Upside.** Stable auctions and contractual billing can survive lower orders. At current timing, a 20% conditional loss probability gives $311.10 versus $309.35 at 50%. The earlier [Class C comparison][target] of $389.20 still exceeds $329.77 by $59.43. Sustaining Q3 Search economics through FY33 together with annual non-Bear hosted yield declines of just 2.5% produces $397.80 in one year. Backlog alone cannot establish those unit economics.

**Downside.** Weak usage, hardware returns and third-party rent can depress collections while cash investment continues. At 30% Cloud margin ceiling the benchmark falls to $267.16. Delayed Erosion alone costs 12.01% of NAV at the frozen 18.10% weight. Funding a third year takes the exit to $87.52 and the loss to 12.62%. Both exceed the 10% budget. These are price-only stresses. The [portfolio alert][alerts] uses the pooled Bear and the modeled dividend, giving 9.95% at current weight and 13.74% at the permitted maximum. The pooled price alone implies 10.07% at current weight. Retain the separate tail tests for sizing.

## Footnotes, peers and market reactions

The [same-day audit][audit] remains applicable. Rechecked [Notes 1–7, 10, 13 and 15][q3] and the [official call][call].

1. Revenue follows consumption, subscription time or control transfer for hardware. Backlog timing differs from collections.
2. Replace awards in cash and remove volatile securities marks from recurring earnings. Avoid counting dilution twice.
3. Uncommenced leases, funding obligations and contingent guarantees can outlast a slowdown. No disclosed covenant sets a FY28 PP&E floor.
4. Shared research sits partly outside segment profit. Related-party commitments and an undisclosed customer mix weaken inference from segment margins.

| [September trailing comparison and sources][peers] | Sales YoY, quarter | Gross / operating / FCF margins | Return proxy | Net debt / EBIT | EV / FCF |
| -------------------------------------------------- | -----------------: | ------------------------------: | -----------: | --------------: | -------: |
| Alphabet                                           |              24.7% |              60.9 / 33.3 / 4.2% |        19.7% |          −0.31× |   178.5× |
| Microsoft                                          |              18.8% |             67.7 / 47.1 / 17.3% |        29.2% |          −0.18× |    57.3× |
| Meta                                               |              26.1% |             81.0 / 32.9 / 11.9% |        22.9% |           0.02× |    65.8× |

Preserve the linked convention of excluding Alphabet marketable equities while using peers' reported liquid securities. The latter include some equities. The return proxy divides tax-adjusted EBIT by ending invested capital. Microsoft offers stronger current cash conversion. Its advantage depends on future reinvestment.

The [weekly shock review][shocks] also holds. October 26, 2026 (−12.31%) and February 3, 2025 (−8.98%) flag spending and margin risk. April 27, 2026 (+11.95%) supports demand. July 27 (+11.77%) followed earnings weakness without a confirmed new catalyst. September 1, 2025 (+10.13%) reflected distribution remedies. November 16, 2026 (−9.75%) coincided with a broad selloff. Price changes provide no additional frequency observations.

## Open questions and actions

- Review on February 15, 2027. Recompute the denominator from guidance. Separate servers, inventory, construction, lease starts, cancellations and new customer-owned systems. Reopen delayed impairment if inventory and receivables rise as utilization falls.
- Two consecutive quarters of falling Search sales with positive rival pricing and ex-TAC ad growth would justify greater substitution risk even if investment stays high. Check commercial paid clicks, CPC and serving costs together.
- Preserve the original FY28 cut and joint-growth forecasts for prospective scoring. Record the two-year event and first-cut joint loss separately in the same evidence group. A year without a cut cannot resolve conditional dependence. No retrospective scores.
- Review the [ticker model][config] alongside the [industry policy][policy]. Their Bear weights differ by three points. Keep common stress tests, holdings and the 25% position ceiling intact. A more informative test would link customer delivery schedules to collected cash and cohort returns after replacement.

## Annual filing locators

The [input arrays][cycles] follow the investing section of each consolidated cash-flow statement. Each link covers the years in its column. Use comparative values where indicated below. Meta FY16–18 reports a net line. Intel FY20–21 excludes separately presented held-for-sale NAND. No artificial calendar alignment or uniform asset mix adjustment.

| Issuer | FY13–15                                  | FY16–18         | FY19–21                                  | FY22–24         | FY25         |
| ------ | ---------------------------------------- | --------------- | ---------------------------------------- | --------------- | ------------ |
| GOOG   | [13][goog13], [14][goog14], [15][goog15] | [16–18][goog16] | [19–21][goog19]                          | [22–24][goog22] | [25][goog25] |
| MSFT   | [13–15][msft13]                          | [16–18][msft16] | [19–21][msft19]                          | [22–24][msft22] | [25][msft25] |
| META   | [13–15][meta13]                          | [16–18][meta16] | [19][meta19], [20][meta20], [21][meta21] | [22–24][meta22] | [25][meta25] |
| ORCL   | [13–15][orcl13]                          | [16–18][orcl16] | [19–21][orcl19]                          | [22–24][orcl22] | [25][orcl25] |
| INTC   | [13–15][intc13]                          | [16–18][intc16] | [19–21][intc19]                          | [22–24][intc22] | [25][intc25] |
| MU     | [13–15][mu13]                            | [16–18][mu16]   | [19–21][mu19]                            | [22–24][mu22]   | [25][mu25]   |
| TXN    | [13–15][txn13]                           | [16–18][txn16]  | [19–21][txn19]                           | [22–24][txn22]  | [25][txn25]  |

Google extension from [FY07][old07], [FY09][old09] and [FY12][old12] covers 2005–07, 2008–09 and 2010–12 respectively. Divide thousands by 1,000 through FY09 to express millions. For Search use FY17–19, FY20–22 and FY23–25 from the three revenue tables linked above. The [replay][stress] retains the previous single-date case under `cycles.previous`.

[cycles]: ../../../scripts/analysis/goog_cycles.py
[model]: ../../../scripts/analysis/goog_cash_flows.py
[stress]: ../../../scripts/analysis/goog_sensitivities.py
[policy]: ../../../data/analysis/risk_policy.json
[config]: ../../../data/analysis/GOOG.json
[alerts]: ../../../data/analysis/alerts.json
[prior]: goog-search-and-capital.md
[audit]: goog-search-and-capital.md#footnote-audit-and-outside-checks
[peers]: goog-search-and-capital.md#competitors-and-a-cash-valuation-check
[shocks]: goog-search-and-capital.md#price-shocks
[target]: ../../thesis/GOOG.md#2026-12-26--what-would-justify-a-390-class-c-target
[old07]: https://www.sec.gov/Archives/edgar/data/1288776/000119312508032690/d10k.htm
[old09]: https://www.sec.gov/Archives/edgar/data/1288776/000119312510030774/d10k.htm
[old12]: https://www.sec.gov/Archives/edgar/data/1288776/000119312513028362/d452134d10k.htm
[search19]: https://www.sec.gov/Archives/edgar/data/1652044/000165204420000008/goog10-k2019.htm
[search22]: https://www.sec.gov/Archives/edgar/data/1652044/000165204423000016/goog-20221231.htm
[search25]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm
[q3]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm
[ant]: https://www.sec.gov/Archives/edgar/data/2130357/000162828026074944/anthropicpbc-424b4.htm
[call]: https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx
[goog13]: https://www.sec.gov/Archives/edgar/data/1652044/000165204416000012/goog10-k2015.htm
[goog15]: https://www.sec.gov/Archives/edgar/data/1652044/000165204418000007/goog10-kq42017.htm
[goog14]: https://www.sec.gov/Archives/edgar/data/1652044/000165204417000008/goog10-kq42016.htm
[goog16]: https://www.sec.gov/Archives/edgar/data/1652044/000165204419000004/goog10-kq42018.htm
[goog19]: https://www.sec.gov/Archives/edgar/data/1652044/000165204422000019/goog-20211231.htm
[goog22]: https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/goog-20241231.htm
[goog25]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm
[msft13]: https://www.sec.gov/Archives/edgar/data/789019/000119312515272806/d918813d10k.htm
[msft16]: https://www.sec.gov/Archives/edgar/data/789019/000156459018019062/msft-10k_20180630.htm
[msft19]: https://www.sec.gov/Archives/edgar/data/789019/000156459021039151/msft-10k_20210630.htm
[msft22]: https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/msft-20240630.htm
[msft25]: https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm
[meta13]: https://www.sec.gov/Archives/edgar/data/1326801/000132680116000043/fb-12312015x10k.htm
[meta16]: https://www.sec.gov/Archives/edgar/data/1326801/000132680119000009/fb-12312018x10k.htm
[meta19]: https://www.sec.gov/Archives/edgar/data/1326801/000132680122000018/fb-20211231.htm
[meta21]: https://www.sec.gov/Archives/edgar/data/1326801/000132680124000012/meta-20231231.htm
[meta20]: https://www.sec.gov/Archives/edgar/data/1326801/000132680123000013/meta-20221231.htm
[meta22]: https://www.sec.gov/Archives/edgar/data/1326801/000132680125000017/meta-20241231.htm
[meta25]: https://www.sec.gov/Archives/edgar/data/1326801/000162828026003942/meta-20251231.htm
[orcl13]: https://www.sec.gov/Archives/edgar/data/1341439/000119312515235239/d920711d10k.htm
[orcl16]: https://www.sec.gov/Archives/edgar/data/1341439/000119312518201034/d568983d10k.htm
[orcl19]: https://www.sec.gov/Archives/edgar/data/1341439/000156459021033616/orcl-10k_20210531.htm
[orcl22]: https://www.sec.gov/Archives/edgar/data/1341439/000095017024075605/orcl-20240531.htm
[orcl25]: https://www.sec.gov/Archives/edgar/data/1341439/000095017025087926/orcl-20250531.htm
[intc13]: https://www.sec.gov/Archives/edgar/data/50863/000005086316000105/a10kdocument12262015q4.htm
[intc16]: https://www.sec.gov/Archives/edgar/data/50863/000005086319000007/a12292018q4-10kdocument.htm
[intc19]: https://www.sec.gov/Archives/edgar/data/50863/000005086322000007/intc-20211225.htm
[intc22]: https://www.sec.gov/Archives/edgar/data/50863/000005086325000009/intc-20241228.htm
[intc25]: https://www.sec.gov/Archives/edgar/data/50863/000005086326000011/intc-20251227.htm
[mu13]: https://www.sec.gov/Archives/edgar/data/723125/000072312515000112/a2015q4.htm
[mu16]: https://www.sec.gov/Archives/edgar/data/723125/000072312518000092/a2018q4.htm
[mu19]: https://www.sec.gov/Archives/edgar/data/723125/000072312521000065/mu-20210902.htm
[mu22]: https://www.sec.gov/Archives/edgar/data/723125/000072312524000027/mu-20240829.htm
[mu25]: https://www.sec.gov/Archives/edgar/data/723125/000072312525000028/mu-20250828.htm
[txn13]: https://www.sec.gov/Archives/edgar/data/97476/000156459016013126/txn-10k_20151231.htm
[txn16]: https://www.sec.gov/Archives/edgar/data/97476/000156459019003839/txn-10k_20181231.htm
[txn19]: https://www.sec.gov/Archives/edgar/data/97476/000009747622000009/txn-20211231.htm
[txn22]: https://www.sec.gov/Archives/edgar/data/97476/000009747625000007/txn-20241231.htm
[txn25]: https://www.sec.gov/Archives/edgar/data/97476/000009747626000059/txn-20251231.htm
