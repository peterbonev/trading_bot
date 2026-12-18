# R178-FXCM — read-only demo prototype
Status: OFFLINE_PASS / SDK_HOLD / DEMO_AUTH_HOLD / TRADING_HOLD.

FXCM only; Sol only. No broker order method, no live mode, no JForex, no Timestral, no Luna. No GitHub Actions. This is a new research adapter, not production qualification.

## Run
Node 24. From this directory: `node --test *.test.mjs`.
Official FCLite docs: https://www.fxcm.com/public-docs/fclite/
Install the documented package from the official registry only:
`npm install --registry=https://registry.npmjs.org --@gehtsoft:registry=https://www.myget.org/F/gehtsoft-public/npm/ @gehtsoft/forex-connect-lite-node`
The package registry returned 404 on 2026-12-01; obtain an official supported SDK distribution and pin its version/integrity before use. Do not fetch unofficial credentials or bypass TLS.
Set FXCM_DEMO_USERNAME and FXCM_DEMO_PASSWORD in the project secret manager; do not commit secrets. `node probe.mjs` uses only Demo with the documented host discovery URL. Account identifiers are not printed.
The probe retrieves account balance, equity, currency, usable margin, raw minimum/maximum quantity, base unit and MMR, and quote snapshots. Runtime SDK compatibility is unverified. Account ID and field units need authentication and actual broker validation. Snapshots and receipt-time-only quote events are NOT qualified for trading.
## Modules
core.mjs: quote validation, provisional candle book, reconnect epoch gate, micro-account risk planner, bid/ask shadow exit. Risk plan assumes verified USD contract multiplier, fee and quantity units, limits planned risk to 0.25% and margin to 25% of min(actual equity, virtual USD100). Gap loss can exceed plan. Candle aggregation is provisional; seed only with verified full broker history and qualify timestamp/gap behavior before use.
adapter.mjs: read-only documented API methods for login, status, account, offers and history. No authenticated tests yet. Does not manage subscription negotiation for instruments absent from current offers; reconnect resubscription/reconciliation and source-time mapping not yet qualified. History timestamp/complete candle semantics unverified.
strategy.mjs: experimental confluence gate and Sol-only decision admission interface; no model inference or order calls. Existing R97 indicators must be connected and validated; qualification defaults false.
## Evidence
ProductOS probes: Hosts.jsp 503; demo IAM Swagger 200; demo signup 403; documented npm package 404. No FXCM demo credentials configured. PyPI forexconnect 1.6.43 Linux wheels CPython 3.5–3.7, runtime 3.11. All offline tests use fixtures. No broker prices, fills, P&L or Sol calls generated. Main not modified. No broker execution or deployment.
Next: obtain demo credentials, official SDK, verify session bootstrap, instrument subscription, broker timestamps and account/quantity/margin/commission units; connect R97 indicators; run shadow and then independently qualify Sol against actual demo feed. Keep order submission disabled.
