# R97B — reconstructed structural Fibonacci core (partial)
Not the recovered R83 baseline. No historical performance parity or profitability claim. The earlier R83 full code and candidate ledger could not be located during R97A. Reviewed available R62 and R85 source plus the prior R83 design notes. R62's older 2-ATR swing minimum is not silently reused: the reconstruction uses the documented later 1-ATR minimum at swing creation.

## Implemented
- Causal H1 five-bar pivots: confirmed two completed bars after the pivot. Alternate pivot directions, replace same-direction pivots only on a more extreme price. Reject ambiguous dual pivots. A swing is created only when the signed span >= ATR; origin crossing invalidates it. Gap resets all history. Swing is frozen until changed or invalidated. No event on the bar that first exposes a new swing.
- Five interior levels (0.236, 0.382, 0.5, 0.618, 0.786); independent long and short states for each. Identity is the immutable origin/extreme pair, integer ratio and direction inside an engine. Engine instances must be isolated by broker/instrument. No on-disk state checkpoint yet.
- Correction A: TOUCH -> REJECT_SEQ -> confirmation. Continuation B: BREAK -> RETEST -> confirmation. Every step on a distinct closed H1 bar; no inference of intrabar order. Approach within .60 ATR, touch within .15, break close beyond .10, rejection/retest close beyond .05, confirmation close beyond .15 ATR plus advancing directional close. Touch expires after 3 hours, break after 4, confirmation after 2; adverse close invalidates at -.15 ATR. Approach expires after 4 hours. Thresholds based on prior notes, transition precedence is a new explicit reconstruction decision (break checked before touch rejection). All thresholds provisional until independent replay.
- Technical classification requires same-timestamp D1/H4 nonneutral agreement, RSI25–75, >=5 of 7 directional votes (H1/M15 changes in MACD histogram, RSI, ROC and H1 DI sign); continuation additionally ADX>=20 and aligned DI. Corrections oppose regime, continuation follows it. Evidence is supplied by caller; timestamp equality alone does not establish causal feature provenance. RSI/MACD/ROC/ADX/DI/ATR computation and exact alignment still need integration. No R96/R97A execution wiring yet.

## Tests executed locally
- R97B: python -m unittest -q (from r97b): 17/17 PASS.
- R97A: python -m unittest -q (from r97): 10/10 PASS.
- R88: python r88_trend_oracle.py --selftest (repo root): 37 checks PASS.
Total 64 checks executed in this cycle. No real model loaded, historical ticks, broker authentication, execution, or profitability measurements. No full prior regression rerun. No GitHub Actions. No credentials.

## Remaining
R97B continuation: calculate causal indicator evidence from R95 qualified candles, bind to R96 admission, implement entry geometry and stop/target construction including Bollinger bands and Fibonacci extensions, quote-side replay with M1 protection and lifecycle, deterministic candidate ledger and independent tests. Then compare technical-only vs R88 warning-only using identical candidates and execution assumptions. Do not claim original R83 parity until code/ledger evidence is recovered or new baseline explicitly requalified. Existing $100 demo limits, metals-first and no-crypto scope unchanged. No orders.
