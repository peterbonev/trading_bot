#include "trading_bot/volatility_normalization.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static tb_vol_norm_policy default_policy(void) {
  return (tb_vol_norm_policy){
    .atr_period = 3u,
    .min_ewma_returns = 4u,
    .ewma_decay = 0.5,
    .critical_z = 1.0,
    .regime_cut_low = 0.01,
    .regime_cut_high = 0.05
  };
}

static void fixture_bars(tb_bar bars[5]) {
  bars[0] = (tb_bar){5, 100, 101, 99, 100};
  bars[1] = (tb_bar){10, 100, 103, 99, 102};
  bars[2] = (tb_bar){15, 102, 104, 100, 103};
  bars[3] = (tb_bar){20, 103, 105, 102, 104};
  bars[4] = (tb_bar){25, 104, 106, 103, 105};
}

static tb_vol_norm_request default_request(const tb_bar *bars) {
  return (tb_vol_norm_request){
    .bars = bars,
    .n = 5,
    .asof = 30,
    .step = 5,
    .max_staleness = 5,
    .valid_until = 100,
    .policy = default_policy()
  };
}

static void policy_contracts(void) {
  tb_vol_norm_policy policy = default_policy();
  assert(tb_vol_norm_policy_valid(&policy));
  assert(!tb_vol_norm_policy_valid(NULL));
  policy = default_policy(); policy.atr_period = 1u;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.atr_period = 201u;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.min_ewma_returns = 1u;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.min_ewma_returns = TB_VOL_NORM_MAX_OBS;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.ewma_decay = 0.499;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.ewma_decay = 1.0;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.critical_z = 0.0;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.critical_z = 3.01;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.regime_cut_low = 0.0;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.regime_cut_low = policy.regime_cut_high;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.regime_cut_high = 10.01;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.critical_z = NAN;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.atr_period = 2u; policy.critical_z = 1.5;
  assert(!tb_vol_norm_policy_valid(&policy));
  policy = default_policy(); policy.ewma_decay = 0.5; policy.critical_z = 2.5;
  assert(!tb_vol_norm_policy_valid(&policy));
}

static void context_contracts(void) {
  tb_bar bars[5];
  fixture_bars(bars);
  tb_vol_norm_request request = default_request(bars);
  tb_volatility_context context;
  assert(tb_volatility_context_evaluate(&request, &context));
  assert(context.available == 1u && context.reason == TB_VOL_NORM_REASON_NONE);
  assert(context.regime == TB_VOL_REGIME_NORMAL);
  assert(context.valid_from == 25 && context.valid_until == 100);
  assert(context.at == 25 && context.step == 5 && context.max_staleness == 5);
  assert(context.critical_z == 1.0);
  assert(fabs(context.atr - 31.0 / 9.0) < 1e-12);
  assert(fabs(context.atr_relative - (31.0 / 9.0) / 105.0) < 1e-12);
  assert(fabs(context.atr_relative_se - 0.5) < 1e-12);
  assert(fabs(context.ewma_effective_returns - 3.0) < 1e-12);
  assert(fabs(context.ewma_relative_se - 1.0 / sqrt(6.0)) < 1e-12);
  double r1 = log(102.0 / 100.0), r2 = log(103.0 / 102.0);
  double r3 = log(104.0 / 103.0), r4 = log(105.0 / 104.0);
  double v = r1 * r1;
  v = 0.5 * v + 0.5 * r2 * r2;
  v = 0.5 * v + 0.5 * r3 * r3;
  v = 0.5 * v + 0.5 * r4 * r4;
  assert(fabs(context.ewma_variance - v) < 1e-15);
  assert(fabs(context.ewma_volatility - sqrt(v)) < 1e-15);

  assert(tb_volatility_context_active(&context, 25));
  assert(tb_volatility_context_active(&context, 30));
  assert(!tb_volatility_context_active(&context, 24));
  assert(!tb_volatility_context_active(&context, 31));
  assert(!tb_volatility_context_active(&context, 100));
  assert(!tb_volatility_context_active(NULL, 25));

  tb_vol_norm_request low = request;
  low.policy.regime_cut_low = 0.1;
  low.policy.regime_cut_high = 0.2;
  tb_volatility_context low_context;
  assert(tb_volatility_context_evaluate(&low, &low_context));
  assert(low_context.regime == TB_VOL_REGIME_LOW);
  low.policy.regime_cut_low = 0.001;
  low.policy.regime_cut_high = 0.002;
  tb_volatility_context high_context;
  assert(tb_volatility_context_evaluate(&low, &high_context));
  assert(high_context.regime == TB_VOL_REGIME_HIGH);

  tb_bar scaled_bars[5];
  for (unsigned i = 0; i < 5; i++) {
    scaled_bars[i] = bars[i];
    scaled_bars[i].o *= 1000.0;
    scaled_bars[i].h *= 1000.0;
    scaled_bars[i].l *= 1000.0;
    scaled_bars[i].c *= 1000.0;
  }
  tb_vol_norm_request scaled_request = default_request(scaled_bars);
  tb_volatility_context scaled;
  assert(tb_volatility_context_evaluate(&scaled_request, &scaled));
  assert(scaled.available == 1u && scaled.regime == context.regime);
  assert(fabs(scaled.atr / context.atr - 1000.0) < 1e-12);
  assert(fabs(scaled.atr_relative - context.atr_relative) < 1e-15);
  assert(fabs(scaled.ewma_variance - context.ewma_variance) < 1e-15);
  assert(fabs(scaled.ewma_volatility - context.ewma_volatility) < 1e-15);
}

static void warmup_and_degeneracy_contracts(void) {
  tb_bar bars[5];
  fixture_bars(bars);
  tb_vol_norm_request request = default_request(bars);
  request.n = 4;
  request.asof = 25;
  tb_volatility_context context;
  assert(tb_volatility_context_evaluate(&request, &context));
  assert(context.available == 0u);
  assert(context.reason & TB_VOL_NORM_REASON_INSUFFICIENT_WARMUP);
  assert(context.regime == TB_VOL_REGIME_UNAVAILABLE);
  assert(context.valid_from == 20 && context.valid_until == 100);
  assert(!tb_volatility_context_active(&context, 20));

  request = default_request(bars);
  request.policy.atr_period = 5u;
  request.policy.critical_z = 1.0;
  assert(tb_volatility_context_evaluate(&request, &context));
  assert(context.available == 0u);
  assert(context.reason & TB_VOL_NORM_REASON_INSUFFICIENT_WARMUP);

  tb_bar flat[5];
  for (unsigned i = 0; i < 5; i++) flat[i] = (tb_bar){(i + 1u) * 5u, 100, 100, 100, 100};
  request = default_request(flat);
  assert(tb_volatility_context_evaluate(&request, &context));
  assert(context.available == 0u);
  assert(context.reason == TB_VOL_NORM_REASON_LOW_VOLATILITY);
  assert(context.atr == 0.0 && context.ewma_variance == 0.0);

  tb_bar zero_returns[5];
  for (unsigned i = 0; i < 5; i++) {
    zero_returns[i] = (tb_bar){(i + 1u) * 5u, 100, 102, 98, 100};
  }
  request = default_request(zero_returns);
  assert(tb_volatility_context_evaluate(&request, &context));
  assert(context.available == 0u);
  assert(context.reason == TB_VOL_NORM_REASON_LOW_VOLATILITY);
}

static void normalization_contracts(void) {
  tb_bar bars[5];
  fixture_bars(bars);
  tb_vol_norm_request request = default_request(bars);
  tb_volatility_context context;
  assert(tb_volatility_context_evaluate(&request, &context));
  tb_normalized_value value;
  double atr = 31.0 / 9.0;

  assert(tb_vol_normalize_atr_distance(&context, 105.0, 100.0, &value));
  assert(fabs(value.value - 5.0 / atr) < 1e-12);
  assert(fabs(value.relative_half_width - 0.5) < 1e-12);
  assert(value.interval_low < value.value && value.value < value.interval_high);
  assert(fabs(value.interval_low - 5.0 / (atr * 1.5)) < 1e-12);
  assert(fabs(value.interval_high - 5.0 / (atr * 0.5)) < 1e-12);

  assert(tb_vol_normalize_atr_distance(&context, 100.0, 105.0, &value));
  assert(value.value < 0.0 && value.interval_low < value.value && value.value < value.interval_high);
  assert(fabs(value.interval_low - -5.0 / (atr * 0.5)) < 1e-12);
  assert(fabs(value.interval_high - -5.0 / (atr * 1.5)) < 1e-12);

  assert(tb_vol_normalize_atr_distance(&context, 105.0, 105.0, &value));
  assert(value.value == 0.0 && value.interval_low == 0.0 && value.interval_high == 0.0);

  assert(tb_vol_normalize_trend(&context, 105.0, 100.0, &value));
  double trend_value = value.value;
  assert(fabs(trend_value - 5.0 / atr) < 1e-12);
  assert(tb_vol_normalize_trend(&context, 100.0, 105.0, &value));
  assert(fabs(value.value + trend_value) < 1e-12);

  assert(tb_vol_normalize_ewma_momentum(&context, 100.0, 5, 105.0, 4, &value));
  double expected = log(1.05) / (context.ewma_volatility * 2.0);
  double hw = context.critical_z * context.ewma_relative_se;
  assert(fabs(value.value - expected) < 1e-12);
  assert(fabs(value.relative_half_width - hw) < 1e-12);
  assert(fabs(value.interval_low - expected / (1.0 + hw)) < 1e-12);
  assert(fabs(value.interval_high - expected / (1.0 - hw)) < 1e-12);

  assert(tb_vol_normalize_ewma_momentum(&context, 105.0, 5, 100.0, 4, &value));
  assert(value.value < 0.0 && value.interval_low < value.value && value.value < value.interval_high);

  tb_bar scaled_bars[5];
  for (unsigned i = 0; i < 5; i++) {
    scaled_bars[i] = bars[i];
    scaled_bars[i].o *= 1000.0;
    scaled_bars[i].h *= 1000.0;
    scaled_bars[i].l *= 1000.0;
    scaled_bars[i].c *= 1000.0;
  }
  tb_vol_norm_request scaled_request = default_request(scaled_bars);
  tb_volatility_context scaled;
  assert(tb_volatility_context_evaluate(&scaled_request, &scaled));
  tb_normalized_value scaled_value;
  assert(tb_vol_normalize_atr_distance(&scaled, 105000.0, 100000.0, &scaled_value));
  assert(fabs(scaled_value.value - 5.0 / atr) < 1e-12);
  assert(tb_vol_normalize_trend(&scaled, 105000.0, 100000.0, &scaled_value));
  assert(fabs(scaled_value.value - 5.0 / atr) < 1e-12);
  assert(tb_vol_normalize_ewma_momentum(&scaled, 100000.0, 5, 105000.0, 4, &scaled_value));
  assert(fabs(scaled_value.value - expected) < 1e-12);
}

static void structural_proximity_contracts(void) {
  const double a[3] = {1.0, -0.5, 2.0};
  const double b[3] = {1.2, -0.25, 1.0};
  const double weights[3] = {1.0, 2.0, 4.0};
  tb_structural_proximity result;
  assert(tb_structural_proximity_evaluate(a, b, weights, 3, 0.8, 1.0, &result));
  double expected_rms = sqrt(4.165 / 7.0);
  assert(fabs(result.rms - expected_rms) < 1e-12);
  assert(result.axis_max == 1.0 && result.within == 1u);
  tb_structural_proximity reverse;
  assert(tb_structural_proximity_evaluate(b, a, weights, 3, 0.8, 1.0, &reverse));
  assert(reverse.rms == result.rms && reverse.axis_max == result.axis_max && reverse.within == 1u);
  assert(tb_structural_proximity_evaluate(a, b, weights, 3, 0.8, 0.99, &result));
  assert(result.within == 0u);
  assert(tb_structural_proximity_evaluate(a, b, weights, 3, 0.7, 2.0, &result));
  assert(result.within == 0u);
  assert(tb_structural_proximity_evaluate(a, a, weights, 3, 0.0, 0.0, &result));
  assert(result.rms == 0.0 && result.axis_max == 0.0 && result.within == 1u);

  double bad[3] = {1.0, NAN, 2.0};
  assert(!tb_structural_proximity_evaluate(a, bad, weights, 3, 1.0, 1.0, &result));
  assert(result.rms == 0.0 && result.within == 0u);
  const double zero_weight[3] = {1.0, 0.0, 1.0};
  assert(!tb_structural_proximity_evaluate(a, b, zero_weight, 3, 1.0, 1.0, &result));
  const double negative_weight[3] = {1.0, -1.0, 1.0};
  assert(!tb_structural_proximity_evaluate(a, b, negative_weight, 3, 1.0, 1.0, &result));
  const double huge_weight[3] = {1.0, 1e101, 1.0};
  assert(!tb_structural_proximity_evaluate(a, b, huge_weight, 3, 1.0, 1.0, &result));
  const double extreme_a[1] = {1e308};
  const double extreme_b[1] = {-1e308};
  const double one[1] = {1.0};
  assert(!tb_structural_proximity_evaluate(extreme_a, extreme_b, one, 1, 1.0, 1.0, &result));
  assert(!tb_structural_proximity_evaluate(a, b, weights, 0, 1.0, 1.0, &result));
  assert(!tb_structural_proximity_evaluate(a, b, weights, 17, 1.0, 1.0, &result));
  assert(!tb_structural_proximity_evaluate(a, b, weights, 3, -0.1, 1.0, &result));
  assert(!tb_structural_proximity_evaluate(a, b, weights, 3, 1.0, NAN, &result));
  assert(!tb_structural_proximity_evaluate(NULL, b, weights, 3, 1.0, 1.0, &result));
  assert(!tb_structural_proximity_evaluate(a, b, weights, 3, 1.0, 1.0, NULL));
}

static tb_vol_normalized_pattern pattern(unsigned regime, double value) {
  return (tb_vol_normalized_pattern){
    .regime = regime,
    .feature_count = 3u,
    .feature = {value, -0.25, 1.25},
    .valid_from = 25,
    .valid_until = 100
  };
}

static void pattern_equivalence_contracts(void) {
  tb_vol_normalized_pattern a = pattern(TB_VOL_REGIME_NORMAL, 0.5);
  tb_vol_normalized_pattern b = pattern(TB_VOL_REGIME_NORMAL, 0.5);
  b.valid_from = 30;
  b.valid_until = 200;
  assert(tb_vol_normalized_pattern_validate(&a));
  assert(tb_vol_normalized_pattern_validate(&b));
  assert(tb_vol_normalized_pattern_equivalent(&a, &b, 0.0));
  b.feature[0] = 0.51;
  assert(!tb_vol_normalized_pattern_equivalent(&a, &b, 0.005));
  assert(tb_vol_normalized_pattern_equivalent(&a, &b, 0.011));
  b = pattern(TB_VOL_REGIME_HIGH, 0.5);
  assert(!tb_vol_normalized_pattern_equivalent(&a, &b, 1.0));
  assert(!tb_vol_normalized_pattern_equivalent(&a, &b, -0.1));
  assert(!tb_vol_normalized_pattern_equivalent(&a, &b, NAN));
  assert(!tb_vol_normalized_pattern_equivalent(&a, NULL, 0.1));

  tb_vol_normalized_pattern bad = a;
  bad.feature[3] = 0.001;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.feature[0] = NAN;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.feature[0] = INFINITY;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.regime = TB_VOL_REGIME_UNAVAILABLE;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.feature_count = 0u;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.feature_count = TB_VOL_NORM_MAX_FEATURES + 1u;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.valid_from = 0;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  bad = a; bad.valid_until = bad.valid_from;
  assert(!tb_vol_normalized_pattern_validate(&bad));
  assert(!tb_vol_normalized_pattern_validate(NULL));
}

static void structural_rejection_contracts(void) {
  tb_bar bars[5];
  fixture_bars(bars);
  tb_vol_norm_request request = default_request(bars);
  tb_volatility_context context;
  memset(&context, 0x5a, sizeof context);

  assert(!tb_volatility_context_evaluate(NULL, &context));
  tb_volatility_context cleared = {0};
  assert(!memcmp(&context, &cleared, sizeof context));
  assert(!tb_volatility_context_evaluate(&request, NULL));

  request = default_request(bars); request.bars = NULL;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.n = 1u;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.n = TB_VOL_NORM_MAX_OBS + 1u;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.asof = 0;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.step = 0;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.valid_until = request.asof;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.asof = 31;
  assert(!tb_volatility_context_evaluate(&request, &context));
  request = default_request(bars); request.max_staleness = 0; request.asof = 25;
  assert(tb_volatility_context_evaluate(&request, &context));

  tb_bar malformed[5];
  fixture_bars(malformed); malformed[2].c = NAN;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].h = INFINITY;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].l = 103;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].h = 102.5;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].l = 0;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].t = 0;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].t = 30;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].t = 16;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[2].t = 10;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));
  fixture_bars(malformed); malformed[0].t = 31;
  request = default_request(malformed);
  assert(!tb_volatility_context_evaluate(&request, &context));

  fixture_bars(bars);
  request = default_request(bars);
  assert(tb_volatility_context_evaluate(&request, &context));
  tb_normalized_value value = {.value = 42.0};
  assert(!tb_vol_normalize_atr_distance(&context, NAN, 100.0, &value));
  assert(value.value == 0.0 && value.interval_low == 0.0 && value.interval_high == 0.0);
  assert(!tb_vol_normalize_atr_distance(NULL, 105.0, 100.0, &value));
  assert(!tb_vol_normalize_atr_distance(&context, 105.0, 100.0, NULL));
  assert(!tb_vol_normalize_trend(&context, 105.0, 0.0, &value));
  assert(!tb_vol_normalize_ewma_momentum(&context, 100.0, 5, 105.0, 0, &value));
  assert(!tb_vol_normalize_ewma_momentum(&context, 100.0, 5, 105.0, 3, &value));
  assert(!tb_vol_normalize_ewma_momentum(&context, 100.0, 10, 105.0, 4, &value));
  assert(!tb_vol_normalize_ewma_momentum(&context, 100.0, 25, 105.0, 1, &value));
  assert(!tb_vol_normalize_ewma_momentum(&context, 0.0, 5, 105.0, 4, &value));
  tb_volatility_context unavailable = context;
  unavailable.available = 0u;
  assert(!tb_vol_normalize_atr_distance(&unavailable, 105.0, 100.0, &value));
  assert(!tb_volatility_context_active(&unavailable, 25));
}

int main(void) {
  policy_contracts();
  context_contracts();
  warmup_and_degeneracy_contracts();
  normalization_contracts();
  structural_proximity_contracts();
  pattern_equivalence_contracts();
  structural_rejection_contracts();
  puts("M02.9 volatility normalization PASS: causal ATR/EWMA, relative uncertainty, proximity, regime equivalence and validity");
  return 0;
}
