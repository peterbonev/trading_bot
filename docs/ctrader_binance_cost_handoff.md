# A4.13A.169A.12h.8e.7q.6c — cTrader side diagnostics and Binance cost receipts

## Provider roles

- cTrader Store Assistant: public software research, not a broker account, price
  feed, installation or execution interface. Published vendor performance is
  not a training target. No store product was purchased or installed.
- cTrader Open API: separately authorized broker-specific history and eventual
  demo execution. Keep broker, environment and symbol ID in identity.
- Binance plugin: read-only discovery and research; local archived full BBO
  with native parity and independent cost qualification.
- Bigdata plugin: point-in-time macro vintage and frozen matched-control study
  already implemented in bigdata_vintages.py and macro_volatility_study.py.
  No macro input is added to the existing native NN ABI in this stage.

## cTrader

ctrader_historical_sides.py accepts local normalized request/response pairs.
Use scope() with reviewed broker/entity, environment, local account alias,
symbol ID and digits; requests() creates inclusive one-week-bounded request
windows for each side. It is not a network request sender. Local transport
must correlate each response to the actual request and authorized account.
For hasMore=true subdivide and re-request disjoint inclusive intervals; never
use a truncated page as full coverage. A one-ms truncated interval is HOLD.
Decode assumes newest-first negative cumulative timestamp deltas; confirm
with real captures. The documented price scale is 100000; this component
rejects digits >5 and prices inconsistent with declared digits rather than
rounding them. Actual BID and ASK OHLC are computed separately in integer
price units. Every minute of a fully open H1 must contain an observation
on each side and at least 101 paired hours are required. No cross-side quote
order or simultaneous BBO is inferred. No 120-day training admission is
claimed. Account IDs remain local; diagnostic hashes omit account identifier.
The caller must authenticate source, symbol metadata, time boundaries,
request correlation and complete sessions. A complete response is not proof
of complete upstream tick generation. Equal timestamps preserve reversed
response order, which needs real provider verification for OHLC ties.

References: https://help.ctrader.com/open-api/symbol-data/
https://help.ctrader.com/open-api/messages/

## Binance

binance_cost_receipts.py matches a pre-pinned corpus report and sidecar to
candidate and four-arm result bindings, requires explicit quantity and cost
policy, checks exact entry ordinal and unique exit time, verifies visible
size and uses Decimal linear USDT settlement including commission and signed
funding. Funding coverage must be reviewed through the candidate deadline.
No same-time funding/fill ordering assumptions. Output is diagnostic only;
native receipt bytes, segment and candidate generation must be independently
verified by the native receipt assembler/reviewer. The module does not
validate the entire native lifecycle or reconstruct fill ordering beyond
the unique exit timestamp. It recomputes quote-based net costs, does not
certify native settlement net_bps or replace it for training. It is not a
fill simulator, margin/liquidation model, or live adapter. Funding coverage
review and fee review are attestations, not independently verified evidence.

## Executed component checks

Six cTrader tests passed with exact local copies of both files:
- ctrader_historical_sides.py 987011ebfdcc6f0c32c853cbcacc9f1db9410b9e
- ctrader_historical_sides_test.py 58cf05ff673a7fe9ca47876cb54dcd512112f2f6

Five Binance cost tests passed with exact copies of the new module and tests:
- binance_cost_receipts.py 97fa6e3d78d087da226d963a5a181eaf94d31adf
- binance_cost_receipts_test.py b6397570eabb2d788ec0842d12e07c925caba039
The Binance test environment used exact extracted helper functions/constants
from three predecessor modules, not a full checkout. Thus 11/11 new component
tests passed, not full repository or native integration. Synthetic cTrader
fixture: 6120 BID and 6120 ASK observations, 102 complete paired H1 periods.
Full suite rerun locally:
```sh
cd training
python3 -m unittest -v ctrader_historical_sides_test binance_cost_receipts_test
```

## Next

- Local authenticated cTrader data collector, request/response receipts and
  separate broker-specific session calendars. Demo/read-only first.
- Qualify actual cTrader full BBO capture or explicitly reviewed state
  reconstruction with ambiguity/freshness checks. Do not equate side OHLC
  with observed BBO.
- Native Binance fill ordinal, quantity and funding-aware four-arm execution
  and independent admission; no substitution of diagnostic P&L for labels.
- Reconcile native settlement and cost receipts and feed accepted results
  into the existing Bigdata matched-control study. Preserve separate venue
  weights and frozen architecture. No fitting until corpus gate passes.

No real history acquired, no paid Bigdata query, no trades, no NN fitting.
Checkpoint: CTRADER_SIDE_COMPONENT_PASS — BINANCE_COST_COMPONENT_PASS —
NATIVE_INTEGRATION_HOLD — DATA_HOLD — ADMISSION_HOLD — TRAINING_HOLD —
ECONOMIC_HOLD — PRODUCTION_HOLD.
