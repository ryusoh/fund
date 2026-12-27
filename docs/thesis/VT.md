# VT – Investment Thesis

- **Ticker / Name**: VT – Vanguard Total World Stock ETF
- **Date**: 2026-12-24
- **Time Horizon**: 10+ years
- **Benchmark (annual)**: S&P 500 total return (USD)
- **Target CAGR (Hurdle)**: 8% nominal

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo disabled
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/VT.json` (`position` block, synced from holdings by `sync_configs`). Do not hand-copy numbers here.
    - Constraints: min 0.00, max 0.30
    - Max Kelly weight (model): 0.30 (policy cap for the core global-equity allocation)

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - Global equity index ETF tracking the FTSE Global All Cap Index (large, mid, small caps, developed + emerging).
    - One-ticket world allocation across thousands of listed stocks.
- Geography / customer concentration:
    - ~63% U.S. equities, ~37% ex-U.S. (Japan, UK, China, Canada, Europe, EM).
    - Investor base is diversified, mostly long-term index investors; no single “customer” dependence.
- Business model in one sentence:
    - Charges a 0.06% expense ratio to passively track the global equity market and deliver total world equity beta.

### 1.2 Why this is in my universe

- Thesis type:
    - Core global equity index / long-term compounder via global GDP + earnings growth.
- My edge / variant perception vs market:
    - Willing to run a **large, persistent allocation** to global equities (not just U.S.) through full cycles.
    - Belief that the U.S. outperformance + strong USD cycle is unusually extended and that global diversification (especially into cheaper non-U.S. markets) has a good chance of improving **risk-adjusted** returns over 10–20 years.
    - Edge comes from **discipline + horizon** rather than security selection: stick with VT even when global ex-U.S. lags badly vs S&P 500.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/VT.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

Fund-specific valuation notes (durable):

- Forward EPS / EV / EBITDA are not meaningful at fund level (index-level forward EPS not consistently published; no operating EV).
- Volatility assumption: use the pipeline historical estimate.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - Cost advantage: 0.06% expense ratio is structurally lower than most global equity products.
    - Breadth: owns almost the entire investable global market; automatically owns future winners as they rise in market cap.
    - Vanguard brand and structure: investor-owned, scale advantages, strong trust and stickiness.
    - Tax and operational efficiency: low turnover, ETF share-class structure, tight tracking.
- Moat durability:
    - Cost leadership is likely to persist; competitors have limited room to sustainably undercut fees.
    - Global index tracking is commoditized, but Vanguard’s scale + structure give durable economics.
    - The “business” of VT is owning global capitalism; as long as public markets exist, this remains relevant.

### 2.2 Unit economics & returns

- Unit / contract economics (conceptual):
    - For Vanguard: revenue = 0.06% of AUM, marginal costs low.
    - For us as holder: net return ≈ global equity index return – 0.06% fee – minimal tracking error.
- Returns on capital:
    - Underlying holdings: high aggregate ROE (~high teens).
    - VT itself is just a pass-through; economic quality is that of the underlying global corporate sector.
- Cyclicality:
    - Fully exposed to global equity cycles; drawdowns can be large in recessions.
    - Diversification across sectors and regions mitigates idiosyncratic/country-specific cyclicality.

### 2.3 Management & capital allocation

- Management quality:
    - Vanguard index team with long track record, low tracking error, no star-manager risk.
- Capital allocation:
    - Rules-based: replicates FTSE Global All Cap; no discretionary capital allocation.
    - Turnover kept low; trading focused on efficient index tracking.
- Alignment:
    - Investor-owned Vanguard structure → strong fee pressure downward; no incentive to take active risk.
    - Governance and index methodology transparent.

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 10 years)

- Volume drivers:
    - Global nominal GDP (real growth + inflation).
    - Corporate earnings growth in DM + EM.
    - Market cap growth of listed equities vs private/other assets.
- Price / mix:
    - Sector mix shift toward higher-margin, higher-ROE businesses (tech, services).
    - Regional mix shift as EM grows and successful new companies scale.
    - FX effects on non-USD assets for a USD-based investor.
- Margin drivers:
    - Aggregate corporate profit share of GDP (margins); potential mean reversion from elevated U.S. margins.
    - Impact of rates, taxes, regulation on net margins.
- Balance sheet:
    - Aggregate corporate leverage and refinancing costs globally.
    - VT has no fund-level leverage; balance sheet risk is at underlying company level.
- Optionality:
    - EM convergence (India, ASEAN, etc.).
    - Global AI/productivity tailwinds.
    - USD weakening over long run, boosting non-U.S. returns in USD terms.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Long-run global stagnation (low real growth, demographics, deglobalization).
    - Persistent inflation / high real rates compressing valuations.
    - Deglobalization, capital controls, sanctions impacting cross-border investments.
    - Climate transition shocks or extreme physical risks.
- Financial risks:
    - High starting valuations leave room for significant multiple compression.
    - Equity risk premium could shrink if bond yields stay attractive.
    - Currency risk (strong USD periods) hurting ex-U.S. returns.
- Governance / headline risks:
    - Geopolitical conflict, war, sanctions affecting large regions.
    - Regulatory/tax changes on foreign investors and fund structures.
- Explicit thesis-kill triggers:
    - 15+ years where VT meaningfully and persistently underperforms S&P 500 and other reasonable diversified allocations despite cheaper non-U.S. valuations and no compelling structural reason.
    - Structural break making global diversification clearly inferior to concentrating in a single region (e.g., systemic permanent impairment in EM/Europe without offsetting upside).

---

## 4. Scenario Design

### 4.1 Shared baseline assumptions

Estimate ten-year geometric USD returns with reinvestment, before investor taxes. Use the underlying portfolio as the unit of analysis. A company DCF, analyst EPS checkpoints and issuer cash-flow registration have no economic interpretation here.

For each state, calculate the annual factor G from the following inputs in decimal form.

    G = [0.624 × (1 + US) + 0.376 × (1 + foreign) × (1 + FX)]
        × (1 + inflation) × (1 − expenses) / (1 + issuance − repurchases)
    Final wealth = [G × (1 + dividend yield)]^10 × valuation ratio

US and foreign are real aggregate profit growth at constant composition. FX is foreign currency appreciation against USD after relative inflation, using a common USD inflation assumption. Constant weights approximate annual rebalancing. Profit growth already includes returns on retained capital. Gross repurchases and new issuance (including compensation) approximate fractions of outstanding corporate shares. ETF creations and redemptions have no such effect. Count net retirement once. Assume constant reinvestment yield and charge six basis points annually.

| Annual assumptions except last row    | Bull | Base |  Bear |
| ------------------------------------- | ---: | ---: | ----: |
| US real profits                       | 3.5% |   2% | −0.5% |
| Foreign real profits                  |   3% | 2.3% |    0% |
| Inflation                             | 2.5% | 2.3% |    2% |
| Gross repurchases                     |   2% | 1.5% |    1% |
| Issuance                              | 0.9% |   1% |  1.5% |
| FX                                    |   1% |   0% |   −2% |
| Ending / original portfolio valuation | 1.15 | 0.90 |  0.65 |

The engine stores G minus one in `growth.epsCagr`. The EPS override is a proxy for look-through earnings per unit, calculated from a same-day fund close and sponsor portfolio P/E. The ratios in the table, scenario notes and earnings yield changes below refer to the original September calibration in §8.2. Keep the absolute `exitPe` assumptions fixed when refreshing earnings. For a purchase at a different price, the valuation ratio in the formula is `exitPe × earnings per unit / purchase price`. Refresh against a paired price and portfolio snapshot each quarter. Ignore issuer valuation bands and automated EPS checkpoints for fund decisions.

### 4.2 Bull Case – Broad productivity gains

- `prob`: 0.25
- `growth.epsCagr`: 0.07409491
- `valuation.exitPe`: 23.46

Automation lifts profits across regions and supports buybacks. A falling dollar and sustained margins allow the earnings yield to fall about 64 basis points. This outcome requires both broad diffusion and continued demand for equities.

### 4.3 Base Case – Stable profit share

- `prob`: 0.50
- `growth.epsCagr`: 0.04923334
- `valuation.exitPe`: 18.36

Assume listed profits roughly keep pace with real output, modest foreign catch-up and inflation slightly above 2%. A roughly 55 bp rise in required earnings yield partially unwinds the premium for US growth stocks. Neutral currency avoids extrapolating dollar cycles.

### 4.4 Bear Case – Capital pressure

- `prob`: 0.25
- `growth.epsCagr`: 0.00352409
- `valuation.exitPe`: 13.26

Weak pricing power depresses US margins. Refinancing drives equity issuance. A stronger dollar compounds foreign weakness and investors demand roughly 264 bp more earnings yield. Capital controls, wars or a deeper crash could produce worse losses.

## 5. Quantitative Summary & Model Check

Assign half the probability to normal conditions and a quarter to each joint tail. This is a judgment about dispersion. At roughly 16.5% annual volatility, independent shocks imply about 5.2 points of annualized log dispersion over ten years. These states give about 4.5 points, versus 4.0 under the portfolio’s 20/60/20 prior. The symmetric weights still allow asymmetric losses. See §8.2 for the dated comparison. Compare like horizons and return statistics before measuring excess return.

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 25% – 30%
    - Max allowed (constraints): 30% (`broad_etf` tier)
    - Check the separate policy cap before interpreting standalone Kelly.

- Entry / add rules:
    - Maintain VT around 25–30% as the core equity allocation.
    - Add / rebalance toward 30% when:
        - VT/global equities sell off ≥20% with no long-term thesis break.
        - Global valuations de-rate to P/E ≤ 18× with intact earnings power.
        - Non-U.S. vs U.S. valuation gap becomes extreme in favor of non-U.S.

- Trim / exit rules:
    - Trim if VT grows >3–5 percentage points above 30% due to outperformance.
    - Consider modest trims if:
        - Global P/E pushes into 30×+ without earnings acceleration.
        - Updated scenario work drops expected 10Y CAGR <4–5%.
    - Full exit only if major thesis-kill conditions are met.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Very high AUM and daily volume; negligible capacity concerns at current size.
- Execution notes:
    - Use limit orders during regular hours, avoid open/close extremes.
    - Rebalance in 1–2 tranches; no need for fine slicing.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - Global real and nominal GDP growth.
    - MSCI ACWI / FTSE Global EPS growth and revisions.
    - Regional performance splits: U.S. vs ex-U.S., DM vs EM.
- Financials:
    - Global index P/E, CAPE, dividend yield.
    - Corporate profit margins and profit share of GDP.
    - 10Y sovereign yields and credit spreads (equity risk premium).
- Qualitative:
    - Big geopolitical developments (wars, sanctions, trade regime shifts).
    - Structural reforms in EM, EU integration, China policy direction.
    - Tech/productivity shocks (AI, energy tech) and their diffusion.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - Sustained global real GDP >3% with stable inflation.
    - Broad-based EPS growth >8% across regions, not just U.S. mega-cap tech.
    - Evident productivity acceleration in macro stats and margins.
    - Improving EM governance/reforms, stable geopolitical backdrop.

- Signals toward Bear:
    - Repeated GDP misses, low growth, or multiple recessions without strong recoveries.
    - Persistent margin compression and downgrades to long-run EPS expectations.
    - Prolonged high real rates or stagflation-like regime.
    - Escalating deglobalization, capital controls, broad sanctions.

- Signals we remain in Base:
    - Global growth/inflation close to consensus, no big regime shifts.
    - EPS growth ~5%, valuations oscillating around mid-teen/low-20s P/E.
    - Normal cycle of risk-on/risk-off without structural break.

---

## 8. Evidence Log & Updates

Machine-readable records: `valuation/evidence/VT.jsonl`.

### 8.1 Log index

- Confirmed primary evidence JSONL: `valuation/evidence/VT.jsonl`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-27 – Paired portfolio earnings

[Vanguard VT fund characteristics](https://investor.vanguard.com/irr/funds/profile/VT) report a trailing portfolio P/E of 18.6× on November 30, 2026. Use the fund column, `equityCharacteristic.fund.priceEarningsRatio`, with its own date. [Vanguard market history](https://advisors.vanguard.com/investments/products/api/market-data/historical?ticker=VT&intradayDates=2026-12-24) gives USD 150.92 for the November 30 daily close (`price` in the daily OHLC series). The query date selects the intraday series. The November close independently matches the −2.84% market return from October 30 at USD 155.33, with no intervening distribution. November 30 NAV was USD 150.98. The December 24 quote happens to equal the November close.

USD 150.92 / 18.6 = 8.113978 earnings units, replacing the mixed-date 7.347304 proxy. Vanguard reports a weighted portfolio multiple, so the change in this proxy does not measure realized earnings growth. Keep the absolute exit multiples, growth, dividends, probabilities and required returns fixed. Apply the correction from review onward and preserve earlier observations.

#### 2026-12-25 – Market refresh

The December 24 sync moved the price to USD 150.89. Holding the dated look-through earnings anchor fixed, the same-price comparison moves mean-wealth CAGR from 10.29% to 5.62% and scaled Kelly from 35% to 9.26%. The original calculation below records the earlier price snapshot.

#### 2026-12-24 – Global equity return reset

[Vanguard September fact sheet](https://workplace.vanguard.com/assets/corp/fund_communications/pdf_publish/us-products/fact-sheet/F3141.pdf) reports 62.4% US and 20.4× portfolio earnings. The reciprocal 4.90% is an approximate earnings yield. [Vanguard fund data](https://advisors.vanguard.com/investments/products/vt/vanguard-total-world-stock-etfp) show 0.06% expenses and 1.64% November dividend yield. Allowing 1.5% gross buybacks leaves about 1.76% of capitalization for reinvestment, requiring roughly 6% incremental real return on retained earnings to sustain 2.11% real aggregate growth. Issuance and repurchases are stress assumptions without matched global share-flow data. [Janus Henderson](https://www.janushenderson.com/corporate/press-releases/global-share-buybacks-fell-by-one-seventh-in-2023-while-dividends-rose-to-new-record/) found a 14% drop in global buybacks in 2023 and 70% US participation by value. A US-heavy rebound would support the base assumption. Treat it as uncertain.

The old base moved from vendor 14.78× to 20×, adding 3.07% annual appreciation before profit growth. The old document used 22.5×. Neither basis matches the sponsor observation. The new reference uses the repository price of USD 149.885 divided by 20.4, or 7.347304 earnings units. The dates differ. A 10% higher starting P/E with fixed endpoints cuts annual return by about one point.

| Ten-year USD outcome            |          Old |      Revised |
| ------------------------------- | -----------: | -----------: |
| Bull / base / bear weights      | 20 / 60 / 20 | 25 / 50 / 25 |
| Mean terminal wealth per dollar |        2.696 |        1.739 |
| CAGR of mean wealth             |       10.43% |        5.69% |

At the synced 1.60% dividend yield, bull, base and bear return 10.66%, 5.48% and −2.34% annually. Expected log growth expressed as a compound rate is 4.72%. The independent 1.64% yield gives 5.73% mean-wealth CAGR. Base real return of 3.11% compares with [UBS global equities](https://www.ubs.com/global/en/wealthmanagement/insights/2025/global-investment-returns-yearbook.html) at 3.5% real over 2000–24. [J.P. Morgan 2027 assumptions](https://am.jpmorgan.com/us/en/asset-management/institutional/about-us/media/press-releases/jp-morgan-releases-2027-long-term-capital-market-assumptions/) project 7.5% USD over 10–15 years. Removing base compression gives 6.60%. Annual foreign appreciation of 1% adds about 40 bp and another half point of real profit growth nearly closes the rest.

The portfolio’s original 20/60/20 weights would yield 5.65%. Widening both tails reflects dispersion, with no directional signal from neutral evidence. The 75% threshold probability is especially fragile because the base clears 5% by only 48 bp. Scaled standalone Kelly fell from 35% to 10.13%. Maintain the strategic diversification role pending portfolio review. Single-asset Kelly ignores overlap with active holdings and the impact of reallocating to concentrated alternatives.

Flat net share count costs about 53 bp in base. Holding the same cumulative valuation changes over five or fifteen years gives 4.46% or 6.18% mean-wealth CAGR. Ten years limits dependence on short-run repricing while allowing a full investment cycle. Review if annual NAV tracking differs from the index by 50 bp, the fee changes or observed net issuance exceeds 0.5% for two years. Preserve the separate S&P comparator, hurdle and position policy.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.95`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: Global FTSE All Cap index replication (`~9,800` stocks, `0.06%–0.07%` fee) remains structurally intact; 5% residual hazard captures only extreme multi-decade deglobalization or cross-border capital-control shocks.
- Action:
    - **HOLD.** Scheduled review remains `2026-12-31`.

#### 2025-11-15 – Initial VT Global Thesis

- What happened:
    - Wrote initial 10+ year VT thesis and three-state scenario design.
- Impact on scenarios:
    - Bull: 0.20
    - Base: 0.60
    - Bear: 0.20
- Impact on assumptions:
    - Set EPS CAGRs at 8/5/2% and exit PEs at 25/20/15 in Bull/Base/Bear.
- Action:
    - Maintain 30% VT allocation, rebalance around band.
- TODO:
    - Refresh capital-market assumptions yearly; revisit scenarios and expected CAGR.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - How much of current high profit margins (esp. U.S.) is structural vs cyclical?
    - Long-term impact of AI/automation on global productivity and profit share.
    - How much mean reversion to expect between U.S. and non-U.S. equities over 10–20 years.
    - Climate policy path and its net effect on global earnings and valuations.

- Planned research:
    - Track annual CMAs from Vanguard / BlackRock / others for global vs U.S. equities.
    - Study historical U.S. vs ex-U.S. relative return cycles and valuation gaps.
    - Follow EM reform trajectories (India, Indonesia, Brazil, etc.).
    - Read deeper work on global diversification vs home bias over multi-decade horizons.
