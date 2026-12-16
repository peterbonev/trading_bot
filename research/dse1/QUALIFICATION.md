# DSE.1 — Single-selector inverse behavior baseline

Research only, production HOLD. No second orchestrator. No training or calibration. Frozen NN.5J policy retained. Four replay arms: frozen; dynamic spread/adverse-shock guard only; inverse confirmed shock proposal; observed-direction confirmed shock proposal. Crisis TP=0.8x normal, SL=0.9x normal, exposure=0.65x normal. Spread limit 0.8 normalized units; jump threshold 3; aligned two-step threshold 3.5. At most one extra crisis entry. No oracle scenario labels used in selection. No independent positive-utility admission for crisis proposals; exploratory only.

15 scenarios x 24,576 origins, four arms, 1,474,560 policy-origin evaluations. Archived scenarios use seeds 303/404/505; new mixed gap, late acceleration, choppy shock use 606/707/808. All 12 archived mean utilities and coverage reproduced. Frozen policy unchanged.

| Scenario | Frozen | Guard | Inverse | Conditional |
|---|---:|---:|---:|---:|
| Normal | 1.7248 | 1.6699 | 1.6197 | 1.6787 |
| Down gap | 1.0507 | 1.0213 | 0.6834 | 1.1556 |
| Up gap | 1.3280 | 1.2928 | 0.9513 | 1.4362 |
| Reversal | -1.2933 | -0.3531 | 1.1948 | 1.1837 |
| 8x volatility | 0.6819 | 0.5981 | 0.2008 | 0.4329 |
| Flash crash/rebound | 1.7056 | 1.0898 | 1.1265 | -3.0500 |
| Initial spread shock | 0 | 0 | 0 | 0 |
| Late spread shock | -1.3155 | -0.3777 | -0.3777 | -0.3777 |
| Delayed spread shock | -0.0644 | -0.1713 | -0.1996 | -0.1641 |
| 10x slippage | 1.0606 | 1.0238 | 0.9465 | 1.0033 |
| Zero signal | -0.2872 | -0.2870 | -0.2877 | -0.2872 |
| Combined crisis | -2.4231 | -0.6919 | -0.6919 | -0.6919 |
| Mixed gap | 1.1514 | 0.7883 | 0.5166 | 1.4390 |
| Acceleration | 2.1424 | 2.1041 | 0.7161 | 3.5954 |
| Choppy shock | 0.6811 | 0.4349 | 0.8290 | -2.6461 |

Synthetic volatility-normalized net utility per origin, not account returns. Normal coverage 95.98% frozen / 95.97% conditional; normal positive-origin fraction 88.71% / 86.64%; 1,515 extra disaster orders in normal conditional replay. Combined crisis loss reduction approximately 71.45%, attributable to guard. Worst combined trade -26.69 -> -5.60. All guarded arms zero entries above spread threshold; 5/5 offline malformed-input preflight tests passed (negative/out-of-range cell, NaN, Inf, negative spread). Preflight uses full offline path; causal runtime malformed-observation handling remains unqualified. Existing position gap loss cannot be prevented after the gap. Normal economic non-regression FAIL; zero signal FAIL; flash/choppy observed direction FAIL. No admission to production. No full NN or HF-X integration; generator-supplied regime and normal volatility scale remain assumptions. No actual portfolio margin, liquidation, latency, market liquidity or realized broker results. The inverse proposal is opposite the normal proposal evaluated at the current decision time, not necessarily opposite an existing position. Fresh scenarios are designed research controls, not blind independent market qualification.

Local artifact SHA256:
- disaster_policy.py: 710cb7a2775f6a24353af449350c6cb0d01f6239453e0cb59ceb3434e3ff436d
- results.json: 0e102238ac018490092277eb40c379adea0f8c1f976f0efcd6e846c5985f96d0

Only report published; local source and results supplied separately due direct Git DNS failure. Next: disaster expert ontology and causal 3D-Argmax corpus; separate persistent reversal, acceleration, transient dislocation, oscillation, and signal collapse labels; independently evaluate TP/SL and exposure grids; add positive utility admission vs guard-only; preserve one shared orchestrator. No orders submitted.
