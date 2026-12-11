# R95 — causal multi-timeframe observed-event candles

Independent broker/instrument/contract streams; R93 binary data plus R94 paired receipts. Research only; no orders or live connectivity. Python >=3.11, POSIX filesystem. Output immutable JSONL, header, rows, end counts and SHA-256 of header/rows. No DB or mmap. Streaming aggregation, memory bounded by input pages and active bars (same-millisecond groups can also consume memory). No performance benchmark yet.

- UTC half-open intervals, M1/M5/M15/H1/H4/D1. OHLC arrays in open/high/low/close order. Bid and ask reflect their own observed updates; midpoint is represented exactly by bid+ask with twice the price scale. Dukascopy paired events preserve same-ms order. Pepperstone independent sides use final update on each side per millisecond, count simultaneous-side batches as ambiguous; do not infer unobserved intramillisecond midpoint extrema or trade fills.
- Only causal quote observations, no pre-window seed, no forward-filled empty candles. For midpoint only, exclude missing-side, stale and crossed events. Default maximum age 1000ms is experimental, not calibrated; bid/ask own-side OHLC retains observed updates even if a pair is invalid. No volume sum: quote sizes are not executed trade volume.
- Larger frames aggregate observed M1 OHLC and quality counts. Leading partial higher frame flagged full_window=false; trailing incomplete higher frame not emitted. available_at_ms is the interval close, not measured provider latency. full_window means the requested calendar interval was processed, not that market data are complete. NO_EVENTS and SIDE_ONLY do not establish closed sessions. All rows market_coverage_verified=false. UTC daily alignment is provisional until broker calendar validation.
- Missing/corrupt R93 leaves block output publication. R94 requires raw digest linkage, pair receipts and consistent paired counts/timestamps. Integrity checks do not prove authenticated provenance. Output header identifies source stream/configuration; full source-page lineage manifest remains future work.
- No synthetic data committed. No credentials. No GitHub Actions.

Run after importing actual data (use exact original acquisition interval and span):
```bash
python r95/candles.py --root local_data --venue dukascopy_demo --symbol XAUUSD --contract demo_sample_v1 --start-ms 1795780800000 --end-ms 1795781400000 --span-ms 600000 --output local_data/gold-dukascopy.jsonl
```
For Pepperstone select the R93 spec identity, interval and span. Repeat independently for each symbol and broker.

## Executed locally
R95 15/15; R94 13/13; R93 24/24; R92 18/18; R91 13/13. Total 83/83 synthetic/mock tests. Includes R93/R94 integrated file-based replay, receipt/missing page rejection, idempotent output, exact midpoint, all six frame counts, causal boundaries, empty and stale quotes, aggregation. No real market data or profitability qualification.

Next R96: verified broker-specific trading calendar, market coverage and instrument equivalence audit; authenticated sample before 120-day bulk data. Then R97 Timestral warning-only + deterministic Fibonacci replay. Metals first, then Forex and stocks; existing $100 demo limits unchanged.
