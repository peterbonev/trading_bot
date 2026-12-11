# A4.13A.154 — portable corpus contract and teacher adapters (HOLD)

A4CORP01 binary stream: each record has an 8-byte magic followed by little-endian uint64 fields or IEEE binary64 values, not a C struct dump. Header fields in order: fold ID, inclusive fold begin/end, H1 close origin, instrument ID, regime ID, side ID, horizon minutes, teacher presence mask, candidate count, Argmax label, selected net. Then 474 doubles in timeframe/candle/feature order (canonical mask and padding reconstructed); each present teacher in ascending ID order has fit-end and its fixed-width double vector; each candidate in ascending ID order has ID, eligible, end, net, margin. Instrument IDs XAUUSD/XAGUSD/EURUSD/GBPUSD = 0/1/2/3; regimes LOW/MID/HIGH = 0/1/2; sides LONG/SHORT = 0/1. All timestamps UTC close epoch minutes. All teacher widths total 44 scalars. Negative eligible outcomes remain in the offline audit; ineligible candidates have canonical zero outcome fields. Label is re-derived during validation. No checksum in record, no atomic write or integrity authentication; require external corpus/model manifests, SHA256 and staging/atomic publication before training.

Teacher adapters directly call the existing native kernels:
0 ARIMA cumulative log-bps forecast
1 HAR forecast mean variance
2 GARCH forecast mean variance
3 GJR forecast mean variance
4 EGARCH forecast mean variance
5 HMM current LOW/MID/HIGH posterior, future occupancy LOW/MID/HIGH, HIGH hit, three durations in observation steps
6 Kalman standardized velocity/acceleration pairs in M1/M5/M15/M30/H1 order
7 terminal/MFE/MAE quantiles in target-major Q05/Q50/Q95 order
8 VAR cumulative four-instrument log-bps forecasts
9 PCA portfolio variance and four signed factor exposures
10 GBDT uncalibrated logistic score.

Record admission enforces full H1 input window within fold, forecast horizon within fold, teacher fit cutoff strictly earlier than fold start, ordered unique stream key and nonoverlapping folds, finite values, canonical tensor masks, candidate margin ceiling and outcome end inside horizon. Teacher evidence is offline-only here. Caller must actually construct causal feature arrays and filter states with correct timestamps, fit parameters to the correct horizon/instrument/regime/direction and ensure all parameter fit cutoffs precede fold start. Metadata validation does not prove caller assertions. Teacher adapters do not train models or perform a dataset walk-forward; no historical input ingestion, full technical schema, H4 context, rolling M1 origin or end-to-end corpus builder yet. No actual market corpus or production NN weights supplied. Missing teachers allowed with explicit presence mask; never silently fill them with zeros for learning.

## Executed local tests
    cc -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation corpus_test.c -lm -o /tmp/a4corpus && /tmp/a4corpus
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -Wno-misleading-indentation -fsanitize=address,undefined corpus_test.c -lm -o /tmp/a4corpus_san && /tmp/a4corpus_san
Both exited 0:
    corpus checks PASS: 11 adapters, 4456-byte record, negative outcomes retained, cutoff/duplicate/truncation rejected

Fixture parameters are synthetic; no production training or profitability result. Tests exercise one complete record, roundtrip tensor/teacher values, losses, wrong label, invalid fit cutoff, out-of-window outcome, duplicate stream key and truncated record. No cross-endian hardware test or fuzz qualification. Local Git blob hashes: corpus.h 12c5eb53ba84eeecb356d10d624404419f9630de; teachers.h 939df2fa6a7f27cabe6232891e9e203ac1823725; corpus_test.c 09300052b74fb329186b505559f9027a76cae998.

Next A4.13A.155 reference NN expert/router contract; corpus ingestion and market replay remain open work before final handoff. ARIMA + 3D + Argmax remain offline training only. Full NN training with Luna deferred to local machine. Live HOLD; no GitHub Actions.
