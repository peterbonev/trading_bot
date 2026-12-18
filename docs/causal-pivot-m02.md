# M02.6 — causal five-bar pivot discovery and confirmation

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `d0e920735281c2d7cea4cfb321ed40e59ba50ea2`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical source: `include/trading_bot/causal_pivot.h` and
  `src/strategy/causal_pivot.c` (ABI 1). CMake target `tb_causal_pivot` is
  built only with `TB_BUILD_SHADOW`; it has no order or execution authority.
- A pivot candidate exists only when five completed, strictly contiguous bars
  of one declared timeframe are present. The centre bar is index two and may be
  confirmed only when the fifth bar closes (`confirmed_at = fifth.t`).
- A high pivot requires the centre high to be strictly greater than all four
  other highs and not also the strict low; a low pivot requires the centre low
  to be strictly less than all four other lows and not also the strict high.
  Equal, inside and ambiguous outside bars fail closed without inventing a
  polarity or confirmation time.
- Confirmed pivots are kept as a chronological alternating series of up to 32
  entries. A new opposite polarity appends a leg. A same-polarity pivot is
  retained only when strictly more extreme; it replaces the previous same-side
  pivot and closes the previous pivot's validity at the new confirmation time.
  Less-extreme same-side candidates are reported as `TB_PIVOT_IGNORED`.
- Validity intervals are explicit:
  - a confirmed pivot begins at `confirmed_at`;
  - replacement closes the superseded pivot at the replacement confirmation
    time (`previous_valid_until`);
  - a non-contiguous bar resets all window and pivot history, increments
    `series_id`, and reports the prior active series' earliest confirmation
    and reset detection time;
  - bounded-window eviction after 32 active pivots is reported separately with
    `TB_PIVOT_EVICTED` and does not claim market invalidation.
- Invalid OHLC values, `bar.t > asof`, duplicate or out-of-order bars return
  failure, zero the output update and leave state unchanged. No bar is
  fabricated across closures or missing opens.
- `tb_pivot_copy` returns only active pivots, requires `asof >= last_at` so a
  future state cannot be replayed as past evidence, and fails without partial
  output when caller capacity is insufficient. `tb_pivot_copy_swings` exposes
  the same set through the M02.4 `tb_swing_point` ABI; `tb_pivot_copy`
  directly feeds the M02.5 `tb_confirmed_pivot` Elliott ABI.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTB_BUILD_SHADOW=ON \
  -DPython3_EXECUTABLE=/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python
cmake --build build --target test_causal_pivot causal_pivot_dump -j4
./build/test_causal_pivot
python3 training/causal_pivot_parity_test.py ./build/causal_pivot_dump
ctest --test-dir build -R '^causal_pivot_' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; strict confirmation at the fifth close,
  high/low alternation, same-side replacement and validity closure, ignored
  weaker candidates, explicit gap reset, unchanged state on malformed/duplicate
  inputs, bounded history/eviction, multi-timeframe spacing, prefix
  independence, and direct harmonic/Fibonacci/Elliott interface integration
  passed.
- Independent Python reference parity: exit 0; 3/3 methods passed over a long
  stream covering discovery, replacement, ignored candidates, invalid pushes,
  gap resets, capacity eviction, copy queries, and ambiguous outside bars.
- Focused CTest: 2/2 passed (`causal_pivot_contracts`,
  `causal_pivot_python_parity`).
- Release full CTest: 86/87 in the sandbox; only
  `retention_authority_ipc_contracts` failed because sandbox `bind` returned
  `EPERM`. The exact test passed outside the sandbox, giving 87/87 combined.
- Sanitizer full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only socket failure, 87/87
  combined after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined; the shadow-only M02.6
  target is not linked into the stable executable.
- The configured system Python lacked `cryptography`; full suites used the
  existing local pinned Python environment
  `/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python`
  (cryptography 51.0.1). No package was installed or changed.
- `git diff --check`: exit 0.

## Limits and next work

This is a deterministic mathematical structure kernel. It does not qualify
pivot prevalence, directional accuracy, economic utility, transaction costs,
instrument/regime eligibility or live inference. It can be instantiated per
timeframe, but cross-timeframe strategy reasoning, unified ontology
deduplication, volatility normalization and authentic-market qualification
remain unclosed. DSE.16/DSE.7/DSE.8/DSE.17 recovery and authentic provider
histories remain unavailable, so DSE.18 training and economic gates remain
`BLOCKED`/`HOLD`. Production remains `HOLD`.

