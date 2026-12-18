# SKILLS.md — engineering workflows for Options trader

This repository playbook supplements [AGENTS.md](AGENTS.md). It is not a claim that an external skill registry or runtime is installed. Apply the relevant workflow on each coding turn; check actual paths and commands first. All stages obey the production HOLD and authorization rules in AGENTS.md.

## 1. Recover, audit and resume
Trigger: new session, continuation, archive recovery or inconsistent checkpoint.
1. Inspect git status, branches, remote dev/main heads and recent logs; read README.md, docs/integration-checkpoint.md and the latest actual qualification reports.
2. Inventory sources, tests, manifests, weights, feature schemas and archived baselines. Verify SHA-256 manifests in the directory they apply to, scan archive paths/symlinks for unsafe extraction, extract into isolated scratch, and compare retained files before publishing. Do not execute untrusted archived scripts before inspection.
3. Record what is recovered vs missing; obtain authorized exact artifacts before reproducing results. Preserve legacy research, move qualified new implementation into canonical modules through reviewed migrations. Never substitute synthetic or randomly initialized weights for recovered trained ones.
4. Establish an executable baseline and first failed gate. Record exact commands, outputs and IDs. Continue independent work if dependencies are missing.

## 2. DSE.18 and symmetric disaster experts
Current reference: research/dse17/QUALIFICATION.md at dev 8b7979649114a10839f57b9789f67d0e133ea4d7. Reported DSE.17 safety policy: mean 97.17% normal coverage, worst 95.17%, normal utility .18696 vs .19217 mathematical reference, 531 collapse admissions vs strict DSE16 aggregate 481. Joint qualification FAIL; synthetic only. Re-read report/current successor before relying on figures.
- Recover DSE16, DSE7 training and DSE8 archived comparator with hashes from the report; verify DSE17 artifacts and all ten trained banks, normalization and frozen policy. Preserve incumbent/holdout artifacts. If weights are outside Git, recover by the manifest from authorized storage.
- Ten DSE families: reversal, acceleration, flash initial, flash continuation, flash stabilization, violent rebound, oscillation, signal collapse, liquidity deterioration, post-disaster recovery. Preserve equal topology/capacity relative to standard experts; DSE.17 topology 2580–64–32–32–16–16–16 with 169,392 parameters per bank, sixteen raw heads/four horizons. Verify true standard/DSE parity from source, not this report alone.
- Reproduce archived component qualification in a disposable copy using the report's prerequisites: sha256sum -c SHA256SUMS; python train17.py; python check17.py; python calibrate17.py; sh verify17.sh. Run training only with recovered predecessors and explicit splits; verify-only may be possible from the complete archive. No claim that these commands work on a partial checkout.
- DSE.18: distinguish observable causal persistence of collapse and corroborating cross-timeframe evidence from hidden labels. Add high-utility normal hard negatives, worst-environment false-veto objective, matched polarity/volatility comparisons; preserve independent risk/economic heads. Test held-back incumbent and challengers under identical origin proposals and cost assumptions; compare weight-only vs policy-only effects.
- Train each bank independently, multiple seeds; compare validation metrics, retain better incumbent if challenger fails. Freeze candidate calibration before test. Generate a fresh untouched holdout; retire any holdout that informs later design. No thresholds selected on final test.
- Challenge flash crash/rally, reversal, acceleration, oscillation, liquidity/spread failures, volatility shock, stale evidence, gaps, contradictory timeframes, false positives and recovery, including compounded and unseen cases. Keep hard risk guard independent of model, exercise stale permits, invalid identities, protective exits, concurrency and restart.
- Report per-family and per-environment coverage, recognition recall/false veto, selected accuracy, total/losing disaster admissions, collapse admissions and net utility per eligible origin, confidence intervals and hidden-case breakdown. Require all AGENTS gates simultaneously. If no joint solution, preserve HOLD and continue causal feature/label improvements rather than dial back safety or force inverse trades.

## 3. Mathematical features, strategies and market behavior validator
- Version the feature/strategy schema; distinguish identity, mathematical equivalence, validity interval and economically qualified instances. Deduplicate equivalent strategies; no future candles in features.
- Implement causal streaming indicators in canonical native modules and compare to independent offline R180/reference calculations including MA warm-up, session closures, gaps, bid/ask and timeframe alignment. Validate all horizons; no artificial carry-forward.
- Use ATR/EWMA normalization, structural proximity, conditional positive/negative return magnitudes and uncertainty. Compare Shadow Node immutable predicted behavior against actual causal observations; generate risk-bounded protective TP/SL proposals through the position consultant and deterministic guard. Test discrepancy, stale/invalid evidence and trend/reversal rules.
- Keep HF-X/HyperROOT admission, negative invalidation, durable receipts and atomic settlement bound to actual source identities and cost-adjusted realized outcomes. Test duplicate, interruption, recovery, stale authority and parity. Offline 3D-Argmax/ARIMA training supervision must not leak into live inference. Implement only authorized native ranking contracts and validate scalar/SIMD comparison.

## 4. Authentic corpora and model training
- Use authorized broker-specific bid/ask history and instrument/session metadata. Record provider, symbol/contract, timezone, time range, source licensing, checksum, missing/duplicate/gap audit, spread/commission/slippage, chronological partition IDs. Use local data acquisition if network is unavailable; do not treat synthetic quantile-anchored samples as real quotes. Validate TBQSEQ01/native reader and causal aggregation where required.
- Prepare chronological purged train/calibration/test partitions with embargo at least as long as overlapping targets/features require. Preserve immutable unseen final holdout and independent black-swan cases. No leaked preprocessing, calibration or selection.
- Train each market maker sequentially; store separate versioned weights, exact feature/normalizer ABI, architecture, random seeds, optimizer settings, training logs and hashes. Standard/DSE symmetric capacity; use deterministic residual baseline, pairwise candidate ranking, positive/negative expected returns and quantile bounds, minimax economic comparison. Focus NN on unresolved configurations.
- Compare orchestrator D/E/F under matched budgets, seeds and data; single router only. No live model replacement on training success. Independent economic superiority and risk controls required. Preserve better deterministic baseline where neural alternatives fail.
- Evaluate within and across providers using rolling chronological validation, stress costs, ablations and confidence intervals. Report sample sizes, trade and decision coverage, selected accuracy, net utility, profit factor, expected return, drawdown, tail losses, turnover and slippage sensitivity. Enforce predeclared thresholds against frozen baseline; report real-market HOLD independently of synthetic components.

## 5. Native build, parity and regression
Repository documented commands (inspect current CMake options before running):
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j4
ctest --test-dir build --output-on-failure
./build/trading_bot --status
cmake -S . -B build-san -DCMAKE_BUILD_TYPE=Debug -DTB_SANITIZE=ON
cmake --build build-san -j4
ctest --test-dir build-san --output-on-failure
python3 training/train_offline_test.py
cmake -S . -B build-stable -DTB_BUILD_SHADOW=OFF
cmake --build build-stable
ctest --test-dir build-stable --output-on-failure
```
- Build only after source/dependency review; preserve dirty workspace. Run standalone tests if full build blocked, clearly mark component-only. Require optimized and sanitizer runs, native/reference feature and logit parity with explicit numeric tolerances and exact decision parity, scalar/SIMD, malformed/NaN/overflow and boundary tests, lifecycle and predecessor regression. Add thread-safety/static analysis where relevant; record disabled checks with rationale.
- Benchmark on intended Ryzen 7 5700U and actual storage when available: CPU, p50/p95/p99 latency, throughput, memory, journal overhead, sustained replay and recovery. No claims of physical SSD/durability based solely on virtual tests.

## 6. Native risk, authority, settlement and execution
- Validate complete fresh quote, authenticated account/broker/model/evidence, proposed aggregate margin/exposure and protected monotonic authorization. Freeze on invalid state; reserve idempotently; recheck guard before commit. Distinguish shadow acceptance from submission.
- Verify BID/ASK parity, unique intent/ack/fill IDs, partial/multi-fill, cancellation, rejection, reconciliation and duplicate prevention; durable journal plus external head, restart and interrupted publication, protected signer/loader/retention pins and recovery. Compare actual provider costs and contract specifications. Preserve independently authorized reducing operations during freeze.
- Exercise synthetic failure injection without broker permissions. Use read-only shadow for real observations only when authorized; use specifically authorized demo credentials for demo orders. Do not access live credentials or submit real orders without separate approval.
- Verify no committed secrets, least privilege/no withdrawal access, signed model manifests, atomic model publication, no unauthorized fallback to prior valid but revoked models, monitoring and kill switch. Record unresolved threat assumptions.

## 7. Release readiness and operations
- Maintain a gate matrix with proof links, scope and status: DSE symmetry/training/joint safety-economic holdout, native feature parity, HF-X/HyperROOT, offline training/3D-Argmax contract, authentic broker-specific economic evidence, risk/authority/execution, repository builds/sanitizers/regression, hardware/storage, security, shadow, authorized demo, rollback.
- Shadow candidate is read-only and records proposed orders, freezes/reasons, simulated realistic costs, monitoring discrepancies and latency. It has no broker submission capability. Investigate discrepancies before demo.
- Demo only when explicitly authorized; qualify broker lifecycle, reconnects, protective changes, kill switch and reconciliation over meaningful sample sizes and regimes. No profitability guarantee or substitution for independent historical results.
- Package reproducible native build, signed/checksummed weights and manifests, configuration schemas, versioned risk limits, service/runbook, health/monitoring, backups/restoration, emergency stop, tested rollback and known limitations. Keep optional web dashboard independent of native engine. Default services disabled for live submissions; test failure-safe configuration.
- Release candidate ready only after all mandatory gates independently pass; submit evidence to operator for main promotion and separate real-money activation. No automatic activation.

## 8. Stage publication and checkpoint
- Inspect git diff and status; verify no secrets/large unapproved artifacts; stage only intended files; commit meaningful stage with statuses; push origin dev without force; confirm exact remote SHA and main unchanged. Respect concurrent changes. If Git transport fails use authorized repository connector or save a complete recoverable patch/archive with checksums.
- Record stage, base SHA, changed files, commands and exit codes, exact corpus/model manifests, results and regression tables (with denominators), all assumptions/limitations, gate statuses, commit/remote proof, and next executable step. Keep source and evidence together; don't publish reports in place of implementation.
- Continue to next gate automatically where technically possible. If blocked by real data/hardware or authorization, preserve exact local commands and checkpoint, advance independent tasks, and never mark unexecuted or synthetic-only results as production PASS.


## 9. Supervised agent development-loop skill

**Trigger:** the operator requests "continue automatically", "resume development", "close all production readiness gates" or starts the launcher. Always read AGENTS.md automatic-loop section and IMPLEMENTATION_PLAN.md first. The launcher coordinates *successive* coding-agent CLI sessions; it does not supply an LLM or launch itself.

**Prerequisites:** a real linked dev worktree, Python 3, Git, an installed coding-agent command that reads its prompt from stdin, a sandbox with no real-money broker credentials, and .agent-loop/ ignored by Git. Supply enough CPU/disk for tests. The user must start the process or configure a separate service manager; no recurring execution follows merely from a Markdown file.

From the worktree root, test the loop:

    python3 -m unittest discover -s tests -p 'test_development_loop.py' -v

Run from the repository root in the linked dev worktree after syncing origin/dev. The tests directory contains an __init__.py marker so Python can also resolve tests.test_development_loop by dotted module name; discovery is preferable because it avoids a conflicting third-party tests namespace. If discovery reports zero tests, first verify pwd, git branch --show-current, and ls tests/test_development_loop.py.

Example with a compatible installed CLI (verify its actual syntax first):

    python3 scripts/development_loop.py --repo /tmp/trading_bot-dev-20261218 --agent-cmd 'codex exec -' --max-cycles 8

To keep iterating within an externally supervised process, use --max-cycles 0; --max-stalls defaults to 2, --timeout to 3600 seconds per coding-agent invocation. A finite cycle budget is preferable for the first run. Restart with the identical worktree to resume from .agent-loop/checkpoint.json. All logs and append-only journal lines remain in .agent-loop/. Do not start it on main. Its explicit review-stop signal never activates trading.

Per-cycle agent contract: work on **one executable independent slice**, actually edit files, run meaningful tests, investigate predecessor regression, label evidence honestly, publish verified development commits (or mark BLOCKED) and write a checkpoint. Controller requires schema=1, its current cycle integer, status from the allowed vocabulary, nonempty next_task and evidence array. Example:

    {"schema":1,"cycle":1,"status":"COMPONENT PASS","next_task":"M02 TBRATIO2 native-writer fixture parity","evidence":["docs/calendar-ratio-v2-offline-reader.md"],"blocked_gates":["DSE.18 training: recovery18 nonzero"],"ready_for_operator_review":false}

The JSON is an agent claim, NOT qualification proof. Independent verifier/reviewer compares raw test outputs, original market-data provenance, frozen denominator and economic baselines, signed artifact identities and remote commit; do not stop at an unreviewed self-reported PASS. If an external reviewer is unavailable, retain READY_FOR_OPERATOR_REVIEW at HOLD.

**Scheduling and ownership:** Prefer sequential cycles for changes to shared native ABIs, models and CMake; independent agents may parallelize bounded private worktrees or isolated files only, then pass an integration review on dev. No overlapping commits by multiple writers. Stop on branch mismatch, stale/concurrent changes, missing checkpoint, agent nonzero exit, timeout, repeated no-progress or request for release/order authorization. Never silently force-push to resolve conflicts.

**Priority switch:** Validate DSE recover18 if new artifacts arrive. If nonzero, keep DSE18.3–18.5 BLOCKED and prioritize M02 version-aware native/offline TBRATIO2 parity, calendar provenance, mathematical strategies and independent M03 native interfaces. No surrogate weights or invented real quotes. After recovery, run independent DSE17 reproduction, then multi-seed DSE18 training, economic joint gates and native inference qualification.

**Release review stop:** Require independently evidenced completion of M00–M12, actual broker-specific historical results, risk and execution protections, supported hardware, real-data shadow and authorized demo results, signed immutable artifact manifest, rollback and incident runbook. Do not require the agent to execute M13 automatically; main promotion, production deployment and real orders are operator-controlled.
