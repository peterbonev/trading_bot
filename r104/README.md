# R104 — JForex single-session authenticated sample
Dukascopy independently of pending cTrader application approval. Existing R102 DemoSession and R94 exporter reused. This is data-only code, not a broker-enforced read-only SDK permission. No order APIs.
Official SDK guide: https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/sdk-client/
SDK download: https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/download-jforex-sdk/
Account login: https://www.dukascopy.com/europe/english/forex/trading-login/

Use official SDK Maven project. Copy r101/DemoSession.java, r94/DukascopyHistory.java and r104/JForexProbe.java to the project's configured source directory. Compile using mvn compile dependency:copy-dependencies. Run from a private POSIX terminal:
```bash
umask 077
java -cp 'target/classes:target/dependency/*' JForexProbe /private/existing-parent/new-sample-dir
```
Replace path with your private writable directory, which must not yet exist; parent must exist. Use the existing demo login and masked password prompt or secure local process environment. Never put secrets in commands or repo. Optional DUKASCOPY_DEMO_ACCOUNT_ID adds identity check. Probe uses fixed HTTPS bootstrap and requires IEngine.Type.DEMO through existing session.verify. SDK may log independently; keep logs private. External process watchdog recommended if SDK stop/disconnect blocks. Sample interval [2026-11-27 12:00,12:10 UTC). Requires both instruments unique and nonempty. The AUTHENTICATED_DEMO_PASS marker is only after session identity verification; BOTH_METALS_SAMPLE_PASS only after both SDK exports and normal cleanup. A partially completed sample is not both-metals PASS. Export uses R94 validated CSV writer; run existing importer independently for each symbol before qualification. SDK_RETURNED does not prove complete market coverage or account-specific execution conditions.
Actual R104 environment: java and javac available, mvn unavailable. DNS EAI_AGAIN for platform.dukascopy.com, www.dukascopy.com, datafeed.dukascopy.com and repo.maven.apache.org. DUKASCOPY_DEMO_USERNAME/PASSWORD/ACCOUNT_ID absent. No broker authentication attempted. No real ticks, no orders.
Actual javac compilation and Java mock harness passed against locally authored signature stubs and mocked DemoSession/R94 writer: both symbols in required order; missing/duplicate symbol rejection; exact half-open window; demo-only verification call; empty sample rejection; two successful mock export calls. Not official SDK compilation of new probe, not full main or network test. Mock console markers are not broker evidence. Existing R102 official SDK compilation evidence is separate. Test harness temporary, not committed. No GitHub Actions.
Next: run on connected private runtime with official SDK and existing demo credentials. HOLD until actual evidence.
