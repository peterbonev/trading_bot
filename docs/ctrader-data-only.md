# cTrader Open API data-only adapter

Status: `PROTOCOL COMPONENT PASS / REAL ACCOUNT AUTHORIZATION REQUIRED`.

## Protocol basis and authority boundary

Official references:

- https://help.ctrader.com/open-api/
- https://help.ctrader.com/open-api/account-authentication/
- https://help.ctrader.com/open-api/messages/
- https://help.ctrader.com/open-api/symbol-data/
- https://help.ctrader.com/open-api/model-messages/

The adapter uses the official JSON WebSocket protocol on the demo endpoint and
keeps the production engine C11-native. It supports only:

- `CTRADER_DATA_ONLY`: authorized market-data retrieval and read-only live
  subscriptions;
- `CTRADER_SHADOW`: the same read-only data path feeding a hypothetical
  decision service.

`CTRADER_DEMO` and `CTRADER_LIVE` are disabled in this module and raise at
client construction. The command allowlist contains no order, cancellation,
position, margin or account-modification message. The view-only OAuth scope is
verified as `SCOPE_VIEW`/`permissionScope=0` before the session becomes ready.

## Implemented data-only behavior

`training/ctrader_readonly_collector.py` now provides:

- application authentication, access-token account discovery, account
  authentication and symbol metadata/discovery;
- official message IDs for historical ticks (2145/2146), historical trendbars
  (2137/2138), spot subscription (2127/2128), live trendbar subscription
  (2135/2136), spot events (2131) and heartbeat (51);
- historical tick windows limited to one week, with recursive disjoint
  subdivision on `hasMore` and no duplicate interval;
- 250 ms minimum spacing between historical requests (4 req/s, below the
  official 5 req/s maximum), with a bounded request budget;
- official relative-price scaling by 100000 and broker-specific digits;
- live spot subscription before live trendbar subscription, with timestamp
  subscription enabled;
- bounded asynchronous message routing with `clientMsgId` correlation,
  independent unsolicited spot/trendbar queuing, out-of-order response storage,
  heartbeat/error/rate-limit handling, duplicate/unknown response rejection,
  bounded pending and event queues, and reconnect handoff of pending requests
  plus queued events;
- partial spot events: bid-only/ask-only values preserve the absent side as
  `None`; no simultaneous BBO or spread is fabricated;
- heartbeat transmission when idle for ten seconds and periodic polling;
- reconnection that authenticates a new session and resubscribes to the prior
  spot and live-trendbar periods;
- deterministic resume state for historical collection: pending requests,
  accepted pages and the active attempt are persisted atomically, completed
  captures remove private resume state, and an interrupted request is retried
  without incrementing the budget again or duplicating an accepted page.
- immutable campaign provenance: `training/ctrader_campaign_manifest.py`
  verifies each reviewed capture with `ctrader_capture_review.verify`, verifies
  optional separately stored `TBQSEQ01` normalized streams and their sidecars,
  binds each entry to exact review/raw-artifact/stream SHA-256 hashes, preserves
  an independent stream identity per broker/account-alias/instrument/symbol ID,
  rejects overlapping conflicting windows, deduplicates only byte-identical
  captures, and retains every stream separately. It never emits numeric account
  IDs, never combines different broker/account streams into an executable
  spread, and marks the result `CTRADER_CAMPAIGN_COMPONENT_PASS_DIAGNOSTIC_ONLY`
  with all execution/training/production flags false.

The existing quote-state reconstructor remains the causal layer for combining
independent sides under a frozen freshness policy; cTrader events do not clear
that requirement.

## Tests

The combined data-only contract suite runs:

```sh
cd training
PYTHONPATH=. python3 -m unittest -v ctrader_data_only_test \
  ctrader_readonly_collector_test ctrader_historical_sides_test \
  ctrader_quote_state_test ctrader_local_plan_test ctrader_capture_review_test
```

Executed result: **46/46 tests PASS**, covering authority modes/order rejection,
authentication scope, historical completeness and subdivision, partial live
quotes, live trendbar decoding, heartbeat, asynchronous demultiplexing,
out-of-order and duplicate replies, rate-limit recovery, reconnect/resubscription with pending requests, durable
resume without duplicate pages, quote-state causality, deterministic capture
review and campaign-manifest provenance/duplicate/overlap rejection.

The separate offline M11 demo lifecycle mock is documented in
[ctrader-demo-mock.md](ctrader-demo-mock.md). It never shares this read-only
connection or message allowlist and does not qualify actual account
connectivity or demo order execution.

## Authorization blocker

No account-specific demo authorization or OAuth credentials were supplied, so
no real cTrader WebSocket connection, account metadata retrieval or historical
download was attempted. Checked environment variables
`CTRADER_ACCOUNT_ID`, `CTRADER_CLIENT_ID`, `CTRADER_CLIENT_SECRET`,
`CTRADER_ACCESS_TOKEN`, `CTRADER_BROKER_TITLE`, `CTRADER_SYMBOL_ID`,
`CTRADER_WIRE_SYMBOL` and `CTRADER_DIGITS` are all absent. Actual connectivity
remains **AUTHORIZATION REQUIRED**; the data-only protocol code is qualified
only with official-message fixtures and cannot submit orders.
