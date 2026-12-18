#include "trading_bot/strategy_proposal.h"

#include <assert.h>
#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static tb_strategy_policy default_policy(uint64_t asof) {
  return (tb_strategy_policy){
    .asof = asof,
    .anchor_timeframe_minutes = 60u,
    .parameter_tolerance = 0.01,
    .critical_z = 1.96,
    .min_confidence = 0.6,
    .min_expected_net_bps = 2.0,
    .max_uncertainty_bps = 5.0,
    .require_anchor_alignment = 1u
  };
}

static tb_strategy fib_strategy(uint64_t instrument, uint64_t until,
                                uint64_t evidence) {
  tb_swing_point origin = {100.0, 100.0}, terminus = {120.0, 200.0};
  tb_fib_level level;
  assert(tb_fib_retracement(&origin, &terminus, 0.618, until, &level));
  tb_strategy strategy;
  assert(tb_so_from_fib(&level, 7, instrument, 15, evidence, &strategy));
  return strategy;
}

static tb_strategy harmonic_strategy(uint64_t instrument, uint64_t until,
                                     uint64_t evidence) {
  const double prices[5] = {200.0, 300.0, 238.2, 287.64, 221.4};
  tb_swing_point points[5];
  for (unsigned i = 0; i < 5; i++)
    points[i] = (tb_swing_point){prices[i], 1000u + i * 10u};
  tb_harmonic_match match;
  assert(tb_harmonic_evaluate(points, 0.01, until, &match));
  tb_strategy strategy;
  assert(tb_so_from_harmonic(&match, 7, instrument, 240, evidence, &strategy));
  return strategy;
}

static tb_strategy elliott_strategy(uint64_t instrument, uint64_t until,
                                    uint64_t evidence) {
  const double prices[6] = {200.0, 210.0, 208.0, 224.0, 220.8, 232.8};
  tb_confirmed_pivot points[6];
  for (unsigned i = 0; i < 6; i++)
    points[i] = (tb_confirmed_pivot){prices[i], 1000u + i * 10u,
                                     1005u + i * 10u, i & 1u ? 1 : -1};
  tb_elliott_match match;
  assert(tb_elliott_evaluate(points, 1100, until, &match));
  tb_strategy strategy;
  assert(tb_so_from_elliott(&match, 7, instrument, 60, evidence, &strategy));
  return strategy;
}

static tb_vol_normalized_pattern vol_pattern(int polarity, uint64_t from,
                                             uint64_t until, double feature) {
  (void)polarity;
  tb_vol_normalized_pattern pattern = {
    .regime = TB_VOL_REGIME_NORMAL,
    .feature_count = 3u,
    .feature = {feature, -0.25, 1.25},
    .valid_from = from,
    .valid_until = until
  };
  return pattern;
}

static tb_strategy volatility_strategy(uint64_t instrument, unsigned timeframe,
                                       int polarity, uint64_t from, uint64_t until,
                                       uint64_t evidence, double feature) {
  tb_vol_normalized_pattern pattern = vol_pattern(polarity, from, until, feature);
  tb_strategy strategy;
  assert(tb_so_from_volatility(&pattern, 7, instrument, timeframe, polarity,
                               evidence, &strategy));
  return strategy;
}

static tb_cross_result cross_result_fixture(void) {
  tb_cross_result result = {0};
  result.available = 1u;
  result.broker_id = 7;
  result.instrument_a = 101;
  result.instrument_b = 102;
  result.timeframe_minutes = 15u;
  result.origin = 5000;
  result.valid_from = 5000;
  result.valid_until = 10000;
  result.correlation.available = 1u;
  result.correlation.correlation = 0.82;
  result.correlation.interval_low = 0.71;
  result.correlation.interval_high = 0.89;
  result.cointegration.available = 1u;
  result.cointegration.cointegrated = 1u;
  result.cointegration.beta = 0.8;
  result.cointegration.spread_z = -1.25;
  result.cointegration.r2 = 0.96;
  result.cointegration.adf_residual = -4.2;
  result.mean_reversion_available = 1u;
  result.mean_reversion_z = 1.25;
  result.divergence_available = 1u;
  result.momentum_available = 1u;
  result.log_normalized_price_ratio = 0.05;
  result.ratio_sd = 0.02;
  result.volatility_scaled_divergence = 1.5;
  result.relative_momentum = 0.42;
  result.contradiction_available = 1u;
  result.contradiction = 0u;
  return result;
}

static tb_strategy_candidate single_candidate(const tb_strategy *strategy,
                                              double expected, double uncertainty,
                                              double cost, double confidence,
                                              uint64_t observed_at) {
  tb_strategy_candidate candidate;
  assert(tb_sp_single_candidate(strategy, expected, uncertainty, cost,
                                confidence, observed_at, 0u, &candidate));
  return candidate;
}

static void policy_contracts(void) {
  tb_strategy_policy policy = default_policy(5000);
  assert(tb_sp_policy_valid(&policy));
  assert(!tb_sp_policy_valid(NULL));
  policy = default_policy(5000); policy.asof = 0;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.anchor_timeframe_minutes = 7;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.parameter_tolerance = -0.01;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.parameter_tolerance = 0.251;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.critical_z = 0.0;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.critical_z = 10.1;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.min_confidence = -0.1;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.min_confidence = 1.1;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.min_expected_net_bps = -1.0;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.max_uncertainty_bps = -1.0;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.require_anchor_alignment = 2u;
  assert(!tb_sp_policy_valid(&policy));
  policy = default_policy(5000); policy.critical_z = NAN;
  assert(!tb_sp_policy_valid(&policy));
}

static void candidate_contracts(void) {
  tb_strategy fib = fib_strategy(101, 4000, 100);
  tb_strategy_candidate candidate;
  assert(tb_sp_single_candidate(&fib, 12.0, 2.0, 1.5, 0.8,
                                fib.valid_from, 0u, &candidate));
  assert(candidate.scope == TB_SP_SCOPE_SINGLE);
  assert(candidate.single.family == TB_SF_FIBONACCI);
  assert(candidate.observed_at == fib.valid_from);
  assert(candidate.expected_net_bps == 12.0 &&
         candidate.uncertainty_bps == 2.0 && candidate.cost_bps == 1.5 &&
         candidate.confidence == 0.8);

  tb_strategy_candidate cleared = {0};
  tb_strategy_candidate rejected = {.scope = 99};
  assert(!tb_sp_single_candidate(&fib, 12.0, 2.0, 1.5, 0.8, 0,
                                 0u, &rejected));
  assert(!memcmp(&rejected, &cleared, sizeof rejected));
  assert(!tb_sp_single_candidate(&fib, 12.0, 2.0, 1.5, 0.8,
                                 fib.valid_from - 1u, 0u, &rejected));
  assert(!tb_sp_single_candidate(&fib, NAN, 2.0, 1.5, 0.8,
                                 fib.valid_from, 0u, &rejected));
  assert(!tb_sp_single_candidate(&fib, 12.0, -1.0, 1.5, 0.8,
                                 fib.valid_from, 0u, &rejected));
  assert(!tb_sp_single_candidate(&fib, 12.0, 2.0, -1.0, 0.8,
                                 fib.valid_from, 0u, &rejected));
  assert(!tb_sp_single_candidate(&fib, 12.0, 2.0, 1.5, 1.1,
                                 fib.valid_from, 0u, &rejected));
  assert(!tb_sp_single_candidate(&fib, 12.0, 2.0, 1.5, 0.8,
                                 fib.valid_from, 4u, &rejected));
  assert(!tb_sp_single_candidate(NULL, 12.0, 2.0, 1.5, 0.8,
                                 fib.valid_from, 0u, &rejected));
  assert(!tb_sp_single_candidate(&fib, 12.0, 2.0, 1.5, 0.8,
                                 fib.valid_from, 0u, NULL));

  tb_cross_result result = cross_result_fixture();
  assert(tb_sp_candidate_from_correlation(&result, 700, 15.0, 2.0, 1.0, 0.85,
                                          result.valid_from, &candidate));
  assert(candidate.scope == TB_SP_SCOPE_CROSS);
  assert(candidate.cross.family == TB_SF_CORRELATION);
  assert(candidate.evidence_flags == 0u);
  assert(tb_sp_candidate_from_cointegration(&result, 701, 20.0, 3.0, 1.0,
                                            0.9, result.valid_from, &candidate));
  assert(candidate.cross.family == TB_SF_COINTEGRATION);
  assert(tb_sp_candidate_from_ratio(&result, 702, 14.0, 2.0, 1.0, 0.8,
                                    result.valid_from, &candidate));
  assert(candidate.cross.family == TB_SF_ATR_EWMA &&
         candidate.cross.variant_mask == TB_SO_CROSS_RATIO);

  tb_cross_result contradiction = result;
  contradiction.contradiction = 1u;
  assert(tb_sp_candidate_from_correlation(&contradiction, 703, 15.0, 2.0,
                                          1.0, 0.85, result.valid_from,
                                          &candidate));
  assert(candidate.evidence_flags == TB_SP_EVIDENCE_CONTRADICTION);
  contradiction.contradiction_available = 0u;
  assert(tb_sp_candidate_from_correlation(&contradiction, 704, 15.0, 2.0,
                                          1.0, 0.85, result.valid_from,
                                          &candidate));
  assert(candidate.evidence_flags == TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN);

  tb_cross_result bad = result;
  bad.correlation.available = 0u;
  assert(!tb_sp_candidate_from_correlation(&bad, 705, 15.0, 2.0, 1.0, 0.85,
                                           result.valid_from, &rejected));
  bad = result; bad.cointegration.cointegrated = 0u;
  assert(!tb_sp_candidate_from_cointegration(&bad, 706, 15.0, 2.0, 1.0,
                                             0.85, result.valid_from, &rejected));
  bad = result; bad.divergence_available = 0u;
  assert(!tb_sp_candidate_from_ratio(&bad, 707, 15.0, 2.0, 1.0, 0.85,
                                     result.valid_from, &rejected));
  assert(!tb_sp_candidate_from_correlation(NULL, 708, 15.0, 2.0, 1.0, 0.85,
                                           result.valid_from, &rejected));

  tb_vol_normalized_pattern pattern = vol_pattern(1, 50, 4000, 0.5);
  assert(tb_sp_candidate_from_volatility(&pattern, 1, 7, 101, 5, 710,
                                         11.0, 2.0, 1.0, 0.75, 50,
                                         &candidate));
  assert(candidate.scope == TB_SP_SCOPE_SINGLE &&
         candidate.single.family == TB_SF_ATR_EWMA &&
         candidate.single.variant_mask == TB_SO_VOL_NORMAL);
  assert(!tb_sp_candidate_from_volatility(NULL, 1, 7, 101, 5, 711,
                                          11.0, 2.0, 1.0, 0.75, 50,
                                          &rejected));
}

static void economic_ranking_contracts(void) {
  tb_strategy fib = fib_strategy(101, 10000, 100);
  tb_strategy vol15 = volatility_strategy(101, 15, 1, 300, 10000, 101, 0.50);
  tb_strategy vol5 = volatility_strategy(101, 5, 1, 300, 10000, 102, 0.45);
  tb_strategy harmonic = harmonic_strategy(101, 10000, 103);
  tb_strategy elliott = elliott_strategy(101, 10000, 104);
  tb_strategy_candidate candidates[5] = {
    single_candidate(&fib, 10.0, 2.0, 1.0, 0.80, fib.valid_from),
    single_candidate(&vol15, 14.0, 2.0, 1.5, 0.85, vol15.valid_from),
    single_candidate(&vol5, 18.0, 2.0, 1.0, 0.90, vol5.valid_from),
    single_candidate(&harmonic, 11.0, 1.0, 1.0, 0.80, harmonic.valid_from),
    single_candidate(&elliott, 20.0, 3.0, 1.0, 0.90, elliott.valid_from)
  };
  tb_strategy_policy policy = default_policy(5000);
  policy.anchor_timeframe_minutes = 60u;
  tb_strategy_evaluation evaluation;
  assert(tb_sp_evaluate(candidates, 5, &policy, &evaluation));
  assert(evaluation.available == 1u && evaluation.candidate_count == 5);
  assert(evaluation.group_count == 1 && evaluation.ranked_count == 5);
  assert(evaluation.candidate[0].family == TB_SF_FIBONACCI);
  assert(evaluation.candidate[1].family == TB_SF_ATR_EWMA);
  assert(evaluation.candidate[2].family == TB_SF_ATR_EWMA);
  assert(evaluation.candidate[3].family == TB_SF_HARMONIC);
  assert(evaluation.candidate[4].family == TB_SF_ELLIOTT);
  for (size_t i = 0; i < 5; i++) assert(evaluation.candidate[i].eligible == 1u);
  assert(evaluation.ranked_index[0] == 4); /* Elliott lower bound 14.12 */
  assert(evaluation.ranked_index[1] == 2); /* M5 lower bound 14.08 */
  assert(evaluation.ranked_index[2] == 1); /* M15 lower bound 10.08 */
  assert(evaluation.ranked_index[3] == 3); /* H4 lower bound 9.04 */
  assert(evaluation.ranked_index[4] == 0); /* M15 fib lower bound 6.08 */
  assert(evaluation.candidate[4].rank == 1 &&
         evaluation.candidate[2].rank == 2 &&
         evaluation.candidate[0].rank == 5);
  const tb_strategy_group *group = &evaluation.group[0];
  assert(group->scope == TB_SP_SCOPE_SINGLE && group->broker_id == 7 &&
         group->instrument_a == 101 && group->instrument_b == 0);
  assert(group->bull_mask == ((1u << 1) | (1u << 2) | (1u << 4) | (1u << 5)));
  assert(group->bear_mask == 0u && group->conflict_mask == 0u);
  assert(group->anchor_polarity == 1 && group->aligned == 1u &&
         group->cross_timeframe_conflict == 0u);
  assert(group->aligned_frames == 4u && group->opposite_frames == 0u);
  assert(group->locally_eligible == 5u && group->finally_eligible == 5u);
  assert(group->best_candidate == 4);
  const tb_strategy_reference *reference = &evaluation.reference[0];
  assert(reference->available == 1u && reference->scope == TB_SP_SCOPE_SINGLE);
  assert(reference->family == TB_SF_ELLIOTT && reference->polarity == 1);
  assert(fabs(reference->lower_bound_bps - 14.12) < 1e-12);
  unsigned group_index = 99;
  tb_strategy_reference support;
  assert(tb_sp_orchestrator_support(&evaluation, 7, 101, 1,
                                    &group_index, &support));
  assert(group_index == 0 && support.strategy_id.part0 ==
         evaluation.candidate[4].strategy_id.part0);
  assert(!tb_sp_orchestrator_support(&evaluation, 7, 101, -1,
                                     &group_index, &support));
  assert(!tb_sp_orchestrator_support(&evaluation, 7, 101, 0,
                                     &group_index, &support));
  assert(!tb_sp_orchestrator_support(&evaluation, 8, 101, 1,
                                     &group_index, &support));
  assert(!tb_sp_orchestrator_support(&evaluation, 7, 999, 1,
                                     &group_index, &support));
  assert(!tb_sp_orchestrator_support(NULL, 7, 101, 1,
                                     &group_index, &support));

  /* Equal economics use deterministic structural tie-breakers. */
  tb_strategy tie_m15 = volatility_strategy(101, 15, 1, 300, 10000, 110, 0.50);
  tb_strategy tie_h1 = volatility_strategy(101, 60, 1, 300, 10000, 111, 0.50);
  tb_strategy_candidate ties[2] = {
    single_candidate(&tie_h1, 12.0, 2.0, 1.0, 0.85, tie_h1.valid_from),
    single_candidate(&tie_m15, 12.0, 2.0, 1.0, 0.85, tie_m15.valid_from)
  };
  assert(tb_sp_evaluate(ties, 2, &policy, &evaluation));
  assert(evaluation.ranked_index[0] == 1 && evaluation.ranked_index[1] == 0);
}

static void deduplication_contracts(void) {
  tb_strategy base = volatility_strategy(101, 15, 1, 300, 10000, 120, 0.50);
  tb_strategy duplicate = base;
  duplicate.valid_from = 350;
  duplicate.valid_until = 9000;
  duplicate.evidence_id = 121;
  tb_strategy different = volatility_strategy(101, 15, 1, 300, 10000, 122, 0.70);
  assert(tb_so_equivalent(&base, &duplicate, 0.01));
  assert(!tb_so_equivalent(&base, &different, 0.01));

  tb_strategy_policy policy = default_policy(5000);
  policy.require_anchor_alignment = 0u;
  tb_strategy_candidate candidates[3] = {
    single_candidate(&base, 10.0, 2.0, 1.0, 0.80, base.valid_from),
    single_candidate(&different, 11.0, 2.0, 1.0, 0.80, different.valid_from),
    single_candidate(&duplicate, 16.0, 2.0, 1.0, 0.90, duplicate.valid_from)
  };
  tb_strategy_evaluation evaluation;
  assert(tb_sp_evaluate(candidates, 3, &policy, &evaluation));
  assert(evaluation.candidate[0].eligible == 0u);
  assert(evaluation.candidate[0].reason & TB_SP_REASON_DUPLICATE);
  assert(evaluation.candidate[0].duplicate_of == 2u);
  assert(evaluation.candidate[2].eligible == 1u &&
         evaluation.candidate[2].duplicate_of == UINT_MAX);
  assert(evaluation.candidate[1].eligible == 1u);
  assert(evaluation.group_count == 1 &&
         evaluation.group[0].locally_eligible == 2u &&
         evaluation.group[0].finally_eligible == 2u);
  assert(evaluation.ranked_count == 2 && evaluation.ranked_index[0] == 2 &&
         evaluation.ranked_index[1] == 1);
  assert(evaluation.group[0].best_candidate == 2);

  tb_strategy_candidate swapped[3] = {candidates[2], candidates[1], candidates[0]};
  assert(tb_sp_evaluate(swapped, 3, &policy, &evaluation));
  assert(evaluation.candidate[0].eligible == 1u);
  assert(evaluation.candidate[2].eligible == 0u &&
         evaluation.candidate[2].duplicate_of == 0u);
  assert(evaluation.ranked_index[0] == 0 && evaluation.ranked_count == 2);
}

static void cross_timeframe_contracts(void) {
  tb_strategy m15_bull = volatility_strategy(101, 15, 1, 300, 10000, 130, 0.50);
  tb_strategy h1_bull = volatility_strategy(101, 60, 1, 300, 10000, 131, 0.50);
  tb_strategy m15_bear = volatility_strategy(101, 15, -1, 300, 10000, 132, 0.50);
  tb_strategy h1_bear = volatility_strategy(101, 60, -1, 300, 10000, 133, 0.50);
  tb_strategy_policy policy = default_policy(5000);
  tb_strategy_evaluation evaluation;

  tb_strategy_candidate opposite[2] = {
    single_candidate(&m15_bear, 14.0, 2.0, 1.0, 0.85, m15_bear.valid_from),
    single_candidate(&h1_bull, 16.0, 2.0, 1.0, 0.90, h1_bull.valid_from)
  };
  assert(tb_sp_evaluate(opposite, 2, &policy, &evaluation));
  assert(evaluation.group_count == 1 && evaluation.ranked_count == 0);
  const tb_strategy_group *group = &evaluation.group[0];
  assert(group->bull_mask == (1u << 4) && group->bear_mask == (1u << 2));
  assert(group->conflict_mask == 0u && group->cross_timeframe_conflict == 1u);
  assert(group->anchor_polarity == 1 && group->aligned == 0u);
  assert(group->aligned_frames == 1u && group->opposite_frames == 1u);
  assert(group->locally_eligible == 2u && group->finally_eligible == 0u);
  assert(group->best_candidate == SIZE_MAX);
  assert(evaluation.candidate[0].reason & TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT);
  assert(evaluation.candidate[1].reason & TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT);
  assert(evaluation.reference[0].available == 0u);

  tb_strategy_candidate same_frame[3] = {
    single_candidate(&m15_bull, 14.0, 2.0, 1.0, 0.85, m15_bull.valid_from),
    single_candidate(&m15_bear, 14.0, 2.0, 1.0, 0.85, m15_bear.valid_from),
    single_candidate(&h1_bull, 16.0, 2.0, 1.0, 0.90, h1_bull.valid_from)
  };
  assert(tb_sp_evaluate(same_frame, 3, &policy, &evaluation));
  group = &evaluation.group[0];
  assert(group->conflict_mask == (1u << 2) && group->aligned == 0u);
  assert(evaluation.ranked_count == 0);
  assert(evaluation.candidate[0].reason & TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT);
  assert(evaluation.candidate[1].reason & TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT);
  assert(evaluation.candidate[2].reason & TB_SP_REASON_ANCHOR_CONFLICT);

  policy.require_anchor_alignment = 0u;
  assert(tb_sp_evaluate(same_frame, 3, &policy, &evaluation));
  assert(evaluation.ranked_count == 1 && evaluation.ranked_index[0] == 2);
  assert(evaluation.candidate[0].eligible == 0u &&
         evaluation.candidate[1].eligible == 0u &&
         evaluation.candidate[2].eligible == 1u);

  policy.require_anchor_alignment = 1u;
  tb_strategy_candidate missing_anchor[1] = {
    single_candidate(&m15_bull, 14.0, 2.0, 1.0, 0.85, m15_bull.valid_from)
  };
  assert(tb_sp_evaluate(missing_anchor, 1, &policy, &evaluation));
  assert(evaluation.ranked_count == 0);
  assert(evaluation.candidate[0].reason & TB_SP_REASON_ANCHOR_MISSING);
  assert(evaluation.group[0].anchor_polarity == 0 &&
         evaluation.group[0].aligned == 0u);

  tb_strategy_candidate anchor_conflict[3] = {
    single_candidate(&m15_bull, 14.0, 2.0, 1.0, 0.85, m15_bull.valid_from),
    single_candidate(&h1_bull, 16.0, 2.0, 1.0, 0.90, h1_bull.valid_from),
    single_candidate(&h1_bear, 16.0, 2.0, 1.0, 0.90, h1_bear.valid_from)
  };
  assert(tb_sp_evaluate(anchor_conflict, 3, &policy, &evaluation));
  assert(evaluation.ranked_count == 0);
  assert(evaluation.group[0].conflict_mask == (1u << 4) &&
         evaluation.group[0].anchor_polarity == 0);
  assert(evaluation.candidate[0].reason & TB_SP_REASON_ANCHOR_CONFLICT);
  assert(evaluation.candidate[1].reason & TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT);
  assert(evaluation.candidate[2].reason & TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT);
}

static void rejection_and_cross_contracts(void) {
  tb_strategy base = volatility_strategy(101, 15, 1, 300, 10000, 140, 0.50);
  tb_strategy neutral = volatility_strategy(101, 15, 0, 300, 10000, 141, 0.50);
  tb_strategy expired = volatility_strategy(101, 15, 1, 300, 4000, 142, 0.50);
  tb_strategy_policy policy = default_policy(5000);
  policy.require_anchor_alignment = 0u;
  tb_strategy_candidate candidates[10];
  memset(candidates, 0, sizeof candidates);
  candidates[0] = single_candidate(&base, 0.5, 2.0, 1.0, 0.90, base.valid_from);
  candidates[1] = single_candidate(&base, 10.0, 2.0, 1.0, 0.50, base.valid_from);
  candidates[2] = single_candidate(&base, 10.0, 5.5, 1.0, 0.90, base.valid_from);
  candidates[3] = single_candidate(&base, 10.0, 2.0, 1.0, 0.90, base.valid_from);
  candidates[3].evidence_flags = TB_SP_EVIDENCE_CONTRADICTION;
  candidates[4] = single_candidate(&base, 10.0, 2.0, 1.0, 0.90, base.valid_from);
  candidates[4].evidence_flags = TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN;
  candidates[5] = single_candidate(&base, 10.0, 2.0, 1.0, 0.90, base.valid_from);
  candidates[5].observed_at = 6000;
  candidates[6] = single_candidate(&neutral, 10.0, 2.0, 1.0, 0.90, neutral.valid_from);
  candidates[6].single.variant_mask = TB_SO_VOL_NORMAL;
  candidates[7] = single_candidate(&expired, 10.0, 2.0, 1.0, 0.90, expired.valid_from);
  candidates[8] = single_candidate(&base, 10.0, 2.0, 1.0, 0.90, base.valid_from);
  candidates[8].single.family = TB_SF_NONE;
  candidates[9] = single_candidate(&base, 10.0, 2.0, 1.0, 0.90, base.valid_from);
  candidates[9].evidence_flags = 4u;
  tb_strategy_evaluation evaluation;
  assert(tb_sp_evaluate(candidates, 10, &policy, &evaluation));
  for (size_t i = 0; i < 10; i++) {
    assert(evaluation.candidate[i].eligible == 0u);
    assert(evaluation.candidate[i].rank == 0u);
  }
  assert(evaluation.candidate[0].reason & TB_SP_REASON_LOW_ECONOMICS);
  assert(evaluation.candidate[1].reason & TB_SP_REASON_LOW_CONFIDENCE);
  assert(evaluation.candidate[2].reason & TB_SP_REASON_HIGH_UNCERTAINTY);
  assert(evaluation.candidate[3].reason & TB_SP_REASON_CONTRADICTION);
  assert(evaluation.candidate[4].reason & TB_SP_REASON_CONTRADICTION_UNKNOWN);
  assert(evaluation.candidate[5].reason & TB_SP_REASON_CAUSALITY);
  assert(evaluation.candidate[6].reason & TB_SP_REASON_NEUTRAL);
  assert(evaluation.candidate[7].reason & TB_SP_REASON_INACTIVE);
  assert(evaluation.candidate[8].reason & TB_SP_REASON_INVALID);
  assert(evaluation.candidate[9].reason & TB_SP_REASON_INVALID);
  assert(evaluation.ranked_count == 0);

  /* Cross-instrument reference stays pair-scoped and never maps directly to
   * a single-instrument directional action. */
  tb_cross_result result = cross_result_fixture();
  tb_strategy_candidate cross;
  assert(tb_sp_candidate_from_correlation(&result, 710, 20.0, 2.0, 1.0, 0.90,
                                          result.valid_from, &cross));
  tb_strategy_policy cross_policy = default_policy(6000);
  cross_policy.anchor_timeframe_minutes = 15u;
  cross_policy.require_anchor_alignment = 1u;
  assert(tb_sp_evaluate(&cross, 1, &cross_policy, &evaluation));
  assert(evaluation.group_count == 1 && evaluation.ranked_count == 1);
  assert(evaluation.group[0].scope == TB_SP_SCOPE_CROSS);
  assert(evaluation.group[0].broker_id == 7 &&
         evaluation.group[0].instrument_a == 101 &&
         evaluation.group[0].instrument_b == 102);
  assert(evaluation.group[0].aligned == 1u &&
         evaluation.group[0].anchor_polarity == 1);
  assert(evaluation.reference[0].available == 1u &&
         evaluation.reference[0].scope == TB_SP_SCOPE_CROSS);
  assert(!tb_sp_orchestrator_support(&evaluation, 7, 101, 1, NULL, NULL));

  result.contradiction = 1u;
  assert(tb_sp_candidate_from_correlation(&result, 711, 20.0, 2.0, 1.0, 0.90,
                                          result.valid_from, &cross));
  assert(tb_sp_evaluate(&cross, 1, &cross_policy, &evaluation));
  assert(evaluation.candidate[0].eligible == 0u &&
         (evaluation.candidate[0].reason & TB_SP_REASON_CONTRADICTION));
  assert(evaluation.ranked_count == 0);

  result.contradiction_available = 0u;
  assert(tb_sp_candidate_from_correlation(&result, 712, 20.0, 2.0, 1.0, 0.90,
                                          result.valid_from, &cross));
  assert(tb_sp_evaluate(&cross, 1, &cross_policy, &evaluation));
  assert(evaluation.candidate[0].eligible == 0u &&
         (evaluation.candidate[0].reason & TB_SP_REASON_CONTRADICTION_UNKNOWN));
}

static void capacity_and_failure_contracts(void) {
  tb_strategy_policy policy = default_policy(5000);
  policy.require_anchor_alignment = 0u;
  tb_strategy_evaluation evaluation = {.available = 99u};
  tb_strategy_evaluation cleared = {0};
  assert(tb_sp_evaluate(NULL, 0, &policy, &evaluation));
  assert(evaluation.available == 0u && evaluation.candidate_count == 0 &&
         evaluation.group_count == 0 && evaluation.ranked_count == 0);

  tb_strategy_candidate candidate[65];
  memset(candidate, 0, sizeof candidate);
  for (unsigned i = 0; i < 17; i++) {
    tb_strategy strategy = volatility_strategy(200u + i, 60, 1, 300, 10000,
                                               800u + i, 0.50);
    candidate[i] = single_candidate(&strategy, 12.0, 2.0, 1.0, 0.85,
                                    strategy.valid_from);
  }
  memset(&evaluation, 0x5a, sizeof evaluation);
  assert(!tb_sp_evaluate(candidate, 17, &policy, &evaluation));
  assert(!memcmp(&evaluation, &cleared, sizeof evaluation));

  memset(&evaluation, 0x5a, sizeof evaluation);
  assert(!tb_sp_evaluate(candidate, 65, &policy, &evaluation));
  assert(!memcmp(&evaluation, &cleared, sizeof evaluation));
  assert(!tb_sp_evaluate(NULL, 1, &policy, &evaluation));
  assert(!tb_sp_evaluate(candidate, 1, NULL, &evaluation));
  assert(!tb_sp_evaluate(candidate, 1, &policy, NULL));
  policy.parameter_tolerance = 0.30;
  assert(!tb_sp_evaluate(candidate, 1, &policy, &evaluation));
  assert(!memcmp(&evaluation, &cleared, sizeof evaluation));

  union {
    tb_strategy_evaluation evaluation;
    tb_strategy_candidate candidate;
  } overlap;
  memset(&overlap, 0, sizeof overlap);
  policy = default_policy(5000);
  assert(!tb_sp_evaluate(&overlap.candidate, 1, &policy, &overlap.evaluation));
}

int main(void) {
  policy_contracts();
  candidate_contracts();
  economic_ranking_contracts();
  deduplication_contracts();
  cross_timeframe_contracts();
  rejection_and_cross_contracts();
  capacity_and_failure_contracts();
  puts("M02.11 strategy proposal PASS: causal validation, canonical dedup, cross-timeframe contradiction, anchor policy and economic ranking");
  return 0;
}
