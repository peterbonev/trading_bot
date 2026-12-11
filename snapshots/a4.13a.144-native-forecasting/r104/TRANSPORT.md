# R104D — distinguish bootstrap and API transport

Base main: ad9b3be851f439b9fbb2dcedfc3b801c7b54add4. R104C Codex reports two attempted SDK logins, proxy HTTPS bootstrap and TLS CONNECT to selected API port 10443, direct TCP refusal, and SDK timeout despite Java HTTP/HTTPS proxy properties. No authenticated session.

Official evidence reviewed:
- https://www.dukascopy.com/swiss/english/about/faq/ — JForex4 firewall troubleshooting identifies port 10443.
- https://www.dukascopy.com/swiss/english/forex/jforex/forum/viewtopic.php?f=81&t=7086&view=print — historical official support describes HTTPS launch on 443 and separate TCP session on 10443.
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/IClient.html — no documented proxy method found in public standalone IClient interface (API 2.13.99).
- https://www.dukascopy.com/swiss/english/marketwatch/articles/jforex-installation-and-setup/ — desktop app proxy preferences do not establish standalone SDK support.

Do not infer that a successful CONNECT tunnel is an SDK session. No supported standalone proxy method identified; absence in public docs does not prove no internal support. Do not circumvent managed network restrictions. Use an operator-authorized host that permits JForex traffic.

New diagnostic (run from repository root):
```bash
read -r -p "Exact SDK-selected API hostname: " JFOREX_API_HOST
python r104/transport_preflight.py --api-host "$JFOREX_API_HOST"
```

Obtain only the bare hostname from a private official SDK log, not an entire auth URL or log line; the selected host can change. No guessed historical hostnames. The script makes one logical direct TCP connection attempt (OS may try multiple resolved addresses) on fixed port 10443, no credentials or application messages. It does not test TLS, broker protocol, login, proxy or historical data; the socket timeout is per connection, not a hard deadline on DNS. A PASS applies only to that host and moment. If permitted TCP fails, resolve the network with the host administrator or move to an authorized private runtime. If TCP passes, use existing r104/run_jforex.py and require actual AUTHENTICATED_DEMO_PASS and BOTH_METALS_SAMPLE_PASS. Never submit orders.

Executed in this turn: Python unittest r104.test_transport_preflight 8/8 PASS with injected/mock connectors; py_compile PASS. Actual DNS lookups for platform.dukascopy.com and repo.maven.apache.org returned EAI_AGAIN. No SDK-selected API hostname in committed sanitized report, so no new port-10443 live probe attempted. Maven absent; Java/Javac available. No login attempted, no samples acquired. No SDK changes, no GitHub Actions. Java target-version consistency and automatic reconnection remain separate defects; do not claim readiness until qualified.

Next: operator-host TCP test using actual SDK-selected hostname, then real existing launcher. HOLD.
