# A4.13A.169A.12h.8e.7q.7a — actual native lifecycle and V2 exporter qualification

Offline development only. Architecture frozen. Starting revision cfaec0543daf57d2d3895c38080266c41882c7c1. No real market data, NN fitting, broker authentication, orders or production activation.

## Source closure
Recovered all 55 native lifecycle subset files (28 headers, 24 C implementations, 3 test drivers) via GitHub connector in batches. Verified each local Git blob against the repository. One transcription mismatch in position_consultant.c was detected, corrected and recompiled before qualification. The new current-revision manifest is training/native_lifecycle_source_manifest_7a.json, exact Git blob 40621c733a4229073c1740303c074ffcb64d7030. It supersedes the earlier snapshot for this qualification without modifying that historical manifest. Updated exporter test driver blob 56c692ee6a8552a04afc38a1c75e2587b30a9a5c.

## Actual compilation and execution
GCC 14.2.0, strict C11. All 24 implementation units compiled in both modes. Actual repository test drivers linked directly against these objects and libm/libcrypto, no stubs. Optimized flags: -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off -UNDEBUG. Sanitized flags: -std=c11 -O1 -g -Wall -Wextra -Wpedantic -Werror -ffp-contract=off -UNDEBUG -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie; link with -no-pie and sanitizer flags. ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 and UBSAN_OPTIONS=halt_on_error=1.

| Driver | Optimized | Sanitized |
|---|---|---|
| behavior_lifecycle_test | PASS | PASS |
| behavior_paired_replay_test | PASS | PASS |
| behavior_stream_replay_test | PASS | PASS |

All six executions returned zero; no sanitizer errors. Sanitized exporter ELF has libasan.so.8, libubsan.so.1 and actual ASan report/UBSan handler imports. This is observed instrumentation, not proof of complete coverage across external libraries.

Executable SHA256:
- exporter: 6e6792c48fd7232af3ced7d86513758af946ce180398c19b067c6fce8505650d
- exporter-san: 5b50a5068e866006b1c5b060f1dad30e11ba46bbd9a49253a27d81da00b91cea
- behavior_lifecycle_test: 6a479360eb38685af0e0dfa88c7ee2b738e16f7bb6fb9bf806128d93f70c8909
- behavior_lifecycle_test-san: eef98d1117dee8eee28c44b880bd67af833ef797108780699185dcff1f3e7471
- behavior_paired_replay_test: 7f053ae1e4fe2f3fa62c513dce6baa1e1459822705b757c0e901a785c9af5dc8
- behavior_paired_replay_test-san: 00e601f6d4230f1679aae30baf5232137f33365681d58bdbdd61612f27c05186

## Actual V2 export and independent decoding
Executed the updated native --export-v2 interface in both build modes with fixed synthetic candidate/manifest/config pins (32 bytes each of 0x11/0x22/0x33). Both output pairs byte-identical:
- TBQSEQ01 segment, 584 bytes, SHA256 ba7ce6112c07d16dce9fd8bb7b99c4267aa7310a1f35a6c9a9a8f7c4b5fa0263
- TBMBREC2 receipt, 472 bytes, SHA256 8a7e986c9f72dbbd37eb79e8f61d9e42db6baddf136cec6051348756341b5728

Actual repository decoder training/native_receipt_v2.py (blob 3c9a3afb39e1bf52dde964f78920b345ca2a3ce7) accepted both outputs and rejected six negative variants per build: candidate pin mismatch, modified segment, altered parent ordinal, modified net return, wrong direction and truncation. 2/2 positive and 12/12 adverse checks. Decoder JSON SHA256 1276b2adc7f3e40b86a8b641e2f3f5a8b0d927ba0d8a3939839f949e275a32b5, identical across builds. 18 quote records, local/parent entry 2/1002, exit 4/1004, simulated exit fill 100.9697, cost per unit 0.02, simulated net return 94.97 bps, zero accepted amendments. All four arms identical for this fixture; no profitability conclusion.

The local qualification archive retains the exact 55 source files, decoder, six executables, both segment/receipt/decoder output sets and artifact hash manifest. Archive is delivered separately, not committed as production binaries.

## Remaining gates
Direct Git checkout still fails DNS and ProductOS remote execution has exhausted credits. The complete native lifecycle subset is now recovered, not the complete repository. Direct GCC linkage is not full CMake/CTest qualification. Actual V2-to-multifill journal review, all eight required project tests in both configurations, full toolchain and linked dependency retention, actual protection owner restart and physical SSD qualification remain HOLD. Prior synthetic cTrader and 100K results are historical, not rerun here. No actual market data.

Next 7q.7b: recover CMake and actual multifill review dependencies; execute the native V2 receipt-to-review path, then full project release/sanitized gates; bind retained executable evidence to actual journal reconciliation; keep physical SSD and production HOLD.

Checkpoint: NATIVE_LIFECYCLE_SOURCE_55_PASS — NATIVE_LIFECYCLE_EXECUTION_6_PASS — ACTUAL_V2_EXPORT_2_PASS — V2_DECODER_2_POSITIVE_12_NEGATIVE_PASS — FULL_PROJECT_CMAKE_HOLD — MULTIFILL_V2_REVIEW_HOLD — PHYSICAL_SSD_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
