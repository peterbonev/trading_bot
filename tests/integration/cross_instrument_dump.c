#include "trading_bot/cross_instrument.h"

#include <stdio.h>

typedef struct {
  uint64_t at[TB_CROSS_MAX_OBS];
  double price[TB_CROSS_MAX_OBS];
  tb_cross_series series;
} series_buffer;

static int read_series(series_buffer *buffer) {
  unsigned long long broker = 0, instrument = 0;
  unsigned timeframe = 0, kind = 0, n = 0;
  double reference = 0.0;
  if (scanf("%llu %llu %u %u %lf %u", &broker, &instrument,
            &timeframe, &kind, &reference, &n) != 6) return 0;
  if (n > TB_CROSS_MAX_OBS) return 0;
  for (unsigned i = 0; i < n; i++) {
    unsigned long long at = 0;
    double price = 0.0;
    if (scanf("%llu %lf", &at, &price) != 2) return 0;
    buffer->at[i] = (uint64_t)at;
    buffer->price[i] = price;
  }
  unsigned available = 0, reason = 0, regime = 0;
  unsigned long long valid_from = 0, valid_until = 0, context_at = 0;
  unsigned long long context_step = 0, max_staleness = 0;
  double critical_z = 0, atr = 0, atr_relative = 0, ewma_variance = 0;
  double ewma_volatility = 0, atr_relative_se = 0, ewma_relative_se = 0;
  double effective = 0;
  if (scanf("%u %u %u %llu %llu %llu %llu %llu %lf %lf %lf %lf %lf %lf %lf %lf",
            &available, &reason, &regime, &valid_from, &valid_until,
            &context_at, &context_step, &max_staleness, &critical_z,
            &atr, &atr_relative, &ewma_variance, &ewma_volatility,
            &atr_relative_se, &ewma_relative_se, &effective) != 16) return 0;
  buffer->series = (tb_cross_series){
    .broker_id = (uint64_t)broker,
    .instrument_id = (uint64_t)instrument,
    .timeframe_minutes = timeframe,
    .price_kind = kind,
    .reference_price = reference,
    .at = buffer->at,
    .price = buffer->price,
    .n = n,
    .volatility = {
      .available = available,
      .reason = reason,
      .regime = regime,
      .valid_from = (uint64_t)valid_from,
      .valid_until = (uint64_t)valid_until,
      .at = (uint64_t)context_at,
      .step = (uint64_t)context_step,
      .max_staleness = (uint64_t)max_staleness,
      .critical_z = critical_z,
      .atr = atr,
      .atr_relative = atr_relative,
      .ewma_variance = ewma_variance,
      .ewma_volatility = ewma_volatility,
      .atr_relative_se = atr_relative_se,
      .ewma_relative_se = ewma_relative_se,
      .ewma_effective_returns = effective
    }
  };
  return 1;
}

static void out_u(unsigned value) { printf(" %u", value); }
static void out_u64(uint64_t value) { printf(" %llu", (unsigned long long)value); }
static void out_d(double value) { printf(" %.17g", value); }

static void print_result(int ok, const tb_cross_result *result) {
  printf("X %d", ok);
  if (!ok) {
    for (unsigned i = 0; i < 62u; i++) printf(" 0");
    putchar('\n');
    return;
  }
  out_u(result->available);
  out_u(result->reason);
  out_u64(result->broker_id);
  out_u64(result->instrument_a);
  out_u64(result->instrument_b);
  out_u(result->timeframe_minutes);
  out_u(result->price_kind);
  out_u64(result->origin);
  out_u64(result->valid_from);
  out_u64(result->valid_until);
  out_u64(result->matched_observations);
  out_u64(result->unmatched_a);
  out_u64(result->unmatched_b);
  out_u(result->aligned_consecutive);
  out_u(result->synchronized_latest);
  out_u(result->volatility_regime_a);
  out_u(result->volatility_regime_b);
  out_u(result->returns_available);
  out_u(result->momentum_available);
  out_u(result->divergence_available);
  out_u(result->mean_reversion_available);
  out_u(result->contradiction_available);
  out_u(result->contradiction);
  out_d(result->normalized_price_a);
  out_d(result->normalized_price_b);
  out_d(result->normalized_price_ratio);
  out_d(result->log_normalized_price_ratio);
  out_d(result->raw_price_ratio);
  out_d(result->return_a);
  out_d(result->return_b);
  out_d(result->normalized_return_a);
  out_d(result->normalized_return_b);
  out_d(result->momentum_a);
  out_d(result->momentum_b);
  out_d(result->relative_momentum);
  out_d(result->ratio_mean);
  out_d(result->ratio_sd);
  out_d(result->volatility_scaled_divergence);
  out_d(result->mean_reversion_z);
  out_d(result->contradiction_score);
  out_u(result->correlation.available);
  out_u(result->correlation.samples);
  out_u(result->correlation.reason);
  out_d(result->correlation.correlation);
  out_d(result->correlation.interval_low);
  out_d(result->correlation.interval_high);
  out_d(result->correlation.mean_x_return);
  out_d(result->correlation.mean_y_return);
  out_u(result->cointegration.available);
  out_u(result->cointegration.cointegrated);
  out_u(result->cointegration.samples);
  out_u(result->cointegration.lags);
  out_u(result->cointegration.reason);
  out_d(result->cointegration.alpha);
  out_d(result->cointegration.beta);
  out_d(result->cointegration.r2);
  out_d(result->cointegration.residual_sd);
  out_d(result->cointegration.spread_last);
  out_d(result->cointegration.spread_z);
  out_d(result->cointegration.adf_x);
  out_d(result->cointegration.adf_y);
  out_d(result->cointegration.adf_residual);
  putchar('\n');
}

int main(void) {
  char command = 0;
  while (scanf(" %c", &command) == 1) {
    if (command != 'X') return 2;
    unsigned long long asof = 0, max_staleness = 0, valid_until = 0, step = 0;
    unsigned lookback = 0, lags = 0;
    double critical_z = 0, critical_t = 0, limit = 0;
    if (scanf("%llu %llu %llu %llu %u %u %lf %lf %lf",
              &asof, &max_staleness, &valid_until, &step, &lookback, &lags,
              &critical_z, &critical_t, &limit) != 9) return 3;
    tb_cross_policy policy = {
      .asof = (uint64_t)asof,
      .max_staleness = (uint64_t)max_staleness,
      .valid_until = (uint64_t)valid_until,
      .step = (uint64_t)step,
      .lookback_bars = lookback,
      .cointegration_lags = lags,
      .critical_z = critical_z,
      .critical_t = critical_t,
      .contradiction_limit = limit
    };
    series_buffer left_buffer, right_buffer;
    if (!read_series(&left_buffer) || !read_series(&right_buffer)) return 4;
    tb_cross_result result;
    int ok = tb_cross_pair_evaluate(&left_buffer.series, &right_buffer.series,
                                    &policy, &result);
    print_result(ok, &result);
  }
  return ferror(stdin) || fflush(stdout) ? 5 : 0;
}
