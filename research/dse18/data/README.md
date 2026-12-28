# DSE.18 market data

Private research data from Twelve Data 1-minute candles. Do not publish or
share it; the provider's terms limit redistribution.

- `raw/SYMBOL_YEAR.csv.gz`: candle open time (Australia/Sydney), open, high,
  low, close. Closed-market rows are included; the builder drops them.
- `raw/extra/`: other downloaded rows that are not part of the R2 corpus.
- `raw_binance/`: Binance EURUSDT monthly kline zips (UTC), used as downloaded.
- `corpus_eurusdt/`: DSE18-R3-EURUSDT, built with `--eurusdt
  research/dse18/data/raw_binance/EURUSDT-1m-2025-0[123].zip --timezone UTC`. A stand-in, not EUR/USD.
- `corpus_eurusdt_2025/`: DSE18-R4-EURUSDT, all of 2025, built with `--eurusdt
  research/dse18/data/raw_binance/EURUSDT-1m-2025-*.zip --timezone UTC`. Same stand-in.
- `corpus_eurusdt_2025_blocks/`: DSE18-R5-EURUSDT, the R4 inputs with
  `--split-starts 2025-07-01 2025-11-01` (train Jan-Jun, validation Jul-Oct,
  test Nov-Dec).
- `corpus/`: DSE18-R2 arrays and manifest (see `../QUALIFICATION.md`).

Rebuild:

    python3 research/dse18/build_corpus18r.py --extractor BUILD/corpus18_extract \
      --eurusd research/dse18/data/raw/EURUSD_*.gz \
      --xauusd research/dse18/data/raw/XAUUSD_*.gz \
      --timezone Australia/Sydney --out research/dse18/data/corpus --version DSE18-R2

## Downloading more history

This project does not use GitHub Actions. Run the downloader by hand on a
computer with Python 3, with your own key in `TWELVE_DATA_API_KEY`:

    python3 research/dse18/fetch_history.py --request request.json \
      --out research/dse18/data/raw

where `request.json` is, for example,
`{"symbols": ["EUR/USD"], "start": "2020-04-08", "end": "2025-12-21"}`.
It stops at the daily request limit; run it again the next day to continue.
