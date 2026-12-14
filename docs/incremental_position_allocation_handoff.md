# A4.13A.169A.12h.8e.7q.6l — incremental position accounting

Dev only; frozen architecture and independent provider admission unchanged.
No market data acquired, model fitting, broker connection or orders.

Adds training/incremental_position_allocation.py. Cursor starts at scoped
journal genesis with separately domain-tagged allocation genesis. Each new
event is validated against the exact normalized Journal.append receipt,
sequence, previous journal head and independently reviewed allocation step
pin. The step chain binds previous allocation head, receipt and rows.
Caller must independently retain journal/step heads and reviewed rows;
hashes and receipt shapes alone do not authenticate a broker or prove fsync.

One-event allocation stages only affected position IDs before committing.
Exact Fraction basis and quantity; partial closes preserve weighted entry;
reversal is close then open with a new position ID. Reject missing/excess
quantity, wrong identity, retired ID, nonfill allocations, duplicate events
and wrong scope or pin. Per-event allocation cap 256 rows and 16384 canonical
bytes; this is a conservative research limit, not broker policy. Commit
failure poisons cursor. Status requires matching independently trusted
journal and allocation heads, exposes unresolved orders, and never authorizes
execution. No implicit allocation or reconciliation against real positions.

Online advance avoids scanning historical events and uses O(K) affected
position operations for K allocations, excluding arithmetic complexity and
amortized dictionary operations. Status still scans/sorts retained orders
and copies positions. Orders, fill IDs and retired positions accumulate.
Exact rational sizes may grow with repeated partial fills/closes.
No native runtime integration or performance qualification. No durable
allocation sidecar, transactional dual-head publication, automatic recovery,
broker-native event mapping, account baseline, realized P&L or SL/TP value
reconciliation. Restart requires full replay of independently retained
events/receipts/allocation records. Receipt replay does not verify physical
journal storage by itself. Single owner only. No power-loss qualification.

Direct git checkout failed DNS; reconstructed exact three predecessor
files locally from connector and verified Git blob hashes:
5cfca79f915aec8b822665cbdb1a1e6d6caa80fd demo_execution_journal.py
5d782246aeabde1be42ef063a81877cc14ababb8 demo_position_reconciliation.py
7e22fe14324a7bf731857db6f3d7685190677a4e scoped_execution_journal.py

Executed locally:
python -m unittest -v incremental_position_allocation_test
7/7 PASS (0.051 s). Actual temporary Journal fsync append and reopen;
partial close/reversal, replay, invalid receipts/pins, atomic invalid
allocations, pending tail/cross-account refusal, retired identity,
unresolved execution. No new subprocess death test in this stage.
Local and remote dev blobs match:
bb0fe6946e824231f9c4db0e695e257d248e57d4 incremental_position_allocation.py
23b3fecb43e0f20b024659152fe9d675cc6eb664 incremental_position_allocation_test.py

Native ratio driver and reference located but full C11 dependency closure
not recovered or compiled. No complete V2 native lifecycle or full four-arm
campaign tested. Prior 1M index benchmark remains component-only.
Main untouched.

Checkpoint: INCREMENTAL_ALLOCATION_COMPONENT_PASS — SYNTHETIC_7_PASS —
DURABLE_DUAL_HEAD_PUBLICATION_HOLD — CTRADER_RATIO_HOLD —
NATIVE_V2_LIFECYCLE_HOLD — FULL_CAMPAIGN_PERFORMANCE_HOLD —
BROKER_RECONCILIATION_HOLD — ADMISSION_HOLD — DATA_HOLD —
TRAINING_HOLD — ECONOMIC_HOLD — DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.
