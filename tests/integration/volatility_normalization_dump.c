#include "trading_bot/volatility_normalization.h"

#include <stdio.h>
#include <string.h>

static int read_bars(size_t n, tb_bar *bars) {
  if (n > TB_VOL_NORM_MAX_OBS) return 0;
  for (size_t i = 0; i < n; i++) {
    unsigned long long at = 0;
    double o = 0, h = 0, l = 0, c = 0;
    if (scanf("%llu %lf %lf %lf %lf", &at, &o, &h, &l, &c) != 5) return 0;
    bars[i] = (tb_bar){(uint64_t)at, o, h, l, c};
  }
  return 1;
}

static int read_request(tb_vol_norm_request *request, tb_bar *bars) {
  unsigned long long asof = 0, step = 0, max_staleness = 0, valid_until = 0;
  unsigned atr_period = 0, min_returns = 0, n = 0;
  double decay = 0, z = 0, cut_low = 0, cut_high = 0;
  if (scanf("%llu %llu %llu %llu %u %u %lf %lf %lf %lf %u",
            &asof, &step, &max_staleness, &valid_until,
            &atr_period, &min_returns, &decay, &z,
            &cut_low, &cut_high, &n) != 11) return 0;
  if (!read_bars(n, bars)) return 0;
  *request = (tb_vol_norm_request){
    .bars = bars,
    .n = n,
    .asof = (uint64_t)asof,
    .step = (uint64_t)step,
    .max_staleness = (uint64_t)max_staleness,
    .valid_until = (uint64_t)valid_until,
    .policy = {
      .atr_period = atr_period,
      .min_ewma_returns = min_returns,
      .ewma_decay = decay,
      .critical_z = z,
      .regime_cut_low = cut_low,
      .regime_cut_high = cut_high
    }
  };
  return 1;
}

static void print_value(const char *command, int ok, const tb_normalized_value *value) {
  if (!ok) {
    printf("%s 0 0 0 0 0\n", command);
    return;
  }
  printf("%s 1 %.17g %.17g %.17g %.17g\n", command,
         value->value, value->interval_low, value->interval_high,
         value->relative_half_width);
}

int main(void) {
  char command = 0;
  while (scanf(" %c", &command) == 1) {
    if (command == 'V') {
      tb_bar bars[TB_VOL_NORM_MAX_OBS];
      tb_vol_norm_request request;
      if (!read_request(&request, bars)) return 2;
      tb_volatility_context context;
      int ok = tb_volatility_context_evaluate(&request, &context);
      printf("V %d %u %u %u %llu %llu %llu %llu %llu %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
             ok, context.available, context.reason, context.regime,
             (unsigned long long)context.valid_from,
             (unsigned long long)context.valid_until,
             (unsigned long long)context.at,
             (unsigned long long)context.step,
             (unsigned long long)context.max_staleness,
             context.critical_z, context.atr, context.atr_relative,
             context.ewma_variance, context.ewma_volatility,
             context.atr_relative_se, context.ewma_relative_se,
             context.ewma_effective_returns);
    } else if (command == 'A' || command == 'M' || command == 'T') {
      tb_bar bars[TB_VOL_NORM_MAX_OBS];
      tb_vol_norm_request request;
      if (!read_request(&request, bars)) return 3;
      tb_volatility_context context;
      tb_normalized_value value;
      int ok = 0;
      if (tb_volatility_context_evaluate(&request, &context)) {
        if (command == 'A') {
          double close = 0, level = 0;
          if (scanf("%lf %lf", &close, &level) != 2) return 4;
          ok = tb_vol_normalize_atr_distance(&context, close, level, &value);
        } else if (command == 'M') {
          double past_close = 0, current_close = 0;
          unsigned long long past_at = 0;
          unsigned elapsed = 0;
          if (scanf("%lf %llu %lf %u", &past_close, &past_at,
                    &current_close, &elapsed) != 4) return 5;
          ok = tb_vol_normalize_ewma_momentum(&context, past_close,
                                              (uint64_t)past_at, current_close,
                                              elapsed, &value);
        } else {
          double current_ma = 0, prior_ma = 0;
          if (scanf("%lf %lf", &current_ma, &prior_ma) != 2) return 6;
          ok = tb_vol_normalize_trend(&context, current_ma, prior_ma, &value);
        }
      }
      print_value((char[]){command, 0}, ok, &value);
    } else if (command == 'P') {
      unsigned long long n = 0;
      double rms_radius = 0, axis_limit = 0;
      if (scanf("%llu %lf %lf", &n, &rms_radius, &axis_limit) != 3 ||
          n > 64u) return 7;
      double candidate[64] = {0}, reference[64] = {0}, weights[64] = {0};
      for (unsigned long long i = 0; i < n; i++) {
        if (scanf("%lf %lf %lf", &candidate[i], &reference[i], &weights[i]) != 3) return 8;
      }
      tb_structural_proximity result;
      int ok = tb_structural_proximity_evaluate(candidate, reference, weights,
                                                (size_t)n, rms_radius,
                                                axis_limit, &result);
      if (ok) {
        printf("P 1 %.17g %.17g %u\n", result.rms, result.axis_max,
               result.within);
      } else {
        printf("P 0 0 0 0\n");
      }
    } else if (command == 'E') {
      tb_vol_normalized_pattern a = {0}, b = {0};
      double tolerance = 0;
      unsigned long long from_a = 0, until_a = 0, from_b = 0, until_b = 0;
      if (scanf("%u %u %llu %llu %u %u %llu %llu %lf",
                &a.regime, &a.feature_count,
                &from_a, &until_a,
                &b.regime, &b.feature_count,
                &from_b, &until_b,
                &tolerance) != 9) return 9;
      a.valid_from = (uint64_t)from_a;
      a.valid_until = (uint64_t)until_a;
      b.valid_from = (uint64_t)from_b;
      b.valid_until = (uint64_t)until_b;
      for (unsigned i = 0; i < TB_VOL_NORM_MAX_FEATURES; i++) {
        if (scanf("%lf", &a.feature[i]) != 1) return 10;
      }
      for (unsigned i = 0; i < TB_VOL_NORM_MAX_FEATURES; i++) {
        if (scanf("%lf", &b.feature[i]) != 1) return 11;
      }
      int va = tb_vol_normalized_pattern_validate(&a);
      int vb = tb_vol_normalized_pattern_validate(&b);
      int eq = tb_vol_normalized_pattern_equivalent(&a, &b, tolerance);
      printf("E 1 %d %d %d\n", va, vb, eq);
    } else {
      return 12;
    }
  }
  return ferror(stdin) || fflush(stdout) ? 13 : 0;
}
