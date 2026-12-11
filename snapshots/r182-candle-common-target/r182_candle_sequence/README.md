# R182-CANDLE-EVENTS-4 — causal cross-timeframe event sequences

Parent: b1b8dc4180e5e65ee7d1f47143a966518322df6b. Additive research observer;
existing detector, context, portfolio and R178/R180 code unchanged. No order
authority or trade admission changes.

## Reproduce (Node 24.11.1)

    node --test r182_candle_sequence/*.test.mjs r182_candles/events.test.mjs r182_candle_context/context.test.mjs r182_candle_portfolio/cli.test.mjs
    node r182_candle_sequence/cli.mjs source-config.json ticks.jsonl new-output-dir

Use the H2A canonical tick stream and source/session config for one symbol.
The scanner validates the source and aggregates completed M1 and higher bars.
It joins the existing context and exhaustion classifiers with the state
machine. Source-only timing and unverified recorded receipt timing are
explicitly distinct. Outputs: transitions.jsonl, audit.json (counts by state
and reason, source audit, final state AS OF the last completed candle), and
COMPLETE.json binding the source and transition hashes. Discard output without
the completion marker. Hashes prove content integrity, not authenticity.
Transition IDs form a deterministic linked digest chain, with evidence IDs
reproducible by rescanning the original data. No claim of independently
authenticated event evidence. The internal batch API accepts trusted observer
output; its structural checks and hashes are not a signature mechanism.

## State progression and safeguards

- Initialize TREND from matching H1/H4 regimes, >=50 indicator observations
  and >=2 consecutive completed bars per anchor. Context confirmation retains
  its original stricter 20-consecutive-bar requirement.
- Opposing supported/early M1/M5 event gives CORRECTION (30 minutes), or a
  qualifying M1/M5 exhaustion event gives EXHAUSTION (60 minutes), directly
  or after correction.
- A later confirmed opposing M15 event gives REVERSAL_PENDING (4 hours).
  Require a later H1 reversal/directional/breakout confirmation AND aligned
  H1/H4 in the new direction to switch direction to REVERSAL_CONFIRMED (4
  hours). A later aligned M15 confirmation gives CONTINUATION.
- During an active sequence, aligned M15 confirmation and the old H1/H4
  alignment can recover the original trend. Recovery has priority over
  same-batch lower-frame warnings. One transition per completed M1 close;
  contemporaneous signals cannot skip stages. Same-frame opposite actionable
  signals yield CONFLICT. Unsequenced M15 opposition also yields conflict.
- Repeated warnings do not refresh deadlines. Expiry resets UNKNOWN; a
  subsequent aligned anchor can reinitialize TREND, but this is not a
  certified reversal. CONFLICT may likewise reinitialize on a later aligned
  observation. Gaps, session changes or observation lag >4000ms reset active
  sequence; no state progression on that reset batch. At source end, state is
  historical as of last completed bar, not a current tradable signal.
- Adjacent declared session boundaries reset the context observer; nonadjacent
  gaps reset consecutive readiness but retain earlier indicator state, per
  ContextBook. This may lead to lengthy warmup or sparse confirmation on
  real calendars. All horizons and thresholds are experimental defaults.
- Evidence is processed per symbol; fresh current-close observations only.
  Reject duplicate/tampered/future/off-frame evidence and backwards clocks;
  latch STOPPED on invalid input. No pattern-only, neutral or higher-frame
  conflict annotation can promote a sequence.

## Actual validation

One final combined run on Node 24.11.1: 62/62 PASS (46 previous regression
tests plus 12 new state-machine tests, two full raw scans, one CLI test and
one clock-basis test). The 46 cover 38 original pattern tests, six context
tests and two portfolio CLI tests, not the whole historical suite.
Previous package checksums verified. All prior source files unchanged.

Each mirrored engineered EUR/USD and GBP/USD stream has 968854 quote records,
32295 completed M1 bars, 9524 interpreted/exhaustion signals and 683 state
transitions. Per fixture: 222 TREND initializations, 40 CORRECTION entries,
191 EXHAUSTION entries, 221 UNKNOWN expiries, nine CONTINUATION recoveries.
One exhaustion remained active at the final completed candle. At the final
scenario candidate+10 minutes, exhaustion was detected in the established
direction's opposite move. No pending or confirmed reversal appeared in the
raw fixtures. Both full reversal directions and later continuation were tested
with constructed signal batches, not raw-price regime reversals. The mirrored
fixtures are not independent market samples. The 221 expiries among 230
resolved episodes highlight selectivity/timeout calibration needs, not a
false-positive rate: there are no independently labelled outcomes.

## Remaining work

Build independent reversal/recovery outcome labels and measure detection
latency, false positives/negatives, unresolved episodes, timeframe coverage
and opportunity cost on pre-frozen held-out histories. Test a genuine complete
raw-price reversal, then run portfolio-level comparison before changing any
trading gate. True 120-day market history, XAU/USD full-stream validation and
broker contract/provenance remain HOLD. No real orders, paid inference,
broker connections, ProductOS, GitHub Actions or HyperROOT changes.
