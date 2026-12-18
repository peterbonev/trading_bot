# Binance public-data acquisition and native multitimeframe vertical slice

Status: `REAL_DATA_INGESTION_NATIVE_PARITY_PASS` for the acquired datasets; this is a data-ingestion component pass, not training, economic or production qualification.

## Sources and implementation

Official sources used:

- https://data.binance.vision/
- https://github.com/binance/binance-public-data
- https://developers.binance.com/

`training/binance_public_acquisition.py` implements:

- official daily/monthly archive URL planning for `BINANCE_SPOT`,
  `BINANCE_USDM_FUTURES` and `BINANCE_COINM_FUTURES`;
- official `.CHECKSUM` retrieval and exact SHA-256 verification;
- HTTPS host/redirect restriction to `data.binance.vision/data/`;
- bounded downloads, Range-based interrupted-transfer resume, checksum-mismatch
  quarantine and exclusive per-archive locking;
- immutable raw archive receipts with official URL, checksum URL, archive hash,
  byte count, timestamp unit and explicit non-qualification flags;
- kline parsing to canonical records with provider identity version 1,
  exchange namespace, instrument, UTC microsecond timestamps, exact decimal
  prices/quantities, data-quality flags and raw receipt hash;
- strict handling of Binance's timestamp change: spot archives before
  2025-01-01 use milliseconds; spot archives from 2025-01-01 use microseconds;
  futures remain milliseconds;
- detection and recording of missing/reordered/duplicate intervals without
  fabricating bars.
- optional explicit remote revalidation (`refresh=True`) that preserves
  superseded corrected archives and receipt metadata under
  `superseded/<old-sha256>/`, and quarantines corrupt local bytes under
  `quarantine/<corrupt-sha256>/` before a verified re-download;
- resumable HTTP transport checks for `Content-Range` on 206 responses,
  restart-from-zero on 200, bounded retries and checksum-mismatch quarantine;
- offline corpus certification in `training/binance_corpus_certify.py`, which
  re-hashes every raw archive and sidecar receipt, re-reads M1 continuity and
  overlap, optionally re-runs native multitimeframe parity, and emits an
  immutable manifest with explicit intended-use flags.

`tools/m1_frame_dump.c` exposes the existing native `tb_indicator_push`
multitimeframe aggregation for exact parity checks. It does not create a second
indicator implementation.

`training/binance_vertical_slice.py` performs the complete slice:

1. verify official archive checksums;
2. normalize real M1 klines;
3. verify 1,440 complete UTC minutes;
4. aggregate M5, M15, M30, H1 and H4 without filling gaps;
5. compare every field against Binance's independently downloaded higher-frame
   archives;
6. feed all M1 bars through native C11 aggregation and compare every frame
   bar/timestamp/OHLC;
7. write a provenance report and evidence manifest.

## Acquired real archives

Raw archives are under ignored `data/binance_public/` and are not committed.
The checksums below were retrieved from the official Binance `.CHECKSUM`
sidecars and verified locally.

| UTC date | Interval | SHA-256 | Bytes |
|---|---|---|---:|
| 2024-01-01 | 1m | `4ec2915e610ab4e9a4d5e86a5ada1c15bbf6b5db343cdb385681d6ac97166a4e` | 68,923 |
| 2024-01-01 | 5m | `4d98aa7b6af0d8a6ee8ba89be8aad529a2bf7d93b109214cd1de810db0e10d85` | 15,274 |
| 2024-01-01 | 15m | `eb05070a1ea95c6f302053ed113d61088732275c444eddaba6a65baa607ea2db` | 5,497 |
| 2024-01-01 | 30m | `b9f205cbb1b582b6cec4194e4b515194f1e7dbfba34689aa777db390f50892b6` | 2,908 |
| 2024-01-01 | 1h | `2ec7867e1dc5454505b39898a15a06bad23142114ea917f87ef013b58867969a` | 1,547 |
| 2024-01-01 | 4h | `04e4ac196c22e5421304bcc9068d4744172b52c5f2a2939e8e659c9f8f9948d6` | 535 |
| 2025-01-01 | 1m | `10a12909f1b0e3fcc6b7f502e5ea9be5d1ba3455dd8ab16cc61c8650640ba7c0` | 69,062 |
| 2025-01-01 | 5m | `2d542377b8c245057ad15746bde99fc07091377219b4737808339f6c34026215` | 15,472 |
| 2025-01-01 | 15m | `48a07884f2e4380544c91cad8ef070553569531dd541d0db551d87ea6bacc8d5` | 5,603 |
| 2025-01-01 | 30m | `ea0ee1f85f35ee7e018a84c3e84f08c411fb0a783fd1f1cf835ade5ccc6af568` | 2,939 |
| 2025-01-01 | 1h | `8077644eb5088200969b135d7046ba777281be303fa32aceff28fe3baeaa5873` | 1,591 |
| 2025-01-01 | 4h | `dc14a946f2af7f22becd7381522e3423088faeba8f345094e31ae0efd7cb0514` | 534 |

## Qualification results

Both dates produced:

- 1,440/1,440 M1 rows, zero missing minutes, zero duplicate/reordered rows;
- exact Decimal OHLC, volume, quote-volume, trade-count and taker-volume parity
  against independently downloaded M5/M15/M30/H1/H4 archives:
  288/96/48/24/6 bars with zero mismatch;
- native C11 aggregation parity for all six frames:
  1,440/288/96/48/24/6 bars, **max absolute OHLC difference 0.0**;
- explicit MA200 warm-up reporting: only M1 and M5 have 200 completed bars in
  this one-day slice; higher frames remain unready and are never padded.

### Month-boundary multi-day campaign

The same client acquired 14 additional real archives for 2024-01-31 and
2024-02-01: daily M1/M5/M15/M30/H1/H4 for both dates plus monthly M1 archives
for 2024-01 and 2024-02. All official checksums verified.

- 2,880 contiguous M1 bars across the month boundary;
- 2,880 exact daily/monthly duplicate observations were verified identical and
  deduplicated; zero conflicts and zero missing intervals;
- exact parity against daily reference archives: M5 576, M15 192, M30 96,
  H1 48, H4 12 bars, zero mismatches;
- native C11 aggregation parity matched all 2,880/576/192/96/48/12 frame bars,
  maximum OHLC difference 0.0;
- unit tests cover missing-archive 404 handling, conflicting overlap rejection
  and missing-interval reporting.

Committed evidence manifests:

- [binance-btcusdt-2024-01-01.json](evidence/binance-btcusdt-2024-01-01.json)
- [binance-btcusdt-2025-01-01.json](evidence/binance-btcusdt-2025-01-01.json)
- [binance-btcusdt-2024-01-31_2024-02-01.json](evidence/binance-btcusdt-2024-01-31_2024-02-01.json)
- [binance-btcusdt-corpus-2026-12-18.json](evidence/binance-btcusdt-corpus-2026-12-18.json)
  — 26 verified archives, 5,760 verified M1 rows and native rechecks; status
  `CORPUS_COMPONENT_PASS_INGESTION_MATHEMATICAL_ONLY`; neural training,
  economic backtesting and broker execution remain `HOLD`.

See [binance-corpus-certification.md](binance-corpus-certification.md) for the
full certification contract, archive replacement behavior and reproduction
commands.

## Reproduce

```sh
python3 training/binance_public_acquisition.py plan \
  --market BINANCE_SPOT --dataset klines --symbol BTCUSDT \
  --interval 1m --period daily --date 2024-01-01
python3 training/binance_public_acquisition.py acquire \
  --market BINANCE_SPOT --dataset klines --symbol BTCUSDT \
  --interval 1m --period daily --date 2024-01-01 --root data/binance_public
cmake --build build --target m1_frame_dump -j4
python3 training/binance_vertical_slice.py --root data/binance_public \
  --native-dump build/m1_frame_dump --date 2024-01-01 \
  --output docs/evidence/binance-btcusdt-2024-01-01.json
```

## Limits

These are exchange-traded cryptocurrency klines. They qualify ingestion,
normalization, timestamp precision and native bar aggregation only. They are
not broker CFD bid/ask quotes, cannot substitute for EUR/USD or XAU/USD
execution economics, and do not authorize crypto trading. One-day archives do
not qualify neural training, long-horizon coverage, volatility regimes,
transaction costs, economic utility or production release.
