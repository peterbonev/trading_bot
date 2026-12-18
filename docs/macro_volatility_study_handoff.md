# A4.13A.169A.12h.8e.7q.5 — event-stratified economic diagnostics

New module: training/macro_volatility_study.py.
No external calls, actual historical data acquisition, model fitting, or live authorization.

## Two-phase protocol

1. Use one independently reviewed venue/instrument manifest, TBPURGED01 partition
   (minute coordinates), frozen TBVOL01 threshold from that manifest's training
   fold, and original native candidate roster. Side LONG/SHORT must already be
   present when hashing the candidate; do not modify an existing receipt's roster.
2. For each candidate, provide a separately reviewed complete Bigdata capture
   covering the configured countries and full symmetric event window. Review
   mapping keys are original candidate digests. Values: complete=true,
   evidence_sha256, countries (sorted), start_ms, end_ms, capture_sha256,
   source_id, observed_ms. Missing or stale snapshots are unknown, not quiet.
   Evidence hashes and coverage flags must be independently reviewed. The
   implementation verifies the stored capture but does not open the external
   review evidence or establish trustworthy timestamps. Do not mix independent
   Bigdata sources or revisions of request filters within a study.
3. Call prepare(manifest, partition, threshold, policy, roster, reviews, root).
   Policy requires window_ms, max_age_ms, max_distance_ms, score_tolerance
   (absolute RMS log-range units), countries, min_pairs, min_days. These are
   explicit operator inputs, fixed prior to examining test settlements.
   Preserve plan and pin(plan) independently before evaluation. No outcomes
   are read during matching. Train rows are described but not matched.
4. Call evaluate(plan, trusted_plan_sha256, roster, results). Use assembled
   native four-arm receipts, including native_receipt_sha256. Actual binary
   receipt verification remains the responsibility of native_receipt_assembly
   and the local reviewer; the study checks result bindings, not raw receipts.
   Missing or incomplete results remain missing. Do not derive a Binance
   result by substituting the OTC cost or funding model.
5. Inspect calibration and test separately. The report provides matched event
   minus quiet net bps for each arm, and relative-to-fixed paired differences.
   No causal effect or profitability certificate is implied. No confidence
   intervals, multiple-testing correction, independent-day/block inference,
   or portfolio simulation are implemented here.

Matching uses identical split, regime, side and UTC hour, single venue manifest
and uniform replay configuration. Only earlier unused quiet controls within
fixed distance and volatility tolerances are eligible. Control settlement
deadline must precede event candidate feature dependency. Separate pre/post
cells; both/pending/unknown are counted but not matched. Matching is greedy,
not globally optimal; event clusters can remain correlated. No weekday,
spread, or liquidity matching yet. This is diagnostic only.

## Verification

Run from the repository root:

```sh
cd training
python3 -m unittest -v macro_volatility_study_test external_offline_qualification_test
```

13/13 passed in local component execution: 7 new tests and 6 prior tests.
Local source blob hashes checked against dev:
- macro_volatility_study.py: 080c69f61efb58a207ba993d5bc32ec41c076414
- macro_volatility_study_test.py: e9054cc916d2087e2b30015c5d4a3fdba1cff8d7

Prior component dependencies also hash matched. Full checkout still blocked
by GitHub DNS failure; full native integration, actual data and economic
qualification remain pending. Synthetic manifest and receipts are fixtures,
not native replay or a venue admission.

## Next stage 7q.6

Separate Binance instrument namespace, session/calendar verification and
cost-qualified archive-to-native TBQSEQ01 conversion. Preserve quote sizes
and exchange timestamps in separate pinned evidence, require genuine BBO
coverage and exact M1/H1 parity before extending venue admission. Current
venue admission still only permits the legacy OTC provider/symbol roster.
Do not train Binance weights before its corresponding approval passes.

Checkpoint: MACRO_MATCH_COMPONENT_PASS — SYNTHETIC_13_PASS —
BINANCE_ADMISSION_HOLD — FULL_NATIVE_HOLD — DATA_HOLD —
TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.
