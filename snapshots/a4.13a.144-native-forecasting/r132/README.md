# R132 — protective amendments, reconciliation evidence, feed diagnostics and private data recovery

Base R131 commit 121354f. ProductOS main, official SDK 3.6.51/API 2.13.99, existing pinned DEMO identity. No change to strategy algorithms or activation. No orders submitted.

## Implemented
- Client-level instrument subscription before strategy start, as documented for standalone SDK; strategy-context subscription retained.
- SL tightening and TP adjustment for FILLED positions on explicitly permitted instruments. Positive tick-aligned prices, fresh live callback quote, no SL removal or widening, correct bid/ask trigger side. Single journaled amendment at a time; require ORDER_CHANGED_OK, exact SL/TP reason, order ID, generation and resulting price before confirmation. Rejecting/unmatched event or unresolved result remains HOLD. No automatic retry.
- Explicit UNRESOLVED and read-only ORDER_HISTORY queries; bounded seven-day native order history, no automatic unlock of unknown outcomes. Operator must reconcile unknown mutations against broker history and inventory. No unrestricted journal reset.
- QUOTE exposes one SDK getLastTick snapshot with SDK_CACHED_NOT_EXECUTION marker; never populates executable quote cache or claims live tick continuity. Mutations expire before entering SDK strategy task after five seconds in queue; not a cancellation guarantee once executing. Market stops must not already cross executable exit quote.
- Execution launcher rejects known ephemeral filesystems including overlay, tmpfs, ramfs. Verified actual ProductOS mount type overlay. This is necessary, not proof that any other filesystem is durable.
- Private content-addressed backup/restore through provisioned ProductOS project storage, with HTTPS and SHA256 validation, no publish operation, max 64 MiB per object. ProductOS RPC required projectId in addition to token, confirmed by actual API response. Never put secrets, private account snapshots or raw order journals into Git. Storage is backup, not a POSIX fsync journal or distributed lease; no automatic execution-state restoration or admission.

## Actual broker tests
Client-level subscription + existing gateway probe: authenticated, inventory active=0 filled=0, socket read-only PASS, 0 ticks and 6 bars; historical request held, local shutdown confirmed. Prior R131 successful gold sample remains valid.
Independent raw callback diagnostic (FeedProbe): authenticated, client subscriptions match; XAU/USD getLastTick age 2135ms, XAG/USD 7115ms, EUR/USD 4240ms at observation; raw tick callbacks 0 and raw bar callbacks 6 over bounded observation; local disconnection confirmed. Cached quotes are not proof of executable feed. Live tick callback gate HOLD, root cause not confirmed. No polling added.
Final actual broker socket reconciliation probe: process exit 0, AUTHENTICATED_DEMO_PASS, INVENTORY_PASS active=0 filled=0, EXECUTION_DISABLED, PRIVATE_SOCKET_READONLY_PASS, CACHED_QUOTE_SYMBOLS 3, ORDER_HISTORY_READONLY_PASS rows=0 (EUR/USD preceding 24h only), GATEWAY_READONLY_PASS INVENTORY_SOCKET_RECONCILIATION_VERIFIED shutdown=true, 0 ticks and 3 bars. This verifies empty inventory/history and quote interfaces, not real nonempty order lifecycle or automatic recovery.

## Actual private data backup and restore
ProductOS provision_storage succeeded. Both objects uploaded privately and downloaded back; separate restore files byte-compared against originals (PASS):
- Raw authenticated gold page (4595 ticks, Nov 27 2026 12:00–12:10 UTC): trading-research/sha256/8719f12ed4df0612d7be5b9e5a23ad0d9b7ec31f745bf5f9201eebd344d6446b.bin, 211478 bytes.
- Derived six-frame output (10 M1, 2 M5): trading-research/sha256/dd0d4a7b42ad1815a0c6eda09de00cc2f052dc52c483d67501b31b2677b9d990.bin, 7966 bytes.
Storage objects are private; no URLs or tokens committed. No full 120-day dataset yet. Backup is explicit per file, not yet automated on page completion. Restoring to a fresh sandbox after provider replacement has not been tested.

## Validation
Native compilation against resolved official SDK passed. Final component suites: GatewayTest 65 assertions, SessionCoreTest 35, SessionDriverTest 52, RecoveryPolicyTest 17, RecoveryDriverTest 18, Python client 5 tests (192 combined). ProductOS ephemeral filesystem rejection passed. Private storage upload/download and separate restore comparisons passed. Actual broker probe results above. No GitHub Actions, live execution, persistent service deployment, or actual demo mutations.

## Reproduce / remaining gates
- node r132/launch_feed.cjs /tmp/r131-deps (new local_data/r132/feed path required)
- node r131/launch_probe.cjs /tmp/r131-deps (new local_data/r131/probe-r132-reconcile path required)
- node r132/private_backup.cjs backup FILE; node r132/private_backup.cjs restore CONTENT_ADDRESS NEWFILE (private env, fresh output file)
- Official docs: https://wiki.dukascopy.com/en/development/get-started-api/use-jforex-sdk/sdk-client and https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IOrder.html

Operational HOLD: vendor tick event diagnosis (all tested subscriptions and cached quote snapshots work; no tick callbacks), qualified persistent POSIX execution state and long-running host, real demo order fill/amend/close lifecycle with explicit sizing/risk policy, native reconnect/outage and 24h endurance, full historical coverage and independent strategy/risk admission. Do not remove blockers or claim complete operational status merely because components compile. ProductOS private object storage solves backup of tested historical sample, not the continuous execution-host requirement. User can manage open demo positions directly in broker platform if gateway is HOLD.
