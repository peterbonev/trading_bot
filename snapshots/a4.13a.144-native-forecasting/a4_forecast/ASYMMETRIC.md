# A4.13A.146 asymmetric volatility evidence — HOLD

Native C11 signed GJR-GARCH and EGARCH kernels, plus deterministic training-only QLIKE grid fitting for GARCH/GJR/EGARCH. Both signs of asymmetry are allowed: do not assume equity-style downside asymmetry for FX or metals. For GJR require nonnegative shock coefficients and alpha+beta+gamma/2 < 1. EGARCH uses centered Gaussian absolute innovations and computes multi-step expected variance using the Gaussian moment-generating function, not exp of expected log variance.

## Tests executed in local development container
From a4_forecast:
    cc -std=c11 -O2 -Wall -Wextra -Werror asymmetric_test.c -lm -o /tmp/a4_asym_test
    /tmp/a4_asym_test
    cc -std=c11 -O2 -Wall -Wextra -Werror asymmetric_fit_test.c -lm -o /tmp/a4_asym_fit_test
    /tmp/a4_asym_fit_test

Both PASS. Initial compiler warning in the test macro was corrected. Numerical MGF checked against Gaussian quadrature, zero-asymmetry GJR equivalence, signed responses, invalid inputs, output preservation, post-training suffix mutation, matched holdout origin counts. Synthetic fixture: 6000 returns, 3500 train, 1300 validation, 1200 holdout, 37 usable nonoverlapping 30-minute holdout origins per model. Calibrated QLIKE: GARCH .275979, GJR .204681, EGARCH .263021. Not market evidence. No model selection or promotion from this holdout.

## Boundaries
Training grid is restricted and variance-targeted, not full maximum likelihood. EGARCH log-variance anchor uses log of the sample mean-square return as a heuristic, not a fitted unconditional log-variance mean. Gaussian and zero-mean assumptions need market validation, especially heavy tails. The API supports pooled and frozen trailing-variance regime subsets, 1-60 minute fitting horizons; the current fit fixture tests pooled 30 minutes only. The caller must enforce correct timestamps and gaps, input units, buffers, and separate fold bounds. Use existing fit.h thresholds from training; validate counts and calibrate all arms identically. Model 0/1/2 share origins. No live evidence consumer or production NN connection.

Local campaign after development: separately test XAUUSD/XAGUSD/EURUSD/GBPUSD across 5/15/30/60-minute forecasts and low/mid/high regimes, with causal out-of-fold teacher generation. ARIMA + 3D + Argmax remain training only. Full NN training with Luna is deferred to user's local machine. No GitHub Actions, live orders, or qualified market weights. ProductOS credit and production artifact blockers remain. Next: A4.13A.147 HMM emissions and transition calibration.
