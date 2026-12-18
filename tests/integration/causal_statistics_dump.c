#include "trading_bot/causal_statistics.h"

#include <stdio.h>

static int read_series(unsigned n, uint64_t *at, double *x, double *y) {
  for (unsigned i = 0; i < n; i++) {
    unsigned long long timestamp;
    if (scanf("%llu %lf %lf", &timestamp, &x[i], &y[i]) != 3) return 0;
    at[i] = (uint64_t)timestamp;
  }
  return 1;
}

int main(void) {
  char command;
  while (scanf(" %c", &command) == 1) {
    if (command == 'C') {
      unsigned long long asof = 0, step = 0;
      double critical_z = 0;
      unsigned n = 0;
      if (scanf("%llu %llu %lf %u", &asof, &step, &critical_z, &n) != 4 ||
          n > TB_STATS_MAX_OBS) return 2;
      uint64_t at[TB_STATS_MAX_OBS];
      double x[TB_STATS_MAX_OBS], y[TB_STATS_MAX_OBS];
      if (!read_series(n, at, x, y)) return 3;
      tb_correlation_result result = {0};
      int ok = tb_correlation_evaluate(at, x, y, n, (uint64_t)asof,
                                       (uint64_t)step, critical_z, &result);
      printf("C %d %u %u %u %.17g %.17g %.17g %.17g %.17g\n",
             ok, result.available, result.samples, result.reason,
             result.correlation, result.interval_low, result.interval_high,
             result.mean_x_return, result.mean_y_return);
    } else if (command == 'G') {
      unsigned long long asof = 0, step = 0;
      unsigned lags = 0, n = 0;
      double critical_t = 0;
      if (scanf("%llu %llu %u %lf %u", &asof, &step, &lags, &critical_t, &n) != 5 ||
          n > TB_STATS_MAX_OBS) return 4;
      uint64_t at[TB_STATS_MAX_OBS];
      double x[TB_STATS_MAX_OBS], y[TB_STATS_MAX_OBS];
      if (!read_series(n, at, x, y)) return 5;
      tb_cointegration_result result = {0};
      int ok = tb_cointegration_evaluate(at, x, y, n, (uint64_t)asof,
                                         (uint64_t)step, lags, critical_t, &result);
      printf("G %d %u %u %u %u %u %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
             ok, result.available, result.cointegrated, result.samples,
             result.lags, result.reason, result.alpha, result.beta, result.r2,
             result.residual_sd, result.spread_last, result.spread_z,
             result.adf_x, result.adf_y, result.adf_residual);
    } else {
      return 6;
    }
  }
  return ferror(stdin) || fflush(stdout) ? 7 : 0;
}
