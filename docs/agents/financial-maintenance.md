# Maintaining the financial model

Start with the file you expect to change. In a fresh session, run these
commands from the repository root after [development setup](feedback.md#command-reference).

```sh
bin/agent context --files scripts/analysis/scenario_math.py
bin/agent model-map --files scripts/analysis/scenario_math.py --mermaid
make test-py FILE=tests/python/test_financial_examples.py
```

The first command includes the ordinary risk and review decision. Its
`finance` entries point to specification sections, owners, constraints and
scoped checks. `bin/agent route --files valuation/assumptions/TSM.json`
returns the same guidance without scanning imports. Change the
[domain table](../../scripts/agents/financial_context.py) when ownership moves.
Keep the mathematical definitions in the [financial specification](../fermat-pascal-kelly-system.md)
and study procedures in the [research guide](../operations/valuation-research.md).

## Trace one decision

```sh
bin/fund explain TSM
bin/fund impact --base main
```

Both commands write JSON to stdout. Keep traces local. Use a symbol in the
published index. The [report](../../scripts/diagnostics/model_report.py)
checks the dashboard publication manifest, reads the reviewed event plans and
rechecks the digests of the inputs it consumes. It computes each holding's
share of total marked USD equity before selecting a ticker. Missing positions,
inconsistent share counts, non-USD marks, future quotes and quotes older
than seven days at capture stop the comparison.

**Read the clock first.** This is an offline reconstruction. The default
clock is the latest observation in the publication, rounded up to the next
whole millisecond when necessary. An optional `--as-of` ISO timestamp with
UTC offset can advance the clock to test expiry. Earlier times would leak
information. Neither command refreshes inputs. For an inconsistent release
use the [guarded refresh procedure](../operations/valuation-research.md#scheduled-valuation-refresh).
A browser using fresh prices or a different book can reach another verdict.

1. Check `summary`, `asOf` and `sources`. Identify any eligibility or research hold.
2. In `inputs`, check EPS and price sources, the driver schedule, quote
   currency, event cases, yield units and the independent sizing deadline.
3. Follow `metrics.outcomes` through terminal EPS, price and total value.
   Compare `expectedCagr` with `geometricCagr`. For an event, the displayed
   cases combine branches. `kellyReturns` retains the distribution used for risk.
4. Inspect the unrounded multiple, mean CAGR and probability/return pairs
   under `python.unrounded`. Python's standard valuation can be unavailable
   while the browser has a reviewed event case.
5. Follow `gates` through thesis reasons, price bands, geometric hurdle,
   scaled sizing, cap, deadband and verdict. A target weight alone is
   insufficient to establish an action. For a rich-zone trim, the summary
   uses the reduced target. The gates retain both sizing values.
6. Check `sensitivity`. It reports the first detected verdict changes
   after independent price, growth, exit P/E and probability shifts. Verify
   the evidence for each input separately. A null threshold can miss a
   narrow reversal. Event paths and restricted calls have no standard scan.

## Compare a change

Use a **trusted local ancestor** as the base. The command executes its Python
and JavaScript in child processes using the current toolchain. It exports
source into a temporary directory under `scratch/` and leaves the checkout
in place. If local `main` is absent, `main` resolves to `origin/main`.
Use an explicit commit for a repeatable comparison.

Both revisions receive the same serialized, published configs, clock, flags
and weights. `publication` identifies the manifest. `frozenInputs` identifies
the comparison payload. Check the ticker list and `changes` for exact
before/after values, including transitions to missing values. A successful
exit means the report ran. **A behavior-preserving extraction should have
zero changed tickers.** For an intentional change, predict the direction
first and explain every affected output. Include the base, input digest and
results in review evidence.

The comparison runs Python `recompute_derived` and browser `computeMetrics`
and `evaluateTickerDecision`. It holds authored inputs fixed. Test changes
to data preparation, joint optimization, attribution, accounting and research
with their own fixtures. Run the scoped checks and the usual full gate.
Retain independent review and the [existing approval rules](parallel-work.md#review-policy-and-reports).

### Checks for returns and calibration

Run `TWRR_OFFLINE=1 make twrr-refresh` and `make twrr-validate` in a clean
review checkout when changing the ledger. Run
`venv/bin/python -m scripts.analysis.return_inference` to reconcile the
daily chain and check the shared comparison window. Review the
[archived unit exceptions](../data/twrr-data-pipeline.md#equity-returns-and-the-valuation-clock)
before interpreting the estimates. Check whether a peak drawdown or an
initial-wealth floor is being discussed with
`venv/bin/python -m scripts.analysis.portfolio_kelly --json`. Compare the
fixed weights and refits.

When changing date filters, remove future prices and resolutions in a
fixture and compare its earlier results with an explicit cutoff. Keep the
weekly monitoring path usable without the scientific Python stack. After
editing the analysis engine, run the guarded sync before verifying the full
manifest. Dashboard-only verification covers a smaller set of inputs.

## Dependency boundaries

`bin/agent model-map` generates JSON from the Python syntax tree on demand.
Use `--mermaid` for a diagram. A solid arrow points from an importer to
its dependency. A dotted arrow marks a function-local import. A file filter
shows direct neighbors. When a path has no matching Python module, the
financial owners supply the starting points. The exit code covers the whole
analysis tree even with a filter. Use `make depcheck` for browser imports.
Dynamic imports and artifact flows need separate inspection.

The [architecture tests](../../tests/python/test_financial_architecture.py)
check pure calculations, imports of the sync entry point and cycles.
The [graph checker](../../scripts/agents/financial_graph.py) names the
historical deferred edges excluded from cycle checking. Retire an exception
with its import. Move shared calculations down into a pure module when a
consumer would otherwise need the synchronization entry point.

## Decisions worth preserving

These records explain existing choices. For a policy change record the
economic reason, alternatives, consequences, test and condition for
reconsideration. Keep superseded research dated.

| Decision                                                               | Reason and consequence                                                                                                                                                                                                                               | Reconsideration and control                                                                                                                                                                                 |
| ---------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Apply a geometric guard after testing mean wealth                      | A positive mean can hide asymmetric loss. The example clears the price threshold but fails a 6.5% geometric hurdle.                                                                                                                                  | Compare alternative rules on frozen out-of-sample outcomes. Keep the [two benchmark cases](../../tests/python/test_financial_examples.py) together.                                                         |
| Separate per-share operations and cash                                 | Applying an earnings multiple to interest and adding cash again overstates exit wealth. Explicit zero exit cash removes the current credit. Repurchases affect per-share earnings once.                                                              | Reconcile a change of earnings basis with the cash and dilution examples and [operating model](../../scripts/analysis/burn_in.py).                                                                          |
| Keep valuation and sizing clocks independent                           | A still-valid scenario can remain useful while volatility is stale. Simultaneous expiry would hide the reason for withholding size.                                                                                                                  | Validate new evidence deadlines at the exact instant of expiry and during an event hold in the [snapshot tests](../../tests/python/test_valuation_snapshot.py).                                             |
| Freeze forecasts before observing results                              | Replacing a registered forecast with today's inputs introduces look-ahead bias. Research can propose changes only through review.                                                                                                                    | Require a dated promotion decision and paired observations. Exercise [point-in-time controls](../../tests/python/test_valuation_pit_controls.py) and [replay](../../tests/python/test_valuation_replay.py). |
| Share one Python calculation across sync, inference, replay and sizing | Importing the refresh job to compute a return couples independent users to providers. The browser still computes locally for live quotes.                                                                                                            | Revisit when the browser execution contract changes. Check [cross-language parity](../../tests/python/test_analysis_math_parity.py) and economic controls independently.                                    |
| Match the moments of the discrete GH-7 mixture                         | Independent mean-one multiplier variance enters total variance times the probability-weighted second moment of scenario gross growth. Normalize the seven multipliers and fit their variance by bisection. Retain and flag a binding scenario floor. | Revisit the annualized one-period interpretation when changing horizons. Check [moments](../../tests/python/test_kelly_math.py) and [engine parity](../../tests/python/test_analysis_math_parity.py).       |

## Evaluate a fresh agent

Use the [isolated trial workflow](parallel-work.md#measuring-changes) when
changing models or guidance. The [case suite](../../scripts/agents/evaluations.py)
pairs a geometric guard with its opposite control, asks for a cash correction,
checks vintage and promotion boundaries, and tests transitive consumers.
Only the prompt and synthetic files go to the candidate. The host grades
the response. Run `make test-py FILE=tests/python/test_financial_architecture.py`
to check the graders against known good answers and deliberate defects.

Compare case pass rates and elapsed time under the same suite and toolchain.
For real deliveries review repairs, human minutes, defects and reversals
in [agent feedback](feedback.md#record-delivery-and-subsequent-outcomes).
Keep missing observations unknown. Synthetic scores grant no approval.
