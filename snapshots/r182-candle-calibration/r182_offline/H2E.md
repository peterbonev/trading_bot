# R182-ALICE-H2E — offline journal bridge and Node 24 validation

Parent: 5a09cb516760fcae3eba8cbcbf1187705c9b9e7c (H2B–D).
Status: PASS_SYNTHETIC_OFFLINE / HOLD_HISTORICAL_REPLAY_AND_QUALIFICATION.
Existing source modules unchanged. All new code operates on frozen synthetic
manifests and read-only legacy MOCK journal snapshots. No external API or broker
login, paid inference, real orders, ProductOS or GitHub Actions.

## Reproduction

Run on Linux from repository root with Node 24.11.1 (local Playwright-bundled
Node executable was used; no runtime installation). Three separate runs passed:

    node --test r182_source/quality.test.mjs r182_offline/replay.test.mjs r182_offline/compare.test.mjs r182_offline/risk.test.mjs
    node --test r182_offline/m1.integration.test.mjs
    node --test r182_offline/journal_bridge.test.mjs

25 prior + 1 bidirectional raw M1 integration + 11 journal/CLI tests = 37/37.
This does not rerun every historical R178–R182 or Python test. Prior source
checksums matched. Restored unchanged dependency Git blob hashes:

- r182_sol/sol_boundary.mjs: cea1fb271dc71e14c1698183a80461f43b7b202b
- r182_inference/transport.mjs: 76f32f5c39bb25ce82cc0b9f04c3279d6cb1a3d5
- r182_replay/decisions.mjs: c36d5c031d6b970c89349ca42e295b987d3eecaf

## Journal bridge handoff

    node r182_offline/journal_cli.mjs prepare manifest.json binding.json

Freeze the binding before mock attempts. It binds the R182H2 manifest ID, new
candidate ID, source prefix, ordinal, source and receipt times, and the original
R182C model-request ID. Only pass the single candidate's request.body to the
legacy local MOCK transport; do not expose future candidates or outcomes.
Incompatible projections remain HOLD and cannot reserve an inference attempt.

After stopping the mock writer, seal each private journal snapshot and saved
response receipt. Provide seals.json with exactly journals, receipts,
receiptsSha256. Each journal row is {dir,sha256,bindingId}; dir is absolute,
sha256 is the raw journal.jsonl byte digest. Each receipt is
{id,legacyId,bindingId,at,response}; at is the recorded simulated receipt-clock
millisecond. receiptsSha256 is SHA-256 of UTF-8 JSON.stringify(receipts), not the
pretty-printed seals file. Keep all original artifacts independently under
operator custody. The bridge cannot prove an operator seal is authentic or
that a legacy journal was originally created for this manifest; its old format
does not include the new ID. Do not retrospectively rebind unrelated journals.

    node r182_offline/journal_cli.mjs reconcile manifest.json binding.json seals.json new-output-dir
    node r182_offline/cli.mjs compare manifest.json files.json new-output-dir/bundle.json report.json 0

The output directory must be new. Verify COMPLETE.json bundle and audit hashes
before consuming the bundle. This is a file-completion marker, not a crash-durable
transaction or a signature. Legacy request and response validation and original
reservation accounting are reused unchanged. Missing, stale, invalid and
pre-candidate-receipt responses produce HOLD; failed/unresolved attempts retain
full reservation cost. The bridge rejects orphan/duplicate attempts and receipts,
active locks, paid mode, changed seals, and noncanonical or torn journal records.
A real localhost MOCK HTTP request (one call) produced REDUCE and a 40960000
nanodollar reservation; the result was consumed by the portfolio replay. No
external provider was called and the amount is a mock reservation, not spending.

## Raw M1 exit integration

Two complete engineered raw streams (968851 records per symbol; XAU/USD only
two dummy ticks) were replayed in two separate portfolio scenarios. Long EUR/USD
and short GBP/USD each entered 600 units using $24 margin, held through ten
minutes of flat quotes, then exited on the completed M1 adverse-band signal at
source C+660000 ms (receipt C+660010 ms). Long entry 1.116156278, exit 1.116076278,
stop 1.1160705464252438; short entry 1.083843722, exit 1.083923722, stop
1.083929453574756. Each hypothetical loss was $0.051 including fixture fee.
Neither stop nor horizon was hit first. Raw data is synthetic, not a market
backtest or evidence of realized broker execution.

## Remaining offline gate

A complete authentic 120-day tick history for EUR/USD, GBP/USD and XAU/USD was
not located in the accessible mounted/project/library files or repository search.
No broker export or external download was attempted. H2A can audit claimed
broker sources but H2B–E intentionally admit SYNTHETIC only; a historical-only
execution adapter must preserve native source labels, explicitly model any
unobserved receipt delay, and never misrepresent it as measured latency.
The 120-day real-data replay and source/contract/session provenance remain HOLD.
Financing, realistic slippage and actual Sol identity/costs remain unqualified;
real model and broker access are deferred. HyperROOT final pass only. No changes
made to main, existing R180 policy, margin or risk thresholds.
