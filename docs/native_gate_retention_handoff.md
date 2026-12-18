# A4.13A.169A.12h.8e.7q.6y — paired native gate direct evidence retention

Offline development only. Architecture frozen. Baseline 8cf1b91b0169fdbb221cf3933a382b31284c9968. No market data acquisition, broker authentication, orders, NN fitting or production activation.

## Implementation

native_gate_retention.py connects the existing native gate reports to the retained_artifact_roster.Store. Both optimized release and sanitized reports must have externally reviewed SHA256 pins, the same reviewed full revision, the exact eight-test and direct-artifact inventories, explicit diagnostic-only flags, and distinct out-of-tree builds. Collection rechecks exact CTest commands against the retained command metadata, cross-checks both JUnit reports and direct source consistency, and verifies all byte lengths and SHA256 hashes. Fifteen named members per mode: six binaries, five direct test scripts, raw command metadata, JUnit, CMakeCache and gate JSON report. Both modes together fit the existing 64 MiB total roster budget; no partial retention on budget failure. Store publication is immutable and content-addressed. The caller must independently retain the reviewed roster pin; preparation merely proposes it. Fresh-process verification needs only the evidence directory and externally trusted revision, report and roster pins, not the original builds or checkout.

This retains direct evidence only, not the entire native source closure, transitive Python imports, compiler/toolchain or loaded libraries, CTest logs, or proof of sanitizer instrumentation. Command path validation is performed during collection; offline verification checks pinned bytes and JUnit semantics without requiring those original paths. A valid retained report is not proof of actual execution or source authenticity. Separate protected pins and trusted local directories remain necessary. No new generation authority or production permission is created.

## Executed tests

Local exact predecessor blobs:
- 8368bcc412e2877eb9d3fdbbfbe8b5abb3de6e1f native_execution_gate.py
- 30dca9b679cb21088e299263ad5ae9c3257ce03a native_execution_gate_test.py
- feccb6408f6d86e03a714eeb726fb033189e11cf native_gate_artifacts.py
- bb59f06e396341d6d7ea564b265f44211064e269 native_gate_artifacts_test.py
- 68ee33f8b16cfcd0ef25809e37ddf7be7bd37974 retained_artifact_roster.py

    cd training
    python3 -B -m unittest -v native_gate_retention_test native_gate_artifacts_test native_execution_gate_test

15/15 PASS, 14.075 s. Seven retention methods and eight prior gate regressions. Real immutable store used; retained 30 named fixture members, retried exact retention and verified them in an independently launched process after deleting both source/build trees and report files. Refused wrong report pin/revision, wrong build mode, authorization flag, altered binary, JUnit disagreement, command substitution, wrong roster pin and missing/corrupt retained bytes. The existing real CMake metadata test also ran with a dummy project. The new retention tests use synthetic report and binary fixtures, not actual trading native executables. No actual native gate result is claimed.

New exact tested and remote-verified Git blobs:
- 205080ded1bf8ae3fe5a7e873b1ec53f6266fb8d native_gate_retention.py
- da238de8d30fb855b97ad0a447551c1d4af34e7d native_gate_retention_test.py

## Local use

After both actual reviewed gate runs have completed on an approved checkout, retain the two stdout JSON files and build directories. Supply the actual separately reviewed SHA256 report pins, not newly computed unreviewed values:

    python3 -B training/native_gate_retention.py prepare --revision REVIEWED_COMMIT --repo . --release-build RELEASE_DIR --sanitized-build SANITIZED_DIR --release-report RELEASE_JSON --sanitized-report SANITIZED_JSON --release-pin REVIEWED_RELEASE_SHA256 --sanitized-pin REVIEWED_SANITIZED_SHA256

Inspect and independently approve the roster before rerunning with retain instead of prepare and adding --store EXISTING_EVIDENCE_DIRECTORY --roster-pin REVIEWED_ROSTER_SHA256. Verification afterward uses verify, --revision, both report pins, --store and --roster-pin; original source/build paths are not required. Run collection using the same Python interpreter as the native gate.

## Blockers and next stage

Retested direct git ls-remote: DNS failure. ProductOS remote execution: credits exhausted. The full native source closure was not reconstructed or compiled here. Actual changed V2 exporter and eight-test release/sanitized project gates remain HOLD; no physical SSD qualification or full-stack actual protection owner restart performed. Prior synthetic cost integration, activation interruption and 100K container benchmark are historical evidence, not rerun here.

Next 6z: actual native dependency recovery/export, both eight-test project runs, compiler/instrumentation and transitive artifact evidence, retention of actual paired reports, actual protection journal authority full-stack process-death integration and approved physical SSD qualification.

Checkpoint: PAIRED_GATE_RETENTION_COMPONENT_PASS — FRESH_PROCESS_FIXTURE_REOPEN_PASS — REGRESSION_15_PASS — ACTUAL_NATIVE_EXPORT_HOLD — FULL_PROJECT_CMAKE_HOLD — ACTUAL_GATE_RETENTION_HOLD — SANITIZER_PROOF_HOLD — ACTUAL_PROTECTION_OWNER_HOLD — PHYSICAL_SSD_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
