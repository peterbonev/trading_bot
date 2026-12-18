# A4.13A.169A.12h.8e.7q.6g — native funding-adjusted receipt reconciliation

Dev-only. No market data acquisition, authorization, orders or NN fitting.
No change to the frozen decision architecture or existing label/admission gates.

## Implemented

- experiments/a4_forecast/native_funding_arms.c: C11 four-arm cost adapter
  over the existing native_fill_cost kernel. Rejects fixed-arm amendments,
  impossible amendment count, inconsistent legacy unit cost, invalid native
  fills, insufficient visible quantity and ambiguous funding schedule. All
  four results are copied to the caller only if every arm succeeds.
- training/binance_funding_v2.py: offline adapter consuming immutable parent
  TBQSEQ01, exact decimal liquidity sidecar, rebased segment, raw TBMBREC2,
  report, candidate, policy, funding roster and a locally compiled shared
  library. Requires independently retained exact artifact pins. Verifies
  every parent row and sidecar, strict update ID order, transaction/event
  timestamps, binary64 price parity, byte-exact segment rebase, receipt
  anchors and exact decimal quantity bounds. Decodes the original V2
  receipt with the existing decoder and calls the new native component.
  Independently compares six values per arm with Decimal (absolute 1e-8
  plus relative 1e-12 tolerance). Result is explicitly diagnostic only.

Cost policy fields supplement the previous Binance cost policy with
legacy_round_trip_bps and amendment_bps. These must be independently
reviewed against the actual replay configuration. The explicit assumption
for this adapter is that legacy_round_trip_bps represents replaceable
commission only. If it contains other costs, do not use this adapter
without a separate reviewed decomposition. The existing modeled fill
already includes price stress. New entry/exit commissions replace the old
round-trip commission, while the entry-notional accepted-amendment charge
is preserved once. Funding is signed cash, with no assumed ordering
when a funding event coincides with an entry/exit timestamp.

Candidate includes local_entry_sequence, source_id and instrument_id in
addition to existing quantity, side, entry_ms, deadline_ms, entry_sequence,
stream_sha256, segment_sha256, cost_policy_sha256, manifest_sha256,
replay_config_sha256. The external trusted mapping has exactly parent,
sidecar, segment, receipt, report, candidate, policy, funding and library
SHA256 values. Candidate/policy/funding use canonical sorted compact JSON;
all other artifacts are raw-byte hashes. Trust mapping is supplied by the
reviewer, not newly computed as approval. Do not load an unreviewed shared
library. Use immutable, exclusively owned paths.

## Executed component integration tests

From the checkout:
    cd training
    python3 -m unittest -v binance_funding_v2_test

10/10 passed in the local component environment, including long and short
four-arm results, equal-time exit ordinal discrimination, insufficient exact
Decimal liquidity despite double rounding, missing funding, funding/fill
ties, changed trusted receipt pin, wrong legacy fees, fixed-arm amendment,
parent/segment mismatch and update-ID regression. Native shared library
compiled with cc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror
-ffp-contract=off -shared -fPIC, linking native_fill_cost.c and
native_funding_arms.c with -lm.

The six-quote synthetic fixture generated four long and four short
settlements (48 native/Decimal numerical comparisons). Long net USDT:
fixed 7.378, PC only 15.3296, MBV only 19.7456, combined 25.0692.
Exit anchors are synthetic, NOT outputs of the actual four-arm strategy.
A first test run had an incorrect hand-written PC-only expected value
(15.3276 instead of 15.3296); corrected the test expectation after
independent arithmetic and reran all ten successfully.

Verified new Git blobs against exact local tested files:
ee68084131148a89a5d82ae9e4d5d157aa75c3fd native_funding_arms.c
dcf7a3ea4af21c38b977b745134417fa8361ea38 binance_funding_v2.py
550a86feaae5d90229f8cbc7ae90984442f22d2e binance_funding_v2_test.py
Verified unchanged dependencies:
3478d175d5060f4ae40ef90c893846a28e175c41 native_fill_cost.c
eec3d049210921bb5462ca5e95f9e4c55a7883f7 native_fill_cost.h
3c9a3afb39e1bf52dde964f78920b345ca2a3ce7 native_receipt_v2.py

## Limitations and next stage

Full checkout still blocked by GitHub DNS. No full CTest, actual native
lifecycle V2 writer run, real data, real economic replay, M1/H1/ratio parity
campaign, demo position reconciliation or independent admission performed.
No production build registration: native shared library is currently built
by the test harness. The adapter verifies bound bytes and arithmetic, not
candidate generation, externally reviewed manifest/config contents, calendar
coverage, archive authenticity, real venue fee/funding completeness,
liquidity persistence, partial fills, liquidation or broker fills. Parent
and sidecar are currently in-memory; full-scale corpus processing needs
bounded streaming. Decimal comparison is not an exchange rounding model.
Receipt's original legacy net and new adjusted net are distinct. Do not
reuse existing training objective or bypass independent broker admission.

Next 7q.6h: connect real native lifecycle V2 writer to funding adapter;
pin full config/manifest and cost decomposition; create a distinct
funding-adjusted objective after independent review; bridge cTrader
reconstructed stream into a diagnostic parity campaign without relabeling
it as observed executable BBO or weakening 120-day corpus admission.
Implement offline position reconciliation separately, with no order API
activation. Local independent real-data tests remain mandatory.

Checkpoint: NATIVE_FOUR_ARM_COST_COMPONENT_PASS —
PARENT_LIQUIDITY_BINDING_PASS — DECIMAL_ADJUSTED_COST_PARITY_PASS —
SYNTHETIC_10_PASS — NATIVE_LIFECYCLE_HOLD — CTRADER_PARITY_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_HOLD — PRODUCTION_HOLD.
