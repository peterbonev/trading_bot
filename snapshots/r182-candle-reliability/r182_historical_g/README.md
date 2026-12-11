# R182-ALICE-H2G — historical liquidity and delayed execution

Parent: 159cb800f9a558f7f8e481d1b653387f830622b8 (H2F).
Status: PASS_SYNTHETIC_ENGINEERING / HOLD_REAL_HISTORY_AND_QUALIFICATION.
The R178 risk and R180 technical modules remain unchanged. H2F replay has an
optional fourth execution-policy argument. Default H2F behavior retains its
execution rules; ENTRY and EXIT diagnostic rows now also expose quantities.

## Run locally (Node 24.11.1)

    node --test r182_historical/replay.test.mjs r182_historical/cli.test.mjs r182_historical_g/integration.test.mjs r182_historical_g/cli.test.mjs
    node r182_historical/cli.mjs freeze config.json files.json manifest.json
    node r182_historical_g/cli.mjs run manifest.json files.json scenario.json policy.json report.json
    node r182_historical_g/cli.mjs compare manifest.json files.json scenario.json policy.json paired.json

Use the H2F config, file and scenario contracts. The H2G CLI takes a single
scenario object, not an array. policy.json has exactly liquidity and decisions.
liquidity maps each of EUR/USD, GBP/USD, XAU/USD to {entryQty,exitQty}; these
are finite nonnegative assumed per-observed-quote contract-unit ceilings,
not measured depth or available volume. Zero blocks the respective fill.
Entry uses a single immediate-or-cancel-style opportunity, rounded down to the
instrument's quantity step and respecting minimum size; unfilled quantity is
cancelled. Exit can fill successive quantities on observed quotes; the initial
trigger is latched. Closed-session quotes cannot execute. When no exit liquidity
is assumed, the unresolved position is retained and flagged. This is not a
queue, market-impact or broker execution model.

Set decisions=null for deterministic replay, including ICM_DEMO_CLAIMED
historical source labels. To compare with a mock gate, use decisions={manifestId,
rows}, each row exactly {id,verdict,reservedNanoUsd}, complete over the frozen
cohort, no duplicate IDs. Verdict APPROVE, REDUCE, REJECT or HOLD. Attempted
mock decisions reserve at least 40960000 nanodollars; unattempted HOLD can be
zero. These are synthetic inputs only. Real historical source labels are
explicitly refused by the mock path. Decision delay is a single scenario
assumption, not recorded inference time. The comparison copies the decision
bundle before replay and binds its digest; independently freeze the bundle
before outcomes are inspected. It is not proof of actual model output or timing.

Both comparison arms use the same source, liquidity, entry/exit delay, spread,
slippage and financing, except that deterministic decision delay is zero and
inference reservations are zero. REDUCE uses the existing smaller risk budget.
Fees, margin, planned risk and financing follow the closed and remaining
quantities. Realized P&L excludes unresolved exposure; do not treat a report with
open positions as a completed portfolio return. All outputs remain HOLD.

## Actual tests

Node 24.11.1: original 8/8 H2F tests passed, 4/4 H2G integration/unit tests
passed across the initial and corrected runs, 1/1 H2G CLI test passed. The first
short integration assertion expected a pre-liquidity quantity of 600; financing
reservation correctly reduced it to 500. Only that test expectation was
corrected and its isolated rerun passed. The earlier full run had 11 passes and
one failed assertion. The earlier 37 H2A-E tests were not rerun. Logs include
initial full run, corrected short rerun and CLI run. All prices are engineered.

Short fixture: GBP/USD, frozen short candidate; 500 units risk-sized, 300 units
filled at 1.083843722, $12 peak margin. Target triggered at candidate+8000ms;
three 100-unit exits at +10000, +12000 and +14000ms at 1.083753722, worse than
the target. Fees $0.0015, financing $0.0002, realized net $0.0253. No residual.

Long gap fixture: EUR/USD, 600 units, target triggered at +8000ms; next quote
+20000ms, observed bid 1.115846278 below stop, realized loss $0.189. Data gap
blocker retained, not an idealized target fill. Same-cohort mock REJECT arm
made no trade and reserved $0.04096; incremental realized result +$0.14804.
One deliberately engineered outcome is not evidence that a gate improves
performance or that actual inference is available.

## Remaining gates

Full real 120-day broker-specific data, verified calendar/contract/fee/swap
schedules, authentic measured liquidity and latency, variable slippage,
partial-fill rejection and market impact, margin-call/stop-out simulation,
full historical paired model qualification and observed broker execution
remain unqualified. The new comparison supports synthetic mock decisions only.
No external API, broker login, actual orders, paid inference, ProductOS or
GitHub Actions. HyperROOT final pass only. The existing main branch is unchanged.
