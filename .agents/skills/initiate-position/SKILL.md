---
name: initiate-position
description: Graduate a watchlist ticker to an active holding or onboard a newly initiated position end-to-end (post-buy sync, watchlist removal, BUY decision journal, thesis prose update, cap/cluster review, and verification). Use when the user initiates a new stock position or asks to graduate a watchlist name to held.
---

# Initiate Position Skill (/initiate-position)

Usage: `/initiate-position <TICKER>`.

Coordinates the deterministic post-buy graduation in
`scripts/portfolio/manage_holdings.py` (`--init` / `graduate_new_holding`) with
author-owned thesis, decision-journal, and risk-policy updates.

## Boundaries

- Do **not** modify `position.constraints.maxWeight` or `data/analysis/risk_policy.json`
  without explicit user sign-off (`POSITION_CAP_IMMUTABLE` and `RISK_POLICY_IMMUTABLE`
  in `scripts/analysis/verify_thesis.py` enforce this).
- Never hand-edit pipeline-owned fields (`market.*`, `position.shares`, `derived.*`,
  `<TICKER>.history.json`, `index.json`, `alerts.json`).
- Preserve historical `WATCH` entries in `decision_journal` and `docs/thesis/<TICKER>.md`
  §8.2 — append the `BUY` entry rather than overwriting history.

## Workflow

### 1. Preflight

1. Confirm the position is recorded in `data/holdings_details.json` and
   `data/transactions.csv` (if not yet recorded, run
   `bin/holdings buy <TICKER> <shares> <price> --init`).
2. Check whether `data/analysis/<TICKER>.json` and `docs/thesis/<TICKER>.md` exist:
    - If **missing**, run `/watchlist-add <TICKER>` (or `/deep-research` + `/thesis-update`)
      first, then return here.
    - If **present**, continue to Step 2.

### 2. Run deterministic graduation

Run:

```bash
venv/bin/python -c "from scripts.portfolio.manage_holdings import graduate_new_holding; graduate_new_holding('<TICKER>')"
```

(Or `bin/holdings buy <TICKER> <shares> <price> --init` when recording the trade.)
This removes `<TICKER>` from `data/analysis/watchlist.json`, refreshes
`data/fund_data.json` and `data/holdings_baseline.json`, runs
`scripts.analysis.sync_configs --ticker <TICKER>`, seeds
`checkpoint:<TICKER>:*` via `scripts.analysis.scenario_checkpoints --ticker <TICKER> --apply`,
refreshes `data/analysis/alerts.json` via `scripts.analysis.risk_alerts --write`,
and prints remaining manual/agent follow-ups.

### 3. Update author-owned thesis & journal state

1. **`valuation/assumptions/<TICKER>.json`:**
    - Append a `BUY` entry to `decision_journal` with `date`, `shares_changed`,
      cost basis / funding source (e.g., trims), rationale for lifting any `WATCH`
      override, `alternatives_rejected`, `expected_outcomes`, `review_date`, and
      `artifact_path: "docs/thesis/<TICKER>.md"`.
2. **`docs/thesis/<TICKER>.md`:**
    - Update `- **Position**` header from `Watchlist: 0 shares ...` to
      `Live shares / portfolio weight: pipeline-owned — see data/analysis/<TICKER>.json (\`position\` block, synced from holdings by \`sync_configs\`) and the analysis lab. Do not hand-copy numbers here.`
    - Update §1.2 (`Thesis type`), §5.1 (if a `WATCH` override was lifted), and
      §6.1 (`Entry / add rules` for an active holding).
    - Prepend a `BUY` / position-initiation entry to §8.2 (`High-level update entries`).
3. **Visual / logo check:**
    - Ensure `assets/logos/<ticker>.png` exists and `TICKER_TO_LOGO_MAP.<TICKER>` is
      registered in `js/config.js` (otherwise the position donut slice renders without
      an icon).
4. **Cap & cluster sign-off (ask user before editing):**
    - If `position.constraints.maxWeight` is still `0.05` (`probation_watchlist`),
      propose the appropriate tier (`broad_etf` 0.30, `core_compounder` 0.25,
      `cyclical_or_discount` 0.15, or keep `0.05`) and ask for explicit approval.
    - If `<TICKER>` belongs in a `thematicClusters` entry in
      `data/analysis/risk_policy.json`, propose the addition and ask for approval.

### 4. Verify

Run:

```bash
venv/bin/python -m scripts.analysis.sync_configs --ticker <TICKER>
venv/bin/python -m scripts.analysis.risk_alerts --write
venv/bin/python -m scripts.analysis.verify_thesis --ticker <TICKER> --json
```

Confirm `passed: true`, `hardFailureCount: 0`, and zero unexpected `CAP_BREACH` alerts.
