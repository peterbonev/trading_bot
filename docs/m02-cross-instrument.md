# M02.10 — causal cross-instrument ratios and contradiction evidence

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `ab63b33d96355f00de2fd3375b71746b713c9ca4`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical source: `include/trading_bot/cross_instrument.h` and
  `src/strategy/cross_instrument.c` (ABI 1). CMake target `tb_cross_instrument`
  is built only with `TB_BUILD_SHADOW` and links the M02.8 causal-statistics
  and M02.9 volatility-normalization implementations. It has no order, sizing
  or execution authority.
- Each input `tb_cross_series` preserves independent broker/instrument identity,
  supported timeframe, price kind (`BID`, `ASK`, `MID` or `TRADE`), caller-locked
  positive `reference_price`, strictly increasing timestamps, positive finite
  prices and its own M02.9 volatility context. The pair requires the same
  `broker_id`, different `instrument_id`, identical timeframe, step and price
  kind. Cross-broker pairs, same-instrument pairs, mixed price kinds, invalid
  policy, malformed prices, duplicate/backwards/future timestamps, stale common
  origins, missing or mismatched M02.9 contexts and expired validity
  intersections return 0 with cleared output.
- **Exact timestamp alignment:** series are merged by exact timestamp equality
  with a deterministic two-pointer join. There is no index zipping,
  interpolation, forward-fill or gap fabrication. Results report
  `matched_observations`, `unmatched_a`, `unmatched_b`, `aligned_consecutive`,
  `synchronized_latest` and the latest exact common `origin`. Metrics that
  require consecutive synchronized samples (ratio distribution, correlation and
  cointegration) remain unavailable when an aligned gap exists. One-step returns
  and lookback momentum require the exact prior/lookback timestamp in both
  independent series.
- **Broker-specific normalization:** each instrument's price is normalized as
  `price / reference_price`. The dimensionless cross ratio is
  `(price_a/ref_a)/(price_b/ref_b)`; `log_normalized_price_ratio` is its natural
  logarithm. The same-broker raw price ratio is retained only as a diagnostic
  and is never described as an executable spread. Scale and reference changes
  preserve normalized returns, momentum, correlation, cointegration and
  divergence; they only change reported normalized levels/means as expected.
- **Normalized returns:** one-step log return `ln(p_t/p_{t-step})` divided by
  that instrument's M02.9 EWMA volatility at the synchronized origin.
- **Relative momentum:** per-instrument
  `ln(p_origin/p_{origin-N*step}) / (ewma_volatility*sqrt(N))` for caller-locked
  `lookback_bars=N`, with `relative_momentum = momentum_a - momentum_b`.
- **Volatility-scaled divergence:** define normalized log ratios
  `l_k = ln((A_k/refA)/(B_k/refB))` and the translation-invariant relative
  series `d_k = ln((A_k/A_0)/(B_k/B_0))`. The result reports
  `ratio_mean = mean(l_k)` and the sample standard deviation of `d_k` (equal to
  that of `l_k` mathematically but computed without subtracting a large shifted
  mean). `volatility_scaled_divergence = (d_last - mean(d))/sd(d)` when at least
  20 consecutive aligned observations exist and the ratio variance is positive.
- **Rolling correlation:** delegates to M02.8 Pearson log-return correlation
  and its caller-locked Fisher interval (`critical_z` in `(0,10]`) over the
  exact consecutive aligned prices.
- **Cointegration policy and spread mean reversion:** delegates to M02.8
  Engle-Granger OLS/ADF with caller-locked `critical_t < 0` and lags `0..2`.
  `mean_reversion_available=1` and `mean_reversion_z = -spread_z` only when the
  caller's cointegration policy passes; otherwise mean reversion stays
  unavailable and zeroed.
- **Cross-instrument contradiction:** requires both normalized one-step returns
  and divergence to be available. Let `a` and `b` be normalized returns clamped
  to `[-3,3]`. Directional conflict is `min(|a|,|b|)/3` when signs are opposite,
  otherwise 0; ratio divergence component is `min(1,|divergence|/3)`.
  `contradiction_score = max(directional_conflict, divergence_component)` and
  `contradiction=1` when the score reaches the caller-locked
  `contradiction_limit` in `(0,1]`. This is a deterministic research heuristic,
  not a calibrated probability or trade permission.
- **Validity interval:** `[origin, min(policy.valid_until,
  volatility_a.valid_until, volatility_b.valid_until))`, accepted only when the
  inclusive origin is within `max_staleness` and the exclusive expiry is after
  `asof`.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTB_BUILD_SHADOW=ON \
  -DPython3_EXECUTABLE=/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python
cmake --build build --target test_cross_instrument cross_instrument_dump -j4
./build/test_cross_instrument
python3 training/cross_instrument_parity_test.py ./build/cross_instrument_dump
ctest --test-dir build -R '^cross_instrument' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; exact snapshot ratios/returns/momentum,
  broker/timeframe/kind/identity rejection, scale and reference invariance,
  cointegrated and non-cointegrated pairs, direct M02.8 correlation and
  cointegration field equality, mean-reversion sign/policy, exact middle-gap
  and unsynchronized-latest alignment, no-common-timestamp reporting, calm and
  conflicting contradiction fixtures, stale/expired/invalid context and
  malformed input clearing passed.
- Independent Python reference parity: exit 0; 3/3 methods passed across a
  26-case command stream (64 fields per case) covering valid snapshots, scaling,
  reference rebasing, lags 0/1/2, strict critical threshold, non-cointegration,
  gaps, unsynchronized latest, no common timestamps, contradiction, and all
  rejection classes.
- Focused CTest: 2/2 passed (`cross_instrument_contracts`,
  `cross_instrument_python_parity`).
- Release full CTest: 102/103 inside the sandbox; only
  `retention_authority_ipc_contracts` failed because sandbox `bind` returned
  `EPERM`. The exact test passed outside the sandbox, giving 103/103 combined.
- Sanitizer full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only socket failure, 103/103
  combined after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 27/28 inside the sandbox plus the exact
  IPC rerun outside the sandbox, giving 28/28 combined; M02.10 is not linked
  into the stable executable.
- `git diff --check`: exit 0.

## Limits and next work

The kernel is deterministic mathematical evidence over caller-supplied,
caller-locked policies. It does not calibrate thresholds, prove economic
utility, alter risk limits or submit orders. M02.11 will connect Fibonacci,
harmonic, Elliott, correlation, cointegration and volatility-normalized
results to the canonical strategy ontology and existing proposal architecture,
including cross-timeframe reasoning and multi-pair contradiction aggregation.
