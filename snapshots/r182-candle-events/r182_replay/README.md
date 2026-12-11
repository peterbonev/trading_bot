# R182-ALICE-H — causal offline tick and decision export

Parent: fa8a4c61b5e6a97c509ebaa65f78c8791df13727 (R182G).
No prior source modules modified. Eight imported production source files match
GitHub blob hashes (R178 core and strategy, R180 indicators, gate and fixture,
R182C boundary, R182E transport, R182G scorer). Node 22.16.0 and Python 3.13.5.
Run from repository root:

    node --test r182_replay/replay.test.mjs r182_sol/sol_boundary.test.mjs r182_inference/transport.test.mjs
    (cd r182_qualification && python3 -m unittest -v test_score.py)

47/47 JavaScript and 15/15 Python tests passed: 19 new and 43 prior tests.
The prior 97 tests are carried forward, not rerun here. Node 24 remains the
target. No external API or broker requests, orders, ProductOS, GitHub Actions,
new scheduler or HyperROOT changes. Actual Sol qualification is HOLD.

## Local scan and frozen artifacts

An operator must obtain and normalize authentic broker ticks separately. The
adapter does not implement cTrader authentication or data download. A single
normalized JSONL file contains one symbol's exact source timestamp in Unix ms
and decimal bid/ask strings, with canonical key order and no whitespace, e.g.

    {"at":1735689600000,"bid":"1.100000000","ask":"1.100010000"}

Do not invent ticks, interpolate gaps or discard same-millisecond ticks to
make a real feed pass. The current schema rejects duplicate timestamps and
out-of-order ticks, requires strictly increasing milliseconds, and does not
represent a broker sequence number or receipt time. Preserve original data
and document any normalization separately. This restrictive schema must be
adapted to broker sequencing before production use.

Create a config JSON with exactly source (SYNTHETIC or ICM_DEMO_CLAIMED),
symbol (EUR/USD, GBP/USD or XAU/USD), start and end (UTC Unix ms, 120 days
apart, M15 aligned start), instrument, account, virtualEquity. Instrument
contains exactly symbol, minQty, stepQty, maxQty, usdPerPriceUnit,
marginUsdPerQty, roundTripFeeUsdPerQty (numeric); account contains currency
(USD), equity, usableMargin (numeric). Use independently verified contract
specifications and frozen account assumptions. Never put credentials in the
config. Earlier warmup ticks may precede start. No ticks after end.

    node r182_replay/scan.mjs config.json ticks.jsonl new_output_dir

Output: cohort.json (R182G rows), evidence.json (separate past-only model
projection and normalized prefix digest), audit.json (raw byte SHA-256,
configuration, exact and missing boundary counts, exclusions), COMPLETE.json
(marker only, not a qualification certificate). Output directory must be new.
An incomplete output directory is HOLD. Files are not a durable journal or
signed custody record. Keep the raw file and all exports independently sealed.

M1 is [start,end), finalized on the next observed tick, with observed coverage
within two seconds of boundaries and no internal/source-timestamp gap over
2 seconds. Missing minutes are not manufactured; R180 aggregates only complete
higher intervals, retaining its original indicator behavior across gaps. The
final unclosed minute is never emitted. Entry requires an actual quote at the
exact M15 boundary. Missing boundary counts include closed-market times and
uncovered intervals, not a verified trading-session calendar. Stop/target are
rounded to 9 decimal places for the scorer and the independent risk gate is
rerun; contract quantities and fees must round-trip exactly. These are frozen
counterfactual plans, not trades. Sol-contract incompatibility does not remove
an otherwise eligible R180 candidate. Broker-labeled evidence is HOLD and
cannot call the existing synthetic-only Sol request contract.

Scan each of the three symbols separately. Concatenate cohort arrays and
separately concatenate evidence arrays, preserving each symbol's ordering.
Use one source type, common evaluation window and independent custody; freeze
with R182G score.py freeze before decisions. The manifest covers cohort bytes,
not the raw files or evidence sidecar; seal these independently and retain the
rawSha256 values from each scan. The model process receives only the frozen
past-only request projection, never raw history containing future ticks or
outcome files. These are operator responsibilities, not an OS sandbox.

## Journal reconciliation and outcome pass (library APIs)

Use reconcile({manifestId,cohort,evidence,journals,receipts}) from decisions.mjs
with trusted immutable, quiescent MOCK journal directories and saved response
receipts {id,at,response}. It returns bundle (R182G decisions.json format) and
separate audit. Only validated OK receipts can produce a verdict. Failed or
unresolved reservations, missing or invalid receipts and unattempted cases
remain HOLD. All attempted reservations count toward costs. No duplicates
across journals, unknown IDs, orphan receipts or broker-labeled attempts.
Existing journal records do not contain response verdicts or event times;
receipts and timestamps need independent custody. No automatic receipt capture
or cryptographic proof of model provenance. A missing receipt is an explicit
blocker, not evidence of a valid verdict. This stage accepts MOCK journals only.

After decisions are sealed, call verifiedOutcomeBundle(manifestId,cohort,sources)
from outcomes.mjs. sources maps each of the three symbols to {input,rawSha256}
using the frozen scan audit. Returns the R182G outcomes.json structure. It
requires exact entry and 15-minute horizon quotes and no gap over two seconds;
missing paths or changed source bytes fail the whole export. No dropping
candidates based on their outcomes. Bounded offline export (1 million path
quotes per symbol, scorer file ceiling 128 MiB). The lower-level outcomeBundle
and collectPaths are test helpers without file-digest binding. The operator
must independently verify manifest, cohort, evidence and source digest binding.

## Actual compatibility results and limitations

Three engineered streams (one long EUR/USD, one short GBP/USD, one XAU/USD
broker-source-label rejection test), each 968401 ticks and 32280 complete M1
candles, produce one eligible R180 candidate each. All three are artificial
EUR-like waveforms, not genuine FX/metals data, broker contracts or a completed
120-day evaluation. Each covers 2153 of 11519 exact M15 boundary slots; 9366
remain uncovered. One subsequent synthetic tick was used to verify that an
already exported candidate and prefix cannot change. Tests also use separate
artificial constant outcome paths and one real local mock HTTP reservation.
Actual R182G Python CLI freeze/score accepts the exported schema and correctly
fails an all-HOLD experiment; no accuracy or profitability claim follows.

Strict quote cadence and exact timestamps may severely reduce real coverage.
The adapter is separate from the Node-RED service, and broker identity,
contracts, source provenance and real Sol responses remain unverified. No
latency-aware execution, latest-quote veto replay, shared margin or M1
protective exits are implemented in this stage. No genuine 120-day market
cohort is available here. Next R182H2: local authenticated broker export,
source sequencing and session-aware quality, then causal latency-aware
portfolio replay before actual model qualification. HyperROOT final pass only.
