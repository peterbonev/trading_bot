#include "trading_bot/strategy_proposal.h"

#include <limits.h>
#include <stdio.h>
#include <string.h>

#define DUMP_MAX 64u

static int read_single_descriptor(tb_strategy *strategy) {
  unsigned long long broker = 0, instrument = 0, from = 0, until = 0, evidence = 0;
  unsigned family = 0, variant = 0, timeframe = 0, count = 0;
  int polarity = 0;
  if (scanf("%llu %llu %u %u %u %d %u", &broker, &instrument, &family,
            &variant, &timeframe, &polarity, &count) != 7) return 0;
  memset(strategy, 0, sizeof *strategy);
  strategy->broker_id = broker;
  strategy->instrument_id = instrument;
  strategy->family = family;
  strategy->variant_mask = variant;
  strategy->timeframe_minutes = timeframe;
  strategy->polarity = polarity;
  strategy->parameter_count = count;
  for (unsigned i = 0; i < TB_SO_MAX_PARAMS; i++) {
    if (scanf("%lf", &strategy->parameter[i]) != 1) return 0;
  }
  if (scanf("%llu %llu %llu", &from, &until, &evidence) != 3) return 0;
  strategy->valid_from = from;
  strategy->valid_until = until;
  strategy->evidence_id = evidence;
  return 1;
}

static int read_cross_descriptor(tb_cross_strategy *strategy) {
  unsigned long long broker = 0, inst_a = 0, inst_b = 0;
  unsigned long long from = 0, until = 0, evidence = 0;
  unsigned family = 0, variant = 0, timeframe = 0, count = 0;
  int polarity = 0;
  if (scanf("%llu %llu %llu %u %u %u %d %u", &broker, &inst_a, &inst_b,
            &family, &variant, &timeframe, &polarity, &count) != 8) return 0;
  memset(strategy, 0, sizeof *strategy);
  strategy->broker_id = broker;
  strategy->instrument_a = inst_a;
  strategy->instrument_b = inst_b;
  strategy->family = family;
  strategy->variant_mask = variant;
  strategy->timeframe_minutes = timeframe;
  strategy->polarity = polarity;
  strategy->parameter_count = count;
  for (unsigned i = 0; i < TB_SO_CROSS_MAX_PARAMS; i++) {
    if (scanf("%lf", &strategy->parameter[i]) != 1) return 0;
  }
  if (scanf("%llu %llu %llu", &from, &until, &evidence) != 3) return 0;
  strategy->valid_from = from;
  strategy->valid_until = until;
  strategy->evidence_id = evidence;
  return 1;
}

static int read_pattern(tb_vol_normalized_pattern *pattern) {
  unsigned long long from = 0, until = 0;
  unsigned regime = 0, count = 0;
  if (scanf("%u %u %llu %llu", &regime, &count, &from, &until) != 4) return 0;
  memset(pattern, 0, sizeof *pattern);
  pattern->regime = regime;
  pattern->feature_count = count;
  pattern->valid_from = from;
  pattern->valid_until = until;
  for (unsigned i = 0; i < TB_VOL_NORM_MAX_FEATURES; i++) {
    if (scanf("%lf", &pattern->feature[i]) != 1) return 0;
  }
  return 1;
}

static int read_cross_result(char *kind, tb_cross_result *result,
                             uint64_t *evidence) {
  unsigned long long broker = 0, inst_a = 0, inst_b = 0;
  unsigned long long timeframe = 0, from = 0, until = 0, available = 0;
  unsigned corr_avail = 0, coint_avail = 0, cointegrated = 0;
  unsigned mr_avail = 0, div_avail = 0, mom_avail = 0;
  unsigned contra_avail = 0, contradiction = 0;
  unsigned long long evidence_value = 0;
  double corr = 0, corr_low = 0, corr_high = 0;
  double beta = 0, spread_z = 0, r2 = 0, adf = 0, mr_z = 0;
  double log_ratio = 0, ratio_sd = 0, divergence = 0, rel_mom = 0;
  if (scanf(" %c %llu %llu %llu %llu %llu %llu %llu %u %lf %lf %lf %u %u %lf %lf %lf %lf %u %lf %u %u %lf %lf %lf %lf %u %u %llu",
            kind, &broker, &inst_a, &inst_b, &timeframe, &from, &until,
            &available, &corr_avail, &corr, &corr_low, &corr_high,
            &coint_avail, &cointegrated, &beta, &spread_z, &r2, &adf,
            &mr_avail, &mr_z, &div_avail, &mom_avail, &log_ratio,
            &ratio_sd, &divergence, &rel_mom, &contra_avail, &contradiction,
            &evidence_value) != 29) return 0;
  memset(result, 0, sizeof *result);
  result->available = available;
  result->broker_id = broker;
  result->instrument_a = inst_a;
  result->instrument_b = inst_b;
  result->timeframe_minutes = timeframe;
  result->valid_from = from;
  result->valid_until = until;
  result->correlation.available = corr_avail;
  result->correlation.correlation = corr;
  result->correlation.interval_low = corr_low;
  result->correlation.interval_high = corr_high;
  result->cointegration.available = coint_avail;
  result->cointegration.cointegrated = cointegrated;
  result->cointegration.beta = beta;
  result->cointegration.spread_z = spread_z;
  result->cointegration.r2 = r2;
  result->cointegration.adf_residual = adf;
  result->mean_reversion_available = mr_avail;
  result->mean_reversion_z = mr_z;
  result->divergence_available = div_avail;
  result->momentum_available = mom_avail;
  result->log_normalized_price_ratio = log_ratio;
  result->ratio_sd = ratio_sd;
  result->volatility_scaled_divergence = divergence;
  result->relative_momentum = rel_mom;
  result->contradiction_available = contra_avail;
  result->contradiction = contradiction;
  *evidence = evidence_value;
  return 1;
}

static void print_single_descriptor(const tb_strategy *strategy) {
  tb_strategy_id id = {0};
  int ok = tb_so_identity(strategy, &id);
  printf("O %llu %llu %u %u %u %d %u %llu %llu %llu",
         (unsigned long long)strategy->broker_id,
         (unsigned long long)strategy->instrument_id,
         strategy->family, strategy->variant_mask,
         strategy->timeframe_minutes, strategy->polarity,
         strategy->parameter_count,
         (unsigned long long)strategy->valid_from,
         (unsigned long long)strategy->valid_until,
         (unsigned long long)strategy->evidence_id);
  for (unsigned i = 0; i < TB_SO_MAX_PARAMS; i++)
    printf(" %.17g", strategy->parameter[i]);
  if (ok) printf(" %016llx %016llx", (unsigned long long)id.part0,
                 (unsigned long long)id.part1);
  else printf(" 0000000000000000 0000000000000000");
  putchar('\n');
}

static void print_cross_descriptor(const tb_cross_strategy *strategy) {
  tb_strategy_id id = {0};
  int ok = tb_so_cross_identity(strategy, &id);
  printf("P %llu %llu %llu %u %u %u %d %u %llu %llu %llu",
         (unsigned long long)strategy->broker_id,
         (unsigned long long)strategy->instrument_a,
         (unsigned long long)strategy->instrument_b,
         strategy->family, strategy->variant_mask,
         strategy->timeframe_minutes, strategy->polarity,
         strategy->parameter_count,
         (unsigned long long)strategy->valid_from,
         (unsigned long long)strategy->valid_until,
         (unsigned long long)strategy->evidence_id);
  for (unsigned i = 0; i < TB_SO_CROSS_MAX_PARAMS; i++)
    printf(" %.17g", strategy->parameter[i]);
  if (ok) printf(" %016llx %016llx", (unsigned long long)id.part0,
                 (unsigned long long)id.part1);
  else printf(" 0000000000000000 0000000000000000");
  putchar('\n');
}

static void print_candidate(const tb_strategy_candidate *candidate) {
  printf("CAND %u %llu %.17g %.17g %.17g %.17g %u\n",
         candidate->scope,
         (unsigned long long)candidate->observed_at,
         candidate->expected_net_bps, candidate->uncertainty_bps,
         candidate->cost_bps, candidate->confidence,
         candidate->evidence_flags);
  if (candidate->scope == TB_SP_SCOPE_SINGLE)
    print_single_descriptor(&candidate->single);
  else if (candidate->scope == TB_SP_SCOPE_CROSS)
    print_cross_descriptor(&candidate->cross);
}

static void print_evaluation(int ok, const tb_strategy_evaluation *evaluation) {
  if (!ok) {
    puts("E 0");
    return;
  }
  printf("E 1 %u %zu %zu %zu\n", evaluation->available,
         evaluation->candidate_count, evaluation->group_count,
         evaluation->ranked_count);
  printf("R %zu", evaluation->ranked_count);
  for (size_t i = 0; i < evaluation->ranked_count; i++)
    printf(" %zu", evaluation->ranked_index[i]);
  putchar('\n');
  for (size_t i = 0; i < evaluation->candidate_count; i++) {
    const tb_strategy_assessment *a = &evaluation->candidate[i];
    printf("C %u %016llx %016llx %llu %llu %llu %u %u %u %d %llu %llu %llu %llu %.17g %.17g %.17g %.17g %.17g %u %u %u %u\n",
           a->scope,
           (unsigned long long)a->strategy_id.part0,
           (unsigned long long)a->strategy_id.part1,
           (unsigned long long)a->broker_id,
           (unsigned long long)a->instrument_a,
           (unsigned long long)a->instrument_b,
           a->timeframe_minutes, a->family, a->variant_mask, a->polarity,
           (unsigned long long)a->valid_from,
           (unsigned long long)a->valid_until,
           (unsigned long long)a->observed_at,
           (unsigned long long)a->evidence_id,
           a->expected_net_bps, a->uncertainty_bps, a->cost_bps,
           a->confidence, a->lower_bound_bps, a->eligible, a->reason,
           a->duplicate_of, a->rank);
  }
  for (size_t g = 0; g < evaluation->group_count; g++) {
    const tb_strategy_group *group = &evaluation->group[g];
    printf("G %u %llu %llu %llu %u %u %u %d %u %u %u %u %u %u %llu\n",
           group->scope, (unsigned long long)group->broker_id,
           (unsigned long long)group->instrument_a,
           (unsigned long long)group->instrument_b,
           group->bull_mask, group->bear_mask, group->conflict_mask,
           group->anchor_polarity, group->aligned,
           group->cross_timeframe_conflict, group->aligned_frames,
           group->opposite_frames, group->locally_eligible,
           group->finally_eligible,
           (unsigned long long)group->best_candidate);
  }
  for (size_t g = 0; g < evaluation->group_count; g++) {
    const tb_strategy_reference *r = &evaluation->reference[g];
    printf("F %u %u %u %u %u %d %llu %llu %llu %llu %llu %llu %llu %016llx %016llx %.17g %.17g %.17g %.17g %.17g\n",
           r->available, r->scope, r->family, r->variant_mask,
           r->timeframe_minutes, r->polarity,
           (unsigned long long)r->broker_id,
           (unsigned long long)r->instrument_a,
           (unsigned long long)r->instrument_b,
           (unsigned long long)r->asof,
           (unsigned long long)r->valid_from,
           (unsigned long long)r->valid_until,
           (unsigned long long)r->evidence_id,
           (unsigned long long)r->strategy_id.part0,
           (unsigned long long)r->strategy_id.part1,
           r->expected_net_bps, r->uncertainty_bps, r->cost_bps,
           r->lower_bound_bps, r->confidence);
  }
}

static int read_candidate_descriptor(tb_strategy_candidate *candidate) {
  unsigned scope = 0, flags = 0;
  unsigned long long observed = 0;
  double expected = 0, uncertainty = 0, cost = 0, confidence = 0;
  if (scanf("%u %llu %lf %lf %lf %lf %u", &scope, &observed, &expected,
            &uncertainty, &cost, &confidence, &flags) != 7) return 0;
  memset(candidate, 0, sizeof *candidate);
  candidate->scope = scope;
  candidate->observed_at = observed;
  candidate->expected_net_bps = expected;
  candidate->uncertainty_bps = uncertainty;
  candidate->cost_bps = cost;
  candidate->confidence = confidence;
  candidate->evidence_flags = flags;
  if (scope == TB_SP_SCOPE_SINGLE) return read_single_descriptor(&candidate->single);
  if (scope == TB_SP_SCOPE_CROSS) return read_cross_descriptor(&candidate->cross);
  return 1;
}

int main(void) {
  char command = 0;
  static tb_strategy_evaluation last_evaluation;
  int have_last = 0;
  while (scanf(" %c", &command) == 1) {
    if (command == 'L') {
      unsigned long long broker = 0, instrument = 0, timeframe = 0, evidence = 0;
      int polarity = 0;
      tb_vol_normalized_pattern pattern;
      if (scanf("%llu %llu %llu %llu %d", &broker, &instrument, &timeframe,
                &evidence, &polarity) != 5 || !read_pattern(&pattern)) return 2;
      tb_strategy strategy;
      int ok = tb_so_from_volatility(&pattern, broker, instrument, timeframe,
                                     polarity, evidence, &strategy);
      printf("L %d\n", ok);
      if (ok) print_single_descriptor(&strategy);
    } else if (command == 'V') {
      unsigned long long broker = 0, instrument = 0, timeframe = 0, evidence = 0;
      unsigned long long observed = 0;
      int polarity = 0;
      double expected = 0, uncertainty = 0, cost = 0, confidence = 0;
      tb_vol_normalized_pattern pattern;
      if (scanf("%llu %llu %llu %llu %d %llu %lf %lf %lf %lf",
                &broker, &instrument, &timeframe, &evidence, &polarity,
                &observed, &expected, &uncertainty, &cost, &confidence) != 10 ||
          !read_pattern(&pattern)) return 3;
      tb_strategy_candidate candidate;
      int ok = tb_sp_candidate_from_volatility(
        &pattern, polarity, broker, instrument, timeframe, evidence,
        expected, uncertainty, cost, confidence, observed, &candidate);
      printf("V %d\n", ok);
      if (ok) print_candidate(&candidate);
    } else if (command == 'G' || command == 'A') {
      char kind = 0;
      tb_cross_result result;
      uint64_t evidence = 0;
      if (!read_cross_result(&kind, &result, &evidence)) return 4;
      if (command == 'G') {
        tb_cross_strategy strategy;
        int ok = 0;
        if (kind == 'c') ok = tb_so_cross_from_correlation(&result, evidence, &strategy);
        else if (kind == 'g') ok = tb_so_cross_from_cointegration(&result, evidence, &strategy);
        else if (kind == 'r') ok = tb_so_cross_from_ratio(&result, evidence, &strategy);
        printf("G %d\n", ok);
        if (ok) print_cross_descriptor(&strategy);
      } else {
        double expected = 0, uncertainty = 0, cost = 0, confidence = 0;
        unsigned long long observed = 0;
        if (scanf("%lf %lf %lf %lf %llu", &expected, &uncertainty, &cost,
                  &confidence, &observed) != 5) return 5;
        tb_strategy_candidate candidate;
        int ok = 0;
        if (kind == 'c')
          ok = tb_sp_candidate_from_correlation(&result, evidence, expected,
                                                uncertainty, cost, confidence,
                                                observed, &candidate);
        else if (kind == 'g')
          ok = tb_sp_candidate_from_cointegration(&result, evidence, expected,
                                                  uncertainty, cost, confidence,
                                                  observed, &candidate);
        else if (kind == 'r')
          ok = tb_sp_candidate_from_ratio(&result, evidence, expected,
                                          uncertainty, cost, confidence,
                                          observed, &candidate);
        printf("A %d\n", ok);
        if (ok) print_candidate(&candidate);
      }
    } else if (command == 'Y' || command == 'K') {
      tb_cross_strategy strategy;
      if (!read_cross_descriptor(&strategy)) return 6;
      if (command == 'Y') {
        printf("Y %d\n", tb_so_cross_validate(&strategy));
      } else {
        tb_strategy_id id = {0};
        int ok = tb_so_cross_identity(&strategy, &id);
        printf("K %d %016llx %016llx\n", ok,
               (unsigned long long)id.part0,
               (unsigned long long)id.part1);
      }
    } else if (command == 'M') {
      double tolerance = 0;
      tb_cross_strategy a, b;
      if (scanf("%lf", &tolerance) != 1 || !read_cross_descriptor(&a) ||
          !read_cross_descriptor(&b)) return 7;
      printf("M %d\n", tb_so_cross_equivalent(&a, &b, tolerance));
    } else if (command == 'W') {
      unsigned long long asof = 0;
      double tolerance = 0;
      unsigned cap = 0, n = 0;
      if (scanf("%llu %lf %u %u", &asof, &tolerance, &cap, &n) != 4 ||
          n > DUMP_MAX) return 8;
      tb_cross_strategy input[DUMP_MAX], output[DUMP_MAX];
      for (unsigned i = 0; i < n; i++)
        if (!read_cross_descriptor(&input[i])) return 9;
      size_t required = 0;
      int ok = tb_so_cross_deduplicate(input, n, asof, tolerance, output,
                                       cap, &required);
      printf("W %d %zu\n", ok, required);
      if (ok) for (size_t i = 0; i < required; i++) print_cross_descriptor(&output[i]);
    } else if (command == 'E') {
      unsigned long long asof = 0;
      unsigned anchor = 0, require_anchor = 0, n = 0;
      double tolerance = 0, critical_z = 0, min_conf = 0, min_exp = 0, max_unc = 0;
      if (scanf("%llu %u %lf %lf %lf %lf %lf %u %u", &asof, &anchor,
                &tolerance, &critical_z, &min_conf, &min_exp, &max_unc,
                &require_anchor, &n) != 9 || n > DUMP_MAX) return 10;
      tb_strategy_candidate candidates[DUMP_MAX];
      for (unsigned i = 0; i < n; i++)
        if (!read_candidate_descriptor(&candidates[i])) return 11;
      tb_strategy_policy policy = {
        .asof = asof,
        .anchor_timeframe_minutes = anchor,
        .parameter_tolerance = tolerance,
        .critical_z = critical_z,
        .min_confidence = min_conf,
        .min_expected_net_bps = min_exp,
        .max_uncertainty_bps = max_unc,
        .require_anchor_alignment = require_anchor
      };
      tb_strategy_evaluation evaluation;
      int ok = tb_sp_evaluate(candidates, n, &policy, &evaluation);
      print_evaluation(ok, &evaluation);
      if (ok) {
        last_evaluation = evaluation;
        have_last = 1;
      }
    } else if (command == 'Q') {
      unsigned long long broker = 0, instrument = 0;
      int action = 0;
      if (scanf("%llu %llu %d", &broker, &instrument, &action) != 3) return 12;
      unsigned group_index = UINT_MAX;
      tb_strategy_reference reference = {0};
      int ok = have_last ? tb_sp_orchestrator_support(
        &last_evaluation, broker, instrument, action, &group_index, &reference) : 0;
      printf("Q %d %u %.17g\n", ok, group_index,
             ok ? reference.lower_bound_bps : 0.0);
    } else {
      return 13;
    }
  }
  return ferror(stdin) || fflush(stdout) ? 14 : 0;
}
