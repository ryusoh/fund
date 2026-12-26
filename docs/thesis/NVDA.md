# NVDA – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: NVDA – NVIDIA Corporation
- **Date**: 2026-12-11
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5%
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) · [ai-networking](industry/ai-networking.md)
- **Findings docs**: [initial thesis](../research/tickers/nvda-initial-thesis.md) (2026-12-11; 4-stream `/deep-research` + independent confirm pass: 11/11 SEC claim groups PASS at 80% confidence)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/NVDA.json` (`position` block, synced from holdings by `sync_configs`) and the analysis lab. Do not hand-copy numbers here.
    - Constraints: min 0%, max 15%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/NVDA.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Compute & Networking** (`$105,970M` Q3 FY27 revenue, `91.5%` of total): Data Center accelerated computing platforms (Blackwell Ultra, Vera Rubin NVL72, standalone Vera CPUs), proprietary interconnects and Ethernet/InfiniBand fabrics (NVLink, Spectrum-X, BlueField DPUs), CUDA/Nemotron/Cosmos software, and automotive/physical AI (`$107.6B` Data Center in Q3: Hyperscale `$60.1B`, ACIE `$47.5B`).
    - **Graphics** (`$9,874M` Q3 FY27 revenue, `8.5%` of total): GeForce gaming GPUs and RTX/Quadro enterprise workstations (`$8.2B` Edge Computing market platform alongside robotics/auto).
- Geography / customer concentration:
    - Revenue by direct customer headquarters (Q3 FY27): US `62.9%` (`$72,899M`), Taiwan `26.2%` (`$30,295M`), China incl. Hong Kong `9.5%` (`$11,050M`), Other `1.4%`.
    - Direct customer concentration: three direct customers represented `14%`, `11%`, and `11%` of Q3 FY27 revenue (four represented `13%`, `12%`, `12%`, `11%` in 9M FY27). Indirect concentration: one AI research and deployment company (OpenAI) drives meaningful cloud-purchased revenue.
- Business model in one sentence:
    - Sells full-stack accelerated computing silicon, rack-scale systems, high-speed networking, and CUDA software to hyperscalers, neoclouds, enterprises, and sovereigns — increasingly paired with strategic equity investments, credit guarantees, and overseas retained-ownership leasing.

### 1.2 Why this is in my universe

- Thesis type:
    - Active `cyclical_or_discount` position (`BUY`, initiated `2026-12-11`): dominant AI compute/networking franchise in an acute governance, regulatory, and capital-structure transition after an operational boom and ~48% equity drawdown.
- My edge / variant perception vs market:
    - The market is wrestling with whether NVIDIA is a cheap mega-cap compounder or a cyclical peak wrapped in a governance/export-control scandal. Separating real operating earnings (`$8.36` TTM Operating Non-GAAP EPS including SBC, stripping `+$30.97B` equity-securities marks) from balance-sheet mark-to-market noise, `$668B` off-BS commitment leverage, and the Dec 10 overseas leasing overhaul prevents chasing optical P/E without prematurely dismissing CUDA/rack-scale durability.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/NVDA.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong strictly in §8.2 log entries and `decision_journal`.

Valuation-relevant accounting basis (from Q4 FY26 – Q3 FY27 SEC Exhibits 99.2 & Q3 FY27 10-Q):

- Use normalized 52-week operating earnings including SBC. Section 4 reconciles the GAAP and model bases.
- Net liquid cash (ex-equity/VC holdings) is **`+$21,141M`** (`$53,512M` cash & marketable debt minus `$32,371M` long-term debt after June 2026 `$25.0B` senior unsecured notes), while correlated marketable/non-marketable equity investments total **`$109,747M`**.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **CUDA + full-stack ecosystem lock-in:** Deep developer tooling, libraries, and pending acquisition of Hugging Face (`~$11.9B` cash, subject to HSR/EU/DOJ review) reinforce software inertia across training and complex reasoning workloads.
    - **Rack-scale & interconnect co-design:** Annual cadence (Blackwell Ultra → Vera Rubin NVL72) combining GPUs, custom Vera CPUs, NVLink domains, and Spectrum-X Ethernet / Photonics CPO switches raises system-level switching costs.
    - **Specialist models:** A partner can teach Nemotron one frequent task using proprietary examples and route harder cases to OpenAI or Anthropic. NVIDIA benefits if more customers run those tasks on its systems or pay for its software. The partner may keep most of the savings.
    - **Supply-chain priority:** `$390B` multi-year supply and memory/foundry commitments lock up leading-edge HBM4 and CoWoS capacity.
- Moat durability / erosion paths:
    - **Custom ASICs at hyperscale:** Broadcom (`$125B` FY27 AI guidance, 4–5 scaling XPU customers), Google external TPUs, and AWS Trainium directly attack inference cost-per-token where CUDA training lock-in is weakest.
    - **Export controls & forced leasing:** Retained-ownership leasing for overseas regional clouds (`2026-12-10`) plus licensing uncertainty weaken pre/post-sale competitiveness outside the US and invite sovereign/non-US alternatives.

### 2.2 Unit economics & returns

- Historically extraordinary gross margins (`74.8%` GAAP in Q3 FY27) and operating margins (`66.9%` in Q3) are inflecting downward on rack-scale system BOM and Vera Rubin ramp (`71.0%–72.0%` Q4 FY27 guidance).
- QMJ Quality Scorecard (Frazzini–Kabiller–Pedersen; anchor for `exitPe` and bear-case durability):
    - **Profitability & cash conversion:** Very high operating profitability (`66.9%` OPM), **but deteriorating cash conversion and rising accruals** — 9M FY27 FCF (`$113.67B`) converted only **`69.2%`** of Non-GAAP net income (`$164.37B`) due to `-$42.64B` AR expansion (`$81.03B`, 64 DSO) and `-$18.35B` inventory build (`$39.72B`), while GAAP NI (`$183.30B`) included `$25.47B` unrealized/equity gains.
    - **Profitability growth:** Revenue more than doubled YoY in Q3 (`+103%`), yet Q4 GM guidance (`71.0%–72.0%`, down ~330 bps) signals peak gross-margin expansion is likely behind the business.
    - **Safety:** Modest on-BS debt (`$32.37B` LT debt vs `$53.51B` cash & marketable debt) masks **$668.0B of off-balance-sheet commitments and guarantees** (`$390B` supply, `$74B` uncommenced 20y leases, `$105B`SB Energy/OpenAI credit support), high realized volatility (`~52%`), and acute regulatory/ICFR governance risk.
    - **Payout & dilution discipline:** Aggressive shareholder returns — `303M` shares repurchased for `$62.1B` in 9M FY27 (`$227.3B` authorization remaining) and dividend raised 25× to `$0.25/qtr` (`$12.3B` paid in 9M) — offset by `$6.04B` 9M SBC, `$60M+` executive retention RSUs (`2026-12-09`), and `$25B` new debt issuance to fund equity investments and buybacks simultaneously.

### 2.3 Management & capital allocation

**2026-12-26 claim check.** The [Q3 open-model strategy](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf#page=4) continued in [Huang’s December 22 interview](https://podcasts.apple.com/us/podcast/a-conversation-with-jensen-huang-rebuilding/id1668002688?i=1000808847691) (19:51–23:30). [Nemotron 4 Super](https://nvidianews.nvidia.com/news/nvidia-open-models-advance-frontier-for-enterprises-and-industries) is due in early 2027. The ownership plan at 08:15 reinforces the leasing risk in §4.1. The share of new chips covered, lease classification and residual values remain unverified. Track cash collected per retained GPU after idle time, funding and replacement costs. Count a unit once, as a sale or through its rental cash flows.

**2026-12-24 claim check.** Rubin shipments strengthened the ramp case in Q3. The [Q4 outlook](https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-third-quarter-fiscal-2027) narrows margin expectations to 71–72% and assumes zero China DC compute. Revenue and margin tests remain open. Overseas lease accounting and controls remediation remain unverified.

- **Governance & leadership crisis (Nov–Dec 2026):** Following a `2026-11-08` independent Board probe into undisclosed relationships (with a former Megaspeed executive, NVIDIA employees, and former EVP Ajay K. Puri's Super Micro relationship) and export-control compliance, CEO Jen-Hsun Huang resigned on `2026-11-11` for "lack of candor" (forfeiting `~$189M` unvested equity) and was reinstated 11 days later (`2026-11-22`) at a `$1` base salary through FY28. Reinstating an ousted CEO within two weeks exposes weak succession bench and board-independence tension.
- **Internal control failures:** Q3 FY27 10-Q Item 4 disclosed `"tone at the top"` ICFR material weaknesses, failure to escalate Speak Up Hotline reports, and non-reliance on FY26 ICFR and PwC's FY26 ICFR audit opinion (historical financial statements stand with no restatement).
- **Capital allocation:** Shifted aggressively from pure fabless capital return toward **ecosystem balance-sheet engineering** — `$58.1B` 9M equity/VC purchases (`$109.75B` portfolio), `$17B` Groq license, `$6.6B` Poolside license, pending `$11.9B` Hugging Face acquisition, and `$105B` OpenAI/SB Energy lease guarantees.

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume & architecture cadence: Vera Rubin NVL72 ramp (2026–2027), Rubin Ultra, and Feynman roadmap scaling AI cluster compute density.
- Networking & CPU attach: Spectrum-X Ethernet, NVLink Fusion, Photonics CPO, and standalone Vera CPUs capturing rack-level share of wallet.
- Inference & software monetization: Groq low-latency inference integration, Hugging Face developer distribution (if approved), and physical AI / robotics / Edge Computing.
- Margin & capital efficiency: Defending `>65%` gross margins against rack BOM inflation, custom-ASIC pricing, and overseas retained-ownership leasing CapEx/depreciation.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Custom-ASIC substitution (Google external TPUs, Broadcom XPUs, AWS Trainium) and AMD MI400 compressing inference pricing and hyperscaler share.
    - `$668.0B` fixed commitment & guarantee wall (`$203B` FY28 supply commitments + `$74B` 20-year leases + `$105B` OpenAI/SB Energy credit backstop) inverting operating leverage during any AI capex digestion.
    - Forced overseas retained-ownership leasing (`2026-12-10`) deferring revenue, bloating PP&E, and adding GPU residual-value risk.
- Financial risks:
    - Working-capital and circular-financing exposure (`$81.03B` AR with 35% in two customers; `$109.75B` correlated equity/VC book; `69.2%` 9M FCF conversion).
- Governance / regulatory / legal risks:
    - Dec 2025 NDCA grand jury subpoena (Megaspeed), active DOJ/SEC/Commerce/state probes, Taiwan export-control review (`"reasonably possible and could be material"` penalties), securities class actions, and DOJ antitrust scrutiny on Groq/Hugging Face.
- Explicit thesis-kill triggers:
    - Criminal plea, `>= $5B` DOJ/BIS/SEC penalty or crippling export/product ban, or CEO re-ouster under enforcement pressure.
    - Accounting restatement of FY26/FY27 financial statements arising from ICFR or Taiwan/related-party reviews.
    - Structural gross margin break `< 62%` paired with multi-quarter Data Center contraction and supply-commitment / OpenAI guarantee impairment.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

The [Q3 filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm) reports $293.681B nine-month sales, $194.791B operating income and $183.297B net income. Q4 at $130B × 71.5% less $11B expenses contributes $81.95B operating income over 14 weeks. At 17% tax and 24.25B diluted shares, estimated reported EPS is $10.36 assuming no new marks. Replace nine-month net income with taxed operating profit to remove net non-operating effects including $25.474B securities gains. Scale Q4 by 13/14 for the starting run rate. The result is $9.2716 including SBC. No forward earnings roll or second share-count adjustment.

**December 25, 2026 [optical market check](industry/ai-networking.md).** The industry sensitivity holds January FY32 hyperscale and ACIE sales fixed at $500.96B and $430.68B ($931.64B combined). If networking accounts for 10% and comparable Ethernet switches for 40% of networking, $37.27B requires 23.9% of a $156B pool or 31.9% after a quarter cut. These are tests of embedded sales. Do not add a networking segment. Track Spectrum-X acceptance separately from native NVLink and recognize that nonexclusive laser sourcing does not guarantee supply to any one switch vendor.

**Demand and supply.** The following are estimates in billions of dollars except millions of accelerator equivalents and thousands of dollars per equivalent. Compute includes associated CPU and system content. These are revenue equivalents, not disclosed physical shipments. Workloads divide compute. Customer columns independently divide compute plus networking, with sovereign deployments excluded from enterprise and cloud.

| FY  | Units × ASP | Training | Inference | Network | Edge | Hyperscale | AI clouds | Sovereign | Enterprise / industrial |
| --- | ----------- | -------- | --------- | ------- | ---- | ---------- | --------- | --------- | ----------------------- |
| 27  | 10 × 31.8   | 159      | 159       | 75.681  | 30   | 220        | 100       | 24        | 49.681                  |
| 28  | 14 × 32     | 202      | 246       | 96      | 36   | 300        | 139       | 35        | 70                      |
| 29  | 17 × 33     | 225      | 336       | 111     | 42   | 360        | 171       | 47        | 94                      |
| 30  | 19 × 33.5   | 235      | 401.5     | 136.5   | 47   | 406        | 192       | 58        | 117                     |
| 31  | 20 × 34     | 238      | 442       | 159     | 52   | 431        | 204       | 66        | 138                     |

Q3 Hyperscale $60.136B and AI clouds, industrial and enterprise $47.474B imply a 56% hyperscaler mix. FY27 assumes $68.1B and $53.7B incremental Q4 revenue respectively. FY28 requires $156.3B incremental sales. Compute contributes $130B ($43B training and $87B inference), networking $20.319B and edge $6B. Volume contributes $127.2B at the previous ASP and richer content contributes $2.8B. With twice the throughput per dollar, inference use must rise roughly 3.1×.

**December 25 mix revision.** [Q1](https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-first-quarter-fiscal-2027) reported $14.8B of networking under the earlier classification. [Q2](https://s201.q4cdn.com/141608511/files/content_files/TRANSCRIPT_-NVIDIA-Corp-NVDA-US-Q2-2027-Earnings-Call-26-August-2026-5_00-PM-ET.pdf#page=4) reported 18% sequential growth. [Q3](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf#page=6) exceeded $21B. Assuming consistent scope gives a roughly $53.3B nine-month floor. The frozen $63.681B allocation implied at most about $10.4B in the 14-week fourth quarter. Use $21B × 14/13 as a weekly run-rate check and round the annual allocation to roughly $76B. The precise residual keeps consolidated revenue fixed. FY28 assumes $24B per quarter, about 14% above the Q3 floor, then $111B in FY29. A $14B reclassification at a two-point lower segment margin costs only $0.01 of FY28 EPS before any offset. Keep the consolidated margin assumption pending standalone disclosure.

At $6.86k per equivalent in FY28, flat content removes $21.86B from FY31 and $36B from FY32, reducing FY32 EPS by $0.84 at an assumed 66.5% marginal networking gross margin (two points below consolidated), 19% tax and 23B shares. At $32k compute ASP, closing the $145.8B FY28 sales gap now needs 4.56M more units or a $42.4k ASP at fixed volume. The December 24 log preserves the earlier assumptions. TPU and Trainium target predictable workloads. [AMD’s 6 GW agreement](https://newsroom.amd.com/news/amd-and-openai-announce-strategic-partnership-to-d/) provides another route for frontier labs. The announced first GW does not establish acceptance. Losing 10% of FY31 units to either route costs $68B before network effects.

#### Three limits on the ramp

- [Alphabet Q3](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) spent $51.4B with about 65% of technical capex in servers and networks. [Meta](https://investor.atmeta.com/investor-news/press-release-details/2026/Meta-Reports-Third-Quarter-2026-Results/) guides $135–145B including finance lease principal. Using 65% across buyers and 50% NVIDIA content implies $923B aggregate FY28 budgets for $300B sales, rising to $1.33T in FY31. Alphabet annualized plus Meta midpoint covers about $346B before timing differences. Other buyers must fund the rest. A 40% content share needs $1.15T in FY28. Never add cloud tenant reservations to owner budgets.
- At an illustrative 1.5 kW per deployed equivalent including overhead, FY28 shipments need 21 GW before retirements, reuse and installation lag. Each GW delayed risks $21.33B compute. HBM, advanced packaging, substrates and grid connections constrain the timing. The $390B supply commitments secure inputs and expose inventory if orders slip. They do not guarantee sales.
- FY31 implies $435B profit. At 25% of incremental ecosystem profit this requires $1.74T annual pool including cost savings. Separately a four-year life and 12% capital cost require about $276B annual contribution on that year's $839B DC purchases alone, before energy. Inferencing must generate paid usage. A 20% miss on the $442B inference line costs about $2.12 EPS at constant gross margin and fixed expenses.

**Cash and credit.** Q3 direct customers represented 14%, 11% and 11% of revenue. Two accounted for 35% of receivables. A quarter of the largest buyer's orders slipping costs 3.5% of sales at constant mix. Note 10 lists $118B maximum guarantees ($105B SB Energy, $9.5B power/systems, $3.5B land/power/shell). Note 8 records a $450M derivative asset and insignificant liability. A hypothetical 10% loss on the maximum is $11.8B before remedies. The $32B neocloud service commitments depend on deployment and financing and can be resold. These exposures, receivables, equity investments and leases can depend on the same tenant. Avoid summing them as debt. Exclude both $44.2B quoted equity and $65.5B non-marketable securities from liquid funds. No equity appreciation funds repurchases.

Under [Huang’s reported rental plan](https://nypost.com/2026/12/22/business/nvidias-jensen-huang-says-hes-100-back-after-disastrous-capitol-hill-testimony/), retaining $40B of equipment at sales value on four-year straight-line service arrangements could defer $30B of first-year sales even at a full year of rent. At 28% cost, capitalizing $11.2B instead of selling inventory would change cash classification and depreciation. This is a stress test. Contract mix remains unknown. Assume no renewed China compute windfall. Keep enforcement and ICFR failure in the funding tail. Severe denial orders can exceed it.

### 4.2 Bull Case – Compute or fabric leadership

- JSON mapping:
    - `prob`: 0.2
    - `growth.epsCagr`: 0.180207 (2-stage: `nearTermCagr` `0.393346` × `2.0y` → `0.180207` fade)
    - `valuation.exitPe`: 28.0

26M × $38k compute plus $206B networking and $56B edge. Alternatively 28.23M × $35k reaches the same sales. Gross margin 73.5%, expenses $96B, tax 18%, shares 22.8B.

- EPS CAGR rationale (`0.180207`): FY29 EPS 18. Inference volume or richer rack content supports FY32 revenue of $1.25T. Sustained platform rents after exit. FY32 EPS reaches $29.59.
- Exit PE rationale (`28.0`): Sustained 13–14% post-exit growth from platform reuse.

### 4.3 Base Case – Rubin ramp and inference mix shift

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.086606 (2-stage: `nearTermCagr` `0.293067` × `2.0y` → `0.086606` fade)
    - `valuation.exitPe`: 20.0

21M × $34k compute plus $180B networking and $56B edge. Gross margin 68.5%, expenses $86B, tax 19%, shares 23B. Mix lowers margin while ASIC substitution slows units. No additional litigation discount.

- EPS CAGR rationale (`0.086606`): FY29 EPS 15.50. ASIC substitution slows unit growth while system mix limits gross margin. FY32 sales $950B. Mature cash conversion governs the multiple. FY32 EPS reaches $19.89.
- Exit PE rationale (`20.0`): About 8.7% post-exit growth as capacity additions slow.

### 4.4 Bear Case – Customer funding or utilization reset

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: -0.053972 (2-stage: `nearTermCagr` `0.038539` × `2.0y` → `-0.053972` fade)
    - `valuation.exitPe`: 17.0

14M × $29k compute plus $90B networking and $44B edge. Gross margin 60%, expenses $70B, tax 20%, shares 24B. Weak utilization or credit retrenchment can strand orders.

- EPS CAGR rationale (`-0.053972`): FY29 EPS 10. Funding stress or poor utilization leaves 14M equivalent shipments at $29k by FY32. Margin reflects stranded capacity. Exit allows partial recovery. FY32 EPS reaches $8.47.
- Exit PE rationale (`17.0`): About 6–7% post-exit growth as excess capacity clears.

#### 4.4.5 Tail risks beyond modeled Bear

- Criminal corporate conviction, sweeping BIS export-denial order, or forced CEO removal triggering structural customer migration.
- Systemic OpenAI / neocloud credit collapse triggering simultaneous calls on the `$105B` SB Energy guarantee, `$81B` AR, and `$110B` equity/VC portfolio.
- Taiwan Strait supply disruption halting TSMC leading-edge wafer/CoWoS production.

---

## 5. Quantitative Summary & Model Check

Pipeline-owned engine outputs live in `data/analysis/NVDA.json` (`derived.*`) and the analysis lab; dated model outputs are logged strictly in §8.2 after `sync_configs` executes.

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark: `6.5%`; Target hurdle: `12%`.
- Explicit Gate 1 thesis-intact assessment (`belief_state.thesis_intact_probability = 0.65`, distinct from legacy `probability = 0.50` and `confidence = 0.55`): the core CUDA + NVLink + Vera Rubin compute-and-networking moat remains intact (`$115.84B` Q3 revenue, `74.8%` GM, `$130.0B` Q4 guide), while the `~35%` structural break hazard reflects unresolved NDCA grand jury / DOJ / SEC / Commerce / Taiwan export-control probes, Item 4 ICFR material weaknesses with FY26 PwC non-reliance, `2026-12-10` forced overseas retained-ownership leasing, and `$668.0B` off-balance-sheet commitment/guarantee leverage against Broadcom/Google custom-ASIC competition.
- At `$125.06` avg entry (below `V_buy` `$134.53`), the initial `WATCH` override was lifted on `2026-12-11` for a `720.7313`-share starter position (~6.6% weight, funded by trimming `ANET` and `PDD`), while three non-price constraints still cap sizing under the `15%` `cyclical_or_discount` ceiling: (1) unresolved criminal/regulatory/ICFR binary outcomes, (2) unquantified accounting/capital-intensity impacts of the `2026-12-10` overseas leasing overhaul, and (3) portfolio-level `ai_capex` cluster concentration (`ANET` + `GOOG` + `NVDA` monitored against `risk_policy.json`'s `60%` warn cap).

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Live shares / portfolio weight: pipeline-owned — see `data/analysis/NVDA.json` (`position` block, synced from holdings by `sync_configs`). Hard constraint: `15%` (`position.constraints.maxWeight: 0.15`, `cyclical_or_discount` tier while ICFR/regulatory/leasing probes remain open; promotable to `25%` `core_compounder` after a clean FY27 10-K and bounded probe resolution).
- Entry / add rules:
    - Do **not** add above the `15%` `cyclical_or_discount` cap or breach `risk_policy.json`'s `ai_capex` cluster budget while ICFR remediation, NDCA grand jury / Taiwan export-control outcomes, and Dec 10 leasing accounting remain opaque.
    - Re-evaluate for promotion toward `25%` `core_compounder` only after Q4 FY27 / FY27 10-K confirms zero restatement, regulatory/export exposures are bounded, and expected CAGR remains `>= 12%`.
- Trim / exit rules:
    - Thesis-kill triggers in §3.2 (`thesis_intact_probability < 0.15`, restatement, `>= $5B` enforcement/ban, or structural GM `< 62%` bust).

### 6.2 Liquidity & execution

- Mega-cap Nasdaq liquidity (`~$2.9T–$3.0T` cap, `>50%` annualized realized volatility) allows instant execution, but regulatory headlines create large overnight gap risk; stagger any future entry only across confirmed filing milestones.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Q4 FY27 revenue (`>= $126.1B` guide low end) and GAAP/Non-GAAP gross margin (`71.0%–72.0%` guide vs FY28 `>= 67.0%` floor).
- FY27 Form 10-K filing cleanliness (zero restatement, remediation progress on ICFR material weaknesses, PwC audit report).
- DOJ/NDCA grand jury, SEC, Commerce/BIS, and Taiwan export-control disclosures and any fine/monitorship settlement.
- Balance sheet & cash conversion: FCF / Non-GAAP net income (`>= 65%`), AR DSO (`64` days baseline), inventory (`$39.72B`), PP&E / leased-hardware expansion under overseas leasing, and any credit-loss accruals on `$118B` guarantees / `$109.75B` equity portfolio.
- Check for public Nemotron 4 Super weights by March 31, 2027 and a named partner’s post-trained production deployment by September 30. For each deployment, compare cost per successful task, task count and paid NVIDIA GPU-hours.
- Custom ASIC competitive cadence: Broadcom FY27 AI trajectory (`$125B` guide), Google external TPU sales, and Hyperscale vs. ACIE growth split.

### 7.2 Scenario update triggers

- Signals toward Bull: Clean FY27 10-K (no restatement, ICFR remediation underway), DOJ/BIS resolution below `$5B` without crippling bans, FY28 GM rebounding `>= 70%`, and FCF conversion recovering `> 75%`.
- Signals toward Bear: FY28 GM cracking `< 67%`, FCF conversion `< 65%`, Data Center YoY growth `< +15%` against `$203B` FY28 supply commitments, `>= $5B` enforcement penalty / monitor / CEO removal, or OpenAI/neocloud guarantee impairment.
- Signals we remain in Base: Q4 guide met, no restatement, GM normalizing in the mid-to-high 60s, and gradual custom-ASIC share sharing.

---

## 8. Evidence Log & Updates

Append-only log. Machine-readable records: `data/analysis/NVDA.evidence.jsonl`.

### 8.1 Log index

- Initial research dossier: [nvda-initial-thesis.md](../research/tickers/nvda-initial-thesis.md)

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-26 – First-year earnings checkpoints

Use the FY28 operating build below. Base sales of $580B yield $12.66 per share. At approximately $741B of pre-leasing sales, Bull earns $16.62 using the same 72% gross margin, $47B of expenses, 18% tax and 24B shares. The faster path assumes timely acceptance and recognition. FY29 earnings stay at $15.50 and $18.00, leaving only about 8% second-year growth in Bull.

#### 2026-12-26 – Who earns the savings from specialist models?

**Base case unchanged.** [Mistral](https://mistral.ai/news/mistral-ai-and-nvidia-partner-to-accelerate-open-frontier-models/) plans to co-develop the base model. [Perplexity](https://blogs.nvidia.com/blog/perplexity-computer-accelerated-computing-productivity/) already routes searches across models including Nemotron. [Cognition joined the coalition](https://nvidianews.nvidia.com/news/nvidia-open-models-advance-frontier-for-enterprises-and-industries), but [SWE-2.1](https://cognition.com/blog/swe-2-1) uses Kimi K3 and offers a Cerebras option. Each partner can choose its model and hardware separately. NVIDIA’s robotics, driving and biology releases show breadth. Leadership in each field remains an open question.

[Google’s Gemini Titanium](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-titanium-frontier-cyber-defense/) shows that general model providers can specialize too. The strongest evidence comes from tasks customers can score. [Scale and Skydance](https://scale.com/blog/scale-partners-with-nvidia) matched an unnamed frontier model on vendor credit memos at about one-fortieth the inference cost. [Glean](https://www.glean.com/blog/waldo-launch) used a Nemotron search planner alongside a general model and reported about 25% fewer tokens at comparable quality. At constant GPU time per token and hardware share, task volume must rise **more than one-third** just to increase GPU-hours. Test game play against held-out opponents, sports forecasts on future games and chip layouts against timing and power targets before assuming similar gains.

**Check against the upside case.** [Management](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf#page=4) reported token prices down nearly 60% since May and B300 rentals up over 60% since launch. The periods differ, so we cannot estimate how much cheaper tokens raised demand.

The [FY28 outlook](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf#page=7) of roughly 75% growth implies $741B sales. Eight consecutive guide beats make that a credible challenge to Base. From the [14-week Q4 guide](https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-third-quarter-fiscal-2027), assume $9B Edge and normalize Data Center to $121B × 13/14. With $36B FY28 Edge, four quarters of 8% sequential Data Center growth produce $583B sales and $12.73 EPS at 72% gross margin, $47B expenses, 18% tax and 24B shares. At 18% growth sales reach $727B, near consensus, and EPS reaches $16.29. At 18.9% the same economics reach $16.64 FY28 EPS. From that level, reaching $19.89 in FY32 requires 4.6% annual growth over four years. The model’s $15.50 checkpoint falls in FY29.

Under the Edge assumption, Q4 guided revenue per week in Data Center is only 4.4% above Q3. Revisit the faster path when [site readiness, financing and offtake](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf#page=13) translate into accepted systems and collections.

The December 24 cash-flow test gives 20.2× at 9% growth for ten years after exit. Reaching the historical 32.3× lower quartile takes 15.4% annually even at 95% conversion. Partner savings alone establish neither that duration nor higher conversion. Keep the sizing hold pending the March filing review.

#### 2026-12-25 – Separating discount rates from cash flow assumptions

At the same 10.5% rate, the December 24 scenario distribution discounted from $318.26 at the 6.5% benchmark falls to $264.68. The legacy cash flow calculation on the extended registration gives $207.06, including $157.20 terminal PV. The remaining $57.62 reflects different timing, earnings conversion, probabilities and residual economics. Extending FCF per share by five years at 6%, 8% or 10% before 3% perpetuity gives $228, $244 or $260. These are conditional sensitivities. The growth must be funded after incremental investment. No blended value or new sizing follows from this comparison. Preserve the research hold and the original registration.

#### 2026-12-24 – Independent operating rebuild

The 52-week FY27 proxy starts the rolling model. Calendar-based regeneration initially labels FY28–32 one year early. Corrected the ten active checkpoints to January FY28–32 with March review dates. Reapply this adjustment after refresh. The two-stage curve smooths FY28 to $11.99 versus $12.66 operating EPS and FY29 to $15.50. The engine's 79.28% forward gap is a level change from normalized FY27, not a two-year compound rate. At $725.8B sales, $16.62 EPS needs 55.0% net on 24B shares. At $580B and 52.4%, the $3.96 shortfall splits into $3.34 volume at consensus margin and $0.62 margin. Eight prior guide beats support upside. Even adding $4.6B to Q4 and annualizing on 52 weeks gives only $500B. Closing the FY28 gap at constant network and edge would require 4.42M more units or $43.4k blended content. Closing the gap at unchanged margin adds $3.18 EPS. A permanent impairment at 12× bear earnings yields $101.60 versus $143.93 on recovery. Weighted terminal price $420.47 compounds at 24.47% from $140.74 before 0.73% reinvested yield, 25.38% including it.

The dated operating path is in USD billions except margins, shares in billions and per-share earnings. FY27 tax includes actual nine-month tax. Later years assume zero net non-operating income. OCF starts with net income, removes FY27 equity gains, adds $14/18/23/28/32B of SBC, depreciation and other adjustments and absorbs $49/34/30/24/19B of working capital and other cash uses. Nine-month OCF $122.675B less $8.856B capex implies $64B incremental Q4 FCF. Later collections are a major assumption. FY31 FCF falls $70B at 80% conversion. Net retirements around 250M shares annually require $75B at $300 before offsetting issuance.

| FY  | Sales | GM    | OpEx | Tax   | Shares | EPS   | OCF   | Capex | FCF   |
| --- | ----- | ----- | ---- | ----- | ------ | ----- | ----- | ----- | ----- |
| 27  | 423.7 | 73.9% | 36.2 | 51.1  | 24.25  | 10.36 | 190.8 | 13    | 177.8 |
| 28  | 580   | 72%   | 47   | 66.7  | 24     | 12.66 | 287.9 | 18    | 269.9 |
| 29  | 714   | 71%   | 58   | 80.8  | 23.75  | 15.50 | 361.1 | 22    | 339.1 |
| 30  | 820   | 70%   | 68   | 96.1  | 23.5   | 17.44 | 413.9 | 26    | 387.9 |
| 31  | 891   | 69%   | 78   | 102.0 | 23.25  | 18.70 | 447.8 | 30    | 417.8 |

Keep the AI cycle prior 20/55/25 shared by ANET and GOOG versus VT 20/60/20. Concentrated funding and controls justify five extra downside points versus VT. These are judgments. The provisional 25/55/20 understated that exposure. Discount ten years of 95% conversion at 10.5% followed by 3% nominal growth. At 8.66% earnings growth that supports 19.7× versus provisional 23× and historical P25/median 32.31/43.86×. At 63% conversion it supports only 13.1×. The historical sample reflects earlier scale. Base 20× matches VT and GOOG despite faster growth than VT (5%) given reinvestment risk, below ANET (15%, 30×). Bear 17× allows recovery from depressed profits.

#### 2026-12-22 – Clean-sheet FY27→FY28→FY32 re-underwrite (removing governance double-count)

- What happened:
    - Audit of `SCENARIO_CONSENSUS_GAP` and `TERMINAL_PEG_CONSISTENCY` (`PEG 5.42 WARN`) revealed the prior `2026-12-14` Base model assumed 5 years (`FY32E $734.78B`) to reach 1-year Street FY28 revenue (`$725.82B`) and Nov 17 pre-leasing outlook (`~+75% YoY ≈ $741B`), crushing Y3–Y5 fade to `+2.96%/yr` and double-counting governance headlines inside customer demand.
    - Rebuilt Base bottom-up from primary Q3 FY27 Ex. 99.2 segments and Q4 FY27 guide (`$130B`, `71.0%–72.0%` GM, `$10.7B` Non-GAAP OpEx, `17%` tax → `~$9.59` FY27E EPS). FY28E `$623.0B` applies a `-$103B` haircut vs Street `$725.8B`: an illustrative `~$27B–$46B` overseas regional-cloud leasing deferral assumption (caveat: Note 13 geo mix US `62.9%` / Taiwan `26.2%` / China `9.5%` / Other `1.4%` is direct customer HQ — ODM-heavy Taiwan is not end-deployment geo) plus `~$57B–$76B` for neocloud credit tightening, timing, and conservatism.
- Impact on scenarios:
    - **Base (`0.55`):** `31.5% × 2y → 12.3%` / `20x` (`FY28E $623.0B` → `FY32E $987.28B` @ `48%` NM / `23,150M` shares = `$20.47` EPS; `Y2 $14.46` aligns with rolling `Q4 FY28–Q3 FY29` `$14.37`; H-model `PASS` at `PEG 1.53` vs `21.7x [16.3x–27.1x]`). Note: checkpoint label `fy2028` maps to engine `Y2` (~3-month TTM lag behind Jan FY end), and `q_fcf=80%` exceeds 9M actual `69.2%`.
    - **Bull (`0.20`):** `41.0% × 2y → 20.0%` / `28x` (aligns Stage-1 with TTM→FY28 Street pace `$16.62`, Y5 `~$28.72`; fixes stale `~$22.59` prose note).
    - **Bear (`0.25`):** `-5%` / `15x` (aligned with `20/55/25` `ai_capex` peers to clear `TAIL_TRIPLE_COUNT` while retaining immediate Y1 `-5%` severity for DOJ/ICFR/`$118B` guarantee tail risk). `maxWeight` remains `15%` untouched; live `ai_capex` cluster (`ANET + GOOG + NVDA`) sits near the `60%` warn limit.
- Action:
    - **`HOLD`** (starter position unchanged pending Q4 FY27 print and FY27 10-K ICFR/DOJ/leasing milestones; next formal review `2027-03-05`).

#### 2026-12-14 – Scenario calibration audit against cross-sectional anchors

- What happened:
    - Cross-sectional calibration audit (`verify_thesis.py`) flagged Bear tail triple-counting (`30%` prob + `-10%` EPS CAGR + `12x` exit P/E) and Base growth/exit-multiple compression below `VT` (`20x / 15x`) and NVDA historical P25 (`32.9x`) against `$16.64` FY28 street consensus EPS (`cons2y = +78.8%`).
- Impact on scenarios:
    - Rebalanced to Bull `0.20` (`22%` / `28x`), Base `0.55` (`12%` / `20x`, driver build updated to `$734.78B` FY32 revenue @ `46%` net margin = `$14.60` `derivedEps`, `-0.9%` drift), and Bear `0.25` (`-5%` / `15x`).

#### 2026-12-14 – Cross-ticker read-through from CLS onboarding (Dell'Oro #1 tie & custom-ASIC/AMD rack ramps)

- What happened:
    - Cross-ticker audit from the `CLS` watchlist onboarding ([cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md)) confirmed via [Dell'Oro 3Q 2026](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/) that NVIDIA `Spectrum-X` tied with Celestica (`ODM`) for `#1` globally in AI back-end Ethernet switches (`1.6Tbps` ports `>1M` units), reinforcing NVIDIA's networking moat (`>$21B` Q3 FY27).
    - Offsetting competitive & cycle signal: Celestica's [Oct 26, 2026 8-K Ex. 99.1](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000049/cls-20260930prcondensedfs.htm) (`$40.0B` FY27 outlook), [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm), and partner releases corroborate accelerating non-NVIDIA rack-scale ecosystems (`Google TPU` U.S. expansion, `OpenAI/Broadcom Jalapeno` inference racks, and `AMD Helios MI450` racks with `DS6010` `UALoE/UEC` scale-up switches) alongside downstream hardware working-capital stretch (`CLS` `$4.51B` inventory, `$700.8M` sold A/R, projected 2027 net use of cash). Updated [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) and [ai-networking](industry/ai-networking.md).
- Impact on scenarios:
    - **Scenarios (`0.20 / 0.50 / 0.30`, `20% / 8% / -10%`, `24x / 18x / 12x`), `overrides.eps` (`$8.36`), and `thesis_intact_probability` (`0.65`) unchanged.** Scheduled review remains `2027-03-05`.

#### 2026-12-11 – Position initiation (720.7313 shares @ $125.06 avg)

- What happened:
    - Initiated `720.7313` shares at `$125.0633` avg (`$90,137.05` cost basis across 3 tranches in `data/transactions.csv`), funded by trimming `ANET` (`418` shares) and `PDD` (`138` shares).
    - Updated `position.constraints.maxWeight` to `0.15` (`cyclical_or_discount` tier), added `NVDA` to `risk_policy.json`'s `ai_capex` cluster (`5f35abceb`), and seeded 10 annual `checkpoint:NVDA:*` EPS checkpoints.
- Impact on scenarios & assumptions:
    - **Scenarios (`0.20 / 0.50 / 0.30`, `20% / 8% / -10%`, `24x / 18x / 12x`), `overrides.eps` (`$8.36`), and `thesis_intact_probability` (`0.65`) unchanged.**
- Action:
    - **`BUY` / `720.7313` shares** (lifted `WATCH` override below `$134.53` `V_buy`, sized within the `15%` `cyclical_or_discount` cap). Next formal review **`2027-03-05`** (Q4 FY27 earnings & FY27 10-K window).

#### 2026-12-11 – Initial watchlist onboarding from deep-research run

- What happened:
    - Completed `/watchlist-add NVDA` onboarding backed by 4-stream `/deep-research NVDA` and independent confirm pass (11/11 SEC claim groups PASS at 80% confidence via `filings_adapter verify`, plus direct SEC EDGAR Ex. 99.1/99.2/99.3 cross-checks). Findings persisted in `docs/research/tickers/nvda-initial-thesis.md`.
    - Pinned `model.preferences.overrides.eps = $8.36` (4-quarter Operating Non-GAAP EPS including SBC, stripping `+$30,965M` TTM pre-tax equity-securities marks).
    - Verified official Q3 FY27 IR transcript PDF ([NVDA-3Q27-Earnings-Transcript.pdf](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf)): confirmed `>$21B` Q3 total networking (validating `ANET`'s citation), `~$20B` Vera Rubin debut quarter, and pre-leasing FY28 `~75% YoY` growth / `72%–73%` GM recovery outlook (caveat: `2026-11-17` call predated the Dec 9 ICFR 10-Q and Dec 10 overseas leasing shift).
- Impact on scenarios:
    - Initial 5-year Fermat–Pascal grid set: **Bull `0.20` (`+20%` CAGR / `24x`), Base `0.50` (`+8%` CAGR / `18x`, driver-backed `$631.64B` FY32 revenue / `45%` net margin / `23,150M` shares = `$12.28` EPS), Bear `0.30` (`-10%` CAGR / `12x`)**, shared `ai_capex_*` macroState.
- Impact on assumptions:
    - Explicit Gate 1 `belief_state.thesis_intact_probability = 0.65` (independent of legacy `probability = 0.50` and `confidence = 0.55`): core hardware/CUDA/networking moat intact, offset by `~35%` structural break hazard from NDCA grand jury / DOJ / SEC / Commerce / Taiwan export-control investigations, Item 4 ICFR material weaknesses (FY26 PwC non-reliance), Dec 10 overseas retained-ownership leasing, and `$668.0B` off-BS commitments/guarantees.
    - Dated valuation snapshot at the `2026-12-11` pipeline price of **`$125.57`** (`risk.volatility = 53.6%`, `dividendYield = 0.77%`, `overrides.eps = $8.36`): `expectedMultiple` **`1.8882×`**, `expectedCagr` **`13.56%`** (Geo `7.72%`), `V_buy` **`$134.53`**, `V_fair` **`$173.05`**, `fullKelly` **`13.86%`**, `scaledKelly` **`6.93%`** (above the `5%` watchlist cap). Market-implied `V_buy` expectations: `p_bear* = 36.3%`, `g_base* = 4.9%`, `exitPe* = 15.5×`.
- Action:
    - **`WATCH` / 0 shares** (intentional Gate 2 `BUY` override: active NDCA grand jury / DOJ / SEC / Commerce / Taiwan export-control investigations, Nov–Dec ICFR material weaknesses, Dec 10 forced shift to overseas retained-ownership leasing, and `>52%` existing portfolio `ai_capex` cluster weight across `ANET` + `GOOG`). Registered six dated predictions in `data/analysis/NVDA.json`; next formal review **`2027-03-05`** (Q4 FY27 earnings & FY27 10-K window).
- TODO:
    - Monitor Q4 FY27 print (`>= $126.1B`), FY27 10-K ICFR remediation & restatement risk, DOJ/BIS/Taiwan export-control developments, and Dec 10 leasing accounting disclosures; evaluate adding `NVDA` to `risk_policy.json`'s `ai_capex` cluster with user approval.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties (mirrors `belief_state.open_questions`):
    - Outcomes and financial penalties/monitorships from the Board independent investigation, NDCA grand jury subpoena, SEC/DOJ/Commerce probes, and Taiwan deliveries export-control compliance review.
    - Accounting, margin, PP&E/capex, and revenue-deferral mechanics of the `2026-12-10` overseas regional-cloud retained-ownership leasing overhaul.
    - Remediation timeline for ICFR material weaknesses and whether PwC issues an unqualified FY2027 ICFR opinion with zero restatement.
    - Standalone counterparty credit quality of OpenAI (`$105B` SB Energy Ohio guarantee + indirect revenue concentration) and neocloud partners (`$32B` agreements, `$109.75B` equity book), plus cancelability of `$390B` supply commitments.
    - HSR/EU/DOJ antitrust disposition of the pending `$11.9B` Hugging Face acquisition and DOJ scrutiny of the `$17B` Groq license/acqui-hire.
    - Whether the `2026-12-10` overseas regional-cloud retained-ownership leasing overhaul forces management to revise its pre-leasing `2026-11-17` FY28 outlook (`~75% YoY` revenue growth, `72%–73%` GM).
    - Do specialist deployments increase paid NVIDIA GPU-hours after efficiency gains and routing to other chips? What return do retained GPUs earn after idle time, financing and replacement?
- Planned research:
    - Audit FY27 10-K ICFR remediation and leasing disclosures on filing (`2027-03-05` review window); cross-ticker `ai_capex` cluster (`5f35abceb`) and `ANET` `>$21B` citation audit completed `2026-12-11`.
