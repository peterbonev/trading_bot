# R182-CANDLE-EVENTS-6 — event and episode reliability calibration

Parent: bc29356306cce85df373e1d8d000daffc52bdd8a (Candle Events 5).
Additive offline research; previous source checksums verified unchanged.

## Reproduce (Node 24.11.1)

    node --test r182_candle_calibration/calibrate.test.mjs
    node r182_candle_calibration/cli.mjs source-config.json ticks.jsonl new-report.json
    node r182_candle_calibration/experiment.mjs EUR/USD
    node r182_candle_calibration/experiment.mjs GBP/USD
    node r182_candle_calibration/reversal.mjs

The last three commands generate synthetic fixture reports at exclusive paths
inside r182_candle_calibration. Remove or relocate existing generated reports
before rerunning. Use H2A canonical JSONL, a 120-day source configuration and
receivedAt=null. Retain the source files separately. The scanner aggregates
completed M1 bars, uses the unchanged sequence observer, collects event
onsets and evaluates independent future midpoint closes. No live execution,
inference, trading gate or state-machine timeout change.

## Research design

Each directional pattern occurrence is a row grouped by timeframe and pattern
within one instrument; its context classification is retained in the row.
Neutral compression/volatility occurrences are counted separately, not
assigned an invented direction. Overlapping patterns and horizons are
correlated; counts are not independent samples. Episodes start on the first
correction or exhaustion transition, not every repeated warning. An upgrade
within an episode does not create another onset. Terminal transitions and
gaps are recorded. Episode direction opposes the sequence direction at onset.

The first +/-2 basis-point close barrier relative to the onset price gives
FAVORABLE or ADVERSE relative to the pattern/episode direction. A fixed
common complete 120-minute forward window is required even if a barrier was
hit early. The four horizon results are 15, 30, 60 and 120 minutes; no hit at
the selected horizon is NO_BARRIER. Missing paths remain missing at every
horizon. This is a directional price-path study, not sustained trend labels,
trade P&L, or executable bid/ask returns. Floating-point comparisons at exact
barriers can differ by one observation due to numerical precision.

Development selection requires at least 20 eligible rows and at least five
favorable and five adverse first hits by 120 minutes. Utility is
(favorable - adverse - 0.25 * noBarrier) / eligible. A strictly improved
candidate relative to 60 minutes is selected; ties among improvements choose
the shorter horizon. Insufficient evidence or no improvement retains 60.
These are candidate evaluation horizons, not replacement state-machine TTLs.
Negative absolute utility can still yield a relative improvement; never
interpret selection as qualification. No multiplicity adjustment, volatility
normalization or statistical confidence is claimed. Development requires the
120-minute endpoint strictly before day 60; holdout requires the 60-minute
lookback to begin at or after day 60. Other rows are purged. Earlier indicator
history is retained. The output seals selected intervals derived from only
development rows and reports holdout results separately, but the same process
has access to both sets. This does not prove a genuinely blind holdout or
external preregistration. Independently retain the design and selection
before any real holdout access.

Independent hourly evaluation windows use the previous 60-minute close return
of at least 2 bps and first opposing barrier over the next 60 minutes, with
the same common 120-minute completeness gate. Match at most one chronological
episode onset of the correct direction within the window strictly before the
opposing hit. An onset before the window is not matched. Recall is matched
positive windows / all eligible positive windows, null if no positives.
Report missed positive windows and lead in source-bar minutes, not execution
latency. Disjoint hourly target windows may still share historical lookback
and completeness periods. This is not a full sustained-reversal detector
qualification or an episode false-positive-rate estimate.

## Actual local results

Final combined Node 24.11.1 run: 85/85 PASS (12 new tests, 73 earlier detector,
context, sequence-unit, portfolio-CLI and reliability tests). Earlier full
portfolio and sequence raw-scan tests were not rerun. Initial failures were
two exact-floating-barrier fixture assertions and two insufficient-lookback
split fixture attempts. Only fixture expectations/data were corrected; final
regression passed. Logs preserved.

EUR/USD and GBP/USD: 968401 quotes each, 32280 completed M1 bars, 7146
directional pattern rows and 199 neutral observations each, 87 observed
pattern/timeframe groups each. 26 directional rows per instrument lack the
complete forward window. 30 candidate intervals changed per instrument:
29 to 120 minutes, one to 15. 55 groups insufficient and two retained the
baseline despite adequate data. 230 episodes each (40 corrections, 190
exhaustion), 221 expiries and nine recoveries. One exhaustion outcome missing.
At 60 minutes the exhaustion favorable/adverse/no-hit counts are 1/13/175
(EUR) and 1/15/173 (GBP). At 120 minutes they are 37/40/112 and 39/40/110.
The selected exhaustion horizon improves relative utility but absolute
utility remains negative. Hourly development matching has 88 EUR and 93 GBP
windows, no positive reversal labels. Both streams are mirrored engineering
fixtures, not independent samples or actual broker history.

XAU/USD: 1011601 artificial quotes, 33720 M1 bars, 7442 directional pattern
rows, 233 episodes, 89 pattern/timeframe groups. A 24-hour extension with
two hours of upward motion followed by downward motion produced one positive
independent reversal window; one matching episode onset preceded the barrier
by 29 minutes. 112 hourly development windows including two missing paths.
No REVERSAL_PENDING or REVERSAL_CONFIRMED transition appeared. This is a
successful functional warning match on one engineered case, not validated
full H1/H4 reversal recognition. Initial XAU fixture had no positive labels;
the designed reversal path was strengthened for functional coverage. All three
large histories are development only. A separate 16201-quote fixture around
day 60 validates development/purged/holdout groups and missed positive
holdout outcome accounting, without enough warmup to qualify the detector.

Reports and logs are included in the offline package, not committed as large
generated files. Remaining: full raw H1/H4 sequence validation, separate
sustained reversal/recovery labels, volatility-aware calibration, independent
development/holdout artifacts, cost-aware portfolio qualification and genuine
120-day historical data. Status HOLD, qualified=false, ordersAuthorized=false.
No broker connections, paid inference, real orders, ProductOS, GitHub Actions
or HyperROOT changes. Main is unchanged.
