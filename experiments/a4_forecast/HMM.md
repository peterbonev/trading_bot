# A4.13A.147 — HMM calibration and causal regime forecasting

Research-only, no execution integration. Native C11 three-state Gaussian HMM for regularly sampled log realized variance. Ordered means identify LOW/MID/HIGH, not direction. Offline scaled Baum-Welch fits initial probabilities, emission means/variances and transition probabilities from the supplied training prefix. Fixed iterations (1–200), small transition/start pseudocounts, variance floor and minimum effective occupancy. Deterministic initialization and relabeling. Runtime forward filter and forecasts allocate no memory. Backward smoothing is used only for offline parameter estimation.

Forecast outputs: current causal posterior, h-step regime occupancy, probability of any HIGH observation during steps 1..h (includes staying HIGH if already HIGH), expected remaining geometric sojourn length conditional on current regime (including the current step). The latter is 1/(1-T_ii), expressed in observation steps, not minutes. Multiply by cadence only with fixed regular sampling. To forecast entry from non-HIGH, condition the initial posterior on LOW/MID first. Caller supplies non-null buffers, fixed cadence, validated completed bars, gap markers and consistent units. NAN resets and splits training sequences; infinity invalid. No automatic timestamp validation or artifact authentication yet.

## Local engineering test
    cc -std=c11 -O2 -Wall -Wextra -Werror hmm_test.c -lm -o /tmp/a4_hmm_test
    /tmp/a4_hmm_test

Actual local container result:
    HMM holdout synthetic state recovery 1197/1197; causal filter, gap, suffix, forecast checks PASS
    state 0 mean -0.000699 stay 0.950664 duration 20.269 steps
    state 1 mean 3.004798 stay 0.957371 duration 23.458 steps
    state 2 mean 5.999859 stay 0.953365 duration 21.443 steps

3600 synthetic observations, 2400 training prefix, 1200 holdout slots, 3 missing holdout observations. Deliberately disjoint synthetic emissions; perfect contemporaneous classification does not establish predictive transition accuracy or profitability. No production market parameters. No EM convergence or global optimum guarantee; fit should be qualified with likelihood, occupancy, multiple starts, transition calibration and independent forecast scores on real data. HMM geometric duration assumption is a candidate; compare semi-Markov only if duration calibration warrants.

Local training campaign: calibrate independently for XAUUSD/XAGUSD/EURUSD/GBPUSD and candidate cadence. A 5-minute cadence maps 5/15/30/60-minute forecasts to 1/3/6/12 steps. Use causal log-RV feature windows ending at observation time, reset on missing/closed-market intervals; freeze fit on each training fold and generate out-of-fold teacher evidence by forward filtering only. Evaluate multiclass Brier/log loss, high-regime hit calibration, realized-volatility forecasting and incremental net profitability versus frozen baselines. Do not confuse present-state classification with future accuracy. ARIMA + 3D + Argmax remain offline NN training only. Full NN training with Luna deferred to local machine. ProductOS credit and production artifact blockers remain. No GitHub Actions. Next A4.13A.148 Kalman acceleration and wave genesis.
