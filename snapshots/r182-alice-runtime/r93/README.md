# R93 — persistent binary tick acquisition

Offline implementation with simulated provider responses. No authenticated session or real broker ticks were obtained; no orders. Repository policy: no GitHub Actions, credentials or market data committed.

## Binary storage

One stream per venue, symbol, contract/specification identity, and quote side. The stream manifest records decimal price and volume scales. Each immutable page contains a 16-byte little-endian header (8-byte magic, metadata size, record count), canonical metadata, 24-byte little-endian records (uint64 UTC milliseconds, int64 scaled price, int64 scaled volume, -1 unknown), and a 32-byte SHA-256 integrity trailer. Metadata contains bounds, stream identity, source payload digest, and complete/split status. Source hash is not a signature and the raw payload itself is not archived in this version. Same-millisecond ticks are preserved, not deduplicated.

No DB, no overwrite. POSIX hard-link publication, file fsync and directory fsync. Corruption blocks replay instead of silently downloading a replacement. A truncated page publishes only a split marker, and recursively fetches disjoint half-open subintervals; one-ms truncation blocks. An interrupted acquisition resumes with the same interval and base span; cached complete leaves and split markers are not re-requested. Provider-declared empty leaves are counted but do not prove a closed market. Changing the base span or instrument specification can cause a different page partition; this version does not coalesce overlapping requests. Replay validates the selected partition before yielding, assuming an immutable local filesystem without concurrent destructive edits.

## Pepperstone

R93 reuses the R91 demo-only account selector and read-only cTrader message allowlist. It requires the approved application's OAuth accounts-scope token. It sends historical tick request 2145 with inclusive end converted from the half-open storage interval, decodes signed cumulative timestamp deltas and stores the original scaled integer price (1e5) with no rounding. Requires explicit hasMore and tickData, and matching account. Request pacing: 210 ms minimum between historical request starts; initial base span 1 hour (configurable up to one week). These are engineering defaults, not measured broker throughput. Exact broker symbol and full specification are captured; conservative identity changes create new streams. Account-specific provenance and contract equivalence still need real verification. No authenticated protocol parity, heartbeats, automatic reconnect or token refresh yet; restart the same command after disconnect. cTrader may omit fields that the conservative parser requires; resolve against actual SDK responses before qualification.

Example after obtaining authorization (Linux/POSIX):
```bash
python -m pip install websocket-client
python r93/pepperstone_history.py --root local_data --symbol XAUUSD --start-ms 1795780800000 --end-ms 1795781400000
```
Confirm exact symbol in account inventory. Prompt for secrets locally. Repeat for XAGUSD. Do not send secrets to GitHub or chat. A 120-day bulk request must follow successful authenticated sample and session-calendar/retention validation. Dukascopy JForex probe remains at R90/R91; a completeness-aware JForex paging adapter has not been built. Generic binary format can support that venue when implemented.

## Tests executed locally

- R93 StoreTests: 17/17 PASS.
- R93 ProviderTests: 7/7 PASS.
- R92: 18/18 PASS.
- R91: 13/13 PASS.

Total 55/55 synthetic/mock unit tests, no historical profitability or authenticated data results. The committed Python blob hashes must match the locally tested files.

## Next

Dukascopy history adapter; independent session/calendar coverage audit; tick-to-M1/M5/M15/H1/H4/D1 candles and stale-side treatment; immutable raw provider-response archival; then authenticated sample and 120-day metals acquisition. Only after data qualification replay the R88 Timestral trend-warning + deterministic Fibonacci strategy; Forex and stocks remain subsequent stages. $100 virtual balance per venue and existing risk limits unchanged.
