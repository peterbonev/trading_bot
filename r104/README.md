# R104 — JForex single-session authenticated sample
Dukascopy independently of pending cTrader application approval. Existing R102 DemoSession and R94 exporter reused. This is data-only code, not a broker-enforced read-only SDK permission. No order APIs.
Official SDK guide: https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/sdk-client/
SDK download: https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/download-jforex-sdk/
Account login: https://www.dukascopy.com/europe/english/forex/trading-login/

Use the official SDK Maven project and existing launcher. It resolves the SDK runtime dependencies and compiles only r101/DemoSession.java, r94/DukascopyHistory.java and r104/JForexProbe.java against the official SDK jars; bundled example sources are not compiled. Run from a private POSIX terminal:
```bash
umask 077
python r104/run_jforex.py --sdk /path/to/official-sdk-project --output "$HOME/jforex-private/new-sample-dir"
```
Replace the SDK path with the extracted official Maven project. The sample directory must not yet exist; its parent must be private (mode 0700). The existing demo credentials are entered through a masked local prompt. Never put secrets in commands or repo. Optional DUKASCOPY_DEMO_ACCOUNT_ID adds an identity check. The probe uses the fixed HTTPS bootstrap and requires IEngine.Type.DEMO through session verification. The launcher reduces SDK console logs to warnings/errors and places SDK state under the private output parent. Sample interval [2026-11-27 12:00,12:10 UTC). Requires both instruments unique and nonempty. AUTHENTICATED_DEMO_PASS is emitted only after session identity verification; BOTH_METALS_SAMPLE_PASS only after both SDK exports and normal cleanup. A partial sample is not a both-metals pass. Export uses the R94 validated CSV writer; run the existing importer independently for each symbol before qualification. SDK_RETURNED does not prove complete market coverage or account-specific execution conditions.
Actual R104 environment: java and javac available, mvn unavailable. DNS EAI_AGAIN for platform.dukascopy.com, www.dukascopy.com, datafeed.dukascopy.com and repo.maven.apache.org. DUKASCOPY_DEMO_USERNAME/PASSWORD/ACCOUNT_ID absent. No broker authentication attempted. No real ticks, no orders.
Actual javac compilation and Java mock harness passed against locally authored signature stubs and mocked DemoSession/R94 writer: both symbols in required order; missing/duplicate symbol rejection; exact half-open window; demo-only verification call; empty sample rejection; two successful mock export calls. Not official SDK compilation of new probe, not full main or network test. Mock console markers are not broker evidence. Existing R102 official SDK compilation evidence is separate. Test harness temporary, not committed. No GitHub Actions.
Next: run on connected private runtime with official SDK and existing demo credentials. HOLD until actual evidence.

## R104C follow-up

The later actual Dukascopy attempt, official SDK dependency compile, proxy/direct network diagnosis, sanitized broker response and current blocker are recorded in `reports/r104c/`. The current gate remains HOLD because no authenticated DEMO session was established.
