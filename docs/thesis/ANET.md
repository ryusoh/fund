# ANET – Investment Thesis

- **Ticker / Name**: ANET – Arista Networks
- **Date**: 2025-11-14
- **Time Horizon**: 7 years
- **Benchmark (annual)**: 6.5%
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [AI Data Center Networking](industry/ai-networking.md)

- **Model Settings**
    - Engine: fermat-pascal-v1
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/ANET.json` (`position` block, synced from holdings by `sync_configs`) and the analysis lab. Do not hand-copy numbers here.
    - Constraints: min 0%, max 25%
    - Max Kelly weight (model): see §5 — scaled Kelly is a model output, not a fixed number.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Cloud / Data Center Switching (Classic Cloud)**
      High-performance Ethernet switches and routing platforms for hyperscale and large enterprise data centers (100G/200G/400G/800G).
    - **AI Networking (Back-End Fabrics)**
      Ultra-high-bandwidth Ethernet fabrics for GPU/accelerator clusters used in AI training and inference.
    - **Campus & Enterprise Networking**
      Campus/LAN switching, Wi-Fi, and CloudVision management for enterprises (“client-to-cloud” solutions).

- Geography / customer concentration:
    - Revenue predominantly from North America and other developed markets.
    - Strong concentration in a few hyperscalers (e.g. Microsoft, Meta), each often >10% of revenue.
    - Thousands of enterprise/campus customers, still smaller share vs cloud titans.

- Business model in one sentence:
    - Sells high-performance network hardware tightly integrated with EOS software and support, monetizing initial deployments plus ongoing support/maintenance.

### 1.2 Why this is in my universe

- Thesis type:
    - Quality compounder with cyclical exposure to capex cycles, plus secular AI/cloud growth and campus/routing optionality.

- My edge / variant perception vs market:
    - View Arista as:
        - Software-levered AI infrastructure, not just a generic box vendor.
        - Key beneficiary of Ethernet winning AI fabrics over time.
        - A business where classic cloud + campus provide a cash-flow base, while AI networking is a high-convexity call option.
    - Market may:
        - Overfocus on near-term AI hype or single customers, underweight long-term EOS/platform stickiness.
        - Underestimate non-NVDA accelerator ecosystems (AMD, TPUs, custom ASICs) where Arista can be default fabric.
        - Underprice execution and cyclicality risk in position sizing.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document**:

- `data/analysis/ANET.json` and the analysis lab carry the current numbers:
    - `market` block (price, EPS, P/E, forward P/E, EV/EBITDA, market cap, 52-week range) — auto-refreshed by `sync_configs` from the realtime data pipeline.
    - `risk.volatility` — auto-refreshed from historical prices.
    - `derived` block (expectedCagr, expectedMultiple) — auto-recomputed by `sync_configs` from scenarios + market data using the lab.js engine formula.
- Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries, where they are historical records of what was known at the time.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **EOS (Extensible Operating System)**
      Single, modular network OS across all platforms; reliable, programmable, loved by operators.
    - **Cloud Titan relationships**
      Deep co-design with hyperscalers on architectures, features, and roadmaps; design-in status on new fabrics.
    - **High-end segment focus & first-mover on speeds**
      Early on 100G/400G/800G+; large share of fast ports in DC → default choice for demanding workloads.
    - **Merchant-silicon leverage**
      Broadcom alignment: fast time-to-market and scale while focusing differentiation on EOS and system design.
    - **Operational excellence**
      Lean org, high revenue and profit per employee, strong execution record.

- Moat durability:
    - EOS + tooling (CloudVision, telemetry, automation) creates switching costs via scripts, playbooks, and culture.
    - Hyperscaler relationships are multi-year and operationally risky to unwind.
    - Moat could erode if:
        - White-box + open NOS (SONiC, FBOSS) become good enough at hyperscale.
        - Hyperscalers fully vertically integrate networking.
        - NVDA or others succeed with tightly bundled “AI factory” stacks that displace merchant-silicon + EOS.

### 2.2 Unit economics & returns

- Unit / contract economics (conceptual):
    - High ASP switches with mid-60s gross margins; very high incremental margin once EOS is built.
    - Support and software subscriptions are high-margin recurring revenue.
    - Capex intensity is low; fabless, outsourced manufacturing.

- Returns on capital:
    - Very high ROIC: minimal physical assets, strong margins, low working capital.
    - Cash pile plus buybacks → capital-light compounding.

- Cyclicality:
    - Revenue sensitive to cloud capex cycles and upgrade transitions (100→400→800G, AI islands).
    - Less tied to consumer macro; more to enterprise/cloud IT budgets and AI phases.
    - Risk of multi-quarter digestion periods after big build-outs.

### 2.3 Management & capital allocation

- Management quality:
    - CEO Jayshree Ullal and founding team are highly respected in networking.
    - Conservative external guidance, strong history of hitting/raising numbers.
    - Culture: engineering-driven, focused, non-bureaucratic.

- Capital allocation:
    - No debt; large net cash.
    - Uses cash for R&D, tuck-in M&A (campus/SD-WAN/security — incl. the `~$300M` VeloCloud SD-WAN carve-out from Broadcom closed `2025-07-01`), and share buybacks.
    - No dividend so far.

- Alignment:
    - Significant insider ownership, long-tenured leadership.
    - Tendency to under-promise and over-deliver.

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - AI cluster build-outs → demand for 400G/800G/1.6T Ethernet fabrics.
    - Ongoing cloud DC upgrades for non-AI workloads.
    - Campus wins in large enterprises, universities, healthcare, etc.

- Price / mix:
    - Shift toward higher-speed ports and AI-optimized platforms.
    - Higher software and services mix (CloudVision, telemetry, automation).

- Margin drivers:
    - Premium pricing based on performance and reliability.
    - Scale in R&D and support vs opex growth.
    - Mix of AI + software vs lower-margin campus or highly competitive deals.

- Balance sheet:
    - Growing cash, ongoing buybacks.
    - No leverage risk; room for opportunistic deployment.

- Optionality:
    - Default AI Ethernet fabric for non-NVDA accelerators.
    - Expansion in routing, SD-WAN, security, observability.
    - More software/subscription revenue on top of EOS footprint.

### 3.2 Risk map and thesis killers

- Structural risks:
    - OCP/white-box + SONiC/FBOSS displace branded switches at hyperscale.
    - NVDA Spectrum-X bundling (GPUs + DPUs + switches) crowds out Arista.
    - AI capex cannibalizes classic DC and campus networking budgets more than expected.
    - Export controls or policy shocks impacting key customers.

- Financial risks:
    - Sharp slowdown in hyperscaler capex → multi-year stagnation.
    - Gross margin compression from price competition vs Cisco/NVDA/ODMs.
    - Buybacks concentrated at peak multiples.

- Governance / headline risks:
    - Key-man risk (Jayshree or core founders).
    - Major EOS bug/outage causing widespread downtime at a top customer.
    - Customer concentration incidents (loss or scaling back of a top-2 account).

- Explicit thesis-kill triggers:
    - Clear evidence that major hyperscalers standardize on NVDA/ODMs or in-house switches for new AI fabrics.
    - Sustained YoY revenue growth < mid-single digits with no credible new drivers.
    - Gross margin structurally in high-50s, with no path back.
    - Data showing Ethernet losing share to alternatives for AI.

---

## 4. Scenario Design – Fermat–Pascal Three States

This section documents how the JSON `scenarios` block maps to the thesis and why.

### 4.1 Shared baseline assumptions

- Starting EPS: forward-normalized EPS for 2025 (from market data).
- Starting PE: current price / forward EPS.
- Time horizon: 7 years.
- Balance sheet / share count:
    - Net cash, no debt.
    - Diluted shares approximately flat in bull/base: buybacks at most offset SBC until repurchases resume (zero in 9M 2026; Q4 diluted-share guide 1.280B).
    - No equity issuance assumed.

- Macro / regime assumptions:
    - Interest rates roughly stable vs today.
    - Global AI/data-center capex grows, with normal cycles.
    - No long-lasting global recession that permanently derails cloud/AI demand.

- Macro vs company layer:
    - Macro: AI infra capex grows high-teens to mid-20s % for several years, then slows; general DC/campus mid-single to low-double digits.
    - Company: Arista keeps up with silicon roadmaps, maintains top-tier status with cloud titans, executes competently in campus.

---

### 4.2 Bull Case – “AI Ethernet Champion”

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.24 (2-stage: `nearTermCagr` `0.42` × `2.0y` → `0.24` fade on `7y` horizon)
    - `valuation.exitPe`: 45

#### 4.2.1 Narrative (world description)

- Ethernet becomes the default fabric for AI clusters.
- Arista becomes the leading AI Ethernet vendor; AI networking is a very large share of revenue.
- Cloud titans keep Arista as primary vendor for AI clusters; non-NVDA accelerators pair with Arista by default.
- Classic DC networking grows well as digestion ends and Arista gains more share from Cisco.
- Campus adoption accelerates; Arista becomes clear #2 in campus/enterprise switching.
- Margins stay close to best-in-class, with some upside from more software.

#### 4.2.2 Key assumptions

- Revenue / volume:
    - AI networking TAM in 2030 ~60–70B; Arista share ~30%+ → ~15–21B AI networking revenue.
    - Classic DC revenues grow high-teens %.
    - Campus grows 25–30% CAGR, reaching multi-billion scale.

- Margin structure:
    - Gross margin mid-60s to high-60s.
    - Operating margin mid-40s.

- Capital allocation:
    - Strong, steady buybacks funded by high FCF.
    - Only small, focused acquisitions.

- Optionality realized:
    - Arista as de facto AI Ethernet standard.
    - CloudVision/EOS subscriptions more meaningful.

#### 4.2.3 Why these numbers are reasonable

- AI build-out and networking intensity are very large.
- Arista is already winning fast-port and AI share.
- Campus is a big market; single-digit share is enough for multi-billion revenue.
- Combined, revenue and margin assumptions support a 24% Stage-2 EPS CAGR after 42% near-term growth (matching the JSON bull scenario).

#### 4.2.4 Evidence & supporting material (Bull)

- Company:
    - Upward revisions to AI revenue expectations.
    - High-share AI design wins and strong commentary in calls and investor days.
    - Launch of R4 family (7020R4/7280R4/7700R4/7800R4) with Jericho 3-AI/3+ and HyperPort-capable 7800R4 modular chassis, explicitly targeting large AI clusters and scale-across DC/region networking (Arista press + The Next Platform coverage, Nov 2025).
- Industry / macro:
    - DC/AI Ethernet TAM forecasts with strong growth.
    - Trend of AI clusters moving from InfiniBand toward Ethernet.
    - Growing ecosystem focus on Ethernet-based “scale-up” and “scale-across” fabrics (e.g., large two-tier Clos topologies) for 50k–100k+ GPU/XPUs clusters and cross-datacenter AI complexes.
- Links / files:
    - `data/analysis/ANET.evidence.jsonl`

---

### 4.3 Base Case – “Strong but Shared AI Winner”

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.15 (2-stage: `nearTermCagr` `0.33` × `2.0y` → `0.15` fade on `7y` horizon; hits `$10.44` FY2031 driver target at Y5)
    - `valuation.exitPe`: 30

#### 4.3.1 Narrative (world description)

- AI networking is big and growing; share is split among Arista, NVDA, Cisco, ODMs.
- Arista remains a top-tier player with solid share, but not a monopoly.
- Classic DC grows modestly as cloud expands through cycles.
- Campus grows nicely from a small base; Arista is important but not dominant.
- Margins normalize slightly below peak but still strong.

#### 4.3.2 Key assumptions

- Revenue / volume:
    - AI networking TAM in 2030 ~40–50B; Arista share ~20% → ~8–10B AI revenue.
    - Classic DC revenue grows ~10–12% CAGR.
    - Campus grows ~15% CAGR; routing/adjacencies add incremental revenue.

- Margin structure:
    - Gross margin ~62–64%.
    - Operating margin low- to mid-40s.

- Capital allocation:
    - Buybacks + R&D.
    - Occasional small acquisitions.

#### 4.3.2a Driver-based revenue build (Option A FY2031 re-anchor, 2026-12-22)

Machine-readable version lives in `data/analysis/ANET.json` base-scenario `drivers`
(survives nightly sync per WO-4a). FY2026 → FY2031 (`horizonYears: 5.0`), six legs
incorporating modest guidance-sandbag adjustments, scale-across DCI, probability-weighted
ESUN/XPO scale-up, and campus/cybersecurity refresh:

| Driver                                 | Formula               | Inputs           | FY2031 value | Source                                                                                                    |
| -------------------------------------- | --------------------- | ---------------- | ------------ | --------------------------------------------------------------------------------------------------------- |
| AI fabrics — scale-out (EtherLink)     | Adj FY27 base × 1.12⁴ | $5.0B × 1.12⁴    | **$7.9B**    | +7.1% vs ~$4.67B (2/3 of ~$7B FY27 AI guide); Spectrum-X/ODM ceiling post-2027                            |
| AI fabrics — scale-across DCI (7800R4) | Adj FY27 base × 1.18⁴ | $2.6B × 1.18⁴    | **$5.0B**    | +11.4% vs ~$2.33B (1/3 of ~$7B; combined $7.60B = +8.6% vs guide); $15–20B 2030 TAM                       |
| AI fabrics — ESUN scale-up & XPO       | 2031 TAM × share      | $50B × 6%        | **$3.0B**    | Probability-weighted/margin-haircutted 2028–2031 ESUN (`SU-144`) + XPO ramp; larger upside kept in Bull   |
| Core DC front-end + routing            | FY26 residual × 1.11⁵ | $6.7866B × 1.11⁵ | **$11.4B**   | FY26 residual: ~$13.3B fourth-raised guide − $3.5B AI − $1.25B campus − $1.7634B service estimate         |
| Campus, Wi-Fi, SD-WAN & cybersecurity  | Adj FY27 goal × 1.16⁴ | $2.1B × 1.16⁴    | **$3.8B**    | FY2027 ~$2B campus target (+5% sandbag) + VeloCloud SD-WAN & cybersecurity refresh (`AGNI`/`Awake`/`MSS`) |
| Services (PCS + CloudVision)           | FY26 estimate × 1.16⁵ | $1.7634B × 1.16⁵ | **$3.7B**    | 9M'26 actual $1,295.8M + flat-Q4 assumption $467.6M (Q3 SEC Ex-99.1); tracks faster installed-base growth |

- **Derived**: revenue **$34.850B** (FY2031) × net margin **38.5%** ÷ **1,285M** diluted shares = **EPS ~$10.44**.
- **Reconciliation**: Matches the Base 2-stage path (`33.0% × 2y → 15.0%` fade) at `horizonYears = 5.0` (`$10.33` checkpoint, `+1.1%` drift at `$3.84` EPS; FY+1 Street `$6.07` vs Base Y2 `$6.79`, `-10.7%` — `SCENARIO_CONSENSUS_GAP: PASS`).
- **Falsification drivers** (registered as dated predictions, swept by `prediction_sweeper.py`): `anet-ai-fabrics-fy26` (≥$3.5B), `anet-campus-fy26` (≥$1.25B), `anet-fy26-revenue-guide` (≥$12.6B), `anet-third-10pct-customer-fy26`, `anet-fy27-revenue-guide` (≥$18.5B), `anet-fy27-ai-fabrics` (≥$7B), `anet-fy27-campus` (≥$2B), `anet-fy26-sbc-fcf-conversion` (≥80% SBC-adjusted FCF / GAAP NI), and `anet-esun-scaleup-pilots-2027`.
- **Scale-up Ethernet (ESUN / XPO):** Base carries only a modest, probability-weighted **$3.0B** FY2031 leg (~6% of a `$50B+` switch TAM) reflecting 2028–2031 production ramp via `Etherlink SU-144`and the Arista-led XPO MSA; outsized share or margin capture remains in **Bull** until H2 2027 pilots convert (`anet-esun-scaleup-pilots-2027`).
- **Network security (`AGNI`, `Awake NDR`, `MSS`, `VeloCloud` SD-WAN)** stays embedded in `campus-security` + `service` (no standalone security revenue disclosure; acts as moat/refresh catalyst against Cisco/HPE, with post-Broadcom VeloCloud MSP contract integration as a watch item).

#### 4.3.3 Why these numbers are reasonable

- Anchored to verified operating history: pre-AI FY2016–FY2022 XBRL CAGR was **25.4% rev / 39.4% NI**, and FY2023–FY2026E initial revenue guides beat by **+7.0% to +18.4%**.
- Matches a balanced “shared AI winner” path: modest sandbagging credit near term, scale-across compounding faster than scale-out, small probability-weighted ESUN/XPO ramp, and campus/cybersecurity refresh.
- Yields **33.0% near-term** fading to **15.0% Stage-2 EPS CAGR** (matching the JSON base scenario and **`30.0x` exit P/E**, inside the H-model **`20.8x–34.7x`** band at verified ~95% owner-FCF conversion, below the 10-year `~37–41x` historical median).

#### 4.3.4 Evidence & supporting material (Base)

- Company:
    - Current guidance and revenue mix.
    - AI and campus targets.
- Industry / macro:
    - DC/AI networking forecasts with multiple strong vendors.
- Links / files:
    - `data/analysis/ANET.evidence.jsonl`

---

### 4.4 Bear Case – “Capex Hangover & Competition Bite”

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: 0.03
    - `valuation.exitPe`: 18

#### 4.4.1 Narrative (world description)

- Hyperscaler capex slows sharply after an AI boom; multi-year digestion.
- NVDA Spectrum-X, white-box switches, and in-house designs take meaningful share in AI and classic DC.
- Campus penetration disappoints.
- Arista is still profitable but looks more like a mature cyclical.

#### 4.4.2 Key assumptions

- Revenue / volume:
    - AI networking TAM grows, but Arista’s share stagnates or declines into low/mid-teens.
    - Classic DC revenues are flat to low-single-digit growth, with occasional declines.
    - Campus remains sub-scale.

- Margin structure:
    - Gross margin high-50s to about 60%.
    - Operating margin mid-30s.

- Capital allocation:
    - Slower buybacks; focus on preserving cash and R&D.

#### 4.4.3 Why these numbers are reasonable

- Networking history includes long capex hangovers and price wars.
- Customer concentration makes share loss from a few large decisions hurt.
- EPS CAGR around 3% (matching the JSON bear scenario) reflects sluggish revenue and margin compression in a cyclical digestion.

#### 4.4.4 Evidence & supporting material (Bear)

- Company:
    - Signals of weaker bookings, price pressure, or share loss.
- Industry / macro:
    - Rapid NVDA/ODM share gains, DC capex slowdown.
- Links / files:
    - `data/analysis/ANET.evidence.jsonl`
    - §8.1 below (archived 2026-10-28 red-team pass and 2026-11-04 Q3 reconciliation)
    - `docs/research/tickers/anet-deep-research-2026-10.md`
    - `docs/research/tickers/anet-q3-2026-deep-research.md`

#### 4.4.5 Tail risks beyond modeled Bear

- Major EOS security or stability event requiring recalls or mass replacements.
- Regulatory or geopolitical events that disrupt manufacturing or customer operations.
- Structural shift to alternative fabrics that make Ethernet less relevant for AI.

---

## 5. Quantitative Summary & Model Check

- Expected annualized return (CAGR): live value in `derived.expectedCagr` (`data/analysis/ANET.json`, auto-recomputed by `sync_configs` from refreshed price, EPS and scenario parameters).
- Expected exit multiple: ~30.0x probability-weighted across 45x / 30x / 18x (a function of scenario parameters only — does not drift with price; the 7-year expected price multiple lives in `derived.expectedMultiple`)
- Fair value range today: ~100–130 USD per share (historical thesis band; live `V_buy` / `V_fair` are computed dynamically by the engine in `belief_gap.py` and the analysis lab)

- Kelly outputs:
    - Full Kelly weight: live value in `derived.kelly.fullKelly`.
    - Scaled Kelly weight (× kellyScale = 0.35): live value in `derived.kelly.scaledKelly`.

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5%
- Target (hurdle) CAGR: 12%

- Commentary:
    - Compare the live `derived.expectedCagr` against the 6.5% benchmark and 12% hurdle after every market-data refresh; do not carry a pre-earnings expected return forward after new actuals.
    - Upside depends on some combination of: (a) the bull outcome (“AI Ethernet champion”) being realised or getting repriced sooner, and/or (b) the market sustaining a structurally higher exit multiple than the probability-weighted ~30.0x we are using here.
    - Downside in the bear case remains meaningful (slower growth plus multiple compression toward ~18x); going materially above live scaled-Kelly sizing is a discretionary conviction call rather than what the math alone recommends.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 2–4% of portfolio (around the recent scaled-Kelly range).
    - Discretionary risk cap: 10–15% (well above the model).
    - Hard constraint: 25% (`position.constraints.maxWeight` in the JSON; `core_compounder` tier + `10%` single-name bear NAV-loss budget).
    - Model-justified max: live `derived.kelly.scaledKelly`, not a fixed percentage.

- Entry / add rules:
    - Add or overweight when:
        - Expected 5-year CAGR ≥ 12–15%.
        - Price trades well below base-case fair value (e.g., < ~100) without thesis-kill evidence.
        - New information shifts probability toward Bull (big AI wins, Ethernet wins vs NVDA/IB).

- Trim / exit rules:
    - Trim when:
        - Expected 5-year CAGR drops near/below benchmark due to price run-up.
        - Price trades far above bull-case value without fundamentals catching up.
        - Position drifts above risk cap (15%).
    - Exit or major downsize when:
        - Thesis-kill triggers: structural share loss, margin collapse, structural AI/Ethernet disappointments.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Large-cap, ample daily volume.
    - Easy to move several % of portfolio with low market impact.

- Execution notes:
    - Stagger entries across volatility events (earnings, macro).
    - Use pullbacks during AI/tech sentiment scares to add, if thesis intact.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - AI networking revenue and growth.
    - Port mix (100G vs 400G vs 800G+).
    - Campus and enterprise revenue growth, notable logos.
    - Customer concentration (MSFT/META share).

- Financials:
    - Revenue growth by segment where disclosed.
    - Gross and operating margin trends.
    - FCF and cash balance.
    - R&D and S&M as % of revenue.

- Qualitative:
    - Cloud titan commentary on networking architectures.
    - NVDA, Cisco, ODM announcements on AI networking.
    - EOS/CloudVision feature roadmap, routing/SD-WAN/security expansions.
    - Management and board changes, capital allocation moves.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - AI networking beat-and-raise pattern.
    - Large AI fabric wins, especially with non-NVDA accelerators.
    - Evidence of Ethernet clearly beating InfiniBand for large clusters.
    - Campus growth >25–30% with marquee deployments.

- Signals toward Bear:
    - Material slowdown in hyperscaler orders.
    - NVDA/ODM share growing faster than Arista’s in AI/DC switching.
    - Step-down and persistence in gross margin.
    - Clear hyperscaler pivot to in-house or white-box.

- Signals we remain in Base:
    - Arista hitting guidance with moderate beats.
    - Healthy but not explosive AI share; active but not dominant competition.
    - Double-digit but not hyper growth in campus.
    - Margins stable within a narrow range.

---

## 8. Evidence Log & Updates

Append-only log of new information and how it affects Bull/Base/Bear.
Machine-readable records: `data/analysis/ANET.evidence.jsonl`.

### 8.1 Consolidated bear evidence (folded from retired `ANET-bear-evidence.md`)

- **2026-10-28 – First red-team pass** (source: `docs/research/tickers/anet-deep-research-2026-10.md`, multi-agent red-team subagent + independent confirm pass, 12/12 claims verified; ranked by thesis-killing potential):
    1. **Position sizing vs. own model:** Expected CAGR ~8.0% vs 12% hurdle; fair value $100–130 vs price ~$177; scaled Kelly ~3% vs ~26% actual weight (~9–13× model-justified size). October drawdown (−18% from 2026-10-09 high of $216.74, below 50-day average) attributed to AI-infrastructure-financing fears (risk carried at 0.1 the week before). Falsifier: Q3 print (2026-11-03) below ~$3.3B guide or GAAP GM below 62% (`anet-q3-fy26-print` / `anet-fy26-gm-guide`).
    2. **Spectrum-X IS Ethernet:** NVIDIA Spectrum-X Ethernet grew 2.6× YoY (CFO Kress, NVDA Q2 FY27 call, 2026-08-26, primary transcript). NVIDIA networking was ~$31B in FY2026 (>3× Arista's total revenue; Ethernet alone >$10B annualized as of Nov 2025). NVLink Fusion opened to third-party XPUs (incl. AWS Trainium); Meta/Microsoft/Oracle named as Spectrum-X adopters. Falsifier: Dell'Oro/IDC 2026 share showing Spectrum-X ahead of EtherLink in AI back-end builds; a named neocloud standardizing end-to-end on Spectrum-X.
    3. **Live margin erosion:** GAAP GM 62.9% in Q2'26 vs 65.2% YoY (non-GAAP 63.4% vs 65.6%) on large-customer discount mix; FY guide 62–64% includes memory/silicon cost inflation (10-Q escalated supply-risk language from memory-only to memory and silicon with pass-through timing mismatches). Driver build holds 39% net margin flat to 2030. Steelman: non-GAAP op-margin target was raised to 48–49% (opex leverage offsetting GM pressure so far).
    4. **Rising concentration with exit ramps:** Top-2 = 42% of FY2025 revenue, up from 35% (`anet-top2-cust-conc-fy25` resolved FALSE). Meta extended Broadcom custom silicon through 2029 (multi-GW); Microsoft SONiC added 800GbE; white-box growing ~18.5% CAGR (Quanta/Celestica ToR). Steelman: concentration rose because anchors grew fastest; custom accelerators still need merchant-silicon Ethernet fabrics. Falsifier: FY2026 10-K top-2 ≥45% or no third ≥10% customer (`anet-third-10pct-customer-fy26`).
    5. **Acceptance clauses + 3× purchase commitments (bullwhip):** Product deferrals +$600M QoQ on customer acceptance clauses; ~$9.7B purchase commitments (~3× YoY, memory secured into 2027). The $12.6B guide is a supply-delivery forecast, not booked demand. Falsifier: deferred-revenue growth stalls/reverses while inventory/commitments climb; acceptance-timing miss.
    6. **Unaudited AI IR constructs:** Arista never discloses AI revenue in SEC filings; the ≥$3.5B AI-fabrics goal exists only in earnings calls. $45B 2030 TAM is secondary-sourced; $15–20B scale-across TAM is management's figure. Falsifier: FY2026 call reports AI fabrics <$3.5B or drops the goal (`anet-ai-fabrics-fy26`).
    7. **Credit-financed AI capex cycle:** AI-related debt issuance forecast to roughly double to ~$570B in 2026; OpenAI credit deterioration and capex-freeze signals hit Oracle hard in 2026. At ~35× forward earnings with 42% two-customer concentration and $9.7B locked supply, Arista is high-beta to AI credit. Falsifier: any top-4 hyperscaler guides 2027 capex flat/down (Jan–Feb 2027 calls) or widening neocloud credit spreads; kills bear if all four guide double-digit 2027 capex growth with named Ethernet expansions.
- **2026-11-04 – Q3 FY2026 reconciliation** (source: `docs/research/tickers/anet-q3-2026-deep-research.md`, SEC Exhibit 99.1, official decks/webcast captions, independent confirm pass):
    - **Near-term bear branch failed:** Revenue $3,657.6M beat ~$3.3B guide by 10.8%; GAAP/non-GAAP GM 63.6%/64.0%; FY2026 guide ~$13.3B, FY2027 opened at ~$18.5B (`anet-q3-fy26-print` resolved TRUE).
    - **Bullwhip watch triggered, bear not confirmed:** Inventory +26.6% QoQ to $3,209.8M and purchase commitments +17.5% to $11.4B while deferred revenue slipped 0.4% to $6,839.5M (still +27.3% vs FY2025 year-end; no acceptance miss).
    - **Margin pressure persists:** GM recovered sequentially but remained down YoY (Q3'25 GAAP/non-GAAP 64.6%/65.2%); FY2027 non-GAAP GM guide stays 62–64%.
    - **Concentration unresolved:** Management expects 3–4 10% customers conditional on shipments through Dec 31; wait for FY2026 10-K.
    - **AI evidence strengthened without proving share:** FY2027 targets ~$7B AI fabrics and ~$2B campus; scale-up has no material FY2027 revenue (2028+); independent EtherLink vs Spectrum-X share evidence remains absent.
    - **Capital-return assumption falsified:** Zero 9M repurchases; replaced 1–2%/yr share shrink with approximately flat diluted shares.
    - **Scenario response:** Retained 0.35/0.50/0.15 at the time; escalate bear toward 0.25 only on another product-deferral decline plus rising inventory/commitments, acceptance miss/reserve, FY2027 guide cut, or confirmed hyperscaler share loss.
- **Process notes (as of 2026-10-28):** The former `ANET-bear-evidence.md` was an empty stub until 2026-10-28 (predating red-team review, 0.10 bear weight was an assertion rather than evidence-weighted); prediction track record at that time was 0-for-2 resolved, both bear-direction.

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-22 – Clean-sheet re-underwrite (Option A): 6-leg FY2031 drivers, `45x / 30x / 18x` exit P/Es, TTM FCF fix (`FAIR`, `10.05%` E[CAGR])

- What happened:
    - Executed the revised **Option A** clean-sheet re-underwrite (`"reanchor": true`), integrating verified pre-AI growth (`25.4%` rev / `39.4%` NI CAGR FY2016–FY2022; `25.9% / 38.8%` FY2016–FY2025), Jayshree Ullal's 4-year initial-guidance sandbagging track record (`FY23 +7.0%`, `FY24 +7.7%`, `FY25 +10.9%`, `FY26E +18.4%` rev beats), 10-year trailing P/E history (`~37–41x` median, `~27.6x` 2022 bear average), and the pipeline XBRL `q_fcf` period-mismatch fix (`xbrl_fundamentals.py` + `belief_gap.py`).
    - Direct SEC reconciliation from the [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000013/anet-20251231.htm) (`s_0012`) and [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) (`s_0002`, `s_0002_c17`, `s_0003_c06`; confirm pass **80%**): **TTM Q3'26 OCF `$5,239.3M`**, **CapEx `$221.9M`**, **FCF `$5,017.4M`** (**`105.6%`** of NI, **`$3.93/sh`**), **SBC `$512.5M`**, **SBC-adjusted FCF `$4,504.9M`** (**`$3.53/sh`**, **`94.8%`** of NI).
    - Rebuilt Base `drivers` to a 6-leg **FY2031** model (`horizonYears: 5.0`, §4.3.2a): `ai-scale-out` (`$7.87B`), `ai-scale-across` (`$5.04B`), `ai-scale-up-xpo` (`$3.00B`), `classic-dc` (`$11.44B`), `campus-security` (`$3.80B`), and `service` (`$3.70B`) = **`$34.850B`** revenue × **38.5%** net margin ÷ **1,285M** shares = **`$10.44` EPS**.
    - Refreshed synced valuation at static **$230.655** (vendor EPS **$3.84**, vol **60.2%**, horizon **7y**): **FAIR**, **E[CAGR] `10.05%`** (**Geo `5.34%`**), **`V_buy` `$204.00`**, **`V_fair` `$290.21`**, **Rec wt `1.7%` (`0.35×K` `1.7%`)**, Prior Sensitivity **E[CAGR] `7.7%–12.7%` / `0.35×K` `0.0%–5.0%`**, FY+1 `$6.07` counterfactual **`17.5%` / `0.35×K` `7.8%`**. On refreshed intraday **`market.price = $223.10`** (`P/E 58.1x`), `derived` reads **E[CAGR] `10.58%` / `0.35×K` `2.1%`**, and **`CAP_POLICY_DRIFT`** reads **`15.5%`** Bear NAV hit (`25% × -61.9%`; `15.8%` at `$230.66`) vs `10% + 2%`. **`TERMINAL_PEG_CONSISTENCY` PASS** (Base `30.0x` / PEG `2.00` vs H-model `27.8x` [`20.8x–34.7x`], `q_fcf = 95%`), **`SCENARIO_CONSENSUS_GAP` PASS** (Y2 `$6.79` vs Street `$6.07`, `-10.7%`), **`DRIVER_EPS_DRIFT` PASS** (`+1.1%`), and **`BEAR_FLOOR_OPTIMISM` PASS**. **`CAP_BREACH`** persists (**`31.1%`** vs `25% + 2.5%`).
- Impact on scenarios:
    - Probabilities unchanged at **`0.20 / 0.55 / 0.25`** (`thesis_intact_probability` **`0.80`**). Re-anchored growth and exit P/Es: **Bull `42%×2y→24%` / `45x`**, **Base `33%×2y→15%` / `30x`**, **Bear `3%` / `18x`**; weighted exit P/E **`30.0x`**. Added binary falsifier `anet-fy26-sbc-fcf-conversion` (`≥80%` SBC-adjusted FCF/NI in FY26 10-K) and linked `anet-esun-scaleup-pilots-2027` in `drivers.falsifiers`. `EXIT_PE_ANCHOR_DRIFT` remains an accepted warning (`Bull 45x` vs 105-week AI-boom `P25 47.2x`).
- Action:
    - **TRIM (governance recommendation logged, `shares_changed: 0`, pending user execution).** Human-owned `maxWeight` (`25%`) and `risk_policy.json` remain untouched; `CAP_POLICY_DRIFT` requires user sign-off. Scheduled review remains **2027-02-15**.

#### 2026-12-22 – FEP belief-gap audit: FAIR on 7y, CAP_BREACH persists (`31.1%` vs `0.0%` `0.35×K`)

- What happened:
    - Scoped `sync_configs` refreshed ANET to **$230.67** (`data/fund_data.json` **$230.655**), vendor TTM EPS **$3.84**, and realized volatility **60.2%**. On the current **7y** horizon, `belief_gap` reports **FAIR** but below the 12% hurdle: **E[CAGR] 7.48%**, **Geo 3.15%**, **V_buy $172.87**, **V_fair $245.93**, **Rec wt 0.0%**, **`0.35×K` 0.0%**. Horizon sensitivity is **-2.3% / 4.2% / 10.4%** at **3y / 5y / 10y**. The position remains **31.1%**, breaching the human-owned **25% + 2.5%** band; `risk_alerts` also flags **`CAP_POLICY_DRIFT`** because even the 25% cap permits a **13.3% Bear NAV hit** versus the **10% + 2%** budget. Joint BRB (capped) assigns **0.0% ANET**, and the `ai_capex` cluster is **56.1%**.
    - **EPS-basis counterfactuals at $230.655:** SEC TTM GAAP **$3.73** → **7.03% E[CAGR] / 0.0% `0.35×K`**; TTM Non-GAAP **$3.91** → **7.76% / 0.0%**; FY2026E **$4.38** → **9.52% / 1.3%**; FY2027E **$6.07** → **BUY, 14.73% / 5.6%**, but this double-counts roughly one year of growth and trips **`FCF_EPS_DIVERGENCE`** at **43%** SBC-adjusted FCF/EPS. Even the last, deliberately generous basis leaves a **+25.5pp** sizing gap. At the 12% `V_buy` hurdle, the market requires **`p_bear* -10.0%`** (versus 25%), **`g_base* 22.7%`** (versus the 8.8% fade), or **`exitPe* 58.2x`** (versus 32x); **`Δg_kelly* +32.6%/yr`**. Prior Sensitivity scaled Kelly is only **0.0%–2.3%**.
    - **Hygiene triage:** `DRIVER_SCENARIO_DRIFT` (**+18.4%**) compares 7y scenario terminal EPS **$8.87** against fixed FY2030 driver EPS **$7.49**; at the declared `drivers.horizonYears = 5`, the scenario checkpoint is **$7.49**, matching the driver build. `SCENARIO_CONSENSUS_GAP` compares FY+1 Street **$6.07** with Base Y2 **$5.81** (**+4.4%**, Street above Base Y2), while checkpoint labels map Y1 to **FY2027 $4.72** and Y2 to **FY2028 $5.81**—the dollar gap is modest, while the one-year timing lag is real. The implied **~7.9% Y3–7 fade** is intentional and reconciles to post-2027 driver normalization: AI fabrics **$7B → $9B** (**~8.74% CAGR**), campus **3.2%**, classic DC **11%**, and services **15%**.
    - **Terminal-multiple warning retained, not hidden:** `parameter_proposals` suggested probabilities **18%/55%/27%** and exit P/Es **34.7x/23.1x/14.4x**, which would cut E[CAGR] to **1.9%**. Rejected a mechanical re-underwrite with no new primary evidence. **`TERMINAL_PEG_CONSISTENCY` remains open:** Base **32x / PEG 3.62** exceeds the H-model **14.2x / 10.7x–17.8x** band at **q_fcf 68%**. Strong profitability and net cash argue against a blanket one-day reset; working-capital intensity and SBC remain explicit quality-of-earnings risks.
    - **Primary-source check:** No new ANET 10-K, 10-Q, or 8-K was ingested. Re-review of the [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) reconfirmed 9M diluted EPS **$2.98**, RPO **$8.6B** with **~91%** due within two years, and inventory **$3,209.8M** including **$874.3M** evaluation stock (adapter confirm **80%**). These are previously logged demand-visibility and bullwhip mechanisms, not new scenario evidence.
- Impact on scenarios:
    - **Bull / Base / Bear probabilities `0.20 / 0.55 / 0.25`, two-stage growth assumptions, exit P/Es `48x / 32x / 20x`, Base drivers, and `thesis_intact_probability` `0.80` unchanged.** Street's **38.6%** FY+1 growth is accepted as a plausible near-term Bull/high-end path, not promoted into Base after a one-day price move and no new filing. Gap regime remains **Unanchored Sizing Drift**.
- Action:
    - **TRIM (governance recommendation logged, `shares_changed: 0`, pending user execution).** The 7y view is only FAIR and below the 12% hurdle; defensible EPS bases support **0.0%–1.3%** scaled Kelly, and even rolled FY2027E supports only **5.6%** versus **31.1%** held. Human-owned `maxWeight` remains untouched; `CAP_POLICY_DRIFT` still requires user sign-off. Scheduled review remains **2027-02-15**.

#### 2026-12-21 – FEP belief-gap audit: OVERVALUED + CAP_BREACH (`30.9%` vs `0.0%` ½K), Unanchored Sizing Drift

- What happened:
    - Ran `/thesis-update ANET gap` (`belief_gap --ticker ANET`, `risk_alerts`, `portfolio_kelly`) at **$226.20** (`data/fund_data.json`; Friday `sync_configs` **$219.67** on `2026-12-18`), following a `+15.88%` (`+2.05σ`) weekly jump (`2026-12-07 → 2026-12-14`) alongside `CBRS` (`+34.4%`), `AEHR` (`+22.9%`), and `CLS` (`+18.3%`).
    - **Zone & Sizing:** `OVERVALUED` (`E[CAGR] 3.23%`, `Geo -0.14%`, `V_buy $150.44`, `V_fair $193.51`, `Rec wt 0.0%`, `½K 0.0%`) at **30.9%** weight — tripping **`CAP_BREACH`** (`> 25.0% + 2.5%`), **`CAP_POLICY_DRIFT`** (even the `25%` human-owned cap implies `14.2%–14.5%` bear NAV hit at `-56.7%` to `-57.9%` vs `$95.21` bear terminal, breaching `risk_policy.json` `10% + 2%`; max weight `≤ 17.3%–20.7%` at `$226.20`), and **`JOURNAL_ACTION_CONFLICT`** (`HOLD` vs `+30.9%` sizing gap). Portfolio `ai_capex` cluster stands at **55.8%** (near `60%` warn cap; `-33.9%` vs Base in `ai_capex_bust`), and Joint BRB (capped) allocates **0.0% ANET / 15.0% NVDA / 30.0% VT / 35.5% CASH**.
    - **Step 0 hygiene triage & 4-quarter SEC operating-EPS bridge:**
        - `FWD_EPS_DIVERGENCE` (`$6.07` vs `$3.73`, `+62.6%`): Q3 10-Q Note 6 (`s_0002_c18`) confirms TTM GAAP diluted EPS **$3.73** (`Q4'25 $0.75 + 9M'26 $2.98`); MD&A (`s_0003_c04`) confirms 9M'26 `Other` income jumped to **$144.1M** (`$135.8M` Q3) from strategic-investment gains (`~$0.09/sh` after-tax at `19.1%` ETR → **operating GAAP EPS `~$3.64`**). Counterfactuals at `$226.20`: TTM Non-GAAP `$3.91` (`RICH`, `4.20%`, `½K 0.0%`), FY2026E `$4.38` (`FAIR`, `6.60%`, `½K 0.0%`), FY2027E `forwardEps` `$6.07` (`BUY`, `13.79%`, `½K 8.0%` — rejected: double-counts `~13m` growth and trips `FCF_EPS_DIVERGENCE` at `43%` SBC-adj FCF/EPS).
        - `STREET_REVISION_SHIFT` (`FY+1 +17.5% 90d, 28↑/0↓ 30d`): Reflects Q3'26 print repricing (`~$18.5B` FY27 guide), not new Dec 2026 revisions (`FY+1 30d = +0.48%`, `FY0 30d = -0.01%`).
        - **Implied market expectations** (on `$3.73` GAAP vs `20/55/25`, `25/15/5%`, `48/32/20x`): `V_buy` (`12%`) requires `p_bear* -33.9%`, `g_base* 32.2%`, or `exitPe* 64.4x`; `V_fair` (`6.5%`) requires `p_bear* 5.2%`, `g_base* 21.9%`, or `exitPe* 42.9x`; `σ* = n/a` and `Δg_kelly* = +27.2%/yr`.
    - **External catalysts & insider check (Dec 2026):** No new Arista 8-K/10-K/10-Q. At Wells Fargo TMT Summit (`2026-12-07`), CFO reiterated FY2027 `38–40%` / `~$18.5B` guide, `$7B` AI fabrics, `62–64%` GM, `~49%` op margin (scale-up excluded from 2027). Broadcom Q4 FY2026 (`2026-12-09`) reported `$35.44B` revenue (`+97% YoY`), `$22.3B` AI semi (`+245% YoY`), fastest-ever Tomahawk 6 (`100T`) ramp, and `$125B` FY2027 AI guide — reinforcing broad AI-Ethernet beta. Form 4 `90d 0B/121S` (`-2,297,471` sh) reflects scheduled Rule 10b5-1 sales (Bechtolsheim trust 300k sh Dec 3 + 300k sh Dec 15 under Feb 20, 2026 plan, `>178M` sh retained; COO Todd Nightingale 1,250 sh mid-Dec under Sep 11, 2026 plan).
- Impact on scenarios:
    - **Bull `0.20` / Base `0.55` / Bear `0.25`, EPS CAGRs (`25%/15%/5%`), exit P/Es (`48x/32x/20x`), Base `drivers`, and `thesis_intact_probability` (`0.80`) unchanged.** Gap regime classified as **Unanchored Sizing Drift**. Reconciled stale prose in §4.2.3, §4.3.2a, §4.3.3, §4.4.3, and §5 to match `ANET.json` (`32.2x` weighted exit P/E).
- Action:
    - **TRIM (governance recommendation logged, `shares_changed: 0`, pending user execution).** Every defensible EPS basis yields `½K = 0.0%` at `$226.20` while weight breaches both `maxWeight` (`25%`) and `risk_policy` bear-NAV-loss budget (`10% + 2%`). User decision required on trim size and whether to lower human-owned `maxWeight` (`CAP_POLICY_DRIFT`). Scheduled review remains `2027-02-15`.

#### 2026-12-14 – Scenario calibration audit & Base driver drift reconciliation

- What happened:
    - Cross-sectional audit (`verify_thesis.py`) flagged `DRIVER_EPS_DRIFT` (`-12.2%`, `driverEPS $7.49` vs `18%` CAGR `$8.53`), `PROB_SKEW_GUARD` (`35/50/15` bull-skew), and `EXIT_PE_ANCHOR_DRIFT` (`Bull 38x` well below current `50.8x` and historical P25 `47.2x`).
- Impact on scenarios:
    - Aligned scenarios to Bull `0.25` (`25%` / `48x`), Base `0.55` (`15%` / `32x`, reconciling with existing `$7.49` `derivedEps` to `-0.1%` drift), and Bear `0.20` (`5%` / `20x`). Follow-on recalibration (`f57bf8020`) shifted Bull `0.25 → 0.20` and Bear `0.20 → 0.25` to match live §4.2–4.4 and `ANET.json`.

#### 2026-12-14 – Cross-ticker read-through from CLS onboarding (Dell'Oro 3Q 2026 & 1.6T HPS/scale-up competition)

- What happened:
    - Cross-ticker audit from the `CLS` watchlist onboarding ([cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md)) verified primary [Dell'Oro 3Q 2026](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/) AI back-end Ethernet switch tracking: **Celestica (ODM)** and **NVIDIA (Spectrum-X)** tied for `#1` globally ahead of **Arista (`#3`)** (`+2pp` share gain, tempered by deferred revenue) and Cisco (`#4`, strongest quarterly share gain), as AI back-end switch sales more than doubled YoY and `1.6Tbps` ports crossed `1M` units.
    - Verified via [Celestica's Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) and primary IR releases that `CCS Networking` scaled to `$3,263.2M` in Q3 2026 (`+68% YoY`, `HPS ~$2.3B`), alongside 2026 Tomahawk 6 `1.6TbE` (`DS6000`/`DS6001`), Co-Packaged Optics (`DS6005` Davisson CPO), and `204.8 Tbps` `UALoE/UEC` scale-up switches (`DS6010` for AMD `Helios`). Updated [ai-networking](industry/ai-networking.md) §2.2 and §5.
- Impact on scenarios:
    - **Bull `0.35` / Base `0.50` / Bear `0.15`, EPS CAGRs (`28%/18%/8%`), exit P/Es (`38x/28x/20x`), Base `drivers`, and `thesis_intact_probability` (`0.80`) unchanged.** Competitive OEM/ODM ceiling is already embedded in the Bear/Base assumptions; scheduled review remains `2027-02-15`.

#### 2026-12-02 – FEP belief-gap audit: CAP_BREACH tripped at $195.71 (`33.2%` vs `3.8%` ½K)

- What happened:
    - Ran `/thesis-update ANET gap` at **$195.71** (`+7.5%` vs `2026-12-01`) on pipeline-refreshed SEC TTM GAAP EPS **$3.73** and `59.8%` realized volatility. Portfolio weight rose to **33.2%**, tripping **`CAP_BREACH`** (`> 30.0%` hard cap + `3.0%` deadband), while valuation shifted into **`FAIR`** (`E[CAGR] 9.38%`, `Geo 6.86%`, `V_buy $173.84`, `ln(P0/V_buy) +11.9%`, implied `p_bear* -1.7%` vs `15%`, `g_base* 24.8%` vs `18.0%`, `exitPe* 37.0x` vs `28.0x`) and GH-7 Half-Kelly dropped to **3.8%** (`+29.3%` sizing gap; `σ* 20.9%` vs `59.8%`; `Δg_kelly* +24.4%/yr`). Counterfactual `½K` remains well below held weight across all EPS bases: `5.0%` on TTM Non-GAAP (`$3.91`), `8.0%` on FY2026E (`$4.38`), and `16.9%` even on double-counted FY2027E (`$6.04`).
    - **Primary catalyst check since 2026-12-01:** No new SEC filing. At the **30th Annual UBS Global Technology & AI Conference** (`2026-12-01`), CFO Chantelle Breithaupt reaffirmed the `~$18.5B` (`38–40%`) FY2027 revenue outlook, `$7B` AI fabrics target, `62–64%` GM, and `~49%` op margin while clarifying that scale-up Ethernet revenue will be _de minimis_ in FY2027.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15, EPS CAGRs (28%/18%/8%), exit P/Es (38x/28x/20x), and `thesis_intact_probability` (0.80) unchanged.** The UBS remarks reiterate prior Q3 guidance rather than introducing new fundamental upside, and existing moats do not justify suppressing realized `59.8%` volatility.
- Action:
    - **HOLD (logged pending user trim execution; active `CAP_BREACH` governance `TRIM` flag).** Unlike `2026-12-01` (when price sat near `V_buy`), ANET now trades `+11.9%` above `V_buy` at `9.38%` `E[CAGR]` while breaching `maxWeight + deadband` (`33.2% > 33.0%`). Flagged for user trim at least back below `30.0%` (and toward the `15%` §6.1 risk cap). Scheduled review remains `2027-02-15`.

#### 2026-12-01 – FEP belief-gap audit: zero price surprisal, structural Kelly/cap override (+24.4%)

- What happened:
    - Ran `/thesis-update ANET gap` (`sync_configs --ticker ANET` + `belief_gap --ticker ANET`) at **$182.13** (`31.8%` portfolio weight vs `30.0%` hard cap, `15.0%` §6.1 discretionary risk cap, and `7.4%` GH-7 Half-Kelly). Ingested and directly read the [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) (`fil_0001596532-26-000254`).
    - **Step 0 hygiene triage:**
        - `FWD_EPS_DIVERGENCE` (`$6.04` vs `$3.97`, `+52.1%`): Verified EPS ladder — SEC TTM GAAP diluted EPS **$3.73** (Q3 10-Q Note 6 `s_0002_c18`: 9M'26 `$2.98` + Q4'25 `$0.75`), TTM Non-GAAP **$3.91** (`$0.82+$0.87+$1.02+$1.20`), Yahoo Finance vendor `market.eps` **$3.97**, FY2026E consensus **$4.38**, and `forwardEps` **$6.04** = late-year rolled **FY2027E** consensus. Rejected overriding with `$6.04` (double-counts ~1.25y growth).
        - `DRIVER_SCENARIO_DRIFT` (`$9.08` vs `$7.49`, `+21.3%`): Primarily a horizon offset — `drivers` models **FY2030** (`4.25y` from Q3'26), whereas the engine compounds 5.0 rolling years (`$3.97 × 1.18⁵ = $9.08`, late FY2031). Aligned to the same 4.25-year FY2030 window on SEC GAAP `$3.73`, `$3.73 × 1.18^4.25 = $7.54` vs `$7.49` (`+0.7%`).
        - `JOURNAL_ACTION_CONFLICT` (`+24.4%` sizing gap): **Genuine revealed-preference surprisal.** Price-vs-value surprisal is near zero (`V_buy $185.02`, `E[CAGR] 12.35%`, `ln(P0/V_buy) -1.6%`, `p_bear* 17.1%` vs `15%`, `g_base* 17.0%` vs `18.0%`; on SEC GAAP `$3.73`, `V_buy $173.84`, `E[CAGR] 10.96%`, `½K 5.7%`). By contrast, `31.8%` held breaches the `30%` hard cap (`+1.8%`) and cannot be justified by any EPS basis (`½K(fwdEps) = 19.3%` even on double-counted FY2027E `$6.04`; `σ* = 29.8%` vs actual `59.4%` vol; `Δg_kelly* = +20.2%/yr`), compounded by shared AI-capex factor correlation with GOOG (`docs/thesis/industry/ai-networking.md` §5).
    - **New primary evidence since 2026-11-17 (offsetting):**
        - **Bullish / reassuring:** Q3 10-Q Note 3 (`s_0002_c10`) deferred-revenue roll-forward showed $1,715.0M recognized from beginning balance (2.45× Q3'25's $699.7M) and $1,688.6M in new Q3 deferrals (+27.5% YoY), confirming Q3's -0.4% ending dip reflected faster customer acceptances rather than an order stall. Inventory breakdown verified ($1,137.9M raw materials, $2,071.9M finished goods incl. $874.3M evaluation; `s_0002_c08`); zero 9M buybacks confirmed ($817.9M authorization remaining; `s_0002_c15`). Mid-Nov expansion of EtherLink R4 5nm routing platforms for distributed AI inference.
        - **Bearish / competitive:** NVIDIA Q3 FY27 (reported 2026-11-17) networking revenue exceeded **$21B** in a single quarter (>$84B run rate), with **Meta** expanding deployments of Vera Rubin systems using **NVIDIA Spectrum-X Ethernet** and BlueField-4 DPUs, and NVIDIA Photonics CPO switches live in production at Lambda (>10,000 GB300 GPUs). Dell'Oro 2026 AI back-end Ethernet switch tracking ranks **Celestica (ODM)** and **NVIDIA (Spectrum-X)** #1/#2 with **Arista #3** (narrower gap adjusting for deferred revenue) and Cisco #4 gaining sequential share.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15, EPS CAGRs (28%/18%/8%), exit P/Es (38x/28x/20x), and `thesis_intact_probability` (0.80) unchanged.** Positive Q3 10-Q deferred-revenue conversion offsets incremental competitive evidence from NVIDIA Q3 FY27 and Dell'Oro rankings; added prediction `anet-q4-fy26-deferred-rev` to test year-end deferred revenue vs `$5,372.4M` without inventory reserves.
- Action:
    - **HOLD (logged pending user trim decision; explicit governance flag).** Operating thesis and fair valuation are intact, so the only live tension is position sizing (`31.8%` vs `30%` hard cap / `15%` §6.1 discretionary cap / `5.7–7.4%` ½K). Any trim is a pure risk-budget / cap-compliance decision, not a valuation call. Scheduled review remains `2027-02-15`.
- TODO:
    - User decision: trim ANET back inside the `30%` hard cap (and evaluate path toward `15%` §6.1 risk cap / correlated Kelly budget alongside GOOG).
    - Roll the FY2030 driver build forward to FY2031 upon FY2026 10-K publication (Feb 2027) to eliminate the `DRIVER_SCENARIO_DRIFT` horizon offset.
    - Obtain exact Dell'Oro/Crehan percentage shares (including deferred-revenue-adjusted share) and Meta's Vera Rubin Spectrum-X vs EtherLink networking split.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.80`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: Q3 2026 SEC filings (`$3,657.6M`, `+58.5% YoY`, `63.6%/64.0%` GAAP/non-GAAP GM, `$8.6B` RPO, `$13.3B` FY26 guide) confirm strong EOS + hyperscale demand execution; ~20% break hazard captures NVIDIA Spectrum-X Ethernet bundling, top-2 custom-silicon/SONiC substitution risk (`42%`), and `$11.4B` purchase-commitment / `$874.3M` evaluation-inventory bullwhip exposure.
- Action:
    - **HOLD.** Scheduled review remains `2027-02-15`.

#### 2026-11-17 – Q3 10-Q: demand visibility and bullwhip exposure confirmed

- What happened:
    - The [Q3 10-Q](https://www.sec.gov/Archives/edgar/data/1596532/000159653226000254/anet-20260930.htm) reported remaining performance obligations of **$8.6B**, with approximately **91%** expected to be recognized within two years. Deferred revenue ended at **$6,839.5M**.
    - Evaluation inventory reached **$874.3M**, versus **$403.7M** at FY2025 year-end. Non-cancellable purchase commitments were **$11.4B**, including **$9.3B** expected within 12 months. Adapter confirm passes returned 80% for the RPO and evaluation-inventory claims.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15 unchanged; EPS CAGRs, exit P/Es, and driver inputs unchanged.** The filing confirms the existing demand-visibility and bullwhip mechanisms rather than adding a new scenario.
- Action:
    - **HOLD.** Acknowledge both the Q3 10-Q and the previously reviewed earnings 8-K; no position, decision-journal, or review-date change.
- TODO:
    - Track RPO conversion, customer acceptance, evaluation-inventory conversion, and cash returns on the near-term purchase commitments.

#### 2026-11-04 – Q3 FY2026 beat-and-raise; drivers rebased, scenarios unchanged

- What happened:
    - Full Q3 deep-research run ([findings doc](../research/tickers/anet-q3-2026-deep-research.md)); fresh-context confirm pass verified 10/10 factual and arithmetic claim groups against the SEC exhibit, official decks/captions, and filings-adapter checks where applicable.
    - Q3 revenue **$3,657.6M (+58.5% YoY, +20.5% QoQ)** beat the ~$3.3B guide by **10.8%**; GAAP/non-GAAP GM **63.6%/64.0%**, op margin **44.9%/49.1%**, diluted EPS **$1.22/$1.20**. `anet-q3-fy26-print` resolved **TRUE**.
    - FY2026 revenue guidance raised a fourth time to **~$13.3B / +48%**. Initial FY2027 outlook: **38–40% / ~$18.5B**, AI fabrics **~$7B**, campus **~$2B**, non-GAAP GM **62–64%**, op margin **~49%** (guidance, not actuals).
    - Red team preserved: inventory **+26.6% QoQ** to $3,209.8M and purchase commitments **+17.5%** to $11.4B while deferred revenue slipped **0.4%** to $6,839.5M; zero 9M buybacks; strategic-investment gains of $134.5M flattered GAAP EPS; concentration and independent EtherLink share remain unresolved.
- Impact on scenarios:
    - **Bull 0.35 / Base 0.50 / Bear 0.15 unchanged; EPS CAGRs 28%/18%/8% and exit P/Es unchanged.** The near-term supply-miss branch failed, but FY2027 figures are guidance and the Q3 10-Q must still clarify deferred-revenue churn and inventory exposure.
- Impact on assumptions:
    - Base drivers rebased from **$23.5B / $7.18 EPS** to **$24.585B / $7.49 EPS** (§4.3.2a). FY2026 service and the core residual are analytical estimates; the FY2027 AI/campus anchors are official targets.
    - The driver-implied ~22.2% FY2025→FY2030 EPS CAGR remains a cross-check, not the engine's rolling-five-year assumption; base `epsCagr` stays **18%**. FY2025 diluted EPS corrected to **$2.75** from $2.74.
    - Share-count assumption changed from 1–2% annual shrink to approximately flat. Added FY2027 total-revenue, AI-fabrics and campus predictions; clarified that the FY GM prediction is non-GAAP.
- Action:
    - **HOLD.** Do not resize from stale pre-print valuation fields; `sync_configs` owns the market and derived refresh. The discretionary position-size override remains separate from operating validation.
    - The scoped sync produced `derived.expectedCagr` **8.91%**, but its market feed still carried pre-Q3 EPS **$3.17** and the pre-release close. This is not a post-print valuation signal; reassess only after the pipeline ingests Q3 actuals and a post-print price.
- TODO:
    - On Q3 10-Q publication, inspect deferred-revenue roll-forward, RPO, purchase-commitment maturities, inventory composition, strategic-investment gains and Part II repurchases.
    - Resolve FY2026 actuals and third-customer disclosure in Feb–Mar 2027; obtain independent Spectrum-X versus EtherLink share evidence.

#### 2026-10-28 – Deep-research synthesis: bear weight raised, sizing override documented

- What happened:
    - Full multi-agent deep-research run ([findings doc](../research/tickers/anet-deep-research-2026-10.md)); confirm pass verified 12/12 load-bearing claims (7 via filings adapter at 0.80 confidence, 5 via direct source fetch).
    - Operations confirmed: Q2'26 $3,035.7M (+37.7%), RPO **$8.4B** at 2026-06-30 (belief_state corrected — the $6.1B it carried was the FY25 year-end figure), deferred revenue $6.87B, Q3 guide ~$3.3B for the **2026-11-03** print.
    - Red team landed structural hits: Spectrum-X **is** Ethernet (+2.6x YoY, NVDA Q2 FY27 call) — the "Ethernet wins ⇒ Arista wins" bull syllogism is broken; GAAP GM 62.9% vs 65.2% on large-customer mix + memory/silicon inflation; zero buybacks H1'26; top-2 at 42% with Meta-Broadcom custom silicon extended through 2029 and Microsoft SONiC at 800GbE.
    - Log hygiene: two evidence-log entries marked superseded (`valid_to` 2026-10-28): the 2026-02-15 "$850M AI revenue" entry (irreconcilable with filings — Arista discloses no AI revenue line) and the 2026-07-20 "Spectrum-X launch" entry (launched 2024, misdated).
- Impact on scenarios:
    - **Bull 0.40 → 0.35, Bear 0.10 → 0.15** (Base 0.50 unchanged). Two resolved predictions went bear-direction and the 0.10 bear weight contradicted this thesis's own evidence_against list; evidence-weighted honesty argues for moving now rather than waiting for the Q3 print. Not raised higher: no bear leg is yet _confirmed_ (GM declining within guide; no observed Arista share loss; credit-financing fear is sentiment, not orders).
    - `epsCagr` / `exitPe` unchanged in all scenarios — the driver build's first reconciliation is the Q3 print.
- Impact on assumptions:
    - Derived block recomputed (lab.js engine: trailing EPS $3.17, price $177.24, horizon 5): expectedMultiple 1.469, expectedCagr **8.0%** (stored 7.28% was stale — old weights on refreshed market data would have read 9.29%), weighted exit P/E 30.3x. Kelly ≈ unchanged (full 6% / scaled 3%).
    - New predictions registered: `anet-q3-fy26-print` (Q3 ≥ $3.3B, resolves ~2026-11-03) and `anet-fy26-gm-guide` (FY26 GM inside 62–64%).
- Action:
    - **HOLD.** The ~26% position vs ~3% scaled Kelly is now explicitly documented in the decision journal as a discretionary override with kill conditions, not silently carried. Red-team bear evidence populated (folded into §8.1 on 2026-12-21 when ticker subdirectories were retired).
- TODO:
    - Q3 print 2026-11-03 after close: revenue vs ~$3.3B, GAAP GM vs 62–64% guide, deferred-revenue trajectory, purchase commitments, 4th FY raise?, third ≥10% customer language → reconcile against decision-journal expected outcomes (review date 2026-11-04).
    - Get third-party AI-Ethernet share data (Dell'Oro/Crehan/IDC) for Spectrum-X vs EtherLink in 2026 builds.

#### 2026-10-23 – Driver-model pilot (WO-4c) + prediction housekeeping

- What happened:
    - Ingested ANET into the filings workspace (FY2025 10-K `fil_0001596532-26-000013`, Q2 FY2026 10-Q `fil_0001596532-26-000175`) and built the base scenario's four-driver revenue model (§4.3.2a) from verified anchors: FY2025 revenue $9,005.7M (+28.6%), GM 64.1%, net income $3.5B [10-K, confirm pass 80%]; Q2'26 revenue $3,035.7M (+37.7%), H1 op margin 44.1% [10-Q]; FY2026 guide raised 3x to $12.6B with AI fabrics ≥$3.5B and campus ≥$1.25B goals [Q2'26 earnings call 2026-08-04, primary].
    - Resolved two stale predictions FALSE: `anet-top2-cust-conc-fy25` (FY2025 top-2 = 42%, up from 35% — concentration rose, 10-K `s_0003_c09`) and `anet-ai-rev-fy25` (mis-specified: Arista never discloses AI revenue in SEC filings; superseded by `anet-ai-fabrics-fy26`).
    - Registered four dated falsification-driver predictions; aligned the stale §4.2/4.3/4.4 JSON-mapping lines and §1.3 snapshot with `ANET.json` (bull 0.4/0.28/38, base 0.5/0.18/28, bear 0.1/0.08/20; price $184.33).
- Impact on scenarios:
    - Unchanged: Bull 0.4 / Base 0.5 / Bear 0.1. The driver build implies ~21% base EPS CAGR vs the scenario's 18% — held as documented upside, not promoted, until the build survives one quarterly reconciliation (Q3 print ~early Nov 2026, then FY2026 call ~Feb 2027).
- Impact on assumptions:
    - None to scenario parameters. Belief state refreshed (guide raises, backlog/deferred-revenue evidence, supply-securement; concentration rose to 42%).
- Action:
    - HOLD. Next reconciliation: Q3 FY2026 print (~early Nov 2026) — check revenue vs ~$3.3B guide, GM vs ~63%, and any AI-fabrics trajectory language.
- TODO:
    - Watch for the third ≥10% customer disclosure (Q4 2026 / FY2026 10-K); 1.6T trials H2 2026 → production 2027; supply-chain commentary vs the "~2028" industry-tightness framing.

#### 2025-11-04 – Arista R4 family (7800R4 etc.) for AI-scale and scale-across networks

- What happened:
    - The Next Platform and Arista’s own news/blogs detailed the launch of the R4 family (7020R4/7280R4/7700R4/7800R4) using Broadcom Jericho 3-AI/3+ with deep buffers and 3.2 Tbps HyperPorts, aimed at building large two-tier Clos networks and scale-across interconnects for 50k–100k+ GPU/XPUs clusters and cross-datacenter AI fabrics.

- Impact on scenarios:
    - Bull: Qualitatively strengthens the “AI Ethernet champion” path; no explicit change to numeric probability yet.
    - Base: Consistent with expectations for Arista to be a key AI Ethernet vendor; no change.
    - Bear: Slightly weakens the argument that Ethernet cannot scale technically, but competitive and share risks remain.

- Impact on assumptions:
    - Confirms that current EPS CAGRs and exit P/Es in Bull/Base are technically plausible given Arista’s platform roadmap; no changes made.

- Action:
    - Hold; continue to monitor customer adoption (clouds, neoclouds, AI-specialist SPs) and commentary on AI-scale deployments.

- TODO:
    - Track follow-on customer announcements and deployments using 7800R4/HyperPorts; watch 2026–2027 commentary on Ethernet AI fabrics vs InfiniBand/NVSwitch/Spectrum-X.

#### {{YYYY-MM-DD}} – {{Event title}}

- What happened:
    - {{Short description + link / source}}
- Impact on scenarios:
    - Bull: {{e.g., probability +5% → 0.30, or no change}}
    - Base: {{…}}
    - Bear: {{…}}
- Impact on assumptions:
    - {{Changes to epsCagr / exitPe in any scenario?}}
- Action:
    - {{Hold / add / trim / exit / no action}}
- TODO:
    - {{Further research, data to watch next quarter}}

(Repeat a block like this for each new material event.)

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - ESUN scale-up Ethernet (`Etherlink SU-144`): will H2 2027 pilots convert to 2028+ branded EOS orders above 62% GM, or accrue mainly to `NVLink Fusion`, `UALink`, and Broadcom+ODM white-box racks (`Celestica DS6010`)? Tracked by `anet-esun-scaleup-pilots-2027`.
    - Optical architecture (`LPO / XPO / CPO`): will the Arista-led **XPO** liquid-cooled pluggable MSA (`12.8 Tbps/module`, `204.8 Tbps` in `1OU`, launched March 2026) defend branded switch chassis share and serviceability against Broadcom `Tomahawk 6-Davisson` / NVIDIA Photonics **CPO** (note: optical-module BOM accrues to transceiver/DSP suppliers, not Arista)?
    - VeloCloud integration & enterprise security bundling (`AGNI` / `Awake NDR` / `MSS`): can Arista resolve post-Broadcom MSP contract friction and sustain `Cognitive Campus` expansion past ~5% share?
    - Durability of Arista’s AI share vs NVDA/ODMs over a full cycle.
    - Realistic campus/enterprise scale by 2030+.
    - Whether Ethernet fully dominates AI fabrics or alternative architectures gain share.
    - Extent of hyperscaler push toward white-box and open NOS.

- Planned research:
    - Latest Arista 10-K/10-Q and AI-focused investor materials.
    - Dell’Oro / IDC on DC/AI Ethernet and NVDA/ODM share.
    - Hyperscaler earnings calls on networking choices.
    - Technical deep-dive on NVDA Spectrum-X and alternative fabrics.
