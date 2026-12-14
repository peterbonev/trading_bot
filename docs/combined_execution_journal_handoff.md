# A4.13A.169A.12h.8e.7q.6m — coordinated execution publication

Dev only; experimental offline Python component. Frozen production
architecture unchanged. No market data acquisition, broker authentication,
NN fitting, broker connection or orders.

Design choice: separate TBCOMBINEDJOURNAL01 file, not a migration or
modification of V2. One canonical append stores event, normalized logical
receipt, allocations and step hash; retains both integrity chains. Cursor
validates before writing; failure after validation begins poisons handle.
File fsync before returning both heads; header creation fsyncs directory.
Caller must independently retain old and reviewed next head pairs and
publish them together externally. No durable external head-store implemented.
Logical receipt is generated within this combined journal, not evidence
of a separate V2 physical append. Use one journal authority, never dual-write.
Reopen scans canonical chain, requires exact head pair or independently
reviewed one complete successor and syncs recovered record. Torn, extra,
mixed, wrong scope and unreviewed tails refused without truncation.

Linux single-owner advisory locking, trusted directory, 48 KiB combined
record cap, existing 256 allocation/16 KiB allocation limits. No power-loss
qualification, hostile noncooperating writer protection, native integration,
broker event authentication, initial nonempty account baseline, SL/TP value
reconciliation, bounded retained inventory, or external transactional
head publication. Logical receipt shapes and pins are not authentication.
Restart full replay. No production authorization.

Direct Git checkout failed DNS; four exact local dependencies verified:
5cfca79f915aec8b822665cbdb1a1e6d6caa80fd demo_execution_journal.py
5d782246aeabde1be42ef063a81877cc14ababb8 demo_position_reconciliation.py
7e22fe14324a7bf731857db6f3d7685190677a4e scoped_execution_journal.py
bb0fe6946e824231f9c4db0e695e257d248e57d4 incremental_position_allocation.py

Executed python -m unittest -v combined_execution_journal_test
8/8 PASS, 0.884s. Includes real child os._exit(23) after append fsync,
mock fsync error, torn tail preservation, mixed heads, extra tail,
unreviewed/missing successor, lock, scope, invalid allocation and reopen.
Exact remote/local new blob hashes:
9d08b3986d27c236cbb605debdf9fec331ea4822 combined_execution_journal.py
53d281afcb6173a60ef79aef7b137eafb52c047b combined_execution_journal_test.py

Ad hoc synthetic smoke benchmark: 100 and 1000 distinct LONG orders,
3 events per order (INTENT, ACK_ACCEPT, FILL), quantity 2, price 10,
one distinct position per order. Actual fsync per event; includes proposal
hash calculation and append, excludes initial creation and final status.
Reopen reconstructs inventory; expected position count asserted.
orders | events | append seconds | events/s | reopen seconds | file bytes
100 | 300 | 0.215018 | 1395.23 | 0.074743 | 133702
1000 | 3000 | 2.007060 | 1494.72 | 0.822842 | 1347310
Single runs, container filesystem, no external head-store sync included,
no latency quantiles, RSS or large-scale/real broker benchmark. Not a
production throughput guarantee.

Native calendar observation header/source located, but full dependency
closure and compilation not completed. Native ratio parity, V2 lifecycle,
and four-arm campaign remain HOLD. Main unchanged.

Checkpoint: COMBINED_PUBLICATION_COMPONENT_PASS — SYNTHETIC_8_PASS —
PROCESS_DEATH_RECOVERY_PASS — SYNTHETIC_3000_EVENT_SMOKE_PASS —
EXTERNAL_HEAD_STORE_HOLD — NATIVE_RATIO_HOLD — NATIVE_V2_LIFECYCLE_HOLD —
FULL_CAMPAIGN_PERFORMANCE_HOLD — BROKER_RECONCILIATION_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.
