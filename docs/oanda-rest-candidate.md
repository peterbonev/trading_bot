# OANDA REST history candidate

This branch adds an isolated OANDA REST history slice: OHLC bars, bounded bar
ring, candle and instrument response parsing, range-based gap backfill, a
practice-account configuration example, and an opt-in history CLI.

The upstream `dev` branch did not contain the broker adapter or configuration
layer assumed by the supplied patch. This candidate therefore adds a minimal
broker contract and configuration reader for the new slice. It does not claim
to preserve or integrate a pre-existing OANDA streaming adapter; none was
present in the base tree. It adds no order submission path.

The candle endpoint is account-scoped in OANDA's v20 API:
`GET /v3/accounts/{accountID}/instruments/{instrument}/candles`. The
implementation takes the account ID for candle requests and requires an
account ID for instrument metadata. Credentials are read from environment
variables through the example INI file.

## Qualification status

Status: **UNVERIFIED**. The CMake targets and offline fixtures are included,
but no build or test command was run in this environment. No live or practice
API request was made. OpenSSL transport and broker compatibility need review
and local qualification before use. `dev` and `main` are unchanged by this
candidate branch.

Suggested local checks:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

Official API reference: https://developer.oanda.com/rest-live-v20/pricing-ep/
