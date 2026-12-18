# Binance public-data corpus certification

Status: `CORPUS_COMPONENT_PASS_INGESTION_MATHEMATICAL_ONLY`.
Neural training, economic backtesting, broker execution and production
qualification remain `HOLD`.

## Contract

- Baseline: `dev` `118e7d751bcbcd562c2b8c3d4c08cf889970ec28`; remote `main`
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`, unchanged.
- Canonical implementation: `training/binance_corpus_certify.py` and
  `training/binance_corpus_certify_test.py` (CTest
  `binance_corpus_certify_contracts`). It consumes the verified evidence
  documents and raw archives produced by the Binance acquisition tools.
- The certifier independently verifies every raw archive referenced by the
  supplied evidence manifests:
  - file presence under the data root, non-symlink path and exact byte size;
  - SHA-256 against the evidence receipt and the sibling acquisition receipt;
  - official `data.binance.vision/data/` archive and `.CHECKSUM` URLs; and
  - receipt schema, market, symbol, interval, period, date and timestamp unit.
- It validates both established evidence shapes: the vertical-slice receipt map
  and the multi-day receipt list. It rejects mixed market/symbol evidence,
  overlapping segment dates, missing/tampered archives or receipts, unexpected
  qualification flags, non-PASS parity statuses and malformed evidence.
- It re-reads every M1 daily and overlapping monthly archive, requires 1,440
  contiguous UTC minutes per day, combines daily/monthly overlap only when
  exact observations agree, rejects conflicts, and checks the UTC segment
  boundaries. When `--native-dump` is supplied it also reruns the corresponding
  vertical-slice or multi-day native multitimeframe parity against the exact
  executable digest.
- The emitted manifest records all archive hashes, receipt hashes, evidence-file
  hashes, timestamp-unit coverage, duplicate deduplication, missing intervals,
  descriptive return/volatility statistics, explicit intended uses and
  non-qualification flags, plus a deterministic `corpus_sha256`. Output writing
  is atomic and refuses to overwrite an existing manifest with different bytes.

## Archive update and recovery behavior

`training/binance_public_acquisition.py` supports explicit revalidation with
`acquire_archive(..., refresh=True)`:

- the default cached path remains offline and reuses a verified archive without
  network access;
- refresh fetches the official checksum, reuses unchanged archives, and on an
  upstream correction downloads and verifies the replacement before publishing
  it atomically;
- superseded archives and receipts are retained under
  `superseded/<old-sha256>/` and recorded in the new receipt;
- corrupt local archives are retained under `quarantine/<corrupt-sha256>/`
  before a verified re-download; and
- the resumable HTTP transport checks `Content-Range` on 206 responses, restarts
  safely on 200, and quarantines checksum mismatches.

## Executed real-corpus result

Manifest: [binance-btcusdt-corpus-2026-12-18.json](evidence/binance-btcusdt-corpus-2026-12-18.json)

- File SHA-256: `ffbae5da70aaf4fd70cddbdea59908204bea8625241885e744c079cbde4a5503`
- Deterministic `corpus_sha256`: `f085bafb4f1bc2b27895a5a3c0895de8cbf3923946221c550174454f4eaf0f72`
- Verified official archives: **26**, total **4,566,404** raw bytes
- Verified dates: **4** (`2024-01-01`, `2024-01-31`, `2024-02-01`, `2025-01-01`)
- M1 rows re-read and verified: **5,760**; missing intervals: **0**;
  overlap conflicts: **0**; exact daily/monthly duplicate observations
  deduplicated: **2,880**
- Timestamp units covered: `milliseconds` and `microseconds` (the 2025 spot
  transition)
- Native recheck: `build/m1_frame_dump`
  (`f8367f730e6298c5fcf73c9936dfbb83c1a55e1beea42094d751d6d788975855`)
  passed for all three segments
- Segments are explicitly marked not chronologically contiguous as one corpus
  because 2024-01-02..2024-01-30 and 2024-02-02..2024-12-31 were not acquired.

| Intended use | Status | Reason |
| --- | --- | --- |
| Ingestion testing | `PASS` | verified raw bytes, receipts, normalization and native parity |
| Mathematical validation | `COMPONENT_PASS` | M1/MTF continuity and native/reference parity; no broker costs or quotes |
| Neural training | `HOLD` | exchange crypto research OHLC; insufficient span; no broker costs/bid-ask |
| Economic backtesting | `HOLD` | no bid/ask spread, commission or slippage receipts; wrong market class |
| Broker execution qualification | `HOLD` | Binance spot is not a cTrader Forex/metals execution environment |

Spread distribution is explicitly `NOT_AVAILABLE` (`BINANCE_KLINE_HAS_NO_BID_ASK_QUOTES`),
cost distribution is `HOLD`, and no chronological train/validation/calibration/
test partitions were created for this ineligible training corpus. Descriptive
M1 return statistics and empirical 60-minute volatility tertiles are recorded
with `descriptive_only=true`, `regime_calibrated=false` and
`disaster_labels=NOT_AVAILABLE`; they are not production thresholds or disaster
labels.

## Reproduce

```sh
PYTHONPATH=training python3 -m unittest -v \
  binance_corpus_certify_test binance_public_acquisition_test binance_multiday_test
PYTHONPATH=training python3 training/binance_corpus_certify.py \
  --root data/binance_public \
  --evidence docs/evidence/binance-btcusdt-2024-01-01.json \
  --evidence docs/evidence/binance-btcusdt-2025-01-01.json \
  --evidence docs/evidence/binance-btcusdt-2024-01-31_2024-02-01.json \
  --native-dump build/m1_frame_dump \
  --output docs/evidence/binance-btcusdt-corpus-2026-12-18.json
```

## Limits

This is an exchange-traded cryptocurrency research corpus. It cannot substitute
for broker-specific EUR/USD or XAU/USD bid/ask histories, realistic broker
costs, Forex/metals trading calendars or independent authentic-market economic
and disaster qualification. Production remains `HOLD`.
