# A4.13A.169A.12h.8e.7q.6t — retained review evidence, multifill attribution and integrated restart

Development only, architecture frozen. No market data acquisition, broker authentication, order submission, NN fitting, or production activation.

## Executed qualification

Exact predecessor modules were recovered through the repository connector and verified with git hash-object. All eleven changed Python source/test modules below match the tested local source blobs.

| Test module | Methods | Result |
|---|---:|---|
| review_evidence_store_test | 7 | PASS |
| multifill_execution_attribution_test | 9 | PASS |
| multifill_execution_integration_test | 4 | PASS |
| protection_generation_integration_test | 6 | PASS |
| multifill_replay_review_test | 8 | PASS |
| native_execution_gate_test | 2 | PASS |
| local_ssd_qualification_test | 3 | PASS |

First five modules: 34/34 PASS, 13.007 seconds in the final combined run. Gate report/inventory: 2/2 PASS, 0.004 seconds. SSD preflight: 3/3 PASS, 0.004 seconds. Total 39 passing methods, not a full repository regression.

Local commands:
    cd training
    python3 -B -m unittest -q review_evidence_store_test multifill_execution_attribution_test multifill_execution_integration_test protection_generation_integration_test multifill_replay_review_test
    python3 -B -m unittest -v native_execution_gate_test local_ssd_qualification_test

## Durable evidence and generation retention

review_evidence_store.py publishes canonical independently pinned JSON dictionaries under content-addressed SHA256 names. Directory-relative exclusive temporary creation, file fsync, atomic no-clobber hard link, directory fsync. Exact duplicate retry allowed, damaged existing file and symlink refused. Eight before/after EIO/ENOSPC cases and four subprocess-death cases passed. Interrupted temp files may remain orphaned; not automatically cleaned. Requires trusted local directory, externally retained pins and schema-aware consumers. It does not confer source authentication, completeness of all referenced artifacts, protection against rollback to an older valid pin, or automatic latest-generation discovery. Arbitrary raw artifacts and list rosters are not retained by this dictionary-only store.

retained_protection_generation.py loads independently pinned descriptors, migration and migration review; verifies binding identity and lineage; opens Active with those exact pins. Missing retained migration review prevents activation/reopen. The user must independently retain the expected active pin; the store cannot be treated as an independent authority.

Combined migration integration extends 6s: all 84 EIO/ENOSPC cases rerun; 42 before/after forked-writer deaths across 21 fsync calls (execution 5, protection 5, migration 2, bootstrap 5, activation 4). Six test methods pass, using real local journal and pointer implementations with synthetic events. Supervisor forks writer with inherited locks, checks exit 23, discards affected mutable handles, then reopens actual files. Python emitted a multithreaded-fork deprecation warning in this environment. This is not a full independent supervisor/host death, physical power loss or controller test. Fresh-process full restart and lock release qualification remains a follow-up.

## Multifill execution and V2 review

multifill_execution_attribution.py uses Fraction arithmetic and verified allocation mapping to attribute openings, partial closes, later additions, mirrored shorts and shared fill allocation to an exact position. Weighted-average cost basis agrees with the existing allocation cursor. Every selected fill requires independently pinned identity and allocations, chronological timestamps and exact reconstructed journal heads. Nine arithmetic/evidence cases and four actual reopened journal tests passed. Realized gross is quantity times price difference in instrument price units, not broker net currency profit. Fees, funding, contract multiplier and conversion are not admitted.

multifill_replay_review.py validates the attribution request plus independently pinned corpus, candidate, executable, config, segment metadata and V2 receipt bytes, quote coverage, entry timestamp and exit ordinals. Eight tests passed with actual reopened synthetic execution journals and Python-constructed receipt bytes. Actual multi-fill gross and four single-entry simulated net-bps outcomes remain separate. Partial positions cannot be reported as completed. No direct economic equivalence or net profit delta is asserted. This is a separate V2 review adapter; prior single-fill adapter remains unchanged. Source lineage, parent stream completeness and executable provenance still need independent authentication.

## Native export and remaining native gate

Added --export-v2 SEGMENT RECEIPT CANDIDATE_PIN MANIFEST_PIN CONFIG_PIN to the existing native behavior_stream_replay_test.c fixture. It invokes the original native V2 receipt generation with independently supplied pins, validates outputs, then exclusively writes the actual segment and receipt. multifill_replay_review_test.py --native-exe EXE invokes this export and compares segment to independent fixture before reviewing C-produced receipt against a synthetic multifill execution journal. CMake registers native_v2_multifill_review_contracts; native_execution_gate.py now requires all original seven plus this eighth test. Two report/inventory unit methods passed; the changed C exporter was NOT compiled or run in this stage. Prior 6r native PASS is historical evidence for the original test source, not evidence for the changed exporter. 55-file manifest from 6r pins that historical revision and is unchanged.

Direct Git access was retested: Could not resolve host github.com. No full repository CMake run. Full eight-test gate and actual native receipt-to-multifill byte path remain HOLD. No native stub or simulated executable was counted as a pass.

## SSD gate

local_ssd_qualification.py now requires 12 modules, including retained evidence, combined restart, attribution and V2 review. Three admission tests passed. Current /tmp physical preflight refused overlay/tmpfs. Full suite on physical SSD and physical power-loss/controller qualification remain HOLD. Prior 100K filesystem result unchanged; not rerun here.

## Tested Git blob identities

- 4aa725be03a6f890bb1f11de2e452324b4c73eae review_evidence_store.py
- 4ad88ff7cda03eca0b799d568f0a0b9985e6f5eb review_evidence_store_test.py
- 40adea29391a00b151f82a03480ce4460cf6ec9b multifill_execution_attribution.py
- 59513b29f4bf11fbe16da9638c877afd6d29722e multifill_execution_attribution_test.py
- 3d32671519310cbf7b1d1608c395babd26b43bfa multifill_execution_integration_test.py
- 186bf54c1138eca0840c7ed06647910fbb0979c0 retained_protection_generation.py
- e00b3f0d7fdc0ee4e0e61b96ab5fbb2aaeb3aa03 protection_generation_integration_test.py
- 4279010087abcf2091fd5f013c0f9c445c13bd05 multifill_replay_review.py
- 97744412256f38f76d66ed4a3f686c87b1c31a83 multifill_replay_review_test.py
- 24eae96886c3c8079d3b047f930c400af65ebbfe native_execution_gate.py (inventory/report tests only)
- 1193974bab59646acc49d224aa71bfb164de12ff local_ssd_qualification.py (preflight tests only)

Unexecuted native changes: C test 56c692ee6a8552a04afc38a1c75e2587b30a9a5c; CMake fcfa74888ade8f9acda8f3671f653d4e735cb115.

## Next 7q.6u

P0 complete native export compilation and actual C receipt byte path; full eight-test CMake release/sanitized gate; independently authenticated actual execution and cost/quantity provenance; P1 independent full-process restart and lock-release matrix, durable complete evidence roster/artifact retention and external monotonic pin policy; physical SSD software/hardware qualification locally.

Checkpoint: MULTIFILL_ATTRIBUTION_PASS — MULTIFILL_V2_SYNTHETIC_REVIEW_PASS — RETAINED_GENERATION_PASS — COMBINED_SYNC_84_PASS — FORKED_WRITER_DEATH_42_PASS — REGRESSION_39_PASS — NATIVE_EXPORT_EXECUTION_HOLD — FULL_CMAKE_HOLD — PHYSICAL_SSD_HOLD — AUTHENTICATED_BROKER_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
