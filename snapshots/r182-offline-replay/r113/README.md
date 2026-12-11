# R113 — actual broker qualification (BLOCKED_ENVIRONMENT)
Base main ca944e9bebd4343d938c104e1ca1ffc443d68d84. No trading code or prior gates changed. R112 reported 12/12 independent fixture tests (22/22 R111–R112); R112 integration exercised M1/M5 only. No fixture result is actual broker evidence.

## Executed preflight
Current sandbox Linux x86_64; MetaTrader5 Python package absent; wine/wine64/wineserver absent. DNS getaddrinfo failed for github.com, download.mql5.com, www.dukascopy.com and pepperstone.com. HTTPS HEAD probes to download.mql5.com and pepperstone.com failed resolution (curl 6); www.dukascopy.com resolution timed out (curl 28). GitHub connector read access worked independently of local networking. No terminal login attempted; broker authentication is NOT_TESTED, not rejected. No credentials handled, no account created, no market data downloaded, no orders, no GitHub Actions. Official SDK Windows x64 wheels: https://pypi.org/project/MetaTrader5/ ; terminal IPC: https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py ; historical ticks: https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py . Native terminal on network-connected Windows x64 is the proposed operational host; Wine is not qualified.

## Resume operational work, not new synthetic infrastructure
1. On a network-connected Windows x64 machine with dedicated broker MT5 terminals, no EAs and algorithmic trading disabled, install the official MetaTrader5 package in a private virtual environment. Use the existing demo account's MT5 investor password, exact numeric login and exact server; never use portal/JForex/cTrader passwords as substitutes. R105 requires account.trade_allowed false. Do not store credentials in repo, arguments or output. Keep terminal profiles and output private under restricted ACLs.
2. From the checkout run, separately, with actual terminal paths and fresh private output directories:
```powershell
py -m pip install MetaTrader5
py -m r105.mt5_capture --broker dukascopy --terminal "C:\private\dukascopy\terminal64.exe" --output "C:\private\dukascopy-sample"
py -m r105.mt5_capture --broker pepperstone --terminal "C:\private\pepperstone\terminal64.exe" --output "C:\private\pepperstone-sample"
```
Existing R105 sample is XAUUSD/XAGUSD, 2026-11-27 12:00–12:10 UTC. Verify exact native symbol mapping, account/server and DEMO mode. Record printed manifest digests separately. Capture failures retain distinct error status; do not infer market closure from empty or failed requests.
3. Securely transfer the private sample to POSIX host. For each broker separately use existing R105 import, R106 audit and R107 candle diagnostics (see their READMEs), with capture-specific dataset and independently retained digest:
```bash
python -m r105.import_mt5 --source /private/dukascopy-sample --root local_data --manifest-sha MANIFEST_SHA
python -m r106.audit --root local_data --venue dukascopy_mt5_demo --dataset DATASET_ID --manifest-sha MANIFEST_SHA
python -m r107.candles --root local_data --venue dukascopy_mt5_demo --dataset DATASET_ID --manifest-sha MANIFEST_SHA --output /private/dukascopy-diagnostic.json
```
Repeat with pepperstone_mt5_demo and separate dataset/output. If R105/R106 rejects actual zero/crossed/unsupported records, retain native evidence privately; investigate before bulk capture, not silently filter. The short sample cannot qualify all higher frames or 120-day coverage.
4. Independently review broker-specific UTC mapping over the complete horizon (including DST), session calendar, exact symbol and account terms. R109 requires a real independently reviewed clock artifact and separate pin. Do not generate or self-certify fictitious evidence. R109 README documents exact private binding key and terminal command.
5. Collect R109 hourly pages for each of four broker/instrument combinations over frozen [2026-07-31, 2026-11-28) UTC, excluding any separately required warmup. Expected 2880 windows per stream, 11520 total; counts do not establish completeness. Run R108 coverage, R110 freeze, R111 candles and R112 independent audit with separately retained pins, per stream. Verify all six frames (M1/M5/M15/H1/H4/D1); expected aligned row counts per full grid 172800/34560/11520/2880/720/120. These are expected diagnostic grid counts, not observed tick availability. Report open/closed/unknown, missing/empty/degraded, freshness policy and longest gaps per stream. No cross-broker pooling. R112 currently shares transport/classification dependencies and does not independently prove source authenticity.
6. Only after separate data and execution qualification, consider the proposed Timestral + technical/Fibonacci/Bollinger research replay and broker-specific $100 simulation, with actual spread, commission, margin, swap, minimum lot and slippage assumptions. No production admission from R112/R113.

R113 state: BLOCKED_ENVIRONMENT; real demo authentication NOT_TESTED for both; real tick history NOT_TESTED; independent real candle qualification NOT_TESTED; strategy_admission HOLD; market_coverage_verified false. No new fixture tests run and cumulative prior test count unchanged. Operational runbook is a handoff, not evidence that the broker was reached.
