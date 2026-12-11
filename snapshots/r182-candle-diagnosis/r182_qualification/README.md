# R182-ALICE-G — frozen cohort Sol qualification screen

Parent: 4f8b9ea3f3d8330505bf9dc9ca4084e8f602e546 (R182F).
Python 3.13.5, standard library only. Run from repository root:

    cd r182_qualification
    python3 -m unittest -v test_score.py

15/15 new tests passed. The previous 125 results are carried forward, not
rerun. No external API, broker calls, paid inference, ProductOS, GitHub Actions,
new scheduler or HyperROOT changes. Earlier trading modules are unchanged.

## Independent screen, not trading qualification

Sol is a secondary filter of pre-existing deterministic directions, not an
independent directional forecaster. Freeze the complete pre-inference cohort
of eligible R180 signals, with deterministic entry geometry and both original
and REDUCE quantities, BEFORE obtaining any Sol decisions. Freeze a 120-day
UTC window with independently held-out broker evidence; preserve the manifest
and raw cohort digest in independent custody. Keep outcome data inaccessible
to the model and seal all decisions before scoring. The CLI verifies binding
and file completeness but cannot prove when inputs were created, broker
provenance, correct R180 generation, journal authenticity, or the absence of
selection bias. A synthetic source or a caller's broker-source claim never
qualifies a model. No real inference was performed in this stage.

The proposed engineering screen uses the existing 85% directional target,
plus at least 30 accepted signals and 50% coverage per symbol, positive
net per symbol, positive incremental total net versus deterministic baseline,
and an overall Wilson 95% lower bound >= 85%. These additional thresholds
are provisional. The Wilson statistic is descriptive until independence is
established; serial/cross-symbol correlation needs block-based analysis.
A cost-adjusted positive 15-minute move is counted correct; zero is incorrect.
Candidate windows do not overlap within each symbol. All cohort members must
have decisions and complete outcome paths, including HOLD/REJECT. The CLI
requires a 120-day manifest interval but cannot prove coverage throughout it.

For both arms use the same ORIGINAL entry quote (long ask, short bid), first
observed executable stop/target exit or liquidation at 15 minutes. A gap over
2 seconds invalidates the path rather than inventing a fill. Include round-trip
fees and charge the entire journal reservation for every attempted inference,
including HOLD/REJECT. REDUCE uses the frozen independent reduced quantity.
Model decisions cannot specify a direction, size, SL or TP. These are paired
counterfactual sums, not a balance curve or portfolio return. The common
original entry is an optimistic latency assumption for the gated arm. The
screen does not simulate R182F tick vetoes before delayed entry, M1 protective
exit, partial fills, market impact, order slippage beyond the sampled quote,
shared margin, compounding or overlapping exposures across symbols.
Real qualification requires causal replay with those mechanisms, verified
contract specifications, decision/usage export from the real model and journal,
and independent verification of coverage, data and experiment integrity.

## File contract

All timestamps are UTC Unix milliseconds. All monetary/price/quantity inputs
are decimal strings (except integer nanodollar reservations). Use the actual
R182 candidate digest as `id` and independent deterministic quantities.

`cohort.json`: array of rows with exactly `id`, `symbol`, `at`, `direction`
(+1/-1), `bid`, `ask`, `stop`, `target`, `qty`, `reduce_qty`, `multiplier`,
`fee_per_qty` (USD round-trip fee per unit). Multiplier is USD per price-unit
change per quantity unit. No account credentials or model input secrets.

Freeze with a pre-agreed start and end (120 days apart):

    python3 score.py freeze cohort.json START_MS END_MS ICM_DEMO_CLAIMED manifest.json

For synthetic tests use SYNTHETIC. The CLI prints the canonical manifest ID
and refuses to overwrite an existing manifest. Retain the original bytes of
cohort.json. `decisions.json` and `outcomes.json` each have `manifest_id` and
`rows`. Decision rows have exactly `id`, `model`, `decision`, `at`, `attempted`,
`reserved_nano_usd`. APPROVE/REDUCE/REJECT require an attempt and a decision
within 15 seconds of the original candidate. Unattempted HOLD costs zero.
Every attempted row must record at least 40,960,000 nanodollars ($0.04096), or
more if the verified journal requires it. This is a conservative reservation
estimate from R182E, not provider billing. Outcome rows have `id`, `quotes`.
Quotes have `at`, `bid`, `ask`, from exact candidate entry to exact 15-minute
horizon, strictly increasing with gaps <= 2 seconds. Do not interpolate absent
quotes, discard problematic candidates, or adjust the cohort after seeing results.

    python3 score.py score manifest.json cohort.json decisions.json outcomes.json

The synthetic test has 180 intentionally constructed cases (90 accepted), with
perfect artificial decisions and a favorable price pattern. It exists to test
arithmetic, not to infer performance or represent actual 120-day market data.
At the previous $0.04096 reservation rate, 180 attempts would require $7.3728
of reservations and at least two separately approved batches under the 100-call
journal cap. No actual spend or batch approval is implied. Use separate
verified journals under an operator-approved overall budget. Do not bypass
an exhausted or stopped journal.

## Status and next gate

R182G offline scoring PASS; actual model qualification HOLD. Local broker
access for IC Markets demo, authentic held-out 120-day tick data, broker
specifications, real Sol inference and latest-quote/M1/portfolio replay are
still outstanding. Current Python module intentionally cannot mark a model
qualified or authorize any order, even when every metric passes. Next R182H:
implement the causal broker evidence and decision export adapter locally;
verify cohort custody, journal reconciliation and realistic latency-aware replay
before any separately authorized inference experiment. No GitHub Actions.
HyperROOT remains the final pass.
