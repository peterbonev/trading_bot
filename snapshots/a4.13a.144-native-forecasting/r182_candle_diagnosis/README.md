# R182-CANDLE-EVENTS-9 — reversal diagnosis

Parent: 2b7e8c26c8b91f2ff12e9b61aa9d4055ce2b052f. Additive research only.
No original detector, fixed/adaptive deadline, risk, entry or exit change.

## Reproduction (Node 24.11.1)

    node --test r182_candle_diagnosis/diagnose.test.mjs
    node r182_candle_diagnosis/cli.mjs config.json ticks.jsonl new-report.json [focus-utc-epoch-ms]
    node r182_candle_diagnosis/experiment.mjs original
    node r182_candle_diagnosis/experiment.mjs long
    node r182_candle_diagnosis/experiment.mjs short

Fixture commands write exclusive JSON outputs in this directory; relocate
existing reports before rerunning. The scanner uses H2A canonical JSONL,
receivedAt=null and the original source audit. Report includes same common
15-minute grid target and fixed alerts, independent anchor transitions,
sequence transitions and a focused trace from 120 minutes before through
240 minutes after the supplied focus. Hashes bind design and grid rows;
retain the original report and source separately. No proof of authenticity.

## Diagnosis

The original XAU/USD fixture (1,011,601 quotes) reproduced the earlier
normalized source SHA-256 exactly. Common-grid metrics also reproduced:
447 eligible, 31 false positives, one false negative, zero true positives.
The independently labeled sustained reversal at 2025-01-23 12:00 UTC had
no bearish directional candle annotation in the preceding 60 minutes or
at that observation. The sequence was still bullish CONTINUATION. The
first opposing price barrier was reached at 12:30. During the next hour
there were 16 bearish HIGHER_FRAME_CONFLICT annotations and eight bearish
TREND_EXHAUSTION annotations (including higher frames); these are correlated
annotations, not independent episodes. H1/H4 alignment was lost at 16:00,
H1 regime became bearish at 18:00 and H4 aligned bearish on January 24 at
08:00. The existing sequence reinitialized TREND, never emitted a
REVERSAL_CONFIRMED transition. A higher-frame regime conflict is a veto in
context classification, whereas the old sequence expects supported opposing
M15/H1 signals and a pending reversal before changing direction. The fixture
reveals the mismatch in timescales; it does not prove that the gates alone
caused the missed forecast. There was no bearish candle evidence at onset.

## Separate anchor tracker

The diagnostic tracker retains the last aligned direction when H1/H4 diverge.
It requires >=50 observations and >=2 consecutive completed bars per anchor,
and current completed-frame timestamps. H1 opposition starts a 48-hour
bounded pending period (research assumption); later aligned H4 and H1 in the
new direction, with a new H4 close strictly after pending onset, records an
ORDERED_ANCHOR_REVERSAL. Simultaneous realignment is explicitly unsequenced.
H1 recovery cancels pending. A gap, session change or >4-second observation
lag resets it. Pending expires without extending. This is retrospective
higher-frame regime recognition, NOT early reversal forecasting, and NOT
candle-based confirmation. H1 can be neutral/unready during pending; the
tracker is not a continuous-persistence guarantee. The internal batch API
assumes trusted observer output. The ALIGNED state remembers a prior alignment
rather than guaranteeing both anchors are presently aligned. No orders.

## Actual experiments and tests

Original XAU/USD: 33,720 M1 bars, 1,011,601 quotes. Two extended mirrored
XAU/USD histories with five-day extensions: 39,480 M1 bars, 1,184,401 quotes
each. All three are development-only engineered histories; not independent
market samples. Total processed quote records 3,380,403. One ordered anchor
change per fixture, 14 hours from H1 opposition to H4 alignment, 20 hours
after the missed evaluation point. The original candle sequence confirmed
zero reversals in all three. Each fixture retained one missed sustained
reversal target, with no true positives. Extended bullish-to-bearish fixture:
831 eligible rows, 31 false positives. Extended bearish-to-bullish fixture:
852 eligible rows, 33 false positives. No profitability claim or portfolio
experiment here. Anchor tracking is an additive diagnostic and not a proposed
replacement for an early reversal signal.

Final regression 120/120 PASS: 112 prior tests (pattern, context, portfolio
CLI, sequence unit, reliability, calibration, volatility, common target) and
eight new tests. Earlier full portfolio and sequence raw-scan tests not rerun.
All inherited checksums verified. Remaining: evaluate local directional
warnings separately from higher-frame vetoes, design a causally valid
multi-stage candidate without calling conflict a confirmation, compare against
common targets and evaluate protective exits under unchanged execution costs.
Authentic 120-day historical data and empirical qualification remain HOLD.
No real orders, paid inference, broker connection, ProductOS, GitHub Actions
or HyperROOT changes. Main unchanged.
