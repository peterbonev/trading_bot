# A4.13A.169A.12h.8e.7q.6d — local cTrader history integration

Branch dev only. No account authorized or network history requested in development.
This is acquisition tooling, not the production C11/Rust execution engine.

## Implemented

- ctrader_readonly_collector.py: demo JSON WebSocket TLS transport, view-only
  OAuth permission check, broker account and symbol metadata checks, explicit
  read-only message allowlist, response ID/type matching, historical rate pacing
  (minimum 250 ms between request starts), bounded request count, recursive
  disjoint interval subdivision on hasMore, normalized JSON capture receipts
  and final side audit. No order command or trading-token acceptance.
- ctrader_capture_review.py: reconstruct original request tree, verify page
  correlation identifiers and local account, chronological local timestamps,
  full artifact roster, recompute side diagnostic and hash each capture artifact.
  Does not authenticate original network bytes or the source clock.
- ctrader_local_plan.py: default offline preflight; explicit --acquire required
  for local connection. Demo only. Check independently pinned plan, reviewed
  calendar and identity evidence, minimum expected 101 H1, max 366-day window,
  historical dates and minimum request budget before opening network session.

## Local operator handoff

Install websocket-client locally and use a registered cTrader application.
Authorize scope=accounts (view-only). Set CTRADER_ACCOUNT_ID,
CTRADER_CLIENT_ID, CTRADER_CLIENT_SECRET, CTRADER_ACCESS_TOKEN in a secure
local environment. Do not send secrets to chat or commit them to Git.

Plan JSON schema TBCTRADERLOCALPLAN01: environment=demo, terms_reviewed=true,
broker (reviewed legal/source identity), account_alias (local pseudonym),
symbol (EURUSD/GBPUSD/XAUUSD/XAGUSD), symbol_id, digits (0..5),
broker_title and wire_symbol (exact strings returned by broker),
start_ms,end_ms (UTC hour-aligned), budget (1..20000), calendar,
calendar_evidence, identity_evidence (each {path,sha256} relative to plan).
Calendar JSON schema: identity,start,end,sessions, with UTC minute bounds
and sorted disjoint open intervals; touching intervals should be merged.
Evidence and calendar contents must be independently reviewed; current
symbol metadata is not proof of historical session coverage.

Default offline preflight:
```sh
python3 training/ctrader_local_plan.py --plan /local/plan.json --trusted-sha256 REVIEWED_PLAN_SHA256
```
Only on local machine, after operator review, add --acquire --output
/local/new-capture-directory. Capture files contain local account IDs and
market data; protect them. Application secrets and token authorization
responses are not written by the collector. Keep data local and do not
commit captures. Independently retain the returned review artifact hashes.
No training or order authority is conferred by the final report.

## Tests executed

```sh
cd training
python3 -m unittest -v ctrader_local_plan_test ctrader_capture_review_test ctrader_readonly_collector_test ctrader_historical_sides_test
```

20/20 passed in local component environment (14 new, 6 prior).
The new source/test files were copied byte-for-byte into dev and blob hashes
were confirmed against local tested files:
- ctrader_readonly_collector.py aa295f9a80fabeec61aeb8bf0668b24d03dec0d6
- ctrader_readonly_collector_test.py b18c9e91083cb3caaa6270c197596e122c297824
- ctrader_capture_review.py dfc3c6a0193df2385d33d35e6161fd85b83e3953
- ctrader_capture_review_test.py 9a44b3d512872dd37e6c19ca7f949a071f104f46
- ctrader_local_plan.py 700a378ae29e2ef500c66eea3dd456e664b6f612
- ctrader_local_plan_test.py ac8f82249442fd95789107068a19bee87a373a85
Prior side decoder matched dev as well. Mock transport only; no actual
WebSocket/TLS/auth/account API tested. Full checkout blocked by GitHub DNS.

## Limitations and next stages

The prototype uses strict JSON field representation and treats unexpected
events/errors as session failure, no background heartbeat, reconnect,
OAuth exchange/refresh or automatic retry. Eight-second request deadline.
Broker short title and wire symbol are not independent legal identity
authentication. The plan review and capture review rely on caller's
external trusted pins; a coherent forged capture is not excluded.
Capture output is exclusive-create, file-fsynced but not a fully crash-durable
transaction, with normalized JSON rather than byte-exact wire capture.
Memory use scales with tick count; production-scale collection needs streamed
or bounded page processing and explicit total byte limits. Current historical
side audit does not prove executable BBO. No actual historical coverage,
broker authorization, account scope or regional access verified.

Next 7q.6e: qualify live-observed simultaneous BBO versus independent side
updates, conservative timestamp/freshness model, persistent local evidence,
and native corpus stream parity. Then Binance native fill-ordinal/size/funding
replay and independent admission; Bigdata event study remains separate.
cTrader Store Assistant remains public software research only.
No paid Bigdata calls, no Binance data download, no NN fitting, no orders.

Checkpoint: CTRADER_VIEW_COLLECTOR_COMPONENT_PASS — CAPTURE_REVIEW_COMPONENT_PASS —
PREFLIGHT_COMPONENT_PASS — SYNTHETIC_20_PASS — REAL_AUTH_HOLD — BBO_HOLD —
NATIVE_INTEGRATION_HOLD — ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD —
ECONOMIC_HOLD — PRODUCTION_HOLD.
