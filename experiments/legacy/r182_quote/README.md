# R182-ALICE-F — bounded latest-quote revalidation

Parent: 1483bfa9f3de720046fee56c713c644598f1e28c (R182E).
All R178–R182E source is unchanged. The new synthetic-only coordinator is
separate from the R182D reference implementation. Run from repository root:

    node --test r182_sol/sol_boundary.test.mjs r182_evidence/coordinator.test.mjs r182_inference/transport.test.mjs r182_quote/coordinator.test.mjs

Compatibility run: Node 22.16.0, 60/60 PASS (18 new, 42 prior).
The five imported R178/R180 dependencies and previous R182 modules were
recovered from GitHub or mounted handoff archives and their Git blob hashes
verified against the committed versions. Node 24 qualification remains HOLD.
The 65 earlier runtime/FIX/OAuth/supervision tests were not rerun here.

## Policy (experimental EUR/USD fixture only)

- Quote age and inter-quote source-timestamp gap each <= 2000 ms.
- Both bid and ask must remain inside a fixed original drift envelope:
  min(10% of original entry-to-stop distance, 0.5 basis points of original mid).
- Positive spread <= min(1.5 times original spread, 0.5 bps of original mid).
- Both bid and ask inside frozen M1/H1 Bollinger Bands.
- The conservative exit-side price must retain all original H4/H1/M15
  directional Fibonacci tiers; stop and target remain valid and unchanged.
- Every accepted tick during inference is checked; the first violation latches
  a veto even after recovery. No price chase, tick suppression or auto-retry.
- New completed bars, malformed quote, duplicate/non-increasing timestamps,
  stop, clock rollback or original 15-second evidence expiry block advice.
- After response, independently rerun the original deterministic gate,
  geometry and riskPlan using the latest executable quote. Cap quantity,
  margin and dollar risk by the original plan. REDUCE still halves the equity
  risk-budget ceiling, not necessarily quantity, and cannot increase exposure.

These thresholds are engineering assumptions, not optimized or verified
against real IC Markets spreads, timing or market regimes. In particular,
strict timestamps may reject legitimate same-millisecond ticks and the drift
and spread gates may materially reduce coverage. Qualify source sequencing,
receipt-time freshness, broker quote provenance and realistic spreads before
adapting this policy to live/demo market feeds. Strict checking of received
quotes does not prove that no market updates were missed.

## Verified test scenarios

Both directional fixtures process 32,280 M1 candles. Each receives 100
in-envelope quote updates at 20 ms synthetic spacing before one mock response.
The executable entry moves 0.000002 against the original entry; original
stop/target retained; exposure recalculated under original risk and margin.
Also tested: favorable price, cumulative drift, transient spread/drift veto,
M1 band and Fibonacci breaches, stale/gapped ticks, new bar, malformed quote,
kill switch, expiry, REJECT/REDUCE, minimum-size failure, duplicate request,
concurrency, boundary immutability and two real loopback HTTP requests through
R182E journal (one accepted hypothetical plan, one veto). Both retain the full
40960000 nanodollar reservation (mock only), one call per candidate, no retry.

No broker access, paid inference, real Sol response, Node-RED service changes,
OpenAlice installation, GitHub Actions, scheduler or HyperROOT changes.
Plans are unqualified hypothetical outputs; no orders or positions are opened.
Existing R182E budgets remain per-journal estimates, not provider billing caps.

## Next

R182-ALICE-G: qualify the actual model using a separately approved bounded
batch and a locally authenticated operator environment. Verify actual model
access, response identity, costs and independent held-out directional/strategy
metrics; no broker orders. Keep the 85% directional target and profitability
qualification separate from these synthetic engineering checks. IC Markets demo
authentication remains HOLD. HyperROOT stays the final pass.
