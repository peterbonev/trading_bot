#ifndef TB_CAUSAL_STATISTICS_H
#define TB_CAUSAL_STATISTICS_H

#include <stddef.h>
#include <stdint.h>

/* M02.8 causal pairwise correlation and Engle-Granger cointegration.
 * Research/evidence only; no order or execution authority. */
#define TB_CAUSAL_STATISTICS_ABI 1u
#define TB_STATS_MIN_CORRELATION_OBS 20u
#define TB_STATS_MIN_COINTEGRATION_OBS 40u
#define TB_STATS_MAX_ADF_LAGS 2u
#define TB_STATS_MAX_OBS 2048u

enum {
  TB_STATS_REASON_NONE = 0,
  TB_STATS_REASON_LOW_VARIANCE = 1u << 0,
  TB_STATS_REASON_SINGULAR = 1u << 1,
  TB_STATS_REASON_INPUT_STATIONARY = 1u << 2,
  TB_STATS_REASON_RESIDUAL_UNIT_ROOT = 1u << 3
};

typedef struct {
  unsigned available;       /* 1 only when correlation and Fisher interval exist */
  unsigned samples;         /* number of return pairs */
  unsigned reason;
  double correlation;
  double interval_low;
  double interval_high;
  double mean_x_return;
  double mean_y_return;
} tb_correlation_result;

typedef struct {
  unsigned available;       /* 1 when OLS spread and all three ADF tests exist */
  unsigned cointegrated;    /* 1 only with caller-locked critical_t policy */
  unsigned samples;
  unsigned lags;
  unsigned reason;
  double alpha;
  double beta;              /* y = alpha + beta * x in log-price space */
  double r2;
  double residual_sd;
  double spread_last;
  double spread_z;
  double adf_x;
  double adf_y;
  double adf_residual;
} tb_cointegration_result;

/* Evaluate Pearson correlation over consecutive log returns in the supplied
 * causal window. Timestamps must be strictly consecutive by step and the last
 * timestamp must be <= asof. At least 20 observations (19 returns) are needed.
 * critical_z is a caller-locked positive normal critical value (for example
 * 1.959963984540054 for a 95% Fisher interval) and is not fitted here.
 * Invalid structure returns 0 with cleared output. Degenerate zero-variance
 * returns return 1 with available=0 and LOW_VARIANCE. */
int tb_correlation_evaluate(const uint64_t *at, const double *x, const double *y,
                            size_t n, uint64_t asof, uint64_t step,
                            double critical_z, tb_correlation_result *out);

/* Two-step Engle-Granger research statistic over a consecutive causal window.
 * OLS estimates log(y) = alpha + beta*log(x) and the spread is its residual.
 * Augmented Dickey-Fuller regressions with constant and 0..2 lagged differences
 * produce t statistics for x, y and the residual. The caller supplies the
 * independently frozen critical_t; cointegrated requires both inputs not to
 * reject a unit root while the residual does reject one under that same value.
 * This kernel does not claim MacKinnon/Engle-Granger calibration by itself.
 * Invalid structure returns 0. Degenerate regression returns 1 with
 * available=0 and reason bits set. */
int tb_cointegration_evaluate(const uint64_t *at, const double *x, const double *y,
                              size_t n, uint64_t asof, uint64_t step,
                              unsigned lags, double critical_t,
                              tb_cointegration_result *out);

#endif
