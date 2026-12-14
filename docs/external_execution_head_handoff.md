# A4.13A.169A.12h.8e.7q.6n — external durable head publication

Dev only; experimental offline Python component. Frozen production architecture,
native runtime and admission gates unchanged. No acquisition, broker authentication,
NN fitting, broker connection or orders.

## Protocol
TBEXTERNALHEAD01 is a separate canonical scope-bound file holding committed and
optional reviewed pending head pairs. HeadStore uses a stable advisory lock file
and exclusive ownership. A prepared pair is written to a temporary file in the
head directory, fsynced, atomically replaced and directory-fsynced before the
combined journal append. Journal append is fsynced before committed publication
using the same atomic replacement protocol. Session holds both locks, uses
Combined as the single journal authority, and poisons on interrupted append.
No dual-write to the older V2 journal. Reopen with pending state validates either
the exact old journal (clear pending), or exactly one reviewed complete successor
(sync and finalize). Torn, missing committed prefix, wrong or extra tails refuse.
Initialization requires independently reviewed initial heads and an already
created journal; no automatic initialization of missing head state.

Design assumption: trusted local directories, cooperating single-owner Linux
processes, independently reviewed successor supplied by caller. This is separate
durable storage, not a second physical failure domain or authentication. No
rollback defense against replacement of both journal and head, no hostile writer
protection, no power-loss/storage-controller test, no multi-host support.
Orphan temp files after process death may need manual cleanup. Full restart
replays the journal and retained order/fill/position state grows with inventory.
The tests generate proposed pins synthetically, not independent broker evidence.
No production authorization or broker reconciliation.

## Executed tests
Direct Git checkout failed DNS; ProductOS execution unavailable (credits exhausted).
Recovered exact remote predecessor blobs locally:
- 5cfca79f915aec8b822665cbdb1a1e6d6caa80fd demo_execution_journal.py
- 5d782246aeabde1be42ef063a81877cc14ababb8 demo_position_reconciliation.py
- 7e22fe14324a7bf731857db6f3d7685190677a4e scoped_execution_journal.py
- bb0fe6946e824231f9c4db0e695e257d248e57d4 incremental_position_allocation.py
- 9d08b3986d27c236cbb605debdf9fec331ea4822 combined_execution_journal.py

From training/ in a full checkout:
    python3 -m unittest -v external_execution_head_test
12/12 passed locally, 3.664 s. Six child os._exit(23) cases around both
head renames and journal append, two injected directory-sync failures,
wrong/extra/unreviewed/torn tail, lock, scope, missing/corrupt head, stale
proposal and fill reconstruction. No physical power-cut experiment.

    python3 external_execution_head_bench.py --events 100000 --root /path/to/test/filesystem

Actual completed runs (single runs, synthetic independent LONG orders, three
events per complete order, quantity 2, price 10; final incomplete intent).
Five fsync calls per event, includes proposal calculation and append.
RSS is process high-water mark including status and latency sorting;
reopen includes full status reconstruction.

| events | storage | append s | events/s | p50 ms | p95 ms | p99 ms | max ms | RSS KiB | reopen s | journal bytes |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1000|container filesystem|2.712444|368.67|2.582561|3.787046|5.034288|19.020493|96404|0.230584|447305|
|10000|/dev/shm tmpfs|2.044560|4891.03|0.169031|0.340938|0.558271|56.305591|101644|1.786328|4511312|

Both 100,000-event tmpfs attempts exceeded execution limits (120 s and 60 s);
no final measurement produced. Not a performance pass at 100k. Different
event counts and storage types are not a controlled comparison. tmpfs is not
durable storage. Head bytes 268 in both completed runs.

Exact new tested remote/local blob hashes:
- b25c62a7b299400b6a700396a183b940f5719bf1 external_execution_head.py
- 4f491658b060f7055aee443931dc182fecf643bc external_execution_head_test.py
- 854fcd4a04c0617b32422983558b1386f2a7c9e7 external_execution_head_bench.py

## Native blockers
CMake targets inspected: test_dynamic_ratio_dump (tb_quote_stream,
tb_calendar_observation), dynamic_native_ratio_component,
offline_corpus_qualification_contracts, behavior_native_lifecycle,
behavior_paired_quote_lifecycle and behavior_native_stream_replay.
Native transitive dependency recovery, compilation, cTrader mathematical
ratio parity and actual V2 lifecycle campaign were not completed.
Do not relabel earlier M1/H1 parity or Python journal tests as native
mathematical or lifecycle qualification.

Checkpoint: EXTERNAL_HEAD_COMPONENT_PASS — SYNTHETIC_12_PASS —
PROCESS_DEATH_6_BOUNDARIES_PASS — FILESYSTEM_1000_EVENT_PASS —
TMPFS_10000_EVENT_PASS — 100K_BENCHMARK_HOLD — NATIVE_DEPENDENCY_HOLD —
CTRADER_RATIO_HOLD — NATIVE_V2_LIFECYCLE_HOLD — BROKER_RECONCILIATION_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.

Next 7q.6o: recover full native build and exercise diagnostic ratio and
native V2 lifecycle; execute 100k filesystem benchmark with sufficient
runtime on local hardware; qualify recovery under actual storage fault
injection and broker reconciliation. Keep provider-specific training gates
closed until independent corpus admission.
