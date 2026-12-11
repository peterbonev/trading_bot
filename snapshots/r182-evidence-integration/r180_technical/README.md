# R180 — deterministic indicator and confluence prototype
Parent R179: b0b6196c7d4b9a2de670da856677efc7e5a0051e.
Node-RED 5.0.10; no broker or Sol calls. No JForex, Luna, Timestral or GitHub Actions.
HyperROOT final pass only. Temporary RAM state, no production recovery.

## Run locally
From repository root:
  cd r179_nodered
  npm install --ignore-scripts --no-audit --no-fund
  npm test
  cd ..
  node --test --test-concurrency=1 r180_technical/*.test.mjs

Integration tests reuse loopback ports 17901/17902, launch real Node-RED and
isolated service with a random internal token, and stop them afterward.

## Algorithm and qualification
indicators.mjs: completed UTC M1 bar intake, exact higher-frame aggregation,
incremental R97C EMA/MACD/Wilder ATR RSI ADX/DI/ROC/Bollinger/momentum.
Missing buckets are not filled. State uses observed bars across gaps as R97C;
momentum needs adjacent bars. Require latest expected frame end and 50 observed
bars per frame. R121 stages use previous/latest completed five-bar block,
with a complete reference at the current decision boundary only if closed.
No tick-to-candle completeness proof or verified FXCM history yet.
gate.mjs: R178 admission plus H4/H1 tier >=1 and M15 tier >=2; H1/M15/M5
MACD, ROC, DI, ADX>=20 and MACD momentum direction; M1 band guard.
Geometry uses nearest eligible adverse pivot and ATR buffer; nearest favorable
level capped by H1 band; requires gross RR>=1; separate R178 net RR/risk/margin
gate still applies. These are exploratory policy decisions, not the complete
R97B swing strategy or profitability-qualified rules. M1 adverse-band function
is unit tested, not wired to a live exit stream.
reference.py invokes actual existing R97C implementation. Parity tolerance
1e-10*max(1,abs(reference)) for noninteger floats, exact integers/null.
277590 scalar/null comparisons on 18540 aggregated synthetic bars.
fixture.mjs: synthetic waveform selected for exercising both valid direction
paths after initial waveform yielded technical candidates but no valid geometry.
This is reachability testing, not market optimization or return measurement.
service.mjs derives R179 service; fixture candidate uses calculated evidence,
not hand-coded indicator records. Synthetic execution quote receipt time is
separate from historical synthetic evidence; no claim of actual quote freshness.
Risk fixture units/fee are invented test values, not FXCM specifications.
Fixture decisions are forced APPROVE and target exit is injected by the test.
Production/non-fixture mode remains disabled. No actual Sol adapter, broker
session, trade orders, broker fills, or persistent memory.
