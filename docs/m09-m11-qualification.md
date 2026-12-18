# M09 / M10 / M11 engineering, shadow and demo-mock qualification

Status:

- **M09:** `COMPONENT PASS / PHYSICAL STORAGE HOLD / PREREQUISITE HOLD`.
- **M10:** `READ-ONLY COMPONENT PASS / GENUINE OBSERVATION CAMPAIGN HOLD / PREREQUISITE HOLD`.
- **M11:** `AUTHORIZATION + MOCK LIFECYCLE COMPONENT PASS / ACTUAL DEMO EXECUTION — AUTHORIZATION REQUIRED`.
- **Overall:** `PRODUCTION_HOLD — EXTERNAL_DEPENDENCIES`.

## Baseline and source boundary

- Baseline `dev` for the current qualification view:
  `13e0ec5200b238d30120269f8a65473f3454dc7d`.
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
`AMD Ryzen 7 5700U with Radeon Graphics`, max RSS **9,628 KiB** (latest
M02.9-M02.11 refresh):

| Operation | Samples | p50 ms | p95 ms | p99 ms | Worst ms | Ops/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| harmonic_evaluate | 20,000 | 0.000030 | 0.000040 | 0.000041 | 0.000962 | 15,598,957 |
| elliott_evaluate | 20,000 | 0.000050 | 0.000051 | 0.000060 | 0.001734 | 13,528,047 |
| causal_pivot_push | 100,000 | 0.000040 | 0.000050 | 0.000050 | 0.008646 | 13,973,975 |
| strategy_ontology_dedup | 20,000 | 0.000190 | 0.000191 | 0.000191 | 0.009298 | 4,645,067 |
| correlation_evaluate | 10,000 | 0.001543 | 0.001573 | 0.002044 | 0.035187 | 601,473 |
| cointegration_evaluate | 2,000 | 0.007875 | 0.007935 | 0.009188 | 0.018956 | 125,808 |
| observer_snapshot | 20,000 | 0.000201 | 0.000250 | 0.000281 | 0.008446 | 4,254,737 |
| durable_journal_pair | 128 | 0.004308 | 0.005039 | 0.006292 | 0.020259 | 219,336 |
| volatility_normalization_pipeline | 20,000 | 0.002325 | 0.002494 | 0.002956 | 0.014608 | 417,335 |
| cross_instrument_pair | 5,000 | 0.014258 | 0.017333 | 0.018044 | 0.035588 | 68,307 |
| strategy_proposal_batch | 5,000 | 0.002144 | 0.002404 | 0.002675 | 0.015159 | 454,328 |
| shadow_service_pipeline | 20 | 8.508189 | 9.526354 | 9.526354 | 10.577112 | 114.8 |

All research component budgets passed. They are not operator-approved release
budgets; the benchmark reports `physical_hardware_qualified=false` and
`physical_storage_verified=false`. Physical SSD/filesystem power-loss and
storage-controller qualification remain **BLOCKED**.

### Security checks

`scripts/m09_security_check.py` passed **7/7 checks**:

- 433 tracked production/source files scanned; no high-confidence private-key,
  GitHub-token or AWS-key finding;
- stable executable reports `PRODUCTION_HOLD` and `orders_authorized=false`;
- stable and shadow executables refuse `--live`;
- shadow executable reports `SHADOW_ONLY`, `orders_authorized=false` and
  `broker_access=false`;
- neither executable has undefined broker/order-submission symbols.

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
  adapter or order-submission symbol. Synthetic component self-test and CLI
  boundary tests pass 2/2.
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
  milliseconds. Focused shadow service/journal/CLI CTests pass 3/3 in Release
  and ASan/UBSan; synthetic component only, no authentic campaign or economic
  qualification is claimed.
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
  pass 6/6. No authentic campaign or model-bank qualification is claimed.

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
ctest --test-dir build -R '^(shadow_(service|journal)|m09_security|m11_mock|ctrader_demo_mock)' --output-on-failure
python3 scripts/m09_security_check.py --repo . \
  --stable build/trading_bot --shadow build/trading_bot_shadow
<venv-python> scripts/m09_fault_campaign.py --repo . \
  --python <venv-python> --output .agent-loop/m09-fault-campaign.json
./build/tb_m09_benchmark --journal-pairs 128
```
