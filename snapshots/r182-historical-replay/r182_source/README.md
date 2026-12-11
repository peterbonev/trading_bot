# R182-ALICE-H2A — lossless source sequencing and session quality

Parent: 70c8f68f082495123c4415193d67b43c16fb442e (R182H).
New offline adapter only. R180 gates, R182H scanner and scorer are not modified.
Node 22.16.0 compatibility: 13/13 new tests passed; prior suites not rerun.

    node --test r182_source/quality.test.mjs
    node r182_source/audit.mjs config.json sequenced.jsonl new_audit.json

## Interchange contract

Each line must be canonical UTF-8 JSON, exact keys in this order, final LF:

    {"seq":0,"at":1735689600000,"receivedAt":null,"brokerSeq":null,"bid":"1.100000","ask":"1.100010"}

- seq: contiguous capture ordinal from zero, not proof of broker completeness.
- at: observed source UTC milliseconds; equal timestamps allowed, reversed time rejected.
- receivedAt: actual recorded receipt UTC milliseconds, or null for the whole file.
  Non-null timestamps require synchronized source/receipt clock domains and nondecreasing
  receipt times. They must never be invented from historical source timestamps.
- brokerSeq: actual nonnegative safe-integer broker sequence, or null when unavailable.
  Mode UNAVAILABLE requires null; MONOTONIC permits jumps but flags them; CONTIGUOUS
  requires consecutive values. Choose only from documented semantics of the feed;
  per-symbol filtering may create legitimate jumps. No inferred sequence IDs.
- bid/ask: exact decimal strings up to nine fractional digits; no crossed quotes.
  Preserve native files independently; this format cannot describe arbitrary source
  encodings, sequence resets, nonnumeric IDs or timestamps beyond millisecond precision.

Config has exactly source (SYNTHETIC or ICM_DEMO_CLAIMED), symbol (EUR/USD,
GBP/USD or XAU/USD), start/end (UTC ms; M15-aligned start, 120-day window), sessions
(sorted nonoverlapping {start,end} half-open UTC intervals within the window),
calendarSha256 (external calendar artifact digest, not verified here), maxGapMs
(1..2000, inherited research threshold, not a broker SLA), brokerSequenceMode.
No implied weekend, holiday, DST, or maintenance calendar. Each broker/symbol
requires verified session intervals. Intervals must be independently complete;
the adapter cannot detect omissions in a supplied calendar. It binds the actual
intervals, config and normalized file bytes to separate SHA-256 digests.

Every quote is retained in order, even outside a declared session; those quotes
are flagged. No reordering, interpolation, deduplication, price adjustment or
trade execution. Open-session gaps include leading, interior, trailing and wholly
unobserved intervals. Closed-session duration is excluded. Exact M15 boundaries
are counted once per source timestamp; missing ones remain visible. A gap means
a gap in observed quote updates, not necessarily a broker outage. Session gaps
are not filled. Malformed input stops audit and produces no output file.

## Observed synthetic stress test (not a market backtest)

1,000,000 quotes, 500,000 duplicate-ms updates, distinct alternating bid prices;
556/556 exact open boundaries; zero open-session gaps, zero out-of-session quotes.
One artificial session of 500,000 seconds inside the 120-day envelope. No real
broker data, verified session calendar, paid inference, or broker orders.
The result remains HOLD even for clean synthetic input. Claimed broker source
and calendar provenance are always unverified. Receipt timestamps in this stress
test are artificial, so no latency result is qualified.

## Integration boundary and next step

Do not drop same-ms quotes to fit the original strict H scanner. H2A is a source
quality preflight, not a replacement minute builder, candidate exporter or
outcome scorer. H2B must use the same ordinal in causal candle formation,
entry-boundary selection, outcome paths and journal/receipt binding, including
same-time quote ordering. Then add latency-aware portfolio replay, shared
margin, latest-quote veto, and M1 protective exits. No production authorization.
Authenticated local IC Markets export, native source custody, verified contract
and session calendar, and observed clock/latency evidence remain blockers.
