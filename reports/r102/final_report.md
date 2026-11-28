# R102 authentication and integration checkpoint — 2026-11-28

## Result

**HOLD for broker authentication and strategy qualification.** Pepperstone and Dukascopy authenticated-demo status are both unverified. No broker historical data or contract specifications were acquired, no Timestral inference ran, and none of the 12 account experiments executed. No orders were sent. Profitability and $100 feasibility remain **NOT_MEASURED**.

## Corrections and audit results

- cTrader refresh-token exchange now uses the documented POST method; authorization-code exchange remains GET. JSON heartbeat messages now contain required `clientMsgId`. `Session.send()` now enforces the safe message allowlist, closing a direct order-message bypass. Optional Proto2 default fields are accepted without relaxing requirements for an account row, positive ID, Pepperstone broker identity, and successful authentication through the fixed demo endpoint.
- Dukascopy account verification now checks official `IEngine.Type.DEMO` before and after history calls as well as username, account ID, and connection state.
- Official JForex SDK 3.6.51 and API 2.13.99 were compiled locally against `DemoSession.java`, `TestDemoSession.java`, and `DukascopyHistory.java`; the Java mock-session harness passed. This is **OFFICIAL_SDK_COMPILE_PASS** and **MOCK_PASS**, not account authentication.
- Targeted tests passed: R91 13, R93 24, R94 Python import 13, and R101 cTrader auth 23; total **73 passed, 0 failed**. Python syntax checks passed.

## Actual environment and broker access

`python r99/broker_preflight.py` returned exit 2. With temporary network-enabled command permission, Pepperstone DNS resolved but TCP was refused; Dukascopy DNS resolved but TCP was unreachable; neither reached TLS. Default runtime DNS also failed. Python 3.12.14, Java 21, NumPy and the JDK compiler module are available. Maven, `websocket-client`, and CPU ONNX Runtime are absent. No requested account credentials or cTrader OAuth values were present in environment variables.

## Remaining limitations

The cTrader grant docs do not document a `state` parameter, so the implementation remains an attended hidden-paste flow without state binding or OS token persistence. Transport loss fails closed and acquisition must be restarted from resumable validated pages; automatic bounded reconnect is not implemented. Dukascopy disconnect also requires restart. The Java SDK API requires a password `String`; the input `char[]` is cleared, while the immutable string remains until garbage collection.

## Repository checkpoint

R102 code and evidence are pushed to `main` at `1949c32a2f92a0c1c7eb4fcba564dfa986780104`; the remote head matched after push. No GitHub Actions were used.

## Exact next operation

On a runtime with access to broker endpoints, provision the already-approved cTrader application's client ID/secret and registered redirect URI through secure local entry, then perform read-only `scope=accounts` consent for the existing Pepperstone cTrader ID. Provision the existing Dukascopy demo username/password through secure local storage or the masked terminal prompt. Run `python r99/broker_preflight.py`; then run `python r101/ctrader_auth.py` and the compiled JForex exporter to verify both demo identities and acquire the 2026-11-27 ten-minute samples. Do not send secrets in chat or commit them.
