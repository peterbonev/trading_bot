# M02.8 — causal correlation and Engle-Granger cointegration statistics

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `7ef695df37af93b5facfd45db06c770e15446057`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical source: `include/trading_bot/causal_statistics.h` and
  `src/strategy/causal_statistics.c` (ABI 1). CMake target
  `tb_causal_statistics` is built only with `TB_BUILD_SHADOW`; it has no
  order, sizing or execution authority.
- Both kernels accept only finite positive paired prices on strictly
  consecutive timestamps spaced by one caller-declared `step`, with every
  timestamp at or before `asof`. Gaps, duplicates, out-of-order data, future
  observations, zero prices and unsupported sample sizes fail closed with a
  cleared result and return 0. No missing points are interpolated.
- **Correlation:** at least 20 observations (19 log-return pairs). Pearson
  correlation is computed over log returns. Variance in either return stream
  is mandatory; a valid constant-price stream returns success with
  `available=0` and `TB_STATS_REASON_LOW_VARIANCE` rather than pretending a
  correlation of zero is measured. A caller-locked positive normal
  `critical_z` (for example 1.959963984540054 for 95%) produces the Fisher-z
  confidence interval, with exact +/-1 clamped safely.
- **Cointegration:** at least 40 observations and at most 2048. OLS estimates
  `log(y) = alpha + beta*log(x)`; the spread is the residual, with
  `residual_sd`, last spread, z-score and R-squared. Augmented Dickey-Fuller
  regressions with constant and 0, 1 or 2 lagged differences produce t
  statistics for `x`, `y` and the residual using deterministic Gaussian
  elimination on the small normal-equation system.
- The caller must independently freeze `critical_t < 0`. The result is
  `cointegrated=1` only when neither input rejects the unit-root null
  (`adf_x >= critical_t` and `adf_y >= critical_t`) while the residual rejects
  it (`adf_residual < critical_t`). Reason bits separately report
  nonstationary-input rejection and residual unit root. The kernel does not
  claim MacKinnon/Engle-Granger critical-value calibration, multiple-testing
  correction or economic profitability; those policy choices remain outside
  this mathematical component.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTB_BUILD_SHADOW=ON \
  -DPython3_EXECUTABLE=/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python
cmake --build build --target test_causal_statistics causal_statistics_dump -j4
./build/test_causal_statistics
python3 training/causal_statistics_parity_test.py ./build/causal_statistics_dump
ctest --test-dir build -R '^causal_statistics_' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; positive/negative return correlation, Fisher
  intervals excluding zero, zero-variance unavailability, gap/future/step/
  invalid-critical rejection, cointegrated pair with recovered hedge ratio and
  stationary residual across ADF lags 0–2, non-cointegrated residual unit
  root, stationary-input rejection, caller-stricter critical threshold,
  constant-series degeneracy and malformed-input clearing passed.
- Independent Python reference parity: exit 0; 3/3 methods passed over the full
  correlation, cointegration, ADF-lag, policy-threshold, degeneracy and
  invalidation command stream.
- Focused CTest: 2/2 passed (`causal_statistics_contracts`,
  `causal_statistics_python_parity`).
- Release full CTest: 90/91 in the sandbox; only
  `retention_authority_ipc_contracts` failed because sandbox `bind` returned
  `EPERM`. The exact test passed outside the sandbox, giving 91/91 combined.
- Sanitizer full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only socket failure, 91/91
  combined after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined; M02.8 is not linked into
  the stable executable.
- The configured system Python lacked `cryptography`; full suites used the
  existing local pinned Python environment
  `/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python`
  (cryptography 51.0.1). No package was installed or changed.
- `git diff --check`: exit 0.

## Limits and next work

These are deterministic statistical components over caller-supplied windows,
not forecasts, strategy admission rules or economic qualification. Rolling
state, multiple-pair screening control, cross-instrument normalized ratios,
authentic provider histories and strategy-specific critical-value calibration
remain outstanding. DSE.16/DSE.7/DSE.8/DSE.17 recovery and authentic market
corpora remain unavailable, so DSE.18 training and economic gates remain
`BLOCKED`/`HOLD`. Production remains `HOLD`.
