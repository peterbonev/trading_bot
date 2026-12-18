# A4.13A.169A.12h.8e.7q.2–7q.4 — external feed offline handoff

Branch: dev. Main is not promoted.

## Reproducible component test

From the repository root:

```sh
cd training
python3 -m unittest -v external_research_feeds_test external_offline_qualification_test
```

Six new tests passed using local copies with Git blob hashes matching dev:
- external_research_feeds.py c98c7ec75e5462c661c0915d0986cccb4d45cd8c
- binance_offline_qualification.py 59ad5964224a575c5fefbc329681c9bd14b51f10
- bigdata_vintages.py 6dc5706a8f098c2fb6d499725ba7735d5dba0abc
- external_offline_qualification_test.py 410eea9d76453dd8d0127fff43d80a63b1025a6b

Full checkout/C11 integration not tested in this environment (GitHub DNS failure).
No historical market-data acquisition, paid research calls, training, or orders.

## Binance

Plugin is public read-only. Use exchange information for contract identity, book ticker for observed current quotes, funding-rate history for settlement records, and trading schedule for recent session metadata. The rolling trading schedule is not a historical calendar. Historical local archives must be independently authenticated; no actual archive coverage is asserted.

Candidate priority XAUUSDT, XAGUSDT; other allowed metals XPTUSDT, XPDUSDT, COPPERUSDT. Do not alias any of these to USD OTC products.

Use archive_rows() only on fully consumed, checksum-pinned local bookTicker ZIPs. The reader rejects out-of-order rows; it does not repair or sort them. The file name is a scope hint, not proof of actual archive provenance. Each archive must have its dates, instrument and upstream authenticated independently. Event time is not network arrival time.

coverage() is a timestamp diagnostic, not native H1 parity. It currently accepts hour-aligned session bounds only; it checks intra-hour gaps rather than cross-hour continuity. It does not certify price authenticity, inter-archive update ordering, executable size, or full M1 coverage. Require independently reviewed full-session calendars, 120-day minimum corpus, native M1/H1/ratio parity and purged splits before admission. Missing or partial sessions must never be treated as open by default.

settled_cost() is a Decimal diagnostic for a constant-size linear position with two actual fills, explicit fee rates, and a complete independently supplied funding schedule. It does not model liquidation, partial fills, tier changes, latency, collateral conversion or margin requirements. No assumption of zero funding or fees. Funding exactly at fill time needs ordering evidence; hold otherwise. No execution adapter added.

## Bigdata

Capture actual structured economic-calendar exports using capture(), supplying actual capture time, source identity and request ID. Preserve original payload, hash, and predecessor. Keep trusted head externally. Do not reconstruct point-in-time knowledge by backdating a modern export. The current schema handles US, euro area and GB only; mixed/unsupported scopes must be rejected or split by explicit user-side filters. An empty or omitted event set does not establish calendar coverage; check provider truncation and entitlement independently. Rescheduled releases and provider stable event identity remain unresolved. Hashes establish content integrity, not origin or trusted clock. Storage is exclusive-create, not a fully crash-durable log.

history() selects snapshots strictly prior to the decision. event_context() exposes counts and unit-tagged surprises for research only; no ABI changes or automatic trade decisions.

## Next stages

7q.5: causal, purged event-stratified economic diagnostics with matched controls and no event-label leakage.
7q.6: independent Binance contract/session/cost/admission adapter and native quote-stream parity.
7q.7: per-venue NN training (local only, after independently verified corpus gate).
Separate future native execution adapter: local authenticated demo API, risk guards, reconciliation, SL/TP, no live authorization.

Checkpoint: BINANCE_BBO_COMPONENT_PASS — BINANCE_COST_COMPONENT_PASS — BIGDATA_VINTAGE_COMPONENT_PASS — FULL_NATIVE_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.
