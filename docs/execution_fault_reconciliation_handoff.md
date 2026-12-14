# A4.13A.169A.12h.8e.7q.6p — recovery fault matrix and execution reconciliation

Dev only; architecture frozen. No market data acquisition, broker authentication,
orders, NN training, or production activation.

## Executed qualifications

Recovered predecessor files from 6o's local directory; Git blob hashes checked.
The complete checkout still fails GitHub DNS. Bulk native source retrieval
through the connector hit the call limit. No real native build or V2 receipt
test executed. Native ratio/lifecycle HOLD remains.

Run from training/:
    python3 -m unittest -v external_execution_head_test recovery_scale_test execution_storage_fault_test execution_reconciliation_test native_execution_gate_test

32 journal/reconciliation test methods passed in 10.933 s, plus two native
runner report-validation methods passed (34 total). No native C11 test pass
claimed for the runner's synthetic stub project.

New fault matrix:
- 5 real fsync positions x before/after x EIO/ENOSPC = 20 injected errors.
- 5 fsync positions x before/after = 10 child os._exit(23) cases.
- Actual partial journal write, followed by fail-closed reopening; no truncation
  or guessed repair. Successful path checks exactly five real sync calls.
- All successful recovery cases verified over two consecutive reopenings.
  Dirty cache pages remain visible after process death or software-injected
  errors; this does not establish physical power-loss durability.

New execution_reconciliation.py uses a locked Session, exact local quantity
and rational weighted basis, two independently reviewed snapshot pins,
journal/account scope, both heads, sequence, broker watermark and freshness.
It checks missing/unexpected positions, quantity/entry/side/symbol mismatch,
SL/TP value mismatch, missing protection and unresolved orders. Nine synthetic
test methods pass against actual journal replay, including partial fills
and partial close. Exact decimal equality is conservative: rounded or
nonterminating broker entry values are HOLD, not guessed tolerances.
Expected protection roster is supplied by independently reviewed caller,
not generated from an authenticated amendment journal. Broker-native event
mapping, snapshot provenance, watermark correspondence and trusted clock
remain caller obligations. No real broker reconciliation or trading authority.

## Publication latency attribution

Run:
    python3 publication_sync_profile.py --events 1000 --root /tmp

1,000 synthetic events per run, actual fsync calls; each phase includes
one real sync and timing instrumentation. Reopen verified. Container overlay
and tmpfs single runs (not a physical SSD benchmark).
Mean latency ms:
| Phase | overlay | tmpfs |
|---|---:|---:|
| prepare file |0.448885|0.000365|
| prepare directory |0.290332|0.000270|
| journal |0.335388|0.000315|
| commit file |0.430009|0.000247|
| commit directory |0.288586|0.000190|
| other |0.456602|0.207553|
| total |2.249801|0.208941|

Overlay p50 2.154615 ms, p95 2.929030 ms, p99 4.074725 ms. Sync share
79.7048%; tmpfs sync share 0.6643%. CPU-only optimization cannot remove the
dominant observed overlay latency. No change to publication protocol, no
barrier removed or grouped. Durable append acceleration remains HOLD.
The predecessor 100k overlay and tmpfs results remain component-level
evidence; no repeat on local physical SSD.

## Local native execution runner

New native_execution_gate.py requires the exact reviewed clean checkout,
fresh out-of-tree build directory, CMake/CTest 3.21+ for JUnit output,
compiler, OpenSSL and project Python dependencies. Builds six selected
executables and their CMake transitive targets; verifies all six expected
CTest entries and JUnit results, rejects missing, duplicate, skipped or
failed tests. Run release and sanitizer independently:

    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-release --expected-commit REVIEWED_40_HEX_SHA
    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-asan --expected-commit REVIEWED_40_HEX_SHA --sanitize

The runner was exercised on a disposable CMake project with six stub
executables and six dummy tests to verify orchestration; this is NOT
trading_bot native compilation. The two report unit tests reject missing,
duplicate, skipped and failed tests. Runner assumes trusted reviewed source
and local build tools/environment; it is not source authentication. Optional
HyperROOT native memory tests are outside this selected target gate and
require a separately reviewed dependency revision and full build. Actual
cTrader capture diagnostic, native V2 receipt execution and economic replay
are still separate gates. No GitHub Actions added.

## Exact local/remote new blob hashes

- 711880745a4e3ce124a61dcf1fc234e664faaa1f execution_reconciliation.py
- 74a92be7296c6f470941abad82b6415029742dec execution_reconciliation_test.py
- 3ed2e890bb707bf0f42a9622139a3edf8bc75c65 execution_storage_fault_test.py
- 8da48e235bf75564bbad523269a24afc2431ee59 publication_sync_profile.py
- e157e337db27c6b32f587df11b13ae93af0c3c8b native_execution_gate.py
- 30dca9b679cb21088e299263ad5ae9c3257ce03a native_execution_gate_test.py

Checkpoint: SOFTWARE_SYNC_FAULT_MATRIX_PASS — PROCESS_DEATH_10_BOUNDARIES_PASS —
SYNTHETIC_PROTECTION_RECONCILIATION_PASS — REGRESSION_34_PASS —
PUBLICATION_PROFILE_PASS — OVERLAY_100K_PREDECESSOR_PASS —
NATIVE_GATE_RUNNER_COMPONENT_PASS — NATIVE_DEPENDENCY_HOLD —
CTRADER_RATIO_HOLD — NATIVE_V2_LIFECYCLE_HOLD —
DURABLE_APPEND_OPTIMIZATION_HOLD — PHYSICAL_STORAGE_FAILURE_HOLD —
AUTHENTICATED_BROKER_RECONCILIATION_HOLD — ADMISSION_HOLD — DATA_HOLD —
NN_TRAINING_HOLD — ECONOMIC_HOLD — DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.

Next 7q.6q: native checkout and actual selected dependency build, ratio and
receipt qualification, physical SSD fault/replay testing, broker-specific
watermark/protection provenance review and reconciliation. Retain all
publication barriers until an independently qualified alternative exists.
