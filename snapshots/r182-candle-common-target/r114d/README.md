# R114D — official SDK qualification launcher (operational HOLD)

Base branch r114b-event-driven-session at 2284cf5f713975c78a46b5f75683054a64f59971. Main and operator's R114 workspace untouched. R114B/C Java source unchanged.

New launcher uses either the existing trusted official resolved runtime jars (--deps) or the extracted official SDK Maven project (--sdk). Copies jars privately, rejects missing/mixed SDK 3.6.51 and API 2.13.99 jar filenames, checks zip format, compiles Java 17 target using the JDK selected by JAVA_HOME, prints SHA256 of copied runtime jars and launches JForexPersistent in a private temporary home. File names and digests do not authenticate jars; operator must establish official origin and use a trusted Maven configuration. The precise jar names must be verified on the laptop, not renamed to pass the check. The original POM is unchanged; only the known Dukascopy HTTP repository prefix is rewritten to HTTPS in a temporary copy. Maven and compilation run with DUKASCOPY_* environment variables removed. Actual launch uses private TTY and masked Java credential prompt, optional expected account ID only. No session-wide timeout, balance polling, periodic monitoring, automatic service restart or orders. The existing Java one-shot attempt deadline remains. No GitHub Actions.

Actual sandbox preflight: OpenJDK 21.0.12.1, Maven not found, SDK jars not found in inspected local directories, getent hosts failed for www.dukascopy.com, repo.maven.apache.org and github.com. No actual SDK build or login performed. Executed locally: cd r114d && python -m unittest -q test_launcher -> 8 tests PASS (0.017s); python -m py_compile run_persistent.py test_launcher.py PASS. Mock subprocess and artificial ZIP fixtures test launcher logic only; the SDK_CLASSPATH_COMPILE_PASS printed by test fixture is not actual SDK compilation. Local git blob hashes match remote: launcher 9d719d3967518c6f82a172184801b1e6251e122b, test 1adf77be56f29f2735a38a08ee7f07728883777a. Prior R114B/C assertions not rerun.

## Laptop commands
Preserve dirty main; fetch branch, use separate worktree:
```bash
git fetch origin r114b-event-driven-session
git worktree add --detach ../trading-r114d origin/r114b-event-driven-session
cd ../trading-r114d
export JAVA_HOME=/usr/lib/jvm/temurin-25-jdk-amd64
python3 r114d/run_persistent.py --sdk /tmp/r114-jforex/sdk --compile-only
```
If SDK directory no longer exists, use actual extracted project path. Alternatively point --deps to a previously resolved trusted directory of the full runtime dependency jars; avoid resolving twice if available. After compilation succeeds run the same command without --compile-only from a private operator TTY. R114C ACCOUNT_STATUS READY must be accompanied by actual verified demo session and broker account callback; initial context may be last known account state, so separately observe onAccount update. No credentials or raw account balances in report. Ctrl-C to stop. Do not start a second broker client against the same dedicated session.

## Recovery limitations
Official IClient reconnect is asynchronous, and vendor documentation recommends full connect on another disconnect after fast recovery fails. The callback has no attempt ID. Existing R114C refuses ambiguous overlapping requests; a failed already-issued fast attempt can end in HOLD rather than unattended full reauthentication. Need actual callback evidence before relaxing that condition. IContext.getAccount is last known data; SDK account values may lag. Sources:
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/system/IClient.html
- https://www.dukascopy.com/wiki/en/development/strategy-api/other-aspects/disconnecting/
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IAccount.html
- https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/IContext.html

Next: official SDK compile, actual demo authentication/account callback, controlled operator-authorized local outage and recovery callback sequence (including onStop ordering), safe fallback, then actual 24-hour endurance. No unattended deployment yet. Do not repeat synthetic infrastructure as substitute for these missing operational gates.
