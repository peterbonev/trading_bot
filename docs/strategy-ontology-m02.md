# M02.7 — canonical strategy ontology, identity and deduplication

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `d95d30c91c79f517cebbba88195b159a3a35b3b0`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical source: `include/trading_bot/strategy_ontology.h` and
  `src/strategy/strategy_ontology.c` (ABI 1). CMake target
  `tb_strategy_ontology` is built only with `TB_BUILD_SHADOW`; it has no
  order, sizing or execution authority.
- Stable family identities cover Fibonacci, harmonic, Elliott, MA, MACD, RSI,
  momentum, Bollinger, ATR/EWMA, trend, reversal, breakout, mean reversion,
  correlation and cointegration. Membership in the ontology records identity
  and contract only; it does not assert that correlation or cointegration math
  or every family's economic policy has been implemented or qualified.
- A descriptor binds canonical family/variant, polarity, broker ID, instrument
  ID, one supported timeframe (M1/M5/M15/M30/H1/H4), up to eight ordered
  scale-free parameters, a half-open validity interval
  `[valid_from, valid_until)` and non-zero provenance `evidence_id`.
  Unused parameter slots must be zero. Invalid, non-finite, expired or
  malformed descriptors fail closed.
- Constructors preserve the already-qualified native outputs rather than
  recomputing strategy math:
  - `tb_so_from_fib` consumes `tb_fib_level`;
  - `tb_so_from_harmonic` consumes `tb_harmonic_match`;
  - `tb_so_from_elliott` consumes `tb_elliott_match`.
- Mathematical equivalence compares family, variant mask, broker, instrument,
  timeframe, polarity, parameter count and declared parameters within a caller
  tolerance in `[0,.25]`. It ignores `evidence_id` and absolute validity
  dates, consistent with the M02 scale-invariant geometry contracts.
  `tb_so_intersects` separately checks whether two validity intervals overlap.
- `tb_so_identity` produces a deterministic 128-bit non-cryptographic FNV
  dedup tag over the ABI version, broker/instrument/timeframe, family, variant,
  polarity, parameter count and canonical binary64 parameter bits. Negative
  zero is canonicalized to positive zero. This tag is not authentication,
  signature or execution permission.
- `tb_so_deduplicate` accepts only valid descriptors active at `asof`, keeps
  the first deterministic representative, compares later inputs against
  retained representatives so tolerance chains are not transitively collapsed,
  accepts at most 128 inputs, forbids aliased input/output, and returns no
  partial output when capacity is insufficient.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTB_BUILD_SHADOW=ON \
  -DPython3_EXECUTABLE=/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python
cmake --build build --target test_strategy_ontology strategy_ontology_dump -j4
./build/test_strategy_ontology
python3 training/strategy_ontology_parity_test.py ./build/strategy_ontology_dump
ctest --test-dir build -R '^strategy_ontology_' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; stable family/frame catalog, all three
  geometry/Elliott constructors, validation negatives, active/intersection
  intervals, broker/instrument/timeframe/parameter identity changes,
  `-0.0` canonical identity, deterministic first-representative dedup,
  non-transitive tolerance anchoring, capacity failure without partial output,
  inactive/invalid input rejection, aliasing rejection and bounded input count
  passed.
- Independent Python reference parity: exit 0; 3/3 methods passed over the full
  descriptor validation, identity hash, activity, intersection, equivalence,
  dedup and non-transitive tolerance command stream.
- Focused CTest: 2/2 passed (`strategy_ontology_contracts`,
  `strategy_ontology_python_parity`).
- Release full CTest: 88/89 in the sandbox; only
  `retention_authority_ipc_contracts` failed because sandbox `bind` returned
  `EPERM`. The exact test passed outside the sandbox, giving 89/89 combined.
- Sanitizer full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only socket failure, 89/89
  combined after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined; M02.7 is not linked into
  the stable executable.
- The configured system Python lacked `cryptography`; full suites used the
  existing local pinned Python environment
  `/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python`
  (cryptography 51.0.1). No package was installed or changed.
- `git diff --check`: exit 0.

## Limits and next work

The ontology does not execute or economically qualify any strategy. It does not
yet provide cross-timeframe reasoning, volatility-normalized uncertainty,
correlation/cointegration math, cross-instrument ratios or authentic-market
evidence. DSE.16/DSE.7/DSE.8/DSE.17 recovery and authentic provider histories
remain unavailable, so DSE.18 training and economic gates remain
`BLOCKED`/`HOLD`. Production remains `HOLD`.
