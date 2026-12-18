#include "trading_bot/cross_instrument.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static double next_uniform(uint64_t *state) {
  *state = *state * UINT64_C(6364136223846793005) +
           UINT64_C(1442695040888963407);
  return (double)(*state >> 11) / 9007199254740992.0 - 0.5;
}

static int near(double a, double b, double rel, double abs_tol) {
  return fabs(a - b) <= fmax(abs_tol, rel * fmax(fabs(a), fabs(b)));
}

static tb_vol_norm_policy norm_policy(void) {
  return (tb_vol_norm_policy){
    .atr_period = 3u,
    .min_ewma_returns = 4u,
    .ewma_decay = 0.5,
    .critical_z = 1.0,
    .regime_cut_low = 0.01,
    .regime_cut_high = 0.05
  };
}

static tb_volatility_context context_for(const tb_bar *bars, size_t n,
                                         uint64_t asof, uint64_t step,
                                         uint64_t max_staleness,
                                         uint64_t valid_until,
                                         tb_vol_norm_policy policy) {
  tb_vol_norm_request request = {
    .bars = bars,
    .n = n,
    .asof = asof,
    .step = step,
    .max_staleness = max_staleness,
    .valid_until = valid_until,
    .policy = policy
  };
  tb_volatility_context context;
  assert(tb_volatility_context_evaluate(&request, &context));
  assert(context.available == 1u);
  return context;
}

static void closes_to_bars(const uint64_t *at, const double *close,
                           tb_bar *bars, size_t n, double band) {
  for (size_t i = 0; i < n; i++) {
    double open = i ? close[i - 1u] : close[i];
    double high = fmax(open, close[i]) * (1.0 + band);
    double low = fmin(open, close[i]) * (1.0 - band);
    bars[i] = (tb_bar){at[i], open, high, low, close[i]};
  }
}

static void extract(const tb_bar *bars, size_t n, uint64_t *at,
                    double *price) {
  for (size_t i = 0; i < n; i++) {
    at[i] = bars[i].t;
    price[i] = bars[i].c;
  }
}

static tb_cross_policy base_policy(uint64_t origin, uint64_t step) {
  return (tb_cross_policy){
    .asof = origin,
    .max_staleness = step,
    .valid_until = origin + 5000,
    .step = step,
    .lookback_bars = 4u,
    .cointegration_lags = 1u,
    .critical_z = 1.959963984540054,
    .critical_t = -3.0,
    .contradiction_limit = 0.5
  };
}

static void small_fixture(tb_bar a_bars[5], tb_bar b_bars[5],
                          tb_cross_series *a, tb_cross_series *b) {
  a_bars[0] = (tb_bar){5, 100, 101, 99, 100};
  a_bars[1] = (tb_bar){10, 100, 103, 99, 102};
  a_bars[2] = (tb_bar){15, 102, 104, 100, 103};
  a_bars[3] = (tb_bar){20, 103, 105, 102, 104};
  a_bars[4] = (tb_bar){25, 104, 106, 103, 105};
  b_bars[0] = (tb_bar){5, 50, 50.8, 49.5, 50};
  b_bars[1] = (tb_bar){10, 50, 51.2, 50, 51};
  b_bars[2] = (tb_bar){15, 51, 52.1, 50.8, 52};
  b_bars[3] = (tb_bar){20, 52, 53.1, 51.8, 53};
  b_bars[4] = (tb_bar){25, 53, 54.2, 52.9, 54};
  static uint64_t a_at[5], b_at[5];
  static double a_price[5], b_price[5];
  extract(a_bars, 5, a_at, a_price);
  extract(b_bars, 5, b_at, b_price);
  *a = (tb_cross_series){
    .broker_id = 7,
    .instrument_id = 101,
    .timeframe_minutes = 5,
    .price_kind = TB_CROSS_PRICE_MID,
    .reference_price = 100.0,
    .at = a_at,
    .price = a_price,
    .n = 5,
    .volatility = context_for(a_bars, 5, 25, 5, 5, 100, norm_policy())
  };
  *b = (tb_cross_series){
    .broker_id = 7,
    .instrument_id = 102,
    .timeframe_minutes = 5,
    .price_kind = TB_CROSS_PRICE_MID,
    .reference_price = 50.0,
    .at = b_at,
    .price = b_price,
    .n = 5,
    .volatility = context_for(b_bars, 5, 25, 5, 5, 100, norm_policy())
  };
}

static void small_snapshot_contracts(void) {
  tb_bar a_bars[5], b_bars[5];
  tb_cross_series a, b;
  small_fixture(a_bars, b_bars, &a, &b);
  tb_cross_policy policy = base_policy(25, 5);
  policy.lookback_bars = 4u;
  policy.valid_until = 100;
  tb_cross_result result;
  assert(tb_cross_pair_evaluate(&a, &b, &policy, &result));
  assert(result.available == 1u && result.broker_id == 7);
  assert(result.instrument_a == 101 && result.instrument_b == 102);
  assert(result.timeframe_minutes == 5 && result.price_kind == TB_CROSS_PRICE_MID);
  assert(result.origin == 25 && result.valid_from == 25 && result.valid_until == 100);
  assert(result.matched_observations == 5 && result.unmatched_a == 0 && result.unmatched_b == 0);
  assert(result.aligned_consecutive == 1u && result.synchronized_latest == 1u);
  assert(result.volatility_regime_a == a.volatility.regime);
  assert(result.volatility_regime_b == b.volatility.regime);
  assert(fabs(result.normalized_price_a - 1.05) < 1e-15);
  assert(fabs(result.normalized_price_b - 1.08) < 1e-15);
  assert(fabs(result.normalized_price_ratio - 1.05 / 1.08) < 1e-15);
  assert(fabs(result.log_normalized_price_ratio - log(1.05 / 1.08)) < 1e-15);
  assert(fabs(result.raw_price_ratio - 105.0 / 54.0) < 1e-15);

  double ra = log(105.0 / 104.0), rb = log(54.0 / 53.0);
  assert(result.returns_available == 1u);
  assert(fabs(result.return_a - ra) < 1e-15 && fabs(result.return_b - rb) < 1e-15);
  assert(fabs(result.normalized_return_a - ra / a.volatility.ewma_volatility) < 1e-14);
  assert(fabs(result.normalized_return_b - rb / b.volatility.ewma_volatility) < 1e-14);

  double ma = log(105.0 / 100.0) / (a.volatility.ewma_volatility * 2.0);
  double mb = log(54.0 / 50.0) / (b.volatility.ewma_volatility * 2.0);
  assert(result.momentum_available == 1u);
  assert(fabs(result.momentum_a - ma) < 1e-14);
  assert(fabs(result.momentum_b - mb) < 1e-14);
  assert(fabs(result.relative_momentum - (ma - mb)) < 1e-14);

  assert(result.divergence_available == 0u && result.ratio_mean == 0.0);
  assert(result.correlation.available == 0u && result.cointegration.available == 0u);
  assert(result.mean_reversion_available == 0u && result.contradiction_available == 0u);
  assert(result.reason & TB_CROSS_REASON_RATIO_INSUFFICIENT);
  assert(result.reason & TB_CROSS_REASON_CORRELATION_INSUFFICIENT);
  assert(result.reason & TB_CROSS_REASON_COINTEGRATION_INSUFFICIENT);
}

static void scale_and_reference_contracts(void) {
  tb_bar a_bars[5], b_bars[5];
  tb_cross_series a, b;
  small_fixture(a_bars, b_bars, &a, &b);
  tb_cross_policy policy = base_policy(25, 5);
  policy.lookback_bars = 4u;
  policy.valid_until = 100;
  tb_cross_result base, changed;
  assert(tb_cross_pair_evaluate(&a, &b, &policy, &base));

  tb_bar scaled_bars[5];
  for (unsigned i = 0; i < 5; i++) {
    scaled_bars[i] = a_bars[i];
    scaled_bars[i].o *= 1000.0;
    scaled_bars[i].h *= 1000.0;
    scaled_bars[i].l *= 1000.0;
    scaled_bars[i].c *= 1000.0;
  }
  static uint64_t scaled_at[5];
  static double scaled_price[5];
  extract(scaled_bars, 5, scaled_at, scaled_price);
  tb_cross_series scaled = a;
  scaled.at = scaled_at;
  scaled.price = scaled_price;
  scaled.reference_price = 100000.0;
  scaled.volatility = context_for(scaled_bars, 5, 25, 5, 5, 100, norm_policy());
  assert(tb_cross_pair_evaluate(&scaled, &b, &policy, &changed));
  assert(fabs(changed.normalized_price_a - base.normalized_price_a) < 1e-15);
  assert(fabs(changed.normalized_price_ratio - base.normalized_price_ratio) < 1e-15);
  assert(fabs(changed.log_normalized_price_ratio - base.log_normalized_price_ratio) < 1e-14);
  assert(fabs(changed.raw_price_ratio / base.raw_price_ratio - 1000.0) < 1e-12);
  assert(fabs(changed.return_a - base.return_a) < 1e-14);
  assert(fabs(changed.normalized_return_a - base.normalized_return_a) < 1e-13);
  assert(fabs(changed.momentum_a - base.momentum_a) < 1e-13);
  assert(fabs(changed.relative_momentum - base.relative_momentum) < 1e-13);

  tb_cross_series rebased = a;
  rebased.reference_price = 200.0;
  assert(tb_cross_pair_evaluate(&rebased, &b, &policy, &changed));
  assert(fabs(changed.normalized_price_a - base.normalized_price_a / 2.0) < 1e-15);
  assert(fabs(changed.normalized_price_ratio - base.normalized_price_ratio / 2.0) < 1e-15);
  assert(fabs(changed.return_a - base.return_a) < 1e-14);
  assert(fabs(changed.normalized_return_a - base.normalized_return_a) < 1e-14);
  assert(fabs(changed.momentum_a - base.momentum_a) < 1e-14);
}

enum pair_mode { PAIR_COINTEGRATED, PAIR_NONCOINTEGRATED };

static void make_statistical_pair(enum pair_mode mode, uint64_t at[120],
                                  double x[120], double y[120],
                                  tb_bar x_bars[120], tb_bar y_bars[120],
                                  tb_cross_series *a, tb_cross_series *b) {
  uint64_t state = UINT64_C(123456789);
  double walk_x = 0.0, walk_y = 0.0, residual = 0.0;
  for (unsigned i = 0; i < 120; i++) {
    double u = next_uniform(&state);
    double v = next_uniform(&state);
    double w = next_uniform(&state);
    walk_x += .004 * u;
    walk_y += .004 * v;
    residual = .55 * residual + .0015 * w;
    double log_x = 4.6 + walk_x;
    double log_y = mode == PAIR_COINTEGRATED ? .3 + .8 * walk_x + residual
                                             : .3 + .8 * walk_x + walk_y;
    at[i] = (uint64_t)(i + 1u) * 15u;
    x[i] = exp(log_x);
    y[i] = exp(log_y);
  }
  closes_to_bars(at, x, x_bars, 120, 0.001);
  closes_to_bars(at, y, y_bars, 120, 0.001);
  tb_vol_norm_policy np = {
    .atr_period = 14u,
    .min_ewma_returns = 20u,
    .ewma_decay = 0.94,
    .critical_z = 1.959963984540054,
    .regime_cut_low = 0.001,
    .regime_cut_high = 0.005
  };
  *a = (tb_cross_series){
    .broker_id = 7,
    .instrument_id = 101,
    .timeframe_minutes = 15,
    .price_kind = TB_CROSS_PRICE_MID,
    .reference_price = 100.0,
    .at = at,
    .price = x,
    .n = 120,
    .volatility = context_for(x_bars, 120, at[119], 15, 15, 4000, np)
  };
  *b = (tb_cross_series){
    .broker_id = 7,
    .instrument_id = 102,
    .timeframe_minutes = 15,
    .price_kind = TB_CROSS_PRICE_MID,
    .reference_price = 100.0,
    .at = at,
    .price = y,
    .n = 120,
    .volatility = context_for(y_bars, 120, at[119], 15, 15, 4000, np)
  };
}

static void statistical_contracts(void) {
  uint64_t at[120];
  double x[120], y[120];
  tb_bar x_bars[120], y_bars[120];
  tb_cross_series a, b;
  make_statistical_pair(PAIR_COINTEGRATED, at, x, y, x_bars, y_bars, &a, &b);
  tb_cross_policy policy = base_policy(at[119], 15);
  policy.lookback_bars = 10u;
  policy.cointegration_lags = 1u;
  policy.valid_until = 5000;
  tb_cross_result result;
  assert(tb_cross_pair_evaluate(&a, &b, &policy, &result));
  assert(result.available == 1u && result.origin == at[119]);
  assert(result.valid_until == 4000 && result.matched_observations == 120);
  assert(result.aligned_consecutive == 1u && result.synchronized_latest == 1u);
  assert(result.returns_available == 1u && result.momentum_available == 1u);
  assert(result.divergence_available == 1u && result.ratio_sd > 0.0);
  assert(isfinite(result.volatility_scaled_divergence));

  tb_correlation_result direct_correlation;
  assert(tb_correlation_evaluate(at, x, y, 120, at[119], 15,
                                 policy.critical_z, &direct_correlation));
  assert(result.correlation.available == 1u);
  assert(result.correlation.samples == direct_correlation.samples);
  assert(result.correlation.correlation == direct_correlation.correlation);
  assert(result.correlation.interval_low == direct_correlation.interval_low);
  assert(result.correlation.interval_high == direct_correlation.interval_high);

  tb_cointegration_result direct_cointegration;
  assert(tb_cointegration_evaluate(at, x, y, 120, at[119], 15, 1,
                                   policy.critical_t, &direct_cointegration));
  assert(result.cointegration.available == 1u);
  assert(result.cointegration.cointegrated == 1u);
  assert(fabs(result.cointegration.beta - .8) < .05);
  assert(result.cointegration.beta == direct_cointegration.beta);
  assert(result.cointegration.spread_z == direct_cointegration.spread_z);
  assert(result.mean_reversion_available == 1u);
  assert(result.mean_reversion_z == -result.cointegration.spread_z);
  assert(result.contradiction_available == 1u);
  assert(result.contradiction_score >= 0.0 && result.contradiction_score <= 1.0);
  assert(result.contradiction == (result.contradiction_score >= policy.contradiction_limit));

  tb_cross_series rebased = a;
  rebased.reference_price = 200.0;
  tb_cross_result rebased_result;
  assert(tb_cross_pair_evaluate(&rebased, &b, &policy, &rebased_result));
  assert(near(rebased_result.normalized_price_ratio,
              result.normalized_price_ratio / 2.0, 1e-12, 1e-15));
  assert(fabs(rebased_result.return_a - result.return_a) < 1e-14);
  assert(fabs(rebased_result.normalized_return_a - result.normalized_return_a) < 1e-14);
  assert(fabs(rebased_result.relative_momentum - result.relative_momentum) < 1e-13);
  assert(fabs(rebased_result.volatility_scaled_divergence - result.volatility_scaled_divergence) < 1e-14);
  assert(fabs(rebased_result.correlation.correlation - result.correlation.correlation) < 1e-15);
  assert(fabs(rebased_result.cointegration.beta - result.cointegration.beta) < 1e-15);
  assert(fabs(rebased_result.mean_reversion_z - result.mean_reversion_z) < 1e-15);

  static double scaled_x[120];
  static tb_bar scaled_x_bars[120];
  for (unsigned i = 0; i < 120; i++) scaled_x[i] = x[i] * 1000.0;
  closes_to_bars(at, scaled_x, scaled_x_bars, 120, 0.001);
  tb_vol_norm_policy scale_np = {
    .atr_period = 14u, .min_ewma_returns = 20u, .ewma_decay = 0.94,
    .critical_z = 1.959963984540054,
    .regime_cut_low = 0.001, .regime_cut_high = 0.005
  };
  tb_cross_series scaled_a = a;
  scaled_a.price = scaled_x;
  scaled_a.reference_price = 100000.0;
  scaled_a.volatility = context_for(scaled_x_bars, 120, at[119], 15, 15, 4000, scale_np);
  tb_cross_result scaled_result;
  assert(tb_cross_pair_evaluate(&scaled_a, &b, &policy, &scaled_result));
  assert(near(scaled_result.normalized_price_ratio, result.normalized_price_ratio, 1e-12, 1e-15));
  assert(near(scaled_result.raw_price_ratio, result.raw_price_ratio * 1000.0, 1e-12, 1e-12));
  assert(near(scaled_result.relative_momentum, result.relative_momentum, 1e-12, 1e-12));
  assert(near(scaled_result.volatility_scaled_divergence, result.volatility_scaled_divergence, 1e-12, 1e-12));
  assert(near(scaled_result.correlation.correlation, result.correlation.correlation, 1e-12, 1e-12));
  assert(near(scaled_result.cointegration.beta, result.cointegration.beta, 1e-12, 1e-12));
  assert(near(scaled_result.mean_reversion_z, result.mean_reversion_z, 1e-12, 1e-12));

  make_statistical_pair(PAIR_NONCOINTEGRATED, at, x, y, x_bars, y_bars, &a, &b);
  assert(tb_cross_pair_evaluate(&a, &b, &policy, &result));
  assert(result.cointegration.available == 1u && result.cointegration.cointegrated == 0u);
  assert(result.mean_reversion_available == 0u && result.mean_reversion_z == 0.0);
}

static void timestamp_alignment_contracts(void) {
  uint64_t at[120];
  double x[120], y[120];
  tb_bar x_bars[120], y_bars[120];
  tb_cross_series a, b;
  make_statistical_pair(PAIR_COINTEGRATED, at, x, y, x_bars, y_bars, &a, &b);
  tb_cross_policy policy = base_policy(at[119], 15);
  policy.lookback_bars = 10u;
  policy.valid_until = 5000;
  tb_cross_result result;

  static uint64_t gap_at[119];
  static double gap_price[119];
  for (unsigned i = 0, j = 0; i < 120; i++) {
    if (i == 58u) continue;
    gap_at[j] = b.at[i];
    gap_price[j] = b.price[i];
    j++;
  }
  tb_cross_series gapped = b;
  gapped.at = gap_at;
  gapped.price = gap_price;
  gapped.n = 119;
  assert(tb_cross_pair_evaluate(&a, &gapped, &policy, &result));
  assert(result.available == 1u && result.origin == at[119]);
  assert(result.matched_observations == 119 && result.unmatched_a == 1 && result.unmatched_b == 0);
  assert(result.aligned_consecutive == 0u && result.synchronized_latest == 1u);
  assert(result.returns_available == 1u && result.momentum_available == 1u);
  assert(result.divergence_available == 0u && result.correlation.available == 0u);
  assert(result.cointegration.available == 0u && result.mean_reversion_available == 0u);
  assert(result.contradiction_available == 0u);
  assert(result.reason & TB_CROSS_REASON_ALIGNED_GAP);

  /* B lacks the newest timestamp while A has it. The result must evaluate at
   * the latest exact common timestamp, not align A's newer price with B. */
  static uint64_t short_at[119];
  static double short_x[119], short_y[119];
  tb_bar short_x_bars[119], short_y_bars[119];
  for (unsigned i = 0; i < 119; i++) {
    short_at[i] = at[i];
    short_x[i] = x[i];
    short_y[i] = y[i];
  }
  closes_to_bars(short_at, short_x, short_x_bars, 119, 0.001);
  closes_to_bars(short_at, short_y, short_y_bars, 119, 0.001);
  tb_vol_norm_policy np = {
    .atr_period = 14u,
    .min_ewma_returns = 20u,
    .ewma_decay = 0.94,
    .critical_z = 1.959963984540054,
    .regime_cut_low = 0.001,
    .regime_cut_high = 0.005
  };
  tb_cross_series long_a = a;
  long_a.n = 120;
  long_a.at = at;
  long_a.price = x;
  long_a.volatility = context_for(short_x_bars, 119, short_at[118], 15, 15, 4000, np);
  tb_cross_series short_b = b;
  short_b.n = 119;
  short_b.at = short_at;
  short_b.price = short_y;
  short_b.volatility = context_for(short_y_bars, 119, short_at[118], 15, 15, 4000, np);
  policy.asof = at[119];
  policy.max_staleness = 15;
  assert(tb_cross_pair_evaluate(&long_a, &short_b, &policy, &result));
  assert(result.available == 1u && result.origin == short_at[118]);
  assert(result.matched_observations == 119);
  assert(result.unmatched_a == 1 && result.unmatched_b == 0);
  assert(result.aligned_consecutive == 1u && result.synchronized_latest == 0u);
  assert(result.correlation.available == 1u && result.cointegration.available == 1u);
  assert(result.divergence_available == 1u && result.contradiction_available == 1u);

  uint64_t offset_at[3] = {5, 10, 15};
  double offset_x[3] = {100, 101, 102}, offset_y[3] = {50, 51, 52};
  uint64_t other_at[3] = {6, 11, 16};
  tb_cross_series left = a, right = b;
  left.n = right.n = 3;
  left.at = offset_at; left.price = offset_x;
  right.at = other_at; right.price = offset_y;
  policy.asof = 25;
  policy.max_staleness = 20;
  assert(tb_cross_pair_evaluate(&left, &right, &policy, &result));
  assert(result.available == 0u && result.matched_observations == 0);
  assert(result.unmatched_a == 3 && result.unmatched_b == 3);
  assert(result.reason == TB_CROSS_REASON_NO_COMMON_TIMESTAMPS);
}

static void contradiction_contracts(void) {
  const size_t n = 30;
  uint64_t at[30];
  double ax[30], bx[30], cx[30];
  for (size_t i = 0; i < n; i++) {
    at[i] = (uint64_t)(i + 1u) * 15u;
    ax[i] = 100.0 + ((i & 1u) ? -0.2 : 0.2);
    bx[i] = 100.0;
    cx[i] = 100.0;
  }
  ax[n - 1u] = ax[n - 2u] * exp(0.05);
  bx[n - 1u] = bx[n - 2u] * exp(0.05);
  cx[n - 1u] = cx[n - 2u] * exp(-0.05);
  tb_bar ax_bars[30], bx_bars[30], cx_bars[30];
  closes_to_bars(at, ax, ax_bars, n, 0.001);
  closes_to_bars(at, bx, bx_bars, n, 0.001);
  closes_to_bars(at, cx, cx_bars, n, 0.001);
  tb_vol_norm_policy np = {
    .atr_period = 14u,
    .min_ewma_returns = 20u,
    .ewma_decay = 0.94,
    .critical_z = 1.959963984540054,
    .regime_cut_low = 0.001,
    .regime_cut_high = 0.005
  };
  tb_cross_series a = {
    .broker_id = 7, .instrument_id = 101, .timeframe_minutes = 15,
    .price_kind = TB_CROSS_PRICE_MID, .reference_price = 100.0,
    .at = at, .price = ax, .n = n,
    .volatility = context_for(ax_bars, n, at[n - 1u], 15, 15, 4000, np)
  };
  tb_cross_series b_same = {
    .broker_id = 7, .instrument_id = 102, .timeframe_minutes = 15,
    .price_kind = TB_CROSS_PRICE_MID, .reference_price = 100.0,
    .at = at, .price = bx, .n = n,
    .volatility = context_for(bx_bars, n, at[n - 1u], 15, 15, 4000, np)
  };
  tb_cross_series b_opposite = b_same;
  b_opposite.price = cx;
  b_opposite.volatility = context_for(cx_bars, n, at[n - 1u], 15, 15, 4000, np);
  tb_cross_policy policy = base_policy(at[n - 1u], 15);
  policy.lookback_bars = 5u;
  policy.contradiction_limit = 0.5;
  policy.valid_until = 5000;
  tb_cross_result calm, conflict;
  assert(tb_cross_pair_evaluate(&a, &b_same, &policy, &calm));
  assert(calm.contradiction_available == 1u && calm.contradiction == 0u);
  assert(calm.normalized_return_a > 0.0 && calm.normalized_return_b > 0.0);
  assert(calm.contradiction_score < policy.contradiction_limit);
  assert(tb_cross_pair_evaluate(&a, &b_opposite, &policy, &conflict));
  assert(conflict.contradiction_available == 1u && conflict.contradiction == 1u);
  assert(conflict.contradiction_score >= policy.contradiction_limit);
}

static void rejection_contracts(void) {
  tb_bar a_bars[5], b_bars[5];
  tb_cross_series a, b;
  small_fixture(a_bars, b_bars, &a, &b);
  tb_cross_policy policy = base_policy(25, 5);
  policy.lookback_bars = 4u;
  policy.valid_until = 100;
  tb_cross_result result = {.available = 99u};
  tb_cross_result cleared = {0};

  assert(!tb_cross_pair_evaluate(NULL, &b, &policy, &result));
  assert(!memcmp(&result, &cleared, sizeof result));
  assert(!tb_cross_pair_evaluate(&a, NULL, &policy, &result));
  assert(!memcmp(&result, &cleared, sizeof result));
  assert(!tb_cross_pair_evaluate(&a, &b, NULL, &result));
  assert(!memcmp(&result, &cleared, sizeof result));
  assert(!tb_cross_pair_evaluate(&a, &b, &policy, NULL));

  tb_cross_series bad = b; bad.broker_id = 8;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  assert(!memcmp(&result, &cleared, sizeof result));
  bad = b; bad.instrument_id = a.instrument_id;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.timeframe_minutes = 15u;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.price_kind = TB_CROSS_PRICE_BID;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.price_kind = 0u;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.timeframe_minutes = 7u;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.reference_price = 0.0;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.reference_price = NAN;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.n = 0;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));
  bad = b; bad.n = TB_CROSS_MAX_OBS + 1u;
  assert(!tb_cross_pair_evaluate(&a, &bad, &policy, &result));

  static uint64_t bad_at[5];
  static double bad_price[5];
  memcpy(bad_at, b.at, sizeof bad_at);
  memcpy(bad_price, b.price, sizeof bad_price);
  tb_cross_series mutated = b;
  mutated.at = bad_at;
  mutated.price = bad_price;
  bad_at[2] = bad_at[1];
  assert(!tb_cross_pair_evaluate(&a, &mutated, &policy, &result));
  memcpy(bad_at, b.at, sizeof bad_at);
  bad_at[2] = bad_at[3];
  assert(!tb_cross_pair_evaluate(&a, &mutated, &policy, &result));
  memcpy(bad_at, b.at, sizeof bad_at);
  bad_at[4] = 26;
  assert(!tb_cross_pair_evaluate(&a, &mutated, &policy, &result));
  memcpy(bad_at, b.at, sizeof bad_at);
  bad_price[2] = NAN;
  assert(!tb_cross_pair_evaluate(&a, &mutated, &policy, &result));
  memcpy(bad_price, b.price, sizeof bad_price);
  bad_price[2] = 0.0;
  assert(!tb_cross_pair_evaluate(&a, &mutated, &policy, &result));
  memcpy(bad_price, b.price, sizeof bad_price);
  bad_price[2] = 1e101;
  assert(!tb_cross_pair_evaluate(&a, &mutated, &policy, &result));

  tb_cross_policy p = policy;
  p.asof = 0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.valid_until = p.asof;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.step = 0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.lookback_bars = 0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.lookback_bars = TB_CROSS_MAX_OBS;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.cointegration_lags = TB_STATS_MAX_ADF_LAGS + 1u;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.critical_z = 0.0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.critical_z = 10.1;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.critical_t = 0.0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.contradiction_limit = 0.0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.contradiction_limit = 1.01;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.asof = 26; p.max_staleness = 0;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));
  p = policy; p.step = 10;
  assert(!tb_cross_pair_evaluate(&a, &b, &p, &result));

  tb_cross_series bad_vol = a;
  bad_vol.volatility.available = 0u;
  assert(!tb_cross_pair_evaluate(&bad_vol, &b, &policy, &result));
  bad_vol = a; bad_vol.volatility.at = 20;
  bad_vol.volatility.valid_from = 20;
  assert(!tb_cross_pair_evaluate(&bad_vol, &b, &policy, &result));
  bad_vol = a; bad_vol.volatility.valid_until = 25;
  assert(!tb_cross_pair_evaluate(&bad_vol, &b, &policy, &result));
}

int main(void) {
  small_snapshot_contracts();
  scale_and_reference_contracts();
  statistical_contracts();
  timestamp_alignment_contracts();
  contradiction_contracts();
  rejection_contracts();
  puts("M02.10 cross-instrument PASS: exact timestamp alignment, broker identity, normalized ratios, momentum, divergence, correlation, cointegration policy, mean reversion and contradiction");
  return 0;
}
