# A4.13A.145 — offline coefficient fitting

## Local workflow
Run from a4_forecast:
    cc -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation fit_test.c -lm -o /tmp/a4_fit_test
    /tmp/a4_fit_test

The original smoke suite and the 16 pooled/regime x horizon fixture configurations passed in the local container. Synthetic fixture results are not market profitability evidence.

## Offline fit API
- Input per instrument: completed M1 log returns in a consistent unit, chronological, explicit NAN at every gap/reset. The caller must enforce timestamps, completed bars, units, dataset hashes, bounds and non-null buffers. No dataset reader yet.
- Fit 60-minute realized variance tertiles on the training prefix only. Freeze thresholds for validation and holdout. Reject collapsed cutoffs; fit requires 30 nonoverlapping outcomes minimum, a numerical sufficiency guard only.
- Fit ridge log-HAR with trailing 5/15/30/60-minute mean-square returns; horizon-specific 5/15/30/60-minute mean realized variance target.
- Fit GARCH(1,1) with deterministic stationary alpha/beta grid, variance targeting and horizon QLIKE; not full MLE. Every candidate updates through past returns; score only selected regime origins. Reset on gaps.
- Compare raw persistence, HAR, GARCH, geometric blend on exactly matched origins. Estimate multiplicative QLIKE calibration on validation ONLY for all four; freeze it on holdout. Select model and teacher weight on validation, not holdout. No NN weights are fitted here.
- Test fixture modifies entire post-training suffix and verifies exact unchanged coefficients and thresholds. Rejects missing observations in both past and target windows.
- Offline fitter uses scalar C11 and allocation for training-only percentile sorting; no runtime allocations added.

## Local NN campaign after development
Keep ARIMA + 3D + Argmax strictly in offline NN training. The user plans to run the production training on their local machine using Luna; the model is a training/development assistant, not a mandatory live dependency. Fit four instrument streams separately, record per-instrument/regime/horizon artifacts with dataset and source commit hashes; derive teacher evidence from causal or out-of-fold fits, never an in-sample fitted teacher for student labels. Preserve realized targets and independent holdout. Direction-specific profitability belongs to NN qualification; volatility fitting itself is direction-neutral. Python is reserved for offline NN training; live runtime C/Rust.

No production NN, data archives, or broker connection available. All activation remains HOLD. No GitHub Actions. Next: asymmetric volatility models, HMM emissions/transition fitting, acceleration Kalman, quantile fitting, training dataset export, production interface and local-machine handoff.
