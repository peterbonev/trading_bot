# 7q.6k — scoped position allocation component

Adds training/scoped_position_allocation.py and scoped_position_allocation_test.py.
Dev only. No acquisition, broker authentication, broker connection, fitting or orders.

Explicit ordered allocation roster binds the scoped genesis and independently
retained journal head. Replay of Ledger events reconstructs the chain and all
fill allocations must conserve exact quantity. Exact Fraction arithmetic for
quantity and weighted entry basis; partial closing retains average entry.
Reversal is explicit close then open with a new position ID. Reuse of retired
IDs refused. Compare pinned complete fresh demo snapshot with same scope and
normalized sequence; report missing, unexpected, mismatched and unprotected
positions and unresolved orders. Diagnostic only; no authorization.

Executed locally: python -m unittest -v scoped_position_allocation_test
8/8 PASS. Direct git checkout blocked by DNS; manually reconstructed exact
source blobs from connector. Local and remote new file hashes match:
a4be9f79ba6850a0466b0a9e1dded7735a1fe3a1 scoped_position_allocation.py
f002ed769f1f93b9afe2081311ad399bde586819 scoped_position_allocation_test.py
Predecessor local hashes match 6j report:
5cfca79f915aec8b822665cbdb1a1e6d6caa80fd demo_execution_journal.py
5d782246aeabde1be42ef063a81877cc14ababb8 demo_position_reconciliation.py
7e22fe14324a7bf731857db6f3d7685190677a4e scoped_execution_journal.py

Limitations: research Python component, full replay of in-memory event and
allocation lists, growing state and exact rational arithmetic cost; no bounded
or incremental allocation, journal-file extraction adapter, broker-native
event/cursor mapping, initial nonempty account baseline, authenticated data,
broker-specific rounding/position accounting policy or realized P&L. Average
entry must match exactly; rounded broker entry is HOLD, no inferred tolerance.
Only SL/TP presence checked, not values; scope aliases are not authentication.
External pins must be independently retained and reviewed. No full CTest.
Native ratio parity, V2 lifecycle, throughput and memory gates remain HOLD.
No change to market-maker-specific NN admission or frozen architecture.

Checkpoint: POSITION_ALLOCATION_COMPONENT_PASS — SYNTHETIC_8_PASS —
NATIVE_RATIO_HOLD — NATIVE_LIFECYCLE_HOLD — LARGE_CORPUS_HOLD —
BROKER_RECONCILIATION_HOLD — ADMISSION_HOLD — DATA_HOLD —
TRAINING_HOLD — ECONOMIC_HOLD — DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.
