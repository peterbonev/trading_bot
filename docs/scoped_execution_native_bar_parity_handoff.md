# A4.13A.169A.12h.8e.7q.6j — scoped execution recovery and native bar parity

Dev only; no real market acquisition, account authorization, NN training,
broker connection or orders. Architecture and admission gates unchanged.

## Account-scoped execution journal V2

training/scoped_execution_journal.py uses the existing Ledger event state
machine without replacing the old journal. create(path, scope) creates an
exclusive canonical header, fsyncs file and directory, and returns the
scope hash as genesis. Scope fields: schema=TBDEMOJOURNALSCOPE02,
environment=demo, broker, account_alias, journal_id (unique caller-provided
string). The caller must independently retain the expected scope and head.

Journal(path, scope, trusted_head) opens the exact canonical chain under
a nonblocking exclusive Linux advisory flock. Initial reconstruction is
O(events); subsequent append(event, expected_head) applies only the new
event, fsyncs the record and returns a constant-size head receipt. Retain
that head externally before another append. status() explicitly scans
the in-memory order inventory. Repeated latest event remains idempotent.
A failed write/sync poisons the handle; reopening is mandatory.

If a complete append persisted before external publication, reopen with
reviewed_successor=the independently retained exact successor SHA256.
Only one complete, semantically valid successor after the trusted prefix
is accepted and synchronized. No auto-truncation, no guessed repair and no
acceptance of an unreviewed tail. Torn/missing/extra successor is HOLD.
Caller must independently authenticate broker identity, source event and
external head, enforce unique journal_id, trusted directory and cooperating
exclusive writers. Same-size malicious modification by a noncooperating
process is not detected on each incremental append; full reopen revalidates.
Linux only. No power-loss, storage-controller or concurrent-host durability
qualification. No broker-event ingestion, fill-to-position allocation,
closing/reversal accounting, actual SL/TP reconciliation or order API.
State memory grows with retained orders/fills. No performance benchmark.

## cTrader diagnostic bar parity bridge

training/ctrader_diagnostic_parity.py run(bundle, calendar, m1, h1, trusted)
takes existing reconstructed-state report and TBQSEQ01, sidecar, reviewed
calendar and local native M1/H1 executables. Exact external raw SHA256 pins
for report, stream, sidecar, calendar, m1 and h1. Report must be
TBCTRADERSTATESTREAM01 / RECONSTRUCTED_STREAM_DIAGNOSTIC_ONLY, with all
authority flags false. Verifies calendar pin, strictly ordered quotes,
minute coverage and paired H1 coverage with >=101 hours; compares native
BID, ASK, midpoint M1 wire and independent paired BID/ASK H1 wire exactly.
Result TBCTRADERDIAGNOSTICPARITY01 is not TBPROVIDEROFFLINE01 and cannot
admit a corpus. The 120-day admission rule is unchanged. Caller must
separately rerun original capture review and independently pin the inputs;
this bridge verifies sidecar hash, not individual side provenance.
No real market data, no actual collector capture used in this fixture.
Python reference holds minute/hour groups and output in memory; no large
corpus benchmark, no mathematical ratio parity, no purged-fold or lifecycle
validation here. A result is diagnostic only.

## Executed tests

Direct Git checkout again fails DNS. Exact predecessor journal and position
comparison blobs were recovered through the GitHub connector, as were
native reader and both parity drivers with complete header dependencies.
Strict C11 compilation succeeded with -O2 -Wall -Wextra -Wpedantic -Werror
-ffp-contract=off. No full CTest.

    cd training
    python3 -m unittest -v scoped_execution_journal_test ctrader_diagnostic_parity_test

19/19 new tests PASS (14 journal, 5 parity). Includes actual subprocess
os._exit(23) after fsync but before external head retention, simulated sync
failure, lock contention, torn record preservation, missing/wrong/extra
successor, stale head, scope rejection, idempotency and incremental reopen.
Synthetic state fixture: 12119 quotes, 6060 M1 bars per price basis (18180
total), 101 paired H1 records, exact native/Python bytes. Negative tests:
calendar and sidecar hash mismatch, missing minute, admission flag.
The fixture directly generates reconstructed states with changing prices;
it is not a full historical-capture-to-parity regression.

Verified local Git blob hashes:
7e22fe14324a7bf731857db6f3d7685190677a4e scoped_execution_journal.py
02eb60704b03aa471ae385a62cc74a50b1a050c0 scoped_execution_journal_test.py
c9f8f1c9b0720b8a8d4c0942aa297775d8bab02c ctrader_diagnostic_parity.py
8053f4694e98aa2c80fd8b8f0d3053efac9f0ec0 ctrader_diagnostic_parity_test.py

Predecessor blobs recovered and matched locally:
5cfca79f915aec8b822665cbdb1a1e6d6caa80fd training/demo_execution_journal.py
5d782246aeabde1be42ef063a81877cc14ababb8 training/demo_position_reconciliation.py
0c5b1491ff2a04386ebc9614070840af9bb888b6 include/trading_bot/calendar_indicators.h
3d8fdff9c7642f82b607e0e1a8b4ab9d1c2d55c8 include/trading_bot/indicators.h
4a46e3ed65be8c1bca6b542cb0588f9b6ce84a86 include/trading_bot/quote.h
a62211eefb10612afeec1bd365e6497150b99178 include/trading_bot/quote_stream.h
76846f73499363922c6572931ba5b5e876b89196 src/market/quote.c
298aa3937458782876c2eb3622bcb27de5266cf3 src/market/quote_stream.c
5f1295da4384d22f22170ac5dd720066b3676adc tests/integration/real_quote_parity_dump.c
c6a95a31c57150ffa4517e569a14f3b5a04936cb tests/integration/real_h1_parity_dump.c

Next 7q.6k: recover native ratio and lifecycle dependency closure; run
cTrader capture -> state -> three-basis ratio diagnostics; bind actual
native V2 receipts to reviewed configuration; qualify large-corpus index
throughput/memory; implement explicit fill-to-position allocation and
broker-snapshot reconciliation. No relaxation of independent admission.

Checkpoint: SCOPED_JOURNAL_COMPONENT_PASS —
REVIEWED_SUCCESSOR_RECOVERY_PASS — NATIVE_CTRADER_M1_H1_SYNTHETIC_PASS —
SYNTHETIC_19_PASS — CTRADER_RATIO_HOLD — NATIVE_LIFECYCLE_HOLD —
LARGE_CORPUS_QUALIFICATION_HOLD — POSITION_ALLOCATION_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.
