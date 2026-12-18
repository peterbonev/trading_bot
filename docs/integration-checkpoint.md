# Canonical integration checkpoint — 2026-12-18

Status: `PRODUCTION_HOLD — EXTERNAL_DEPENDENCIES` (DEV COMPONENT PROGRESS / DSE TRAINING BLOCKED / AUTHENTIC ECONOMICS HOLD).

## Reconciled repository state

- Working branch: `dev`.
- Reconciled remote `dev` baseline for the current component state:
  `2ff2f16de7f18133604d860235f627bf3a81632c` (verified after publication;
  this final documentation alignment follows).
- Reconciled remote `main`:
  `dd5362d646f26362d4ddb54f3d97002af6ce8b65`; unchanged by this work.
- Unrelated IDE files in the linked worktree remain staged/untracked and were
  excluded from every path-limited engineering commit.
- No production service, broker connection, credential access, real order,
  main promotion or risk-policy activation occurred.

## Published engineering progress

- **M-LOOP — fail-closed controller and independent verifier** (`d0e9207`):
  remote `dev`/`main` reconciliation, exclusive worktree locking, recursive
  launch refusal, pre-existing edit protection, atomic candidate/checkpoint/
  journal/state publication with interrupted-publication recovery, bounded
  retries/escalation, contract-redacted logs, predecessor preservation,
  artifact-lineage invalidation and an independent M00-M12 release-gate
  verifier. An agent readiness flag alone is never accepted.
- **M02.1-M02.3 — TBRATIO2/calendar** (`b85f710`, `ee6e3c7`, `a40251b`):
  offline reader, native writer/offline parity and causal session/gap replay.
- **M02.4 — Fibonacci and harmonic geometry** (`e2c56c2`): scale-invariant
  retracement/extension and six XABCD patterns with native/Python parity.
- **M02.5 — Elliott impulse decomposition** (`c8b5cec`): causal confirmed
  pivots, bounded decomposition and deterministic geometry dedup.
- **M02.6 — causal pivot discovery** (`d95d30c`): strict five-bar completed
  pivots, alternating-leg replacement, explicit validity closure, gap reset,
  bounded history and direct geometry/Elliott interfaces.
- **M02.7 — canonical strategy ontology** (`7ef695d`): stable family and
  broker/instrument/timeframe identity, descriptor validation, validity
  intersection, mathematical equivalence, deterministic ABI-bound 128-bit dedup
  tag and representative-anchored deduplication.
- **M02.8 — causal correlation/cointegration** (`09ea53d`): consecutive
  log-return Pearson correlation with caller-locked Fisher interval, log-price
  OLS hedge ratio/spread, caller-locked ADF critical policy and native/Python
  parity.
- **M02.9 — causal volatility normalization and structural proximity**
  (base `8de898f`): Wilder ATR and EWMA log-return volatility, ATR-normalized
  distance and trend, exact-lookback EWMA momentum, relative uncertainty
  intervals, caller-locked volatility regimes, weighted structural proximity,
  regime-aware pattern equivalence and explicit validity/staleness contracts
  with native/Python parity.
- **M02.10 — causal cross-instrument ratios and contradiction**
  (base `ab63b33`): exact-timestamp alignment without interpolation, same-broker
  identity and price-kind enforcement, broker-normalized price ratios,
  volatility-normalized returns and relative momentum, translation-invariant
  ratio divergence, M02.8 correlation/cointegration policy reuse, gated spread
  mean reversion, deterministic contradiction scoring and native/Python parity.
- **M02.11 — strategy ontology extension and proposal integration**
  (base `a657b07`): single-instrument volatility descriptors, paired
  cross-instrument descriptors with both-instrument identity and dedup, bridge
  constructors from M02.9/M02.10, causal candidate validation, deterministic
  stronger-representative deduplication, six-frame cross-timeframe consensus
  and conflict masks, anchor-alignment policy, contradiction/unknown vetoes,
  lower-bound economic ranking, per-group mathematical reference proposals and
  read-only orchestrator support without a second trading orchestrator.
- **Track A — Binance archive refresh and corpus certification** (base
  `118e7d7`): explicit official-checksum revalidation with superseded-archive
  preservation and corrupt-archive quarantine, transport resume/restart and
  checksum-quarantine tests, and immutable corpus certification over 26
  verified archives (5,760 M1 bars, zero gaps/conflicts, 2,880 exact
  daily/monthly overlaps deduplicated, millisecond/microsecond coverage, native
  rechecks) with neural training, economic backtesting and broker execution
  explicitly `HOLD`.
- **M09 — native benchmark refresh for M02.9-M02.11** (base `47d9499`):
  extended `tb_m09_benchmark` to measure the volatility normalization pipeline,
  cross-instrument pair analysis and strategy proposal batch. All 12 component
  metrics passed on target CPU AMD Ryzen 7 5700U (max RSS 9,628 KiB); security
  checks 7/7 PASS over 425 tracked files; fault campaign 11/11 PASS. Physical
  hardware/storage qualification and operator-approved release budgets remain
  HOLD.
- **Track A — cTrader campaign provenance manifest** (base `586c00f`):
  immutable verification of raw captures and optional normalized `TBQSEQ01`
  streams, per-broker/account-alias/instrument stream identities, SHA-256
  review/artifact/stream bindings, overlap conflict rejection, identical-capture
  deduplication and explicit diagnostic-only/non-execution flags.
- **M11 — cTrader offline demo lifecycle adapter** (base `34148e2`): strict
  mock-only `CTraderDemoAdapter` using verified official payload IDs/enums
  (including `ORDER_PARTIAL_FILL=11`), immutable pinned demo authorization,
  MARKET entries without unsupported absolute SL/TP followed by mandatory
  `AmendPositionSLTPReq` protection and protection-pending entry freeze,
  partial/full fills, duplicate/reordered/conflicting broker observations,
  reconciliation, kill switch, three-consecutive-loss stop, reducing-only
  protection/close and operator review. The fsynced, scoped, locked lifecycle
  journal refuses corruption, tampering and concurrent stale writers and
  recovers fail-closed after interruption or simulated disk-full failure.
  Actual demo execution remains AUTHORIZATION REQUIRED; no network path or
  credential exists.
- **M10 — durable shadow decision journal** (base `d8d42db`): native
  `tb_shadow_journal` fixed 544-byte hash-chained append-only records with
  scope/provenance identities, strict decision invariants, linked hypothetical
  outcomes, duplicate/conflict detection, exclusive locking, fsync publication,
  corruption/tamper rejection and read-only verification. `trading_bot_shadow`
  adds `SHADOW_ONLY` self-test journaling and `--verify-journal` modes; the
  public `deadline_ms` field is corrected to epoch milliseconds. Evidence is
  synthetic component-only; the genuine market campaign remains HOLD.
- **M10 — canonical TBQSEQ01 shadow replay** (base `13e0ec5`): bounded
  `TBSHPLAN1` calendar/key/policy plans, O_NOFOLLOW same-descriptor stream hash,
  causal `TBQSEQ01 -> M1 -> multi-timeframe observer -> shadow service` replay,
  explicit warm-up/H1 eligibility, multi-origin decision journaling, linked
  hypothetical outcomes only when later quotes are observable, incomplete-gap
  detection without fabricated bars, idempotent replay and fresh-run parity
  excluding measured latency. The component fixture model is explicitly
  unqualified (`model_qualified=false`, `authentic_market_data=false`); genuine
  M10 campaign remains HOLD.
- **M09/M10 — independent journal parity, static analysis and benchmark
  hardening** (base `ea2af9d`): independent Python reference
  `training/shadow_journal_reference.py` verifies native journals
  field-for-field and agrees with the native verifier on corruption and
  rehashed semantic violations; `tb_m09_benchmark` adds
  `shadow_journal_append` and `shadow_journal_verify` (14/14 component metrics
  PASS on AMD Ryzen 7 5700U, max RSS 7,812 KiB) and adds explicit allocation
  guards to every benchmark path; GCC 14.2 `-fanalyzer` and Clang 19
  `--analyze` reported no findings on the new shadow/replay/benchmark files.
  Research budgets only; physical storage remains HOLD.
- **M09 / M10 / M11 component infrastructure** (base `e63c819`): reproducible
  native benchmark, fault-injection and security runners; structurally
  read-only `trading_bot_shadow` service with `SHADOW_ONLY` enforcement and no
  broker/order symbols; account-specific demo authorization gate and
  mock-only broker lifecycle with partial/duplicate fills, disconnect,
  reconciliation, restart and protection checks. Detailed status is in
  [m09-m11-qualification.md](m09-m11-qualification.md).
- **Track A — real Binance public-data vertical slice** (base `a7a083b`):
  checksummed daily archives acquired for 2024-01-01 and 2025-01-01 across
  M1/M5/M15/M30/H1/H4, normalized with millisecond/microsecond precision,
  exactly matched to official higher-frame archives and to native C11
  aggregation with zero OHLC difference. Raw data is kept under ignored
  `data/`; evidence manifests are under `docs/evidence/`.
- **Track A — cTrader data-only protocol extension** (base `a7a083b`):
  explicit `CTRADER_DATA_ONLY`/`CTRADER_SHADOW` modes, disabled demo/live
  order modes, historical tick/trendbar pagination, live spot/trendbar
  subscription order, partial quote handling, heartbeat, reconnect and
  deterministic resume. Real account connectivity remains AUTHORIZATION
  REQUIRED.
- **Track A — cTrader asynchronous protocol router** (base `c6bb6ed`):
  bounded `clientMsgId` response correlation, independent spot/trendbar event
  queues, out-of-order/delayed reply handling, duplicate/unknown/malformed
  response refusal, heartbeat/error/rate-limit handling and reconnect handoff
  of pending requests and queued observations.
- **Track A — Binance month-boundary multi-day campaign** (base `cdaa7f8`):
  acquired 14 additional checksum-verified archives for 2024-01-31 and
  2024-02-01 (daily M1/M5/M15/M30/H1/H4 plus monthly M1 archives for 2024-01
  and 2024-02), deduplicated 2,880 exact daily/monthly observations with zero
  conflicts or missing intervals, and matched all 2,880/576/192/96/48/12
  provider-reference and native C11 frame bars with zero OHLC difference.

## Latest executed evidence

- Controller/verifier suite: 31/31 tests PASS
  (`tests.test_development_loop`, `tests.test_qualification_verifier`).
- M02.11 focused CTest: 3/3 PASS; parity 4/4 methods over 207 commands / 165
  output lines PASS; predecessor M02.7 ontology tests remain PASS.
- Binance focused Python suites: 17/17 PASS across
  `binance_corpus_certify_test` (6), `binance_public_acquisition_test` (8) and
  `binance_multiday_test` (3); CTest
  `binance_corpus_certify_contracts`, `binance_public_acquisition_contracts`
  and `binance_multiday_contracts` all PASS.
- Release full CTest: 109/110 inside the sandbox; only
  `retention_authority_ipc_contracts` failed because Unix-socket `bind`
  returned `EPERM`. The exact isolated rerun outside the sandbox passed,
  giving **110/110 combined**.
- ASan/UBSan full CTest (`ASAN_OPTIONS=detect_leaks=0`,
  `UBSAN_OPTIONS=halt_on_error=1`): 109/110 inside the sandbox with the same
  socket failure, **110/110 combined** after the exact outside-sandbox rerun.
- Stable-only `TB_BUILD_SHADOW=OFF`: 29/30 inside the sandbox plus the exact
  socket rerun, **30/30 combined**.
- Binance real-data ingestion: 26/26 official archives checksum-verified
  (4,566,404 raw bytes); 5,760 verified M1 rows across four dates; zero missing
  intervals/conflicts; 2,880 exact daily/monthly overlaps deduplicated; both
  millisecond and microsecond timestamp units covered; native recheck PASS on
  all three segments. Manifest
  `docs/evidence/binance-btcusdt-corpus-2026-12-18.json` file SHA-256
  `ffbae5da70aaf4fd70cddbdea59908204bea8625241885e744c079cbde4a5503`,
  deterministic corpus SHA-256
  `f085bafb4f1bc2b27895a5a3c0895de8cbf3923946221c550174454f4eaf0f72`.
  Status: `CORPUS_COMPONENT_PASS_INGESTION_MATHEMATICAL_ONLY`; neural training,
  economic backtesting, broker execution and production are `HOLD`.
- cTrader data-only protocol and campaign-manifest suite: 46/46 contract tests
  PASS (including 4 new campaign-manifest tests); real account access not
  attempted because all required `CTRADER_*` authorization variables are absent.
- cTrader offline demo lifecycle suite: 18/18 tests PASS; registered CTest
  target `ctrader_demo_mock_contracts` passes in Release, ASan/UBSan and
  stable-only builds. Actual cTrader connectivity and demo execution remain
  AUTHORIZATION REQUIRED.
- M09 fault campaign: 12/12 modules PASS (including
  `ctrader_demo_adapter_test`); M09 security checks: 7/7 PASS over 434 tracked
  files;
  benchmark p99 component budgets PASS on AMD Ryzen 7 5700U, with physical
  storage verification still false/HOLD.
- Latest M09 benchmark refresh: 14/14 native metrics PASS on AMD Ryzen 7
  5700U, including `shadow_journal_append` p99 0.010069 ms (49,027.5 ops/s),
  `shadow_journal_verify` p99 0.106643 ms (32-record journal, 11,928.5 ops/s)
  and `shadow_service_pipeline` p99 9.408720 ms; max RSS 7,812 KiB; target CPU
  match true. These are research component budgets, not operator-approved
  production budgets.
- M10 shadow component: 2/2 PASS, synthetic provenance only; genuine market
  campaign HOLD. M11 mock lifecycle: 3/3 PASS and cTrader offline demo
  lifecycle: 18/18 PASS; actual demo execution AUTHORIZATION REQUIRED.
- M10 durable shadow journal: `shadow_journal_contracts` PASS,
  `shadow_service_contracts` PASS and updated `shadow_service_cli_contracts`
  PASS; append-only hash chain, outcome linkage, duplicate and conflict
  refusal, tamper/truncation detection, symlink/writer exclusion and
  independent Python reference parity verified. Synthetic component only; no
  genuine market campaign exists.
- M10 canonical shadow replay: `shadow_` focused Release and ASan/UBSan suites
  pass 6/6, including `shadow_replay_cli_contracts` (5 end-to-end tests over a
  synthetic 15,361-quote `TBQSEQ01` stream yielding 15,360 bars, 57 eligible
  rejected decisions, 56 resolved hypothetical outcomes and 1 pending outcome).
  Idempotent rerun, malformed/overlapping/non-finite/NUL plans, tampered and
  symlinked streams, missing-minute `INCOMPLETE` handling without fabricated
  bars, and fresh-run parity excluding measured latency all pass. Synthetic
  component only; journals are also independently verified by the Python
  reference; genuine M10 campaign remains HOLD.
- Full Python suites use the existing local pinned environment
  `/home/pb1001/CLionProjects/trading_bot/build-m00-dev/venv/bin/python`
  because the configured system Python lacks `cryptography`.
- `git diff --check`: PASS for each published stage.

## Active blockers

1. **DSE.18 predecessor recovery — BLOCKED.**
   `python3 research/dse18/recover18.py --artifact-dir
   /home/pb1001/CLionProjects/trading_bot/recovered` exited 1:
   - 29/56 DSE.17 manifest entries verified, 0 mismatched, 27 missing;
   - missing ten trained `weights/*.f64`, `norm3.npz`, parity witnesses and
     training/native/qualification logs;
   - missing exact predecessor archives:
     `DSE16_symmetric_experts_trained.zip`
     (`6f0a62aeea6cc3e3f255db629f7ad430807d52b1aaa3adfb31d0c89d91bd2898`),
     `DSE7_training_corpus.zip`
     (`11a00317b8d7979e1de596185bff8f029d86be233370a311bee03722c893e6f9`),
     `DSE8_symmetric_experts.zip`
     (`b10dcc4dffd0a46bc0570f392bcd1711a01b28126c4d629bd8808a5b9eb57c6d`).
   No weights were invented or regenerated.
2. **Authentic provider corpora/economics — HOLD.** No independently licensed
   broker-specific bid/ask corpora, costs and untouched chronological holdouts
   are available in this environment.
3. **Native HF-X/HyperROOT qualification — HOLD/BLOCKED.** Existing adapters
   require the pinned HyperROOT checkout and real native retention/recognition
   evidence; mocks do not qualify production integration.
4. **M00/M02/M03/M09/M10/M11 remaining gates — HOLD/NOT EXECUTED.** Physical
   target-CPU/storage durability, genuine shadow observations and
   account-specific authorized demo execution are unavailable.
5. **Production/M13 — HOLD.** No promotion, deployment, credentials or
   real-money authorization exists.

## Next executable work

1. Continue with independent executable M10/M09 work while external inputs
   remain unavailable: extend historical/shadow parity beyond the component
   observer pipeline toward canonical mathematical-strategy/expert-bank
   decisions at identical causal origins, and add further native fault/static
   qualification; keep actual cTrader connectivity, genuine M10 observations
   and M11 demo execution at HOLD/AUTHORIZATION REQUIRED until authorized data
   and account-specific demo authorization exist.
2. When exact DSE archives are restored in authorized local storage, run
   `recover18.py` to exit 0 before DSE.17 reproduction or DSE.18 multi-seed
   training.
3. When a pinned HyperROOT checkout and authentic corpora are available,
   qualify M03 native positive admission/negative invalidation then M04-M06;
   never promote synthetic evidence to real-market PASS.
4. Keep `main`, production, broker access and order submission disabled until
   every M00-M12 gate passes on one immutable candidate and the operator
   separately authorizes promotion/activation.

## Reproduce current checks

```sh
python3 -m unittest -v tests.test_qualification_verifier tests.test_development_loop
PYTHONPATH=training python3 -m unittest -v binance_corpus_certify_test binance_public_acquisition_test binance_multiday_test
ctest --test-dir build -R '^ctrader_data_only_contracts$' --output-on-failure
ctest --test-dir build -R '^ctrader_demo_mock_contracts$' --output-on-failure
ctest --test-dir build -R '^shadow_' --output-on-failure
ctest --test-dir build -R '^(causal_pivot|causal_statistics|cross_instrument|strategy_ontology|strategy_extension|strategy_proposal|elliott_wave|strategy_geometry|volatility_normalization)_' --output-on-failure
ctest --test-dir build --output-on-failure -j4
ctest --test-dir build-san --output-on-failure -j4
ctest --test-dir build-stable --output-on-failure -j4
./build/tb_m09_benchmark --journal-pairs 128
python3 research/dse18/recover18.py --artifact-dir /home/pb1001/CLionProjects/trading_bot/recovered
```
