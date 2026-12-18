# M02.4 — deterministic Fibonacci and XABCD harmonic geometry

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Contract

- Baseline: `dev` `a40251b0220474dbe69b2f656c0343fd57fc6637`; remote `main`
  `3bc6582b8f9e0bc6fff82a14af2b26e763e3f377`, unchanged.
- Canonical source: `include/trading_bot/strategy_geometry.h` and
  `src/strategy/strategy_geometry.c` (ABI 1); CMake target `tb_strategy_geometry` is
  built only with `TB_BUILD_SHADOW` and grants no execution authority.
- A swing point is a finite positive price with a positive completion minute.
  Inputs must be completed points; this kernel does not discover pivots and
  cannot fabricate a point before confirmation.
- Fibonacci retracement uses `L = terminus + ratio*(origin-terminus)` for
  ratio in `[0,1]`. Extension uses `L = origin + ratio*(terminus-origin)` for
  ratio `>=1`. The result is valid from `terminus.at` until an explicit
  caller-provided `valid_until`, which must be strictly later. Nonpositive,
  infinite, equal-endpoint and reversed-time inputs fail closed.
- XABCD input requires five strictly increasing completed points with positive
  finite prices, alternating leg signs, `C` not crossing beyond `A`, and `D`
  beyond `B`. The four ratios are `AB/XA`, `BC/AB`, `CD/BC`, `AD/XA`.
- Pattern bands are frozen to the research ontology:

| Pattern | AB/XA | BC/AB | CD/BC | AD/XA |
|---|---|---|---|---|
| Gartley | .618 | .382–.886 | 1.13–1.618 | .786 |
| Bat | .382–.5 | .382–.886 | 1.618–2.618 | .886 |
| Butterfly | .786 | .382–.886 | 1.618–2.618 | 1.27 |
| Crab | .382–.618 | .382–.886 | 2.618–3.618 | 1.618 |
| Deep Crab | .886 | .382–.886 | 2–3.618 | 1.618 |
| Alternate Bat | .382 | .382–.886 | 2–3.618 | 1.13 |

- The caller supplies a relative tolerance in `[0, .25]`. Every matching
  pattern bit is returned in one deterministic mask; there is no trained
  classifier, winner selection or inverse-trade implication. No match fails
  with a cleared result. The match is valid from `D.at` until the explicitly
  supplied strictly later expiry.
- Equivalence compares pattern mask, direction and all four ratios under
  scale/translation within a caller tolerance. Absolute prices are normalized
  out; each observation retains its own validity interval.

## Reproduce

```sh
cmake --build <build> --target test_strategy_geometry strategy_geometry_dump -j4
./<build>/test_strategy_geometry
python3 training/strategy_geometry_parity_test.py ./<build>/strategy_geometry_dump
ctest --test-dir <build> -R '^strategy_geometry_' --output-on-failure
```

## Executed evidence

- Native unit contract: exit 0; Fibonacci levels/identities, all six XABCD
  patterns in both directions, reflection/scale equivalence, pattern table
  integrity and malformed-input rejection passed.
- Independent Python reference parity: exit 0; 2/2 test methods over 51 native
  cases passed, including every pattern, down reflections, transformed
  geometries, Fibonacci reversal/complement identities and invalid inputs.
- Focused CTest: 2/2 passed (`strategy_geometry_contracts`,
  `strategy_geometry_python_parity`).
- Release CTest: 82/83 in the sandbox; the sole `EPERM` socket test passed when
  run outside the sandbox, giving 83/83 combined.
- ASan/UBSan CTest (`ASAN_OPTIONS=detect_leaks=0`): same result, 83/83
  combined.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined.
- `git diff --check`: exit 0.

## Limits and next work

The kernel is synthetic/mathematical only. It does not qualify pivot detection,
pattern prevalence, directional accuracy, transaction costs, profitability,
instrument/regime eligibility or live inference. Authentic provider histories
needed for economic qualification remain unavailable in this cycle, and
DSE.18 actual training remains `BLOCKED` on the missing DSE16/DSE7/DSE8 and
DSE.17 artifacts. No production model, risk guard or broker authority changed.
