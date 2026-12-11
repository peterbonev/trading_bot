# R135 — frozen quote and bar-content diagnostic
Baseline R134 9c08206. Recreated ProductOS sandbox required reinstall of Java 17/Maven and resolution of 50 official SDK artifacts (49 binary JARs). Principal vendor JAR SHA256 values match R114G pins. Restored existing demo secret synchronization and private untracked .env.

Actual pinned demo login on 2026-11-30. Subscribed EUR/USD, XAU/USD, XAG/USD via the existing standalone IClient and IContext subscription path. Captured IHistory.getLastTick snapshots at two endpoints of a fixed 40-second observation (40001 ms), with no periodic requests. Recorded raw onTick and ten-second bid bar callbacks. All three instruments had unchanged tick timestamp, bid and ask, and final quote age 42.505–42.549 seconds. Zero tick callbacks. Exactly four ten-second bars per instrument, zero nonflat bars, zero positive-volume bars and one distinct close per instrument. Local SDK disconnection confirmed; diagnostic completed with exit zero. Exact sanitized output in results.txt.

Conclusion: the observed problem is not solely absent strategy callback dispatch: the SDK-visible quote snapshots also remained frozen, and delivered time bars showed no price range or volume. This does not identify whether the freeze is caused by ProductOS network/stream transport, standalone SDK configuration, or Dukascopy demo-server feed behavior. The result is a bounded observation, not proof of permanent feed failure. Independent host comparison and SDK transport/log investigation are needed. Do not treat bar callback arrival as live price evidence.

No changes to production order gateway, no orders, no periodic account polling, no GitHub Actions. Execution remains HOLD. Reproduce using node r135/launch_quote.cjs /tmp/r135-deps with new local_data/r135/quotes path. Unrelated preview workspace files excluded from commit.

Official SDK references:
https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IHistory.html
https://wiki.dukascopy.com/en/development/strategy-api/general/introduction-strategy-api
https://wiki.dukascopy.com/en/development/get-started-api/use-jforex-sdk/sdk-client/
