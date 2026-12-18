# M10 canonical TBQSEQ01 shadow replay

Status: `CANONICAL COMPONENT REPLAY PASS / GENUINE MARKET CAMPAIGN HOLD`.

## Purpose and authority boundary

`include/trading_bot/shadow_replay.h`, `src/runtime/shadow_replay.c` and the
`trading_bot_shadow --shadow-only --replay-plan` mode extend the read-only
shadow service beyond its single synthetic self-test. The replay consumes an
explicit calendar and a canonical `TBQSEQ01` quote stream, reconstructs M1 bars
causally through the native quote/M1/indicator libraries, and records eligible
decisions in the durable shadow journal.

The executable remains `SHADOW_ONLY` with `broker_access=false`,
`order_submitted_any=false`, `model_qualified=false`,
`authentic_market_data=false` and `campaign_qualified=false`. It has no
broker, credential, account-mutation or order-submission path. All provenance
hashes are derived from the actual plan, calendar, stream and component policy.

## Plan format

`TBSHPLAN1` is a bounded line-oriented text file. Required fields are:

    TBSHPLAN1
    start=<UTC minute>
    end=<UTC minute>
    bar_basis=bid|ask|mid
    provider_id=<u32>
    feed_id=<u32>
    instrument_id=<u32>
    market_type_id=<u32>
    key_instrument=<0..3>
    key_regime=<0..2>
    key_side=<0..1>
    key_horizon=<5|15|30|60>
    key_action=<1..63>
    min_contiguous=<u32>
    max_quote_age_ms=<u64>
    evidence_ttl_min=<u64>
    multiplier=<double>
    leverage=<1..20 for FX/metals keys, up to 100 otherwise>
    min_qty=<double>
    step=<double>
    fee_bps=<nonnegative double>
    slip_bps=<nonnegative double>
    data_manifest_sha256=<64 hex chars>
    session=<UTC start minute> <UTC end minute>

At least one `session` is required; up to 64 sorted, non-overlapping open
intervals are accepted. Unknown or duplicate scalar keys, embedded NUL bytes,
non-finite/negative policy values, invalid key geometry, overlaps and wrong
window bounds fail closed.

The stream must be a regular file (symlinks refused) whose raw SHA-256 equals
`data_manifest_sha256`. It is opened once with `O_NOFOLLOW`, hashed, rewound and
decoded from the same descriptor, eliminating a path-swap race.

## Causal replay behavior

- `tb_qseq_open`/`tb_qseq_next` enforce exact `TBQSEQ01` magic, contiguous
  sequence numbers, finite positive uncrossed quotes and nondecreasing UTC
  milliseconds.
- `tb_tick_m1` uses the declared calendar and explicit bar basis. It emits only
  completed M1 bars and never fabricates a bar for a missing minute or a
  scheduled closure.
- The native observer receives only completed bars. An origin is eligible only
  when the current quote minute equals the completed bar origin, the origin is
  an H1 boundary, and the full observed snapshot (all frames, pivots and
  contiguous warm-up) is ready. Warm-up origins are counted explicitly.
- The session containing the origin supplies the risk session end. A horizon
  that does not fit before that session end is rejected by the deterministic
  risk gate, not silently extended.
- The component uses an explicitly unqualified fixture model (generation 1,
  fit end 60, qualified end 120, unit scale, final bias 0.05) and fixed
  policy caps (margin 0.35, total risk 0.02, trade risk 0.01). It is not a
  trained, qualified or broker-specific model bank; the output states this
  directly.
- Eligible `ALLOWED`, `REJECTED` and `FROZEN` outcomes are all journaled. Each
  record binds the quote sequence, key, generation, spread, declared
  fee/slippage, proposal fields, fingerprint and session/config/policy/model
  hashes. The synthetic stream used in tests produces rejected decisions only;
  allowed-decision journaling is qualified separately by the component
  self-test and journal unit tests.

## Hypothetical outcomes

An outcome is appended only after a later observed quote exists:

- For `ALLOWED` decisions, the outcome is due at or after `deadline_ms`.
  The hypothetical exit is the observed bid for a long or ask for a short, and
  `outcome_net_bps = 10000 * direction * (exit - entry) / entry -
  2 * (fee_bps + slip_bps)`.
- For `REJECTED` or `FROZEN` decisions, the outcome is due after the configured
  horizon and records direction-adjusted mid-to-mid movement without position
  or cost claims.
- Outcomes that never become observable before the end of the replay are
  counted as `pending_outcomes`; no future quote, bar or fill is invented.
- Outcome records are explicitly `HYPOTHETICAL_OUTCOME` and never represent
  broker executions.

The journal uses the same append-only hash-chain, duplicate/conflict,
chronological-origin, fsync and read-only verification rules as the durable
decision journal. Replaying the identical plan and stream into an existing
journal is idempotent (the journal sequence does not grow).

## Incomplete and invalid inputs

- A stream that ends before a tick at `end` is `INVALID`.
- A stream with a tick at `end` but a missing preceding open minute can leave
  `completed_origin < end`; the replay returns `INCOMPLETE` (exit 1) without
  synthesizing the missing bar, while already completed decisions remain in a
  valid journal.
- Malformed, truncated, out-of-window, tampered, symlinked or wrong-window
  streams fail closed with `INVALID` (exit 6).

## CLI output

`trading_bot_shadow --shadow-only --replay-plan PLAN STREAM JOURNAL` prints one
`TBM10SHADOWREPLAY01` JSON object containing status, bar/origin/decision/
outcome counts, completed origin, journal sequence/head, plan/stream/model/
policy/config/session SHA-256 hashes and key/identity fields. It always reports
`shadow_only=true`, `broker_access=false`, `order_submitted_any=false`,
`model_qualified=false`, `authentic_market_data=false` and
`campaign_qualified=false`.

Exit codes: `0` complete, `1` incomplete window, `6` invalid plan/stream or
journal failure.

## Executed qualification

Focused Release and ASan/UBSan tests:

    ctest --test-dir build -R '^shadow_' --output-on-failure
    ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1       ctest --test-dir build-san -R '^shadow_' --output-on-failure

Both passed 6/6: shadow bridge/integration/service/journal/service CLI and
`shadow_replay_cli_contracts`.

`shadow_replay_cli_contracts` adds five end-to-end tests over a synthetic
15,361-quote `TBQSEQ01` component stream (15,360 completed M1 bars):

- causal replay, journal verification, idempotent rerun and pending-outcome
  accounting;
- fresh-run deterministic parity at identical origins, excluding only measured
  latency and chain-dependent record hashes;
- malformed/duplicate/unknown/overlapping/non-finite/embedded-NUL plans,
  wrong-window streams and symlinked streams;
- tampered stream hash and unwritable journal refusal;
- missing-minute `INCOMPLETE` handling without a fabricated bar.

In the synthetic run, 57 eligible H1 origins produced 57 rejected decisions
(the strict native filter admitted no trade), 56 outcomes resolved and 1
remained pending at the window edge. These are component diagnostics, not
market economics or strategy profitability.

## Independent reference verification

`shadow_replay_cli_test.py` independently verifies every generated journal
with `training/shadow_journal_reference.py`. The Python reference checks the
fixed 544-byte layout, SHA-256 chain, semantic decision invariants, chronological
identity, outcome causality/linkage and copied provenance, then its summary is
compared with the native `--verify-journal` result. Both implementations also
reject a record whose hash chain is re-computed after setting
`order_submitted=1` (covered by `shadow_service_cli_test.py`). Fresh-run parity
compares decision and outcome fields at
identical causal origins, excluding only measured decision latency and the
chain-dependent record hashes.

## Limits and non-claims

This is a canonical quote-stream replay component using synthetic stream data
and an explicitly unqualified fixture model. It does not qualify authentic
Forex/metals observations, a trained broker-specific model bank, full
historical/shadow cross-engine parity, broker execution, economic return or
physical hardware durability. M10 remains `HOLD` for a genuine campaign and
the repository remains `PRODUCTION_HOLD`.

Reproduce:

    cmake --build build -j4
    ctest --test-dir build -R '^shadow_replay_cli_contracts$' --output-on-failure
    python3 tests/integration/shadow_replay_cli_test.py build/trading_bot_shadow
