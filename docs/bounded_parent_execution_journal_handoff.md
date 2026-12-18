# A4.13A.169A.12h.8e.7q.6i — bounded parent processing and execution journal

Dev only; no real acquisition, NN training, demo connection or orders. Frozen
decision architecture and existing admission gates unchanged.

## Indexed parent validation

training/parent_quote_index.py scans the pinned parent TBQSEQ01 and exact
decimal Binance liquidity JSONL once. Enforces count, sequence, timestamps,
update IDs, uncrossed prices, exact native price representation, positive
quantities and raw-byte digests including complete EOF. Each JSONL record
must end in newline and be <=16384 bytes. Copies into two private temporary
files (records and uint64 offsets), so subsequent candidate reads do not
depend on the original input paths. Single-owner context manager; not a
concurrent reader, durable index or authenticated source. Private temp disk
needs room for a full corpus copy plus 8 bytes per row; no disk quota or
large-scale throughput/memory measurement yet.

binance_funding_v2.reconcile and funding_objective_review.evaluate accept
keyword parent_index, max_segment_rows (default 1000000). Indexed caller
passes None for parent and sidecar, and a ParentIndex constructed with
independently reviewed expected count and SHA256 pins. The existing
in-memory path is retained for small fixtures, subject to segment budget.
Each candidate still verifies full V2 receipt/segment and native/Decimal
economics. O(1) parent-scan RAM relative to parent length, O(1) offset lookup,
O(K) segment processing/memory for K segment rows, excluding funding roster,
library and other metadata. Parent validation O(N) once per index instance.
No zero-copy guarantee, no automatic segmentation or campaign scheduler.

## Offline execution event journal

training/demo_execution_journal.py applies normalized single-account
synthetic intent/ACK/fill/confirmed-cancel events. Consecutive event seq,
globally unique fill IDs within the journal, explicit PENDING and UNKNOWN
states, exact Decimal cumulative fill and notional accounting, no overfills,
no rejection after a fill. Exact canonical latest-event retransmission is
idempotent; all older sequences and conflicting retransmissions refuse.
An UNKNOWN ACK remains unresolved even after fill evidence until explicit
ACK_ACCEPT. A pending fill without accepted/unknown acknowledgement refuses.
Confirmed cancellation retains actual partial fill quantity.

An existing exclusive-owner file is required. Each canonical JSONL record
binds previous hash and event; append fsyncs before returning the new head.
Reopen validates all records and the independently retained head. Torn tails,
modified records or external-head mismatch fail closed. No auto-truncation
or automatic crash recovery; an append that persisted before the external
head was saved requires independent reconciliation. Journal is not bound to
a broker/account header yet; caller must enforce separate scope. No file
locking, multiprocess protection, directory fsync, authenticated exchange
events, timestamps, order-to-position allocation or full position accounting.
Replay on each append is O(events) and state grows with orders/fills. This is
a research journal, not a production durability claim or order interface.

## Executed tests

Local checkout still blocked by GitHub DNS. Reused the prior exact component
sources, compiled native funding shared library through the regression suite.

    cd training
    python3 -m unittest -v demo_execution_journal_test parent_quote_index_test binance_funding_v2_test funding_objective_review_test demo_position_reconciliation_test

Final 47/47 passed (8 index, 12 journal, 27 prior). Indexed settlement and
objective exactly match the old path on synthetic fixtures. Source deletion
after index construction, bad hashes, trailing data, oversized sidecar,
segment mismatch/offset and segment budget tested. Journal tests include
partial/full fills, unknown ACK, duplicate canonical event including bool
vs integer conflict, overfill, sequence gaps, torn record, external-head
mismatch and mutation. No process-kill or power-loss durability test.

Final local tested Git blobs verified:
118132cf86a1c3af1577e9c403c565f1c262ec85 parent_quote_index.py
567b9ec9e55ab69bfcfbe7c3e2aa2fc4c29bd310 parent_quote_index_test.py
94e218b9dc674384aadcfd486aae1c87e83fb355 binance_funding_v2.py
9da4270abada83a9e0a0cddcf80bff82a2e9a61c funding_objective_review.py
5cfca79f915aec8b822665cbdb1a1e6d6caa80fd demo_execution_journal.py
f25de269c59365115e163f625348f071d03b3170 demo_execution_journal_test.py

Next 7q.6j: cTrader diagnostic parity bridge, native lifecycle/config
closure, account-scoped execution journal and crash recovery, fill-to-position
reconciliation, bounded campaign throughput qualification. Independent real
corpus admission, training, economics and production remain HOLD.
