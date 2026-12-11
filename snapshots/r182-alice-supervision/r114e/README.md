# R114E — clean-process recovery (operational HOLD)

Base 4c7c3fb on r114b-event-driven-session. Main untouched. Reuses R114B/C/D, no new broker API or trading functionality.

## Changes
Immediate FAST recovery on disconnect; full AUTH in same JVM only when fast recovery not allowed before starting it. If an issued FAST attempt times out, retire the dedicated SDK process and perform full authentication in a new JVM. No second login while an unresolved old local JVM is alive. Serialized driver, duplicate connect suppression, generation fencing, stale account suspension on strategy-stop, one event-triggered transport check after strategy-stop; offline -> fast recovery, online unexpected strategy stop -> HOLD. Require a real onAccount callback before marking balance fresh, not IContext.getAccount (last known state). Cancel attempt deadline on account verification and reject an already-dispatched expired deadline when phase is READY.

RecoveryPolicy: explicit DNS/connect/no-route errors and FAST_TIMEOUT authorize exit 75, also transport lost during VERIFY. Authentication rejection, SDK version rejection, TLS/security errors, unknown failure, AUTH_TIMEOUT, VERIFY_TIMEOUT and identity mismatch stop instead. Classification is provisional until actual SDK exception chains are observed. No message-text parsing. Unknown authentication timeouts intentionally stop even during a prolonged outage; do not claim unconditional 24/7 recovery.

Supervisor resolves/compiles once, reads credentials once from private TTY, requires expected demo account ID across process generations, passes length-prefixed UTF-8 fields on child stdin (no argv or environment secret). Retains credential frame in memory; Python/Java/SDK copies cannot guarantee zeroization. Child has fresh private temporary home. Waits for process exit/reap, retries only exit 75 after 1,2,4,...60s outage-only backoff; resets backoff after process lifetime >=300s (not proof of continuous authenticated time). No healthy polling, balance requests, market subscription, or app heartbeat. Dedicated account-only child uses bounded cleanup then Runtime.halt(code) in supervised mode to avoid SDK shutdown hooks blocking exit; may bypass SDK cleanup, broker-side prior session release remains unverified. SIGTERM/SIGHUP during supervision follow interruption cleanup, Ctrl-C supported; SIGKILL/host crash, spawn/termination races and independently launched duplicate supervisors not qualified. Use only one dedicated process per account, not alongside another supervisor. No automatic service startup yet. Last balance retained stale within JVM; across replacement process snapshot is unknown until callback (not zero); no shared cross-process balance cache. Account values printed locally only, keep private. No orders.

## Actual local tests
OpenJDK 21, --release 17. Remote blob hashes verified against tested local source (SessionCore e70336be74a31a4f6533f868ed83135480478ecc; SessionDriver 0d25841c471eadbfc6c659635f270ed8fbb74d37; SessionDriverTest 72198732b236b3c0e53f68d4ee7abc8292927756; JForexPersistent 1f97db56738fdbf0f4faeca57b1703cb2c4c4dfc; RecoveryPolicy 945f76190c21e6b369066216d259a9e4714e0f1f; RecoveryPolicyTest 30aff63daed9180d1eb967de998733a682cc24a0; RecoveryDriverTest 1a432335bd110f0fc3a458806c1c2e3ed11ff6e7; supervise 8db64af9bca641936fd50b06c9af6646da7eb3b0; test_supervise fc648d425fecd1e480950e655b01515b191be71d; launcher 97f9bf3d328217832163326a0131fa3a6b2b990e).
- SessionDriverTest: 46 assertions PASS (rerun).
- RecoveryDriverTest: 18 assertions PASS.
- RecoveryPolicyTest: 17 assertions PASS.
- test_supervise: 9 tests PASS, including real fixture child pipe, mock interruption cleanup and shutdown handler; py_compile PASS.
- R114D test_launcher: 8 tests PASS (rerun).
- SDK-facing source compiled against local signature stubs only. Actual JVM private input/exit test with stub client: network -> 75, explicit stub JFAuthenticationException -> 2; no fixture credentials printed. Supervisor integration ran both stub JVMs sequentially: [75,2], one injected 1s retry, stopped on auth rejection. Stub fixture source temporary, not official SDK evidence. R114B 35 prior assertions not rerun this stage.

## Actual SDK and operational qualification
Sandbox has Java but no Maven or SDK jars; DNS for Dukascopy and Maven failed. No actual SDK build, broker login, account data, interruption test, endurance, or orders. No GitHub Actions. Operational HOLD, no live trading. Official references: https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/IClient.html ; https://www.dukascopy.com/wiki/en/development/strategy-api/other-aspects/disconnecting/ ; https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IContext.html .

## Laptop handoff (R114F/G)
In the separate trading-r114d worktree, ensure clean, fetch and switch detached to latest origin/r114b-event-driven-session; do not discard operator's main changes. Use actual SDK directory or previously resolved trusted jars.
```bash
git fetch origin r114b-event-driven-session
git switch --detach origin/r114b-event-driven-session
export JAVA_HOME=/usr/lib/jvm/temurin-25-jdk-amd64
python3 r114d/run_persistent.py --sdk /tmp/r114-jforex/sdk --compile-only
python3 r114e/supervise.py --sdk /tmp/r114-jforex/sdk
```
For first command validate actual compilation; second requires private TTY and expected demo account ID. Observe actual READY after callback. With operator authorization perform controlled demo network interruption, measure notification-to-first-reconnect and restore times, verify short and prolonged outages, restart classification, same account identity, new account callback, no overlapping local processes or orders. Do not disconnect unrelated services. Review native exception/callback evidence, fix actual defects rather than guessing; verify initial and recovery authentication separately. Run 24-hour endurance only after recovery succeeds. Report sanitized markers/timings and commit evidence. No synthetic tests as substitute for these missing operational gates.
