# R182-ALICE-H2B–D — offline causal portfolio research

Status: PASS_SYNTHETIC_ENGINEERING / HOLD_TRADING_QUALIFICATION.
Parent: c1a918186f9ce615cf9ddaa37e903736c2b62192 (R182H2A).

The original R178, R180 and R182H modules are not modified. New code accepts only
SYNTHETIC sources, never opens real or demo positions, never invokes a model and
has no network, scheduler, broker authentication or order interface.

## Local workflow

Requires Node.js 22.16.0 (tested compatibility); Node 24 target remains untested.
From the repository root:

    node --test r182_source/quality.test.mjs r182_offline/replay.test.mjs r182_offline/compare.test.mjs r182_offline/risk.test.mjs

The new CLI takes strict canonical H2A JSONL tick files (see r182_source/README.md).
Provide a JSON config with exactly sources, instruments, account, virtualEquity.
The sources object maps EUR/USD, GBP/USD, XAU/USD to the H2A source configs;
all share a 120-day envelope, source SYNTHETIC and maxGapMs=2000. Sessions may
cover smaller artificial intervals. The instruments object maps each symbol to
its R178 contract fields (symbol, minQty, stepQty, maxQty, usdPerPriceUnit,
marginUsdPerQty, roundTripFeeUsdPerQty). Account has currency USD, equity,
usableMargin. All contract values must be independently verified before any
future qualification. A files JSON maps these three symbols to JSONL file paths.

    node r182_offline/cli.mjs freeze config.json files.json manifest.json
    node r182_offline/cli.mjs compare manifest.json files.json mock-decisions.json report.json 0

The last argument is additional simulated entry delay in milliseconds. Output
files must not already exist. The mock decision JSON has exactly manifestId and
rows. Every frozen candidate has exactly one row with id, at (receipt-clock
milliseconds), verdict (APPROVE, REDUCE, REJECT, HOLD), reservedNanoUsd. A mock
attempt reserves at least 40960000 nanodollars; an unattempted HOLD may cost zero.
No external receipt or payment is represented by these synthetic values.
The deterministic arm has no inference delay or inference reservation; both
arms use the same execution delay, quote validation, risk and exit rules.

## Policy decisions and safeguards

- Source ordinals preserve same-ms quote order. Causal half-open M1 bars include
  all quotes within the minute and are emitted only after the next observed
  quote; missing or cross-session bars are not fabricated. R180 aggregates them.
- First observed quote at an exact M15 boundary is bound to the candidate,
  including source prefix digest, completed evidence, ordinal and original risk
  plan. Candidate and full-source audit digests are checked on each replay.
- Outcome paths retain ordinals, include every update through the first quote
  at the exact 15-minute horizon and reject missing horizons or quote gaps.
  This is a new schema; it does not rewrite the R182G1 scorer or R182H journal.
- Merge by receipt time; ties use fixed EUR/USD, GBP/USD, XAU/USD priority, then
  native source order. No entry on the decision's receipt timestamp. Revalidate
  every intervening quote and latch a veto on any violation; no price chase,
  retries or after-the-fact entry. Inference TTL is 15 seconds from original
  source evidence; quote freshness/gap limit is 2 seconds. Original levels,
  quantity, margin and risk caps cannot be increased.
- Portfolio equity includes marked executable-side PnL and estimated fees.
  Shared entry limits are 25% of capped equity for margin and 0.25% for aggregate
  planned stop risk. REDUCE halves the per-candidate risk budget. No cross-symbol
  hedge or second position in the same symbol. These are conservative research
  choices, not verified IC Markets contract or margin requirements. Costs of
  mock inference are deducted separately from realized trading PnL, not margin.
- Stop/target use observed bid for longs, ask for shorts. M1 adverse-band exit
  uses a completed R180 M1 indicator; gap/unavailable M1 causes hypothetical
  exit at the first observed quote and a blocker. Horizon exits and unresolved
  positions are explicit. There is no guarantee of fill at stop/target price.
- Paired metrics distinguish directional horizon correctness from realized
  simulated trades. 85% directional accuracy, 85% Wilson lower 95% bound,
  30 accepted per symbol, 50% coverage and positive incremental/total net
  gates remain necessary research thresholds. All reports remain HOLD.

## Local validation, Node 22.16.0

25/25 tests passed in three runs (21 + 2 + 2); includes 13 H2A tests.
Three-symbol engineered fixture: 2,906,556 unique input quote records (968,852
per symbol), three frozen candidates, 452 records per exact outcome path. All
quote prices, timestamps, contract values and mock decisions are artificial.
First mock arm: EUR/USD long 600 units, margin $24, observed stop loss $0.129;
GBP/USD blocked by shared margin and XAU/USD blocked by drift. Second mock arm:
EUR/USD rejected, GBP/USD short 600 units, target profit $0.111; mock reserved
inference $0.12288 in each arm. These two arms are both MOCK_GATED, not the
no-inference baseline. Both net results are negative after mock reservations.
Separate one-candidate paired baseline test: baseline net $0.111, mock-gated
net $0.07004, difference -$0.04096. One successful direction has Wilson lower
bound only 20.65%; sample and coverage gates block qualification. M1 long and
short exits were tested at the exit-decision helper, not a complete raw-quote
M1-exit trade scenario. REDUCE and shared risk caps tested in both directions.

## Remaining limitations / HOLD

Real-market sources, clock synchronization, broker contract and calendar
provenance, actual fills, financing and slippage, cross-symbol receipt tie
order, real model responses and costs remain unqualified. A 120-day envelope
with short engineered sessions is NOT a complete 120-day broker backtest.
The source audit is integrity evidence, not provenance or signature verification.
The 1-million path-quote limit is per symbol; input is streamed but outcomes
are retained in memory. An R182E/H journal-to-new-ID receipt adapter, Node 24
qualification, comprehensive non-synthetic 120-day replay and live/demo
integration are still required. The fixture labels are not instrument-specific
market behavior (XAU/USD uses an artificial EUR-like price waveform). No actual
orders, broker login, paid inference, ProductOS or GitHub Actions were used.
Do not treat this synthetic engine as a production trader.
