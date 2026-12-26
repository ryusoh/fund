# Alphabet | Can Search survive a Cloud investment bust?

GOOG · 26 December 2026 · USD per Class C share unless stated

> The [subsequent cycle calibration](goog-cycle-calibration.md) supersedes the weights and prices below. Replay this stage with `cycles.previous` in the sensitivity output.

## Executive summary

**Separate the two events.** The [portfolio policy][policy] assigns 25% to an AI capital spending bust. The [prior forecast][prior] also assigned 25% to seven consecutive years of falling Search revenue. It allowed no spending bust with a functioning ad auction. The evidence supports retaining the joint loss as a stress and reducing its weight to **12.5%**. The other 12.5% keeps Cloud distress with modest Search growth. These two weights are judgments. The live tree still concentrates severe Search loss in the bust. A separate test below allows weakness in a boom.

The change moves benchmark value from **$300.52 to $303.83**, the comparable one-year price from **$319.10 to $322.61** and the direct cash-flow valuation from **$266.24 to $268.97**. It closes only 5% of the gap to the [December Class C target of $389.20][comparison]. Whether Google keeps the revenue per hour assumed on its next fleet matters much more. A 7.55% shortfall consumes the entire premium over the $289.20 December 24 close.

**Maintain the research hold and existing trim review.** The model earns 7.56% annualized on mean terminal wealth, below the 12% hurdle. The upside requires continuing ad performance and productive capacity. The most important downside is committing the capital before knowing the selling price.

## Baseline and new evidence

The same-day independent operating build was frozen before the first comparison. Fresh price-blind analysts challenged opposite mechanisms. The final weighting is a price-aware judgment. The [original comparison][comparison] and the [earlier operating study][study] preserve the alternative spending, duration and rate assumptions. Reproduce the update with `venv/bin/python -m scripts.analysis.goog_cash_flows` and `venv/bin/python -m scripts.analysis.goog_sensitivities`.

### Search monetization

| Observation and primary locator                                                                                                                                                                                                                      | Implication                                                                                                                                                                                         |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [FY19 10-K][fy19], Item 7 investing activities and [FY20 10-K][fy20], revenue disaggregation and cash flows. From 2018 through 2020 cash PP&E purchases were USD 25.139B, 23.548B and 22.281B. Search & other was USD 85.296B, 98.115B and 104.062B. | In 2019 server and office purchases fell, data center construction rose and Search grew 15.0%. In 2020 Search grew 6.1% but servers rose. Treat this as one weak analogy to a selective server cut. |
| [Q3 10-Q][q3], MD&A pp. 46 and 50–52. Paid clicks rose 8% and CPC 4%. Multiplying gives 12.32% against 11.99% reported growth from USD 56.567B to 63.350B. Search TAC rate was broadly stable.                                                       | Aggregate monetization held. The 33 bp gap is small given rounding and coverage. Paid clicks include other Google surfaces. Neither metric reveals revenue per AI query.                            |
| [Q3 call][call], Schindler prepared remarks and Anmuth Q&A. Most AI Mode queries were incremental. Monetization lagged other Search traffic. FX explained more of the deceleration.                                                                  | A new query can earn less and still add profit. Replacing a high-intent click with an expensive answer could reverse that result.                                                                   |
| [Microsoft September 10-Q][msq], Item 2, Search and advertising ex TAC grew 12% across LinkedIn, Edge and Bing. [Meta September 10-Q][metaq], Item 2, impressions grew 10% and average price per ad 14%.                                             | Independent controls support advertiser demand. Differences in mix and TAC prevent a conclusion about share, incremental AI profit or relative pricing.                                             |

A financing shock can curtail GPU orders while merchants still bid for buyers. A recession can hit both budgets. A competing assistant can capture commercial intent even as data center orders rise. No observed matched AI bust cohort estimates those conditional frequencies. The two historical capex cuts overlap and the [calibration report][calibration] has zero eligible GOOG manual outcomes. The independent forecast put 30% on a broader downside. That is a second judgment about business risk. Both bust paths require FY28 cash capex to fall by about half after the initial build. The historical 6.3% cut provides little support for a pullback of that magnitude. Purchase commitments may delay spending cuts even when paid utilization falls. Keep 25% as a shared stress prior and treat the timing of the cut as a separate risk.

### Cloud pricing power

[Note 15][q3] shows Cloud revenue rising from USD 15.157B to 30.709B and operating income from 3.594B to 11.121B. The 36.2% margin and **48.4% incremental margin** are real. Cloud supplied 80.5% of the group EBIT increase from 31.228B to 40.576B. Alphabet also recorded 7.655B of unallocated costs, including shared AI R&D. [Management][call] said rented capacity began late in Q3, warned of Q4 pressure and declined to disclose TPU margins. The [Base allocation][sotp] already assumes a 39.5% Cloud operating margin in FY27. A ceiling of 36.2% across forecasts cuts benchmark value to **$288.84**. Segment profit provides evidence of scale but cannot identify realized prices on comparable machines.

**Check the customer.** [Anthropic's prospectus][ant], pp. 165–167 and 179–180, shows compute and infrastructure expense increasing from USD 5.558B on 11.555B of Q2 sales to 9.863B on 16.956B in Q3, or 48.1% to 58.2%. Short-term commitments accounted for 5.0B. New model prices and discounts reduced sequential sales by about 0.6B relative to usage growth. With 25% lower customer revenue at fixed compute expense the ratio reaches 77.6%. Training is included. Customer discounts cannot be translated directly into Google's hourly yield.

The roughly USD 121.3B hosting minimum through July 2033 includes true-ups and exceptions. A separate estimate of USD 125B–150B for further capacity spans multiple possible routes with delivery expected in 2028–31. It has no fixed dollar commitment. Do not add either figure to backlog. Price competition could surface first in short-term slots or renewals. Lower unit costs might also expand usage enough to offset falling prices.

**Physical test.** In the [Build path][cash], FY28 paid hours equal 81.37% of available hours, with an 85% ceiling. Even filling every remaining billable hour offsets only a 4.28% yield decline in that year's hosted revenue at fixed capacity. The contribution offset is smaller because more hours incur variable expense. The modeled USD 3.8784 per chip-hour is a forecast. For a full year of use, an owned FY27 GW costs USD 17.71B for machines and 14B for facilities. Under model assumptions it provides 8.073B chip-hours. Subtract 18% of USD 4.04 per billed hour, 3.6B fixed cost and straight-line depreciation of 17.71B over six years and 14B over twenty. At FY28 Build usage the result after 17% tax is 35.2% of gross installed cost. Covering 9.25% requires 42.4% paid usage. This optimistic unit test excludes the commissioning delay, shared expenses, financing, working capital and leases. Its high return depends on the assumed selling price. Neither the contracts nor segment disclosures establish a realized price series.

### Capital productivity

[Q3 statements of operations and cash flows][q3] give the following independent nine-month check. All amounts are USD billions. Apply the model's 17% normalized tax to both periods. Keep stock compensation in EBIT.

| Calculation                                                          |  Result |
| -------------------------------------------------------------------- | ------: |
| Change in operating profit after tax, (121.042 − 93.105) × 83%       |  23.188 |
| 2026 cash PP&E less depreciation, 131.953 − 21.955                   | 109.998 |
| Incremental profit divided by that net investment                    |   21.1% |
| Include 34.103 of acquisitions net of cash and purchased intangibles |   16.1% |
| Instead use the prior period's 63.596 − 15.096 + 1.425               |   46.4% |

All exceed the 9.25% operating hurdle. None measures the return of a particular Cloud cohort. These ratios omit working capital and leases, include Search earnings, mix deal timing and treat a single interval as representative. Note 7 reports USD 145.270B of 372.827B net PP&E yet to enter service. A short lag overstates current costs relative to output. An overly long lag omits too much capital. The forecast's FY26–32 investment against FY27–33 core earnings produces 18.5%–29.7% across Normal paths and negative returns in both busts.

Cash provides a stricter check. [FY25][fy25] plus nine months 2026 less nine months 2025 gives operating cash of USD 179.551B versus purchases of 159.804B. Subtract the 30.409B cash-flow stock compensation addback and **19.747B of FCF becomes negative 10.662B**. This is a replacement-cost diagnostic. Never deduct awards again from operating profit. The [CFO][call] expects significantly more investment in FY27 after FY26 guidance of 195B–205B. Only 20% of path weight exceeds 240B in FY27 despite the [registered forecast][config] of 65%. All eight paths show positive FY28 FCF against 30% registered odds. Preserve those forecasts for scoring. This disagreement is a reason to doubt the timing of cash recovery.

## Two risks and the valuation bridge

Hold the 20% boom weight fixed. Fund changes in bust odds proportionately from the four Normal paths. Keep the [shared prior][policy] in production. A 50% conditional split minimizes maximum absolute error in expected value over the two specified bust endpoints when their mixing fraction is unknown. It is a transparent midpoint with no claim to statistical calibration or unconditional independence.

| Bust probability | Search erodes in no busts |    In half | In every bust |
| ---------------- | ------------------------: | ---------: | ------------: |
| 15%              |                    327.29 |     325.30 |        323.32 |
| **25%**          |                    307.14 | **303.83** |        300.52 |
| 35%              |                    287.00 |     282.36 |        277.73 |

Values are per share today at the 6.5% benchmark. Read the columns as the fraction **within** busts. The [grid][stress] fixes boom. The earlier $396.98 comparison redistributed the whole bust proportionately between boom and Normal. At the midpoint the quote implies 31.82% bust odds. Even zero bust probability yields only $379.61 in one year with freed weight going to Normal. Moving the macro prior ten points changes today's value by $21.47, versus $6.62 across the entire conditional range at 25%.

| FY31 outcome           | Weight | Search sales, USD B | Diluted EPS | Exit price |
| ---------------------- | -----: | ------------------: | ----------: | ---------: |
| Boom                   |    20% |              446.36 |       29.91 |     747.55 |
| Normal                 |    55% |              390.36 |       22.26 |     416.28 |
| Bust, resilient Search |  12.5% |              291.02 |        9.65 |     144.38 |
| Bust, erosion          |  12.5% |              210.79 |        7.10 |     108.64 |

**Resilient Search.** Start at half the observed Q3 paid-click growth, 4%, then fade to 2% annually through FY33 with flat CPC. At 4% click growth a 3.85% CPC drop erases nominal growth. The original joint stress keeps clicks down 2% and CPC down about 2.04% for a 4% annual revenue loss. Both carry weak Cloud orders, a year of committed spending, USD 25B of calls, the 10.75% distress hurdle and no growth premium after FY33. The increase in paid traffic at old CPC bears ten points of added expense and fifteen of extra capital budget. The model also funds working capital and depreciation. FY27 Search sales rise by 20.68B versus Erosion, operating profit by 9.65B and capex by 2.28B. FCF improves by 4.70B. Both pause dividends initially. The portfolio convention reinvests a uniform 0.30% yield for comparison, even during the pause.

**Reconcile the exits.** The conditional bust exit is $126.51. Pooling income and shares gives $8.375 EPS and 15.106×. The lower multiple follows from funding. Weight all outcomes for $410.09 before dividends. Multiply by (1.003 / 1.065) to the fifth power for present value, fourth power for the one-year comparison. At 12% the entry value is $236.21. The [direct DCF bridge][sotp] starts at $268.97, subtracts $2.86 for cash-flow timing and adds $1.36 for the distress spread and $36.36 for the lower benchmark rate. The independent forecast gave $215.16. Funding separate deliveries with the updated paths gives $224.63, versus $224.65 in the prior review. It assumed less scale, shorter excess returns and no equity portfolio credit. Its original FY31 downside exit of $127.41 is a useful check on severity. It cannot calibrate probability.

### Upside case

Sustaining Q3 click and CPC growth through FY33 outside the bust lifts value to $343.60. Pair it with hosted price declines of 2.5% per year outside the bust instead of about 5% and the result is **$365.54 today or $388.13 in one year**. This comes close to the Street without removing the loss case. It requires repeated evidence on paid engagement, unit prices, service margins and funding. Restoring even the fully funded old Normal Search curve in every bust alone gives only $314.20 today.

### Downside case

A 10% cut across hosted prices gives $283.44. A four-year server life gives $287.04. Pairing lower hardware margins with higher internal equipment costs gives $275.43. These are separate [sensitivities][stress]. An assistant can displace the auction during a boom too. Reducing annual Search growth by four points via CPC in boom alone gives $282.46. A separate price-blind downside test of lower utilization, falling ad yield and compressed margins gave $92.68 of current equity value. It assumed queries rising 7% annually, paid clicks per query falling 8% and CPC down 1%. A fully owned GW at 70% utilization and USD 1 per productive kWh yields only USD 0.494B EBIT after USD 0.10 per kWh variable expense and 5.025B fixed expense including depreciation. Discount assumed FY27–31 free cash flows of −72.6, 1.3, 57.1, 92.3 and 106.0 billion at 9%. Capitalize FY31 after-tax operating income of 114.018B growing at 2.5% with 12% incremental returns. Add 116.83B of assumed net asset value and divide by 12.4605B diluted shares. The terminal business provides 89% of operating value. This stress uses different rates and asset recoveries and receives no separate probability.

The three-state engine preserves mean wealth. Its geometric CAGR is 4.05% versus 3.93% across the eight paths. At 34.22% volatility and a 4% cash rate, 0.35× Kelly falls from 2.33% grouped to **2.08% ungrouped** and to 0.80% ungrouped at 4.46% cash. Use the actual joint stress for loss review. At the rounded 18.1% weight its price-only loss costs 11.30% of NAV against a 10% budget. Delaying spending cuts three years gives $87.52 and 12.62% loss, above 12% tolerance. At the 25% position limit even the one-year delay costs 15.61%. No sizing authorization.

## Footnote audit and outside checks

1. **Recognition.** [Notes 1–2][q3] distinguish TPU transfers from support over time and service usage. Short contracts entered backlog in Q1. Just over 55% expected within 24 months applies to USD 567.7B total backlog, of which Cloud is 560.8B.
2. **Earnings quality.** [Notes 3 and 11–13][q3] show 127.282B of equity gains through September, exceeding operating income. Exclude marks from normalized earnings. Q3 diluted shares rose from 12.203B to 12.368B without preferred conversion. No repurchases offset issuance. Retain the converted model denominator.
3. **Obligations.** [Notes 3–4 and 10, MD&A pp. 58–59][q3] show 924.4B in purchase commitments with 213.4B due within a year, plus 130.5B of uncommenced leases. Of 75.7B in backstops, 48.0B is executed. The credit derivative liability is 0.606B. Guarantees of 22.8B include 6.6B of conditional TPU repurchases with immaterial fair value. Gross exposures can overlap the operating plan. Charge only assumed calls. The [base indenture][debt] covers successor obligations and default conditions. The model's leverage limit is internal.
4. **Segments and concentration.** [Notes 2, 3 and 15][q3] include related-party Crux AI backlog of 16.8B alongside 10B of future support. Cloud combines Workspace, consumption, security and equipment. The filing provides no segment asset base or complete customer-level funding map.

### Competitors and a cash valuation check

| Company          | Sept quarter sales YoY | TTM gross / EBIT / FCF margins | Return proxy | Net debt / EBIT | EV / EBIT | EV / FCF |
| ---------------- | ---------------------: | -----------------------------: | -----------: | --------------: | --------: | -------: |
| [Alphabet][q3]   |                  24.7% |             60.9 / 33.3 / 4.2% |        19.7% |          −0.31× |     22.5× |   178.5× |
| [Microsoft][msq] |                  18.8% |            67.7 / 47.1 / 17.3% |        29.2% |          −0.18× |     21.1× |    57.3× |
| [Meta][metaq]    |                  26.1% |            81.0 / 32.9 / 11.9% |        22.9% |           0.02× |     23.7× |    65.8× |

Use each September filing and the [Alphabet][fy25], [Microsoft][msk] and [Meta][metak] annual statements. Add latest year-to-date results and remove the comparable period. Use 79% of TTM EBIT over September closing equity plus net debt as a common return proxy. This point-in-time comparison differs from the incremental investment test. Subtract cash and current securities from borrowings excluding leases. For Alphabet exclude 90.384B of marketable equities from cash, including 75.2B of restricted SpaceX shares. For EV add 18.023B preferred at book to [common capitalization][config] of 3,555.425B and net debt. For peers multiply October cover shares by December 24 closes of [466.63][msp] and [736.89][metap], then add net debt. The resulting EVs are 3,524.85B, 3,436.26B and 1,884.89B. This conservative funding comparison leaves equity stakes in EV. FCF subtracts cash PP&E. Lease financing and preferred terms limit comparability. Microsoft offers better current cash conversion at a slightly lower operating multiple. A relative return call still requires comparable future spending plans.

### Price shocks

The [weekly history][history] and [shock screen][shocks] identify the six largest absolute moves. Dates label weeks. Associations remain tentative.

| Week       |    Move | Assessment                                                                           |
| ---------- | ------: | ------------------------------------------------------------------------------------ |
| 2026-10-26 | −12.31% | [Q3 call][call]. Earnings quality warning. Test monetization and commitments.        |
| 2026-04-27 | +11.95% | [Q1 release][apr]. Demand support. Adjust for backlog definition.                    |
| 2026-07-27 | +11.77% | Rebound after [Q2 results][jul] the previous week. No separate confirmed catalyst.   |
| 2025-09-01 | +10.13% | [Search remedies][sep]. Reassess distribution economics on actual implementation.    |
| 2026-11-16 |  −9.75% | [VT][vt] fell 8.51%. Treat as market noise pending operating evidence.               |
| 2025-02-03 |  −8.98% | [FY24 results][feb]. Capital spending warning. Watch net returns after installation. |

## Open questions and actions

- **February 15, 2027.** Reconcile the full-year filing and next budget. Compare commitments to collection timing and FY27–28 cash. Rebuild the fleet if the announced spending path outruns the funded Base plan. Keep original predictions intact.
- **Through Q2 2027.** Two declining Search quarters alongside positive Microsoft ex-TAC growth and Meta price growth weaken the resilience case. Two quarters with clicks up at least 8%, CPC up 4%, stable Search TAC and Services margin at least 40% justify testing more carry.
- **Through FY28.** Track the combination of falling capex and positive Search separately from absolute Search loss. Ask for same-generation realized yield, renewals net of credits, utilization, collections, idle assets commissioned and replacement costs. No reliable public price per paid chip-hour, separate AI Mode profit or matched bust frequency was established. Keep those assumptions explicit. Common macro exposure, correlated guarantees and a Search loss outside the bust remain material uncertainties.

[policy]: ../../../data/analysis/risk_policy.json
[prior]: https://github.com/ryusoh/fund/blob/3ac59ffbc2213a4c60302ec69333e1f5a48fc105/scripts/analysis/goog_cash_flows.py
[comparison]: ../../thesis/GOOG.md#2026-12-26--what-would-justify-a-390-class-c-target
[study]: goog-upside-underwriting.md
[config]: ../../../data/analysis/GOOG.json
[cash]: ../../../scripts/analysis/goog_cash_flows.py
[sotp]: ../../../scripts/analysis/goog_sotp.py
[stress]: ../../../scripts/analysis/goog_sensitivities.py
[calibration]: ../../../scripts/analysis/calibration_report.py
[history]: ../../../data/analysis/GOOG.history.json
[vt]: ../../../data/analysis/VT.history.json
[shocks]: ../../../scripts/analysis/price_shocks.py
[fy19]: https://www.sec.gov/Archives/edgar/data/1652044/000165204420000008/goog10-k2019.htm
[fy20]: https://www.sec.gov/Archives/edgar/data/1652044/000165204421000010/goog-20201231.htm
[fy25]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm
[q3]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm
[call]: https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx
[ant]: https://www.sec.gov/Archives/edgar/data/2130357/000162828026074944/anthropicpbc-424b4.htm
[debt]: https://www.sec.gov/Archives/edgar/data/1652044/000119312516462349/d65519dex43.htm
[msq]: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
[msk]: https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm
[metaq]: https://www.sec.gov/Archives/edgar/data/1326801/000162828026066773/meta-20260930.htm
[metak]: https://www.sec.gov/Archives/edgar/data/1326801/000162828026003942/meta-20251231.htm
[msp]: https://query1.finance.yahoo.com/v8/finance/chart/MSFT?period1=1798070400&period2=1798156800&interval=1d
[metap]: https://query1.finance.yahoo.com/v8/finance/chart/META?period1=1798070400&period2=1798156800&interval=1d
[apr]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000043/goog-20260429.htm
[jul]: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000066/goog-20260722.htm
[sep]: https://www.sec.gov/Archives/edgar/data/1652044/000165204425000067/goog-20250902.htm
[feb]: https://www.sec.gov/Archives/edgar/data/1652044/000165204425000010/goog-20250204.htm
