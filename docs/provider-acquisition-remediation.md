# A169A.12h.8e.7g — bounded provider acquisition remediation

DEV only, Python offline. No runtime, trained weights or order authority changes.

The new provider_acquisition_remediation.py accepts the existing 7f reviewed-cases config and a single configured provider/symbol. It verifies the profile/calendar evidence pins, reconstructs the expected archive requests and scans the current raw inventory. It creates a missing-only queue with replanned request URLs and duplicate detection. Receipt errors, conflicts and import-review holds prevent automated retrieval for the scope. FXCM tick archives remain authorized-import-only regardless of the older registry's direct access entry. All other non-roster sources retain their previous holds.

Dry run (no network, no raw store writes):

    python3 training/provider_acquisition_remediation.py --config reviewed-cases.json --root data/raw --output 7g-preview --provider dukascopy --symbol EURUSD --limit 10

For a reviewed provider whose terms permit retrieval, repeat with a fresh output directory and --execute --terms-reviewed. Default limit is one archive unit; maximum 50, default delay 5 seconds and minimum 2 seconds between acquisition calls. These are local safety bounds, not statements of provider rate limits. HistData's existing public form adapter may make two HTTP requests per archive. No retries or alternate endpoints; the first acquisition/store error stops the batch. Run only one writer per raw store/scope; no new interprocess locking is provided.

Each run emits inventory-before.json, queue.json, inventory-after.json and batch.json (last, as completion marker). Raw storage does not grant coverage, provenance or training eligibility. Rerun 7f provider_readiness.py in a fresh directory after remediation. Its >100 valid paired H1 and 120-day gates remain unchanged. No source authentication or independent market-maker execution admission was implemented. Do not equate archive presence with paired H1 coverage.

Validation: 8 isolated Python unit tests passed (0.002 s) using stubbed predecessor imports, mock acquisition/store and synthetic inventories. Module syntax compiled. Git blob hashes match the tested local files: module 90f8c4cbece3ce9480185c442aaf9e6bc73d83cf; tests 3e2e02e2a59b0698a5e8f185a1e2ebf45154a283. CTest registration added, full CTest and the integrated run/config/scan paths not executed. DNS for GitHub, datafeed.dukascopy.com, www.histdata.com and tickdata.fxcorporate.com unavailable in local environment. No live archive acquisition, no new real H1 qualification (previous 0/16 sample campaign unchanged), no NN training or economic replay.

Checkpoint: REMEDIATION_COMPONENT_PASS — REPOSITORY_PUBLISHED — FULL_INTEGRATION_HOLD — LIVE_RAW_H1_HOLD — DATA_HOLD — NN_TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.

Next: execute the reviewed acquisition batches in a network-enabled environment; verify real paired H1 coverage and native parity, then independently admit venue/feed profiles and purged time partitions before any per-venue training.
