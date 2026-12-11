# R104C — Dukascopy JForex actual authentication attempt

**Decision: HOLD.** The existing demo login was entered through a local terminal prompt with echo disabled. The official JForex client reached Dukascopy's HTTPS authentication challenge, but did not reach a connected session. The sanitized retry ended with `TimeoutException`. Neither `AUTHENTICATED_DEMO_PASS` nor `BOTH_METALS_SAMPLE_PASS` was emitted.

## Connectivity and SDK

- In the default Codex sandbox path, DNS failed with `EAI_AGAIN` for Dukascopy and Maven Central.
- With the task's network permission, DNS resolved. Direct TCP to Dukascopy HTTPS/API endpoints and Maven Central was refused; direct TLS was not reached.
- Through the runtime HTTPS proxy, certificate-validated HTTPS returned 200 for the JForex demo bootstrap, official SDK archive, Dukascopy public repository artifacts, and Maven Central. A separate TLS CONNECT to the selected JForex API endpoint on port 10443 also succeeded.
- The managed environment reports running with unrestricted/enforced network policy. No separate operator-host shell is exposed, so the operator's own host network could not be probed independently.
- Downloaded the official JForex SDK archive (45,317 bytes) over TLS. Dukascopy checksum sidecars (`.sha512`, `.sha256`, `.md5`) returned 404, so no publisher checksum was available; its local SHA-512 is recorded in `authentication.json`. Installed Apache Maven 3.9.11 in `/tmp` and verified its published SHA-512. Resolved official SDK 3.6.51 / API 2.13.99 dependencies.
- Official dependency resolution and compilation of `DemoSession.java`, `DukascopyHistory.java`, and `JForexProbe.java` against the official SDK jars passed. A full SDK POM compile also attempted to compile 22 bundled source files and failed in compiler plugin 3.0 without surfacing diagnostics; that failure is not evidence that the integration sources fail.

## Actual broker result

The SDK received an HTTPS authentication challenge response and selected a JForex API server. The account session never reached `isConnected`; the sanitized retry ended after the bounded session wait with `TimeoutException`. A direct TCP probe to port 10443 was refused. Although TLS through the HTTP proxy could reach that port, the official `IClient` API has no proxy parameter and the SDK still timed out with Java HTTP/HTTPS proxy properties set. The evidence indicates a runtime network transport blocker; it does **not** establish whether the credentials would be accepted over a fully reachable JForex session.

No authenticated account identity, DEMO engine status, metal specs, or ticks were returned. The R94 importer was not run. XAUUSD/XAGUSD tick counts and spread/acquisition statistics are **NOT_MEASURED**. No orders were submitted.

## Corrections made

- Changed the R104 preflight to use configured HTTPS proxies with normal certificate validation. The previous direct TCP-only check rejected an available proxy path before Maven/bootstrap access.
- Changed launcher compilation to resolve the official runtime dependencies and compile only the three integration sources. The full Maven source compile failed without surfaced compiler diagnostics; the scoped official dependency compile passed.
- Restricted SDK logging to warnings/errors, kept the SDK home under the private output parent, and report only sanitized exception class names.
- Added XAUUSD/XAGUSD spec output after account identity and DEMO verification, using fields exposed by the official `Instrument` API.

## Exact next operation

Run `python r104/run_jforex.py --sdk /path/to/official-sdk-project --output /private/jforex/sample` on a private POSIX host/runtime with outbound TCP access to the Dukascopy JForex API endpoint on port 10443. Enter the existing account credentials in the masked prompt. Continue only after `AUTHENTICATED_DEMO_PASS`, then validate both specs, acquire both sample files, import them through `r94/dukascopy_import.py`, and require `BOTH_METALS_SAMPLE_PASS`.
