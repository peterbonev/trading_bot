# M02.11 — strategy ontology extension and proposal integration

Status: `COMPONENT PASS`; shadow research library only; production `HOLD`.

## Scope and authority

- Baseline: `dev` `a657b07fa5ce1bc637d3b8766ea9bb2e0c3f9916`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical sources:
  - `include/trading_bot/strategy_ontology.h` and
    `src/strategy/strategy_ontology.c` (extended; existing ABI 1 descriptors and
    constructors preserved);
  - `include/trading_bot/strategy_proposal.h` and
    `src/strategy/strategy_proposal.c` (new ABI 1 research library, built only
    with `TB_BUILD_SHADOW`).
- This stage connects the deterministic mathematical families to one canonical
  ontology and a deterministic proposal-evaluation layer. It does not create a
  second trading orchestrator, place orders, size positions, construct SL/TP,
  bypass risk rules or alter the existing neural consultant. Per-group
  `tb_strategy_reference` records are mathematical reference proposals for the
  existing single orchestrator and side-path adaptive learner; the consultant
  and deterministic risk authority remain sole proposal/execution paths.

## Canonical ontology extensions

- **Single-instrument volatility-normalized descriptor:**
  `tb_so_from_volatility` consumes a validated M02.9
  `tb_vol_normalized_pattern` with 1..8 dimensionless features. The pattern
  regime maps exactly to variant `TB_SO_VOL_LOW`, `TB_SO_VOL_NORMAL` or
  `TB_SO_VOL_HIGH` under family `TB_SF_ATR_EWMA`; features fill ordered
  parameters, caller polarity is validated, and the pattern validity interval
  and evidence ID are preserved. Existing `tb_so_validate`, `tb_so_active`,
  `tb_so_equivalent`, `tb_so_identity` and `tb_so_deduplicate` apply unchanged.
- **Paired cross-instrument descriptor:** `tb_cross_strategy` preserves broker,
  `instrument_a`, `instrument_b`, family, variant, timeframe, polarity, validity
  and evidence ID. Both instruments are part of validation, equivalence and the
  domain-separated 128-bit deterministic identity tag
  (`TB_STRATEGY_CROSS_ABI`, `TB_SO_CROSS_DOMAIN`). Equivalence ignores evidence
  and absolute validity dates while requiring exact broker/both-instrument/
  timeframe/family/variant/polarity identity and parameters within `[0,.25]`.
  Deduplication is first-representative with retained-representative comparison,
  bounded at 128 inputs and no partial output on capacity failure.
- Canonical M02.10 constructors:
  - `tb_so_cross_from_correlation` requires available correlation evidence and
    stores `[correlation, interval_low, interval_high]`; polarity is the sign of
    the correlation.
  - `tb_so_cross_from_cointegration` requires an available cointegrated policy
    with mean-reversion evidence and stores
    `[beta, spread_z, r2, adf_residual, mean_reversion_z]`; polarity is the
    sign of `mean_reversion_z`.
  - `tb_so_cross_from_ratio` requires available divergence and momentum and
    stores `[log_normalized_price_ratio, ratio_sd,
    volatility_scaled_divergence, relative_momentum]`; polarity is the sign of
    relative momentum.
  - Cross-strategy polarity describes a relation between the two instruments;
    it is not interpreted as a direct BUY/SELL instruction for either
    instrument. Missing prerequisites or invalid parameters fail closed with
    cleared output.

## Proposal evaluation and ranking

- `tb_strategy_candidate` binds either a canonical single descriptor or a
  canonical paired cross descriptor to caller-supplied, cost-adjusted
  `expected_net_bps`, nonnegative `uncertainty_bps` and `cost_bps`, confidence in
  `[0,1]`, `observed_at`, and explicit evidence flags. `cost_bps` is recorded
  and validated but is not subtracted again because `expected_net_bps` is
  declared cost-adjusted.
- Bridge constructors consume M02.9/M02.10 results directly. Cross constructors
  automatically record known cross-instrument contradiction
  (`TB_SP_EVIDENCE_CONTRADICTION`) or missing contradiction evidence
  (`TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN`). Unknown contradiction blocks
  admission rather than silently treating it as no contradiction.
- **Causal validity:** the descriptor must be active at `policy.asof`, and
  `observed_at` must lie in `[descriptor.valid_from, asof]`. Invalid descriptors,
  inactive descriptors, future observations, unknown flags, non-finite
  economics, out-of-range confidence, neutral polarity, contradictory evidence,
  insufficient economic edge, low confidence and excessive uncertainty are
  retained in the assessment output with explicit reason bits but are never
  eligible.
- **Economic lower bound and ranking:** `lower_bound_bps = expected_net_bps -
  critical_z * uncertainty_bps`, where `critical_z` is caller-locked. Eligible
  candidates are ranked by lower bound descending, expected net descending,
  uncertainty ascending, cost ascending, confidence descending, then stable
  broker/instrument/timeframe/family/variant/polarity/identity/evidence
  tie-breakers. The ranked input indices and per-candidate ranks are retained.
- **Deterministic deduplication:** structurally valid, active, causally valid
  candidates use the ontology equivalence rules. Equivalent candidates are
  resolved by locally eligible first, then economic rank keys, evidence ID and
  input index; the stronger representative is retained regardless of input
  order. Duplicates remain in the audit output with `duplicate_of` and
  `TB_SP_REASON_DUPLICATE`.
- **Cross-timeframe reasoning:** locally eligible unique candidates are grouped
  deterministically by `(scope, broker, instrument_a, instrument_b)`. Per-group
  six-frame masks record bull, bear and same-frame conflicts; `anchor_polarity`
  is derived from the caller-locked anchor timeframe. Cross-timeframe conflict
  blocks all candidates in the group; same-frame conflicts block the conflicted
  frame. With `require_anchor_alignment=1`, a candidate additionally requires a
  non-conflicted anchor with matching polarity; missing or opposing anchors are
  explicitly reported. With `require_anchor_alignment=0`, only direct
  same-frame/cross-timeframe contradictions block admission.
- **Reference proposal and orchestrator bridge:** each group with an eligible
  candidate publishes the top-ranked `tb_strategy_reference` (scope, family,
  variant, polarity, broker/instruments, validity, identity, economic bounds;
  no entry/SL/TP/quantity). `tb_sp_orchestrator_support` is a read-only query
  that reports whether an existing directional action (+1 long or -1 short)
  has matching support from a single-instrument mathematical reference group.
  It never creates or modifies a trade proposal, never maps paired relation
  polarity directly to a single-instrument action and never grants broker or
  order authority.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTB_BUILD_SHADOW=ON \
  -DPython3_EXECUTABLE=/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python
cmake --build build --target test_strategy_extension test_strategy_proposal strategy_proposal_dump -j4
./build/test_strategy_extension
./build/test_strategy_proposal
python3 training/strategy_proposal_parity_test.py ./build/strategy_proposal_dump
ctest --test-dir build -R '^(strategy_extension|strategy_proposal|strategy_ontology)' --output-on-failure
```

## Executed evidence

- `strategy_extension_contracts`: exit 0; volatility descriptor regime/variant
  mapping, parameter bounds, constructor rejection and clearing, cross
  correlation/cointegration/ratio constructors, both-instrument identity,
  validity/equivalence, invalid-variant/parameter rejection and deterministic
  cross deduplication passed. Existing M02.7
  `strategy_ontology_contracts` and `strategy_ontology_python_parity` remained
  PASS unchanged.
- `strategy_proposal_contracts`: exit 0; Fibonacci, harmonic, Elliott,
  volatility-normalized and cross-instrument candidates; all rejection reason
  bits; stronger-representative dedup under input reordering; six-frame masks;
  cross-timeframe and same-frame conflicts; anchor-missing/conflict behavior
  under both policy modes; economic lower-bound ranking; orchestrator support;
  contradiction/unknown vetoes; cross-reference isolation; 16-group capacity
  failure; empty input and alias rejection passed.
- `strategy_proposal_python_parity`: exit 0; 4/4 methods passed over a 207-command
  stream producing 165 expected output lines, covering single/cross ontology
  constructors, validation/identity/equivalence/dedup, cross candidate bridges,
  full evaluation assessments/groups/references/ranks, orchestrator support and
  fail-closed invalid-policy/group-capacity paths.
- Focused CTest: 3/3 passed (`strategy_extension_contracts`,
  `strategy_proposal_contracts`, `strategy_proposal_python_parity`).
- Release full CTest: 105/106 inside the sandbox; only
  `retention_authority_ipc_contracts` failed because sandbox `bind` returned
  `EPERM`. The exact test passed outside the sandbox, giving 106/106 combined.
- Sanitizer full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only socket failure, 106/106
  combined after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 27/28 inside the sandbox plus the exact
  IPC rerun outside the sandbox, giving 28/28 combined; M02.11 is not linked
  into the stable executable.
- `git diff --check`: exit 0.

## Limits and next work

All inputs and economics are caller-supplied synthetic fixtures; no threshold
is calibrated to market results, no model weights are trained, and no authentic
economic or disaster-safety qualification follows from this component. The
neural consultant and deterministic risk authority are unchanged and remain
the only proposal/execution path. DSE.16/DSE.7/DSE.8/DSE.17 recovery, authentic
broker bid/ask corpora, native HF-X/HyperROOT integration, physical hardware
qualification, genuine shadow observations and authorized demo execution remain
external blockers; production remains `HOLD`.
