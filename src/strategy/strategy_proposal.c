#include "trading_bot/strategy_proposal.h"

#include <limits.h>
#include <math.h>
#include <string.h>

_Static_assert(TB_STRATEGY_PROPOSAL_ABI == 1u && TB_SP_MAX_CANDIDATES == 64u,
               "strategy proposal ABI");

static const unsigned known_evidence_flags =
  TB_SP_EVIDENCE_CONTRADICTION | TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN;

static int finite_range(double value, double low, double high) {
  return isfinite(value) && value >= low && value <= high;
}

static unsigned popcount6(unsigned mask) {
  unsigned count = 0;
  for (unsigned i = 0; i < 6; i++) count += (mask >> i) & 1u;
  return count;
}

static int overlaps_memory(const void *a, size_t an, const void *b, size_t bn) {
  if (!a || !b || !an || !bn) return 0;
  uintptr_t a0 = (uintptr_t)a, b0 = (uintptr_t)b;
  return a0 < b0 + bn && b0 < a0 + an;
}

int tb_sp_policy_valid(const tb_strategy_policy *policy) {
  if (!policy || !policy->asof ||
      tb_so_frame_index(policy->anchor_timeframe_minutes) == UINT_MAX ||
      !finite_range(policy->parameter_tolerance, 0.0, 0.25) ||
      !finite_range(policy->critical_z, 0.0, 10.0) ||
      !(policy->critical_z > 0.0) ||
      !finite_range(policy->min_confidence, 0.0, 1.0) ||
      !isfinite(policy->min_expected_net_bps) ||
      policy->min_expected_net_bps < 0.0 ||
      !isfinite(policy->max_uncertainty_bps) ||
      policy->max_uncertainty_bps < 0.0 ||
      policy->require_anchor_alignment > 1u) return 0;
  return 1;
}

static int economics_ok(double expected, double uncertainty, double cost,
                        double confidence, unsigned flags) {
  return isfinite(expected) && isfinite(uncertainty) && uncertainty >= 0.0 &&
         isfinite(cost) && cost >= 0.0 &&
         finite_range(confidence, 0.0, 1.0) &&
         !(flags & ~known_evidence_flags);
}

int tb_sp_single_candidate(const tb_strategy *strategy, double expected_net_bps,
                           double uncertainty_bps, double cost_bps,
                           double confidence, uint64_t observed_at,
                           unsigned evidence_flags,
                           tb_strategy_candidate *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!strategy || !tb_so_validate(strategy) || !observed_at ||
      observed_at < strategy->valid_from ||
      !economics_ok(expected_net_bps, uncertainty_bps, cost_bps,
                    confidence, evidence_flags)) return 0;
  out->scope = TB_SP_SCOPE_SINGLE;
  out->single = *strategy;
  out->observed_at = observed_at;
  out->expected_net_bps = expected_net_bps;
  out->uncertainty_bps = uncertainty_bps;
  out->cost_bps = cost_bps;
  out->confidence = confidence;
  out->evidence_flags = evidence_flags;
  return 1;
}

int tb_sp_cross_candidate(const tb_cross_strategy *strategy,
                          double expected_net_bps, double uncertainty_bps,
                          double cost_bps, double confidence,
                          uint64_t observed_at, unsigned evidence_flags,
                          tb_strategy_candidate *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!strategy || !tb_so_cross_validate(strategy) || !observed_at ||
      observed_at < strategy->valid_from ||
      !economics_ok(expected_net_bps, uncertainty_bps, cost_bps,
                    confidence, evidence_flags)) return 0;
  out->scope = TB_SP_SCOPE_CROSS;
  out->cross = *strategy;
  out->observed_at = observed_at;
  out->expected_net_bps = expected_net_bps;
  out->uncertainty_bps = uncertainty_bps;
  out->cost_bps = cost_bps;
  out->confidence = confidence;
  out->evidence_flags = evidence_flags;
  return 1;
}

static unsigned cross_contradiction_flags(const tb_cross_result *result) {
  if (!result->contradiction_available) return TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN;
  if (result->contradiction) return TB_SP_EVIDENCE_CONTRADICTION;
  return 0u;
}

int tb_sp_candidate_from_correlation(const tb_cross_result *result,
                                     uint64_t evidence_id,
                                     double expected_net_bps,
                                     double uncertainty_bps, double cost_bps,
                                     double confidence, uint64_t observed_at,
                                     tb_strategy_candidate *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!result) return 0;
  tb_cross_strategy strategy;
  if (!tb_so_cross_from_correlation(result, evidence_id, &strategy)) return 0;
  return tb_sp_cross_candidate(&strategy, expected_net_bps, uncertainty_bps,
                               cost_bps, confidence, observed_at,
                               cross_contradiction_flags(result), out);
}

int tb_sp_candidate_from_cointegration(const tb_cross_result *result,
                                       uint64_t evidence_id,
                                       double expected_net_bps,
                                       double uncertainty_bps, double cost_bps,
                                       double confidence, uint64_t observed_at,
                                       tb_strategy_candidate *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!result) return 0;
  tb_cross_strategy strategy;
  if (!tb_so_cross_from_cointegration(result, evidence_id, &strategy)) return 0;
  return tb_sp_cross_candidate(&strategy, expected_net_bps, uncertainty_bps,
                               cost_bps, confidence, observed_at,
                               cross_contradiction_flags(result), out);
}

int tb_sp_candidate_from_ratio(const tb_cross_result *result,
                               uint64_t evidence_id, double expected_net_bps,
                               double uncertainty_bps, double cost_bps,
                               double confidence, uint64_t observed_at,
                               tb_strategy_candidate *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!result) return 0;
  tb_cross_strategy strategy;
  if (!tb_so_cross_from_ratio(result, evidence_id, &strategy)) return 0;
  return tb_sp_cross_candidate(&strategy, expected_net_bps, uncertainty_bps,
                               cost_bps, confidence, observed_at,
                               cross_contradiction_flags(result), out);
}

int tb_sp_candidate_from_volatility(const tb_vol_normalized_pattern *pattern,
                                    int polarity, uint64_t broker_id,
                                    uint64_t instrument_id,
                                    uint64_t timeframe_minutes,
                                    uint64_t evidence_id,
                                    double expected_net_bps,
                                    double uncertainty_bps, double cost_bps,
                                    double confidence, uint64_t observed_at,
                                    tb_strategy_candidate *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  tb_strategy strategy;
  if (!tb_so_from_volatility(pattern, broker_id, instrument_id,
                             timeframe_minutes, polarity, evidence_id,
                             &strategy)) return 0;
  return tb_sp_single_candidate(&strategy, expected_net_bps, uncertainty_bps,
                                cost_bps, confidence, observed_at, 0u, out);
}

typedef struct {
  unsigned scope;
  uint64_t broker_id;
  uint64_t instrument_a;
  uint64_t instrument_b;
} group_key;

static int key_less(const group_key *a, const group_key *b) {
  if (a->scope != b->scope) return a->scope < b->scope;
  if (a->broker_id != b->broker_id) return a->broker_id < b->broker_id;
  if (a->instrument_a != b->instrument_a) return a->instrument_a < b->instrument_a;
  return a->instrument_b < b->instrument_b;
}

static int key_equal(const group_key *a, const group_key *b) {
  return a->scope == b->scope && a->broker_id == b->broker_id &&
         a->instrument_a == b->instrument_a &&
         a->instrument_b == b->instrument_b;
}

static int find_group(const group_key *keys, size_t count, const group_key *key) {
  for (size_t i = 0; i < count; i++) if (key_equal(&keys[i], key)) return (int)i;
  return -1;
}

static void sort_group_keys(group_key *keys, size_t count) {
  for (size_t i = 1; i < count; i++) {
    group_key value = keys[i];
    size_t j = i;
    while (j > 0 && key_less(&value, &keys[j - 1u])) {
      keys[j] = keys[j - 1u];
      j--;
    }
    keys[j] = value;
  }
}

static int equivalent_candidates(const tb_strategy_candidate *candidates,
                                 size_t a, size_t b, double tolerance) {
  if (candidates[a].scope != candidates[b].scope) return 0;
  if (candidates[a].scope == TB_SP_SCOPE_SINGLE)
    return tb_so_equivalent(&candidates[a].single, &candidates[b].single,
                            tolerance);
  if (candidates[a].scope == TB_SP_SCOPE_CROSS)
    return tb_so_cross_equivalent(&candidates[a].cross,
                                  &candidates[b].cross, tolerance);
  return 0;
}

/* True when index a has higher dedup priority than b. */
static int dedup_before(const tb_strategy_assessment *assessments,
                        size_t a, size_t b) {
  const tb_strategy_assessment *x = &assessments[a];
  const tb_strategy_assessment *y = &assessments[b];
  if (x->eligible != y->eligible) return x->eligible > y->eligible;
  if (x->lower_bound_bps != y->lower_bound_bps)
    return x->lower_bound_bps > y->lower_bound_bps;
  if (x->uncertainty_bps != y->uncertainty_bps)
    return x->uncertainty_bps < y->uncertainty_bps;
  if (x->expected_net_bps != y->expected_net_bps)
    return x->expected_net_bps > y->expected_net_bps;
  if (x->cost_bps != y->cost_bps) return x->cost_bps < y->cost_bps;
  if (x->confidence != y->confidence) return x->confidence > y->confidence;
  if (x->evidence_id != y->evidence_id) return x->evidence_id < y->evidence_id;
  return a < b;
}

static void sort_dedup_indices(size_t *indices, size_t count,
                               const tb_strategy_assessment *assessments) {
  for (size_t i = 1; i < count; i++) {
    size_t value = indices[i];
    size_t j = i;
    while (j > 0 && dedup_before(assessments, value, indices[j - 1u])) {
      indices[j] = indices[j - 1u];
      j--;
    }
    indices[j] = value;
  }
}

static unsigned frame_index_value(unsigned timeframe_minutes) {
  unsigned index = tb_so_frame_index(timeframe_minutes);
  return index == UINT_MAX ? UINT_MAX : index;
}

/* True when index a ranks before (is stronger than) b. */
static int rank_before(const tb_strategy_assessment *a,
                       const tb_strategy_assessment *b,
                       size_t a_index, size_t b_index) {
  if (a->lower_bound_bps != b->lower_bound_bps)
    return a->lower_bound_bps > b->lower_bound_bps;
  if (a->expected_net_bps != b->expected_net_bps)
    return a->expected_net_bps > b->expected_net_bps;
  if (a->uncertainty_bps != b->uncertainty_bps)
    return a->uncertainty_bps < b->uncertainty_bps;
  if (a->cost_bps != b->cost_bps) return a->cost_bps < b->cost_bps;
  if (a->confidence != b->confidence) return a->confidence > b->confidence;
  if (a->broker_id != b->broker_id) return a->broker_id < b->broker_id;
  if (a->instrument_a != b->instrument_a)
    return a->instrument_a < b->instrument_a;
  if (a->instrument_b != b->instrument_b)
    return a->instrument_b < b->instrument_b;
  unsigned fa = frame_index_value(a->timeframe_minutes);
  unsigned fb = frame_index_value(b->timeframe_minutes);
  if (fa != fb) return fa < fb;
  if (a->family != b->family) return a->family < b->family;
  if (a->variant_mask != b->variant_mask)
    return a->variant_mask < b->variant_mask;
  if (a->polarity != b->polarity) return a->polarity < b->polarity;
  if (a->strategy_id.part0 != b->strategy_id.part0)
    return a->strategy_id.part0 < b->strategy_id.part0;
  if (a->strategy_id.part1 != b->strategy_id.part1)
    return a->strategy_id.part1 < b->strategy_id.part1;
  if (a->evidence_id != b->evidence_id) return a->evidence_id < b->evidence_id;
  return a_index < b_index;
}

static void sort_rank_indices(size_t *indices, size_t count,
                              const tb_strategy_assessment *assessments) {
  for (size_t i = 1; i < count; i++) {
    size_t value = indices[i];
    size_t j = i;
    while (j > 0 && rank_before(&assessments[value],
                                &assessments[indices[j - 1u]],
                                value, indices[j - 1u])) {
      indices[j] = indices[j - 1u];
      j--;
    }
    indices[j] = value;
  }
}

static int describe_candidate(const tb_strategy_candidate *candidate,
                              tb_strategy_assessment *assessment) {
  if (candidate->scope == TB_SP_SCOPE_SINGLE) {
    if (!tb_so_validate(&candidate->single)) return 0;
    const tb_strategy *s = &candidate->single;
    assessment->broker_id = s->broker_id;
    assessment->instrument_a = s->instrument_id;
    assessment->instrument_b = 0u;
    assessment->timeframe_minutes = s->timeframe_minutes;
    assessment->family = s->family;
    assessment->variant_mask = s->variant_mask;
    assessment->polarity = s->polarity;
    assessment->valid_from = s->valid_from;
    assessment->valid_until = s->valid_until;
    assessment->evidence_id = s->evidence_id;
    return tb_so_identity(s, &assessment->strategy_id);
  }
  if (candidate->scope == TB_SP_SCOPE_CROSS) {
    if (!tb_so_cross_validate(&candidate->cross)) return 0;
    const tb_cross_strategy *s = &candidate->cross;
    assessment->broker_id = s->broker_id;
    assessment->instrument_a = s->instrument_a;
    assessment->instrument_b = s->instrument_b;
    assessment->timeframe_minutes = s->timeframe_minutes;
    assessment->family = s->family;
    assessment->variant_mask = s->variant_mask;
    assessment->polarity = s->polarity;
    assessment->valid_from = s->valid_from;
    assessment->valid_until = s->valid_until;
    assessment->evidence_id = s->evidence_id;
    return tb_so_cross_identity(s, &assessment->strategy_id);
  }
  return 0;
}

static int candidate_active(const tb_strategy_candidate *candidate,
                            uint64_t asof) {
  if (candidate->scope == TB_SP_SCOPE_SINGLE)
    return tb_so_active(&candidate->single, asof);
  if (candidate->scope == TB_SP_SCOPE_CROSS)
    return tb_so_cross_active(&candidate->cross, asof);
  return 0;
}

int tb_sp_evaluate(const tb_strategy_candidate *candidates, size_t n,
                   const tb_strategy_policy *policy,
                   tb_strategy_evaluation *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!tb_sp_policy_valid(policy) || n > TB_SP_MAX_CANDIDATES ||
      (n && !candidates)) return 0;
  if (n && overlaps_memory(candidates, n * sizeof *candidates,
                           out, sizeof *out)) return 0;
  if (!n) return 1;

  out->candidate_count = n;
  unsigned char comparable[TB_SP_MAX_CANDIDATES] = {0};
  unsigned available = 0;

  for (size_t i = 0; i < n; i++) {
    const tb_strategy_candidate *c = &candidates[i];
    tb_strategy_assessment *a = &out->candidate[i];
    a->scope = c->scope;
    a->duplicate_of = UINT_MAX;
    a->observed_at = c->observed_at;
    a->expected_net_bps = isfinite(c->expected_net_bps) ? c->expected_net_bps : 0.0;
    a->uncertainty_bps = isfinite(c->uncertainty_bps) ? c->uncertainty_bps : 0.0;
    a->cost_bps = isfinite(c->cost_bps) ? c->cost_bps : 0.0;
    a->confidence = isfinite(c->confidence) ? c->confidence : 0.0;

    int described = describe_candidate(c, a);
    if (!described) {
      a->reason |= TB_SP_REASON_INVALID;
      continue;
    }
    unsigned active = candidate_active(c, policy->asof);
    if (active) available = 1;
    else a->reason |= TB_SP_REASON_INACTIVE;

    if (!economics_ok(c->expected_net_bps, c->uncertainty_bps, c->cost_bps,
                      c->confidence, c->evidence_flags)) {
      a->reason |= TB_SP_REASON_INVALID;
      continue;
    }
    double lower = c->expected_net_bps - policy->critical_z * c->uncertainty_bps;
    if (!isfinite(lower)) {
      a->reason |= TB_SP_REASON_INVALID;
      continue;
    }
    a->lower_bound_bps = lower;

    if (!c->observed_at || c->observed_at < a->valid_from ||
        c->observed_at > policy->asof) a->reason |= TB_SP_REASON_CAUSALITY;
    if (a->polarity == 0) a->reason |= TB_SP_REASON_NEUTRAL;
    if (c->expected_net_bps < policy->min_expected_net_bps ||
        !(lower > 0.0)) a->reason |= TB_SP_REASON_LOW_ECONOMICS;
    if (c->confidence < policy->min_confidence)
      a->reason |= TB_SP_REASON_LOW_CONFIDENCE;
    if (c->uncertainty_bps > policy->max_uncertainty_bps)
      a->reason |= TB_SP_REASON_HIGH_UNCERTAINTY;
    if (c->evidence_flags & TB_SP_EVIDENCE_CONTRADICTION)
      a->reason |= TB_SP_REASON_CONTRADICTION;
    if (c->evidence_flags & TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN)
      a->reason |= TB_SP_REASON_CONTRADICTION_UNKNOWN;

    a->eligible = a->reason == TB_SP_REASON_NONE ? 1u : 0u;
    if (!(a->reason & (TB_SP_REASON_INVALID | TB_SP_REASON_INACTIVE |
                       TB_SP_REASON_CAUSALITY))) comparable[i] = 1;
  }
  out->available = available;

  /* Deterministic equivalence/deduplication across comparable candidates. */
  size_t dedup_indices[TB_SP_MAX_CANDIDATES];
  size_t dedup_count = 0;
  for (size_t i = 0; i < n; i++)
    if (comparable[i]) dedup_indices[dedup_count++] = i;
  sort_dedup_indices(dedup_indices, dedup_count, out->candidate);
  size_t representatives[TB_SP_MAX_CANDIDATES];
  size_t rep_count = 0;
  for (size_t k = 0; k < dedup_count; k++) {
    size_t index = dedup_indices[k];
    int duplicate = 0;
    for (size_t r = 0; r < rep_count; r++) {
      if (equivalent_candidates(candidates, index, representatives[r],
                                policy->parameter_tolerance)) {
        duplicate = 1;
        out->candidate[index].duplicate_of =
          (unsigned)representatives[r];
        out->candidate[index].reason |= TB_SP_REASON_DUPLICATE;
        out->candidate[index].eligible = 0u;
        break;
      }
    }
    if (!duplicate) representatives[rep_count++] = index;
  }

  /* Build deterministic group keys from unique locally eligible candidates. */
  group_key keys[TB_SP_MAX_GROUPS];
  size_t group_count = 0;
  for (size_t i = 0; i < n; i++) {
    if (!out->candidate[i].eligible) continue;
    group_key key = {
      .scope = out->candidate[i].scope,
      .broker_id = out->candidate[i].broker_id,
      .instrument_a = out->candidate[i].instrument_a,
      .instrument_b = out->candidate[i].instrument_b
    };
    if (find_group(keys, group_count, &key) >= 0) continue;
    if (group_count >= TB_SP_MAX_GROUPS) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    keys[group_count++] = key;
  }
  sort_group_keys(keys, group_count);
  out->group_count = group_count;
  for (size_t g = 0; g < group_count; g++) {
    out->group[g] = (tb_strategy_group){
      .scope = keys[g].scope,
      .broker_id = keys[g].broker_id,
      .instrument_a = keys[g].instrument_a,
      .instrument_b = keys[g].instrument_b,
      .best_candidate = SIZE_MAX
    };
  }

  for (size_t i = 0; i < n; i++) {
    if (!out->candidate[i].eligible) continue;
    group_key key = {
      .scope = out->candidate[i].scope,
      .broker_id = out->candidate[i].broker_id,
      .instrument_a = out->candidate[i].instrument_a,
      .instrument_b = out->candidate[i].instrument_b
    };
    int g = find_group(keys, group_count, &key);
    if (g < 0) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    tb_strategy_group *group = &out->group[g];
    unsigned frame = frame_index_value(out->candidate[i].timeframe_minutes);
    if (frame >= 6u) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    unsigned bit = 1u << frame;
    if (out->candidate[i].polarity > 0) {
      if (group->bear_mask & bit) group->conflict_mask |= bit;
      group->bull_mask |= bit;
    } else {
      if (group->bull_mask & bit) group->conflict_mask |= bit;
      group->bear_mask |= bit;
    }
    group->locally_eligible++;
  }

  unsigned anchor_bit = 1u <<
    frame_index_value(policy->anchor_timeframe_minutes);
  for (size_t g = 0; g < group_count; g++) {
    tb_strategy_group *group = &out->group[g];
    unsigned clean_bull = group->bull_mask & ~group->conflict_mask;
    unsigned clean_bear = group->bear_mask & ~group->conflict_mask;
    group->cross_timeframe_conflict =
      (clean_bull != 0u && clean_bear != 0u) ? 1u : 0u;
    if (group->conflict_mask & anchor_bit) group->anchor_polarity = 0;
    else if (group->bull_mask & anchor_bit) group->anchor_polarity = 1;
    else if (group->bear_mask & anchor_bit) group->anchor_polarity = -1;
    else group->anchor_polarity = 0;
    group->aligned = group->anchor_polarity != 0 &&
                     group->conflict_mask == 0u &&
                     !group->cross_timeframe_conflict;
    if (group->anchor_polarity != 0) {
      group->aligned_frames = popcount6(group->anchor_polarity > 0 ?
                                         clean_bull : clean_bear);
      group->opposite_frames = popcount6(group->anchor_polarity > 0 ?
                                          clean_bear : clean_bull);
    }
  }

  /* Apply cross-timeframe contradiction and anchor-alignment policy. */
  for (size_t i = 0; i < n; i++) {
    if (!out->candidate[i].eligible) continue;
    group_key key = {
      .scope = out->candidate[i].scope,
      .broker_id = out->candidate[i].broker_id,
      .instrument_a = out->candidate[i].instrument_a,
      .instrument_b = out->candidate[i].instrument_b
    };
    int g = find_group(keys, group_count, &key);
    if (g < 0) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    tb_strategy_group *group = &out->group[g];
    unsigned frame = frame_index_value(out->candidate[i].timeframe_minutes);
    unsigned bit = 1u << frame;
    unsigned extra = 0;
    if ((group->conflict_mask & bit) || group->cross_timeframe_conflict)
      extra |= TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT;
    if (!extra && policy->require_anchor_alignment) {
      if (group->anchor_polarity == 0) {
        if ((group->bull_mask | group->bear_mask | group->conflict_mask) &
            anchor_bit) extra |= TB_SP_REASON_ANCHOR_CONFLICT;
        else extra |= TB_SP_REASON_ANCHOR_MISSING;
      } else if (out->candidate[i].polarity != group->anchor_polarity) {
        extra |= TB_SP_REASON_ANCHOR_CONFLICT;
      } else if (!group->aligned) {
        extra |= TB_SP_REASON_ANCHOR_CONFLICT;
      }
    }
    if (extra) {
      out->candidate[i].eligible = 0u;
      out->candidate[i].reason |= extra;
    } else {
      group->finally_eligible++;
    }
  }

  /* Final economic ranking. */
  size_t rank_indices[TB_SP_MAX_CANDIDATES];
  size_t rank_count = 0;
  for (size_t i = 0; i < n; i++)
    if (out->candidate[i].eligible) rank_indices[rank_count++] = i;
  sort_rank_indices(rank_indices, rank_count, out->candidate);
  out->ranked_count = rank_count;
  for (size_t k = 0; k < rank_count; k++) {
    size_t index = rank_indices[k];
    out->ranked_index[k] = index;
    out->candidate[index].rank = (unsigned)(k + 1u);
  }

  for (size_t k = 0; k < rank_count; k++) {
    size_t index = rank_indices[k];
    const tb_strategy_assessment *a = &out->candidate[index];
    group_key key = {
      .scope = a->scope,
      .broker_id = a->broker_id,
      .instrument_a = a->instrument_a,
      .instrument_b = a->instrument_b
    };
    int g = find_group(keys, group_count, &key);
    if (g < 0) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    if (out->group[g].best_candidate == SIZE_MAX) {
      out->group[g].best_candidate = index;
      out->reference[g] = (tb_strategy_reference){
        .available = 1u,
        .scope = a->scope,
        .family = a->family,
        .variant_mask = a->variant_mask,
        .timeframe_minutes = a->timeframe_minutes,
        .polarity = a->polarity,
        .broker_id = a->broker_id,
        .instrument_a = a->instrument_a,
        .instrument_b = a->instrument_b,
        .asof = policy->asof,
        .valid_from = a->valid_from,
        .valid_until = a->valid_until,
        .evidence_id = a->evidence_id,
        .strategy_id = a->strategy_id,
        .expected_net_bps = a->expected_net_bps,
        .uncertainty_bps = a->uncertainty_bps,
        .cost_bps = a->cost_bps,
        .lower_bound_bps = a->lower_bound_bps,
        .confidence = a->confidence
      };
    }
  }
  return 1;
}

int tb_sp_orchestrator_support(const tb_strategy_evaluation *evaluation,
                               uint64_t broker_id, uint64_t instrument_id,
                               int action, unsigned *group_index,
                               tb_strategy_reference *out) {
  if (group_index) *group_index = UINT_MAX;
  if (out) memset(out, 0, sizeof *out);
  if (!evaluation || !broker_id || !instrument_id ||
      (action != 1 && action != -1)) return 0;
  int best = -1;
  for (size_t g = 0; g < evaluation->group_count; g++) {
    const tb_strategy_reference *reference = &evaluation->reference[g];
    if (!reference->available || reference->scope != TB_SP_SCOPE_SINGLE ||
        reference->broker_id != broker_id ||
        reference->instrument_a != instrument_id ||
        reference->polarity != action) continue;
    if (best < 0 ||
        reference->lower_bound_bps >
        evaluation->reference[best].lower_bound_bps) best = (int)g;
  }
  if (best < 0) return 0;
  if (group_index) *group_index = (unsigned)best;
  if (out) *out = evaluation->reference[best];
  return 1;
}
