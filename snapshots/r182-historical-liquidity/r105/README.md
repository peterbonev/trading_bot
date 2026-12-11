# R105 — first MT5 data-only integration

Official Python integration: https://www.mql5.com/en/docs/python_metatrader5/
Account modes: https://www.mql5.com/en/docs/constants/environment_state/accountinformation
Ticks and UTC: https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py
Tick fields/flags: https://www.mql5.com/en/docs/constants/structures/mqltick
Dukascopy MT5 demo: https://www.dukascopy.com/europe/english/cfd/open-demo-account/
Pepperstone demo: https://pepperstone.com/en-eu/ways-to-trade/demo-accounts/

Capture a single ten-minute sample [2026-11-27 12:00,12:10 UTC) for each metal on each broker using an existing or newly operator-created MT5 demo account, not JForex or cTrader credentials. Dedicated Windows x64 terminal, no expert advisers; disable algorithmic trading in terminal. Investor password required and account.trade_allowed must explicitly be false. Broker company label checked by substring, exact account login/server and DEMO mode checked before and after each request. No orders; no auto account creation. Password is process-local input; the terminal itself may retain login or logs, keep its profile private. Private output outside the checkout, Windows ACLs configured by operator (mode 0700 not a Windows ACL). Exact symbol overrides available for broker suffixes; verify currency fields and non-custom symbol. Capture:
```powershell
py -m pip install MetaTrader5
py -m r105.mt5_capture --broker dukascopy --terminal "C:\path\terminal64.exe" --output "C:\private\dukascopy-sample"
```
Repeat for pepperstone, exact terminal and fresh directory. Manifest is written only after both responses are captured; record its printed SHA256 separately. No historical completeness claim. A terminal capture is not data qualification: quote rows can contain absent or crossed sides, checked by the next step. Native eight fields retained as JSON with round-trip float strings, including tick flags, last, volume and volume_real. Same-ms order retained. Boundary second retained raw, filtered on import. Do not equate trade volume with bid/ask volume. No resume, bulk acquisition, independent watchdog or historical retention proof in this stage. No password/account number in generated files; server and account terms private.

On private POSIX machine, transfer files securely and use the separately recorded manifest digest:
```bash
python -m r105.import_mt5 --source /private/dukascopy-sample --root local_data --manifest-sha EXPECTED_SHA256
```
Importer is implemented, not yet exercised against actual R93 store in this turn. Distinct venue names and random acquisition dataset IDs; R93 pair receipts are MT5-specific, not JForex receipts. Paired rows are snapshots, not proof both quote sides updated, and native flags must remain available for subsequent freshness/sequence handling. Page(False) represents stored terminal response, not historical completeness. R95/R96/R98 remain unchanged and do not admit MT5 datasets. No strategy replay until MT5 receipt, freshness and coverage gates integrated.

Actual tests: python -m unittest -q r105.test_mt5: 13/13 PASS in 0.027s, using mocked Dukascopy terminal and native row decoder; py_compile PASS. Pepperstone success path, Windows package, actual POSIX ingest, real broker authentication and data not tested. No MetaTrader5 installed; current runtime Linux. No GitHub Actions. No new accounts created. HOLD.
