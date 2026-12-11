# R94 — Dukascopy history exporter and R93 importer

Research-only. Java exporter uses the demo URL and interactive credentials, exact symbol selection, and no order APIs. JForex IHistory.getTicks(Instrument,long,long) blocks until the requested data is loaded; both ends inclusive. Convert half-open [a,b) to getTicks(inst,a,b-1).
References: https://www.dukascopy.com/wiki/en/development/strategy-api/historical-data/history-ticks/
https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IHistory.html
https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/IClient.html

Fixed windows (suggested 1 hour, initial sample 10 min) bound memory use; reduce span if oversized, using a distinct dataset identifier. The exporter writes one ASCII CSV envelope with identity, interval, columns, and tick count footer; uses flushed temporary file and POSIX no-overwrite hard link. Existing exports are skipped as EXISTS_UNVERIFIED; the importer must validate them. Java SDK compilation and authentication not performed (SDK dependencies unavailable); no automated reconnect or bounded SDK-call timeout. POSIX filesystem required. No credentials in files. Dataset ID is chosen by operator, not verified account or contract identity. Full instrument specs still need to be captured. Raw file is an SDK-exported representation, not a network packet capture or signed broker evidence.

## Run after obtaining official JForex SDK
Copy DukascopyHistory.java into SDK Maven project source folder. Compile using actual SDK dependencies, then run in an interactive terminal on a connected POSIX machine:
```bash
mvn compile dependency:copy-dependencies
java -cp 'target/classes:target/dependency/*' DukascopyHistory /private/local_data/export XAUUSD demo_sample_v1 1795780800000 1795781400000 600000
```
From trading_bot root, import:
```bash
python r94/dukascopy_import.py --root local_data --source /private/local_data/export --symbol XAUUSD --dataset demo_sample_v1 --start-ms 1795780800000 --end-ms 1795781400000 --span-ms 600000
```
Repeat for XAGUSD. These epoch values describe 2026-11-27 12:00–12:10 UTC. Do not send secrets to chat or GitHub. Keep all exports in private ignored local_data or outside repository.

## Storage semantics
Importer validates both sides before publication: exact scaled integer prices and volumes at 1e8, no silent rounding; rejects crossing, ordering, window, malformed/footer and identity errors. Raw bytes retained immutably with SHA-256 linkage to both R93 streams. Same timestamp ticks retained. Pair receipt written only after both binary pages match raw records. Interrupted import resumes missing side; conflict/corruption blocks. The R93 complete leaf means a locally ingested SDK-returned page, not proven historical market coverage. Empty pages explicitly unqualified. Consumers must require paired receipt and calendar/coverage validation, not just individual leaf existence.

## Tests (executed locally, synthetic)
R94 Python import: 13/13; R93: 24/24; R92: 18/18; R91: 13/13. Total 68/68. Java source reviewed against JForex docs but not compiled or run with SDK. No authenticated market data, profitability or trading tests. No GitHub Actions.

Next R95: causal independent broker candle construction (M1/M5/M15/H1/H4/D1), distinguishing observed from missing/session-closed intervals; retain bid/ask separately and avoid future data. R96 calendar and coverage audit plus authenticated 10-minute sample before 120-day bulk acquisition. Metals first, then Forex and stocks. Existing $100 demo risk limits unchanged.
