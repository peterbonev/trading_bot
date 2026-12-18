#include "trading_bot/causal_statistics.h"

#include <float.h>
#include <math.h>
#include <string.h>

_Static_assert(TB_CAUSAL_STATISTICS_ABI == 1u && TB_STATS_MAX_ADF_LAGS == 2u,
               "causal statistics ABI");

static int positive(double value) {
  return isfinite(value) && value > 0.0 && value <= 1e100;
}

static int window_ok(const uint64_t *at, const double *x, const double *y,
                     size_t n, size_t minimum, uint64_t asof, uint64_t step) {
  if (!at || !x || !y || !step || n < minimum || n > TB_STATS_MAX_OBS) return 0;
  for (size_t i = 0; i < n; i++) {
    if (!at[i] || at[i] > asof || !positive(x[i]) || !positive(y[i])) return 0;
    if (i && (at[i] <= at[i - 1] || at[i] - at[i - 1] != step)) return 0;
  }
  return 1;
}

int tb_correlation_evaluate(const uint64_t *at, const double *x, const double *y,
                            size_t n, uint64_t asof, uint64_t step,
                            double critical_z, tb_correlation_result *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!isfinite(critical_z) || critical_z <= 0.0 || critical_z > 10.0 ||
      !window_ok(at, x, y, n, TB_STATS_MIN_CORRELATION_OBS, asof, step)) return 0;

  size_t m = n - 1;
  double ax = 0.0, ay = 0.0;
  for (size_t i = 1; i < n; i++) {
    double rx = log(x[i] / x[i - 1]);
    double ry = log(y[i] / y[i - 1]);
    if (!isfinite(rx) || !isfinite(ry)) { memset(out, 0, sizeof *out); return 0; }
    ax += rx;
    ay += ry;
  }
  ax /= (double)m;
  ay /= (double)m;
  double sxx = 0.0, syy = 0.0, sxy = 0.0;
  for (size_t i = 1; i < n; i++) {
    double rx = log(x[i] / x[i - 1]) - ax;
    double ry = log(y[i] / y[i - 1]) - ay;
    sxx += rx * rx;
    syy += ry * ry;
    sxy += rx * ry;
  }
  out->samples = (unsigned)m;
  out->mean_x_return = ax;
  out->mean_y_return = ay;
  if (!(sxx > 0.0) || !(syy > 0.0) || !isfinite(sxx) || !isfinite(syy)) {
    out->available = 0;
    out->reason = TB_STATS_REASON_LOW_VARIANCE;
    return 1;
  }
  double correlation = sxy / sqrt(sxx * syy);
  if (!isfinite(correlation)) {
    out->available = 0;
    out->reason = TB_STATS_REASON_LOW_VARIANCE;
    return 1;
  }
  if (correlation > 1.0) correlation = 1.0;
  if (correlation < -1.0) correlation = -1.0;
  const double bound = 1.0 - 1e-15;
  double bounded = fmax(-bound, fmin(bound, correlation));
  double z = atanh(bounded);
  double se = 1.0 / sqrt((double)m - 3.0);
  double low = tanh(z - critical_z * se);
  double high = tanh(z + critical_z * se);
  out->available = 1;
  out->correlation = correlation;
  out->interval_low = fmax(-1.0, fmin(correlation, low));
  out->interval_high = fmin(1.0, fmax(correlation, high));
  out->reason = TB_STATS_REASON_NONE;
  return 1;
}

static int invert(double a[4][4], unsigned k, double inverse[4][4]) {
  double work[4][8] = {{0}};
  for (unsigned r = 0; r < k; r++) {
    for (unsigned c = 0; c < k; c++) work[r][c] = a[r][c];
    work[r][k + r] = 1.0;
  }
  for (unsigned col = 0; col < k; col++) {
    unsigned pivot = col;
    double magnitude = fabs(work[col][col]);
    for (unsigned r = col + 1; r < k; r++) {
      if (fabs(work[r][col]) > magnitude) {
        magnitude = fabs(work[r][col]);
        pivot = r;
      }
    }
    if (!(magnitude > 1e-14) || !isfinite(magnitude)) return 0;
    if (pivot != col) {
      for (unsigned c = 0; c < 2 * k; c++) {
        double swap = work[col][c];
        work[col][c] = work[pivot][c];
        work[pivot][c] = swap;
      }
    }
    double divisor = work[col][col];
    for (unsigned c = 0; c < 2 * k; c++) work[col][c] /= divisor;
    for (unsigned r = 0; r < k; r++) {
      if (r == col) continue;
      double factor = work[r][col];
      for (unsigned c = 0; c < 2 * k; c++) work[r][c] -= factor * work[col][c];
    }
  }
  for (unsigned r = 0; r < k; r++) {
    for (unsigned c = 0; c < k; c++) inverse[r][c] = work[r][k + c];
  }
  return 1;
}

static int adf_t(const double *series, size_t n, unsigned lags, double *t_stat) {
  if (!series || !t_stat || !n || lags > TB_STATS_MAX_ADF_LAGS) return 0;
  unsigned k = 2u + lags;
  size_t first = (size_t)lags + 1u;
  if (n <= first + k) return 0;
  double xtx[4][4] = {{0}}, xty[4] = {0};
  for (size_t i = first; i < n; i++) {
    double row[4] = {1.0, series[i - 1]};
    for (unsigned j = 0; j < lags; j++) {
      row[2 + j] = series[i - 1 - j] - series[i - 2 - j];
    }
    double target = series[i] - series[i - 1];
    for (unsigned r = 0; r < k; r++) {
      xty[r] += row[r] * target;
      for (unsigned c = 0; c < k; c++) xtx[r][c] += row[r] * row[c];
    }
  }
  double inverse[4][4] = {{0}};
  if (!invert(xtx, k, inverse)) return 0;
  double coefficients[4] = {0};
  for (unsigned r = 0; r < k; r++) {
    for (unsigned c = 0; c < k; c++) coefficients[r] += inverse[r][c] * xty[c];
  }
  double sse = 0.0;
  for (size_t i = first; i < n; i++) {
    double row[4] = {1.0, series[i - 1]};
    for (unsigned j = 0; j < lags; j++) {
      row[2 + j] = series[i - 1 - j] - series[i - 2 - j];
    }
    double prediction = 0.0;
    for (unsigned r = 0; r < k; r++) prediction += row[r] * coefficients[r];
    double residual = (series[i] - series[i - 1]) - prediction;
    sse += residual * residual;
  }
  size_t rows = n - first;
  if (rows <= k || !(sse > 0.0) || !isfinite(sse)) return 0;
  double sigma2 = sse / (double)(rows - k);
  double variance_gamma = inverse[1][1] * sigma2;
  if (!(variance_gamma > 0.0) || !isfinite(variance_gamma)) return 0;
  double value = coefficients[1] / sqrt(variance_gamma);
  if (!isfinite(value)) return 0;
  *t_stat = value;
  return 1;
}

int tb_cointegration_evaluate(const uint64_t *at, const double *x, const double *y,
                              size_t n, uint64_t asof, uint64_t step,
                              unsigned lags, double critical_t,
                              tb_cointegration_result *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!isfinite(critical_t) || critical_t >= 0.0 ||
      lags > TB_STATS_MAX_ADF_LAGS ||
      !window_ok(at, x, y, n, TB_STATS_MIN_COINTEGRATION_OBS, asof, step)) return 0;
  double lx[TB_STATS_MAX_OBS], ly[TB_STATS_MAX_OBS], residuals[TB_STATS_MAX_OBS];
  double xbar = 0.0, ybar = 0.0;
  for (size_t i = 0; i < n; i++) {
    lx[i] = log(x[i]);
    ly[i] = log(y[i]);
    if (!isfinite(lx[i]) || !isfinite(ly[i])) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    xbar += lx[i];
    ybar += ly[i];
  }
  xbar /= (double)n;
  ybar /= (double)n;
  double sxx = 0.0, sxy = 0.0, sst = 0.0;
  for (size_t i = 0; i < n; i++) {
    double dx = lx[i] - xbar;
    double dy = ly[i] - ybar;
    sxx += dx * dx;
    sxy += dx * dy;
    sst += dy * dy;
  }
  out->samples = (unsigned)n;
  out->lags = lags;
  if (!(sxx > 0.0) || !(sst > 0.0) || !isfinite(sxx) || !isfinite(sst)) {
    out->reason = TB_STATS_REASON_LOW_VARIANCE | TB_STATS_REASON_SINGULAR;
    return 1;
  }
  double beta = sxy / sxx;
  double alpha = ybar - beta * xbar;
  if (!isfinite(alpha) || !isfinite(beta)) {
    out->reason = TB_STATS_REASON_SINGULAR;
    return 1;
  }
  double sse = 0.0, residual_mean = 0.0;
  for (size_t i = 0; i < n; i++) {
    residuals[i] = ly[i] - (alpha + beta * lx[i]);
    if (!isfinite(residuals[i])) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    residual_mean += residuals[i];
  }
  residual_mean /= (double)n;
  for (size_t i = 0; i < n; i++) {
    double centered = residuals[i] - residual_mean;
    sse += centered * centered;
  }
  if (!(sse > 0.0) || !isfinite(sse)) {
    out->reason = TB_STATS_REASON_LOW_VARIANCE | TB_STATS_REASON_SINGULAR;
    return 1;
  }
  double residual_sd = sqrt(sse / (double)(n - 2u));
  double adf_x = 0.0, adf_y = 0.0, adf_residual = 0.0;
  int ok_x = adf_t(lx, n, lags, &adf_x);
  int ok_y = adf_t(ly, n, lags, &adf_y);
  int ok_residual = adf_t(residuals, n, lags, &adf_residual);
  if (!ok_x || !ok_y || !ok_residual) {
    out->reason |= TB_STATS_REASON_LOW_VARIANCE | TB_STATS_REASON_SINGULAR;
    return 1;
  }
  out->available = 1;
  out->alpha = alpha;
  out->beta = beta;
  out->r2 = fmax(0.0, fmin(1.0, 1.0 - sse / sst));
  out->residual_sd = residual_sd;
  out->spread_last = residuals[n - 1];
  out->spread_z = residuals[n - 1] / residual_sd;
  out->adf_x = adf_x;
  out->adf_y = adf_y;
  out->adf_residual = adf_residual;
  unsigned reason = TB_STATS_REASON_NONE;
  if (adf_x < critical_t || adf_y < critical_t) reason |= TB_STATS_REASON_INPUT_STATIONARY;
  if (adf_residual >= critical_t) reason |= TB_STATS_REASON_RESIDUAL_UNIT_ROOT;
  out->reason = reason;
  out->cointegrated = reason == TB_STATS_REASON_NONE;
  return 1;
}
