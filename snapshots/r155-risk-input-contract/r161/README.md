# R161 — adaptive 2:1 hedge versus virtual netting

Base R160 b03ec22dd5006d8703063f930824521bb8d93170. Main has one independent package.json change since R154; development branch retained without merging or changing main. JForex frozen. No broker connection, credentials, actual order or GitHub Actions.

Compare physical two longs/one short or one long/two shorts (1000 base units per leg) with a virtual basket that executes only the net signed quantity. Confirmed direction retains its corresponding virtual legs; reversal may require a net transaction of 2000 units to move from +1000 to -1000 (or mirror). No additional legs, pyramiding or repeated escalation. A contradictory confirmation after resolution closes the basket. Both modes use identical quote/action streams and availability-before-quote checks. Signals are supplied scripted labels, not computed Fibonacci/technical/Timestral outputs, and timestamps are assertions. Neither model is an actual broker execution model.

Two arms: matched exposure (gated=False) disables risk/spread veto and basket-loss stop for accounting comparison; risk-gated (gated=True) uses separate independent fixed-point basket stress accounting, not R145/R156 native risk engine. Fixed illustrative parameters: USD100 initial capital (USD50 tight-margin fixture), 100x leverage, 1000-unit legs, 0.5-pip per-side slippage, USD0.05 per side per 1000 units, usual 0.2-pip spread, gross cap USD5000, USD20 reserve, USD2 loss/stress cap relative to starting basket equity, stress 10 pips both directions with unchanged current spread, spread entry/confirmation cap 2 pips, maximum uncertainty 20 minutes, maximum holding 120 minutes. These provisional durations/stress and full gross margin (no hedge relief) were selected for fixture testing, not calibrated broker terms. Uses liquidation-value equity with both exit costs and full gross margin; not broker accounting. On failed confirmation gate close entire basket rather than enlarge risk. Basket stop checked on supplied quotes, can be exceeded by gaps. No forced end close; open baskets unscoreable. No partial fill, leg-specific TP/SL, financing/swap, margin call, latency/size impact or separately timed execution. All outputs have execution_enabled=false, data_qualified=false, forecast_qualified=false.

Actual test: 13/13 R161 unittest methods PASS, including 240 seeded random matched price/action paths x 2 modes = 480 exact independent Decimal cash-flow comparisons; netting superior on all 240 matched randomized paths under this positive-cost model. Also 80/80 R160 cumulative regression methods PASS using prior local checkout and R156 fixture native build, 120 earlier parity subcases. Total 93 methods. Tests validate confirmation/reversal, false confirmations, timeout, adverse gap, spread/margin veto, availability and no pyramiding. Source Git blobs verified after upload: hedge.py af4b13afd9e19dba66ea198c94fa84275ecc802c; test_hedge.py 019631b35b6e4f52d649cef3deabed1eecf0a268. Reproduce python -m unittest discover -s r161 -v; python r161/hedge.py (JSON). Earlier suite sh r160/test.sh fixture on host with existing dependencies.

## Ten constructed scenarios (USD P/L)
| Scenario | Matched physical | Matched net | Gated physical | Gated net |
|---|---:|---:|---:|---:|
| Bull continuation | 1.84 | 2.06 | -0.16 | 2.06 |
| Bear continuation | 1.84 | 2.06 | -0.16 | 2.06 |
| Bull to bear | -0.06 | 0.16 | -0.06 | 0.16 |
| Bear to bull | -0.06 | 0.16 | -0.06 | 0.16 |
| False bull confirmation | -1.76 | -1.54 | -0.16 | -1.54 |
| False bear confirmation | -1.76 | -1.54 | -0.16 | -1.54 |
| Flat timeout | -0.66 | -0.22 | -0.66 | -0.22 |
| Adverse gap | -3.66 | -3.22 | -3.66 | -3.22 |
| Wide spread | -1.23 | -0.41 | 0 | 0 |
| Tight margin USD50 | 1.84 | 2.06 | 0 | 2.06 |

Matched exposure eliminates confounding by different entries/exits. At equal net path and identical linear FX prices, unnecessary offsetting transactions can only add nonnegative friction; no claim of stochastic predictive superiority. Initial margin at ordinary quote: USD33.0003 physical vs USD11.0001 virtual; maximum observed gated margin across paths USD33.0003 vs USD22.0102. Gated vetoes 6 vs 1 (physical vetoed same-direction confirmations in 4 fixtures, both vetoed wide spread, physical vetoed USD50 entry). Gated paths are not exposure-matched after veto. False confirmation physical early exit cuts simulated loss but also sacrifices successful continuation, not a directional edge. Separate scenario totals -3.67/-0.43 matched and -5.08/-0.02 gated are artificial sums of independent resets, including USD50 case; not a portfolio backtest or expected return. Gap loss exceeds USD2 cap. No actual historical result.

No model/BI5/eurusd/gbpusd/xauusd ZIP found in bounded local search; no *.onnx, *.bi5 or named ZIP matches in connected ProductOS project file search. Local DNS lookup returned no addresses for prior data endpoints. No acquisition retried after R144 documented HTTP429. Historical and forecast qualification remain HOLD.

Next: bind early bias/confirmation/invalidation to existing R122/R125/R126/R128 causal evidence and R160 later quote availability, integrate basket risk with existing native engine, compare netted strategy against unhedged reduced exposure and deterministic-only baseline on identical qualified 120-day paired data. Consider genuine asymmetric per-leg management only as a distinct strategy with distinct net exposure path and separately validated risks. Retain all execution holds; no production authorization.
