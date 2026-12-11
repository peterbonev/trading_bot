# R182-CANDLE-EVENTS-8 — common-target deadline comparison

Parent: 77a7c258043cfa96bfaa0a8990b99c9a374e5219. Offline research only.
Changes to prior source are limited to EventSequence and SequenceObserver.
Fixed mode remains the default; old fixed-mode transition records retain their
original shape and hash construction. No trade admission, exit or risk change.

## Reproduction (Node 24.11.1)

    node --test r182_candle_common/common.test.mjs
    node r182_candle_common/cli.mjs config.json ticks.jsonl new-report.json
    node r182_candle_common/experiment.mjs EUR/USD
    node r182_candle_common/experiment.mjs GBP/USD
    node r182_candle_common/experiment.mjs XAU/USD
    node r182_candle_common/stress.mjs

The four fixture scripts write exclusive JSON outputs under this directory;
relocate existing reports first. CLI requires H2A canonical JSONL and config,
receivedAt=null, and publishes only after source validation. All reports HOLD.

## Design

One SequenceObserver computes the technical evidence and sends identical
current-close batches to the default fixed and optional adaptive EventSequence.
ATR14/ATR120 (simple mean true ranges, completed M1 only) uses the prior
volatility module, resetting on gaps/session boundaries. Low ratio <0.75
multiplies correction/exhaustion deadlines by 2, high ratio >1.25 by 0.5;
normal or unavailable volatility uses the original deadline. The multiplier is
frozen when a phase is entered, not updated within that phase. Pending and
confirmed reversal retain 240 minutes. A correction-to-exhaustion transition
can use the newly observed regime. Adaptive transition records identify mode
and observed regime. The callback receives a cloned batch, not mutable state.

Independent target: at each observed 15-minute grid close, require a complete
60-minute prior and future path within one continuous segment. The prior
return must reach 2 bps. The first future close to cross either +/-2 bps barrier
sets the outcome direction. A sustained outcome retains >=1 bp displacement
at the hit and next 14 closes and at the 60-minute endpoint. The intervening
retention after that run need not be continuous. Late hits unable to complete
the 15-close run are transient, not evidence of retracement. This is a fixed
close-price outcome definition, not actual trading returns or H1/H4 reversal.
Both arms use this exact target and the same eligible rows. Correction,
exhaustion and reversal-pending predict opposite their state direction while
reversal-confirmed predicts its new direction. Only unexpired states count.
Prediction is positive if it opposes the independently measured prior return;
wrong-direction alerts are reported separately. Sustained reversal is positive;
transient and continuation and no barrier are negative. Missing and neutral
paths are counted separately. Unknown state is no alert on eligible rows.
Completely unobserved grid times are not included in the row count; source audit
retains gap information. Rows are overlapping and not independent episodes.
No claim of statistical significance or predictive lift from changed labels.
Split at day 60, purging rows with forward endpoints crossing the cutoff or
120-minute lookbacks extending before the cutoff in holdout. This is not a
blind external holdout. Source, design and row hashes bind content only.

## Actual experiments

Three inherited engineered raw histories: 968401 EUR/USD, 968401 GBP/USD,
1011601 XAU/USD quotes. The fixed and adaptive alerts are identical on the
common eligible grid (358, 379, 447 rows respectively). False positives 31,
33, 31; true positives 0; false negatives 0, 0, 1. XAU/USD contains one
sustained reversal label which both methods miss. No positive reversal labels
in the mirrored FX fixtures. Nearly all bars normal volatility: 32160 EUR,
32160 GBP, 33593 XAU; 120 unavailable each; seven XAU HIGH. No LOW.

A fourth raw stress fixture (968401 EUR/USD quotes) preserves the original
opens/closes but changes high/low wick lengths by multipliers 0.2, 1, 6, 1
in repeating 120-minute blocks. Both arms share the modified raw prices and
identical independent close targets. 13355 LOW, 7233 NORMAL, 11572 HIGH bars,
120 unavailable. Common eligible rows 358; no positive sustained reversal
labels. Fixed: 31 false positives, 327 true negatives, FPR 8.6592%.
Adaptive: 39 false positives, 319 true negatives, FPR 10.8939%. Three false
predictions removed, eleven added. No improvement in positive detection can
be inferred. All four large fixture reports are development-only; the stress
fixture is a derivative of the EUR fixture, not an independent sample. Total
3916804 quote records processed across the four runs, not unique observations.
Retain fixed deadlines as reference, adaptive research only. A 14401-quote
synthetic holdout fixture verifies the common label and paired cohorts, but
not fully warmed H1/H4 reversal detection.

## Validation and blockers

112/112 PASS in final Node 24.11.1 regression run: 100 previous pattern,
context, sequence-unit, portfolio-CLI, reliability, calibration and volatility
tests plus 12 new deadline, target, paired scoring and CLI tests. Prior full
portfolio and sequence raw-scan tests not rerun. Parent archive checksums
verified before edits. Reports and logs included locally; not committed as
large generated data. Full raw-price H1/H4 reversal and real 120-day historical
qualification remain HOLD. No cost-adjusted portfolio replay of the adaptive
deadline policy in this stage. Reversal-forecast errors do not establish
whether protective exits would be profitable; assess separately with identical
frozen candidates, execution assumptions, and trade P&L. Next: test complete
raw-price reversal paths with longer regime changes, diagnose missed XAU
sequence, then evaluate fixed vs adaptive exit policy separately. No broker,
orders, paid inference, ProductOS, GitHub Actions or HyperROOT changes.
