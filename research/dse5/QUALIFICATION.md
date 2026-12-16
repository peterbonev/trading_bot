# DSE.5 — Temporal ambiguity and economic uncertainty
DSE.4 archive recovered; six manifest entries verified; original C11 replay output identical. DSE.3 source/weights unavailable. Direct Git DNS unavailable. Four actual C11 source/header files published in this research directory and fetched back with exact matching Git blob SHA. No production CMake integration, no actual market data, no broker authorization or orders. Main not modified.

## Native component
Nine consecutive logical observations, three timeframe scores, agreement and reliability. Three degraded observations veto entry. Origin/generation and expiry validated against trusted caller values; last agreement/reliability equal current values. Caller authentication, issued-at freshness and actual HF-X binding remain outstanding. Thresholds hand-selected. Existing spread and proposal protections preserved.
DSE4 paired instantaneous replay with newly constructed history: normal 3549/4000 unchanged, utility delta zero; collapse 600/4000 -> 120/4000, 480/480 intentionally visible historical cases rejected, 120/120 deliberately indistinguishable histories admitted. 80% reduction conditional on constructed history, not real-market or DSE3 replay. Recovery stress 3800/4000 with all spreads eligible. Optimized C11 and ASan/UBSan match; invalid/expired 8/8, boundary 2/2, prior protection 2/2.

## Independent synthetic model experiment
Two seeds 17/29; each 8000 train, 4000 calibration, 12000 test. Six latent modes, 47 causal features. Classifier hidden sizes 48/24; economic regressor 64/32. Early stopping iterations 34/40 and 22/29, zero iteration-limit warnings. Research tensor 8000 x 14 x 3 per seed; experimental action mapping (HOLD, baseline, 12 direction/TP/SL/exposure combinations; horizons 3,6,12), not DSE3/native parity. Simulated close-only paths; no sequential portfolio or actual broker execution. Python reference only checks spread and instantaneous agreement/reliability, not DSE4 economic bounds. Different synthetic spread distribution; not comparable to DSE4 coverage. Learned and deterministic guards independently tested; learned threshold calibrated at >=99% guarded normal retention.

| Policy | Mean normal coverage | Collapse admissions / 4784 | Mean normal utility | Mean collapse utility |
|---|---:|---:|---:|---:|
| Guarded | 97.53% | 4648 | 0.904744 | -0.132113 |
| Temporal | 92.24% | 1108 | 0.811982 | -0.028259 |
| Learned | 96.53% | 3831 | 0.886830 | -0.123845 |
| Economic | 0% | 0 | 0 | 0 |

Unguarded normal utility 0.924137. Temporal and learned regressions vs guarded 10.25% and 1.98%; vs unguarded 12.14% and 4.04%. New corpus, not comparable to DSE3 0.78%. One-sided 90% split-conformal realized-return bounds stratified by observed degradation: cellwise coverage 88.58–90.48%, not simultaneous or post-selection guaranteed. All economic candidates rejected. Full non-regression FAIL; collapse rejection FAIL; no final architecture change. Need separate positive and negative magnitude estimation, uncertainty bounds on conditional expected net utility and tail-risk constraints, matched chronological qualification. Native 3D-Argmax and HF-X HOLD. Local archive includes predecessor, C tests, Python training, weights, logs, JSON results and manifest. Production HOLD.
