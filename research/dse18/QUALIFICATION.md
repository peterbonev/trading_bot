# M00 / DSE.18.1–DSE.18.2 recovery and causal-evidence component qualification

Status: `M00 BUILD PASS / PREDECESSOR REPRODUCTION BLOCKED`; `DSE.18.1 COMPONENT PASS`; `DSE.18.2 COMPONENT PASS`; `DSE.18.3 ACTUAL TRAINING BLOCKED`; `DSE.18.4 NOT EXECUTED`; `PRODUCTION HOLD`.

## Baseline

- Working branch: `dev`, based on remote `847721ca3c7b00f179e85f6217fe8e87c691e20e`.
- Stable `main`: `376bf464181eb92c4e450ea41db726d5f7a76e83`, unchanged.
- The supplied checkout was on `main` with unrelated `.idea` and feature edits. Work was performed in a separate linked `dev` worktree so those files were preserved.
- M00 found a merge regression in `847721c`: it dropped the committed first-parent `7d09fa3` calendar indicator implementation and `tb_observation_from_bars`. Those exact implementations were restored.
- The R180 parity harness used `spawnSync` with more than pipe-capacity input and output, which deadlocked. It was changed to an asynchronous child write/drain cycle; parity now completes in about one second.

## Recovered and missing artifacts

`python3 research/dse18/recover18.py --artifact-dir /home/pb1001/CLionProjects/trading_bot/recovered` exited `1` with `complete: false` because exact DSE.18 predecessor recovery is blocked:

- DSE.17 `SHA256SUMS`: 56 entries; 29 verified, 0 mismatched, 27 missing.
- Missing files include `norm3.npz`, all ten `weights/*.f64`, all 13 raw/final parity witnesses, and the training/native/qualification logs.
- Required archives absent locally, in Git objects, in remote releases/tags, and in the remote `archive` branch:
  - `DSE16_symmetric_experts_trained.zip` — manifest SHA-256 `6f0a62aeea6cc3e3f255db629f7ad430807d52b1aaa3adfb31d0c89d91bd2898`
  - `DSE7_training_corpus.zip` — `11a00317b8d7979e1de596185bff8f029d86be233370a311bee03722c893e6f9`
  - `DSE8_symmetric_experts.zip` — `b10dcc4dffd0a46bc0570f392bcd1711a01b28126c4d629bd8808a5b9eb57c6d`
- No replacement or randomly initialized predecessor weights were created. DSE.17 reproduction and incumbent/challenger comparison remain `BLOCKED`.

## Implementation

### M00 baseline restoration

- `include/trading_bot/observation.h`
- `src/market/indicators.c`
- `src/market/observation.c`
- `tests/integration/indicator_parity.mjs`
- `tests/unit/calendar_indicators_test.c`
- `tests/unit/observation_test.c`

The restored calendar state distinguishes first observation, contiguous trading bars, scheduled closures, and missing-open resets. Incomplete higher-timeframe buckets are discarded; no bars are fabricated across gaps.

### DSE.18 causal evidence

- `include/trading_bot/dse18_evidence.h`
- `src/market/dse18_evidence.c`
- `tests/unit/dse18_evidence_test.c`
- `tests/integration/dse18_evidence_dump.c`
- `CMakeLists.txt`

The shadow-only `tb_dse18_evidence` library derives 48 bounded causal features from verified same-origin calendar/ratio packets. It implements per-frame signal coherence, cross-timeframe corroboration and contradiction, bounded shock/volatility evidence, short/long persistence, transient excess, explicit `UNKNOWN` state and reasons, closure/missing-open separation, stale age, controlled three-origin recovery, and bounded expert-panel disagreement. One tracker is bound to one calendar stream; cross-calendar, non-monotonic counter, malformed, duplicate, out-of-order, stale, closed, and reset evidence fail closed or remain `UNKNOWN`. The module has no order authority and does not clear the independent hard guard.

### DSE.18.2/18.3 research mechanics

- `research/dse18/evidence18.py`: offline Python mirror of the C11 evidence ABI.
- `research/dse18/corpus18.py`: deterministic synthetic episode builder with high-positive-utility normal hard negatives, matched volatility/polarity strata, persistent/transient/compound collapse, hidden and ambiguous cases, separate protective/economic labels, and versioned `2681`-input model ABI.
- `research/dse18/train18.py`: symmetric `2580 → 2681` first-layer expansion, protective/economic weighted loss, calibration-only worst-environment weighting, finite gradient checks, and incumbent retention. It writes and activates no weights.
- `research/dse18/recover18.py` and `recover18_test.py`: exact manifest/archive verifier, fail-closed status report, and contract test.

## Executed evidence

| Command | Result |
|---|---|
| `cmake --build .../build-m00-dev -j4` | PASS |
| `ctest --test-dir .../build-m00-dev --output-on-failure -j4` | 77/78 in sandbox; sole failure `retention_authority_ipc_contracts` because sandbox denied Unix-socket `bind` with `EPERM` |
| `ctest ... -R '^retention_authority_ipc_contracts$'` outside sandbox | 1/1 PASS |
| Combined Release result | 78/78 PASS |
| `env ASAN_OPTIONS=detect_leaks=0 ctest --test-dir .../build-m00-san ... -j4` | 77/78 in sandbox; same socket `EPERM` |
| Sanitizer socket test outside sandbox | 1/1 PASS |
| Combined ASan/UBSan result | 78/78 PASS |
| Stable-only CTest (`TB_BUILD_SHADOW=OFF`) | 13/14 in sandbox; socket test 1/1 PASS outside sandbox; 14/14 combined |
| `/usr/local/bin/python3.11 training/train_offline_test.py` | PASS, 24/24 synthetic development exports, no promotion |
| `python3 research/dse18/evidence18_test.py <dump>` | PASS, 23 causal records, 1,104 feature values, panel disagreement |
| `python3 research/dse18/recover18_test.py` | PASS, manifest ok/missing/mismatch and missing-archive fail-closed contracts |
| `python3 research/dse18/corpus18_test.py` | PASS, 525 causal origins, 96 matched-strata pairs, ABI 2681 |
| `python3 research/dse18/train18_test.py` | PASS, DSE.17 169,392 → DSE.18 175,856 parameters, weighted gradient, incumbent retention |
| `python3 research/dse18/recover18.py --artifact-dir .../recovered` | Exit 1, `complete: false`, 29 ok / 27 missing / 0 mismatch DSE.17 files, all three predecessor archives missing |

The focused native DSE.18 test covers prefix/future causality, non-core indicator invariance, transient versus persistent hysteresis, cross-timeframe contradiction, missing/stale uncertainty, closure and missing-open reset, cross-calendar rejection, monotonic counter rejection, streak saturation, ring wrap, recovery confirmation, and expert-panel disagreement. Python/C parity includes normal, collapse, contradiction, missing, stale, closure, post-closure, reset, and post-reset records.

## Qualification and limitations

- M00 build/regression: `PASS` in the local environment with the socket test run outside the sandbox.
- M00 exact predecessor reproduction: `BLOCKED` on absent binary artifacts.
- DSE.18.1 causal evidence: `COMPONENT PASS`; synthetic/native component only.
- DSE.18.2 supervision and training mechanics: `COMPONENT PASS`; no recovered DSE.17 base features were joined.
- DSE.18.3 actual multi-seed expert training and incumbent comparison: `BLOCKED` on DSE.16/DSE.7/DSE.8/DSE.17 artifacts.
- DSE.18.4 independent holdout, coverage, economic utility, disaster admission, and collapse gates: `NOT EXECUTED`.
- DSE.18.5 full model-bank native parity: `NOT EXECUTED`; the new evidence ABI itself has native/Python parity.
- No authentic market data, no production model, no broker connection, no order authority, and no claim of profitability.

## Next executable task

Restore the three predecessor archives and the complete DSE.17 manifest into authorized local artifact storage, then run:

```sh
python3 research/dse18/recover18.py --artifact-dir <authorized-artifact-directory>
```

A zero exit is required before reproducing DSE.17 and running actual DSE.18 multi-seed training. If the artifacts remain unavailable, retain the DSE gates as `HOLD` and continue independent M02/M03 native feature, strategy-ontology, and HF-X/HyperROOT work without claiming DSE closure.

## 2026-12-26 addendum: recovery and baseline training

- Predecessor inputs recovered: DSE.16 and DSE.8 ZIPs match their pinned hashes; DSE.17 manifest 56/56; the ten DSE.7 corpus files were rebuilt byte-identical with `rebuild_dse7.py` (standard zlib 1.3.1). `recover18.py` now accepts those ten files (`ok_by_content`) when the original DSE.7 ZIP is absent and exits 0.
- `run_train18.py` ran the ten banks with three seeds. The recovered corpora have no causal calendar packets, so the evidence block was UNKNOWN with an empty mask: this is a 2681-input BASELINE only.
- Holdout seeds 18131-18136 have now been read and are retired. Use fresh seeds for any successor.
- DSE.18.3 is NOT CLOSED. Joint safety and economic gates: FAIL. Synthetic data only. Production HOLD. No weights committed or activated.
- Next: provide causal evidence joined to training origins (a new versioned corpus with calendar packets).

## 2026-12-27: DSE18-R1 real-data research corpus

Built with `build_corpus18r.py` from Twelve Data 1-minute EUR/USD and XAU/USD
candles, 2026-09-20 to 2026-12-19 (vendor timestamps are Australia/Sydney).
Market data and corpus files were first kept out of Git; the owner then asked
for them to be committed, and they are in `data/` (private repository). No missing open-session
minutes. Closed-market quotes were dropped using the declared New York sessions.

| Instrument | Samples | Train / validation / test | Evidence ready | PERSISTENT |
|---|---|---|---|---|
| EURUSD | 15264 | 9836 / 2714 / 2714 | 9984 | 120, all in test |
| XAUUSD | 11036 | 6936 / 2050 / 2050 | 0 | 0 |

Open limitations:

- XAU/USD never has a valid H4 frame. `ratios.c` needs 11 H4 candles with
  unbroken wall-clock cadence, which the daily session break prevents. All
  gold evidence states are UNKNOWN. This needs an owner decision on the native
  rule; it was not changed here.
- Train and validation contain no PERSISTENT samples, so this window cannot
  train or select the persistent-collapse path.
- No bid/ask, volume, predictor, reliability, 11-family labels or holiday
  calendar. Round-trip cost is assumed (4 bps).
- Research data only. It does not close DSE.18.3 or lift the production hold.

## 2026-12-27: DSE18-R2, one year of EUR/USD

Same builder and rules as R1 (`--version DSE18-R2`). EUR/USD now covers
2025-12-22 to 2026-12-19; XAU/USD is unchanged from R1. EUR/USD has 2903
missing open-session minutes, mostly 25 December and 1 January, which reset the
history as designed.

| EURUSD split | Samples | PERSISTENT samples | PERSISTENT episodes |
|---|---|---|---|
| train | 52894 | 225 | 3 (all February 2026) |
| validation | 2714 | 0 | 0 |
| test | 2714 | 120 | 1 (December 2026) |

Four episodes in one year are too few to train and select the
persistent-collapse path. The current thresholds rarely fire on real EUR/USD.
Thresholds were not changed, and the XAU/USD H4 limitation above still applies.

## 2026-12-27: 2025 history is not usable as it stands

Sample weeks of Twelve Data EUR/USD from January, April, July and October 2025
have missing minutes inside market hours (10 to 45 per two days), mostly around
17:00 New York. Each missing minute resets the history by design. The whole of
January 2025 produced 0 samples. The sampled weeks from 8 December 2025 onward
have none missing. Downloading 2025 was stopped; gaps were not filled. The
sampled rows are in `data/raw/extra/EURUSD_2025.csv.gz`.

## 2026-12-28: DSE18-R3-EURUSDT (Binance spot, stand-in)

Binance 1-minute klines, January to March 2025, UTC. Kept separate from the
EUR/USD corpora. FX market hours; weekend rows dropped. No missing minutes;
24 minutes had no trades.

| Split | Samples | Evidence ready | PERSISTENT samples | Episodes |
|---|---|---|---|---|
| train | 9583 | 5938 | 118 | 4 (February 6-7) |
| validation | 2690 | 1677 | 0 | 0 |
| test | 2679 | 1679 | 464 | 11 (March 21-28) |

15 episodes in three months, against 4 in one year of EUR/USD. Not shown to be
comparable: this is EUR against Tether, and its 0.0001 price step is about the
size of a typical one-minute move, which may change the ratios. Compare an
overlapping month with EUR/USD before using it for training. No bid/ask; volume
is in the source files but not used.

## 2026-12-28: EUR/USDT compared with EUR/USD, February 2026

Both built from February 2026 only, same rules
(`data/raw_binance/compare/`). 1138 common evidence-ready samples.

- PERSISTENT samples: 232 EURUSDT, 217 EURUSD, 183 in both.
- Same evidence state on 82.5% of samples.
- Return correlation: 0.33 at 1 minute, 0.85 at 15, 0.89 at 60. Price gap
  median 0 bps, 99th percentile 20.6 bps.
- All PERSISTENT episodes of both fall on 26-27 February: one market event.

So EUR/USDT agreed well on this one event. One event is not enough to
establish equivalence. Episode counts in R2 and R3 are clustered and overstate
the number of independent events.

## 2026-12-28: DSE18-R4-EURUSDT, all of 2025

12 Binance monthly zips, no missing minutes. 68103 samples, 42499
evidence-ready, 1459 PERSISTENT. PERSISTENT dates fall in about 12 separate
clusters (plus one single sample): 6-7 Feb, 21 Mar, 25-28 Mar, 1-2 Apr,
30 Apr-1 May, 15-16 May, 18 Jun, 17-18 Jul, 16 Oct, 19 Nov, 21 Nov, 19 Dec.

The unchanged split rule (last 14 days test, the 14 before validation) leaves
validation with no PERSISTENT episode and test with one day (19 Dec). This
corpus cannot select a model. The split rule has not been changed.

## 2026-12-28: DSE18-R5-EURUSDT, calendar-block split (owner approved)

Same data and samples as R4. Validation starts 2025-07-01, test 2025-11-01.

| Split | Samples | PERSISTENT | Separate events |
|---|---|---|---|
| train | 32460 | 1024 | 7 |
| validation | 23970 | 236 | 2, plus one single sample |
| test | 11661 | 199 | 3 |

The boundaries were chosen after seeing where the events fall, so results on
this split are not an unbiased out-of-sample estimate. Two validation events
are too few to support a model selection claim. EUR/USDT is a stand-in for
EUR/USD. DSE.18.3 stays open.

## 2026-12-28: full training not run on real data; descriptive veto check

The ten-bank training needs spread, volume, predictor and reliability inputs
and 11-family class labels. The candle corpora have none, so it was not run.
The PERSISTENT state is also a model input, so it cannot serve as the label.

`eval_veto18.py` compares the DSE.17 reference trade after CLEAR and
PERSISTENT origins (ready samples, 4 bps assumed cost, net bps per trade):

| Corpus / split | CLEAR | PERSISTENT | Events |
|---|---|---|---|
| R5 EURUSDT train | -4.15 | -3.77 | 7 |
| R5 EURUSDT validation | -4.29 | -3.80 | 3 (one is a single sample) |
| R5 EURUSDT test | -4.16 | -3.82 | 2 |
| R2 EURUSD train | -4.16 | -5.47 | 1 |
| R2 EURUSD test | -3.16 | -4.62 | 1 |

The reference trade has about zero gross edge after CLEAR origins. EUR/USDT
shows no sign that it is worse during PERSISTENT. The two real EUR/USD events
were worse, which is too few to conclude anything. No significance test was
run; samples overlap and events are few. DSE.18.3 stays open.

## 2026-12-28: next-hour risk from deterministic ratios (`risk18.py`)

Fit on R5 EURUSDT train, model picked on validation. "Simple" uses trailing
volatility (5 to 960 minutes), time of day and weekday. "Both" adds the 6x55
native ratios. Figures are out-of-sample R2 and correlation on the log target.

| Target / set | Simple | Simple + ratios | Error cut by ratios, 95% range |
|---|---|---|---|
| Volatility, validation | 0.489 / 0.72 | 0.491 / 0.73 | -3.2% to 4.1% |
| Volatility, test | 0.325 / 0.66 | 0.217 / 0.69 | -24.2% to -8.9% |
| Volatility, real EURUSD (R2) | 0.270 / 0.72 | 0.062 / 0.72 | -31.6% to -25.6% |
| Adverse move, validation | 0.029 / 0.20 | 0.035 / 0.20 | -0.1% to 1.3% |
| Adverse move, test | 0.020 / 0.20 | 0.031 / 0.21 | 0.2% to 2.1% |
| Adverse move, real EURUSD (R2) | 0.063 / 0.26 | 0.061 / 0.26 | -0.8% to 0.3% |

Ratios did not reliably improve on the simple forecast. Test and R2 EURUSD
have now been looked at; a revised model needs data not yet seen.

## 2026-12-28: method frozen before the fresh risk test (`risk18_walk.py`)

Walk-forward on April-October 2025, each month forecast from earlier months.
November-December 2025 not read. Error cut is against the best simple model.

| Variant | Volatility, % (95% range) | Adverse move, % (95% range) |
|---|---|---|
| Ratios correct the simple forecast | 1.48 (-1.5 to 5.6) | 0.13 (-0.4 to 0.7) |
| Same, scale ratios divided by recent volatility | 0.05 (-3.1 to 4.3) | -0.04 (-0.6 to 0.5) |

Frozen: the unscaled correction. Dividing by recent volatility, proposed to
fix the level error, did not help. Fresh test: fit on all of 2025, score
January and March-November 2026 once. Pass only if the 95% range of the error
cut against the frozen benchmark is above zero. February 2026 is excluded
(same period as data already scored).

## 2026-12-28: fresh risk test on 2026, run once: both targets pass

Fit on all of 2025, scored on EUR/USDT January and March-November 2026
(56383 samples) with the frozen method.

| Target | R2 simple | R2 with ratios | Error cut, % (95% range) |
|---|---|---|---|
| Volatility | 0.565 | 0.597 | 7.4 (2.3 to 14.4) |
| Adverse move | 0.079 | 0.082 | 0.36 (0.02 to 0.70) |

Descriptive, after the test: volatility error fell in 8 of 10 months (March
-0.5%, November -15.1%). The same frozen model on real EUR/USD 2026 (R2
corpus, data looked at before, not a fresh test) cut volatility error by
17.6% (14.6 to 20.8) and adverse-move error by 1.5% (1.1 to 1.9).

This is a research forecast result only. It gives no order authority, shows no
trading profit and does not close DSE.18.3.

## 2026-12-28: volatility shadow log and comparison (`shadow18.py`)

Hash-chained sidecar log, one record per 5-minute origin of recorded candles.
It does not touch the native shadow journal and has no order authority. There
are no real native decisions to attach to yet. Existing measures: native M02.9
ATR(14) and EWMA(0.94) on M1, and the H1 ATR ratio, each fitted to the target
on 2025. The ATR/EWMA settings are chosen here, not a locked project policy.

| Measure | EURUSDT 2026: R2 / rank / top tenth | real EURUSD 2026 |
|---|---|---|
| native ATR M1 | 0.51 / 0.74 / 55% | 0.42 / 0.70 / 46% |
| native EWMA M1 | 0.49 / 0.72 / 53% | 0.39 / 0.71 / 47% |
| ATR H1 | 0.18 / 0.44 / 37% | -0.24 / 0.28 / 25% |
| all existing combined | 0.56 / 0.75 / 56% | 0.47 / 0.72 / 48% |
| simple (trailing vol, time) | 0.57 / 0.79 / 57% | 0.38 / 0.77 / 53% |
| new, simple + ratios | 0.60 / 0.80 / 57% | 0.49 / 0.78 / 53% |

New against combined existing, error cut: 9.1% (6.2 to 12.0) on EURUSDT and
4.1% (1.5 to 6.8) on EURUSD. Both sets had been scored before this comparison.

The DSE.18 PERSISTENT state is not a volatility forecaster: 4.6% (EURUSDT) and
9.6% (EURUSD) of flagged ready origins fell in the busiest tenth.

## 2026-12-28: plan for a fresh test on real EUR/USD 2023-2024 (before scoring)

Owner-supplied M1 candles 2023-2026 (`data/raw_m1_4y/`, UTC, provider not
stated). No duplicates; 20784 flat in-session candles; missing minutes are
mostly holidays and are not filled. At 15 and 60 minutes, returns correlate
0.92-0.98 with EUR/USDT and with the Twelve Data set. Minute for minute they
match EUR/USDT; the Twelve Data set appears stamped about one minute late.

Test (`risk18_real.py`): frozen method, A fitted on EUR/USDT 2025 and scored
on real 2023 and 2024; B refitted on real 2023 and scored on 2024. Pass: 95%
range of the error cut above zero against both the simple model and the three
existing measures combined. 2025 onwards is not used (seen via other feeds).

Result: not run. 2023 and 2024 give 0 samples. The missing minutes are spread
out (5094 gaps, 3937 of them a single minute, most frequent just after 17:00
New York) and the native rules restart history at each one, so 50 contiguous
H4 bars are never reached. Nothing was filled or scored; 2023-2024 remain
unseen. Filling needs an owner decision.

Owner decision, 2026-12-28 (before scoring): fill in-session gaps of up to 10
minutes with flat candles at the previous close, in a separate marked copy of
2023-2024 (`fill18.py`, `data/filled_m1/`), for this research test only. No
origin whose next-hour label holds a filled minute is scored or fitted. Native
rules, pass mark and method are unchanged.

### Result (run once)

2214 (2023) and 2110 (2024) minutes filled; 46554 and 58973 origins scored.
Error cut of new forecast, % (95% range):

| Case | vs simple | vs existing combined | R2 new / simple / existing | Pass |
|---|---|---|---|---|
| A, 2023 | 2.7 (1.2 to 4.2) | 10.0 (8.4 to 11.8) | 0.61 / 0.60 / 0.57 | yes |
| A, 2024 | 22.5 (20.0 to 25.1) | -1.6 (-3.3 to -0.0) | 0.58 / 0.46 / 0.59 | no |
| B, 2024 | 3.7 (2.0 to 5.5) | 23.6 (20.8 to 26.1) | 0.66 / 0.65 / 0.56 | yes |

Ratios added to the simple model in all three cases. The model frozen on
EUR/USDT 2025 did not beat the existing measures on real 2024. Refitting on
the previous year of the same feed did. In B the existing measures were also
recalibrated on 2023. Results hold for gap-filled data and complete hours only.
2023-2024 are now seen.

## 2026-12-28: why the ratios missed on 2024, and a tighter version (development)

All data below had been scored before. `ratio_diagnose.py`, `ratio_tighten.py`.

Level: mean log volatility was 2.27 (EUR/USDT 2025) against 1.89 (EUR/USD
2024); 1st percentiles 1.67 and 0.99. Trees cannot predict below the training
range, so `simple_trees` fell to R2 0.46 on 2024. The ATR ratios and H4
moving-average pairs shifted most between those sets.

Groups, on the ridge base: the move-size fields (ATR, band width, bar range,
velocity, acceleration, volatility change) alone gave as much as all 55 fields
in three of four cases and nearly as much in the fourth. Removing them cost the
most in all four.

R2 (train to test):

| Version | B25-R23 | B25-R24 | R23-R24 | B25-B26 |
|---|---|---|---|---|
| frozen, all ratios | 0.610 | 0.584 | 0.665 | 0.597 |
| move-size ratios only | 0.617 | 0.591 | 0.664 | 0.601 |
| log size ratios in linear base + trees | 0.652 | 0.647 | 0.690 | 0.625 |
| existing combined | 0.567 | 0.591 | 0.561 | 0.557 |

Candidate: `log_size_linear_plus_trees` (ridge on the simple features and the
logs of ATR, band width, range and volatility change on six frames; trees on
simple features plus the six move-size fields correct it). Picked from seven
versions on seen data, so these figures are optimistic. It is frozen for one
test on unseen data: fit on EUR/USDT 2025, pass if the 95% range of the error
cut is above zero against both existing combined and the previously frozen
model.

2022 EUR/USD M1 received 2026-12-28 (same owner source): 372879 candles, 1518
missing in-session minutes, 0 samples unfilled. `risk18_fresh22.py` is the
frozen test. Not run; gap filling for 2022 awaits the owner's approval.

Owner approved gap filling for 2022, 2026-12-28 (same rule as 2023-2024),
before scoring.

### Result, 2022 (run once): pass

1495 minutes filled; 59871 origins scored over 239 days. R2 (rank, busiest
tenth caught): candidate 0.683 (0.858, 56%), previous frozen 0.659 (0.845,
53%), existing combined 0.598 (0.811, 52%). Error cut of the candidate: 21.1%
(19.9 to 22.4) against existing combined, 7.0% (6.2 to 8.0) against the
previous frozen model. Fit on EUR/USDT 2025, so this scores an earlier year
with a later model; it tests transfer, not forward prediction. Research only:
no order authority, no trading result, DSE.18.3 stays open. 2022 is now seen.

## 2026-12-28: shadow logger switched to the tighter version (owner approved)

`tight18.py` holds the model; its 2022 predictions equal the tested ones
exactly. Each record now names the model and also keeps the previous and simple
forecasts. On 2026 (data seen before) error against existing combined is 15.4%
lower on EUR/USDT and 10.3% lower on EUR/USD; against the previous version 6.9%
and 6.4% lower. The logger still runs on recorded candles only.

## 2026-12-30: implementation plan step 1, usual volatility at this hour (development)

Rule fixed before the run: keep only if the 95% range of the error cut against
the current tighter model is above zero on all four pairs. All data already seen.

| Train to test | R² current | R² with input | Error cut % (95% range) |
|---|---|---|---|
| Binance 2025 to real 2023 | 0.652 | 0.716 | 18.4 (15.9 to 20.9) |
| Binance 2025 to real 2024 | 0.647 | 0.695 | 13.7 (10.3 to 16.6) |
| Real 2023 to real 2024 | 0.690 | 0.725 | 11.5 (7.7 to 15.0) |
| Binance 2025 to Binance 2026 | 0.625 | 0.630 | 1.2 (-1.1 to 3.5) |

Result: not kept under the rule. The shadow logger is unchanged.

### Further input groups, same rule, each added alone (error cut %, 95% range)

| Train to test | Range, jump, up/down variance | 1, 5, 22 day memory |
|---|---|---|
| Binance 2025 to real 2023 | -0.6 (-1.3 to 0.2) | 2.2 (1.8 to 2.7) |
| Binance 2025 to real 2024 | 4.6 (3.7 to 5.4) | 3.5 (2.9 to 4.1) |
| Real 2023 to real 2024 | -1.6 (-2.4 to -0.9) | -5.4 (-7.2 to -3.7) |
| Binance 2025 to Binance 2026 | -0.3 (-0.9 to 0.4) | -2.0 (-3.6 to -0.6) |

Result: neither kept. Volume inputs not tested: the meaning of the EUR/USD
volume column is not known.

## 2026-12-30: network block A, run 1 (research only)

Proposal frozen and pushed before training: `proposal_block_a18.json`. TRAIN is
Binance 2025, PROBE real 2023, development check real 2024, final data not
supplied. Run record: `runs/block_a_run1/` (trajectory, weights, result).

113 inputs, 9409 parameters, 40 epochs. PROBE squared error against the tighter
model: best at epoch 1 (13.8% lower), last epoch 5.8% lower.

Result: **nothing selected.** Every epoch had at least five groups where the
network was not better (hours 00, 08, 09, 10 among them), and the final ten
epochs broke the 5% channel rule in hours 00, 03, 15, 16 and 23, which
invalidates the run. The 2024 development check was therefore not scored.

Not implemented from framework V8.4: corpus record commitments, independent
replay validator, CAL, TEST and CERT. Y is defined here as the direction of
PROBE error over the last five epochs, or oscillating.

## 2026-12-30: traded volume as a volatility accelerator (development, not kept)

Requested by the owner. Ten scale-free ratios in `volume18.py`: volume against
its usual level at the same clock time (1, 5, 15, 60, 240 min), short over long
volume, the largest recent minute, and the change in surprise. Same keep rule.

| Train to test | Error cut % (95% range) |
|---|---|
| Binance 2025 to real 2023 | -1.1 (-2.0 to -0.3) |
| Binance 2025 to real 2024 | -2.6 (-3.2 to -2.0) |
| Real 2023 to real 2024 | -0.9 (-1.9 to 0.2) |
| Binance 2025 to Binance 2026 | -1.2 (-1.9 to -0.5) |

Volume does go with volatility: on real EUR/USD, next-hour volatility after the
busiest fifth of 15-minute volume (against usual) was 11.0 bps against 8.2 in
the quietest fifth in 2023, and 9.0 against 6.4 in 2024. Actual over forecast is
nearly flat across the fifths, so the current model already carries this.
Only the 60-minute horizon was tested. Native ratio fields are unchanged; the
native `vol_change` field measures volatility change, not volume.

## 2026-12-30: all six timeframes as forecast horizons (development)

`horizons18.py`, same recipes refit per horizon, same four pairs and keep rule.
Pairs in order: B25 to R23, B25 to R24, R23 to R24, B25 to B26.

| Horizon (min) | R² of current recipe | Error cut from volume, % | Volume kept |
|---|---|---|---|
| 1 | 0.03, -0.03, 0.23, 0.08 | 2.6, 3.1, 0.0, 0.1 | no |
| 5 | 0.54, 0.55, 0.57, 0.28 | 1.0, 1.1, 0.6, 0.0 | no |
| 15 | 0.65, 0.66, 0.69, 0.51 | -0.5, -2.0, 1.1, 0.1 | no |
| 30 | 0.67, 0.67, 0.71, 0.60 | -0.5, -2.3, 1.1, -0.6 | no |
| 60 | 0.65, 0.65, 0.69, 0.63 | -1.1, -2.6, -0.9, -1.2 | no |
| 240 | 0.50, 0.50, 0.54, 0.57 | 0.7, 0.4, -3.2, -1.0 | no |

At 5 minutes volume helps on three pairs with ranges above zero; the fourth is
0.04 (-0.09 to 0.17). Only the 60-minute model is the tested tighter model; the
other horizons are refits seen here for the first time on already used data.

## 2026-12-30: order oracle, 30 and 60 minutes (development, shadow only)

`oracle18.py`: forecast (fit on Binance 2025, no volume) and the chance of a
move of at least 5, 10 or 20 bps from the close, either direction. Chances are
calibrated on real 2023 and checked on real 2024 and Binance 2026.

Declared rule (Brier error below the constant 2023 rate on both checks): met at
30 and 60 minutes. On 2024 the stated and observed rates agree closely; on
Binance 2026 the stated chances are mostly too high, so calibrate on the venue
where it is used. Added after the first run: against the same chances from the
simple forecast (past volatility and time), Brier error is only 0.7 to 4.8%
lower, and three of twelve ranges include zero. Most of the information is in
past volatility and time of day. No order authority; no trading result.

## 2026-12-30: owner's volatility rule tried on past data (shadow only)

Rule as stated by the owner: trade in the middle and fourth volatility fifths,
based on technicals, take profit at the highest, never enter at the lowest.
Assumed in `trade18.py`: direction = DSE.17 reference (last 120 minutes), stop
0.5 ATR, 60 minutes at most, one trade at a time, take profit when the 60-minute
forecast reaches the top fifth while ahead, 4 bps cost. Fifth edges from 2023
(for 2024) and from Binance 2025 (for 2026).

| Per trade, bps | Real 2024 | Binance 2026 |
|---|---|---|
| Every entry, stop/1 ATR target: trades, gross, net | 9364, -0.04, -4.04 | 7877, -0.12, -4.12 |
| Middle and fourth only, same exits | 3612, -0.15, -4.15 | 3031, 0.09, -3.91 |
| Owner's rule | 3013, -0.05, -4.05 | 2576, 0.27, -3.73 |
| Rule minus every entry, gross (95% range) | -0.01 (-0.19 to 0.17) | 0.38 (0.13 to 0.65) |

Gross results are about zero in every variant: the direction signal has no edge,
and choosing the volatility level does not give it one. The lower total loss
comes from trading less. No profitable rule was found.

## 2026-12-30: screen of several strategy types with volatility gates (development)

`screen18.py`: 7 signals, 5 timeframes, 3 holding times, with and without the
middle/fourth gate, 210 configurations. Selected on real 2023 by a rule declared
before the run, then scored on 2022, 2024 and Binance 2026.

13 configurations were selected, about what chance alone would give. Together,
gross bps per trade: 2023 2.43, 2022 -0.54, 2024 0.10, 2026 -0.13. The 2023
result did not carry over. No profitable strategy was found.

## 2026-12-30: threshold rules on the native ratios (development, none confirmed)

`thresholds18.py`, requested by the owner. 1106 threshold conditions on the 330
ratios, singly and in pairs, with and without the volatility gate, 60 and 240
bars. Rules declared before the run: discovery on real 2022 and 2023,
confirmation on real 2024, Binance 2026 only for confirmed rules.

49 rules passed discovery, 20 distinct ones were kept, **0 confirmed**. The same
search on time-shifted returns kept 2 to 20 and confirmed 0 or 1, so the result
is no better than chance. The nearest, H4 close near the lower band (bb_low <=
0.239) with M1 pivot1 <= -1.45, long, 60 bars, made 0.69, 1.06 and 0.76 bps
gross in 2022, 2023 and 2024: below the 1 bps rule and below assumed costs.
Real EUR/USD 2025 has not been used for any direction test.

## 2026-12-30: owner requirement, predict high volatility

Read as: identify hours with volatility at least 1.5 times the average (mean
hourly volatility of the previous 20 days). Current 60-minute model, fit on
Binance 2025 (`highvol18.py`):

| Tested on | High hours | Right when it says high | High hours caught | Move over 10 bps: all / when called |
|---|---|---|---|---|
| Real 2023 | 15% | 77% | 46% | 41% / 85% |
| Real 2024 | 16% | 73% | 59% | 27% / 69% |
| Binance 2026 | 8% | 65% | 42% | 24% / 75% |

A network proposal must add these hours as a checked group and report both
numbers against the current model. Block A run 1 predates this requirement.

## 2026-12-30: trend and scalping combined (development, shadow only)

`combo18.py`, requested by the owner: H1 and H4 trend sets the side; M5 entries
(RSI dip, band dip, breakout) with 5, 10 or 15 bps target and stop; a day-long
trend leg; three volatility gates. 30 variants fixed before the run, all on
2022, 2023, 2024 (real) and 2026 (Binance).

- One variant of 30 was positive gross in all four years: band dip with trend,
  5 bps, any volatility: 0.30, 0.19, 0.17, 0.07 bps per trade.
- No scalp variant with 100 or more trades made more than 2.3 bps gross in any
  year, below a 10 to 15 bps cost and mostly below 1 bps.
- Breakouts with the trend were mostly negative gross.
- Day-long trend leg: 3.0, -0.8, -3.0, -1.6 bps at any volatility; no edge.

No profitable combination was found.

## 2026-12-30: chasing 10 to 15 bps per trade (development, shadow only)

Owner clarification: 10-15 bps is the profit to aim for, not the cost; this
replaces the reading in the previous reply. `targets18.py`: the combo18 entries
and gates, targets 10 and 15 bps, stop 0.5, 1 or 2 times the target, 240 bars:
54 variants. Positive in all four years: 2 gross, 0 after 1 bps, 0 after 4 bps.
Break-even win rate for target T, stop S, cost C is (S+C)/(T+S); observed win
rates were at or below it.

## 2026-12-30: target set by volatility regime (development, shadow only)

Owner rule: chase 20+ bps in high-volatility hours, 10-15 bps in mid. `regime18.py`,
36 variants fixed before the run. **None was positive in all four years even
before cost.** Average gross over variants, bps per trade, 2022, 2023, 2024,
2026: mid -0.09, 0.60, 0.25, -0.72; high 0.46, 0.52, -0.97, -0.25.

## 2026-12-31: scheduled news (development, shadow only)

Source: high-impact EUR and USD releases, see `data/news/README.md`. Release
minutes are 8 to 15 times a normal 1-minute range in 2022-2024, so the times
line up.

**Direction.** The release minute moved with the sign of actual minus forecast
81%, 82% and 87% of the time (2022, 2023, 2024), 8.5 to 11.4 bps on average,
with little after it (next 60 minutes 2.7, -0.3, 1.3 bps).

**Entering after the release** (`news18.py`, 48 variants fixed before the run):
8 were positive gross in all of 2022-2024, none above 1 bps in all three. One
passed discovery on 2022-2023 and was negative on 2024. No edge found.

**Volatility** (`newsvol18.py`, release schedule only, never the actual):

| fit, test | R2 before | R2 with schedule | error cut % (95%) |
|---|---|---|---|
| Binance 2025, real 2023 | 0.652 | 0.716 | 18.4 (13.6, 23.4) |
| Binance 2025, real 2024 | 0.647 | 0.708 | 17.2 (13.0, 21.9) |
| real 2023, real 2024 | 0.690 | 0.778 | 28.4 (23.5, 33.6) |
| Binance 2025, Binance Jan 2026 | 0.508 | 0.520 | 2.5 (-7.6, 16.2) |

The keep rule is applied to the first three (the calendar ends in January 2026,
so the fourth pair could not be a full year). High hours (1.5 x average) caught:
46% to 56% (2023), 59% to 70% (2024), with right-when-called 77% to 81% and 73%
to 78%; January 2026 slightly worse (50% to 47%). Kept as a candidate input;
the shadow logger is unchanged.

**Orders on both sides before a release** (`straddle18.py`, 18 variants): with
fills at the order level and a 10 bps stop, all 9 were positive in 2022, 2023,
2024 and in real 2025 (run afterwards, unfilled file), up to about 4 bps per
trade before cost. With the fill moved half-way to the trigger minute's extreme,
none of the 9 stayed positive in all four years; with the fill at the extreme,
all were clearly negative. **The result depends entirely on execution and
1-minute bars cannot settle it.** It needs bid/ask ticks or a demo-account log.

## 2026-12-31: release orders on bid/ask ticks (development, shadow only)

`ticks18.py` replays the two-sided orders on one month of EUR/USD bid/ask ticks
(2023-11-15 to 2023-12-15, UTC+2), 27 releases. Source:
github.com/TsePinDF/EURUSD-Spread-Analysis, file in `assets/`; third party,
broker and licence not stated, not stored here. The release minute range is
16.6 bps against 2.4 bps ten minutes earlier, so the times line up.

Median spread 0.19 bps 60 s before and 0.64 bps 1 s after. Net of spread, before
commission, over 27 variants (3 offsets, 3 targets, 3 delays):

| delay after the level is touched | positive variants of 9 | entry slippage bps |
|---|---|---|
| none | 7 | 0.8 to 1.8 |
| 0.3 s | 2 (one of them 0.01) | 2.4 to 4.4 |
| 1 s | 0 | 3.4 to 5.0 |

With any realistic delay the paper profit of `straddle18.py` mostly disappears.
27 events are too few to prove it either way, but they point the same way as the
1-minute stress test. Not a candidate strategy.

## 2027-01-02: all inputs together (`strategy18.py`, development, shadow only)

Protocol committed before the run (see the file's docstring): ratios,
volatility forecast, returns, time, release schedule and surprise, and on
Binance the order-flow volumes; ridge and trees; 36 variants per track.

| track | test periods | passes | passes with shifted targets |
|---|---|---|---|
| real EUR/USD | 2023, 2024 | 0 of 36 | 0 |
| Binance with order flow | Sep-Dec 2025, 2026 | 0 of 36 | 0 |

Closest: ridge at 240 minutes on real EUR/USD was above 1 bps gross in both
years in several variants (for example 2.2 and 3.4 bps in the top 1 percent,
78 and 84 trades), with day-t of net below 1. Four variants cleared 1 bps gross
in both years against two with shifted targets, so this is not distinguishable
from luck. No variant cleared that on Binance. Real EUR/USD 2025 was not read.

**No profitable strategy.**
