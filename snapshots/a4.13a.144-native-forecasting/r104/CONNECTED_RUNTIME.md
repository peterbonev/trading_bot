# R104C — connected runtime handoff

Observed in current ChatGPT execution runtime, 2026-11-28:
- TCP socket.create_connection to platform.dukascopy.com, www.dukascopy.com, datafeed.dukascopy.com, repo.maven.apache.org, api.github.com (port 443): all gaierror -3 / temporary failure in name resolution.
- urllib HTTPS HEAD to demo bootstrap, official SDK zip, Maven repository, with configured proxy handler and with proxy handler disabled: all URLError / errno -3.
- Java and javac available; Maven absent.
- ProductOS reports no available projects. No new cloud resources created.
- GitHub connector read/write available; prior main verified at 5df90db70ac86e0b3bb270597377020aeaadfbb4.
- No credentials sent, no JForex session, no ticks, no trades, no strategy test. No new authentication code. No GitHub Actions.

## Execute on operator's own internet-connected machine

First verify from an ordinary local shell, outside Codex:
```bash
curl -I --connect-timeout 10 https://platform.dukascopy.com/demo_3/jforex_3.jnlp
curl -I --connect-timeout 10 https://repo.maven.apache.org/maven2/
java -version
mvn -version
```
An HTTP response confirms HTTP reachability, not SDK authentication; inspect status and whether a GET retrieves the intended resource. If the ordinary shell fails, diagnose host DNS/firewall/proxy/network policy before using Codex. Do not disable TLS or evade enforced policy.

For Codex CLI, use workspace-write and on-request approvals. If the operator permits network access, the documented workspace-write configuration is sandbox_workspace_write.network_access=true. Host and organization network policy still applies. Never disable the sandbox wholesale. See https://learn.chatgpt.com/docs/agent-approvals-security .

Use official SDK downloaded via https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/download-jforex-sdk/ . The actual extracted Maven project path containing pom.xml is required. The official SDK example uses HTTP demo bootstrap; our HTTPS equivalent must be verified, not silently downgraded. Refer to https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/sdk-client/ .

Run the existing launcher (Linux/POSIX):
```bash
mkdir -p -m 700 "$HOME/jforex-private"
python r104/run_jforex.py --sdk /actual/extracted/sdk/project --output "$HOME/jforex-private/sample"
```
Use current demo credentials via masked local prompts, never in the prompt, shell command, or report. Output directory must be new; choose a fresh name if needed. If build fails, fix concrete SDK incompatibilities. If login fails, classify actual broker error privately. Require AUTHENTICATED_DEMO_PASS and BOTH_METALS_SAMPLE_PASS from actual execution, then import independently using r94/dukascopy_import.py. Verify paired receipts and nonempty tick samples before bulk acquisition. Do not interpret public historical quotes as account-bound evidence. No orders; keep live disabled. Only sanitized results and validated fixes may be committed. HOLD until actual evidence.
