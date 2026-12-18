# A4.13A.169A.12h.8e.7q.6z — independent native toolchain evidence

Offline development only; architecture frozen. Baseline 3ab8667391f1206b50801d96a1991061c801a7bc. No acquisition, broker authentication, orders, NN fitting or production activation.

## Implementation and qualification

native_toolchain_evidence.py reads a reviewed gate JSON report, binds its pinned CMakeCache and six executables, inspects compile_commands.json and actual dynamic ELF imports/dependencies using readelf, records compiler and readelf byte identities/version strings and configured C-source file identities. For the currently supported Linux GCC dynamic sanitizer ABI it requires both libasan/libubsan dependencies plus ASan initialization and access-check hooks and UBSan handler imports on each sanitized executable. Release rejects those imports and dependencies. Configured compile commands must contain exactly address/undefined sanitizer flags in sanitized mode and neither in release. Explicit sanitizer disabling, opaque response files and selected compiler plugin/ignorelist flags are refused. native_execution_gate.py now requests compilation database export; its report schema is unchanged.

Local commands:

    cd /tmp/tb6z
    python -B -m unittest -v native_toolchain_evidence_test native_execution_gate_test native_gate_artifacts_test

12/12 passed, 12.692 s. Four new test methods built six release and six sanitized fixture executables using GCC 14.2.0, GNU Binutils 2.44 and CMake 3.31.6. Wrong-mode binaries, runtime-linkage-only executable, removed flags, explicit disable, opaque response, wrong gate pin and changed binary refused. Eight predecessor regression methods passed including actual CTest metadata fixture. The new fixture binaries were compiled and inspected, not the trading-engine executables; the accompanying reports are synthetic, not actual gate results. No intentionally faulty execution was used to verify runtime sanitizer detection. The updated production gate run() was not exercised end-to-end in this stage; the export option was exercised in the fixture.

Exact tested local and published blob identities:
- 29c2addb448b20314b4756d7d9fa9e4aaa7c532e training/native_toolchain_evidence.py
- 46c13120897ac2875b3928ac20e7ce0e4236da83 training/native_toolchain_evidence_test.py
- fb26cd9184c167c58a3e586c493c746de00d55e3 training/native_execution_gate.py

## Scope and limitations

Configured compile entries are not proof that every configured translation unit was compiled, linked or instrumented. ELF imports prove presence of hooks, not complete coverage or their execution. External library code, headers, compiler subprocesses, loaded runtime library bytes, actual linker commands and toolchain integrity/authenticity are not fully bound. GCC-style dynamic sanitizer ABI only; static runtimes or different compiler layouts may refuse. Exclusive reviewed source/build directories and independently retained report and toolchain pins remain required. This is separate companion evidence; it does not yet enter the paired gate artifact roster or authorize any qualification flag. It assumes repo-contained C sources; external source trees/optional dependencies need separate evidence policy.

On reviewed completed builds, run separately for each mode:

    python3 -B training/native_toolchain_evidence.py --repo . --build BUILD_DIR --report GATE_JSON --report-pin REVIEWED_GATE_SHA256 --readelf /usr/bin/readelf > TOOLCHAIN_JSON

Retain the compilation database, output and independently reviewed hashes with the original build evidence. Do not equate this output to a native gate pass.

## Remaining native and physical gates

Direct Git ls-remote again failed DNS. Historical native dependency manifest has 55 files. Current V2 exporter driver blob 56c692ee6a8552a04afc38a1c75e2587b30a9a5c differs from historical qualified driver f027055a37df9b10af03e2b44f85a2f60e27814b. Bulk connector recovery exceeded tool call limits; full closure not materialized. Actual exporter and eight-test release/sanitized project gates not compiled or run. No physical SSD access, actual protection owner restart or real data. Prior native synthetic and 100K results unchanged.

Next 7q.7a: recover exact current source closure in manageable batches or clean reviewed checkout; compile actual V2 exporter and execute receipt-to-review path; run both project gates; bind compiler/linker/transitive dependency evidence and actual sanitizer output; retain actual paired evidence; qualify actual protection authority and physical SSD locally.

Checkpoint: DYNAMIC_SANITIZER_EVIDENCE_COMPONENT_PASS — FIXTURE_ELF_12_PASS — REGRESSION_12_PASS — ACTUAL_EXPORT_HOLD — FULL_PROJECT_CMAKE_HOLD — FULL_INSTRUMENTATION_PROOF_HOLD — ACTUAL_RETENTION_HOLD — PHYSICAL_SSD_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
