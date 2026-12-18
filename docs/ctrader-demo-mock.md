# cTrader demo lifecycle adapter (offline mock qualification)

Status: `OFFLINE MOCK LIFECYCLE COMPONENT PASS / ACTUAL DEMO EXECUTION — AUTHORIZATION REQUIRED`.

## Authority boundary

`training/ctrader_demo_adapter.py` is an isolated mock lifecycle component. It
accepts only an injected `MockCTraderDemoTransport` whose environment is
`MOCK_CTRADER_DEMO`, whose `network_access` and `is_live` attributes are
`False`, and whose broker/account identity is present. The transport and
adapter contain no socket, URL, OAuth flow, credential loader or live endpoint.
Every result and report keeps `order_authorized=false`,
`execution_qualified=false`, `source_authenticated=false` and
`production_qualified=false`.

Account-specific demo metadata is still required for each order, cancel,
protection, close or reconcile operation. The authorization record is
deep-copied at construction, pinned, and rechecked on every call, so caller
mutation cannot widen exposure, margin, quantity, operations or instruments.
`training/demo_authorization.py` accepts the supported Forex/metals universe
`EURUSD`, `XAUUSD`, `GBPUSD`, `XAGUSD`; an instrument still has to be listed in
the explicit authorization and present in the mock broker contract map.

## Official protocol basis

Message IDs and enum values were checked against the official cTrader Open API
documentation:

- https://help.ctrader.com/open-api/messages/
- https://help.ctrader.com/open-api/model-messages/
- https://help.ctrader.com/open-api/common-model-messages/

The mock uses the official payload names and identifiers:

- `ProtoOANewOrderReq` 2106, `ProtoOACancelOrderReq` 2108,
  `ProtoOAAmendPositionSLTPReq` 2110, `ProtoOAClosePositionReq` 2111,
  `ProtoOAReconcileReq` 2124, `ProtoOAReconcileRes` 2125,
  `ProtoOAExecutionEvent` 2126, `ProtoOAErrorRes` 2142, `ProtoHeartbeatEvent`
  51 and `ProtoErrorRes` 50.
- `ProtoOAOrderType.MARKET=1`; `ProtoOATradeSide.BUY=1`, `SELL=2`;
  `ProtoOAOrderStatus` values 1-5; `ProtoOADealStatus` values 2-7;
  `ProtoOAExecutionType` values 2-8 and `ORDER_PARTIAL_FILL=11`;
  `ProtoOAPositionStatus.POSITION_STATUS_OPEN=1`.

The official schema states that absolute `stopLoss`/`takeProfit` fields are
not supported on a `MARKET` `ProtoOANewOrderReq`. The adapter therefore sends
market entries without those fields and immediately addresses mandatory
protection through `ProtoOAAmendPositionSLTPReq` after the position exists.
The mock broker rejects a market request carrying absolute SL/TP so the
contract cannot silently regress.

## Implemented lifecycle

- Contract profiles (`DemoContract`) assert symbol/wire identity, symbol ID,
  digits, tick alignment, volume bounds/step, base units per lot, maximum
  leverage and minimum stop distance. Prices are validated before transport
  and on acknowledgement.
- `submit_order` validates a mandatory SL/TP target, long/short geometry,
  minimum stop distance, leverage and bounded exposure/margin/quantity. It
  journals an `INTENT` before sending, prevents duplicate or conflicting
  `clientOrderId` reuse, and sends a `MARKET` order with no absolute SL/TP.
- On `ORDER_ACCEPTED`, `ORDER_FILLED` (3) or `ORDER_PARTIAL_FILL` (11), the
  adapter validates order/deal identity, account ID, symbol/volume/side,
  execution status and duplicate deal IDs. Partial fills update weighted entry
  state; `DEAL_PARTIALLY_FILLED` cannot complete an order and a full execution
  must complete it.
- After the first fill, the adapter records a `PROTECTION_INTENT`, sends
  `ProtoOAAmendPositionSLTPReq`, and marks the position `protection_pending`.
  Until the broker returns a matching `ORDER_REPLACED` confirmation, new
  entries return `FROZEN / PROTECTION_PENDING`; an unprotected position also
  blocks entries. Protection levels can never widen risk; an acknowledgement
  that does not match the requested target fails closed.
- A stale/reordered protection acknowledgement whose volume is not greater
  than current local volume is accepted only when position identity, symbol,
  side and target protection still match. Broker reconciliation requires exact
  position volume, symbol, side, open status and protection state.
- Rejections, cancellations, disconnect/unknown acknowledgements, duplicate
  and conflicting fills/closes, repeated reconciliation snapshots, malformed
  envelopes, account mismatch and unexpected execution transitions fail
  closed. Unknown order state or reconciliation mismatch freezes new entries
  until a successful reconciliation.
- Kill switch, three-consecutive-loss stop and unresolved-order guards block
  new entries. Authorized reducing-only operations remain available while
  frozen. Operator review resume requires a non-empty confirmation, no
  unresolved orders, a successful reconciliation and every open position
  protected; only a confirmation hash is journaled.
- `close_position` supports full and partial closes and records exact
  commission/swap inputs, gross/net settlement, position deal identity and
  consecutive-loss state. Duplicate close reports are idempotent; conflicting
  duplicates fail closed.

## Durable lifecycle journal

`DurableLifecycleLog` is an append-only fsynced JSONL hash chain. The first
record is a scope header binding schema, environment, broker, account alias
and a SHA-256 identity pin over the mock account ID plus contract metadata; no
OAuth token, client secret, authorization object or credential scope is
written. Replay rejects oversized or torn records, altered hashes, broken
predecessor chains, duplicate scope records and scope mismatches.

Appends take an exclusive `flock`, verify the file size matches the adapter's
known chain length, write a single record and fsync. A second stale writer
fails with `concurrent journal modification` before sending any broker
message. Restart reconstructs orders, fills, positions, protection state,
settlements, freeze reasons and consecutive losses; a crash between a fill and
protection intent recovers as `PROTECTION_REQUIRED`, and a pending protection
recovers as `PROTECTION_PENDING`. A restarted adapter with any replayed open
position or unresolved order sets `restart_reconcile_required` and refuses new
entries with `RECONCILIATION_REQUIRED` until a successful
`ProtoOAReconcileRes` confirms broker truth.

## Executed qualification

Command:

```sh
PYTHONPATH=training /home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python \
  -m unittest -v ctrader_demo_adapter_test m11_mock_lifecycle_test
```

Result: **21/21 tests PASS** (18 cTrader mock lifecycle tests and 3 existing
M11 mock lifecycle tests). The 18 new tests cover:

- immutable authorization and strict mock/network boundary;
- valid and malformed market payloads, contract/tick/volume/leverage checks;
- separate mandatory protection attachment and protection-pending entry freeze;
- protection acknowledgement mismatch, reordered acknowledgement and restart
  recovery after disconnect during protection;
- partial/full fills, duplicate and conflicting fills, duplicate and
  conflicting closes, cancellation and settlement;
- disconnect during send, fill while unknown, reconnect/reconciliation,
  missing/extra/duplicate broker state and malformed account messages;
- silent acknowledgement, heartbeat, bounded `receive(max_messages)`,
  rate-limit/protocol errors and recovery;
- short and XAU/USD orders, exposure/margin/quantity limits and idempotent
  client order IDs;
- kill switch, reducing-only operations, three-consecutive-loss freeze and
  operator review;
- journal scope binding, concurrent stale writer refusal, secret-marker
  absence, torn/corrupt/tampered journal rejection, simulated disk-full write
  failure with fail-closed restart recovery, restart reconciliation gating and
  full restart replay.

The suite is registered as CTest target `ctrader_demo_mock_contracts` and is
part of `scripts/m09_fault_campaign.py` (12/12 modules PASS).

## Limits and non-claims

This is an offline mock component only. It does not prove real cTrader
connectivity, accounting, currency conversion, broker spread/slippage,
commission, execution latency, demo order acceptance or economic performance.
Mock P&L uses the declared contract lot size and quote-currency prices with
commission/swap defaults of zero; no deposit-currency conversion is modeled.
Actual M11 demo execution remains **AUTHORIZATION REQUIRED** until an operator
supplies explicit account-specific authorization and a separate execution
credential boundary.

Reproduce the focused suite:

```sh
PYTHONPATH=training python3 -m unittest -v ctrader_demo_adapter_test
ctest --test-dir build -R '^ctrader_demo_mock_contracts$' --output-on-failure
```
