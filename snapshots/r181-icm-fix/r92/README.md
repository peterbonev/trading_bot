# R92 — synchronized broker quote diagnostics

Status: offline research only. No account connection, no orders, no new historical data. Existing R91 Pepperstone probe requires OAuth-approved application plus accounts-scope token; JForex SDK build/authentication outstanding. Remote MCP not connected. Do not copy secrets into Git. No GitHub Actions.

The cTrader historical tick message encodes newest-first absolute first timestamp followed by cumulative signed deltas; relative prices use scale 100000 and symbol digits. References:
- https://help.ctrader.com/open-api/messages/#protooagettickdatares
- https://help.ctrader.com/open-api/symbol-data/#attain-historical-tick-data
- https://community.ctrader.com/forum/connect-api-support/32156/ (signed-delta example and accumulation clarification).

R92 reads R90/R91 data-only probe outputs for XAUUSD/XAGUSD, preserves each side's chronology, checks window and prices, samples only quotes known by each observation time, rejects missing/stale/crossed snapshots. Equal-timestamp side order follows the wire; the combined snapshot is not a microstructure event sequence or fill model. Quote volumes are validated on the JForex side, not compared to exchange volume. Source hashes are diagnostics, not authenticated provenance. The R91 export does not retain hasMore or independent per-side page manifests. Dukascopy file identity relies on operator selection. Same symbol names do not prove contract equivalence. Therefore all results remain explicitly unqualified.

## Tests executed locally
- cd r92 && python -m unittest -v: 18/18 PASS (synthetic).
- End-to-end CLI with temporary synthetic JSON and CSV: matched 2/2; source hashes 2; qualified false; PASS.
- Existing R91 probe: 13/13 mock tests PASS.
- No real tick or execution/profitability evidence.

Initial diagnostic sampling defaults: 1000 ms grid and maximum side age of 1000 ms, configurable; not validated production thresholds. Compare sensitivity to sampling and stale-side limits after authentic data is acquired.

## Example (after running the real R90 and R91 probes)
The example window is 2026-11-27 12:00–12:10 UTC.
Run from the root, replacing paths with actual files:
```bash
python r92/tick_validation.py --dukascopy XAUUSD-probe.csv --pepperstone pepperstone_sample.json --symbol XAUUSD --start-ms 1795780800000 --end-ms 1795781400000 --output gold-diagnostic.json
```
Check UTC timestamp arguments independently. Repeat for XAGUSD. Output records matched coverage, missing/stale/crossed counts, spread quantiles, signed and absolute midpoint deviation quantiles. It does not infer manipulation or place orders.

Next: authenticate both demos; collect a common 10-minute sample; verify instrument units and request provenance; extend to paginated complete history with immutable manifests and trading-calendar gap audit (>=120 days); build independent broker candle ledgers and replay R88. Metals first, then Forex and stocks. Keep $100 virtual balance per broker and risk limits. No live trading qualification.
