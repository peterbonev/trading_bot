# R182-CANDLE-EVENTS-2 — causal context and paired screening

Parent: 4f3578739ee1966848bd867912ac0a0aef6aabd0. Additive implementation.
Existing R178 risk, R180 indicators and gate, H2G replay and 32-event detector
are unchanged. No broker connections, external inference or orders.

## Run (Node 24.11.1)

    node --test r182_candles/events.test.mjs r182_candle_context/*.test.mjs
    node r182_historical/cli.mjs freeze config.json files.json manifest.json
    node r182_candle_context/cli.mjs freeze manifest.json files.json context.json
    node r182_candle_context/cli.mjs score manifest.json files.json context.json report.json

Use H2F config and three canonical source JSONL files with receivedAt=null.
Both passes independently regenerate the R180 candidates, evidence, prefix
hashes and source audit; missing/changed candidates or source fail closed.
Freeze and independently retain the context and policy before outcome analysis.
Hashes bind content but do not establish when the operator froze it. The CLI
writes exclusively to new output files. No output is published on scan failure.

## Event interpretation

ContextBook wraps EventEvidenceBook without changing its R180 snapshot.
Directional events require at least 50 original indicator observations and
20 consecutive completed candles in their frame since the latest M1 gap.
R180 indicators are not themselves reinitialized: historical EMA/Wilder state
is retained. A fresh event is joined only to the snapshot at its own close.
It expires at the next completed bar of its frame, or any M1 gap. The next
higher frame is used if ready; unknown higher evidence is not affirmative
confirmation. A contrary ready higher-frame regime blocks local confirmation.

Directional momentum: MACD histogram and ROC agree in sign, RSI on correct
side of 50, DI agrees, ADX >=20, at least two of three momentum deltas agree
and MACD delta agrees. Fibonacci stage >=1 permits early warning; >=2 plus
local regime alignment and no directional Bollinger extension permits local
confirmation. Prior trend opposite to the event and a reversal family gives
CONFIRMED_REVERSAL; aligned prior trend gives TREND_CONTINUATION unless the
family is BREAKOUT, which receives BREAKOUT_CONFIRMED. Unknown prior trend
may receive DIRECTIONAL_CONFIRMATION, not reversal. R3/S3 is not proof of
reversal. Strikes remain observations. Neutral events remain compression or
volatility. M1 directional momentum with Fibonacci >=1 or directional band
extension flags a warning against the opposite position. This is not an exit
order, nor a separately validated exhaustion classifier. All thresholds are
initial research assumptions, not empirically calibrated.

## Paired independent-candidate evaluation

Three fixed rules: BASELINE (all R180 candidates), REQUIRE_M15_CONFIRMATION
(aligned confirmed M15, no confirmed opposition on M15/H1/H4), and
VETO_CONFIRMED_OPPOSITION (no confirmed opposition on M15/H1/H4). Overlapping
patterns collapse to directional presence per frame, not multiple votes.
M1 warnings are diagnostic only. This screen does not modify the trading gate.

Outcome: original candidate executable-side quote and original position size,
first observed stop/target hit or exact +15-minute executable-side quote,
including original estimated round-trip fee. Horizon direction correctness is
net-of-fee profitability at +15 minutes, separate from first-hit trade P&L.
Any >2-second path gap, session discontinuity or missing exact horizon leaves
that candidate missing; incomplete groups have null accuracy and P&L. Report
contains coverage, Wilson lower 95% bound, per-symbol rule results, incremental
net versus the corresponding baseline, and pattern-present/absent cohorts.
Pattern statistics are descriptive and overlap. No independent causal effect
or statistical significance is inferred. Screen does not include M1 protective
exits, shared margin, execution latency, liquidity or stressed costs. The H2G
portfolio replay must be applied in a subsequent stage before qualification.

## Actual tests

Node 24.11.1: 44/44 original pattern and context tests; 3/3 screening/CLI tests;
1/1 isolated gap regression. 48 passing tests across these runs, 10 new.
Earlier historical suites were not rerun. Raw fixture: EUR/USD 968851 quotes,
32280 engineered M1 warmup candles and 1 frozen long candidate; GBP/USD and
XAU/USD two dummy quotes each. No authentic historical data. Both rule arms
retained the candidate: M5 Three White Soldiers = early warning, M15 Three
Outside Up and H1 confirmed Hammer = continuation; H4 Bullish Engulfing,
Tweezer Bottom, Morning Doji Star and Inside Breakout Up = pattern only
(Fibonacci stage 0 at event time). Baseline and both filters each showed
$0.111 independent net, directional accuracy 1/1, Wilson lower bound ~20.65%,
incremental net $0. Gap variant (one quote removed at +4 seconds) kept the
candidate but marked outcome missing, net and accuracy null. The raw
integration fixture is long only; mirrored classification tests cover shorts.
All reports remain HOLD, qualified=false, ordersAuthorized=false. Next stage:
true portfolio-level deterministic comparison and M1 warning exit experiments,
followed by authentic 120-day historical evaluation of the pre-frozen rules.
