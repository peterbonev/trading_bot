# Paired H1 anonymous acquisition gate — A169A.12h.8e.7b

Required sample: at least 101 distinct completed UTC H1 bars, each with explicit bid O/H/L/C and ask O/H/L/C from the same feed. No reconstructed ask from a spread, no midpoint substitution, no forward filling. Caller supplies reviewed market calendar and explicit decoder clock/divisor. Full scheduled hours only; partial session hours excluded; every scheduled full hour in the chosen sample must be present. Tick-derived bars additionally require 60 observed M1 minutes and bounded quote gaps including hour edges. Structural PASS is neither source authentication nor training/SL/TP replay authorization.

## Actual access results (2026-12-13)

| Source | EURUSD | GBPUSD | XAUUSD | XAGUSD | Disposition |
|---|---|---|---|---|---|
| Dukascopy legacy monthly BID/ASK | Both timed out | Not individually tested on legacy monthly | Legacy hourly 503 in earlier audit | Not individually tested on legacy monthly | All 8 Jetta alternate H1 side requests returned 403; raw HOLD |
| FXCM H1 week 2, 2018 | Compressed response | Compressed response | 404 | 404 | Forex gzip decode HOLD; tick access requires request |
| HistData January 2024 Generic ASCII tick | Public form lists ZIP | Public form lists ZIP | Public form lists ZIP | Public form lists ZIP | POST, ZIP and lineage HOLD |
| EV Trading Labs H1 2025 | Compressed response | Compressed response | Compressed response | Compressed response | Paired schema documented; byte integrity/count HOLD; same Dukascopy lineage |
| Candl public H1 export, Jan 6–17 2025 | Timeout | Timeout | 400 | 400 | Mixed lineage/synthetic asks excluded |
| Biquote latest H1 limit=200 | 169 | 169 | 169 | 169 | 168 closed per instrument, midpoint only; no paired H1 |
| AlgoSpecial Jan 1–15 2025 H1 | 242 | 242 | 231 | 404 | Single OHLC + spread; ask candles absent |

Biquote maximum 1000-tick request (actual returned count/valid paired records/span): EURUSD 130/130/134 s (ScoreCM.com); GBPUSD 124/124/62 s (Broker 1); XAUUSD 137/137/92 s (ScoreCM.com); XAGUSD 137/137/197 s (Broker 1). All batches occupy just one UTC hour; none produces one complete H1. The provider documents sampled ticks and mixed midpoint history.

Other registered sources: Yahoo, ForexSB, BlueCapital, Zorro, Gain Capital, Forexite and Stooq remain single-price, import-only, unknown-lineage or inaccessible; no verified complete paired H1 archive admitted. Existing reference/macro adapters Frankfurter, ECB, BOC, FRED, BIS, CFTC, CBOE, Fawaz cannot provide executable H1 quote pairs. Additional Darwinex and TrueFX historical products require login; FXOpen and RannForex are not independently verified anonymous archive routes. Do not bypass accounts or paid products.

Sources: https://evtradelabs.com/data (ts seconds, o,h,l,c,ao,ah,al,ac,v; free closed years, attribution required); https://github.com/fxcm/MarketData (public sample candle paths and tick access); https://www.histdata.com/f-a-q/ (Generic ASCII tick asks); https://biquote.io/docs/ (rolling midpoint series and sampled ticks); https://www.algospecial.com/data-api/ (preview); https://candlreplay.com/free-forex-data/ (mixed lineage, automated export one request at a time); https://www.darwinex.com/global/algorithmic-trading/tick-data; https://forexsb.com/wiki/fsb/manual/truefx_data.

## Implementation

- training/paired_h1.py: paired monthly BI5 decode, FXCM H1 gzip CSV decode, HistData raw tick -> paired H1, EV annual gzip JSON (public closed years), Candl public bounded export, explicit paired CSV and TBQSEQ01 diagnostic imports. EV is a mirror, not a second venue. HistData unknown upstream and Candl mixed are HOLD even when count and coverage pass. No unverified import publishes as qualified.
- Store raw downloads and acquisition receipts without publishing unqualified data into the native replay corpus. Optional --pairs-out writes normalized paired CSV only on structural PASS, no overwrite. Output report includes calendar SHA-256, original raw hashes and normalized file hash.
- training/paired_h1_batch.py: sequential plan-based acquisition for 16 candidate pairs (Dukascopy/HistData/EV × four instruments; FXCM/Candl × two Forex instruments). Explicit per-case calendar, historical window and archive parameters; no retries, no credentials. All planned cases attempted even on errors. No economic activation.
- FXCM official H1 capitalization and CBOE final host corrected in anonymous_acquisition.py.

Run on a network-enabled host after reviewing licenses and venue calendars:

    python3 training/paired_h1.py evtradelabs --symbol EURUSD --year 2025 --calendar <reviewed-calendar.json> --start <utc-minute> --end <utc-minute> --terms-reviewed --pairs-out <new-pairs.csv>

The batch plan is {"cases":[...]} with one object per candidate combination. Mandatory keys provider,symbol,calendar,start,end. Use year/month/divisor for Dukascopy, year/month for HistData, year for EV, year/week/stamp_format for FXCM. Candl date bounds must be UTC day boundaries. Optional pairs_out, max_gap_ms. Then:

    python3 training/paired_h1_batch.py --plan <reviewed-plan.json> --report <new-report.json> --terms-reviewed

No unreviewed calendar generated. No provider archive is checked into Git.

## Test evidence and holds

Seven synthetic unit tests executed locally in 0.062s: PASS. The copied exact validation core (7021 characters, FNV-1a 53069d9e), EV parser (1235, 79fb7f22), calendar core (1217, 1f93af9d), and complete tests (4658, c208e4be) were matched to repository contents; tests did not execute network acquisition, full CLI, batch runner or CTest. FNV comparison is only a copy check. Full repository/native integration remains unexecuted.

Local sandbox DNS fails. Connected ProductOS sandbox execution credits exhausted. External fetch service returned binary archives as lossy text; no raw binary receipt or decompression evidence. Thus 0 actual provider/instrument pairs have verified 101 complete paired H1 bars. This is not a claim that providers lack such data. No actual market economics or NN training run. Existing 120-day tick corpus requirement and native M1/H4 parity remain in effect. H1 alone cannot replay intrabar SL/TP or provide all lower timeframe features.

Checkpoint: H1_CONTRACT_SYNTHETIC_PASS — ANONYMOUS_ACCESS_PARTIAL_PASS — LIVE_RAW_H1_HOLD — FULL_BUILD_HOLD — DATA_HOLD — NN_TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.
