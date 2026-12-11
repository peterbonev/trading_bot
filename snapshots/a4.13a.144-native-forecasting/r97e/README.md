# R97E — controlled comparative replay
Research-only; no broker or order interfaces. The reconstructed R97D candidate ledger is shared unchanged by three independent one-position-at-a-time arms: technical (unit weight), availability control (same availability and regime restrictions as R88, but ignores weakening/reversal predictions), oracle (R88 restrictions and weights). The third arm isolates availability/regime selection effects from warning effects; it is an engineering control, not a new trading strategy.

Use the latest warning at or before **signal time**, not simulated fill time. R88 freshness horizon 4 hours. Same-origin warning availability assumes instantaneous inference at H1 close; real latency is unmeasured. No new candidate, SL, TP, exit, or direction from the oracle. One open position per instrument per arm, release strictly after previous exit. Tie order is fill time, distance from level, strategy name, candidate ID; no future outcome in sorting. Attribution decomposes removed positions, newly admitted positions due to differing occupancy, and weights of common positions. Reports aggregate and per-sleeve metrics, decision reasons and warning time. Weighted basis points use equal unit notional, fractional exposure for weakening; not compounded account return, mark-to-market drawdown or currency P/L. Profit factor null when no losses. No candidates is not a pass.

CLI compares precomputed R97D/R97A outputs using externally pinned artifact hashes, exact shared dataset identity and candle/calendar/review hashes, matching admission decisions, and the declared pinned model hash. Recompute gross/net returns from quote prices and check candidate lifecycle and warning chronology. HOLD for either upstream HOLD or unresolved candidates. Pins ensure byte identity, not authenticity; comparison trusts upstream review and model provenance. R97A uses its provisional EMA/ATR proxy (different initial ATR convention from R97C), not recovered R83. Availability control includes regime conflicts. Raw tick lineage, actual model invocation and real historical execution are unverified. No independent future reversal labels here.

CLI:
`python r97e/comparison.py --shadow local_data/shadow.json --shadow-sha EXPECTED_SHADOW_SHA --oracle local_data/oracle.json --oracle-sha EXPECTED_ORACLE_SHA --output local_data/comparison.json`

## Executed locally
R97E 17/17; R97D 19/19; R97C 14/14; R97B 17/17; R97A 10/10; R88 37/37. Total 114 synthetic checks, targeted regression only. Five deliberately constructed candidate fixture, additional cost 5 bps:
- technical: 5 accepted, weight 5, +25 weighted net bps
- availability control: 4 accepted, weight 4, +10 weighted net bps
- oracle: 3 accepted, weight 2.5, +37.5 weighted net bps
- availability effect -15 bps, warning effect +27.5 bps (remove loss +35, halve winner -7.5), total +12.5 bps.
These are manufactured outcomes for arithmetic verification, not market performance. Other cases include stale/future warnings, correction retention, occupancy displacement, tie ordering independent of outcome, invalid digests/returns/lifecycle, empty and unresolved ledgers. No actual Timestral weights loaded, authenticated data or measured profits. No GitHub Actions, credentials or orders.

Next R98A: offline $100 risk and margin simulator with actual contract sizes/costs required for qualification; bounded reverse Martingale based on settled causal evidence, no forecast-first R85 logic. Before genuine profitability qualification: recover or requalify R83 baseline, unify indicator conventions and independently label reversals, authenticate both demo feeds and collect reviewed 120-day metals histories. No live authorization.
