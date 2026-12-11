# R182-ALICE-A: local supervision bridge

Parent trading_bot baseline: `2d6922bd6ef944e580136285bbdb01a94e96189c` (r181-mcp-oauth).

Keep OpenAlice a research/workspace supervisor. Do not configure broker packs or connect live accounts. No new scheduler, broker calls, Sol calls, GitHub Actions, or HyperROOT changes. IC Markets demo authentication remains HOLD. The bridge supports only the existing R180 FIXTURE and UNQUALIFIED status modes, not a future live runtime. It is not a permission or execution authority.

## Local smoke test

Install OpenAlice separately using the stable Linux instructions at https://www.openalice.ai/docs/getting-started/installation. Check the installer before executing it. Authenticate your Codex CLI separately. Start OpenAlice, initialize a Chat Workspace, and choose Codex as Agent. Leave UTA disconnected. The OpenAlice MCP server is a local tool provider, not an inbound cTrader client; do not expose its port to a network.

In the trading_bot repository, unpack this directory as `r182_alice/` and run:

```sh
cd r182_alice
python3 -m unittest -v test_export_status.py
cd ..
```

Run the previous handoff's 52-test suite separately. Node 24+ is required for the pinned R179 runtime. The seven new tests run with Python standard library alone.

## Manual status export

In a trusted operator shell (not an agent session), set a fresh internal token without storing it in shell history. Start R180 in the default disabled/non-fixture mode:

```sh
export R179_INTERNAL_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
R179_FIXTURE=0 node r180_technical/service.mjs &
ENGINE_PID=$!
mkdir -p "$HOME/trading-supervision"
python3 r182_alice/export_status.py --output "$HOME/trading-supervision/status.json"
kill "$ENGINE_PID"
unset R179_INTERNAL_TOKEN
```

Start the export only after R180_READY is printed. If the port is occupied, stop and investigate rather than connect to an unexpected service. The default status endpoint is loopback 17901. With the optional --port flag, use only a trusted instance. If the request fails, a HOLD record replaces the previous report and exit code is 2. A publication failure is itself HOLD; check exit status and timestamps. An offline status record expires after 30 seconds; once expired, it is historical evidence only. Virtual equity is simulation-only. Never use a report for order authorization.

For actual ongoing engine supervision, export manually from the operator environment while the existing R180 engine is running. Copy only the sanitized report into an OpenAlice workspace. The agent must not inherit internal, FIX, OAuth or Sol credentials. Use separate Linux identities and restricted file permissions if the agent is not trusted. Same-user processes are not a security boundary; prompts and the read-only export alone cannot sandbox an agent. The report file is mode 0600; explicitly grant only the needed read access to a reviewed copy if using separate users. Keep the token and private account data out of workspace Git history.

Suggested workspace task: Read the exported status.json. Compare current UTC Unix time to expires_at. Explain whether the engine is disabled, fixture-only, stale, or HOLD. Report the virtual equity explicitly as simulated. Do not infer a real broker account, submit orders, change risk rules or start recurring tasks. Report the missing IC Markets authentication gate.

## Validation and limitations

Seven offline tests: schema and sanitization, fail-closed state mutations, disabled nonfixture state, token requirement, port checks, loopback GET and redirect rejection, atomic replacement. HTTP server in tests is a synthetic R180-shaped fixture. No actual OpenAlice installation, cTrader authentication, Node-RED integration retest or real R180 process test in this stage. No claim of production readiness or profitability. No new paid service.

Next R182-ALICE-B: run on local machine against real R180 with OpenAlice workspace; then resume R181-MCP-C to verify account identity and actual read-only tools. Preserve the existing risk gate and defer HyperROOT until the final pass.
