# Implementation plan — Options trader to production deployment

Historical plan baseline: 2026-12-18; original dev b3efd4241fdcad0ea977c0abc1339d2df1581d93; implementation reference 8b7979649114a10839f57b9789f67d0e133ea4d7 (DSE.17). This is an executable backlog, not a declaration of qualification. Reconcile against newer source and evidence each time it is resumed. Read [AGENTS.md](AGENTS.md), [SKILLS.md](SKILLS.md), [DSE.17 qualification](research/dse17/QUALIFICATION.md) and [canonical integration checkpoint](docs/integration-checkpoint.md).

## Current reconciliation — 2026-12-23

**Terminal status: `PRODUCTION_HOLD — EXTERNAL_DEPENDENCIES`.** Development remains active on `dev`; no order authority, promotion or activation is implied.

### Repository audit (before this plan-only commit)

- Audited remote `dev`: `e1441e1d4ea7f80968792e8f43c62206d6940871`; remote `main`: `85e7e6ea45a5818ce33de96459ad7024745fa2d0`. GitHub comparison shows main 5 commits ahead and dev 0 ahead; merge base is the audited dev SHA. This supersedes historical head values in older reports. The audit did not modify main.
- Main-only delta: six .idea paths and `tests/integration/indicator_parity.mjs` (2 additions, 5 deletions). Main has reverted the asynchronous child-drain harness to spawnSync; DSE.18's qualification describes the earlier synchronous harness deadlock. Treat as a potential regression, not a freshly reproduced failure. Do not blanket merge, revert, reset, force-push or promote; preserve unrelated IDE changes. Inspect the intended main-only fix, reproduce both harnesses with bounded timeout and carry forward only reviewed non-regressing changes on dev. Reconcile branch lineage again before qualification.
- Evidence inspected: [canonical integration checkpoint](docs/integration-checkpoint.md), [DSE.18 qualification](research/dse18/QUALIFICATION.md), [DSE.17 qualification](research/dse17/QUALIFICATION.md), [M09–M11 qualification](docs/m09-m11-qualification.md), [CMake targets](CMakeLists.txt), [recovery verifier](research/dse18/recover18.py), [controller](scripts/development_loop.py), [release verifier](scripts/qualification_verifier.py), and both branch versions of the indicator test. Direct Git access from this session failed TLS certificate validation; remote read/compare via authorized GitHub connector succeeded. No local checkout or new test execution in this documentation audit; numerical results below are previously executed, repository-reported evidence, not independent reruns on the current heads. No new training or broker access.

### Current gate matrix (full release gate remains open unless explicitly evidenced)

| Milestone | Verified scope / reported component state | Remaining gate and next action |
|---|---|---|
| M00 | Remote audit; historical build restoration and test passes; recovery verifier exists | BLOCKED pending exact predecessor recovery; P0 branch/harness reconciliation and clean reproducible baseline |
| M01 | DSE18.1 C11/Python causal-evidence parity and DSE18.2 synthetic corpus/trainer mechanics COMPONENT PASS | DSE18.3 actual ten-bank multi-seed training BLOCKED; 18.4 independent joint holdout and 18.5 full native model parity NOT EXECUTED |
| M02 | M02.1–M02.11 COMPONENT PASS: TBRATIO2 native/offline/calendar, Fibonacci/harmonics, Elliott, five-bar pivots, ontology, correlation/cointegration, ATR/EWMA/proximity, cross-instrument contradiction, cross-frame proposals | Close canonical end-to-end proposal/feature ABI parity, actual warm-up/session/provider evidence and standard/DSE inference binding; do not rebuild completed isolated components |
| M03 | Existing native adapters/receipt infrastructure; actual pinned HyperROOT dependency remains missing | BLOCKED/HOLD: native positive admission, negative invalidation, durable atomic settlement, protected retention, integrated Shadow Node/consultant and reference parity |
| M04 | 26 verified Binance archives / 5,760 M1 bars; 2,880 exact overlaps deduplicated; native mathematical parity only; cTrader data-only/provenance contracts 46/46 | HOLD: authentic authorized EUR/USD and XAU/USD broker-specific bid/ask histories, costs and purged holdouts; Binance BTCUSDT is historical ingestion evidence only, not a Forex/metals training proxy |
| M05 | DSE17 historical synthetic training; DSE18 trainer mechanics only | BLOCKED: recover exact weights, prove symmetric ABI migration and train broker-specific banks on qualified data |
| M06 | DSE17 joint FAIL; reference proposals and diagnostics only | HOLD: independent real-market economics, single-router comparison, risk/coverage/accuracy criteria |
| M07 | Component guard/authority and native lifecycle test evidence | HOLD: actual protected monotonic retention, signed broker/model binding and integrated immutable candidate risk policy |
| M08 | Component lifecycle/reconciliation/journal/fault coverage | HOLD: native dependency, actual storage/recovery, broker reconciliation and durable full-path 100k-event qualification |
| M09 | Reported Release 110/110 combined; ASan/UBSan 110/110 combined (LSan disabled); stable-only 30/30 combined; fault modules 12/12; security 7/7 over 434 files; benchmark 14/14 component metrics | COMPONENT PASS only; socket EPERM was separately rerun successfully outside sandbox. Physical storage/durability, full prerequisites, approved budgets and current-head repeat HOLD |
| M10 | Read-only journal and TBQSEQ01 replay COMPONENT PASS; 6/6 focused Release and sanitizer tests, synthetic 15,361 quotes / 57 rejected eligible decisions / 56 resolved hypothetical outcomes / 1 pending | HOLD: canonical mathematical and qualified expert decisions at identical causal origins, real authorized observations, independent economic/drift campaign; no order path |
| M11 | Mock lifecycle and account-scoped authorization COMPONENT PASS; cTrader offline demo lifecycle 18/18 | AUTHORIZATION REQUIRED for real demo; prove actual fills, SL/TP amendment after fill, reconciliation, kill switch and meaningful campaign only after M10 gates |
| M12 | Controller/verifier 31/31 reported; release structure exists | HOLD: independently verified M00–M12 evidence and immutable RC package, actual recovery, monitoring, rollback and operator review |
| M13 | No release or activation evidence | HOLD: separate explicit promotion/deployment and live activation approvals |

Repository benchmark report: target Ryzen 7 5700U, max RSS 7,812 KiB, shadow pipeline p99 9.408720 ms, journal append p99 0.010069 ms and verify p99 0.106643 ms. These are research component budgets, not approved production limits or proof of physical SSD durability.

### P0 recovery — newly located candidate archives

Metadata search on 2026-12-23 located the following exact filenames under the user's saved **Options trader** project. Availability by title is not hash verification, content validation or local recovery. Do not put these binary archives/weights into Git.

| Candidate archive | Bytes | Required SHA-256 / admission check |
|---|---:|---|
| DSE16_symmetric_experts_trained.zip | 9,111,272 | `6f0a62aeea6cc3e3f255db629f7ad430807d52b1aaa3adfb31d0c89d91bd2898` |
| DSE7_training_corpus.zip | 236,321,943 | `11a00317b8d7979e1de596185bff8f029d86be233370a311bee03722c893e6f9` |
| DSE8_symmetric_experts.zip | 41,947,552 | `b10dcc4dffd0a46bc0570f392bcd1711a01b28126c4d629bd8808a5b9eb57c6d` |
| DSE17_symmetric_disaster_training.zip | 10,853,115 | Compare extracted contents against the pinned repository DSE17 SHA256SUMS (56 entries), not an archive-generated substitute |

- [ ] Materialize these four candidates through authorized storage transfer into an isolated recovery area; record actual bytes, transfer receipt and SHA-256. Scan ZIP paths, symlinks, duplicate/conflicting names and expansion bounds before extraction. No execution of recovered scripts until review. Compare and reconstruct DSE17 in a disposable directory against the pinned dev manifest; verify 56/56 (previous 29 verified / 27 missing / 0 mismatches), including ten weight banks, norm3.npz, raw/final parity witnesses and training/native/qualification logs.
- [ ] Run `python3 research/dse18/recover18.py --artifact-dir <authorized-archive-dir> --dse17-dir <verified-extracted-dse17-dir>`; require exit 0 and complete=true. Record hashes and report; if mismatch, quarantine and seek exact originals, never regenerate them as recovered evidence. If only some files are available, report scoped recovery and keep downstream gates blocked.
- [ ] In a separate reviewed disposable worktree reproduce frozen DSE17 verification first, then training/calibration with exact DSE16/DSE7/DSE8 dependencies. Do not overwrite archived evidence or retune on its final holdout. DSE18 migration: 2580 to 2681 inputs; reported per-expert parameters 169,392 to 175,856; validate corresponding standard/DSE capacity equality, complete versioned feature ABI and end-to-end parity before loading any trained model. No real DSE18 weights or joint qualification currently evidenced.

### Ordered next execution slices (not a new architecture)

| Order | Priority | Executable slice | Completion evidence |
|---|---|---|---|
| 1 | P0 | Reconcile dev/main, bound indicator parity harness regression check, retrieve candidate DSE archives | Exact heads, review of main-only delta, test result, verified recovery report |
| 2 | P0 | DSE17 immutable reproduction then DSE18.3–18.5 real ten-bank multi-seed training, locked fresh holdout and full native inference parity | Weight/normalizer/ABI hashes, incumbent ablations, joint per-environment gates; iterate DSE19+ if FAIL |
| 3 | P0 | M02.12 canonical causal strategy-to-proposal-to-expert input bridge; independently advance M03 actual HyperROOT integration wherever dependencies exist | Same-origin replay against offline mathematical/feature references, causality mutation and unknown/stale veto tests, authenticated native integration when available |
| 4 | P0 | M04 authorized broker-specific cost and bid/ask corpora; M05 sequential per-provider training and M06 independent single-orchestrator comparison | Licensed manifest, purged splits, signed weights, economic/coverage/accuracy/safety gates on untouched real-market observations |
| 5 | P1 | M07/M08 protected model/risk authority and lifecycle/retention closure; M09 repeat all tests and physical qualification | Adversarial/rollback/restart evidence, actual SSD/100k-event durability, approved budgets and all current-candidate regressions |
| 6 | P1 | M10.3 canonical shadow decision replay (can start independently while DSE or data is blocked); then actual authorized read-only campaign | Exact same origins, proposal/expert/freeze reason parity, outcome causality, read-only/no-order symbols, immutable verified journal; authentic campaign only after prerequisites |
| 7 | P1/P2 | M11 authorized demo campaign, M12 reproducible release and review, M13 operator-controlled deployment disabled by default | Account-specific approvals and actual demo evidence; independently verified TBRC-MANIFEST-1; separate promotion and activation approvals |

When archives cannot be recovered immediately, continue the independent M02.12/M03 and M10.3 slices, not new transport or crypto scope. Use the existing M-LOOP only when an operator starts it; no implicit background supervisor. Preserve every original exit requirement below. Do not equate reported engineering correctness with authentic economic qualification.

## 0. Baseline and critical path (historical DSE.17 reference)

DSE.17 reports all ten banks retrained, synthetic total 127,600 origins (35,200 training, 13,200 validation, 39,600 calibration, 39,600 untouched final test). Prepared-feature native decision comparisons 768/768 agree. Safety candidate mean/worst normal coverage 97.17%/95.17%; mean normal utility .18696 vs .19217 frozen mathematical reference; economic gate 0/6 environments, safety gate 0/6. Disaster/losing/collapse admissions 10,177/5,554/531 versus DSE16 broad 12,662/7,122/779. Strict DSE16 aggregate collapse limit 481; per-environment predecessor minima are authoritative. These are synthetic metrics, not market profitability, and reported runs are not independently rerun by this plan. No joint policy is authorized.

Critical path: M00 -> M01 -> M02/M03 -> M04/M05 -> M06 -> M07/M08 -> M09 -> M10 -> M11 -> M12 -> M13.
Independent work can proceed when a dependency blocks a specific result, but never mark the downstream gate PASS before its prerequisites. No transport expansion unless necessary for a documented release blocker. No GitHub Actions. No crypto expansion. Python offline only; C11 CPU-first production. Keep one orchestrator, equal DSE/standard capacity, broker-specific weights. Keep ARIMA and 3D-Argmax training supervision offline; separately qualify any established native deterministic ranking contract.

## Milestone M00 — recover and lock baseline (P0; partial build / recovery BLOCKED)
- [x] Remote head comparison, evidence and selected canonical CMake target reconciliation (2026-12-23 documentation audit only).
- [ ] Reconcile local clean/dirty worktree, nested instructions and main-only indicator harness regression; repeat remote head check and clean baseline tests before implementation.
- [ ] Recover DSE17 model bank, normalizer, locked policy, witnesses and exact DSE16/DSE7/DSE8 prerequisites from authorized artifacts; verify manifests, archive safety and identities. Preserve immutable predecessor snapshots.
- [ ] Reproduce documented DSE17 native verify suite and calibration/training only where prerequisites are available; record exact commands, failures and environment. Compare original frozen reference, DSE8, DSE16 broad/strict, DSE17 safety/economic.
- [ ] Build canonical Release/Debug sanitizer/stable-only targets and offline training tests. Inventory missing dependencies and distinguish research-only modules from canonical integration.
Exit: BASELINE_REPRODUCED or explicit scoped BLOCKED; manifest of recovered/missing artifacts, dated gate matrix, next reproducible task. Do not mark prior reported PASS as independently reproduced.

## M01 — DSE.18 causal disaster reasoning (P0; partial component PASS; training BLOCKED)
- [x] DSE18.1 COMPONENT PASS (reported native/Python evidence tests): causal persistence of signal collapse; cross-timeframe corroboration and contradiction, bounded features, valid/unknown distinction. Prove no future/label leakage with mutation tests.
- [x] DSE18.2 COMPONENT PASS (reported synthetic corpus/trainer mechanics): matched positive and high-utility normal hard negatives, worst-environment false-veto optimization, separate economic/risk heads, versioned 2681-input migration mechanics.
- [ ] Establish actual recovered-bank migration and matched standard/DSE capacity/feature ABI parity; no trained DSE18 bank yet.
- [ ] DSE18.3: train/recheck each of ten independent experts, at least multiple preregistered seeds; frozen incumbent vs challenger, report gradient checks, selection on validation, weight and policy ablations.
- [ ] DSE18.4: lock policy using calibration only; evaluate a fresh independent holdout; retire any holdout used for design changes. Qualify per seed/environment/family and separate hidden/unobservable cases.
- [ ] DSE18.5: native finite-input, feature/normalizer/logit/decision parity; all-family veto, invalid evidence, stale permits, reducing-only exits and recovery. Keep existing guard as final authority.
Exit: all ten trained/verified, >=95% normal trading coverage in every eligible independent environment; normal net utility per eligible origin >= mathematical reference in every environment; total/losing disaster admissions no worse than DSE16 broad, collapse admissions <= per-environment min(DSE16 broad, strict, DSE8), zero new entries in independently confirmed danger or invalid essential evidence. If infeasible, diagnose observability and economic loss, improve features and repeat DSE.19+; do not lower gates or authorize candidate. Synthetic qualification only COMPONENT PASS.

## M02 — native mathematical feature/strategy closure (P0; M02.1–M02.11 component PASS)
- [x] Reported M02.1–M02.11 implemented and component-tested; use the current gate matrix and canonical CMake targets as the inventory.
- [ ] Reconcile R180/TB_ME2 feature/schema and native streaming indicator implementation at the integrated boundary; audit existing contracts before adding interfaces. M02.12 is the next proposed slice, not implemented.
- [ ] Complete causal multi-timeframe candles/ratios and actual trading-bar progression, calendar-aware gaps, H1 mapping 60 M1/12 M5/4 M15/2 M30/1 H1, H4 context and rolling M1 guard. No fabricated closed candles; explicitly handle warm-up MA200.
- [ ] Complete and deduplicate existing strategy ontology: Fibonacci, harmonic/Elliott, MA25/50/100/200, MACD/RSI/Momentum/Bollinger, ATR/EWMA, trend/reversal, breakout/mean reversion, correlation/cointegration. Mathematical equivalence, validity intervals, strategy/instrument identity and evidence.
- [ ] Implement causal volatility normalization, structural proximity, uncertainty and economic bounds; integrate native DSE feature extraction matching frozen prepared ABI and validity flags.
Exit: exact causal contract and decision parity vs independent references (declared numeric tolerances), irregular sessions/gap/warm-up/NaN/out-of-order/missing input tests, full native build and predecessor regression PASS. Document supported vs unqualified strategy coverage.

## M03 — HF-X/HyperROOT and protective market behavior validator (P0; M02 contracts)
- [ ] Recover actual native storage/recognition interfaces and qualify dependency builds. Strategy-specific and market-maker-specific positive profitable-pattern roots, negative-pattern invalidation retaining append-only audit history, structural proximity and durable atomic settlement. No mock counted as integration.
- [ ] Qualify idempotent admission, negative outcomes, duplicate settlement, interruption/restart, stale authority, independent receipt conservation and actual native Node publication.
- [ ] Complete immutable Shadow Node expected behavior benchmark, causal divergence from observed behavior, bounded protective SL/TP proposals, position consultant and deterministic risk guard.
- [ ] Recover offline 3D-Argmax/ARIMA corpus supervision and reference parity; no live forecasting dependency introduced. Qualify any separately established native mathematical ranking ABI, scalar/SIMD and exact decisions.
Exit: real native integration and persistence tests PASS; risk-reducing policy only under freeze, no authorization through research acceptance.

## M04 — authentic provider corpora (P0; target-market data HOLD)
- [ ] Inventory authorized local sources for EUR/USD and XAU/USD first, GBP/USD only when supported. Prioritize existing brokers (Dukascopy, Pepperstone, IC Markets or other approved sources) with attributable bid/ask and actual costs. No fabricated prices, crypto proxy or unverifiable source.
- [ ] Verify raw provenance, contract identity, timestamps/spreads, duplicate and missing observations, scheduled closures, volatility/disaster coverage, history sufficiency for every timeframe and MA200.
- [ ] Reuse existing TBQSEQ01/provider normalization and native aggregation; verify parity, not redesign transport.
- [ ] Produce immutable manifests: broker, instrument, time range, licensing/authorization, hashes, preprocessing, session calendar, costs, feature/target horizons, split IDs; chronological purged train/validation/calibration/test with embargo and separately locked disaster holdout. Fit normalizers on train only.
- [ ] If acquisition is blocked here, produce exact offline local-machine preparation commands and gate reports; do not begin authentic-data training until corpus qualification.
Exit: independent authentic provider corpus PASS per instrument/broker; representative high-volatility/disaster regimes and sufficient predeclared samples. No claim of live prevalence from balanced synthetic data.

## M05 — standard and disaster expert training (P0; M01/M02/M04)
- [ ] Train market makers sequentially; separate weights, feature manifests and normalizers. Independent M1/M5/M15/M30/H1/H4 specialization with causal contextual input and equal corresponding DSE capacity.
- [ ] Use deterministic residual baseline, unresolved configurations, positive/negative return magnitudes and distributions, quantile uncertainty, within-origin ranking, minimax cost-adjusted economic utility; conservative TP/SL proposals.
- [ ] Compare incumbent and candidate for multiple seeds and rolling validation; retain stronger model when challenger fails. No promotion of unqualified weights; keep holdouts offline and immutable.
- [ ] Export authenticated versioned weight banks with finite/shape/ABI checks; native vs offline parity on independent witnesses. Document parameter counts, training cost and CPU inference.
Exit: broker-specific standard and DSE banks trained/verified; evidence for each, no future leakage; within-provider test and cross-provider robustness separately reported (no universal weight assumption).

## M06 — single orchestrator and independent economic qualification (P0; M03/M05)
- [ ] Compare D/E/F architectures and mathematical baseline with equal training/computation budgets, fixed candidate proposals, fresh rolling test and ablations. One common router; model selection only from validation.
- [ ] Implement deterministic veto precedence, cross-expert contradiction, conditional reliability and calibrated uncertainty; conditional inverse only with independent cost-positive evidence. Freeze instead of speculative reversal. Recovery requires fresh corroboration and account reconciliation.
- [ ] Lock eligibility, coverage denominator, confidence and economic targets before final tests: >=95% normal trading coverage each environment; >=85% accepted XAU/USD directional accuracy (report other instruments separately); report abstentions and decision coverage separately. No normal-utility regression and positive authentic net cost-adjusted economics, including stress scenarios.
- [ ] Obtain operator-approved drawdown, tail-loss, exposure/position limits, statistical sample-size/confidence and stressed-cost thresholds before final qualification. No invented production risk parameters or post-hoc relaxation.
- [ ] Use same origins and realistic commissions, bid/ask, slippage/latency/gaps across competitors; report per-trade and per-origin economics, uncertainty, drawdown, loss streaks and adverse regimes. Retain baseline if model not superior; fail/HOLD if mandatory gates unmet.
Exit: joint authentic real-market qualification per approved broker/instrument/regime, including DSE safety, non-regression, meaningful coverage and net economics. No guarantee of future profitability.

## M07 — mandatory risk and protected model authority (P1; M02/M03/M06 contracts)
- [ ] Bind immutable model/normalizer/feature identity, signed manifest, independent retained validity/revocation/monotonic generation checks and protected signer/loader. Reject forged, expired, malformed, rolled-back models/evidence.
- [ ] Mandatory TP/SL, exposure/margin, risk limits, quote freshness, spread/slippage veto, cross-position correlation, intraday/session rules, three-consecutive-loss stop, manual kill switch. Prevent all new entries on confirmed danger, unresolved state and invalid mandatory evidence. Broker constraints verified separately.
- [ ] Implement qualified router reassessment without automatic activation; reducing-only action proof and independent permission during freeze, prevent widening risk. Test concurrent prepare/commit, stale permits, malformed input, fail-closed restart, interrupted authority publication and privilege separation.
Exit: protected authority and risk guard PASS; no order permission from shadow acceptance, raw caller-supplied evidence or unqualified weights.

## M08 — native order lifecycle and reconciliation (P1; M03/M07)
- [ ] Close existing V2 lifecycle/receipt integration and broker-specific reservation, account identity and authorization; no unrelated transport redesign.
- [ ] Test unique intent, quote-state BID/ASK parity, reservation, acknowledgement, rejection, cancellation, multi/partial fills, protective changes, idempotency, external durable head and fill-to-position reconstruction. Reconcile observed broker truth before permitting new entries.
- [ ] Reproduce interruption/restart and externally protected retention tests; 100k-event durable benchmark, storage faults, stale/reordered/duplicate observations, process death, transactional recovery, no phantom exposure.
- [ ] No actual order submission in component tests; use test harnesses and mock broker only for component evidence. Actual broker lifecycle must be qualified in demo milestone.
Exit: native simulated lifecycle/authority/settlement PASS; actual broker reconciliation remains gate for M11.

## M09 — full-system engineering qualification (P1; reported component PASS, physical/prerequisite HOLD)
- [ ] Clean Release, Debug ASan/UBSan, stable-only and offline trainer tests; full CTest and predecessor regression, scalar/SIMD, native/reference parity, thread safety/static analysis, resource exhaustion/failure injection. Explicitly record disabled checks.
- [ ] Benchmark target Ryzen 7 5700U and physical SSD, inference and complete decision p50/p95/p99 latency, throughput, peak/steady memory, durable journal and recovery; predefine hardware budgets before final testing. Virtualized results are component-only.
- [ ] Security review: signed artifacts, secrets outside Git/logs, least privilege/no withdrawal permissions, separate demo/prod identities, protected risk config, dependency integrity, monitoring alerts. Test actual kill switch and restart fail-closed.
Exit: full system evidence PASS on intended deployment environment, no mandatory missing dependency or physical qualification.

## M10 — read-only shadow deployment (P1; component PASS, genuine campaign HOLD)
- [x] Reported native read-only service, durable hash-chained journal, TBQSEQ01 causal replay and independent journal verifier implemented and component-tested (synthetic only).
- [ ] M10.3: extend replay to integrated causal mathematical proposal/qualified model decisions, preserve missing/invalid evidence freezes, prove same-origin reference parity and journal semantics.
- [ ] Consume authorized authentic observations, log candidate decisions/freeze reasons, realistic executable quotes/costs, latency and hypothetical outcomes; no order authority or live trading credentials.
- [ ] Compare historical and shadow signals, model identity, drift, risk coverage, economics and reconciliation. Predefine sample/regime and time coverage before running. Investigate discrepancies without reusing final holdouts for calibration.
Exit: shadow operational/economic gates PASS; no order authority, all material issues closed.

## M11 — authorized demo execution qualification (P1; mock component PASS, actual demo authorization required)
- [x] Reported offline mock-only lifecycle adapter, account-scoped gate and cTrader protection-pending freeze/SLTP amendment tests (18/18); no actual broker connectivity.
- [ ] Obtain explicit account-specific demo authorization, validate broker identity/contract/risk constraints and confirm credentials cannot access real funds. No live credentials.
- [ ] Verify actual demo acknowledgements, partial fills where supported, cancellation/rejection, position reconciliation, mandatory protection, reconnect and restart, freeze, kill switch and rollback. Log cost/slippage and compare permitted order proposal to actual result.
- [ ] Meet predeclared meaningful sample and regime duration, independent monitoring and economic/operational limits; no extrapolation from a few profitable demo orders.
Exit: authorized demo evidence PASS; if any material discrepancy, freeze and return to appropriate milestone.

## M12 — production release candidate and deployment rehearsal (P2; M09–M11)
- [ ] Package reproducible C11 executable, dependencies, exact signed weight/normalizer manifests, broker/config schemas, approved risk limits, and immutable qualification evidence. Keep optional web dashboard independent of native runtime.
- [ ] Versioned service definitions, monitoring/alerts, access permissions, credential injection procedure, backups, restore, rollback, incident playbook and operator runbook. Test downgrade/rollback authorization without allowing stale revoked weights; default live submissions disabled.
- [ ] Rehearse release in non-production, verify package hashes, recovery and kill switch. Freeze release candidate SHA and artifact manifest. Audit every prior gate against exact artifacts (changes to models/limits invalidate applicable evidence).
Exit: RC_READY only after every mandatory gate passes and operator reviews the evidence. No automatic main promotion.

## M13 — production deployment and controlled activation (P2; M12; two separate explicit approvals)
- [ ] Operator approves exact candidate SHA and authorized production deployment. Promote main by approved non-forced process; verify remote main and artifact integrity. Deploy with order submission disabled.
- [ ] Verify live-disabled boot, environment and account identity, monitoring, approved risk limits, protected loaders and kill-switch readiness; enforce independent credentials and authorized configuration.
- [ ] Obtain separate explicit operator authorization for real-money activation, account/instrument, exposure and loss constraints. No activity implied by engineering approval. Activation must be operator-controlled.
- [ ] Monitor order/position reconciliation, errors, drift and risk in authorized mode. Any unresolved state or limit breach freezes new entries, permits independently authorized reducing operations only, and triggers incident review. Rollback to qualified permitted version or safe stopped state. No unsupervised model promotion.
Exit: PRODUCTION_DEPLOYED_DISABLED or, only with explicit activation and operational verification, PRODUCTION_ACTIVE. Never infer authorization from preceding stages.

## Tracking and continuation

Priorities P0 decision/corpus/economic closure; P1 safety/execution/qualification; P2 release/deployment. M00–M13 are new planning identifiers and do not replace predecessor stage numbers. Current statuses: use the dated reconciliation matrix above; M00 exact recovery BLOCKED, M01 real training BLOCKED, M02/M09/M10/M11 component progress, M03–M08 and M12–M13 mandatory gates HOLD or BLOCKED. DSE17 joint FAIL remains authoritative. No percentage-complete estimate based on number of tasks: failed gates and external evidence dominate calendar duration.

After each stage create a durable evidence report with baseline SHA, sources, commands/exit codes, corpus/split/model identities, metrics and scope, assumptions, predecessor regression, unresolved gates, next task and remote commit. Use PASS/COMPONENT PASS/FAIL/HOLD/BLOCKED/UNVERIFIED/NOT EXECUTED. Commit actual sources, tests, reports and manifests on dev, non-force push, verify remote. Keep main unchanged until approved. Continue independent tasks when local market data, physical hardware or authorization is blocked; never fabricate completion. No release without authentic economic and safety evidence.

Immediate next: P0 branch/harness reconciliation and authorized materialization/hash recovery of the four newly located DSE candidates; if complete, reproduce frozen DSE17 and run actual DSE18.3–18.5. If blocked, advance M02.12/M03 and M10.3 canonical decision replay without inventing evidence. Follow the ordered execution slices above.


## Automatic development and release-gate loop — M-LOOP (active)

The executable coordinator is scripts/development_loop.py, with independent evidence verification in scripts/qualification_verifier.py, tested by tests/test_development_loop.py and tests/test_qualification_verifier.py. It is an opt-in **foreground** process requiring an actual coding-agent CLI and linked dev worktree. README/agent instructions alone do not schedule autonomous work. No GitHub Actions. Redacted logs, candidate/accepted checkpoints, state and journal live in ignored .agent-loop/; each invocation locks worktree ownership, verifies remote dev/main, preserves pre-existing worktree changes, continues from the prior cycle, performs a bounded development slice, validates source/remote/artifact/evidence bindings, stops on branch/concurrency/timeout/retry/escalation/no-progress conditions, and stops at **READY_FOR_OPERATOR_REVIEW only after the separate verifier accepts a complete M00-M12 TBRC-MANIFEST-1 bound to exact source and artifact hashes**. The formula does not execute arbitrary agent-supplied commands, establish real-market truth or grant production permission; the coding agent and independent operator must supply and review exact executed proof. See docs/development-loop.md.

**State at 2026-12-23:** see current reconciliation and gate matrix above (audited dev e1441e1d, main 85e7e6ea). Component progress is not current-head rerun evidence. Controller must independently reconcile current heads every start. DSE18.1–18.2 component PASS; 18.3 blocked, 18.4–18.5 not executed. Exact candidate archives have been located in saved files but require validated extraction/hash recovery before training. M02.1–M02.11 and M09/M10/M11 component work already exists. The loop is not running merely because this plan was updated.

**Continuous scheduling logic:**

| Stage | Dependency | Next executable work | Exit evidence |
|---|---|---|---|
| LOOP.0 | Dev worktree and agent CLI | Reconcile source, branch/remote, checkpoint, all qualification reports | Baseline SHA + work ownership |
| LOOP.1 | Reconciled heads; DSE archives not yet verified | Recover located artifacts; if blocked, M02.12 canonical feature/proposal bridge, M03 native dependency closure, M10.3 same-origin decision replay | Exact recovery report or source + negative tests + parity |
| LOOP.2 | Authenticated recovered predecessor artifacts | DSE17 reproduction; DSE18 ten-bank multi-seed training with independent validation | All exact model/corpus hashes + reproducible logs |
| LOOP.3 | Training/calibration ready | Lock gates; untouched holdouts; economic utility, coverage and collapse safety | Joint PASS in every declared evaluation environment |
| LOOP.4 | Native ABI + qualified model | Integrated HF-X/HyperROOT, common orchestrator, signed manifest/authority, lifecycle and guards | Native parity, durability and failure-injection PASS |
| LOOP.5 | Approved real provider data | Purged chronological real-market training/testing with stressed realistic costs | Verified instrument- and broker-specific economic evidence |
| LOOP.6 | Joint quantitative + native safety PASS | Target hardware, sanitizers, read-only shadow, authorized demo, backup/restore and rollback | Independent qualification bound to frozen artifact hashes |
| LOOP.7 | Every mandatory M00–M12 gate PASS | Sign release-candidate manifest, independent review of exact commit and proofs | READY_FOR_OPERATOR_REVIEW; production submissions still disabled |

One loop cycle chooses the first independently executable incomplete task with the highest priority and owns its file set. Causal feature/strategy, native dependency, read-only shadow replay and data contract work can proceed when DSE is blocked; do not falsely mark downstream joint qualification PASS. If an implementation fails, root-cause and iterate, retaining the best predecessor and retiring any compromised test holdout. Never relax thresholds to end the loop.

**Stop/continue rules:** If a run returns a nonzero exit, has no valid checkpoint, fails its tests, observes changes to main, or stalls twice, checkpoint and stop safely with a precise next action. Continue after a human or external scheduler restarts the runner; do not assert that chat continues in the background. READY_FOR_OPERATOR_REVIEW means all claimed gates require external inspection; it is not production PASS. Actual deployment to main, broker login/order submission and real-money activation remain separate explicit approvals. A release must have real market evidence, bounded risk and verified end-to-end failures and recoveries; missing authentic corpus or physical testing remains HOLD.
