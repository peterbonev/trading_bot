# M09 / M10 / M11 engineering, shadow and demo-mock qualification

Status:

- **M09:** `COMPONENT PASS / PHYSICAL STORAGE HOLD / PREREQUISITE HOLD`.
- **M10:** `READ-ONLY COMPONENT PASS / GENUINE OBSERVATION CAMPAIGN HOLD / PREREQUISITE HOLD`.
- **M11:** `AUTHORIZATION + MOCK LIFECYCLE COMPONENT PASS / ACTUAL DEMO EXECUTION — AUTHORIZATION REQUIRED`.
- **Overall:** `PRODUCTION_HOLD — EXTERNAL_DEPENDENCIES`.

## Baseline and source boundary

- Baseline `dev` for the current qualification view:
  `ea2af9d11efadbccb9f07ecc7bf55cdd62a78f3c`.
- Reconciled remote `main`: `dd5362d646f26362d4ddb54f3d97002af6ce8b65`;
  unchanged.
- No production deployment, broker connection, credential access, real-money
  order or main promotion occurred.
- M06–M08 prerequisites remain incomplete: authentic economic qualification,
  native HyperROOT integration and actual broker reconciliation are HOLD.

## M09 — full-system engineering qualification

### Implemented infrastructure

- `tools/m09_benchmark.c`: reproducible native latency/throughput/memory
  benchmark for mathematical recognition, causal pivots, ontology dedup,
  correlation/cointegration, volatility normalization, cross-instrument
  analysis, strategy proposal ranking, native observer snapshots, durable
  journal pairs and the read-only shadow pipeline.
- `scripts/m09_fault_campaign.py`: bounded runner over eleven independent
  storage, recovery, protection-generation, restart, reconciliation,
  multi-fill and mock-lifecycle fault modules with preserved logs.
- `scripts/m09_security_check.py`: release-oriented scan for high-confidence
  private keys/tokens in tracked production paths, live-mode refusal, shadow
  authority status and broker/order symbol absence in native binaries.
- New CTest registrations: `shadow_service_contracts`,
  `shadow_journal_contracts`, `shadow_service_cli_contracts`,
  `shadow_replay_cli_contracts`, `m09_security_contracts`,
  `m11_mock_lifecycle_contracts` and `ctrader_demo_mock_contracts`.

### Executed native builds and tests

All builds used `/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python`
because the configured system Python lacks `cryptography`. No package was
installed or changed.

- Current Release full CTest (base `13e0ec5` plus the M10 canonical shadow
  replay slice): 109/110 inside the sandbox, with only the sandbox
  Unix-socket `EPERM` failure; the exact isolated rerun outside the sandbox
  passed, giving **110/110 combined**. ASan/UBSan gave the same result:
  **110/110 combined**. Stable-only `TB_BUILD_SHADOW=OFF` gave 29/30 inside
  plus the exact IPC rerun, **30/30 combined**.
- Initial M09 component publication (base `e63c819`): Release full CTest 94/95
  inside the sandbox; only
  `retention_authority_ipc_contracts` failed with sandbox `bind EPERM`.
  The exact isolated rerun outside the sandbox passed, giving **95/95 combined**.
- ASan/UBSan full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): initial publication 95/95
  combined** after the isolated rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 23/24 inside the sandbox plus the exact
  IPC rerun at initial publication, **24/24 combined**. The stable executable remains
  `PRODUCTION_HOLD` with `orders_authorized=false`.
- M02 mathematical native/Python parity, scalar/SIMD, model gate/bank,
  registry shadow, observed shadow, risk/protection and durable execution
  regressions are included in the executed CTest roster.

### Fault-injection campaign

`scripts/m09_fault_campaign.py` completed **12/12 modules with exit 0**:

```
execution_storage_fault_test
recovery_scale_test
durable_protection_journal_test
protection_checkpoint_migration_test
active_protection_generation_test
protection_generation_integration_test
active_generation_authority_test
execution_authority_restart_test
execution_reconciliation_test
multifill_execution_integration_test
m11_mock_lifecycle_test
ctrader_demo_adapter_test
```

These cover storage write failures, corrupted/rolled-back journals, restart and
recovery, active protection generation, unavailable authority, unresolved
orders, reconciliation mismatch, duplicate/multiple fills, disconnect/unknown
acknowledgement and mandatory protection. They are software fault injection,
not physical power-loss qualification.

### Native benchmark evidence

Executed `./build/tb_m09_benchmark --journal-pairs 128` on the host reporting
`AMD Ryzen 7 5700U with Radeon Graphics`, max RSS **7,812 KiB** (latest
M10 journal/replay-hardening refresh, 14 metrics):

| Operation | Samples | p50 ms | p95 ms | p99 ms | Worst ms | Ops/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| harmonic_evaluate | 20,000 | 0.000040 | 0.000041 | 0.000041 | 0.021942 | 13,844,317.9 |
| elliott_evaluate | 20,000 | 0.000050 | 0.000060 | 0.000070 | 0.001392 | 12,228,167.8 |
| causal_pivot_push | 100,000 | 0.000040 | 0.000051 | 0.000060 | 0.011082 | 12,949,736.2 |
| strategy_ontology_dedup | 20,000 | 0.000200 | 0.000201 | 0.000250 | 0.022903 | 4,351,663.1 |
| correlation_evaluate | 10,000 | 0.001713 | 0.001733 | 0.002304 | 0.025739 | 529,560.2 |
| cointegration_evaluate | 2,000 | 0.008957 | 0.010190 | 0.010800 | 0.027152 | 108,289.9 |
| observer_snapshot | 20,000 | 0.000231 | 0.000241 | 0.000281 | 0.006904 | 3,795,574.9 |
| durable_journal_pair | 128 | 0.004930 | 0.006192 | 0.007303 | 0.023965 | 179,926.4 |
| volatility_normalization_pipeline | 20,000 | 0.002615 | 0.002686 | 0.003287 | 0.017473 | 372,779.0 |
| cross_instrument_pair | 5,000 | 0.015690 | 0.016150 | 0.019497 | 0.037562 | 63,021.7 |
| strategy_proposal_batch | 5,000 | 0.002304 | 0.002325 | 0.002615 | 0.007865 | 427,143.6 |
| shadow_journal_append | 64 | 0.003386 | 0.005451 | 0.010069 | 1.064132 | 49,027.5 |
| shadow_journal_verify | 16 | 0.078960 | 0.106643 | 0.106643 | 0.114087 | 11,928.5 |
| shadow_service_pipeline | 20 | 9.246923 | 9.408720 | 9.408720 | 9.646371 | 107.8 |

All research component budgets passed. They are not operator-approved release
budgets; the benchmark reports `physical_hardware_qualified=false` and
`physical_storage_verified=false`. Physical SSD/filesystem power-loss and
storage-controller qualification remain **BLOCKED**.

### Security checks

`scripts/m09_security_check.py` passed **7/7 checks**:

- 434 tracked production/source files scanned; no high-confidence private-key,
  GitHub-token or AWS-key finding;
- stable executable reports `PRODUCTION_HOLD` and `orders_authorized=false`;
- stable and shadow executables refuse `--live`;
- shadow executable reports `SHADOW_ONLY`, `orders_authorized=false` and
  `broker_access=false`;
- neither executable has undefined broker/order-submission symbols.
- Independent Python journal reference `training/shadow_journal_reference.py`
  verifies native-created self-test, replay and outcome journals and agrees
  field-for-field with the native verifier; both reject a rehashed record with
  `order_submitted=1`.
- GCC 14.2 `-fanalyzer` and Clang 19 `--analyze` were run over
  `shadow_journal.c`, `shadow_replay.c`, `shadow_main.c` and
  `tools/m09_benchmark.c`; all exited 0 with no analyzer findings after
  adding explicit `calloc` null guards to every benchmark path.

External credential-store, host isolation, privilege separation and physical
deployment security audits remain `NOT EXECUTED`.

## M10 — read-only shadow service

- `include/trading_bot/shadow_service.h`, `src/runtime/shadow_service.c` and
  `src/app/shadow_main.c` implement the native `trading_bot_shadow` executable.
- The only executable mode is `SHADOW_ONLY`; status reports
  `broker_access=false` and every other mode, including `--live`, is refused.
- The native decision record binds schema, feature ABI, model generation,
  instrument/regime/side/horizon/action, bid/ask, spread, fee/slip assumptions,
  accepted/rejected/frozen status, reason code, proposed quantity and SL/TP,
  fingerprint, decision latency and `order_submitted=false`. Hypothetical
  outcome is explicitly not recorded until a later observable replay exists.
- The executable links only the read-only shadow libraries; it has no broker
  adapter or order-submission symbol. The complete shadow component suite
  (bridge, integration, service, journal, service CLI and replay CLI) passes
  6/6 in Release and ASan/UBSan.
- The self-test is labeled `data_provenance=synthetic_component`. An
  authenticated feed, qualified model bank, genuine regime campaign,
  historical/shadow parity and economic/drift review are absent, so M10 remains
  **HOLD** for deployment qualification despite the read-only component PASS.
- `include/trading_bot/shadow_journal.h`, `src/runtime/shadow_journal.c` and
  `tests/unit/shadow_journal_test.c` add a native append-only 544-byte
  hash-chained decision journal. It binds provider/feed/instrument and
  data/model/policy/config/session hashes, validates every decision invariant,
  links at most one later hypothetical outcome to each decision, detects
  duplicate/conflicting decisions or outcomes, enforces chronological origin
  order, fsyncs each record under an exclusive file lock and verifies the
  complete file read-only. Invalid mode/order flags, non-finite prices,
  inconsistent geometry/deadlines, tampered hashes, broken predecessor chains,
  truncated records, symlinks and concurrent writers fail closed.
- `trading_bot_shadow` now supports `--shadow-only --self-test --journal PATH`
  (idempotent duplicate reporting and stored-record replay) and
  `--shadow-only --verify-journal PATH` (read-only `TBM10SHADOWJOURNAL01`
  summary). `tb_shadow_service_record.deadline_ms` is corrected to UTC epoch
  milliseconds. Focused shadow CTests pass 6/6 in Release
  and ASan/UBSan; synthetic component only, no authentic campaign or economic
  qualification is claimed. `training/shadow_journal_reference.py` provides
  independent Python verification of the fixed binary format and semantics.
- `include/trading_bot/shadow_replay.h` and `src/runtime/shadow_replay.c` add
  a bounded `TBSHPLAN1` calendar/key/policy parser and canonical `TBQSEQ01`
  replay. The stream is opened once with `O_NOFOLLOW`, hashed on that
  descriptor, rewound and decoded causally through `tb_tick_m1` and the native
  observer. Eligible H1 origins run the shadow service with an explicitly
  unqualified fixture model, append decisions and later observable hypothetical
  outcomes to the durable journal, and report incomplete/missing windows
  without fabricating bars. `shadow_replay_cli_contracts` exercises the full
  synthetic component flow plus malformed plans, tampered/symlinked streams,
  idempotency, parity and gap handling; Release and ASan/UBSan shadow suites
  pass 6/6. Native-generated replay journals are independently verified by
  `training/shadow_journal_reference.py`. No authentic campaign or
  model-bank qualification is claimed.

## M11 — authorized demo execution preparation

- `training/demo_authorization.py` validates a complete
  `TBDEMOAUTH01` account-specific demo authorization: demo environment,
  broker/account identity, no real-money credential access, bounded exposure/
  margin/quantity, allowed instruments/operations, expiration, emergency stop,
  credential scope and evidence hash. Missing/invalid authorization returns
  `AUTHORIZATION REQUIRED`; metadata validation never grants order authority.
- `training/m11_mock_lifecycle.py` implements a mock-only broker and lifecycle
  covering reservation, intent, acceptance/rejection/unknown, partial and
  duplicate fills, mandatory SL/TP, disconnect/reconnect, unresolved-order
  freeze, reconciliation, restart/replay and settlement.
- Mock lifecycle tests pass 3/3 and report `order_authorized=false`,
  `execution_qualified=false`, `source_authenticated=false` and
  `production_qualified=false`.
- `training/ctrader_demo_adapter.py` implements a strict offline
  `MockCTraderDemoTransport` lifecycle using verified official cTrader payload
  IDs/enums (`ORDER_PARTIAL_FILL=11` included). MARKET entries omit absolute
  SL/TP as required by the official `ProtoOANewOrderReq` schema; the adapter
  immediately sends `ProtoOAAmendPositionSLTPReq` after a fill and blocks new
  entries until the broker confirms matching protection. It covers partial and
  duplicate fills, reordered/conflicting acknowledgements, reconciliation,
  kill switch, three-consecutive-loss stop, reducing-only protection/close,
  operator review, immutable authorization, scope-bound fsynced journal,
  concurrent-writer refusal, corruption/tamper rejection, restart and
  simulated disk-full recovery.
- The cTrader offline demo lifecycle suite passes 18/18 tests and is
  registered as `ctrader_demo_mock_contracts` in Release, ASan/UBSan and
  stable-only suites. See [ctrader-demo-mock.md](ctrader-demo-mock.md).
- No account-specific demo authorization or authenticated demo credentials were
  supplied. Actual demo connection, broker acknowledgement and order submission
  therefore remain **AUTHORIZATION REQUIRED**; no synthetic/mock result is
  represented as demo-broker qualification.

## Exact blockers and M12 handoff

M12 release preparation cannot begin from a qualified candidate until:

1. M00/M01 DSE archives and trained banks are recovered and qualified.
2. M03 native HF-X/HyperROOT integration is qualified against the pinned
   dependency.
3. M04–M06 authentic broker-specific corpora, trained expert banks, single
   orchestrator and independent authentic-market economic/safety gates pass.
4. M07–M08 actual protected model/risk authority and broker reconciliation are
   independently qualified.
5. Physical target SSD durability/power-loss tests, operator-approved release
   performance/risk budgets and external host security review pass.
6. M10 observes a predeclared genuine-market campaign with historical/shadow
   parity and drift/economic review.
7. M11 receives explicit account-specific demo authorization and completes the
   controlled actual demo campaign.

## Reproduce

```sh
cmake --build build -j4
ctest --test-dir build -R '^(shadow_|m09_security|m11_mock|ctrader_demo_mock)' --output-on-failure
python3 scripts/m09_security_check.py --repo . \
  --stable build/trading_bot --shadow build/trading_bot_shadow
<venv-python> scripts/m09_fault_campaign.py --repo . \
  --python <venv-python> --output .agent-loop/m09-fault-campaign.json
./build/tb_m09_benchmark --journal-pairs 128
```
