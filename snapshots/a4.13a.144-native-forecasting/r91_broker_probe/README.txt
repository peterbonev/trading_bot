R90 Dukascopy demo-only connectivity and data probe

Download the current official JForex SDK Maven project:
https://www.dukascopy.com/wiki/en/development/get-started-api/use-jforex-sdk/download-jforex-sdk/
Use its current dependency versions, not an outdated fixed version from a tutorial.
Copy DemoProbe.java into the SDK Maven project's configured Java source folder (often src or src/main/java). Build with Maven and use dependency:copy-dependencies to obtain runtime jars. Run from an interactive terminal, with the project's compiled classes and dependencies on the Java classpath, e.g.:

mvn compile dependency:copy-dependencies
java -cp 'target/classes:target/dependency/*' DemoProbe

Windows PowerShell classpath: java -cp 'target/classes;target/dependency/*' DemoProbe

Enter the demo credentials when prompted. The program does not save credentials or invoke order APIs. Outputs instrument names and 10 minutes of gold/silver bid/ask tick samples from 2026-11-27 12:00 UTC. No credentials in the archive. Keep the SDK and its logs private; rotate any credentials already shared.

Status: authored against public SDK docs; not compiled with actual SDK or authenticated. The execution environment had Java 21 but no Maven and could not resolve the broker hosts. SDK version compatibility and history availability still require a connected test. Official SDK URL from public docs uses demo_3; HTTPS availability requires verification.
