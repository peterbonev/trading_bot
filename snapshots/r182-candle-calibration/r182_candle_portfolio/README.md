# R182-CANDLE-EVENTS-3 — portfolio-level candle rules

Parent: e9519430dac5319cf6102525be0b5e6347f1de1a. Research only. The R178
risk, R180 strategy, pattern detector and context classifier are unchanged.
The H2G historical engine gains an optional fifth argument {rule}; without it,
existing callers retain their original admission and execution behavior.

## Run (Node 24.11.1)

    node --test r182_candle_portfolio/*.test.mjs
    node r182_candle_portfolio/cli.mjs manifest.json files.json scenario.json design.json report.json

Use the H2F manifest, file map and scenario. Design is exactly {liquidity,rules};
liquidity is the H2G per-symbol assumed entry/exit quantity limit. Rules must
start with BASELINE, be unique and belong to the six fixed research rules:
BASELINE, REQUIRE_M15_CONFIRMATION, VETO_CONFIRMED_OPPOSITION, M1_PROTECT,
M1_EXHAUSTION, M15_AND_M1_PROTECT. Independently retain the design before
outcomes are inspected. The report hashes the design, not its creation time.
Each arm regenerates candidates and checks source audit. The mock-model path
cannot be combined with event policy. No actual model or broker is involved.

The event observer is separate from original candidate computation, resets at
session changes and expires on candle gaps. Entry rules are filters only, never
new candidate generators. A fresh adverse M1 event at a completed bar after
entry can latch a hypothetical exit; existing stop/target/Bollinger/gap/horizon
exits have priority. Pattern candles may begin before entry. The exit uses the
existing delay, observed executable bid/ask, assumed spread/slippage and partial
fill limits, with proportional fees, financing, margin and risk accounting.

Exhaustion requires an opposing reversal-family event, three preceding closes
in the old trend direction, existing regime still aligned with the old trend,
at least 50 observations and 20 consecutive frame bars, RSI retreat from >=60
(bullish trend) or <=40 (bearish trend), and at least two opposing momentum
deltas including MACD. These are engineering defaults, not fitted thresholds.
The comparison reports realized net and incremental net; unresolved positions,
entries or position gaps invalidate incremental net. This is not a full source
quality or statistical qualification. All reports remain HOLD.

## Local validation

Node 24.11.1: 46/46 regression tests (38 detector, six context, two earlier
historical CLI), 6/6 new portfolio tests, 2/2 new CLI tests. 54 tests passed
across these three runs. Other historical suites were not rerun. Initial raw
fixtures failed to enter because the first post-boundary quote breached the
existing Bollinger veto; only the test price ordering was corrected, not the
strategy. Initial and corrected logs retained.

Two independent mirrored synthetic fixtures, each 968854 primary quote
records and four dummy quotes for the other symbols, one frozen candidate per
fixture. EUR/USD long and GBP/USD short: risk-sized 500 units, 300 executed,
$12 peak margin, three 100-unit exits. Quote delay 100ms, entry delay 100ms,
exit delay 1000ms; adverse spread/slippage and $0.00015 financing; $0.0015
fees per trade. Results per fixture (rounded USD):

| Rule | Trigger minute | Realized net | Increment vs baseline |
|---|---:|---:|---:|
| BASELINE | 15 | -0.01386 | 0 |
| M1_PROTECT | 14 | -0.01086 | +0.00300 |
| M1_EXHAUSTION | 10 | +0.00114 | +0.01500 |

The first fill follows each trigger by 2 seconds of source time; final fill
by 6 seconds. M15 confirmation retained the single long candidate and matched
baseline. Opposition veto and combined policy have unit/empty-cohort CLI
coverage only, not nonempty full-stream comparisons. The mirrored price paths
were deliberately designed to exercise protective exits and are not independent
market samples. No claim of profitability, directional accuracy or best rule
on market data. Real-market 120-day data and walk-forward comparison remain
HOLD. Shared margin machinery is reused; the new raw tests exercise one
position per scenario, not concurrent portfolio contention. No broker orders,
paid inference, ProductOS, GitHub Actions or HyperROOT changes.
