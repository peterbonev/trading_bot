# DSE.18 market data

Private research data from Twelve Data 1-minute candles. Do not publish or
share it; the provider's terms limit redistribution.

- `raw/SYMBOL_YEAR.csv.gz`: candle open time (Australia/Sydney), open, high,
  low, close. Closed-market rows are included; the builder drops them.
- `raw/extra/`: other downloaded rows that are not part of the R2 corpus.
- `corpus/`: DSE18-R2 arrays and manifest (see `../QUALIFICATION.md`).

Rebuild:

    python3 research/dse18/build_corpus18r.py --extractor BUILD/corpus18_extract \
      --eurusd research/dse18/data/raw/EURUSD_*.gz \
      --xauusd research/dse18/data/raw/XAUUSD_*.gz \
      --timezone Australia/Sydney --out research/dse18/data/corpus --version DSE18-R2

## Downloading more history

1. Add the repository secret `TWELVE_DATA_API_KEY`
   (Settings, Secrets and variables, Actions).
2. Push `fetch_request.json` in this folder, for example
   `{"symbols": ["EUR/USD"], "start": "2020-04-08", "end": "2025-12-21"}`.
   The "Fetch market history" workflow downloads and commits the files.
