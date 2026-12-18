# A169A.12h.8e.7e — reviewed archive imports and offline native corpus

DEV only, Python offline. No changes to the trading runtime, NN architecture, weights or execution permissions.

## Review contract

training/archive_receipt_review.py verifies TBIMPORTREVIEW01 against actual raw bytes, the original immutable local-import receipt and actual evidence bytes. Review fields: schema, receipt_sha256 (canonical JSON), raw_sha256, provider, symbol, original_request, evidence_sha256, terms_reviewed. The request must match the existing provider acquisition planner exactly. A local receipt is never rewritten into a network receipt. SHA-256 binds declared bytes; it does not prove authenticity, independence, genuine provider response or license validity. The operator must independently verify original source, scope, archive date/clock, instrument, price divisor and terms. HistData lineage remains unknown.

training/provider_corpus.py accepts the existing three-field network acquisition tuple or a five-field local import tuple (receipt, raw, receipt SHA256, review, evidence bytes). It binds review and evidence hashes into TBPROVIDERCORPUS01, keeps the original receipt pin and rejects an unreviewed local file. Dukascopy hourly campaign receipt divisors must agree with the reviewed profile. No relaxation of ordered, non-overlapping archive boundaries, raw hash, decoder, quote, calendar or coverage checks.

## File-based diagnostic corpus

training/provider_corpus_offline.py consumes an operator-authored JSON plan. Required top-level keys:

    provider, symbol, profile, profile_sha256, profile_evidence,
    calendar, calendar_sha256, calendar_evidence, calendar_evidence_sha256,
    start, end, max_gap_ms, basis, archives

Profile and calendar are paths to existing JSON files; profile_sha256 and calendar_sha256 use canonical JSON (sorted keys, compact separators, UTF-8). Evidence paths refer to real retained evidence files; hash the actual file bytes. UTC start/end are minute timestamps on H1 boundaries; window 120–366 calendar days. Paths may be absolute or relative to the plan file. Archives are ordered entries, each with receipt, raw, receipt_sha256; local imports additionally require review and evidence paths. Never use a fabricated network receipt. Use existing acquisition/import-file command and verify original metadata. Max raw archive 128 MiB; larger imports are not yet supported by the decoder. No automatic download, calendar generation or evidence fabrication.

    python3 training/provider_corpus_offline.py --plan reviewed-plan.json --output new-output-dir --terms-reviewed

For a successful diagnostic run, quotes.tbq is the existing TBQSEQ01 binary and report.json is a completion marker. Require the report and matching stream digest. Output directory must be new; interrupted runs need another directory. A normal coverage/duration/count HOLD produces only report.json. Malformed/tampered input raises without a completed report. Full scheduled hours must have observed ticks in all 60 M1 minutes and satisfy gap/edge limits. At least 101 valid paired full H1 periods are required in addition to full calendar coverage and duration. Report includes H1 coverage; unknown HistData lineage is still held for deployment, though a structurally valid stream can be published for offline diagnostics. No training or economic qualification is granted, even on a diagnostic PASS. This does not substitute for the shorter acquisition sample gate or validate all source combinations.

## Test evidence and holds

Eight standalone receipt-review tests executed locally in 0.004 seconds, PASS. The local and Git readback files match by length/FNV-1a (1839 / 572dfa37 and 1961 / afac15c7); copy check only. Local SHA256 edb5edc8ee750063d9b2a9540236be4ea0821f4fefc3b178415d624cf4b3553f and ea7927bc4d70a0987a8cc61550cac6c4ac9c71ee78e8c1c4fef158eba9759e4e respectively.

Four full integration fixtures added (101 vs 100 paired H1, missing review and wrong origin), CTest registration added; these have NOT been executed. Full repo checkout failed DNS resolution of github.com; connected ProductOS command execution refused because free execution credits exhausted. No actual provider bytes retrieved or market data qualified in this stage. Registry still 23 candidates, prior planned 16 acquisition combinations, no newly qualified combinations. No native build, training or economic replay.

Checkpoint: IMPORT_REVIEW_COMPONENT_PASS — OFFLINE_CORPUS_IMPLEMENTED — INTEGRATION_HOLD — LIVE_RAW_H1_HOLD — DATA_HOLD — NN_TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.
