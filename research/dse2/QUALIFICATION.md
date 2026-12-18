# DSE.2 — isolated synthetic disaster expert research

Predecessor report pinned to 65e8f283ed1159a3279b4612cdb36520be3866de (research/dse1/QUALIFICATION.md). Actual DSE.1 source/weights were not available in GitHub; this is a standalone surrogate, not a regression of the original executable. Production HOLD. No orders.

Two iterations, each 15,000 training, 7,200 calibration, 36,000 held-out rows across two model initialization/test seeds. Six synthetic path classes, 20 causal features, eight action candidates (normal, abstain, +/- direction with three TP/SL/exposure combinations). One MLP regime classifier and three separate MLP multi-output utility regressors supply proposals to one selector. Offline Python only. Future marks used only for labels/evaluation. Exit at first observed crossed mark, no guaranteed stop price. Hard spread veto >0.8. Relative utility residual penalty calibrated at the 60th percentile (not a statistical safety guarantee). Iteration 2 adds causal structural evidence and collapse abstention; collapse economic NN is trained but its action is replaced by the deterministic veto. No live execution. 

Iteration 1: normal override 2/3000 and 0/3000, guarded normal delta -0.00217 and 0. Collapse remained negative. Iteration 2 used different test seeds and shifted synthetic training.

Iteration 2 mean utility (two seeds, normalized units per origin):
| Scenario | Surrogate frozen | Guard | Candidate | Coverage |
|---|---:|---:|---:|---:|
| Normal | 1.97482 | 1.95710 | 1.95710 | 98.57% |
| Reversal | -2.49016 | -2.44726 | 1.29090 | 98.70% |
| Acceleration | 2.23655 | 2.20926 | 2.20926 | 98.27% |
| Flash/rebound | 1.13434 | 1.12754 | 1.12754 | 98.52% |
| Choppy | -0.38511 | -0.36294 | -0.35926 | 97.78% |
| Collapse | -0.43214 | -0.41388 | -0.00392 | 2.52% |

Normal guarded policy identical on 6000 test origins; 86 high spread vetoes, so full frozen economic non-regression still fails. Zero entries above spread threshold. Reversal profitable both seeds. Flash/acceleration unchanged vs guard, no crisis superiority. Choppy remains negative. Collapse loss sharply reduced but remains negative and abstention is a deterministic rule, not evidence of NN economic superiority. Reversal grid winner uses unchanged TP (1.0x), tighter SL (0.8x) and reduced exposure (0.65x); strict reduced TP not qualified. Coverage is trade admission in this simulator, not actual original policy coverage. No original 3D-Argmax integration, true market data, native inference, HF-X, portfolio/execution stress, or production qualification. No full model weights exported. Test generator shares structural templates with training; no independent real market evidence. No claims of actual account returns.

Artifact hashes (local, downloadable separately):
- experiment.py: 01bd8c700b329d37a86438de57c0db6493c60e2a60a8549a5efbfc19628fe5d5
- experiment_v1.py: 8ccf45e2c33e4e927178c405fbc8960e1d9f238e3f410a5eac9c5b5d4c4ff86d
- results.json: 7ffab7d4940c2a34f7b2cdff1b81ce130fab3b9631de89cac2f5340c7fd5423c
- results_v1.json: e5af4bf23ad349f979869283014ff583cb30e82cca9cf5459d393f9e28e25d9c

Next: recover exact DSE.1 source, integrate causal flash phase and choppy economic evidence, independently test collapse residual admissions and full normal frozen non-regression, export qualified native weights only after real-market qualification.
