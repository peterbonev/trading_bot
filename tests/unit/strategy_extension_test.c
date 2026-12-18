#include "trading_bot/strategy_ontology.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static tb_vol_normalized_pattern volatility_pattern(unsigned regime) {
  return (tb_vol_normalized_pattern){
    .regime = regime,
    .feature_count = 3u,
    .feature = {0.5, -0.25, 1.25},
    .valid_from = 25,
    .valid_until = 100
  };
}

static void volatility_contracts(void) {
  const unsigned variants[3] = {TB_SO_VOL_LOW, TB_SO_VOL_NORMAL, TB_SO_VOL_HIGH};
  tb_strategy_id identities[3];
  for (unsigned regime = 0; regime < 3; regime++) {
    tb_vol_normalized_pattern pattern = volatility_pattern(regime);
    tb_strategy strategy;
    assert(tb_so_from_volatility(&pattern, 7, 101, 15, 1, 500, &strategy));
    assert(strategy.broker_id == 7 && strategy.instrument_id == 101);
    assert(strategy.family == TB_SF_ATR_EWMA);
    assert(strategy.variant_mask == variants[regime]);
    assert(strategy.timeframe_minutes == 15 && strategy.polarity == 1);
    assert(strategy.parameter_count == 3);
    assert(strategy.parameter[0] == 0.5 && strategy.parameter[1] == -0.25 &&
           strategy.parameter[2] == 1.25);
    for (unsigned i = 3; i < TB_SO_MAX_PARAMS; i++)
      assert(strategy.parameter[i] == 0.0);
    assert(strategy.valid_from == 25 && strategy.valid_until == 100 &&
           strategy.evidence_id == 500);
    assert(tb_so_validate(&strategy));
    assert(tb_so_active(&strategy, 25) && tb_so_active(&strategy, 99));
    assert(!tb_so_active(&strategy, 24) && !tb_so_active(&strategy, 100));
    assert(tb_so_identity(&strategy, &identities[regime]));
  }
  assert(identities[0].part0 != identities[1].part0 ||
         identities[0].part1 != identities[1].part1);
  assert(identities[1].part0 != identities[2].part0 ||
         identities[1].part1 != identities[2].part1);

  tb_vol_normalized_pattern eight = volatility_pattern(TB_VOL_REGIME_NORMAL);
  eight.feature_count = 8u;
  for (unsigned i = 0; i < 8; i++) eight.feature[i] = (double)i * 0.125;
  tb_strategy full;
  assert(tb_so_from_volatility(&eight, 7, 101, 60, -1, 501, &full));
  assert(full.parameter_count == 8 && full.polarity == -1);

  tb_strategy rejected = {.family = 99};
  tb_strategy cleared = {0};
  tb_vol_normalized_pattern too_many = eight;
  too_many.feature_count = 9u;
  assert(!tb_so_from_volatility(&too_many, 7, 101, 60, 1, 502, &rejected));
  assert(!memcmp(&rejected, &cleared, sizeof rejected));
  tb_vol_normalized_pattern bad = volatility_pattern(TB_VOL_REGIME_UNAVAILABLE);
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 1, 500, &rejected));
  bad = volatility_pattern(TB_VOL_REGIME_NORMAL); bad.valid_from = 0;
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 1, 500, &rejected));
  bad = volatility_pattern(TB_VOL_REGIME_NORMAL); bad.feature[4] = 0.1;
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 1, 500, &rejected));
  bad = volatility_pattern(TB_VOL_REGIME_NORMAL); bad.feature[0] = NAN;
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 1, 500, &rejected));
  bad = volatility_pattern(TB_VOL_REGIME_NORMAL);
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 2, 500, &rejected));
  assert(!tb_so_from_volatility(&bad, 0, 101, 15, 1, 500, &rejected));
  assert(!tb_so_from_volatility(&bad, 7, 0, 15, 1, 500, &rejected));
  assert(!tb_so_from_volatility(&bad, 7, 101, 7, 1, 500, &rejected));
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 1, 0, &rejected));
  assert(!tb_so_from_volatility(NULL, 7, 101, 15, 1, 500, &rejected));
  assert(!tb_so_from_volatility(&bad, 7, 101, 15, 1, 500, NULL));

  tb_strategy a, b;
  tb_vol_normalized_pattern normal = volatility_pattern(TB_VOL_REGIME_NORMAL);
  assert(tb_so_from_volatility(&normal, 7, 101, 15, 1, 600, &a));
  assert(tb_so_from_volatility(&normal, 7, 101, 15, 1, 601, &b));
  b.valid_from = 30; b.valid_until = 200;
  assert(tb_so_equivalent(&a, &b, 0.0));
  assert(tb_so_intersects(&a, &b));
  b.parameter[0] += 0.01;
  assert(!tb_so_equivalent(&a, &b, 0.005));
  assert(tb_so_equivalent(&a, &b, 0.02));
  b = a; b.variant_mask = TB_SO_VOL_HIGH;
  assert(tb_so_validate(&b) && !tb_so_equivalent(&a, &b, 0.25));
}

static tb_cross_result cross_fixture(void) {
  tb_cross_result result = {0};
  result.available = 1u;
  result.broker_id = 7;
  result.instrument_a = 101;
  result.instrument_b = 102;
  result.timeframe_minutes = 15u;
  result.origin = 1785;
  result.valid_from = 1785;
  result.valid_until = 4000;
  result.correlation.available = 1u;
  result.correlation.correlation = 0.82;
  result.correlation.interval_low = 0.71;
  result.correlation.interval_high = 0.89;
  result.correlation.samples = 119;
  result.cointegration.available = 1u;
  result.cointegration.cointegrated = 1u;
  result.cointegration.beta = 0.8;
  result.cointegration.spread_z = -1.25;
  result.cointegration.r2 = 0.96;
  result.cointegration.adf_residual = -4.2;
  result.cointegration.samples = 120;
  result.cointegration.lags = 1u;
  result.mean_reversion_available = 1u;
  result.mean_reversion_z = 1.25;
  result.divergence_available = 1u;
  result.momentum_available = 1u;
  result.log_normalized_price_ratio = 0.05;
  result.ratio_sd = 0.02;
  result.volatility_scaled_divergence = 1.5;
  result.relative_momentum = 0.42;
  return result;
}

static void cross_constructor_contracts(void) {
  tb_cross_result result = cross_fixture();
  tb_cross_strategy correlation, cointegration, ratio;
  tb_strategy_id id_corr, id_corr_dup, id_other;
  assert(tb_so_cross_from_correlation(&result, 900, &correlation));
  assert(correlation.broker_id == 7 && correlation.instrument_a == 101 &&
         correlation.instrument_b == 102 && correlation.timeframe_minutes == 15);
  assert(correlation.family == TB_SF_CORRELATION &&
         correlation.variant_mask == TB_SO_CORR_RELATION);
  assert(correlation.polarity == 1 && correlation.parameter_count == 3);
  assert(correlation.parameter[0] == 0.82 &&
         correlation.parameter[1] == 0.71 &&
         correlation.parameter[2] == 0.89);
  assert(correlation.valid_from == 1785 && correlation.valid_until == 4000 &&
         correlation.evidence_id == 900);
  assert(tb_so_cross_validate(&correlation));
  assert(tb_so_cross_active(&correlation, 1785) &&
         tb_so_cross_active(&correlation, 3999));
  assert(!tb_so_cross_active(&correlation, 4000));
  assert(tb_so_cross_identity(&correlation, &id_corr));

  tb_cross_strategy duplicate = correlation;
  duplicate.valid_from = 1900; duplicate.valid_until = 4500;
  duplicate.evidence_id = 901;
  assert(tb_so_cross_identity(&duplicate, &id_corr_dup));
  assert(id_corr.part0 == id_corr_dup.part0 && id_corr.part1 == id_corr_dup.part1);
  assert(tb_so_cross_equivalent(&correlation, &duplicate, 0.0));

  tb_cross_result negative = result;
  negative.correlation.correlation = -0.5;
  negative.correlation.interval_low = -0.7;
  negative.correlation.interval_high = -0.3;
  tb_cross_strategy neg_corr;
  assert(tb_so_cross_from_correlation(&negative, 902, &neg_corr));
  assert(neg_corr.polarity == -1);
  negative.correlation.correlation = 0.0;
  negative.correlation.interval_low = -0.2;
  negative.correlation.interval_high = 0.2;
  tb_cross_strategy zero_corr;
  assert(tb_so_cross_from_correlation(&negative, 903, &zero_corr));
  assert(zero_corr.polarity == 0);

  assert(tb_so_cross_from_cointegration(&result, 904, &cointegration));
  assert(cointegration.family == TB_SF_COINTEGRATION &&
         cointegration.variant_mask == TB_SO_COINT_MEAN_REVERSION);
  assert(cointegration.polarity == 1 && cointegration.parameter_count == 5);
  assert(cointegration.parameter[0] == 0.8 &&
         cointegration.parameter[1] == -1.25 &&
         cointegration.parameter[2] == 0.96 &&
         cointegration.parameter[3] == -4.2 &&
         cointegration.parameter[4] == 1.25);
  assert(tb_so_cross_validate(&cointegration));

  assert(tb_so_cross_from_ratio(&result, 905, &ratio));
  assert(ratio.family == TB_SF_ATR_EWMA &&
         ratio.variant_mask == TB_SO_CROSS_RATIO);
  assert(ratio.polarity == 1 && ratio.parameter_count == 4);
  assert(ratio.parameter[0] == 0.05 && ratio.parameter[1] == 0.02 &&
         ratio.parameter[2] == 1.5 && ratio.parameter[3] == 0.42);
  assert(tb_so_cross_validate(&ratio));

  tb_cross_strategy changed = correlation;
  changed.instrument_b = 103;
  assert(tb_so_cross_validate(&changed));
  assert(!tb_so_cross_equivalent(&correlation, &changed, 0.25));
  assert(tb_so_cross_identity(&changed, &id_other));
  assert(id_other.part0 != id_corr.part0 || id_other.part1 != id_corr.part1);
  changed = duplicate;
  changed.parameter[0] += 0.01;
  assert(!tb_so_cross_equivalent(&correlation, &changed, 0.005));
  assert(tb_so_cross_equivalent(&correlation, &changed, 0.02));
  changed = correlation; changed.broker_id = 8;
  assert(!tb_so_cross_equivalent(&correlation, &changed, 0.25));
  changed = correlation; changed.timeframe_minutes = 30;
  assert(!tb_so_cross_equivalent(&correlation, &changed, 0.25));
  changed = correlation; changed.polarity = -1;
  assert(!tb_so_cross_equivalent(&correlation, &changed, 0.25));
  changed = correlation; changed.family = TB_SF_COINTEGRATION;
  assert(!tb_so_cross_validate(&changed));
  assert(!tb_so_cross_equivalent(&correlation, &cointegration, 0.25));
  changed = correlation; changed.parameter_count = 2;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.parameter[0] = 1.1;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.parameter[1] = 0.9;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.parameter[3] = 1.0;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.parameter[2] = NAN;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.variant_mask = 2u;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.broker_id = 0;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.instrument_a = 0;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.instrument_b = changed.instrument_a;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.evidence_id = 0;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.timeframe_minutes = 7;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.polarity = 2;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.valid_from = 0;
  assert(!tb_so_cross_validate(&changed));
  changed = correlation; changed.valid_until = changed.valid_from;
  assert(!tb_so_cross_validate(&changed));
  changed = cointegration; changed.parameter[2] = 1.1;
  assert(!tb_so_cross_validate(&changed));
  changed = ratio; changed.parameter[1] = 0.0;
  assert(!tb_so_cross_validate(&changed));
  assert(!tb_so_cross_validate(NULL));

  tb_cross_strategy rejected = {.family = 99};
  tb_cross_strategy cleared = {0};
  tb_cross_result bad = result; bad.correlation.available = 0;
  assert(!tb_so_cross_from_correlation(&bad, 900, &rejected));
  assert(!memcmp(&rejected, &cleared, sizeof rejected));
  bad = result; bad.correlation.correlation = 1.2;
  assert(!tb_so_cross_from_correlation(&bad, 900, &rejected));
  bad = result; bad.cointegration.cointegrated = 0;
  assert(!tb_so_cross_from_cointegration(&bad, 904, &rejected));
  bad = result; bad.mean_reversion_available = 0;
  assert(!tb_so_cross_from_cointegration(&bad, 904, &rejected));
  bad = result; bad.divergence_available = 0;
  assert(!tb_so_cross_from_ratio(&bad, 905, &rejected));
  bad = result; bad.momentum_available = 0;
  assert(!tb_so_cross_from_ratio(&bad, 905, &rejected));
  bad = result; bad.ratio_sd = 0.0;
  assert(!tb_so_cross_from_ratio(&bad, 905, &rejected));
  bad = result; bad.instrument_b = bad.instrument_a;
  assert(!tb_so_cross_from_correlation(&bad, 900, &rejected));
  assert(!tb_so_cross_from_correlation(&result, 0, &rejected));
  assert(!tb_so_cross_from_correlation(NULL, 900, &rejected));
  assert(!tb_so_cross_from_correlation(&result, 900, NULL));
  assert(!tb_so_cross_identity(NULL, &id_other));
  assert(!tb_so_cross_identity(&correlation, NULL));
}

static void cross_deduplication_contracts(void) {
  tb_cross_result result = cross_fixture();
  tb_cross_strategy seed, duplicate, other_partner, other_broker;
  assert(tb_so_cross_from_correlation(&result, 900, &seed));
  duplicate = seed; duplicate.valid_from = 1900; duplicate.valid_until = 4500;
  duplicate.evidence_id = 901;
  result.instrument_b = 103;
  assert(tb_so_cross_from_correlation(&result, 902, &other_partner));
  result = cross_fixture();
  tb_cross_strategy cointegration, ratio;
  assert(tb_so_cross_from_cointegration(&result, 903, &cointegration));
  assert(tb_so_cross_from_ratio(&result, 904, &ratio));
  result.broker_id = 8;
  assert(tb_so_cross_from_correlation(&result, 905, &other_broker));

  tb_cross_strategy input[6] = {
    seed, duplicate, other_partner, cointegration, ratio, other_broker
  };
  tb_cross_strategy output[6], preserved[6];
  memset(output, 0x5a, sizeof output);
  memcpy(preserved, output, sizeof output);
  size_t required = 99;
  assert(!tb_so_cross_deduplicate(input, 6, 2000, 0.01, output, 4, &required));
  assert(required == 5 && !memcmp(output, preserved, sizeof output));
  assert(tb_so_cross_deduplicate(input, 6, 2000, 0.01, output, 6, &required));
  assert(required == 5);
  assert(output[0].evidence_id == 900 && output[1].evidence_id == 902);
  assert(output[2].evidence_id == 903 && output[3].evidence_id == 904);
  assert(output[4].evidence_id == 905);

  tb_cross_strategy chain[3] = {seed, seed, seed};
  chain[1].parameter[0] = 0.825; chain[1].evidence_id = 910;
  chain[2].parameter[0] = 0.831; chain[2].evidence_id = 911;
  tb_cross_strategy chain_out[3];
  assert(tb_so_cross_deduplicate(chain, 3, 2000, 0.01, chain_out, 3, &required));
  assert(required == 2);
  assert(chain_out[0].evidence_id == 900 && chain_out[1].evidence_id == 911);

  assert(!tb_so_cross_deduplicate(input, 6, 2000, .01, input, 6, &required));
  assert(!tb_so_cross_deduplicate(input, 6, 5000, .01, output, 6, &required));
  tb_cross_strategy invalid = input[0]; invalid.variant_mask = 2u;
  input[5] = invalid;
  assert(!tb_so_cross_deduplicate(input, 6, 2000, .01, output, 6, &required));
  assert(!tb_so_cross_deduplicate(input, 6, 2000, -.01, output, 6, &required));
  assert(!tb_so_cross_deduplicate(input, 6, 2000, .01, output, 6, NULL));
  assert(!tb_so_cross_deduplicate(input, TB_SO_DEDUP_MAX + 1, 2000, .01,
                                  output, 6, &required));
  required = 99;
  assert(tb_so_cross_deduplicate(NULL, 0, 2000, .01, NULL, 0, &required));
  assert(required == 0);
}

int main(void) {
  volatility_contracts();
  cross_constructor_contracts();
  cross_deduplication_contracts();
  puts("M02.11 strategy ontology extension PASS: volatility descriptors, paired cross identity, equivalence and dedup");
  return 0;
}
