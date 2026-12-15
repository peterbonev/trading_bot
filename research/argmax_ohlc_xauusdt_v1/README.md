# XAUUSDT OHLC 3D-Argmax research corpus v1

The root manifest is the authoritative roster. All three folds use real Binance USD-M futures XAUUSDT klines retrieved through the connected read-only Binance market-data tool. No protocol acquisition adapter was added. The instrument is not broker XAUUSD.

24,000 contiguous-within-fold M1 bars, 150 additional H4 warm-up bars, 991 decision origins, 126,848 candidate cells. Train/calibration/test dependencies are disjoint. Each fold stores observed M1 pages, H4 warm-up, compact decision labels, and lossless dictionary-coded candidate tensors with Git blob pins. Only manifest-listed files are admitted; the two unreferenced partial training label files are obsolete.

Tensor shape per decision: [2,4,4,4] in row-major direction (BUY,SELL), horizon (5,15,30,60 minutes), stop (.25,.5,.75,1 H1 ATR), target (.5,1,1.5,2 H1 ATR). Each stored row is [origin_ms, dictionary, 128 indices]. Reconstruct via dictionary[index]; index 0 is null/ineligible, not zero return. Non-null cells contain lower and upper scenario net bps, exit minute offset, and reason. Unresolved winners have null action/label. All 991 decisions are resolved in this sample under the fixed model; seven synthetic cases including ambiguous dual touch passed. The training fold contains 160 structurally ineligible HOLDs; retain this distinction for learning.

Feature windows are the last 50 completed bars at each of M1,M5,M15,M30,H1,H4. M5–H4 are aggregated from aligned M1, with earlier observed H4 warm-up. ATR is a 14-period simple mean of H1 true range, not certified native Wilder ATR. Observed M1 open at origin is a trade-price reference, not a confirmed executable quote. No future-derived fields may enter features. Only train may fit normalizers, calibration may select hyperparameters, test remains evaluation only. The existing native 2580-feature ABI still needs parity and additional dependency coverage; this dataset is not a TBVENUEBANK01 admitted corpus.

Research assumptions: hypothetical round-trip cost 10 bps, min reward/risk 1.1, idealized barrier fills, stop gap at bar open, target cap, interval bounds when both barriers touched, no funding/liquidity/slippage qualification. No synthetic bid/ask or inferred intrabar ordering. The price-touch bounds are conditional on this idealized fill model and are not actual execution bounds. Candidate counts and hindsight profits are not independent trades, trading performance, or prediction accuracy.

Reproduce full surfaces offline from checkout:
  node training/argmax_ohlc_research.js research/argmax_ohlc_xauusdt_v1/train /tmp/train-full.json
  node training/test_argmax_ohlc_research.js

Use the original Python joint_argmax.py teacher with observed historical executable bid/ask and reviewed actual cost policy for the real economic corpus. This OHLC artifact must never substitute for those labels. No real NN fitting, live activation or orders in this stage.