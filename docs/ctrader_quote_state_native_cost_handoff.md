# A4.13A.169A.12h.8e.7q.6e — quote state and native cost components

DEV only; no acquisition, authorization, orders, NN fitting or changes to
production architecture. Prior 7q.6d cTrader component suite 20/20 is a
predecessor result, not rerun here.

## New components

training/ctrader_quote_state.py: input is source-correlated normalized
(timestamp_ms, bid_or_None, ask_or_None), integer 1e-5 prices, reviewed
minute-aligned disjoint half-open sessions, explicit freshness and gap
limits <=60000ms. observed_bbo mode requires both prices on every event;
independent_sides mode requires exactly one side. Equal timestamps rejected
in either mode; no cross-session carry. Requires coverage of every scheduled
minute, head/tail and interior gaps, freshness before/after update and
non-crossed state. Retains each side timestamp. tbq_bytes emits TBQSEQ01
header plus little-endian uint64 ordinal/ms and binary64 bid/ask. Returned
diagnostics grant no execution or admission authority. The caller must
independently bind the observation mode and original evidence; no API
authentication, capture-review bridge, live subscription or durable
artifact publishing added. In-memory component, not a bulk streaming
implementation. 101 H1 is a synthetic test, not a minimum enforced by
this component or a real corpus claim.

experiments/a4_forecast/native_fill_cost.{h,c}: isolated C11 modeled
linear-contract settlement. Validates contiguous quote ordinals, nondecreasing
timestamps, side prices/quantity, exact fill anchor ordinal+timestamp,
adverse-only modeled fill price, complete matching supplied funding schedule,
and rejects funding at fill timestamps. Signed funding, entry and exit
commission and gross/net currency + entry-notional bps. Does not read
TBQSEQ01 or sidecar directly, certify the funding schedule, bind receipt
hashes, implement partial fills/liquidation, prove actual fills or replace
native four-arm settlement. Conservative price rule is not a full limit
order model. Binary64 inputs/outputs and long double intermediate arithmetic
are not exact decimal currency rounding; independent Decimal parity needed.
The component scans all quotes per call; optimize only after integration.
No changes to existing independent broker admission or model gates.

## Executed tests

    cd training
    python3 -m unittest -v ctrader_quote_state_test

10/10 passed; synthetic 6060 observations over 101 full H1.
From experiments/a4_forecast:

    cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic native_fill_cost.c native_fill_cost_test.c -lm -o /tmp/native_fill_test
    /tmp/native_fill_test
    cc -std=c11 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer native_fill_cost.c native_fill_cost_test.c -lm -o /tmp/native_fill_san
    /tmp/native_fill_san

10 scenarios passed in optimized and sanitizer runs (same scenarios, not
20 distinct). Source/test Git blob hashes checked against exact local copies:
0921ae9a0c9cc64a42cd05e67685e121203d8615 ctrader_quote_state.py
fc4f3aa88401ddcf4de967e7f6cbe94a8f6fd2da ctrader_quote_state_test.py
eec3d049210921bb5462ca5e95f9e4c55a7883f7 native_fill_cost.h
3478d175d5060f4ae40ef90c893846a28e175c41 native_fill_cost.c
969f8cfb46c056052c1e04e7d702a59b82791cf4 native_fill_cost_test.c

Full checkout still blocked by GitHub DNS. No full CTest or repository
integration run. No actual historical BBO, funding or broker identity
verified. No demo execution or position reconciliation implemented.

Next 7q.6f: bind reviewed cTrader capture/spot-event evidence to normalized
observation mode; emit pinned native stream + provenance sidecar and run
native M1/H1/ratio parity. Propagate actual native exit ordinal from replay
through immutable receipt and bind quote-size evidence and cost inputs;
compare native net results with independent Decimal calculations, then
reconcile four arms. Retain independent venue/feed identities and purged
splits; no training until real corpus is independently admitted. P1 demo
position reconciliation offline first, no orders without separate approval.

Checkpoint: CTRADER_STATE_COMPONENT_PASS — TBQ_WRITER_COMPONENT_PASS —
NATIVE_FILL_COST_COMPONENT_PASS — SYNTHETIC_20_NEW_PASS —
CAPTURE_BRIDGE_HOLD — NATIVE_READER_PARITY_HOLD — NATIVE_RECEIPT_INTEGRATION_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD — DEMO_HOLD —
PRODUCTION_HOLD.
