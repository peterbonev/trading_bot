# A4.13A.152 — offline unified training contract v1 (HOLD)

This is a native C11 reference for the local NN training pipeline, not the recovered original production trainer. No runtime use of ARIMA, 3D tensor generation or training Argmax. The offline tensor is [timeframe][chronological candle][feature], shape [5][60][6], with explicit valid mask and zero padding. 79 valid slots per UTC-aligned H1 window (M1 60, M5 12, M15 4, M30 2, H1 1). Six features: close-to-prior-close return, candle body, range, upper wick, lower wick (log bps), and mean squared constituent M1 returns (bps^2). Build from 61 contiguous completed M1 candles, including preceding close; reject gaps/invalid OHLC. H4 context, rolling M1 origins, all technical indicators and original NN feature schema are not yet integrated. Do not equate this reference tensor with the original 3D-Argmax architecture.

ARIMA reference: restricted ARIMA(1,1,0) with intercept, fitted by OLS on lagged log-bps returns; at least 60 adjacent pairs, stationary AR coefficient. Forecast cumulative expected return, 1..60 observation steps. Caller must ensure last observed return belongs to the origin and uses fitted cadence; no general ARIMA(p,d,q) selection or market qualification.

Teacher slots: ARIMA, HAR, GARCH, GJR, EGARCH, HMM, KALMAN, QUANTILE, VAR, PCA, GBDT, each at most 64 values with origin and fit cutoff. Attach verifies finite data, exact origin, strictly earlier fit cutoff and unique source. The timestamp is a caller-provided contract, not authenticated proof of causal generation. No model-specific adapters or feature order within source implemented yet. Teachers must be generated out-of-fold, using only observations available at origin; never put teacher targets into student inference inputs. Keep realized net outcome as source of truth. No new runtime requirement.

Training Argmax selects best positive realized net outcome among externally replayed eligible candidates, with abstain zero, positive ties resolved by lowest stable ID, and ID 0 reserved. Max 63 distinct non-abstain IDs. Validates origin, outcome end <= inclusive fold cutoff, finite net and total margin <= .35. Caller is responsible for equivalent equity-normalized net outcome units, replay costs, risk eligibility, leverage, no overnight positions, candidate completeness, execution order and existing open exposure. Ineligible proposals excluded from selection, but their audit records and all losses retained separately for offline training; HF-X remains profitable evidence only. Argmax labels are retrospective training labels, never live signals.

## Actual local engineering tests
    cc -std=c11 -O2 -Wall -Wextra -Werror training_test.c -lm -o /tmp/a4training && /tmp/a4training
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined training_test.c -lm -o /tmp/a4training_san && /tmp/a4training_san

Both exited 0:
    training contract PASS: 79 valid tensor slots, 297 ARIMA pairs, 11 teacher IDs, abstain/tie/fold checks

Tested Git blobs:
training.h 391bfc8f5fd1551f415e4e228bd271d2389cd180
training_test.c 9142459fcaa63fda6f447f14c5dbbac6619fec30

Synthetic tests validate construction, gap rejection, cutoff invariance, teacher admission and retrospective label selection. No market P&L or trained NN results. No portable binary or CSV export implemented yet; native structs must not be dumped as portable serialization. Next: A4.13A.153 SIMD kernels with scalar equivalence; A4.13A.154 corpus generator, stable serialization and real teacher adapters; then NN/router, HF-X, replay and local handoff. Preserve original production weights and compare schema once accessible. Full NN training with Luna deferred to user's local machine. Live activation HOLD. No GitHub Actions.
