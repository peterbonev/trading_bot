# A4.13A.169A.12h.8e.7n–7p: offline settlement and V2 expert training handoff

Development only, dev branch. No market data acquisition, live API calls, real-market replay, NN fitting, or production activation took place in this session. The earlier offline_corpus_qualification_handoff.md remains the prerequisite. This increment implements a native receipt API and an independently admitted expert-only training path. It does NOT finish the complete seven-role trading bank.

## Local build and synthetic regression

From the full local checkout with Python 3.11+, NumPy, CPU PyTorch, C11 compiler and OpenSSL development headers:

```sh
git switch dev
git pull --ff-only
cmake -S . -B build-offline -DBUILD_TESTING=ON -DTB_BUILD_SHADOW=ON \
  -DTB_TEST_TRAINING_PYTORCH=ON -DCMAKE_C_FLAGS=-ffp-contract=off
cmake --build build-offline -j
ctest --test-dir build-offline --output-on-failure -R 'behavior_native_stream_replay|native_receipt_assembly_contracts|calendar_expert_training_contracts|calendar_experts_python_parity|dynamic_native_ratio_component|offline_corpus_qualification_contracts|venue_training_contracts'
```

This session ran nine Python receipt-assembly tests against hash-matched copies of native_receipt_assembly.py, native_four_arm_labels.py and native_receipt_assembly_test.py, using the unchanged pin/digest helpers from venue_training.py. All nine passed. The native receipt header (hash-matched copy) compiled with strict C11 warnings and OpenSSL; a mock replay returned a 312-byte receipt decoded correctly by Python, and incomplete evidence, NaN and wrong-segment pins emitted no output. This is serialization/component evidence, not actual native lifecycle integration. The environment cannot clone the complete repository. The expanded native lifecycle fixture, new five-minute teacher endpoint driver, V2 expert component test and full CTest suite were not executed here. No performance qualification.

## Four-arm receipts

The header include/trading_bot/behavior_replay_receipt.h wraps the existing tb_mb_stream_run. Call tb_mb_stream_run_receipt with the same prepared, causally prewarmed native observer, sealed benchmark, policy, model bank and native lifecycle plus tb_mb_receipt_binding. Supply the four 32-byte SHA256 values (canonical candidate object, canonical TBMULTICORPUS01 manifest, exact configuration file bytes, exact segment bytes) and the original parent entry ordinal. Use an immutable seekable input and an exclusive output. The wrapper validates full deadline coverage, hashes the actual segment before/after replay and emits exactly one canonical little-endian TBMBREC1 record only when all four arms settle with complete evidence. No receipt is a HOLD, not a zero-profit label. Discard output on error/short write.

The native API is not a standalone bulk runner; the caller must still build the actual native candidate/benchmark, authenticate parent data and prewarm from the matching fold. Configuration/candidate hashes are caller-supplied, not independently authenticated by the C wrapper. Parent segment extraction must use the previously implemented native_replay_segment.extract, which checks the whole parent stream. Native receipt files are not signatures.

For a reviewed roster, prepare an index JSON list: each row has candidate_sha256, segment_receipt, segment, native_receipt; paths relative to the index directory. Assemble the existing label input:

```sh
python3 training/native_receipt_assembly.py --manifest manifest.json \
  --roster train-roster.json --config replay-config.json \
  --index train-receipt-index.json --output train-native-results.json
```

Run native_four_arm_labels.py as in the predecessor handoff. Preserve the exact receipts, input index and assembled results in the review bundle. The assembly script verifies scope, ordinal rebasing, actual segment bytes, entry anchor, coverage, complete finite arm settlements and exact candidate roster; no missing candidate is imputed. Its output remains diagnostic. Exit 2 is the existing intentional HOLD convention on successful offline generation.

## V2 mathematical expert objective

Four-arm net returns are not eight expert targets, entry SL/TP Argmax targets or position action supervision. Do not copy four-arm labels into those roles.

The new calendar_expert_labels.py uses the frozen expert_targets.py definitions and training-only causal ARIMA teacher. The dynamic_ratio_dump native driver now also accepts a five-minute probe cadence for teacher endpoints. The decision qualification cadence remains H1/H4 (60/240), unchanged. Rebuild and regenerate technical qualification with this executable; an old executable digest will not match. The teacher generator independently repeats bar-vs-quote and Python/native parity, checks exact origin packet equality and uses only actual observed M1 bars and native endpoint packets at 5, 15, 30 and 60 minutes. The horizon must be at least 60; all dependencies must stay in the same purged fold. The ARIMA fit rejects unstable coefficients rather than imputing a teacher.

Prepare and review the exact objective and architecture JSON files defined as calendar_expert_labels.OBJECTIVE and fit_calendar_experts.ARCHITECTURE. The latter is ABI 2, 2250 numeric normalization values, 2580 model inputs, eight models with widths 2580-64-32-32-16-16-16 and 169392 binary64 parameters per expert. The cost file still binds the scope but this mathematical objective does not calculate economic profit. Example per symbol and fold, using previously generated technical qualification:

```sh
python3 training/calendar_expert_labels.py \
  --ratio technical/ratios/result.json --split train \
  --calendar calendar.json --stream quotes.bin \
  --features technical/ratios/train.bin \
  --executable build-offline/test_dynamic_ratio_dump \
  --cost cost.json --objective expert-objective.json \
  --output train-expert-labels
```

Repeat for calibration and test. Outputs: labels.json, teacher_receipt.json, teacher_packets.bin, teacher_bars.bin. Preserve them in the independently reviewed admission bundle; label replay_receipt_sha256 binds the teacher receipt. Include all evidence files in the relevant replay_receipts roster. This generator and objective are distinct from native_four_arm_labels.py and TBFOURARMOBJECTIVE01. If a candidate cannot be supervised, the generator fails; there is no silent removal or substitution.

## Expert-only venue campaign

Use the existing independently reviewed TBVENUEADMISSION01 approval workflow, with the exact expert architecture/objective and current expert label-generator file hash. Each venue has its own Scope, actual files and independently supplied approval SHA256. Use a separate output root for expert candidates; do not overwrite or use a full trading bank root. The plan JSON schema is TBCALENDAREXPERTCAMPAIGN01 with cycles, master_seed, optional lr, venues list. Each venue row contains scope (all Scope fields), approval (path relative to plan) and trusted_sha256 (from independent reviewer).

```sh
# Preflight only; no model fitting:
python3 training/fit_calendar_experts.py --plan expert-campaign.json --output expert-banks
# Only after independent approvals, explicitly on local machine:
python3 training/fit_calendar_experts.py --plan expert-campaign.json --output expert-banks --execute
```

All venues are checked before any fitting. Normalization, scaling and optimization use the venue's train fold only. Calibration fold selects the minimum mean frozen expert loss over cycles; no test examples are passed to the trainer. CPU binary64 PyTorch, fresh RNG/model/optimizer per venue, no cross-venue transfer; ARIMA is an auxiliary training head only. Model export is development-only TBDEVME2, with a scope-bound manifest and training/calibration cutoffs. The selected expert weights are not economic qualification or a native signed production bank. The code path has not been run with real or synthetic NN fitting in this session.

## Remaining engineering and qualification gates

Native bulk candidate generation and replay caller binding (including prepared benchmark and cost/model/policy configuration) are still required. Four-arm labels cannot supervise the entry consultant, adaptive aggregator/router or position consultant by themselves. Existing V1 fit_method_bank.py and fit_position.py provide reference algorithms; the complete V2 native capture/target and stacked-role trainer integration, economic calibration, final native model export/inference parity and full seven-role bank remain HOLD. No artificial role artifacts or market data were generated.

Real local qualification: actual archive provenance, legal entity and upstream independence review, paired H1 coverage >100, real M1/H1/ratio/teacher parity, purged splits and independent approval per venue. Only after these gates may corresponding local training begin. Calibration cannot be reused as final test evidence. Economic, HyperROOT settlement learning and production remain HOLD.

Checkpoint: NATIVE_RECEIPT_COMPONENT_PASS; SYNTHETIC_RECEIPT_ASSEMBLY_PASS; EXPERT_LABEL_AND_TRAINER_IMPLEMENTED_UNVERIFIED; NATIVE_FULL_INTEGRATION_HOLD; FULL_V2_ROLE_BANK_HOLD; REAL_LOCAL_DATA_HOLD; NN_FIT_HOLD; ECONOMIC_HOLD; PRODUCTION_HOLD.
