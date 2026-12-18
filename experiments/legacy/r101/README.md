# R101 — demo authentication
R101 was introduced after R100 checkpoint `80666f3`. Prior R91 sent application/account auth messages using a manually supplied token; R93 did not obtain or refresh it. R94 already called JForex connect; R101 supplies shared session management and account checks. R102 fixes and audits this implementation.

## Pepperstone (read-only)
Register/obtain approval for an app at https://openapi.ctrader.com/ and configure a registered HTTPS redirect URI under your control (no query/fragment; conservative local policy). Use a trusted redirect page that does not retain or transmit authorization codes. Run from an interactive terminal, not a logged shell. Set CTRADER_CLIENT_ID and supply CTRADER_CLIENT_SECRET through a masked prompt or secure local injection. Optionally CTRADER_ACCOUNT_ID selects exactly one account. Run python r101/ctrader_auth.py. Open printed consent URL, sign in through cTrader and select the demo account with accounts/view-only scope. Paste the returned complete redirect URL in the hidden prompt immediately (code valid one minute). Alternatively supply CTRADER_ACCESS_TOKEN or CTRADER_REFRESH_TOKEN through secure local injection. The latter is exchanged immediately; rotated tokens remain in memory, not persisted, so a later process must obtain fresh authorization rather than reuse a consumed refresh token. Supplied access-only tokens have unknown expiry and require reauthorization if rejected.

The helper performs the documented HTTPS GET authorization-code exchange and POST refresh exchange, rejects redirects, and verifies TLS. It then uses the demo JSON WebSocket for app auth (2100/2101), account list (2149/2150), account auth (2102/2103), and an account-bound read-only trader request. Authentication is complete only after that trader request succeeds. JSON heartbeats are sent every 8 seconds with a generated `clientMsgId`; sends are serialized and one synchronous request is in flight at a time. Expiry-based refresh opens a new connection and binds the same account. Unexpected broker errors, invalidation and transport loss block acquisition; rerun using the resumable committed R93 pages.

The official Proto2 schema marks `permissionScope` and account `isLive` optional. An omitted `permissionScope` has enum default 0 (`SCOPE_VIEW`); an omitted optional `isLive` has bool default false. Selection still requires an account row, positive account ID, Pepperstone broker label, and successful account authentication on the fixed demo endpoint. An empty account list or missing broker identity never establishes demo status. Explicit `isLive=true` is rejected. The expected account ID can be supplied to pin the existing account.

The documented cTrader grant URL does not list an OAuth `state` parameter. This CLI uses manual browser consent followed by hidden full-redirect-URL entry; it has no callback server or automatic state binding. This is an attended one-shot flow, not unattended OAuth. No token is written to disk: refresh-token rotation is retained only in memory. Secrets stay out of repository files and logs. The request allowlist is enforced in both `call()` and the public send path and excludes order, amendment, close and cancel messages. R93 history main uses this session; legacy R91 remains unchanged.

## Dukascopy
Use official JForex SDK Maven project. Copy r101/DemoSession.java and r94/DukascopyHistory.java into configured Java source folder; compile against official SDK. Credentials: DUKASCOPY_DEMO_USERNAME and DUKASCOPY_DEMO_PASSWORD via secure process environment or interactive console; optional DUKASCOPY_DEMO_ACCOUNT_ID. The fixed demo endpoint is not configurable to live. SDK connect and connected-state wait have a 60s future timeout, with disconnect on failure (SDK may ignore interrupt; use an external process watchdog if needed). The exporter verifies authenticated username, nonempty account ID, optional expected ID, connected account, and official `IEngine.Type.DEMO` before history and after every SDK fetch. Disconnect invalidates the session; rerun from validated pages rather than continuing on stale context. Whole export future has configurable DUKASCOPY_EXPORT_TIMEOUT_SECONDS (default 21600). JForex itself is not a read-only permission; the exporter contains no order calls. Captcha/PIN flow is not automated; if required, stop for operator support. Official documentation shows an HTTP JNLP URL; implementation uses the HTTPS equivalent with certificate verification. Actual SDK connection remains untested.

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

## R102 audit and test evidence
Current official references and Spotware's maintained `spotware/openapi-proto-messages` schema were checked. R102 corrected the refresh HTTP method (POST, authorization code remains GET), heartbeat JSON `clientMsgId`, and a direct-send bypass of the order allowlist. Tests cover optional Proto2 defaults while requiring a real account row and broker identity. Dukascopy now checks `IEngine.Type.DEMO`.

Official JForex artifacts `DDS2-jClient-JForex:3.6.51` and `JForex-API:2.13.99` were compiled locally using Java 21's bundled compiler module. `DemoSession.java`, `TestDemoSession.java`, and `DukascopyHistory.java` compile against the official jars; the Java mock-session harness passes. This is official-SDK compile/mock evidence, not an authenticated session. Python authentication tests and the modified R93/R94 entry points are tested separately. No actual broker authentication or historical acquisition occurred. No GitHub Actions. No orders. Production HOLD.
