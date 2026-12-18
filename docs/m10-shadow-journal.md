# M10 durable shadow decision journal

Status: `DURABLE DECISION JOURNAL COMPONENT PASS / GENUINE SHADOW CAMPAIGN HOLD`.

## Authority boundary

`include/trading_bot/shadow_journal.h`, `src/runtime/shadow_journal.c` and the
`trading_bot_shadow` updates add a local, append-only evidence store for the
read-only shadow service. The component keeps `mode=SHADOW_ONLY`,
`order_submitted=false`, `broker_access=false` and
`order_authorized=false`. It has no broker, credential, account-mutation or
order-submission dependency. Every decision record is immutable; hypothetical
outcomes are appended as separate linked records and are never labeled as
broker executions.

## Journal format

The journal is a fixed-format little-endian binary file:

- 16-byte header: magic `TBSHJ001`, ABI version `1`, record size `544`.
- 544-byte records: 512 canonical content bytes plus a 32-byte SHA-256 record
  hash over those 512 bytes.
- Record fields bind sequence, record kind, flags, decision origin, quote
  timestamp, provider/feed/instrument/market-type numeric identities, quote
  sequence, native key, decision/allowed/frozen status, feature ABI, reason
  code, model generation, bid/ask/spread/cost assumptions, proposal quantity,
  entry/SL/TP, decision deadline, decision latency, feature fingerprint,
  data-model-policy-config-session SHA-256 provenance hashes, previous hash
  and record hash.

Decision records require:

- `SHADOW_ONLY` flag set, outcome flag clear, `order_submitted=0`,
  `hypothetical_outcome_recorded=0`, feature ABI `1`;
- consistent decision/allowed/frozen/reason values, valid native key,
  non-zero generation, non-future quote timestamp and non-zero provenance
  hashes;
- for `ALLOWED`: finite positive quantity/entry/SL/TP, long or short geometry
  matching the key side, positive uncrossed quote, non-zero feature
  fingerprint, and exact deadline `(origin + horizon) * 60000` ms;
- for `REJECTED` or `FROZEN`: zero proposal fields and zero deadline, while
  retaining the causal observation, reason code, spread and provenance so the
  abstention can be reproduced and analyzed later.

Hypothetical outcome records have their own kind and `HYPOTHETICAL_OUTCOME`
flag. They link the decision sequence and decision record hash, require a
later source sequence and observation timestamp, require an outcome timestamp
at or after the allowed decision deadline, copy decision provenance, and
record finite positive price plus net-bps outcome. A decision may have at most
one outcome record.

## Durability, idempotency and integrity

`tb_shadow_journal_open` opens an existing journal read/write or creates a new
one with `O_EXCL` and mode `0600`; it never truncates or repairs an existing
file. It takes a non-blocking exclusive `flock`, rejects symlinks and
non-regular files, verifies the exact file size and header, and replays every
record before returning a writable handle.

Each append:

1. verifies the in-memory chain against the on-disk file size;
2. rejects malformed, non-finite, contradictory or out-of-order records;
3. detects exact decision replay using the logical identity
   `(provider_id, feed_id, instrument_id, market_type_id, origin, generation,
   config_sha256, session_scope_sha256, key)`;
4. returns `TB_SHADOW_JOURNAL_DUPLICATE` without writing when the content
   matches (measured decision latency is excluded from replay identity but is
   preserved from the immutable first record), or `TB_SHADOW_JOURNAL_ERROR`
   when the same identity has conflicting content;
5. writes one complete 544-byte record and calls `fsync`; a short write is
   truncated back when possible and the handle is blocked fail-closed.

`tb_shadow_journal_append_outcome` provides exact-duplicate idempotency and
rejects conflicting outcomes, unknown decision identities, causal inversion,
duplicate outcomes and outcomes before the allowed deadline.

`tb_shadow_journal_verify` opens the file read-only without modifying it and
recomputes every record hash, predecessor link, sequence, semantic invariant
and outcome link. It returns counts for decisions, allowed/rejected/frozen
decisions and outcomes plus the verified head hash. A hash chain does not
detect truncation of a complete suffix by itself; callers must compare the
verified head to an independently retained head/watermark, as demonstrated by
the unit tests.

## CLI integration

The existing read-only executable modes remain:

    trading_bot_shadow --status
    trading_bot_shadow --shadow-only --self-test

New `SHADOW_ONLY` modes are:

    trading_bot_shadow --shadow-only --self-test --journal PATH
    trading_bot_shadow --shadow-only --verify-journal PATH

The self-test journal mode appends the deterministic synthetic component
decision with explicit synthetic provenance hashes and reports
`journal_sequence`, `journal_records`, `journal_appended`,
`journal_duplicate`, `journal_head`, `model_qualified=false` and
`authentic_market_data=false`. An exact rerun reports a duplicate and prints
the stored immutable record. The verifier prints a `TBM10SHADOWJOURNAL01`
summary with `order_submitted_any=false` and `broker_access=false`, and exits
non-zero for missing or corrupt journals.

The `tb_shadow_service_record.deadline_ms` value is also corrected to UTC
epoch milliseconds (`(origin + horizon) * 60000`) rather than raw minutes, so
the public record and journal deadline agree.

## Executed qualification

Commands and results:

    ./build/test_shadow_journal
    # M10 shadow journal PASS: durable hash chain, outcomes, corruption and rollback detection

    ctest --test-dir build -R '^shadow_(service|journal)' --output-on-failure
    # 3/3 PASS: shadow_service_contracts, shadow_journal_contracts,
    # shadow_service_cli_contracts

The unit tests cover creation, append, chronological rejection, duplicate
idempotency with differing measured latency, conflicting decision rejection,
restart/replay, qualified/authentic provenance flags without order authority,
outcome causality/deadline/idempotency/conflict, malformed and adversarial
records, header/hash/previous-hash tampering, record substitution, truncated
files, valid-prefix rollback vs external head, zero-byte files, symlink
rejection, exclusive-writer locking and external file-size mutation.

The CLI tests cover `--self-test --journal`, idempotent duplicate reporting,
read-only verification, corruption detection and missing-journal refusal.
ASan/UBSan focused execution also passed `shadow_(service|journal)` 3/3.

## Independent reference parity, benchmark and static analysis

`training/shadow_journal_reference.py` is an independent read-only Python
implementation of the 544-byte journal layout, SHA-256 chain, record semantics,
chronological decision identity, outcome causality and link checks. It verifies
native-generated journals in both the self-test CLI suite and the canonical
replay suite, and its summary is compared field-for-field with the native
`--verify-journal` output. A rehashed record with `order_submitted=1` is
rejected by both native and Python verifiers, proving semantic checks do not
rely on the hash alone.

`tools/m09_benchmark.c` now measures the shadow journal in addition to the
existing math and shadow-service metrics (14 metrics total, 14/14
`COMPONENT_PASS` on host-reported AMD Ryzen 7 5700U, max RSS 7,812 KiB):

| Operation | Samples | p50 ms | p95 ms | p99 ms | Worst ms | Ops/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| shadow_journal_append | 64 | 0.003386 | 0.005451 | 0.010069 | 1.064132 | 49,027.5 |
| shadow_journal_verify | 16 | 0.078960 | 0.106643 | 0.106643 | 0.114087 | 11,928.5 |

The verify sample reads a 32-decision journal. Both use research component
budgets (50 ms p99); the benchmark runs on the container filesystem and still
reports `physical_storage_verified=false`, so this is not physical SSD or
power-loss qualification.

GCC 14.2 `-fanalyzer` and Clang 19 `--analyze` were run over
`shadow_journal.c`, `shadow_replay.c`, `shadow_main.c` and
`tools/m09_benchmark.c`; all exited 0 with no analyzer findings after adding
explicit `calloc` checks to every benchmark path.

## Limits and non-claims

This is a component qualification using the synthetic self-test decision. It
does not qualify a genuine market-observation campaign, authentic Forex/metals
data, a trained model bank, broker execution, economic performance or physical
power-loss durability. M10 remains `HOLD` for genuine deployment
qualification and the overall repository remains `PRODUCTION_HOLD`.

Reproduce:

    cmake --build build -j4
    ctest --test-dir build -R '^shadow_(service|journal)' --output-on-failure
    ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1       ctest --test-dir build-san -R '^shadow_(service|journal)' --output-on-failure
