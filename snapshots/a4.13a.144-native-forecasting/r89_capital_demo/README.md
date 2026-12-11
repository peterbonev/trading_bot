# R89 Capital.com demo-only data acquisition

Requires Python 3.10+; no third-party dependencies. This is a research prototype, not a trading bot. The only POST admitted is session login, and redirects are disabled. The demo URL is hard-coded. No live or demo orders, balance changes, or account switches are implemented. The API key itself is not read-only, so keep credentials private.

## Setup
1. Register a Capital.com demo account, enable two-factor authentication, and create an API key with a separate custom password in Settings > API integrations.
2. In a Bash terminal in this directory, enter your credentials locally (do not put them into source code, chat, logs, or Git):

```bash
read -r -p 'Capital login: ' CAPITAL_IDENTIFIER
read -rs -p 'API key: ' CAPITAL_API_KEY; echo
read -rs -p 'API key custom password: ' CAPITAL_API_PASSWORD; echo
export CAPITAL_IDENTIFIER CAPITAL_API_KEY CAPITAL_API_PASSWORD
python -m unittest -v
python capital_demo.py discover
```

3. Review discovered markets and choose the exact account-specific epic; do not assume GOLD is present or that a futures variant is equivalent to a spot CFD. Example only if GOLD was returned:

```bash
python capital_demo.py specs GOLD
python capital_demo.py download GOLD 2026-07-31T00:00:00 2026-11-28T00:00:00
unset CAPITAL_IDENTIFIER CAPITAL_API_KEY CAPITAL_API_PASSWORD
```

All dates are UTC. End is exclusive. Repeat using the appropriate epics for each available metal. Optional `--resolution HOUR` (or MINUTE_5, MINUTE_15, MINUTE_30, HOUR_4, DAY) follows the download arguments. The global `--root` option precedes the command. History retention must be confirmed on the real demo account. Do not equate missing bars with market closures: cross-check trading hours and audit gaps. Nonempty pages are cached without overwrite; partial pages require a separate coverage audit and repair in a new dataset version. Empty pages are retried on rerun. Raw responses retain both bid and ask, UTC timestamps and reported volume. The reported volume is not assumed to be consolidated exchange volume. Hashes are returned for acquired pages; these alone are not completeness proof. Immutable publication requires a local filesystem supporting hard links.

## Integration boundaries
Use broker + product + epic + resolution as the series key. Keep quote sides separately; never fill missing candles with another broker's observations. Historical replay: long opens at ask and exits at bid, short opens at bid and exits at ask; quote-side stop/target tests are required. Account currency conversion, contract multiplier, fee schedule and min dealing size must be independently verified before sizing. Market specs are observations, not proof of their historical effective dates. The next steps are authenticated coverage validation, quote capture, broker-aware offline replay and demo order lifecycle qualification. None are completed by this package.

Documentation: https://open-api.capital.com/
