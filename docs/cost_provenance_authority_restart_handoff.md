# A4.13A.169A.12h.8e.7q.6v — cost provenance and independent authority restart

Development only; architecture frozen. No market data, broker authentication, orders, NN training or production activation.

## Executed locally
From training, python3 -B -m unittest -v execution_retention_qualification_test execution_authority_restart_test: 14/14 methods PASS in 16.595 s. Includes prior 11 methods, two synthetic mapping provenance methods (six adverse cases), and one independent process-death method (10 subcases: before/after five fsync boundaries). Writer exits via os._exit(23); independently launched recovery process reacquires lock, verifies trusted floor and resolves or advances exact retained generation 2 and its binary artifact. This tests actual generic authority and filesystem, not the complete execution/protection stack or physical power loss.

Exact tested blob hashes verified on dev:
- 64b69fb6b380bb99fb55c8e21ec8f2a9f2009be6 training/execution_cost_provenance.py
- a05e77b3d0ae6965184c2950d65e7000cd5471c2 training/execution_authority_restart_test.py

Cost review now checks actual mapping pin and heads, native fill identity and full quantity, independent linear-contract metadata (contract units only, same quote currency, positive multiplier through cost kernel). Wrapper calls the existing journal review and checks execution heads after cost attribution. The pure binding component was tested on synthetic mapping objects; full wrapper on a reopened execution journal was NOT run. Funding and commission source authenticity/completeness still require independent review. No net economic or production qualification.

SSD runner inventory expanded to 14 modules (blob 2d93dca4be36873a0e8d6ebfadaa7841cc4d5832); inventory change not executed as part of physical SSD suite. Current mount overlay. Direct Git ls-remote still fails DNS. Native dependency closure not recovered, V2 export and eight-test optimized/sanitized CMake gate remain HOLD. No prior results or mocks counted as native PASS.

## Next 7q.6w
P0 exact native dependency closure and V2 export/eight-test CMake; actual reopened journal cost adapter and replay review. P1 integrate independent generation authority with active protection pointer, safe cross-store activation and recovery, full-stack independent process restart. P1 local physical SSD 100k and separate controller/power-loss qualification. External trusted floor remains mandatory; separate directory alone is not independent trust.

Checkpoint: COST_PROVENANCE_COMPONENT_PASS — AUTHORITY_RESTART_10_PASS — REGRESSION_14_PASS — NATIVE_EXPORT_HOLD — FULL_CMAKE_HOLD — JOURNAL_COST_INTEGRATION_HOLD — ACTIVE_GENERATION_AUTHORITY_HOLD — PHYSICAL_SSD_HOLD — TRAINING_HOLD — PRODUCTION_HOLD.
