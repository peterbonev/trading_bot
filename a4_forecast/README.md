# A4.13A.144 — native forecasting evidence kernels

Research-only extension on r182-candle-diagnosis. No orders, broker calls, or changes to existing execution. The manifest is HOLD; no fitted coefficients are supplied. The boolean gate is an interface stub, not a signature verifier or a live integration.

## Implemented
C11 header-only numerical kernels: intraday log-HAR (5/15/30/60 trailing mean-square returns), GARCH(1,1) conditional and average forward variance, three-regime forward HMM (caller supplies likelihoods and fitted transition matrix), two-state local-linear Kalman filter (level and velocity; acceleration not yet implemented), and three linear quantiles (caller supplies fitted coefficients; crossing rejected). No allocation. Caller owns valid non-null buffers, exact sizes, gap-free causal input and state reset on session gaps. Quantile fitting, HMM emissions/EM and coefficient training are not implemented here.

Run locally, never GitHub Actions:

    cc -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation test.c -lm -o /tmp/a4test
    /tmp/a4test

The smoke checks were executed on a local copy; numerical correctness and out-of-sample profitability beyond the smoke checks remain unqualified.

## Integration contract
Deterministic engine proposes trades. Qualified native NN validates/rejects. HF-X/HyperROOT remains profitability evidence. These new kernels can produce optional causal training teacher evidence or, after separate qualification, runtime evidence. ARIMA + 3D + Argmax remain training only, not a runtime decision stage. Python is reserved for offline NN training. Do not feed teacher-only values to a student runtime input. A manifest and the production NN interface must both be independently verified before wiring the gate to any actual consumer; this branch does not have the production A4 NN.

## Qualification plan
Preserve frozen baseline. Separately fit metals and Forex, per instrument and regime, using chronological 120-day walk-forward replay. Compare baseline; HAR only; GARCH only; combined; regime-selected teacher. Weights 0/10/20/35/50 percent selected on training/validation, never holdout. Use realized market outcomes as targets, equal calibration for all volatility baselines, QLIKE, pinball loss and quantile coverage, directional accuracy, proposal coverage, net P&L, maximum drawdown and profit factor. Evaluate spread/fees, slippage sensitivity and intraday closure. Keep 35% margin ceiling, Forex 1:100 and metals 1:20 in idealized replay only; stress lower leverage separately. Retain profitable conditions only in HF-X, maintain rejected outcomes in separate training audit records. No promotion on forecast loss alone. Additional VAR/PCA, GBDT, Hawkes, EGARCH/GJR and acceleration model deferred.

## Preliminary A4.13A.143 evidence
Independent public-data test (100,000 M1 bars, 634 holdout forecasts) showed HAR better than raw persistence on all four instruments. Uniform HAR/GARCH teacher worsened student aggregate QLIKE on all four. High-volatility improvements for gold, silver and EUR/USD were based on only 7/11/23 samples; GBP/USD worsened on 18. Do not infer profitability. Original production training artifacts and data not accessible; ProductOS execution credits exhausted. No retraining or live connection performed.
