# A4.13A.150 — VAR/PCA portfolio evidence (HOLD)

Native C11 ridge VAR(1) on standardized synchronized log returns, correlation PCA via Jacobi eigendecomposition, and signed-notional factor exposure/portfolio variance. Fixed instrument order XAUUSD, XAGUSD, EURUSD, GBPUSD. No heap allocation, no broker calls, no allocation or execution changes. Cumulative VAR forecast is in log bps; portfolio variance is a first-order log-return exposure approximation in bps squared for signed USD-equivalent notionals divided by equity. It is not margin or realized P&L.

Fit moments and coefficients on a frozen chronological prefix. Skip incomplete cross-instrument rows; lag pairs must be adjacent at the specified cadence. Caller must align completed UTC bars, ensure equal cadence and valid one-period returns (including across session gaps), normalize currency/contract notionals and handle freshness. VAR row-sum norm <1 is a conservative sufficient stability guard, not a necessary spectral-radius condition. PCA factors are sorted by eigenvalue with deterministic sign, but near-degenerate eigenvalues can rotate across refits; do not attach permanent economic labels without validation. Current model is VAR(1) and static covariance, not a qualified regime-specific allocation optimizer. No parameter artifacts supplied.

## Local engineering tests
    cc -std=c11 -O2 -Wall -Wextra -Werror portfolio_test.c -lm -o /tmp/a4portfolio && /tmp/a4portfolio
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined portfolio_test.c -lm -o /tmp/a4portfolio_san && /tmp/a4portfolio_san

Both commands exited zero. Synthetic 6000 rows, 3600 prefix, 1200 intermediate excluded, 1200 holdout slots. Output:
    VAR training pairs=3591 holdout=1196 mse=0.366142 baseline=0.400528
    PCA variance explained first two=0.953063 same-side variance=1.551011 offsetting variance=0.085680
    portfolio checks PASS

Tests cover chronological prefix invariance, eigenvalue equations, orthonormality, trace, direct covariance risk equivalence, signed exposure, unstable coefficient rejection, duplicate timestamps. Synthetic fixture explicitly contains two correlated factors and autoregression; results are engineering checks only, not market evidence.

Local tested source SHA256:
portfolio.h a1e5f1e9b92a273229f7e69bb8f43e079bbdedf78962ec18e439f8ba0f4f0cc7
portfolio_test.c c30ebe068bb4cb773bcd1b6daca70d5e4f9f7621bdf6d2bec9352d2c128c92af

## Integration and qualification
Keep continuous profitability-based capital allocation; use VAR as supplementary cross-instrument forecast and PCA to quantify concentration, not to maximize leverage. Compare persistence, historical mean, univariate and multivariate forecasts across synchronized market folds; report per-instrument net P&L, drawdown, tail risk, forecast error, coverage, factor stability and missing-data exclusions. Preserve total 35% margin utilization cap, leverage assumptions 100:1 Forex and 20:1 metals for idealized replay, intraday closure, joint TP/SL adjustment, and emergency stop. Evaluate realistic spread, fees and slippage separately. No production NN integration or market qualification. ARIMA + 3D + Argmax remain offline NN training only. Full training with Luna deferred to local machine. No GitHub Actions. Next A4.13A.151 GBDT challenger.
