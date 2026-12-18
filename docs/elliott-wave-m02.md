# M02.5 — causal Elliott impulse decomposition

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `e2c56c28a07f5cfdc5d5784d2ceee9b839563d6d`; remote `main`
  `3bc6582b8f9e0bc6fff82a14af2b26e763e3f377`, unchanged.
- Canonical source: `include/trading_bot/elliott_wave.h` and
  `src/strategy/elliott_wave.c` (ABI 1), CMake target `tb_elliott_wave`,
  built only under `TB_BUILD_SHADOW`. It has no order or execution authority.
- A confirmed pivot contains a finite positive price, observation time,
  confirmation time and polarity (`+1` confirmed high, `-1` confirmed low).
  The kernel requires `at <= confirmed_at <= asof`; it never discovers pivots
  or creates confirmation time. Pivot observation times must strictly increase.
- A six-pivot impulse must alternate polarity and align with price direction:
  upward impulses start at a low and downward impulses start at a high. In
  direction-adjusted coordinates it requires:
  - wave legs `W1>0, W2<0, W3>0, W4<0, W5>0`;
  - `W2` remains above the wave origin;
  - `W3` exceeds the end of `W1`;
  - `W4` remains beyond the end of `W1`;
  - `W5` exceeds the end of `W3` (no truncation); and
  - `W3` is not shorter than both `W1` and `W5`.
- Geometry ratios are frozen as `W2/W1`, `W3/W1`, `W4/W3` and `W5/W1`.
  A match is valid from the maximum confirmation time of the six selected
  pivots and only while `valid_until > asof`.
- Decomposition examines at most the last 16 input pivots, requires at least
  six, allows skipping at most two intervening pivots per selection under a
  hard 729-hypothesis bound, and preserves deterministic selection order.
  Geometrically equivalent hypotheses are deduplicated by direction and all
  four ratios within the caller's `[0,.25]` tolerance; the first deterministic
  index vector is retained.
- If all unique hypotheses do not fit caller capacity, the function returns
  failure, writes the required count and leaves output unchanged. No partial
  hypothesis set is returned.

## Reproduce

```sh
cmake --build <build> --target test_elliott_wave elliott_wave_dump -j4
./<build>/test_elliott_wave
python3 training/elliott_wave_parity_test.py ./<build>/elliott_wave_dump
ctest --test-dir <build> -R '^elliott_wave_' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; causal confirmation ordering, upward/downward
  impulses, scale invariance, invalid wave rules, bounded decomposition,
  exact duplicate-geometry deduplication, a 65-pivot input using only its last
  16-pivot window, and capacity failure passed.
- Independent Python reference parity: exit 0; 2/2 test methods over 21 native
  cases covering valid/invalid impulses, duplicate candidates, long history
  and six-wave/decomposition queries.
- Focused CTest: 2/2 passed (`elliott_wave_contracts`,
  `elliott_wave_python_parity`).
- Release CTest: 84/85 in the sandbox; the sole `EPERM` socket test passed when
  run outside the sandbox, giving 85/85 combined.
- ASan/UBSan CTest (`ASAN_OPTIONS=detect_leaks=0`): same result, 85/85
  combined.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined.
- `git diff --check`: exit 0.

## Limits

This is a mathematical decomposition kernel. It does not qualify swing-pivot
selection, wave prevalence, directional accuracy, economic utility or live
inference. Authentic provider histories and DSE.16/DSE.7/DSE.8/DSE.17 archives
remain unavailable, so economic qualification and DSE.18 actual training stay
`BLOCKED`; production remains `HOLD`.
