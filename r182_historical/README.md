# R182-ALICE-H2F — historical-only execution adapter

Parent: cbb68e5ddc21c38296aed32b8f4aba352de9dd51 (H2E).
Status: PASS_SYNTHETIC_ENGINEERING / HOLD_REAL_HISTORY_AND_QUALIFICATION.
This separate research engine reuses the unchanged R178 risk core, R180
indicators/gate and H2B-D quote, candle, veto, capped-risk and exit functions.
No broker access, model inference, order interface or scheduler is used.

## Offline input and execution

From the repository root, Node.js 24.11.1:

    node --test r182_historical/replay.test.mjs r182_historical/cli.test.mjs
    node r182_historical/cli.mjs freeze config.json files.json manifest.json
    node r182_historical/cli.mjs run manifest.json files.json scenarios.json report.json

The config and file maps follow r182_offline/README.md and r182_source/README.md.
All three symbols share one 120-day envelope and the same source label:
SYNTHETIC for engineered fixtures or ICM_DEMO_CLAIMED for separately obtained,
unverified IC Markets data. Do not relabel real data as synthetic. The adapter
requires receivedAt=null on every canonical JSONL record; use a different
observed-receipt adapter if actual receipt timing is available. Preserve source
ordinals and broker sequences when known; do not manufacture them. Raw provider
files, normalized files, contract specification and session calendar should be
sealed independently. No actual historical broker export is bundled.

Each scenario has exactly name, quoteDelayMs, decisionDelayMs, entryDelayMs,
exitDelayMs and costs. Delay values are integer milliseconds from 0 to 60000;
the original 2-second quote freshness and 15-second decision expiry still
apply. costs maps EUR/USD, GBP/USD, XAU/USD to objects with exactly
extraHalfSpread, entrySlip, exitSlip (nonnegative absolute instrument price
units, not pips), financing (sorted UTC events with at, longUsdPerQty,
shortUsdPerQty). Financing values are nonnegative USD debits per contract unit
and can encode a multiply charged rollover. No financing credits are modeled.
A zero-cost symbol example is:

    {"extraHalfSpread":0,"entrySlip":0,"exitSlip":0,"financing":[]}

scenarios.json contains an array of 1–20 scenarios with unique names. Specify
and independently seal the scenario set before outcomes are examined. The CLI
records its JSON.stringify SHA-256 and each individual scenario digest, but
cannot establish when they were chosen. Output paths must be new. Canonical
JSONL reader checks exact byte format and final newline; every replay recomputes
and checks the source audit and frozen candidate IDs. JSON numeric calculations
use the existing floating-point risk engine. These are not accounting-grade
fixed-point monetary records.

## Execution assumptions and safeguards

- Source receipt timestamps stay null. Simulated receipt time is source time
  plus a constant scenario-wide quote delay; same-source-ms order is preserved
  by ordinal. Cross-symbol ties use fixed EUR/USD, GBP/USD, XAU/USD priority.
- Causal M1 bars use original bid/ask midpoint, not stressed prices. Entry
  candidates are frozen from the first observed exact M15 boundary quote,
  after full indicator warmup and with a 15-minute horizon inside its session.
- The scenario widens the observed bid/ask spread symmetrically. Entry uses the
  adverse side plus configured slippage, after the decision and entry delay on
  a later quote. Intervening quotes must pass the original latest-quote veto.
  Shared margin and aggregate planned risk use the inherited 25%/0.25% caps.
  Entry size cannot exceed the original plan; exit slippage and planned
  financing are reserved in the cost-adjusted risk calculation.
- The first stop, target, M1, gap or horizon exit trigger is latched. Zero
  exit delay executes at that observed quote; positive exit delay waits for a
  later observed quote at or after the simulated due time. No fill during a
  declared closed session, no invented stop/target price, no interpolation.
  Gaps and unresolved positions produce explicit blockers. Delayed exits,
  gaps and additional financing can exceed planned stop risk; it is not a
  guaranteed loss ceiling. No broker liquidation/margin-call model.
- Financing debits occur on source-time events strictly after entry through
  exit inclusive. All fees, financing and adverse slippage are reported for
  closed positions. Slippage is already embedded in fill prices; the diagnostic
  slippage total must not be subtracted again. Spread is embedded too.
- Deterministic counterfactual only; the decision delay is a scenario parameter,
  not measured inference latency. H2E's model/journal path remains synthetic
  only. There is no model decision on real historical evidence in H2F.

## Actual compatibility results

Node 24.11.1: 7/7 replay tests and 1/1 CLI test passed, separately. Previous
H2E checksums verified before development, but its 37 tests were not rerun.
The large test froze one engineered EUR/USD candidate with 968853 raw quote
records and two dummy records per other symbol; the same cohort was replayed
under three scenarios. The historical-claimed source label was tested only
with tiny artificial rows, not a market history.

| Scenario | Qty | Margin | Net USD |
|---|---:|---:|---:|
| No additional stress | 600 | 24 | 0.11100 |
| 100ms quote, 500ms decision, 100ms entry, 1000ms exit delay, cost stress | 500 | 20 | 0.09190 |
| 15000ms decision delay | 0 | 0 | 0 |

Stress parameters for EUR/USD: extraHalfSpread=0.0000001,
entrySlip=0.0000002, exitSlip=0.0000003, long financing debit=0.0000005 USD
per unit at candidate+6000ms. The target triggered at source+8000ms and the
exit was simulated at source+10000ms (receipt clock+100ms). Financing debit
0.00025, adverse slippage diagnostic 0.00025, round-trip fee 0.0025 USD.
The stress fixture retained the same source prices across the trigger and
exit interval. Both directions' cost calculations passed unit tests; the new
historical adapter's full-size integrated trade test is long-only. The earlier
H2E raw short-side M1 test is separate. CLI verified source mutation rejection,
scenario-set hashing, exclusive outputs and duplicate-name rejection.

## Remaining gates

Full authentic 120-day broker-specific data, independently verified calendar,
contract, fee and swap schedules, and realistic latency/slippage calibration
are unavailable in the tested handoff. The strict 2-second observed-gap and
exact-boundary policy may make genuine market coverage too sparse. A genuine
historical replay, coverage diagnostics, historical-only paired outcome/model
qualification, and full stress tests for shorts and gap/delayed-exit price
changes remain required. Liquidity/depth, partial fills, rejection, margin
calls, variable latency, swaps credits and broker-specific trading rules are
not simulated. All scenarios remain HOLD, qualified=false, ordersAuthorized=false.
No ProductOS, GitHub Actions, paid inference, real orders, or HyperROOT changes.
