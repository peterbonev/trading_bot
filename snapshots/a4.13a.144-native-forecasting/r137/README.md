# R137 — Java 8 versus Java 17 native demo feed qualification

Baseline R136 a78a9ad. ProductOS sandbox recreated. Restored Java 17/Maven and the official SDK 3.6.51/API 2.13.99 (50 resolved artifacts; 49 runtime binaries, excluding exact source classifier). Principal SDK jar digests match R114G. Existing pinned demo credentials synchronized from Secret Manager, .env private mode 0600 and untracked. No production gateway changes.

## Java 8 installation

Azul Zulu OpenJDK 1.8.0_514 (8.98.0.201-CA-linux64), package UUID ae652817-717d-4943-afdc-c7dc332553a0, obtained from official Azul metadata and CDN. Archive SHA256 matched vendor metadata: 16a4c55c3061ee41e94edb109f5aea1c55a2952d37e25e215d478b8347350860. Vendor SDK manifest Build-Jdk 1.8.0_201. Use maintained Java 8 rather than historical vulnerable update. Java 17 control Debian 17.0.21.1. Both use same headless JVM network options (IPv6 preference), account, demo bootstrap, SDK classpath, and private pipe/lease. Sequential sessions, no simultaneous account login. No orders.

## Actual tests, 2026-11-30

- Java8Probe compiled natively using Java 8 javac -source 8 -target 8. Four class SHA256 digests identical on Java 8 and Java 17 runs (recompiled deterministically by same javac):
  - Java8Probe.class 361803ec69ce7d4449c800201e3129fadad401fe16120e6c6a5eafe055d27bba
  - Java8Probe$1.class 33f3cd3c526a3c0a77e7250711d85bcb394ce2f74cc1b2882002018dd2e170da
  - Java8Probe$2.class a4ec131e1938732189ae8ce7cf529a2723214a20d26327fecb884d082c43b7cf
  - Java8Probe$Quote.class 3e8142038562153b49ced5db14737ca3cdeb00399e720f6509cedae7f5fe2ec6
- Java 8 quote test: actual authentication and subscription pass; TimeoutException during quote diagnostic after subscription (which endpoint/operation not isolated); disconnection confirmed; exit 2. Tick count not available from this incomplete test.
- Java 17 identical bytecode: actual auth/subscription pass, 40001 ms observation, quote timestamp unchanged, bid/ask unchanged, final age 42623 ms, zero ticks, four ten-second bars including one nonflat/positive-volume bar; local disconnect confirmed, exit 0.
- Java 8 CallbackProbe8: separate callback-only test, 40000 ms observation, zero quote requests, zero ticks, four flat zero-volume bars, verified demo account and subscription, local disconnect confirmed, exit 0. No Java 17 callback-only run in this stage. All three sanitized SDK log scans identified java.util.concurrent.TimeoutException, three Exception matches and zero matches for the tested network/TLS error categories. Log operation attribution unknown. Exit zero denotes diagnostic completion, not streaming success.
- Exact sanitized results in the three result files. No credentials, account identifiers, raw logs, or SDK archives committed.

## Decision
Java 8 works for demo authentication and strategy startup, but does not restore market tick streaming in ProductOS. Java generation alone is not sufficient to explain the observed freeze; not a controlled comparison of all JVM implementations or network environments. Do not migrate the entire gateway to Java 8 on this evidence. Existing gateway uses records, var, modern collections/filesystem APIs, switch expressions, and Java 16+ Unix-domain sockets; Java 8 would require explicit source and IPC redesign and qualification. Preserve Java 8 diagnostic as alternative runtime for independent host testing. Remaining gate: same SDK/account on conventional native Linux with IPv4/dual-stack and official desktop demo comparison; identify actual timeout operation. Execution HOLD.

Reproduce (fresh output paths, private secrets configured):
node r137/launch_runtime.cjs /tmp/r137/deps /tmp/r137/jdk8 /tmp/r137/jdk8
node r137/launch_runtime.cjs /tmp/r137/deps /tmp/r137/jdk8 /usr/lib/jvm/java-17-openjdk-amd64
node r137/launch_callbacks.cjs /tmp/r137/deps /tmp/r137/jdk8 /tmp/r137/jdk8

No GitHub Actions, polling cycle, order execution or production deployment. Runtime installation in ephemeral sandbox is not durable hosting.
