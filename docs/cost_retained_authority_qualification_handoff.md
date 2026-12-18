# A4.13A.169A.12h.8e.7q.6u — cost attribution and retained artifact authority

Development only; architecture frozen. No market data acquisition, broker authentication, orders, NN training or production activation.

## Executed component qualification

Local command:

    cd training
    python3 -B -m unittest -v execution_retention_qualification_test

11/11 methods PASS (1.738 s final run). Four cost methods and seven retention/authority methods. Eight invalid cost roster cases exercised inside one method; six before-fsync EIO cases exercised inside one method. A separately launched process held the actual flock, was SIGKILLed, and a fresh process acquired the lock and advanced the persisted authority. This is not a full execution/protection stack restart or physical power-loss qualification.

Verified exact tested Git blobs:
- c200a3c23a7e9d3e6544a6395df95c1eb5c911e1 training/execution_cost_attribution.py
- 68ee33f8b16cfcd0ef25809e37ddf7be7bd37974 training/retained_artifact_roster.py
- a5e10d965dd62f9ee011211a00dd1f48777e2a5a training/execution_retention_qualification_test.py

## Cost attribution

Separate offline review adapter consumes TBMULTIFILLATTRIBUTION01 and independently pinned TBEXECUTIONCOSTREVIEW01. Exact Fraction arithmetic; linear quote-currency contracts only; constant positive contract multiplier; pro-rata signed commission or rebate using reviewed full fill quantity; position-specific signed funding through last fill; gross conservation; no completed net for open/partial positions. Inverse contracts, cross-currency conversion, costs after last fill and independently authenticated broker records not admitted. Spread/slippage already embedded in executed fill prices must not be charged again. The cost roster asserts coverage and full quantities; these are not independently recovered from broker/journal in this component. New tests use synthetic attribution objects, not a reopened actual journal. No economic/training/order/production qualification flag is enabled.

## Durable roster and generation authority

TBARTIFACTROSTER01 retains exact raw byte objects by SHA256 with independent roster pin, sizes, unique names, 4096 members and 64 MiB total budget. All objects validated before publication; no-clobber hard link after file fsync, directory fsync, roster last. Missing/corrupt members, symlink substitution and conflicting bytes refused. Orphan artifacts/temporaries can remain after interruption. Exact retry permitted.

TBGENERATIONPIN01 is a separate immutable generation chain with an exclusive process lock and compare-and-advance against the current head; stale writes, gaps, divergent trusted floor and rollback below that floor refused. Latest roster resolution fails closed if any member is missing; no fallback to older generations. Separate directory is enforced but independence of trust/storage domain is an operator requirement. Latest externally retained floor must itself be authenticated and protected from rollback; a local hash chain does not provide hardware monotonicity or source authentication. This generic authority is not yet wired to actual active protection generation or execution journal.

## Native and physical storage gate

Direct Git ls-remote again failed with Could not resolve host github.com. GitHub connector read/write worked, but the complete native dependency closure was not reconstructed in this container. Native V2 exporter not compiled/run; original eight-test optimized and ASan/UBSan gate not executed. No mock or prior PASS counted as new evidence. Physical preflight shows overlay filesystem; no physical SSD run or power-cut qualification. Existing native/SSD runners unchanged; new component test not yet in integrated SSD inventory.

On a clean, independently reviewed checkout, with a pinned full commit and two nonexistent out-of-tree directories:

    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-release-6u --expected-commit REVIEWED_FULL_SHA
    python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-sanitized-6u --expected-commit REVIEWED_FULL_SHA --sanitize
    (cd training && python3 -B -m unittest -v execution_retention_qualification_test)

For the existing local SSD suite, on a reviewed dedicated ext4/xfs test directory on an actual nonrotational device:

    python3 -B training/local_ssd_qualification.py --root REVIEWED_SSD_DIRECTORY --expected-device REVIEWED_MAJOR_MINOR --operator-reviewed-ssd --events 100000

That runner does not certify physical power-loss/controller behavior; new component test should also be run with TMPDIR on the reviewed SSD.

## Next 7q.6v

P0 recover exact native dependencies, compile and execute actual V2 receipt exporter and eight-test release/sanitized gate; bind full cost quantity/currency provenance to reopened execution and replay review. P1 wire roster and independent authority into actual active-generation recovery; full fresh-process restart and lock-release matrix including journal/migration/activation publication boundaries; extend SSD inventory and run physical filesystem benchmark. Independently trusted monotonic pin service and physical power-loss/controller qualification remain separate gates.

Checkpoint: COST_ATTRIBUTION_COMPONENT_PASS — BINARY_ROSTER_COMPONENT_PASS — TRUSTED_FLOOR_COMPONENT_PASS — INDEPENDENT_AUTHORITY_LOCK_RELEASE_PASS — REGRESSION_11_PASS — NATIVE_EXPORT_HOLD — FULL_CMAKE_HOLD — INTEGRATED_RESTART_HOLD — EXTERNAL_TRUST_AUTHORITY_HOLD — PHYSICAL_SSD_HOLD — DATA_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
