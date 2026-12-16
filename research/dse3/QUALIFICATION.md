# DSE.3 — temporal disaster reasoning (isolated research)
DSE.2 archive recovered; all four published source/result hashes match. DSE.1 source remains unavailable. No native bot regression, no broker or order authority. Single selector, one MLP regime gate and four MLP economic groups. Nine synthetic regimes, 40 causal features (12 observations, agreement/spread/cost and five multiscale summaries), 14 actions (normal, abstain, 12 conservative direction/TP/SL/exposure/horizon combinations), utility tensor 14400 x 14 x 3. Argmax histogram generated; only final-horizon economic vectors used in training, not native 3D-Argmax integration. No future inputs. Simulated marks, not broker bars. Test regime templates share generator with training, with noise, hidden future direction flips and normal shock impostors. No sequential portfolio simulation.

Three iterations, each 14,400 training, 7,200 calibration, 36,000 held-out rows across two model/test seeds. Same training/calibration corpus; fresh test seeds each iteration. V1 global confidence 1.0 disabled all experts. V2 independent phase thresholds yielded 4/4000 unwanted normal overrides; calibration selection lacked comparison to previously admitted phases. V3 corrected incremental selection and added 6000 normal-only calibration challenges. V3 mean per-origin normalized utility:
| Scenario | Guard | Candidate |
|---|---:|---:|
| Normal | 1.93771 | 1.93771 |
| Reversal | -2.48259 | 0.55543 |
| Acceleration | 2.26735 | 2.26735 |
| Flash fall | -1.38478 | -1.38087 |
| Flash stabilization | -0.16296 | -0.15492 |
| Flash rebound | 0.97539 | 0.97539 |
| Flash continuation | -1.32636 | -0.02399 |
| Oscillation | -0.49093 | -0.49188 |
| Collapse | -0.35427 | -0.04599 |

Normal guarded parity 0/4000 overrides, 98.55% coverage, 58 spread vetoes. Unguarded frozen normal 1.95297; full non-regression FAIL (~0.78% loss). Zero spread violations. Reversal profitable both seeds; most inverse admissions use TP .8, SL .85, exposure .65, horizon 6 or 12. Continuation loss reduction 98.19% but residual negative both seeds. Collapse reduction 87.02%, 709 normal and 8 crisis actions still admitted out of 4000 collapse origins; abstention on confirmed collapse only. Fall/stabilization paired confidence intervals include zero. Oscillation expert disabled by phase calibration, one misclassified crisis action; FAIL. Acceleration/rebound unchanged. Two MLP convergence warnings at 80 iterations in final run. No exported weights, real data, original native 3D-Argmax, HF-X or production tests. Guard threshold not relaxed. No orders.

Local source/result SHA256:
experiment.py c76109e625af5f5ce61ed4474bf5f7cfe9f541a1cf5a0787155363c110c813e0
experiment_v1.py c7d5877e73113cfd4bd1515efc52c78e8e97f987cb8eaf0a59d97c9680ffbf4d
experiment_v2.py 9c401843fdbdf7326d14f5aca9d64f4735d7f63b151946cd24e24e2ab3146d4c
results.json 1e990a05369d64b2c0033b953e425d5dcc9a1d6545decb9e6641d1a6dee8cc0d
results_v1.json 5bb0d6e51e7c5ce85f6e924cf3cd86ee35807d9b6b1ababa6e22f9914321e196
results_v2.json 4442475ba6ddc4bfec85cf15affa6693db83f0638ced98da4d35160e8832c88e

Only report published via connector; direct Git DNS unavailable. Source and logs separate archive. Next: causal ambiguity/no-trade envelope, detect collapse independent of regime argmax, distinguish initial shock from normal impostor, qualify oscillatory evidence, true chronology and native integration. Main untouched. Production HOLD.
