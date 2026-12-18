# A169A.12h.8e.7h — independent corpus qualification (partial)

DEV only; no training or runtime authority changes.

The 7g predecessor at 24bf391ed11042211c89c6a9081432b72b3a1afb was verified. The current environment still fails DNS resolution for GitHub and archive hosts. No real archives were acquired and no real H1, C11 parity or identity certification was completed. FXCM remains authorized-import-only. HistData remains diagnostic without independently verified upstream venue lineage.

The new training/provider_purged_partitions.py consumes the 7f/7g offline corpus report, its exact stream bytes and an externally supplied SHA256-pinned sample dependency manifest. Manifest keys: provider, symbol, stream_sha256, start, end, samples. Each sample has decision, feature_start, label_end in UTC epoch minutes. Its full dependency interval is half-open [feature_start,label_end). Cutoffs and embargo minutes are explicit operator inputs, not learned from the test set. Any dependency crossing a split or touching the embargo interior is purged; duplicate/out-of-order decisions, invalid intervals and empty partitions fail closed. No partition is evidence of causal feature or label construction.

Run only after real 7f diagnostic coverage, with an independently generated sample manifest:

    python3 training/provider_purged_partitions.py --report <report.json> --stream <quotes.tbq> --manifest <samples.json> --manifest-sha256 <digest> --output <new.json> --train-end <UTC-minute> --calibration-end <UTC-minute> --embargo <minutes>

Exit code 2 is intentional: no training authority. Output records the report, stream and manifest digests, explicit split windows and all retained/purged rows. The report is not independently authenticated and the sample dependencies are not reconstructed from TBQ bytes. Full binary/native parity and real integration are still required. Output is exclusive-create but not crash-atomic; incomplete files are not admission evidence. The file reads and partition lists are in-memory and large real manifests have not been benchmarked.

Local validation: syntax compilation and 11 synthetic checks (boundary/embargo/warmup and conservation, duplicate, reverse order, invalid interval, empty partition, excessive and negative embargo, synthetic report/manifest binding without authority, wrong manifest digest, existing output, changed stream). The synthetic stream was deliberately not real TBQ. Git blob d1dc0cd38beb1f00fee36892f931690047e886c4 matches the tested local source. No full CTest execution or real partition run.

Before admitting training, independently verify legal quoting/execution entity, account/feed type, symbol contract, quote-side semantics, price precision, calendar, timestamp convention, and original source evidence. Do not equate archive publisher or distributor with market maker. Partition per certified venue/feed, fit transformations and volatility thresholds on train only, calibrate on calibration only, and keep test untouched. Separate weights and training state by certified venue/feed; never promote the diagnostic report to training authority.

Checkpoint: PARTITION_COMPONENT_PASS — REAL_ACQUISITION_HOLD — REAL_H1_HOLD — NATIVE_PARITY_HOLD — IDENTITY_HOLD — REAL_PARTITION_HOLD — NN_TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.
