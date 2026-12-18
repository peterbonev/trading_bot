# A4.13A.169A.12h.8e.7q.6q — native execution watermark qualification

Architecture frozen. Offline development only. No acquisition, broker authentication, NN training, or orders. No GitHub Actions. Main is not a development target.

## Evidence executed in this stage

The original 18-file mathematical dependency closure was recovered through the repository connector and verified against Git blob hashes at 7b833ba91c1830eda0cbe35359d88b958f1dfc5b. Strict GCC C11 optimized and ASan/UBSan builds ran the existing dynamic ratio fixture independently. For each build: BID, ASK, midpoint H1 (246 probes, 47 packets each), H4 (61 probes, 12 packets), missing minute (240 probes, 21 packets), flat price (240 probes, 41 packets). Total 1,279 probes, 215 packets, maximum observed numerical discrepancy 0.0. These are synthetic mathematical tests, not market qualification.

Actual native M1/H1 binaries and ratio binary executed the new ctrader_native_diagnostic_test.py companion fixture: 29,520 synthetic states, 14,760 M1 per basis, 246 paired H1, 47 ready packets per basis; zero observed formula error. The fixture runs the existing M1/H1 parity bridge and independent ratio fixture over identical states; this is not raw cTrader capture validation nor execution of the separate ctrader_ratio_diagnostic.run wrapper. Registered ctrader_native_diagnostic_contracts in CMake and added to required local gate inventory (seven tests). Full CMake run remains unexecuted.

The exact V1/V2 stream and receipt integration test (blob f027055a37df9b10af03e2b44f85a2f60e27814b) compiled as a strict C11 object with repository headers and OpenSSL headers. It was not linked or run. The remaining lifecycle C source dependency chain is located but not fully materialized. Full native lifecycle/receipt qualification stays HOLD; a clean reviewed checkout is required.

Final local Python regression: python3 -m unittest discover -p '*_test.py' — 49 tests, 10.217 seconds, all passed. This includes nine integrated watermark/protection tests, three publication prepare tests, three SSD admission tests, and existing regressions including native-gate inventory checks. Not a substitute for native CTest.

## Persistent publication

Combined journal accepts an internal prepare callback after proposal validation and before cursor advance/append. Removed one redundant proposal calculation. Cursor continues independent receipt validation; exact record format and five fsync barriers preserved. Tests include mutated event after prepare refusal, invalid review before prepare, one proposal/five fsyncs, exact wire; existing process-death test retains after-prepare boundary.

A/B/B/A publication profiling, mean total milliseconds:
- overlay, 1,000 events/run: old 2.548605209, new 2.059373776, new 2.148891613, old 2.069663626; paired mean 2.309134418 -> 2.104132695 (8.9% lower).
- tmpfs, 5,000 events/run: old 0.195216307, new 0.1764864858, new 0.1667946692, old 0.206462557; paired mean 0.200839432 -> 0.1716405775 (14.5% lower).
Small-run timing variability prevents a guaranteed performance conclusion. Prior 100K filesystem result retained; optimized path has not been rerun at 100K in this stage.

## Watermarks and protection

Normalized reviewed profiles for cTrader and JForex use opaque native order/fill identities, account and capture epoch, source ordinal manifests, external evidence pins and exact recomputation of both execution heads. Do not equate timestamps/order IDs with global broker sequences. No broker capture authenticity or native ingestion tested.

Durable protection amendment ledger is a separate offline sidecar bound to a fixed execution checkpoint and independently reviewed baseline roster/watermark. Request, unknown, rejected and confirmed outcomes; confirmed exact levels/revision persist after reopen, unknown/rejected preserve existing levels. Both heads and exact protection values checked against independently reviewed final snapshot; outstanding amendments prevent qualification. Fail closed on torn record, stale execution checkpoint, or evidence mismatch. Continuous interleaving and cross-checkpoint migration not enabled. Broker-native amendment provenance and authenticated reconciliation remain HOLD.

## Physical SSD runner

local_ssd_qualification.py checks ext4/xfs, expected major:minor, sysfs nonrotational device metadata, operator review, refuses unsuitable/virtual mounts, and runs software faults plus 100K benchmark on admitted local storage. Three admission tests passed; actual container overlay refused. No physical SSD qualification or power-cut/controller-fault experiment performed; software-level faults are not proof of hardware durability.

On the authorized local machine, from a clean reviewed dev checkout:
```sh
python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-release --expected-commit "$(git rev-parse HEAD)"
python3 -B training/native_execution_gate.py --repo . --build /tmp/tb-native-sanitized --expected-commit "$(git rev-parse HEAD)" --sanitize
python3 -B training/local_ssd_qualification.py --root /path/to/reviewed/test-directory --expected-device MAJ:MIN --operator-reviewed-ssd
```
Independently verify expected commit against the approved dev revision before running. Replace device and directory placeholders with reviewed hardware. Use fresh build directories. No destructive physical fault injection is part of this runner.

## Checkpoint

Native mathematical dependency closure PASS; synthetic ratio and cTrader state diagnostic PASS; V2 test translation unit PASS; native lifecycle link/execution HOLD; full CMake gate HOLD; publication small-run optimization PASS; optimized 100K rerun HOLD; reviewed watermark and protection component PASS; authenticated broker reconciliation HOLD; SSD runner PASS, physical qualification HOLD; training HOLD; production HOLD. Architecture FROZEN. Development ACTIVE.
