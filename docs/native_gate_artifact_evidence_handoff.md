# A4.13A.169A.12h.8e.7q.6x — native gate command and artifact evidence

Development only, architecture frozen. Baseline bcec109ad7fdfa2eb680303c7647aabd579c93cd (6w). No data acquisition, broker authentication, NN fitting or orders.

## New implementation

The existing eight-test native gate now validates exact CTest commands and arguments, including the native V2 exporter argument, using native_gate_artifacts.py. It refuses missing or duplicate commands, unsafe CTest bypass properties, wrong test scripts or substituted executables. The gate explicitly selects its Python interpreter, captures SHA256 and byte lengths of six executable targets and five direct Python scripts before and after CTest, saves raw CTest metadata, pins JUnit and CMakeCache bytes, and requires finite nonnegative test durations and no failure/error/skip. Subprocess build/test logs go to stderr so stdout is a JSON report. Sanitized runs set ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 and UBSAN_OPTIONS=halt_on_error=1. Existing schema retained with additive fields.

## Executed locally

- native_gate_artifacts_test: 6/6 PASS, 10.229 s; includes real CMake 3.31.6, GCC 14.2.0 and CTest command metadata/JUnit round trip on a dummy project, plus command substitution, bypass, missing/duplicate test, non-executable/symlink, changed artifact and malformed report refusals.
- native_execution_gate_test: 2/2 PASS, 0.012 s (existing inventory/report regression).
- Separately executed the full updated run() method against a clean temporary Git fixture with six trivial C executables and five trivial Python scripts. CTest executed 8 fixture commands, raw report and 11 direct artifacts pinned. CTest elapsed 8.57 s. This is a gate-tool smoke test, NOT actual trading native qualification.

Verified exact tested Git blob identities:
- feccb6408f6d86e03a714eeb726fb033189e11cf training/native_gate_artifacts.py
- bb59f06e396341d6d7ea564b265f44211064e269 training/native_gate_artifacts_test.py
- 8368bcc412e2877eb9d3fdbbfbe8b5abb3de6e1f training/native_execution_gate.py
- 30dca9b679cb21088e299263ad5ae9c3257ce03a training/native_execution_gate_test.py (existing local regression)

The artifact records bind direct command inputs, not the complete transitive Python imports, linked runtime libraries, compiler or source closure. Pre/post byte checks assume trusted exclusive checkout/build directories and do not detect transient malicious substitution. The sanitizer flag is a requested build mode, not independent proof of compiler instrumentation. The generated JSON report and referenced bytes still need retention in an independently pinned evidence roster. No automatic production authorization or admission. Command inventory currently assumes the existing single-config Linux CMake layout.

## Pending actual project qualification

Direct git ls-remote still failed DNS resolution in this container. No full checkout, no changed native V2 exporter execution, no full eight-test optimized or sanitized project CMake run. Previous 6q/6r native synthetic results and 100K container benchmark are historical evidence, not rerun. No physical SSD qualification or full-stack restart rerun this stage.

On an independently reviewed clean local revision, use fresh out-of-tree directories and retain stdout JSON and raw build evidence:

    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-release-6x --expected-commit REVIEWED_FULL_SHA > /tmp/tb-release-6x.json
    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-sanitized-6x --expected-commit REVIEWED_FULL_SHA --sanitize > /tmp/tb-sanitized-6x.json

Next 6y: recover native source closure and execute actual V2 exporter, both eight-test gates, full source/toolchain and sanitizer-instrumentation evidence, durable retention of actual gate artifacts; exercise actual reopened journal cost adapter and full-stack authority restart; local physical SSD qualification.

Checkpoint: NATIVE_GATE_EVIDENCE_COMPONENT_PASS — REGRESSION_8_PASS — DUMMY_CMAKE_RUNNER_PASS — ACTUAL_NATIVE_EXPORT_HOLD — FULL_PROJECT_CMAKE_HOLD — ARTIFACT_RETENTION_HOLD — PHYSICAL_SSD_HOLD — AUTHENTICATED_BROKER_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
