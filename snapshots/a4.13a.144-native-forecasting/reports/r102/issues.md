# R102 issues and blockers

**Status as of 2026-11-28:** broker integration and strategy qualification remain **HOLD**. This report records issues supported by the R102 artifacts. “Not verified” means no evidence was obtained; it does not establish that a broker account, permission, or market-data service is unavailable.

## Blocking issues

| ID | Priority | Issue and evidence | Effect | Required next action |
|---|---|---|---|---|
| R102-I01 | Blocker | Broker transport is unavailable from this runtime. Preflight exit code was 2: Pepperstone TCP refused; Dukascopy TCP was unreachable; TLS was not reached (`environment.json`, `regression_results.json`). | Neither real broker session nor historical request can be tested here. | Use a private network/runtime that can reach both official endpoints; rerun `python r99/broker_preflight.py`. |
| R102-I02 | Blocker | No cTrader client ID, client secret, registered redirect URI, token, or account ID was present in the process environment. Existing app approval status is unknown (`environment.json`, `authentication_results.json`). | Pepperstone OAuth and account-bound read-only verification were not run. | Securely provision the existing approved app values; if not yet approved, complete official app approval and attended `accounts`-scope consent. |
| R102-I03 | Blocker | No Dukascopy demo username/password was present (`environment.json`, `authentication_results.json`). | Demo identity verification and history request were not run. | Provision the existing account credentials through approved secure storage or the masked local prompt. |
| R102-I04 | Blocker | No native broker tick evidence exists; all four broker/instrument datasets have acquisition `NOT_RUN`, and coverage is `NOT_MEASURED` (`acquisition_summary.json`, `coverage_summary.json`). | R103–R107 are not executable to completion; no profitability or $100 feasibility conclusion can be made. | After authenticating, collect and validate the four sample intervals, then resume the frozen evaluation acquisition. |
| R102-I05 | Blocker | CPU ONNX Runtime and pinned Timestral weights are unavailable (`environment.json`, `timestral_performance.json`). | No Timestral inference or A/B/C comparative evaluation was performed. | Install CPU ONNX Runtime in the private runtime and provide the verified pinned model weights outside tracked repository paths. |

## Implementation and security limitations

| ID | Priority | Issue and evidence | Effect | Required next action |
|---|---|---|---|---|
| R102-I06 | High | cTrader OAuth authorization has no state/CSRF binding. The audited official grant URL documents `client_id`, `redirect_uri`, `scope`, and optional `product`, but no `state`; the current implementation uses an attended manual redirect-code paste (`security_validation.json`). | Authorization relies on operator verification of the returned redirect/code; automated callback binding is not implemented. | Keep authorization attended and validate the exact registered redirect URI. Revisit binding if Spotware documents a supported mechanism. |
| R102-I07 | Medium | Rotated cTrader refresh tokens are process-local; no OS credential-store integration exists (`security_validation.json`). | A later process may require reauthorization; token rotation is not durably resumed. | Add secure OS-backed storage before unattended long-running use; retain manual reauthorization meanwhile. |
| R102-I08 | Medium | Neither integration has automatic bounded reconnect. Transport loss fails closed and history must be restarted from validated stored pages (`security_validation.json`). | Sessions do not self-heal during acquisition. | Add bounded reconnect and identity revalidation, or continue supervised restart/resume from immutable validated pages. |
| R102-I09 | Low | Dukascopy SDK's connect method requires a Java `String` password. Input `char[]` is cleared, but the immutable string remains until garbage collection (`security_validation.json`). | Password memory lifetime cannot be deterministically shortened through this SDK call. | Minimize lifetime/references and keep credentials process-local; reassess if SDK supplies a mutable-secret API. |

## Environment limitations

- `websocket-client` is absent, so the Python cTrader live transport path cannot run in this environment.
- Maven is absent. The three relevant Java sources nevertheless compiled successfully against official Dukascopy SDK 3.6.51/API 2.13.99 using the bundled JDK compiler module; this does not prove a live session.
- Default DNS resolution failed. A temporary network-enabled diagnostic resolved broker DNS but still could not establish broker TCP connectivity.

## Verified work and closed defects

- Fixed the cTrader authorization-code exchange method, refresh method, heartbeat envelope, send-path order-message bypass, and handling of optional Proto2 defaults.
- Added Dukascopy `IEngine.Type.DEMO` identity checks around history requests.
- Targeted suites: **73 passed, 0 failed**; Python compilation passed; official Dukascopy SDK compilation passed; Java mock harness passed. These are local tests/compile checks, not authenticated-demo passes (`regression_results.json`).
- No demo/live orders were sent. GitHub Actions were not used.

## Qualification impact

Both brokers are **HOLD / NOT_VERIFIED** for actual authentication. All four tick datasets, all contract specifications, Timestral performance, and all twelve strategy experiments remain unmeasured. Net profitability, execution risk, and $100 micro-account feasibility therefore remain **NOT_MEASURED**. No result should be presented as a strategy pass or failure until the blocked evidence is collected and independently reconciled.

**Next executable operation:** on a broker-reachable private runtime, provision the existing credentials securely, rerun `python r99/broker_preflight.py`, then perform Pepperstone read-only OAuth/account verification and Dukascopy demo identity verification before starting the four sample acquisitions.
