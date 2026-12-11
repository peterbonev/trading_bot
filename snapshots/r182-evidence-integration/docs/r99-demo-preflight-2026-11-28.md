# R99 — actual two-broker demo preflight, 2026-11-28

Requested: test the existing strategy against Pepperstone and Dukascopy demo accounts, metals first. Research-only shadow execution; no orders sent.

## Actual attempts
- Local Python socket.getaddrinfo for demo.ctraderapi.com:5036 and platform.dukascopy.com:443: both failed with EAI_AGAIN (-3), temporary failure in name resolution. Additional DNS failures for openapi.ctrader.com, www.dukascopy.com, datafeed.dukascopy.com, api.github.com. This establishes local connectivity failure, not a broker outage.
- Firecrawl hosted Python reachability probe rejected before execution: insufficient credits. No hosted TLS result.
- Plugin directory search did not return a dedicated Pepperstone/Dukascopy connection.
- Local java present; Maven absent; websocket and numpy present; onnxruntime absent. No ONNX model or broker history files in /mnt/data.
- R98F existing local source checked against GitHub blob IDs frozen.py efb690943befe8cd9bf6cbc328075df3b4e17ddf, run.py 39f7f3c4a99eb377b0f5ede2b0d0b5778c1fc309, test_frozen.py 56178c9dad96a23fce03645bcae95c8c72fcfddd. Executed python -m unittest -q r98f.test_frozen: 26 tests in 0.042s, OK. Not a real strategy or broker test.
- Authenticated sessions: 0/2. Acquired account-specific datasets: 0/4. Orders: 0. Profitability: NOT_MEASURED. Production: HOLD.

## Next actual test, on a connected private runtime
1. Pepperstone cTrader approved app + view-only OAuth token; select explicit demo account, exact metals symbols. Run existing r93/pepperstone_history.py for each symbol with --root local_data --start-ms 1795780800000 --end-ms 1795781400000 --span-ms 600000. Never put secrets in repo or chat. Official docs https://help.ctrader.com/open-api/account-authentication/ and https://help.ctrader.com/open-api/proxies-endpoints/.
2. Dukascopy: official JForex SDK Maven project, compile existing r94/DukascopyHistory.java, export same sample, import with r94/dukascopy_import.py per README. Verify demo account, pair receipt and actual contract identity. SDK https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/download-jforex-sdk/.
3. Both sample windows: 2026-11-27 12:00–12:10 UTC. Verify feed, exact symbols, lot size/step, applicable leverage, commission, financing, margin closeout, market calendar and history retention before bulk acquisition.
4. Proposed frozen 120-calendar-day window [2026-07-31 00:00 UTC, 2026-11-28 00:00 UTC) = [1785456000000,1795824000000). Four venue/instrument datasets: gold and silver for each broker. Include separate warm-up if necessary; R96 gate and actual available history may block. Do not equate public reference feed with authenticated demo feed.
5. Freeze R95/R96 evidence and R98F side pins; execute R97 actual CPU Timestral ONNX with verified weights and measured latency, then R98F. Compare technical/availability/oracle arms with same history and independently reviewed costs. $100 research account per instrument per arm (not yet a shared $100 multi-instrument portfolio), 0.25% planned trade risk, 50% initial margin ceiling. No orders; no assumed returns. Mixed-side ambiguous trading batches may HOLD. No full R98F end-to-end execution yet.
6. Only after real data acquisition and replay report completed trades, net P&L, maximum MTM drawdown, margin calls, stop-outs, rejected trades, oracle contribution and coverage separately per broker/instrument. Do not select profitable parameters on the evaluation data.

No GitHub Actions, credentials or market data committed. No additional synthetic strategy stage required before resolving external access.
