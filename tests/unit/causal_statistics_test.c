#include "trading_bot/causal_statistics.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static double next_uniform(uint64_t *state) {
  *state = *state * UINT64_C(6364136223846793005) +
           UINT64_C(1442695040888963407);
  return (double)(*state >> 11) / 9007199254740992.0 - 0.5;
}

static void make_correlated(uint64_t at[60], double x[60], double y[60],
                            double negative[60]) {
  double returns_x[59], returns_y[59], returns_negative[59];
  for (unsigned i = 0; i < 59; i++) {
    double common = .004 * sin((double)i * .73) + .002 * cos((double)i * .19);
    double noise = .001 * sin((double)i * 1.17);
    returns_x[i] = common;
    returns_y[i] = .8 * common + noise;
    returns_negative[i] = -.7 * common + noise;
  }
  x[0] = y[0] = negative[0] = 100.0;
  at[0] = 5;
  for (unsigned i = 0; i < 59; i++) {
    x[i + 1] = x[i] * exp(returns_x[i]);
    y[i + 1] = y[i] * exp(returns_y[i]);
    negative[i + 1] = negative[i] * exp(returns_negative[i]);
    at[i + 1] = at[i] + 5;
  }
}

static void correlation_contracts(void) {
  uint64_t at[60];
  double x[60], y[60], negative[60];
  make_correlated(at, x, y, negative);
  tb_correlation_result result = {.correlation = 99}, cleared = {0};
  assert(!tb_correlation_evaluate(at, x, y, 60, at[59], 5, 0, &result));
  assert(!memcmp(&result, &cleared, sizeof result));
  assert(tb_correlation_evaluate(at, x, y, 60, at[59], 5, 1.959963984540054, &result));
  assert(result.available == 1 && result.samples == 59 && result.reason == 0);
  assert(result.correlation > .9 && result.correlation < 1.0);
  assert(result.interval_low < result.correlation &&
         result.correlation < result.interval_high && result.interval_low > 0);
  assert(isfinite(result.mean_x_return) && isfinite(result.mean_y_return));

  tb_correlation_result down;
  assert(tb_correlation_evaluate(at, x, negative, 60, at[59], 5,
                                 1.959963984540054, &down));
  assert(down.available == 1 && down.correlation < -.9);
  assert(down.interval_low < down.correlation &&
         down.correlation < down.interval_high && down.interval_high < 0);

  double constant[60];
  for (unsigned i = 0; i < 60; i++) constant[i] = 100.0;
  tb_correlation_result degenerate;
  assert(tb_correlation_evaluate(at, constant, y, 60, at[59], 5,
                                 1.959963984540054, &degenerate));
  assert(degenerate.available == 0 && degenerate.samples == 59);
  assert(degenerate.reason == TB_STATS_REASON_LOW_VARIANCE);
  assert(degenerate.correlation == 0 && degenerate.interval_low == 0);

  uint64_t gap[60];
  memcpy(gap, at, sizeof gap);
  gap[20] += 5;
  assert(!tb_correlation_evaluate(gap, x, y, 60, gap[59], 5, 1.96, &result));
  assert(!tb_correlation_evaluate(at, x, y, 60, at[59] - 1, 5, 1.96, &result));
  assert(!tb_correlation_evaluate(at, x, y, 60, at[59], 15, 1.96, &result));
  double zero[60];
  memcpy(zero, x, sizeof zero);
  zero[10] = 0;
  assert(!tb_correlation_evaluate(at, zero, y, 60, at[59], 5, 1.96, &result));
  assert(!tb_correlation_evaluate(at, x, y, 60, at[59], 5, 11, &result));
  assert(!tb_correlation_evaluate(at, x, y, 19, at[18], 5, 1.96, &result));
  assert(!tb_correlation_evaluate(NULL, x, y, 60, at[59], 5, 1.96, &result));
  assert(!tb_correlation_evaluate(at, x, y, 60, at[59], 5, 1.96, NULL));
}

enum series_mode { COINTEGRATED, NONCOINTEGRATED, STATIONARY };

static void make_pair(unsigned n, enum series_mode mode, uint64_t step,
                      uint64_t at[120], double x[120], double y[120]) {
  uint64_t state = UINT64_C(123456789);
  double walk_x = 0.0, walk_y = 0.0, residual = 0.0;
  for (unsigned i = 0; i < n; i++) {
    double u = next_uniform(&state);
    double v = next_uniform(&state);
    double w = next_uniform(&state);
    walk_x += .004 * u;
    walk_y += .004 * v;
    residual = .55 * residual + .0015 * w;
    double log_x, log_y;
    if (mode == STATIONARY) {
      double t = (double)i;
      log_x = 4.6 + .03 * sin(t * .6) + .01 * cos(t * .17);
      log_y = 4.4 + .02 * sin(t * .8) + .015 * cos(t * .23);
    } else {
      log_x = 4.6 + walk_x;
      log_y = mode == COINTEGRATED ? .3 + .8 * walk_x + residual
                                  : .3 + .8 * walk_x + walk_y;
    }
    at[i] = (uint64_t)(i + 1u) * step;
    x[i] = exp(log_x);
    y[i] = exp(log_y);
  }
}

static void cointegration_contracts(void) {
  uint64_t at[120];
  double x[120], y[120];
  make_pair(120, COINTEGRATED, 15, at, x, y);
  for (unsigned lags = 0; lags <= TB_STATS_MAX_ADF_LAGS; lags++) {
    tb_cointegration_result result;
    assert(tb_cointegration_evaluate(at, x, y, 120, at[119], 15, lags, -3.0, &result));
    assert(result.available == 1 && result.cointegrated == 1 &&
           result.reason == TB_STATS_REASON_NONE);
    assert(result.samples == 120 && result.lags == lags);
    assert(fabs(result.beta - .8) < .05 && fabs(result.alpha + 3.37) < .1);
    assert(result.r2 > .95 && result.residual_sd > 0 && result.residual_sd < .002);
    assert(isfinite(result.spread_last) && isfinite(result.spread_z));
    assert(result.adf_x >= -3.0 && result.adf_y >= -3.0);
    assert(result.adf_residual < -3.0);
  }

  tb_cointegration_result strict;
  assert(tb_cointegration_evaluate(at, x, y, 120, at[119], 15, 0, -7.0, &strict));
  assert(strict.available == 1 && strict.cointegrated == 0);
  assert(strict.reason == TB_STATS_REASON_RESIDUAL_UNIT_ROOT);

  make_pair(120, NONCOINTEGRATED, 15, at, x, y);
  tb_cointegration_result non;
  assert(tb_cointegration_evaluate(at, x, y, 120, at[119], 15, 1, -3.0, &non));
  assert(non.available == 1 && non.cointegrated == 0);
  assert(non.reason == TB_STATS_REASON_RESIDUAL_UNIT_ROOT);
  assert(non.adf_residual >= -3.0);

  make_pair(120, STATIONARY, 60, at, x, y);
  tb_cointegration_result stationary;
  assert(tb_cointegration_evaluate(at, x, y, 120, at[119], 60, 0, -3.0, &stationary));
  assert(stationary.available == 1 && stationary.cointegrated == 0);
  assert(stationary.reason & TB_STATS_REASON_INPUT_STATIONARY);
  assert(stationary.adf_x < -3.0 && stationary.adf_y < -3.0);

  double constant[120];
  for (unsigned i = 0; i < 120; i++) constant[i] = 100.0;
  tb_cointegration_result degenerate = {.available = 99};
  assert(tb_cointegration_evaluate(at, constant, y, 120, at[119], 60, 0, -3.0,
                                   &degenerate));
  assert(degenerate.available == 0);
  assert(degenerate.reason & TB_STATS_REASON_SINGULAR);

  tb_cointegration_result preserved = {.available = 99}, cleared = {0};
  assert(!tb_cointegration_evaluate(at, x, y, 120, at[119], 60, 3, -3.0, &preserved));
  assert(!memcmp(&preserved, &cleared, sizeof preserved));
  assert(!tb_cointegration_evaluate(at, x, y, 120, at[119], 60, 0, 0.0, &preserved));
  assert(!tb_cointegration_evaluate(at, x, y, 120, at[119], 60, 0, NAN, &preserved));
  assert(!tb_cointegration_evaluate(at, x, y, 120, at[119] - 1, 60, 0, -3.0, &preserved));
  assert(!tb_cointegration_evaluate(at, x, y, 39, at[38], 60, 0, -3.0, &preserved));
  uint64_t gap[120];
  memcpy(gap, at, sizeof gap);
  gap[70] += 60;
  assert(!tb_cointegration_evaluate(gap, x, y, 120, gap[119], 60, 0, -3.0, &preserved));
  double zero[120];
  memcpy(zero, x, sizeof zero);
  zero[5] = 0;
  assert(!tb_cointegration_evaluate(at, zero, y, 120, at[119], 60, 0, -3.0, &preserved));
  assert(!tb_cointegration_evaluate(at, x, y, 120, at[119], 60, 0, -3.0, NULL));
}

int main(void) {
  correlation_contracts();
  cointegration_contracts();
  puts("M02.8 causal statistics PASS: consecutive returns, Fisher uncertainty, log-price OLS spread, ADF and policy-gated cointegration");
  return 0;
}
