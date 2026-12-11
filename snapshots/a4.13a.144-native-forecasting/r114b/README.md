# R114B — event-driven session core (SDK binding HOLD)
Base main cfff8c8aa26128f3c1ef70722e37c97d58e688a1. Separate branch to avoid overwriting operator's unpushed R114 work. No earlier stage changed. Demo-only data status, no order interface.

SessionCore is an SDK-independent synchronized transition reducer with atomic immutable Status publication; readers require no lock. It emits commands, does not execute them. Healthy state has no polling, balance requests, heartbeat implementation or periodic timer. An account callback updates a scalar snapshot in O(1); prior balance retained and marked stale on disconnect. The first loss in READY/VERIFY emits FAST immediately when allowed, AUTH otherwise. A confirmed, drained FAST failure emits full AUTH; drained transient AUTH/VERIFY failures emit an outage-only one-shot retry (1, 2, 4 ... capped at 60 seconds). Unclassified, unresolved or non-retryable failures must not be automatically retried; HOLD and disconnect intent. Close invalidates all prior tokens. Token checks reject explicitly old attempt/account events. Expected account ID optional but the first verified ID binds subsequent sessions. Demo mode and username, account ID, connected state, finite values and currency required. Status values are broker-reported, not execution-grade real-time risk evidence. No automated order authorization.

## Official SDK binding — pending
References (API 2.13.99):
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/IClient.html
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/ISystemListener.html
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IAccount.html
- https://www.dukascopy.com/wiki/en/development/strategy-api/other-aspects/disconnecting/

IClient.reconnect is asynchronous; onConnect/onDisconnect have no attempt token. Vendor recommends one light reconnect then full authentication on subsequent disconnect without connection success. The driver MUST establish attribution to the current attempt, not blindly tag late notifications with the latest token. An ambiguous duplicate disconnect must not initiate concurrent calls. On a confirmed terminal fast failure, call failed(token,true,true); if failure cannot be safely attributed or prior request remains unresolved, hold rather than launch competing authentication. Validate real SDK callback ordering, threading, retry/cancellation behavior and strategy retention across both reconnect paths. No proof of these properties in this core.

Bind through one persistent IClient and one ISystemListener, serializing command execution outside SDK callbacks and outside reducer locks. Do not block SDK callback threads. The account-only IStrategy must deliver initial context account on onStart and subsequent onAccount updates, verify IEngine.Type.DEMO, current transport/account connected state and identity, and capture only scalar fields. On reconnection, reestablish a single account strategy and fence old-generation callbacks; use actual getStartedStrategies behavior, not an assumption that strategies always survive or are always destroyed. A driver must fence invalidated queued commands too. Do not subscribe to unnecessary instruments or calculate indicators in this milestone. getBalance is previous end-of-day balance; base equity/equity are server-reported and may lag. No periodic data requests. No runtime scheduler loop; a cancellable one-shot timer only when an attempt deadline or outage retry is required. If a call blocks and cancellation/drain cannot be verified, HOLD or safely stop the dedicated process, not concurrent SDK calls. Secure local credentials, never arguments or logs. No order APIs, no GitHub Actions.

## Executed locally
OpenJDK 21.0.12.1, compile target Java 17:
```bash
build=$(mktemp -d)
javac --release 17 -d "$build" r114b/SessionCore.java r114b/SessionCoreTest.java
java -cp "$build" SessionCoreTest
```
Actual 35 assertions PASS in single deterministic harness (not 35 independent unit tests). Verified remote source blob hashes match the locally compiled sources: SessionCore.java 5c2460057e20f00da34d87d8927dbbc913b245dc; SessionCoreTest.java 714552f09ef63dcf16de742d4e32390afca4b208. Tests cover immediate FAST intent, direct AUTH, confirmed failure fallback, backoff, old tokens, stale value retention, account restoration, live-mode and account-ID mismatch, non-retryable failure, unresolved attempt and shutdown. Not tested: actual driver, timers, simultaneous callbacks, broker network, SDK compilation of new binding, process supervision, live account events, outage or 24h endurance. Local direct GitHub DNS failed; repository updates through connector. No credentials accessed, no orders submitted. R114 authentication evidence not established by this stage.

## Next
On operator's laptop preserve local R114 changes; integrate this branch only after reviewing and reconciling changes. Finish actual R114 authentication first. Bind core to official SDK using private local Maven project already compiled by Codex. Independently validate driver with injected callback/transport tests (including late and duplicate callbacks, blocked connect, timeout and strategy replacement) before controlled actual demo disconnect/recovery and 24h endurance. Keep operational admission HOLD until verified. Historical R115 and execution gates unchanged.
