# R182-CANDLE-EVENTS-5 — independent outcome reliability

Parent: c68cadd8fd6fa14e38377c45d6aa3f16e0f2307e. Additive only; previous
source checksums verified. No changes to trading admission or exit policy.

## Run (Node 24.11.1)

    node --test r182_candle_reliability/reliability.test.mjs
    node r182_candle_reliability/cli.mjs source-config.json ticks.jsonl new-report.json

Use the H2A canonical source config and JSONL for one instrument. Requires
receivedAt=null, i.e. source-clock counterfactual only. Full source audit and
row digest are included; output is exclusive and no report is published on
validation failure. The original source and design must be retained separately.

## Independent labels and fixed grid

PriceLabels imports no trading indicators, event classifications or detector
state. It operates on completed M1 midpoint closes. At every observed 15-minute
UTC grid close, compute the preceding 60-minute signed relative return. A move
of at least 2 basis points establishes the independent prior direction. In the
following 60 minutes, first close at least 2 bps against that direction labels
REVERSAL; first close at least 2 bps with it labels CONTINUATION. Neither is
NO_BARRIER. Insufficient prior movement is NO_PRIOR_TREND. Missing lookback or
any discontinuity in the entire forward path (even after a first hit) is
missing, not a negative label. Session boundaries reset paths. Grid points
absent from completed bars are reported separately as unobservedGrid against
strictly interior declared session grid points; they are not in the confusion
matrix. These are first-barrier outcomes, not sustained regime reversal or
trade returns. Floating-point comparisons are inherited research precision.

The evaluator records the detector's state before joining future labels. Four
fixed state-based reversal-alert rules: correction or exhaustion, exhaustion
only, reversal pending, reversal confirmed. First three predict the opposite
of the state direction, confirmed predicts the new state direction. An alert
counts as a reversal prediction only when it opposes the independent prior
price direction; directional mismatches are separately counted. Unknown or
conflict state counts as no alert on otherwise eligible paths and is reported.
NO_BARRIER is a negative for this particular binary target. Missing and neutral
paths are excluded with explicit counts. Precision, recall, FPR, FNR and mean
lead (minutes from grid close, not measured observation/decision latency) are
null when undefined. Multiple grid observations of a persistent alert are not
independent event episodes. Windows overlap, so no binomial inference or claim
of statistically independent observations. This measures a reversal-forecast
interpretation of warnings, not whether an exhaustion warning usefully exits
a trade or whether the state machine correctly identifies a temporary correction.

Chronological split at day 60 of declared 120-day envelope. Development requires
forward endpoint strictly before cutoff; holdout requires lookback start at or
after cutoff. Crossing windows are PURGED from both split groups; ALL remains a
diagnostic. Detector state may legitimately use earlier history. No fitting or
adaptive timeout selection implemented. Freeze research settings before real
holdout evaluation; hash integrity does not establish preregistration time.

## Actual validation

Node 24.11.1: final 73/73 PASS in one run (15 new reliability tests and 58
regression tests: 12 sequence unit, 38 detector, six context, two portfolio CLI).
The earlier sequence raw-scan tests and historical suites were not rerun.
Initial 13/13 run also passed. Two inherited synthetic fixtures each contained
968401 quotes, 32280 completed M1 bars, 2152 observed grid points. No unobserved
grid points. Both fall entirely within development. No authentic market data.

| Exhaustion-as-reversal forecast | EUR/USD | GBP/USD |
|---|---:|---:|
| Eligible | 358 | 379 |
| Missing | 8 | 8 |
| Neutral | 1786 | 1765 |
| True positive | 0 | 0 |
| False positive | 31 | 33 |
| True negative | 327 | 346 |
| False negative | 0 | 0 |
| False positive rate | 8.6592% | 8.7071% |

No positive reversal labels in these mirrored histories; recall is undefined.
No pending/confirmed reversal alerts. There are also 141/147 unknown-readiness
eligible rows. False positives are grid-level directional alerts against this
specific barrier target, not unique false exhaustion episodes. A separate
10801-quote engineered path around day 60 verifies nonempty development,
purged and holdout groups plus independent reversal labels. It does not
exercise a complete raw-price H1/H4 detector reversal (insufficient warmup).
No actual full holdout qualification or calibration. Next: richer independently
labelled raw price scenarios, episode-level detection delay and missed-event
matching, threshold/timeout sensitivity on development only, then locked
holdout and portfolio replay. Authentic 120-day data still HOLD.
