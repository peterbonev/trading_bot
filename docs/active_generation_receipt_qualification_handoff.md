# A4.13A.169A.12h.8e.7q.6s — active generation, combined recovery and V2 evidence review

Dev only; architecture frozen. No market data acquisition, broker authentication, order submission, training or production activation.

## Executed tests

Reconstructed exact repository dependencies from the GitHub connector, checked Git blob hashes. Recovered external_execution_head.py (8fe50ba58f9e2c9864e05fac5a9c4f4944ed732b), demo_position_reconciliation.py (5d782246aeabde1be42ef063a81877cc14ababb8), demo_execution_journal.py (5cfca79f915aec8b822665cbdb1a1e6d6caa80fd), scoped_execution_journal.py (7e22fe14324a7bf731857db6f3d7685190677a4e), incremental_position_allocation.py (bb0fe6946e824231f9c4db0e695e257d248e57d4), combined_execution_journal.py (f28b5e5881f4f1876dd7ca08586a44e3c8f3eb57), broker_execution_watermark.py (90da4c78e3e8559ef6c2735a7273bc33a15337dc), native_receipt_v2.py (3c9a3afb39e1bf52dde964f78920b345ca2a3ce7), durable_protection_journal.py (91b2d080c3fd81ea3cae728ebd50936dc1be891b), protection_checkpoint_migration.py (9edcdb7abd63ed565b8a8fffe27be5a9cedd732f).

Run in training/:
    python3 -m unittest -v active_protection_generation_test native_receipt_execution_review_test protection_generation_integration_test
22/22 methods PASS (10.214 s). Pointer component: 8 methods, 16 software error injections and 8 actual child process exits, real HeadStore and synthetic checkpoint owner doubles. Receipt review: 10 methods against a reopened actual synthetic execution journal, exact mapping and decoder. Combined generation integration: 4 methods, 84 injected EIO/ENOSPC cases, before/after each of 21 sync calls across five phases (execution 5, protection 5, migration artifact 2, bootstrap 5 including pointer-open directory sync, activation 4). Actual journals and migration artifacts, not owner doubles. Each case reopens and checks final exact generation, positions, amendment revision and used IDs. Additional tests refuse torn transition/baseline and missing active head. The combined matrix uses software errors and reopen, not process exits across the entire integrated sequence; process exits were tested at the pointer component only. These are not physical power-loss/controller tests.

Updated local SSD runner; exact prior three preflight tests passed in 0.004 s. Current /tmp physical SSD preflight correctly refused overlay. Total methods executed this stage: 25. Eight test modules are now required by the local SSD runner. The full SSD suite and 100K hardware benchmark were not executed here. Prior optimized 100K component results remain evidence.

## New components and exact tested blob hashes

- 1123607fff540142627a0418ae3d37e88b8a336a active_protection_generation.py
- ac8695bef1260c27bb3828695128579e453d0d9d active_protection_generation_test.py
- 1f71d9e231170156912532df0e978791141838c7 native_receipt_execution_review.py
- ad47a8567f773078f2827734dee52904496db5e2 native_receipt_execution_review_test.py
- 86029aceda783694c150defbf5fb4dbbfaa42633 protection_generation_bootstrap.py
- 66d4156aebc2d3063ccdb316066a794de24f6e32 protection_generation_integration_test.py
- 0eaab45f73656657ad96b10c52572d9ff5152979 local_ssd_qualification.py

Active generation uses existing HeadStore with immutable reviewed descriptors and exact predecessor/next binding; four sync barriers, no automatic rollback or abort. Pending generation means HOLD. The pointer identifies a fixed generation, not every amendment head; current amendment heads independently pinned. Caller owns actual current execution and protection locks, trusted directories, serialized maintenance and independently retained pins. It is not a security boundary against malicious in-process caller/status doubles. Bootstrap requires actual Session, checked inactive successor descriptor, exact pristine baseline and migration artifact. Complete interrupted files can be re-synced; torn/missing committed artifacts are never guessed or truncated. No automatic creation of an active head. The pointer and journal maintain their separate publication boundaries; no claim of a single cross-file atomic write. Offline fixed-checkpoint workflow only.

V2 execution review binds exact mapping heads, native account and capture identity, independently pinned normalized opening/closing fill evidence, candidate, corpus, config bytes, executable bytes, segment and receipt. It verifies source order/fill identity, separate broker capture ordinals and replay quote ordinals, entry time, parent stream metadata, quote coverage and decoder economics. Actual gross per unit exact rational; simulated arm net bps stays separate. Only a single full open and close for one position supported. Multi-fill attribution, funding/actual net, raw broker evidence authentication, full parent stream proof and proof of actual native execution remain HOLD. Executable and receipt bytes in this new suite are synthetic fixtures; pinning an executable is not proof it generated a receipt. Prior native V2 generation pass from 6r not rerun. No receipt is used as actual fill, settlement label, training admission or order authority.

## Pending native and physical gates

Direct Git checkout still fails DNS; no full repository CMake build this stage. Existing 6r native lifecycle/V2 GCC and sanitizer evidence unchanged, seven-test CMake gate HOLD. Run on a reviewed clean local checkout:
    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-release --expected-commit REVIEWED_40_HEX_SHA
    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-sanitized --expected-commit REVIEWED_40_HEX_SHA --sanitize
    python3 -B training/local_ssd_qualification.py --root /path/to/reviewed/test-directory --expected-device MAJ:MIN --operator-reviewed-ssd
Replace placeholders with independently reviewed revision and physical device. No destructive fault injection by this runner.

Checkpoint: ACTIVE_POINTER_COMPONENT_PASS — V2_EXECUTION_REVIEW_COMPONENT_PASS — COMBINED_MIGRATION_SYNC_84_PASS — REGRESSION_25_PASS — FULL_CMAKE_HOLD — COMBINED_PROCESS_DEATH_HOLD — PHYSICAL_SSD_HOLD — AUTHENTICATED_BROKER_HOLD — MULTIFILL_ATTRIBUTION_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.

Next 7q.6t: complete seven-test CMake gate; actual native V2 receipt-to-review byte path; multi-fill and partial-close attribution; full integrated process-death matrix across migration publication phases; independently durable review-pin and generation descriptor retention; physical SSD software and hardware qualification on approved local machine.
