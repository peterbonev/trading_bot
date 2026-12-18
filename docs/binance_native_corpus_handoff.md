# A4.13A.169A.12h.8e.7q.6a — native Binance corpus staging and parity orchestration

Branch dev only. No acquisition, model fitting, order submission, or production activation.

## Inputs

Use a reviewed TBBINANCECORPUSPLAN01 JSON with venue=binance, feed=um_tradfi,
settlement=USDT, symbol (XAUUSDT/XAGUSDT/XPTUSDT/XPDUSDT/COPPERUSDT),
basis (bid/ask/midpoint), listed_ms, start/end UTC minute values (whole UTC
days, 120–366 days), max_gap_ms (1–60000), calendar, contract_evidence,
calendar_evidence, origin_evidence, cost_evidence and ordered archives.
Each artifact reference is {path,sha256}, relative to plan directory.
Calendar JSON has identity,start,end,sessions. Sessions are sorted,
nonoverlapping UTC minute intervals; merge touching sessions. Use a reviewed
historical calendar, not the plugin's rolling current trading schedule.
Archive names must have YYYY-MM-DD or YYYY-MM suffix and match full UTC
windows, lie within corpus, and never overlap. Strict update ordering across
files; reject resets unless a separately qualified identity model is added.
No date shifts, sorting, interpolating, or synthetic prices.

```sh
python3 training/binance_native_corpus.py --plan /local/plan.json --output /local/corpus
```

On structural pass, outputs quotes.tbq (TBQSEQ01), quotes.evidence.jsonl
(one exact-decimal record per native ordinal), and report.json completion
marker. On coverage hold, publish report only. The report uses the existing
diagnostic parity-compatible schema, not an admission certificate.

## Local native parity

Create TBBINANCEPARITYPLAN01 JSON with binaries (m1/h1/ratio artifact refs
relative to config), train_end, calibration_end, embargo, horizon, minimum,
cadence. Times are UTC minutes, use existing parity constraints and split
rules. Binaries must be locally compiled reviewed test_real_quote_parity_dump,
test_real_h1_parity_dump and test_dynamic_ratio_dump (strict floating point).
Use immutable inputs; record executable and configuration digests independently.

```sh
python3 training/binance_parity_campaign.py --plan /local/plan.json \
  --bundle /local/corpus --config /local/parity.json --output /local/parity-result
```

The wrapper rebuilds all corpus artifacts from original archives and compares
hashes, then invokes all three existing native parity drivers, retaining
split features. A final result.json appears only after all complete. It
asserts no authentication or training authority. Native invocation not
executed here; actual real-data coverage remains unknown.

## Executed tests

```sh
cd training
python3 -m unittest -v binance_native_corpus_test macro_volatility_study_test external_offline_qualification_test
```

20/20 passed (7 new, 13 previous). Local source Git blob hashes checked against dev:
- binance_native_corpus.py a448a8fea6c576381f2422b94084e24ae0b7f9c8
- binance_native_corpus_test.py cb190cc7b51f3849fd9a783dfe97c22ef6cf62cf
- binance_parity_campaign.py ce4af5a46f74f0af714ebbce7d43a18f88382e5c

Synthetic fixture: 6,120 quotes, 102 fully observed H1 periods across
an artificial 120-day calendar. Missing minute, repeat cross-file update ID,
bad archive hash, incorrect namespace and corrupt sidecar rejected.
Leap-year monthly boundary tested. Rebuild uses the same converter; it
checks reproducibility, not independent decoder parity.

## Remaining constraints

GitHub DNS failure still prevents full checkout/build in this environment.
Native parity wrapper is implemented, not end-to-end executed. Existing OTC
admission is intentionally unchanged. Hashes prove integrity not upstream
completeness, authentic contract identity, evidence content or legal access.
Calendar must be independently reviewed: false closures could hide data
loss. BBO prices/quantities do not guarantee fills. Sidecar is diagnostic
evidence; native binary64 conversion is lossy, not a decimal settlement
representation. Output publication is not crash-durable and requires immutable
inputs and an externally pinned trusted plan. No funding-adjusted native
replay yet; no live/demo execution adapter. Bigdata macro study remains
available separately and is not embedded in NN inputs.

Next 7q.6b: Binance-specific native four-arm execution/cost receipts, actual
fill-size and funding coverage, then independent admission (including provider
allowlist extension only after appropriate schema/gates). Keep Bigdata
point-in-time comparison separate from native execution qualification.

Checkpoint: BINANCE_NATIVE_STREAM_COMPONENT_PASS — REBUILD_COMPONENT_PASS —
SYNTHETIC_20_PASS — NATIVE_PARITY_EXECUTION_HOLD — BINANCE_ADMISSION_HOLD —
DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.
