# R182-CANDLE-EVENTS-1 — causal candlestick events

Parent: 947c9d5cbece118563c46ae3cf61592f78e763de (H2G).
Additive offline event observer; R178/R180/H2G source unchanged. No broker,
model, order interface or trade admission changes. 38/38 tests passed under
Node 24.11.1; previous H2G archive checksums verified, prior tests not rerun.

## Run

    node --test r182_candles/events.test.mjs
    node r182_candles/cli.mjs source-config.json ticks.jsonl new-output-directory

The single-symbol source config and canonical tick JSONL follow H2A. Run once
per EUR/USD, GBP/USD and XAU/USD. The scanner uses SourceQuality, SequencedMinutes
and the unchanged R180 EvidenceBook, emitting M1/M5/M15/H1/H4 events only when
complete bars are available. events.jsonl is streamed, audit.json contains counts
by timeframe/pattern and source audit, COMPLETE.json binds source and event
hashes. Reject incomplete outputs. In this historical scanner observedAt is the
source timestamp of the closing observation, not measured receipt time; the
observer API accepts a separately supplied causal observation timestamp.

EventEvidenceBook.push(bar, observedAt) returns {emitted,events}; snapshot(at)
retains the original R180 snapshot contract. CandleEvents(symbol,frame) also
accepts individual completed bars. Each instance retains at most seven bars:
up to four pattern bars and three preceding context bars. Gaps reset the window;
invalid/future/repeated bars or backwards observation clocks latch STOPPED.
Events are immutable, independently identified by SHA-256, with symbol, frame,
pattern, family, direction (-1/0/+1), length, startAt, at, observedAt, priorTrend,
context, barSha256 and ordersAuthorized=false. Simultaneous overlapping events
are deliberately preserved; do not treat them as independent votes.

## Pattern rules

2 bars (14 labels): engulfing, harami, harami cross, FX piercing/dark cloud,
tweezers, confirmed hammer/shooting star (each directional pair), inside/outside.
3 bars (12): FX morning/evening stars and doji variants, three inside/outside,
three white soldiers/black crows, inside breakouts.
4 bars (6): directional three-line strikes, confirmed FX stars, compression
breakouts. Strike direction describes the fourth candle, not a forecast.

Rule thresholds are research defaults: long body >=55% of candle range;
small body <=35% of reference body; doji <=10% of own nonzero range; tweezer
extreme tolerance <=5% of largest candle range; star penetration >=50% of
first body. Hammer/shooting confirmation uses a >=2-body rejection wick,
opposite wick <=0.5 body and a second close past the relevant extreme.
Star and piercing rules are explicitly FX-adapted, not exact TA-Lib equivalents.
Custom breakout/confirmation labels are not conventional standalone patterns.
A three-close strictly monotonic prior trend is separate from pattern geometry;
unknown/flat context is not confirmation. No confidence probabilities assigned.

## Validation and remaining work

30 directional positive fixtures, one neutral-pattern test (two labels), and
seven tests for prior context, gaps/rejections, near misses, unchanged R180
snapshots/multi-frame aggregation, raw tick reconstruction, CLI integrity and
observation clock rollback: 38/38. One fixture index was corrected after adding
the hammer pair; full rerun passed. No full authentic-market scan or statistical
performance test has run. The observer and offline scanner are integrated with
R180 aggregation, not the existing historical trading gate. Next: event-to-
Fibonacci/MACD/RSI/Momentum/Bollinger context joins and pre-registered paired
baseline versus event-aware evaluation on historical data before enabling any
trade veto/entry/exit changes. No GitHub Actions, paid inference, real orders,
HyperROOT changes or broker connections. All output remains unqualified.
