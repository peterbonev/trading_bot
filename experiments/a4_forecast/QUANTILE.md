# A4.13A.149 — Quantile targets and fitting (HOLD)

Native C11 research module. Three conditional quantiles Q05/Q50/Q95. A deterministic coordinate-wise weighted median LAD shared-slope fit, training-only standardization and empirical residual quantile offsets. This restricted parallel-quantile model is noncrossing by construction, not a fully general heteroskedastic quantile regression or guaranteed globally converged solver. Up to 32 features, fixed sweep budget. Nonnegative excursions use log1p/expm1 with zero truncation. No runtime heap allocation. No independent calibration layer yet.

Targets: side-adjusted terminal log return, maximum favorable excursion (MFE) and maximum adverse excursion (MAE), all in log basis points, first future M1 open to horizon end. Positive MFE/MAE for both long and short. Generate targets independently for 5/15/30/60 minutes, reject gaps, bad OHLC and incomplete horizons. Caller aligns only causal features from completed preceding candles and purges targets spanning fold boundaries. No assumption of intrabar order, bid/ask fill, executable prices, fees or actual P&L. Separate marginal distributions do not determine joint barrier hitting or TP-before-SL probabilities. Use conservative tick/path replay with costs before TP/SL decisions. Keep joint TP/SL reset policy. No changes to order execution.

Local commands (actually executed):
    cc -std=c11 -O2 -Wall -Wextra -Werror quantile_test.c -lm -o /tmp/a4q && /tmp/a4q
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined quantile_test.c -lm -o /tmp/a4q_san && /tmp/a4q_san
Both PASS. Synthetic 6000 observations; 3600 fitting rows; 1200 untouched intermediate rows; 1200 holdout. Terminal 90% interval coverage .8950, pinball .04816/.25083/.04685. Excursion .8950, pinball .01316/.07020/.01344. Suffix mutation leaves trained coefficients unchanged, mirror long/short target check, gap/OHLC/short-horizon rejection, nonnegative excursion and invalid/crossing artifact rejection. These are engineering fixture checks, not market results. Fixture has one synthetic feature; multi-feature market qualification remains pending.
Local SHA256:
quantile.h 40a33d826324d5b5e459dae37d85f7d6875b91cbd8ab34fdc552484129b9d900
quantile_test.c 86a38a1daaba0d0dbf8da9e0fadb9dba7c82345fec1800babbf430b1c2144b78

Local campaign: independently fit each instrument/regime/direction/horizon and all three targets. Compare parallel quantiles against unconditional historical quantiles and volatility-conditioned alternatives; score pinball, interval and tie-aware marginal coverage (below <= tau <= at-or-below), sample count and realized profitability. Freeze validation-selected models before holdout. Causal out-of-fold evidence only. ARIMA + 3D + Argmax remain offline NN training. Production NN training with Luna deferred to user's local machine. Live activation HOLD. No GitHub Actions. Next A4.13A.150 VAR/PCA portfolio models.
