# R182-CANDLE-EVENTS-7 — volatility-normalized sustained outcomes

Parent: af80cff8c720b3507d29a28fe44fecc926396601. Additive research only.
Existing source checksums verified; no detector, state-machine TTL, entry,
exit, position sizing or risk gate modified. All results remain HOLD.

## Reproduce (Node 24.11.1)

    node --test r182_candle_volatility/volatility.test.mjs
    node r182_candle_volatility/cli.mjs source-config.json ticks.jsonl new-report.json
    node r182_candle_volatility/experiment.mjs EUR/USD
    node r182_candle_volatility/experiment.mjs GBP/USD
    node r182_candle_volatility/experiment.mjs XAU/USD

The fixture commands create exclusive JSON report paths in this directory.
Relocate existing reports before rerunning. The scanner accepts H2A canonical
sources with receivedAt=null, audits quotes, and retains source and design
hashes. Each report contains event, episode and independent hourly grid rows,
counts, partitions and volatility-regime summaries. The original source must
be retained independently; hashes are not proof of authenticity.

## Fixed research design

True range uses the previous completed M1 close. ATR14 and ATR120 are simple
means of the latest 14 and 120 true ranges, respectively, not Wilder smoothing.
At least 121 consecutive completed bars are required. Gap/session resets both
ATR windows. Missing or zero ATR is unavailable. At the event's completed
candle, freeze the ATR ratio and a barrier max(8 * ATR14, 0.5 bps of close).
Ratio below .75 selects 120 minutes, above 1.25 selects 30, otherwise 60.
These choices are proposed outcome horizons, NOT runtime state deadlines.

Compare three label definitions on the same complete 120-minute price path:
fixed (2 bps / 60 min), normalized (ATR barrier / 60 min), adaptive (ATR
barrier / ratio-dependent horizon). The first close crossing either barrier
sets the direction. Sustained requires at least half the barrier displacement
at the hit and the next 14 closes, and at the horizon endpoint. It does not
require uninterrupted retention between that initial run and the endpoint.
A first hit too late to establish the 15-close run is classified transient,
not proof of a subsequent price retreat. All first hits without retention
are transient; later opposite crossings do not replace the first-hit label.
The study does not measure continuous intrabar movement, executable returns,
H1/H4 regime reversal or actual market fills. Missing ATR or a discontinuity
anywhere in the common forward window excludes the same row in every arm.

Directional patterns, first correction/exhaustion onsets, and independent
hourly opposing-prior-move observations are separate groups. Hourly grid
eligibility uses a 60-minute prior displacement of at least 2 bps of the
current close; it is not dependent on detected patterns. Development/holdout
split at day 60, purged for maximum 120-minute lookback and forward horizon.
No parameters fitted; no genuine held-out market data. Utility = (sustained
favorable - sustained adverse - 0.25 * (transient favorable + transient
adverse + no barrier)) / eligible. Because the arms use different outcome
labels, utility differences describe label sensitivity, not predictive lift,
strategy profitability or statistical evidence of improved reliability.
Overlapping patterns and price paths are not independent samples.

## Actual experiments

Three inherited engineered histories: EUR/USD and GBP/USD 968401 quotes
and 32280 M1 bars each; XAU/USD 1011601 quotes and 33720 M1 bars. Total
2948403 quotes. All development, no eligible holdout. Pattern observations:
7146 EUR, 7146 GBP, 7442 XAU. Eligible common cohorts: 7110, 7110, 7408.

| Instrument | Fixed sustained favorable | Normalized | Adaptive |
|---|---:|---:|---:|
| EUR/USD | 477 | 1233 | 1233 |
| GBP/USD | 522 | 1233 | 1233 |
| XAU/USD | 741 | 1500 | 1498 |

Pattern utility fixed/normalized/adaptive: EUR -0.17215/-0.07764/-0.07764;
GBP -0.16466/-0.07764/-0.07764; XAU -0.13145/-0.04033/-0.04067. Nearly
all patterns were NORMAL (7136, 7136, 7430); two XAU HIGH and ten missing
ATR in each instrument, no LOW. Adaptive horizons are not qualified.
A separate 21601-quote, 720-minute raw regime-switch fixture exercises all
three regimes with eligible pattern counts LOW 128, NORMAL 161, HIGH 71.
Fixed utility by regime -0.11133/-0.02795/+0.09859; adaptive
-0.12891/-0.25000/-0.24296. Counterexample retained; no promotion of ATR
parameters. A separate 14401-quote synthetic holdout path validates an
independent sustained opposing-price label, not a fully warmed detector.
The full raw-price H1/H4 reversal transition remains unverified.

Final combined Node 24.11.1 run 100/100 PASS: 85 earlier detector, context,
sequence-unit, portfolio-CLI, reliability and calibration tests, plus 15 new
volatility tests. Earlier full portfolio and sequence raw-scan suites were
not rerun. Initial 13/13 tests and 98/98 regression also passed. All fixture
reports and logs included in archive, not committed as large generated data.

Next: freeze independently labeled target, compare detection rules against
that same target, test genuine raw H1/H4 transitions, then evaluate fixed vs
volatility-adjusted runtime deadlines under identical execution-cost and
portfolio assumptions. Authentic 120-day historical data and contract
provenance remain HOLD. No broker connection, paid inference, real orders,
ProductOS, GitHub Actions or HyperROOT changes. Main unchanged.
