# R179 — Node-RED orchestration (fixture-only)
Parent: R178 FXCM branch c584848cd219466e174f8ff097bddb71946b61d0.
Node-RED 5.0.10 on Node 24.20.0 installed and actually executed in ProductOS.
HyperROOT is reserved for final pass. Current in-process Maps are transient only;
no authoritative persisted trading state, no live trading, no JForex, Luna or Timestral.

Run locally in this directory:
  npm install --ignore-scripts --no-audit --no-fund
  npm test
Tests launch real Node-RED and the HTTP service on loopback ports 17901/17902,
use generated ephemeral internal token and temporary userDir, then stop both.
No GitHub Actions, no broker credentials or OpenAI calls.
Node-RED editor disabled in supplied settings; context is volatile memory only.
For manual isolated fixture execution, set R179_INTERNAL_TOKEN to a random secret
of at least 32 characters and R179_FIXTURE=1; launch node service.mjs and
node_modules/.bin/node-red --userDir . --settings settings.cjs in separate terminals.
Default R179_FIXTURE=0 leaves admission disabled. Do not expose HTTP ports publicly.

Flow: POST /candidate (ID only) -> authorization/schema -> claim once ->
evaluate server-owned fixture decision -> independent risk admission -> response.
Caller cannot supply price, sizing, decision, stop or target. Fixture endpoints
seed mock market/account data and close a virtual position. Not a real model or broker.
Terminal candidate IDs are bounded, pending candidates expire after 15s; restart
invalidates all transient state. No recovery of existing positions is implemented.
A kill switch disables new entries; fixture reseeding can reset it ONLY in fixture mode.
Real broker protection, active session reconnect and broker reconciliation are pending.
FXCM SDK distribution and authentication remain HOLD. No real Sol decision adapter yet.
HyperROOT final pass will replace the ephemeral state with verified evidence and
position roots, direct-offset reads, append-only commits and crash recovery.
Before enabling any non-fixture mode: qualify SDK, actual timestamps, instrument
quantity/margin/fee units, historical warmup, current risk/position state and Sol.
No live or demo order API is implemented. No price or profitability claim.
