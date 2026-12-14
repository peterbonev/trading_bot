# A4.13A.169A.12h.8e.7q.6f — capture provenance and ordinal-bearing receipts

Dev-only. No real data acquisition, account authorization, NN fitting, orders,
or production activation. The existing V1 receipt and admission gates remain
unchanged.

## cTrader capture bridge

training/ctrader_capture_stream.py build(root, account, trusted_review_sha256,
freshness_ms, gap_ms, output) re-runs the original capture reviewer, checks
the external canonical review digest and each artifact hash, decodes only
complete pages and merges the strictly ordered side streams by timestamp.
Same-side and cross-side ties are rejected. Uses the predecessor state
reconstructor and TBQ writer. Require >=101 actual paired H1 periods and
agreement with side audit. Output directory must not exist; emits quotes.tbq,
quotes.evidence.jsonl and report.json last. Each sidecar record has exact
integer prices (scale 100000), both side timestamps and [page SHA256,
zero-based index in original newest-first response]. The report binds review,
identity, calendar, thresholds, stream and sidecar. Verify the input review
again before publishing. Does not export local account credentials.

The caller must hold an independently trusted canonical review digest, not
compute a new trusted value from an unreviewed capture. No actual historical
timestamp semantics, broker identity, full simultaneous BBO or source
authenticity proved. No observed-spot adapter. Output is diagnostic, not
TBPROVIDEROFFLINE01 admission evidence. The function uses memory proportional
to capture size, assumes immutable local input, and is not crash-durable.
Use an exclusive local output directory; discard it after any failure.
No automated parity/admission wrapper yet. Thresholds are caller supplied;
the 60 s values in tests are not approved trading thresholds.

## Ordinal-bearing native receipt

include/trading_bot/behavior_replay_receipt_v2.h adds tb_mb_stream_run_receipt_v2
without replacing TBMBREC1. Calls existing native stream replay and uses the
closed arm's frozen execution.last_sequence (closed arms stop advancing).
Checks actual last quote timestamp, sequence mode, local and rebased parent
ordinal, overflow, completion, evidence and segment digest before/after.
Canonical TBMBREC2 = 184-byte original header layout plus 4 x 72-byte arms:
status, reason, close_ms, local_exit_sequence, parent_exit_sequence,
accepted_updates (six little-endian uint64), fill, cost_per_unit, net_bps
(three little-endian binary64). Total 472 bytes. The legacy native fees and
net are preserved, not reclassified as funding-adjusted settlement.

training/native_receipt_v2.py decode() verifies external binding pins,
segment hash, entire sequence chronology, ordinal mapping, entry and exit
timestamps, adverse-only fill geometry and legacy net arithmetic. It is
a supplemental verifier, not a replacement for existing verify_segment(),
candidate roster validation, source authentication or native build review.
It does not prove a specific exit strategy or reconstruct the native
lifecycle. Do not feed this diagnostic to existing training labels.

## Validation

Local exact source copies: cTrader bridge and six unit tests, with the three
unchanged predecessor modules (Git blobs 987011ebfdcc6f0c32c853cbcacc9f1db9410b9e,
dfc3c6a0193df2385d33d35e6161fd85b83e3953,
0921ae9a0c9cc64a42cd05e67685e121203d8615). 6/6 PASS.
Fixture 6060 BID, 6060 ASK, 12119 reconstructed quote states, 101 H1.
Seven V2 Python decoder tests PASS. A local ad hoc mock of native replay
compiled the exact new header with strict C11 and OpenSSL and produced a
472-byte record successfully decoded by Python. The mock used surrogate
lifecycle types, not a full native linked replay; the harness is not in
CTest. No claim of native production ABI or complete lifecycle parity.

training/native_fill_decimal_parity_test.py compiles the previous exact
native_fill_cost.c/h into a shared library and compares against independently
written Decimal arithmetic. Two test methods PASS: 100 deterministic
synthetic cases x 4 exit anchors = 400 settlement comparisons (five outputs
each), plus same-ms correct/incorrect ordinal checks. Test tolerance
1e-8 absolute + 1e-12 relative; not exact exchange currency rounding.
No actual market replay, model decisions, partial fills, verified funding
coverage, liquidation, amendment-cost integration or final native labels.
The four synthetic exit anchors are not four independently replayed policies.

Run locally in the full checkout:
    cd training
    python3 -m unittest -v ctrader_capture_stream_test native_receipt_v2_test native_fill_decimal_parity_test

New tested blob hashes match dev:
d33f1dedfd68e97c062b870514233e38382e9051 ctrader_capture_stream.py
1022ccade108cfb8daefc64c6e3a2010d30b227d ctrader_capture_stream_test.py
2d5eb41bcf56ece408737e48c129d82c0b945d2d native_fill_decimal_parity_test.py
38f91a96a21cc64ea876a6f9559781b53777e965 behavior_replay_receipt_v2.h
3c9a3afb39e1bf52dde964f78920b345ca2a3ce7 native_receipt_v2.py
19ae522b5f10b9a7f8bd59b72b1686fb9e7d4b00 native_receipt_v2_test.py

Full checkout still blocked by GitHub DNS. No full CTest or actual native
M1/H1/ratio replay executed in this stage. Independent broker corpus
admission, demo reconciliation, economic and training authority remain HOLD.

Next 7q.6g: run native V2 receipt with real lifecycle fixtures; bind exact
parent stream/sidecar, quantities, fees, funding schedule and actual modeled
fills to each receipt; reconcile legacy fees without double counting;
apply native funding-adjusted result only under a new reviewed objective.
Connect cTrader diagnostic bridge to three-basis native M1/H1/ratio parity
without granting provenance or execution authority. Then offline position
reconciliation and separate real-data independent admission locally.

Checkpoint: CAPTURE_STREAM_COMPONENT_PASS — PROVENANCE_SIDECAR_COMPONENT_PASS —
DECIMAL_NATIVE_COST_COMPONENT_PASS — RECEIPT_V2_DECODER_COMPONENT_PASS —
RECEIPT_V2_MOCK_WIRE_PASS — NATIVE_LIFECYCLE_HOLD — NATIVE_PARITY_HOLD —
FUNDING_RECEIPT_INTEGRATION_HOLD — ADMISSION_HOLD — DATA_HOLD —
TRAINING_HOLD — ECONOMIC_HOLD — DEMO_HOLD — PRODUCTION_HOLD.
