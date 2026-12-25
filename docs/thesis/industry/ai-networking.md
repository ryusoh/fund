# AI Data Center Networking – Industry Thesis

- **Domain**: Cloud & AI Data Center Interconnect Infrastructure
- **Related Portfolios**: ANET (Arista Networks), GOOG (Google Cloud / TPU Infrastructure), NVDA (Spectrum-X / Photonics CPO), CLS (Switch/Rack ODM), AVGO (custom compute and switching), MRVL (optics and silicon)
- **As of Date**: 2026-12-25
- **Time Horizon**: 3–7 Years
- **Key Standards**: IEEE 802.3, Ultra Ethernet Consortium (UEC), RoCEv2, PCIe Gen 6/7

---

## 1. Industry Executive Summary

AI infrastructure is transitioning from compute-bound scaling to communication-bound scaling. As large language models and multi-modal foundation models scale from tens of billions to trillions of parameters, training and inference clusters expand from hundreds of GPUs/TPUs to 32,000, 100,000, and eventually 1,000,000 accelerator nodes. At this scale, the network fabric is no longer peripheral data-center plumbing; it is the computer's backplane.

The industry is defined by two interlocking structural dynamics:

1. **The Ethernet vs. InfiniBand Architectural Battle**: Buyers can mix proprietary scale-up fabrics with Ethernet scale-out. Spectrum-X also uses Ethernet, so protocol adoption alone does not identify the winning supplier.
2. **Optics & Bandwidth Density Migration**: Rapid port-speed transition from 400G to 800G and 1.6T, accompanied by physical-layer disruption across DSP-based optical transceivers, Linear Pluggable Optics (LPO), and Co-Packaged Optics (CPO).

### 1.1 Can the supplier forecasts coexist?

Run `venv/bin/python -m scripts.analysis.ai_infrastructure` from the repository root. This dated December 25, 2026 stress test compares 2030 orders of magnitude. A conflict means the named assumptions cannot all hold together. Passing the arithmetic leaves demand, margins, funding and market definitions open. The script uses explicit estimates below and does not refresh from the dashboard.

Use [Arista](../ANET.md) and [Celestica](../CLS.md) for systems, [Broadcom](../AVGO.md) for semiconductor content and custom racks, [Marvell](../MRVL.md) for alternative silicon, [NVIDIA](../NVDA.md) for the integrated platform and [Alphabet](../GOOG.md) as a buyer and TPU designer. Treat AMD as an alternative accelerator supplier. Microsoft, Amazon, Meta, Oracle, sovereign buyers and independent clouds belong on the demand side. Intermediaries can be both buyers and sellers. Count each installation once, independent of how many parties finance or rent it.

**Switches.** The [Celestica Investor Day forecast, slide 32](https://celestica.gcs-web.com/static-files/eae1cdfa-c5fe-40df-84d4-fa8f145491aa#page=32) covers Ethernet systems. Exclude $34B of front-end switches, scale-across routing, optics, adapter cards, InfiniBand and NVLink from the two back-end pools. [Dell’Oro’s Q3 ranking](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/) provides direction, without fixing future share.

| 2030 USD billions                                     | Scale-out | Scale-up |
| ----------------------------------------------------- | --------: | -------: |
| Ethernet equipment                                    |        84 |       55 |
| Arista at 12% and 7%                                  |    10.080 |    3.850 |
| Celestica estimated equivalent systems                |    18.595 |    5.505 |
| Available to other systems assuming disjoint sales    |    55.325 |   45.645 |
| Switch silicon as fraction of system price            |       25% |      32% |
| Broadcom switch silicon                               |        16 |       11 |
| Marvell switch silicon stress assumption              |         1 |        1 |
| Maximum NVIDIA captive systems after merchant silicon |        16 |     17.5 |

The binding test is the smaller of available equipment sales and equipment sales left after merchant chips. In scale-out, $17B of chips divided by 25% needs $68B of boxes. This assumes average content and no merchant switch chips inside the NVIDIA boxes. A $24B NVIDIA win needs at least 28.33% content on the remaining $60B or $2B less merchant silicon at the table’s $17B load. The bundled row below uses $16.5B, requiring 27.5% content or $1.5B less silicon. At $15B of NVIDIA wins the cushion is only $0.25B of silicon before other merchants. The dollar test permits vendor shares to change. Keeping Broadcom’s 85% merchant penetration caps captive sales at $12.6B. NVIDIA at $15B instead limits merchant penetration to 82.14%, requiring Broadcom to capture at least 92.75% of merchant silicon versus its 90% assumption. Negative captive headroom flags this separate mix tension even when the dollar test passes. Increasing Marvell to $2B turns that cushion into a $0.75B deficit. Count only incremental switch ASICs. [Marvell’s December release](https://investor.marvell.com/sec-filings/all-sec-filings/content/0001104659-26-133817/tm2630233d7_425.htm) combines several businesses. Its custom accelerators and optical DSPs cannot be assigned to this switch pool. The $1B inputs are sensitivities, not guidance.

**Deployment.** Compare calendar 2030 with NVIDIA FY31 ending January 2031 and Broadcom FY30 ending around October 2030. These are approximate annual proxies, with different recognition dates and a 53-week Broadcom year. Use the [NVDA draft](https://github.com/ryusoh/fund/pull/953) for the mixed path. The other rows shock equipment mix while keeping ANET, CLS and AVGO switch claims fixed. Weights describe a shared cycle stress. They do not estimate stock correlations or independently calibrated probabilities.

| State               | Weight | NVDA units M × $k | Network $B | NVDA switches out/up $B | MRVL chips out/up $B | AVGO custom $B | Other compute $B | Gross GW | Minimum CapEx $B |
| ------------------- | -----: | ----------------: | ---------: | ----------------------: | -------------------: | -------------: | ---------------: | -------: | ---------------: |
| Bundled             |    20% |           24 × 37 |        185 |                  24 / 8 |            0.5 / 0.5 |            170 |              100 |       36 |            2,231 |
| Mixed               |    55% |           20 × 34 |        159 |                  15 / 4 |                1 / 1 |            207 |              120 |       30 |            1,978 |
| Open, weaker demand |    25% |         13.5 × 29 |         86 |                   8 / 1 |                2 / 2 |            240 |              140 |    20.25 |            1,519 |

The mixed case counts $680B NVIDIA compute, $140B NVIDIA networking outside back-end Ethernet switches, $207B custom hardware, $120B other compute and $139B back-end Ethernet equipment. The $140B residual is the largest unresolved networking claim. Validate it against NVLink, InfiniBand, NIC, DPU and other disclosed content before relying on it. If included in compute, subtract bundled content there. One GW of delayed installations corresponds to roughly $22.7B of compute at 1.5 kW per equivalent and $34k content. Delivery can precede commissioning.

The $1,286B subtotal assumes no embedded switch overlap in custom racks. Pass `overlap` to `budget` for switches already in rack revenue. Separately pass manufacturing overlap to `Fabric.reconcile` when CLS builds a branded ANET box. Neither adjustment creates silicon demand. AVGO's $33B across and connectivity line may sit inside other equipment. Do not stack it or MRVL optics on top without a bill of materials. Google TPU demand through Broadcom and AMD through other compute are counted once. Supplier sales are not incremental customer budgets.

[Alphabet’s Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) puts servers and networking at roughly 65% of technical investment. Applying that mix globally is a stress assumption. The illustrative $2.5T budget leaves $339B for omitted equipment at 65% but falls $36B short at 50%. Four-year annual capital recovery at 12% requires $423B of yearly customer contribution from this cohort before electricity, staffing and other infrastructure. Test incremental gross profit or avoided costs against that requirement. An order financed by the supplier is not independent evidence of that return. A common budget miss pressures all three systems vendors even if their relative shares move in opposite directions.

### 1.2 Optical capacity and overlapping sales, December 25, 2026

Run `python -m scripts.analysis.optical_constraints` to reproduce this sensitivity. Use a common 2031 annual pace. Marvell January FY31 ends almost a year earlier than December FY31 peers. NVIDIA January FY32 is closer to December FY31. The exercise tests the scale required, with an optimistic timing allowance for Marvell. The [Celestica investor deck, slide 32](https://celestica.gcs-web.com/static-files/eae1cdfa-c5fe-40df-84d4-fa8f145491aa#page=32) gives $84B scale-out and $55B scale-up Ethernet in 2030. Extend to $96B and $60B as a test. Exclude inter-site, native NVLink and native UALink. [Dell’Oro](https://www.delloro.com/newsroom/ai-back-end-switch-market-will-push-past-100-billion-by-2030/) uses a broader back-end market. Do not stack the forecasts.

#### How much bandwidth would support the component cases?

Assume 60M new accelerator equivalents, four scale-out and six scale-up links at 1.6T per accelerator across all tiers. Each link has two ends. These are reverse requirements, neither shipment guidance nor installed base. At $15,000 per accelerator this would require $900B of annual compute purchases before networking. One lost tier taking scale-out links from four to three has the same effect on DSP units as 25% fewer accelerators.

| Share of bandwidth at each end | Copper | DSP pluggable | Linear | XPO | Near package | Co-packaged |
| ------------------------------ | -----: | ------------: | -----: | --: | -----------: | ----------: |
| Scale-out, 480M ends           |     5% |           75% |     5% |  5% |           4% |          6% |
| Scale-up, 720M ends            |    80% |            2% |     1% |  7% |           4% |          6% |

Classify XPO first regardless of its electronics and give it no separate DSP win. [Arista’s 12.8T XPO](https://www.arista.com/en/company/news/press-release/23697-pr-20260311) represents eight equivalents at full utilization. The 74.4M XPO ends would consume 9.3M such modules. [Broadcom Davisson](https://www.broadcom.com/company/news/product-releases/63626) and [NVIDIA photonics](https://blogs.nvidia.com/blog/nvidia-gtc-taipei-computex-2026-news/) give customers competing integrated routes. The mixes, prices, attach rates and yields below are sensitivities. Announcements establish technical alternatives only.

- Marvell needs 225M of 360M eligible DSP ends at $80 and 20M of 72M integrated scale-up ends at $200. At 45M accelerators those shares rise from 62.5% and 27.8% to 83.3% and 37.0%. At fixed share, the two lines lose $5.5B sales and $3.415B contribution before depreciation. Below 37.5M accelerators even all scale-out DSP sockets cannot support the case.
- Two continuous-wave laser equivalents per integrated end and 25% merchant share give Lumentum 60M of 240M at $40. This leaves 135M of 195M component equivalents for other demand. At 80% yield the 60M require 75M starts. At 60% yield the same line ships 45M, losing $600M before mitigation. Shared lasers or captive sourcing can halve content. Count no optical circuit switch as a transceiver.
- Transfer 15 points of scale-out bandwidth from DSP to CPO. Marvell loses 45M sockets or $3.6B and $2.268B contribution. Lumentum could gain 36M lasers worth $1.44B and $821M contribution at 57% if capacity and incremental orders exist. Inside a fixed component budget those lasers crowd out other units. Even full external sales leave a $1.45B joint contribution loss. Eliminate internal transfers before taking credit.
- A deal-specific test adds 8M external package wins at $200 and 50% contribution but removes 5M DSP sockets and 4M independent laser sales. Net revenue increases $1.04B. After 16% tax, 10% equipment spending on gross wins and 16% working capital on the $800M annual ramp, only $96M remains. This is an alternative to the migration test. Count no separate cost synergy in this calculation.

#### Which sales compete?

ANET needs 12% and 8% of the two Ethernet pools. At 10% networking attach and 40% comparable Ethernet content, NVIDIA needs $37.27B, or 23.9% of both pools together. Deduct these two final vendor claims once. Of $156B, $102.41B remains for independent white boxes and other brands. If every dollar of CLS manufacturing were instead a separate final sale at factory price, the remaining pool would fall to $76.56B. [A Celestica system built on Broadcom silicon](https://corporate.celestica.com/news-releases/news-release-details/celestica-introduces-ds6005-data-center-switch-co-packaged) illustrates why adding all four companies overcounts spend.

AVGO and MRVL would need $23B of scale-out silicon if all modeled switching is comparable. At 30% silicon content that absorbs 80% of the $28.8B bill of materials, leaving $5.8B for captive and other suppliers. A 25% spending cut brings the pool to $21.6B, below both claims together. Revisit merchant share, content and system scope before carrying both forecasts through such a cut. This constraint applies only to overlapping Ethernet sales. No portfolio probability or risk limit follows mechanically.

---

## 2. Value Chain & Competitive Landscape

![AI data center networking four-layer stack](visuals/ai-networking-stack.png)

_Fig. 1. Structural value chain of AI data center networking across silicon, systems/network OS, optical interconnects, and deployment tiers. Side annotations indicate back-end scale-out fabric protocols and the 400G-to-1.6T port-speed transition._

### 2.1 Silicon Layer

- **Merchant Silicon Dominance**: Broadcom maintains leadership in high-radix switching silicon with Tomahawk 5 (51.2 Tbps, 64x800G) and Jericho 3AI (deep buffers, VOQ, cell-based fabric). Tomahawk 6 (102.4 Tbps) sets the benchmark for 1.6T generation.
- **Nvidia Spectrum-X**: Nvidia is aggressively pushing its own merchant/semi-custom Ethernet silicon, bundling Spectrum-X switches with BlueField-3/4 DPUs and SuperNICs to control the entire Ethernet stack. Per Dell'Oro Group 3Q 2026 AI back-end Ethernet switch tracking, NVIDIA (Spectrum-X) and Celestica (ODM) tied for #1 globally ahead of Arista (#3, +2pp share gain tempered by deferred revenue) and Cisco (#4), as AI back-end Ethernet sales more than doubled YoY and 1.6Tbps ports exceeded 1M units (following 2Q 2026 when AI back-end switch sales first surpassed front-end).

### 2.2 Systems & Network OS (NOS) Layer

- **Arista Networks (ANET)**: Dominant high-radix switch vendor in cloud data centers with ~40%+ market share in 100G/400G/800G. Core differentiator is EOS (Extensible Operating System) — a single, state-driven binary with high programmability, fast self-healing, NetDL analytics, and deep hyperscaler operational integration.
- **White-Box / ODMs + SONiC**: Hyperscalers (led by Microsoft and Meta) develop open-source NOS (SONiC) on top of ODM hardware (Accton, Celestica, Quanta). While branded systems retain enterprise and multi-tenant appeal, JDM/HPS ODMs now compete directly inside mission-critical AI back-end and scale-up fabrics: Celestica (tied #1 in Dell'Oro 3Q 2026 AI back-end Ethernet) scaled CCS Networking to $3,263.2M (+68% YoY; HPS ~$2.3B, 40% of revenue) in Q3 2026 and launched 1.6TbE Tomahawk 6 (`DS6000`/`DS6001` UEC/ESUN), Co-Packaged Optics (`DS6005` Davisson CPO), and dual-TH6 204.8 Tbps UALoE/UEC scale-up switches (`DS6010` for AMD `Helios`).
- **Cisco Systems**: Incumbent enterprise leader trying to recapture cloud market share with Silicon One and 8000-series routers, but burdened by legacy codebase fragmentation.

### 2.3 Optical Interconnect Layer

- Optical transceivers (800G/1.6T OSFP and QSFP-DD) represent up to 30–40% of the total network bill of materials in AI clusters.
- **LPO vs. DSP vs. XPO vs. CPO**: Linear Pluggable Optics (LPO) eliminate the DSP to cut latency and transceiver power ~50%, but require pristine signal integrity. Ahead of OFC 2026 (March 2026), an Arista-led open MSA (with Microsoft, Marvell, and 100+ partners) launched **XPO (eXtra-dense Pluggable Optics)**: 12.8 Tbps/module (`64×200G`), 400W+ liquid-cooled cold plate, and 204.8 Tbps in `1OU` (`4×` OSFP density), positioning field-pluggable optics as a serviceable alternative to Co-Packaged Optics (CPO, e.g., Broadcom Tomahawk 6-Davisson and NVIDIA Photonics). For switch vendors, XPO protects chassis share rather than creating a standalone transceiver revenue stream (module BOM accrues to Coherent, InnoLight, Lumentum, Marvell, and Broadcom).

---

## 3. Core Architectural Battles

### 3.1 Front-End vs. Back-End Fabrics

- **Front-End Network**: Connects compute nodes to storage, user traffic, management, and inference gateways. Standardized on Ethernet.
- **Back-End (Scale-Out) Fabric**: Interconnects accelerator GPUs/TPUs directly for all-reduce, all-to-all, and tensor-parallel gradient synchronization. This fabric demands zero packet loss, ultra-low latency, and deterministic congestion management.

### 3.2 Ethernet (RoCEv2 / UEC) vs. InfiniBand

- **InfiniBand Strengths**: Credit-based flow control, hardware-offloaded collective operations, sub-microsecond latency. Traditionally dominant in scientific supercomputing and initial generative AI clusters (DGX SuperPODs).
- **Ethernet Counter-Offensive**:
    - **Scale**: Ethernet scales to millions of endpoints without subnet manager bottlenecks.
    - **Supply Chain Multi-Sourcing**: Hyperscalers refuse single-vendor lock-in to Nvidia.
    - **Ultra Ethernet Consortium (UEC)**: Consortium formed by Arista, Broadcom, Cisco, Meta, Microsoft, AMD, Intel, and Google to standardize modern packet spraying, flexible order delivery, receiver-driven flow control, and link-level failover.
    - **Cell-Based Load Balancing (CLB)**: Disassembling packets into equal-sized cells across all paths avoids elephant-flow hash collisions (a major problem in traditional ECMP routing).

---

## 4. Hyperscaler Capex Dynamics & Concentration Risk

The economic foundation of AI networking is hyperscaler capex. The top four hyperscalers (Microsoft, Alphabet, Amazon, Meta) account for >$200B in annual capex, with networking taking a rising share (15–20% of cluster hardware spend).

### Concentration Profile

- Arista's top two customers (traditionally Microsoft and Meta) represent ~40–45% of total revenue.
- Google maintains proprietary optical circuit switching (OCS / Jupiter) and custom TPU interconnects, but deploys commercial Ethernet for general compute and cloud customer pods.
- Any deceleration, capex digestion, or redesign by Microsoft or Meta creates sharp cyclical down-drafts.

---

## 5. Correlated Portfolio Failure Modes & Risk Modeling

In a multi-asset fund holding concentrated positions in technology and cloud infrastructure:

1. **Capex Digestion Shock**: A macro tightening or AI ROI skepticism causes hyperscalers to pause or stretch datacenter deployment schedules. This simultaneously hits:
    - Systems OEMs & ODMs (Arista - ANET, Celestica - CLS)
    - Cloud Hyperscalers (Google - GOOG)
    - Semiconductor Foundries, GPU/Networking Silicon, and Chip Vendors (NVIDIA - NVDA)
2. **Correlation Matrix Implication**:
   Under normal market conditions, individual company betas suggest moderate co-movement. However, under an **Industry Capex Pause** or **Silicon Commoditization Shock**, the correlation between ANET, GOOG, NVDA, CLS, and broader tech escalates to $\rho \ge 0.70$. Note that CLS acts both as an intra-sector white-box competitor to ANET and shares the same `ai_capex_bust` downside correlation.
3. **Kelly Sizing Constraint**:
   Assuming zero correlation across holdings severely underestimates portfolio volatility ($\sigma_p^2 = \mathbf{w}^T \mathbf{\Sigma} \mathbf{w}$) and inflates optimal Kelly sizing by 2–3x. Sizing must explicitly reflect this shared industry factor.

---

## 6. Falsifiable Monitoring Criteria & Signposts

To detect thesis shifts early, track these primary indicators:

- **Ethernet Share in Top 500 AI Clusters**: Tracking the proportion of back-end fabrics using Ethernet/RoCEv2 vs. InfiniBand (target: Ethernet > 60% by 2027).
- **Customer Concentration Dilution**: Whether non-cloud-titan (enterprise, campus, neocloud) revenue grows to >65% of Arista revenue.
- **UEC 1.0/2.0 Silicon Shipments**: Volume commercialization of UEC-compliant NICs and switches from 2026 onwards.
- **Optical Architecture Seam**: Adoption rate of 1.6T transceivers and commercial viability of LPO/CPO in volume production.
