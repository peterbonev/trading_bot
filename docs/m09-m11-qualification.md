# M09 / M10 / M11 engineering, shadow and demo-mock qualification

Status:

- **M09:** `COMPONENT PASS / PHYSICAL STORAGE HOLD / PREREQUISITE HOLD`.
- **M10:** `READ-ONLY COMPONENT PASS / GENUINE OBSERVATION CAMPAIGN HOLD / PREREQUISITE HOLD`.
- **M11:** `AUTHORIZATION + MOCK LIFECYCLE COMPONENT PASS / ACTUAL DEMO EXECUTION — AUTHORIZATION REQUIRED`.
- **Overall:** `PRODUCTION_HOLD — EXTERNAL_DEPENDENCIES`.

## Baseline and source boundary

- Baseline `dev`: `e63c819a7ecf195954b65430937bdd9047ad7c0a`.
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
  correlation/cointegration, native observer snapshots, durable journal pairs
  and the read-only shadow pipeline.
- `scripts/m09_fault_campaign.py`: bounded runner over eleven independent
  storage, recovery, protection-generation, restart, reconciliation,
  multi-fill and mock-lifecycle fault modules with preserved logs.
- `scripts/m09_security_check.py`: release-oriented scan for high-confidence
  private keys/tokens in tracked production paths, live-mode refusal, shadow
  authority status and broker/order symbol absence in native binaries.
- New CTest registrations: `shadow_service_contracts`,
  `shadow_service_cli_contracts`, `m09_security_contracts` and
  `m11_mock_lifecycle_contracts`.

### Executed native builds and tests

All builds used `/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python`
because the configured system Python lacks `cryptography`. No package was
installed or changed.

- Release full CTest: 94/95 inside the sandbox; only
  `retention_authority_ipc_contracts` failed with sandbox `bind EPERM`.
  The exact isolated rerun outside the sandbox passed, giving **95/95 combined**.
- ASan/UBSan full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): same sandbox-only failure, **95/95
  combined** after the isolated rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 23/24 inside the sandbox plus the exact
  IPC rerun, **24/24 combined**. The stable executable remains
  `PRODUCTION_HOLD` with `orders_authorized=false`.
- M02 mathematical native/Python parity, scalar/SIMD, model gate/bank,
  registry shadow, observed shadow, risk/protection and durable execution
  regressions are included in the executed CTest roster.

### Fault-injection campaign

`scripts/m09_fault_campaign.py` completed **11/11 modules with exit 0**:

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
```

These cover storage write failures, corrupted/rolled-back journals, restart and
recovery, active protection generation, unavailable authority, unresolved
orders, reconciliation mismatch, duplicate/multiple fills, disconnect/unknown
acknowledgement and mandatory protection. They are software fault injection,
not physical power-loss qualification.

### Native benchmark evidence

Executed `./build/tb_m09_benchmark --journal-pairs 128` on the host reporting
`AMD Ryzen 7 5700U with Radeon Graphics`, max RSS **7,496 KiB**:

| Operation | Samples | p50 ms | p95 ms | p99 ms | Worst ms | Ops/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| harmonic_evaluate | 20,000 | 0.000040 | 0.000050 | 0.000050 | 0.012493 | 14,236,922 |
| elliott_evaluate | 20,000 | 0.000060 | 0.000080 | 0.000090 | 0.001733 | 10,645,671 |
| causal_pivot_push | 100,000 | 0.000040 | 0.000050 | 0.000060 | 0.002686 | 13,105,313 |
| strategy_ontology_dedup | 20,000 | 0.000190 | 0.000210 | 0.000261 | 0.001313 | 4,469,714 |
| correlation_evaluate | 10,000 | 0.001693 | 0.002434 | 0.002655 | 0.025238 | 505,372 |
| cointegration_evaluate | 2,000 | 0.008286 | 0.010269 | 0.010329 | 0.026801 | 116,844 |
| observer_snapshot | 20,000 | 0.000220 | 0.000341 | 0.000351 | 0.000862 | 3,822,618 |
| durable_journal_pair | 128 | 0.004880 | 0.006132 | 0.007354 | 0.021210 | 191,701 |
| shadow_service_pipeline | 20 | 9.739127 | 10.951629 | 10.951629 | 11.313177 | 101.5 |

All research component budgets passed. They are not operator-approved release
budgets; the benchmark reports `physical_hardware_qualified=false` and
`physical_storage_verified=false`. Physical SSD/filesystem power-loss and
storage-controller qualification remain **BLOCKED**.

### Security checks

`scripts/m09_security_check.py` passed **7/7 checks**:

- 393 tracked production/source files scanned; no high-confidence private-key,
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
ctest --test-dir build -R '^(shadow_service|m09_security|m11_mock)' --output-on-failure
python3 scripts/m09_security_check.py --repo . \
  --stable build/trading_bot --shadow build/trading_bot_shadow
<venv-python> scripts/m09_fault_campaign.py --repo . \
  --python <venv-python> --output .agent-loop/m09-fault-campaign.json
./build/tb_m09_benchmark --journal-pairs 128
```
