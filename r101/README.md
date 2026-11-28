# R101 — demo authentication
Current main was 80666f3 (R100 evidence checkpoint). Prior R91 sent application/account auth messages using a manually supplied token; R93 did not obtain or refresh it. R94 already called JForex connect; R101 supplies shared session management and account checks.

## Pepperstone (read-only)
Register/obtain approval for an app at https://openapi.ctrader.com/ and configure a registered HTTPS redirect URI under your control (no query/fragment; conservative local policy). Use a trusted redirect page that does not retain or transmit authorization codes. Run from an interactive terminal, not a logged shell. Set CTRADER_CLIENT_ID and supply CTRADER_CLIENT_SECRET through a masked prompt or secure local injection. Optionally CTRADER_ACCOUNT_ID selects exactly one account. Run python r101/ctrader_auth.py. Open printed consent URL, sign in through cTrader and select the demo account with accounts/view-only scope. Paste the returned complete redirect URL in the hidden prompt immediately (code valid one minute). Alternatively supply CTRADER_ACCESS_TOKEN or CTRADER_REFRESH_TOKEN through secure local injection. The latter is exchanged immediately; rotated tokens remain in memory, not persisted, so a later process must obtain fresh authorization rather than reuse a consumed refresh token. Supplied access-only tokens have unknown expiry and require reauthorization if rejected.

The helper performs official HTTPS GET token exchange, no redirects, TLS verification, demo JSON WebSocket, app auth (2100/2101), account list (2149/2150), account auth (2102/2103), and account-bound read-only trader request. Heartbeat every 8 seconds; serialized sends, one synchronous request at a time. Expiry-based refresh opens a new connection and binds the same account. Unexpected broker errors, invalidation and transport loss block acquisition; restart using committed R93 pages (no silent retry). Explicit view scope, isLive=false and Pepperstone broker label are intentionally required although some proto fields are optional; actual response may require a reviewed fallback. R93 history main now uses the new session. Legacy R91 probe remains unchanged. No order messages in the session allowlist. No OAuth server/callback or unattended token persistence; user performs manual consent. No secrets in repo.

## Dukascopy
Use official JForex SDK Maven project. Copy r101/DemoSession.java and r94/DukascopyHistory.java into configured Java source folder; compile against official SDK. Credentials: DUKASCOPY_DEMO_USERNAME and DUKASCOPY_DEMO_PASSWORD via secure process environment or interactive console; optional DUKASCOPY_DEMO_ACCOUNT_ID. The fixed HTTPS demo endpoint is not configurable to live. SDK connect and connected-state wait have a 60s future timeout, with disconnect on failure (SDK may ignore interrupt; use an external process watchdog if needed). Verify actual account username, nonempty ID, optional expected ID and connected status from IContext before history and after every SDK fetch. Disconnect event invalidates session; resume by restarting exporter, not continuing on stale context. Whole export future has configurable DUKASCOPY_EXPORT_TIMEOUT_SECONDS (default 21600). This is not a read-only broker permission: JForex SDK can trade, but exporter has no order calls. Captcha/PIN flow is not automated; if broker requires it, stop for operator support. Demo endpoint is from official SDK demo example, using HTTPS; live compatibility not tested.

## Docs reviewed
https://help.ctrader.com/open-api/api-application/
https://help.ctrader.com/open-api/account-authentication/
https://help.ctrader.com/open-api/proxies-endpoints/
https://help.ctrader.com/open-api/connection/
https://help.ctrader.com/open-api/messages/
https://help.ctrader.com/open-api/model-messages/
https://help.ctrader.com/open-api/common-messages/
https://help.ctrader.com/open-api/faq/
https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/sdk-client/
https://www.dukascopy.com/wiki/en/development/strategy-api/other-aspects/disconnecting/
https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/IClient.html
https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IAccount.html

## Test evidence and blockers
Actual local Python tests: python -m unittest -q r101.test_ctrader_auth, 19/19 PASS (mock HTTP/WebSocket). Python module py_compile PASS. Actual javac and Java mock session harness PASS using minimal locally authored SDK signature stubs, NOT official SDK compilation. The modified R93/R94 entry points were patched using retrieved source; not executed end-to-end in this session. No authenticated broker session; no application approval, OAuth consent or live SDK verified. No GitHub Actions. No orders. Production HOLD.
