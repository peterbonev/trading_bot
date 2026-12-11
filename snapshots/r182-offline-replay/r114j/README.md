# R114J — actual demo authentication qualification

ProductOS main baseline ed342e7. Official JForex SDK 3.6.51 and API 2.13.99, IPv6 preference, 49 runtime binary JARs.

A bounded demo-only discovery process using the existing adapter verified the supplied login, DEMO engine, matching username and fresh account callback. The broker-reported account identifier was pinned in Secret Manager. The discovery process returned DEMO_DISCOVERY_PASS with exit 0 and confirmed local disconnection. A second independent run of the committed R114I qualification command against the exact pinned account returned SDK_CLASSPATH_COMPILE_PASS, AUTHENTICATED_DEMO_PASS and SDK_PROCESS_EXIT 0. No orders or persistent session started.

Separate cTrader application credentials were configured under the existing CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET keys. Demo TCP port 5036 connected. One TLS WebSocket application authentication request returned CH_CLIENT_AUTH_FAILURE (exit 2). The vendor defines this code as inactive client application or incorrect credentials. Exact cause unconfirmed. No account authorization or order messages were attempted. Account OAuth remains pending.

Secret values and account identifiers are excluded from this report. The provider-synchronized .env is untracked and was set to mode 0600. Temporary discovery artifacts remain in a private temporary directory; cleanup was not confirmed. No GitHub Actions. JForex authentication PASS; real recovery and endurance HOLD. cTrader application authentication HOLD.
