# M02.9 — causal volatility normalization and structural proximity

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `8de898f7e555b0381a3e7686e02368330fd2e792`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical source: `include/trading_bot/volatility_normalization.h` and
  `src/strategy/volatility_normalization.c` (ABI 1). CMake target
  `tb_volatility_normalization` is built only with `TB_BUILD_SHADOW`; it has no
  order, sizing or execution authority.
- Inputs are completed OHLC bars on strictly consecutive timestamps spaced by
  one caller-declared `step`, oldest first. Every bar timestamp must be at or
  before `asof`; the last bar must be no older than `max_staleness`; and the
  caller-declared `valid_until` must be strictly after `asof`. Non-finite or
  out-of-range prices, zero prices, malformed OHLC, duplicate or backwards
  timestamps, gaps and future observations return 0 with cleared output. No
  missing bar is fabricated or forward-filled.
- **ATR:** Wilder ATR over caller-selected `atr_period` in `[2,200]`. True
  range is `max(high-low, |high-prior_close|, |low-prior_close|)` for bars
  1..n-1; the initial ATR is the mean of the first `atr_period` true ranges and
  each later bar uses `atr = (atr*(period-1) + TR)/period`. This matches the
  existing native indicator convention of excluding bar 0 from true range.
- **EWMA volatility:** per-bar EWMA variance of contiguous log returns.
  Starting at the first return, `v = r1^2`; every later return applies
  `v = decay*v + (1-decay)*r^2` with caller-locked `decay` in `[0.5,0.999]`.
  `ewma_volatility = sqrt(v)`; `ewma_effective_returns` is reported as
  `(1+decay)/(1-decay)`.
- **Warm-up and degeneracy:** fewer than `atr_period + 1` bars or fewer than
  `min_ewma_returns` returns makes the context `available=0` with
  `INSUFFICIENT_WARMUP`. Zero ATR or zero EWMA variance returns `available=0`
  with `LOW_VOLATILITY`. Structurally valid but unavailable contexts never
  produce normalized values.
- **Relative uncertainty:** `atr_relative_se = 1/sqrt(2*(atr_period-1))` and
  `ewma_relative_se = 1/sqrt(2*effective_returns)` are deterministic
  finite-sample approximations. Policy validation rejects `critical_z * se >=
  1` so volatility-denominator uncertainty cannot invert. A normalized value
  `numerator/denominator` reports ordered endpoints for denominator
  `denominator*(1 +/- critical_z*relative_se)`. This is a deterministic
  relative band, not a calibrated probability or economic risk bound.
- **Normalized measures:**
  - ATR distance: `(close - structural_level) / ATR`.
  - EWMA momentum: `log(close / past_close) /
    (ewma_volatility*sqrt(elapsed_bars))`; `past_at` must align exactly
    `elapsed_bars * step` before the context bar close.
  - Volatility-adjusted trend magnitude:
    `(current_ma - prior_ma) / ATR`.
- **Volatility regimes:** `ATR / close` is classified as low when below
  `regime_cut_low`, normal below `regime_cut_high`, and high otherwise. Cuts
  and `critical_z` are caller-locked policy inputs, not fitted or approved
  production thresholds.
- **Structural proximity:** `tb_structural_proximity_evaluate` computes a
  deterministic weighted RMS and unweighted maximum-axis distance over 1..16
  finite normalized features with finite positive weights, reporting `within`
  against caller-supplied RMS radius and axis limit.
- **Regime equivalence:** `tb_vol_normalized_pattern_equivalent` requires the
  same volatility regime, feature count and every dimensionless feature within
  caller tolerance. Absolute price, absolute volatility and validity dates are
  excluded from equivalence. Pattern validation requires a known regime, finite
  bounded features, zero unused slots and a non-empty half-open validity
  interval `[valid_from, valid_until)`; `tb_volatility_context_active`
  separately enforces availability, validity coverage and staleness at an
  evaluation time.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTB_BUILD_SHADOW=ON \
  -DPython3_EXECUTABLE=/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python
cmake --build build --target test_volatility_normalization volatility_normalization_dump -j4
./build/test_volatility_normalization
python3 training/volatility_normalization_parity_test.py ./build/volatility_normalization_dump
ctest --test-dir build -R '^volatility_normalization' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; policy bounds, Wilder ATR and EWMA recursion,
  scale invariance, validity/staleness boundaries, warm-up and zero-volatility
  unavailability, positive/negative/zero normalized distances and trend,
  exact-lookback momentum, weighted proximity symmetry and boundaries, pattern
  validation/equivalence, malformed OHLC/gap/duplicate/future rejection and
  cleared failure output passed.
- Independent Python reference parity: exit 0; 4/4 methods passed over the
  complete `V`/`A`/`M`/`T`/`P`/`E` command stream, including unscaled/scaled
  fixtures, warm-up, degeneracy, invalidity and equivalence cases.
- Focused CTest: 2/2 passed (`volatility_normalization_contracts`,
  `volatility_normalization_python_parity`).
- Release full CTest: 100/101 inside the sandbox; only
  `retention_authority_ipc_contracts` failed because sandbox `bind` returned
  `EPERM`. The exact test passed outside the sandbox, giving 101/101 combined.
- Sanitizer full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only socket failure, 101/101
  combined after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 27/28 inside the sandbox plus the exact
  IPC rerun outside the sandbox, giving 28/28 combined; M02.9 is not linked
  into the stable executable.
- `git diff --check`: exit 0.

## Limits and next work

The kernels are deterministic mathematical components over caller-supplied
bars and policy inputs. They do not calibrate thresholds, establish economic
utility, authorize a strategy or bypass deterministic risk controls. The next
executable mathematics work is M02.10 causal cross-instrument ratios and
contradiction evidence, followed by ontology/proposal integration.
