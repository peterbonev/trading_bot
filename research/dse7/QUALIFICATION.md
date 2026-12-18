# DSE.7 — ten independently trained disaster experts
All ten implemented as separate MLPs, 30 independent fits in three rounds. Each has 124 causal features, separate normalizer/weights, one applicability output and 128 economic outputs. Six timescales; 960 M1 observations (only four H4 bars), 60 future M1 teacher-only. Experimental action tensor matches standard direction/horizon/stop/target dimensions 2x4x4x4, not native ABI or original label parity. Close-only simulated barrier labels, synthetic spreads/volumes/forecast errors, historical train-fold absolute-return quantiles from 12,000 XAUUSDT M1 bars. Inspected full 24,000 historical M1 bars but did not train on actual price paths; XAUUSDT not broker XAUUSD. No real disaster annotations or bid/ask. Independent seeded episodes, not continuous chronological market replay.

Initial two rounds 26,400 episodes; third hard-negative round adds 20,900. Total 47,300 independent generated episodes, 6,054,400 teacher candidate values. Third-round training 19,800 rows, 1,800 positive per expert, normal and cross-regime hard negatives mined only from training. Separate calibration and fresh confirmation before fresh tests. Four round3, three round2 and three round1 selected. All 30 model weights retained. Model scores not probability-calibrated. Individual fits stop by validation or epoch limit; convergence not proven.

| Expert | Selected round | Fresh recall | Stress recall | Fresh precision |
|---|---:|---:|---:|---:|
| Reversal | 1 | 40.8% | 37.6% | 92.7% |
| Acceleration | 3 | 75.2% | 65.6% | 97.9% |
| Flash initial | 3 | 86.2% | 82.0% | 99.8% |
| Flash continuation | 3 | 90.8% | 84.8% | 99.6% |
| Flash stabilization | 3 | 89.6% | 82.4% | 99.1% |
| Violent rebound | 2 | 88.8% | 83.0% | 99.3% |
| Oscillation | 1 | 85.6% | 78.6% | 92.2% |
| Signal collapse | 2 | 88.2% | 80.8% | 90.4% |
| Liquidity deterioration | 1 | 87.6% | 84.4% | 100% |
| Recovery | 2 | 91.4% | 83.0% | 99.3% |

Fresh test and stress test each 5,500 configurations (500 each class). Deterministic research selection, not actual orchestrator integration; normal reference is simple simulated trend rule, not actual standard experts. Normal coverage 99.2%, 99.6%; normal utility 0.146211 vs 0.151819, 0.210654 vs 0.211588. Disaster utility 0.197308 vs 0.052825, 0.206529 vs 0.062898. Collapse admissions 59/500 and 95/500. Full normal economic non-regression FAIL; complete collapse rejection FAIL; no final promotion. Positive net fraction not directional accuracy. No sequential portfolio or sizing; action subset conservative TP/SL/horizon but explicit inverse and exposure not enforced.

Native expert.c/expert.h: all 30 models, 3,840 model-observation pairs, 495,360 scalar outputs, max Python/C11 error 1.1324882507324219e-6; 60 malformed NaN tests plus 12 malformed native safety cases PASS under ASan/UBSan. Research inference only, no full native build, original 3D-Argmax or HF-X integration. Main untouched. Training scripts, exact corpora, weights and manifests in separate local downloadable archives. No actual historical-market training, broker authentication or order submission. Production HOLD.
