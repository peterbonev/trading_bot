#ifndef TB_STRATEGY_PROPOSAL_H
#define TB_STRATEGY_PROPOSAL_H

#include <stddef.h>
#include <stdint.h>

#include "trading_bot/strategy_ontology.h"

/* M02.11 deterministic strategy proposal evaluation: causal candidate
 * validation, canonical deduplication, cross-timeframe reasoning,
 * contradiction evidence, economic ranking and per-group mathematical
 * reference proposals for the existing single neural orchestrator.
 * Research/evidence only; no order, sizing or execution authority. */
#define TB_STRATEGY_PROPOSAL_ABI 1u
#define TB_SP_MAX_CANDIDATES 64u
#define TB_SP_MAX_GROUPS 16u

enum {
  TB_SP_SCOPE_SINGLE = 1u,
  TB_SP_SCOPE_CROSS = 2u
};

#define TB_SP_EVIDENCE_CONTRADICTION 1u
#define TB_SP_EVIDENCE_CONTRADICTION_UNKNOWN 2u

enum {
  TB_SP_REASON_NONE = 0,
  TB_SP_REASON_INVALID = 1u << 0,
  TB_SP_REASON_INACTIVE = 1u << 1,
  TB_SP_REASON_CAUSALITY = 1u << 2,
  TB_SP_REASON_NEUTRAL = 1u << 3,
  TB_SP_REASON_LOW_ECONOMICS = 1u << 4,
  TB_SP_REASON_LOW_CONFIDENCE = 1u << 5,
  TB_SP_REASON_HIGH_UNCERTAINTY = 1u << 6,
  TB_SP_REASON_CONTRADICTION = 1u << 7,
  TB_SP_REASON_CONTRADICTION_UNKNOWN = 1u << 8,
  TB_SP_REASON_DUPLICATE = 1u << 9,
  TB_SP_REASON_CROSS_TIMEFRAME_CONFLICT = 1u << 10,
  TB_SP_REASON_ANCHOR_MISSING = 1u << 11,
  TB_SP_REASON_ANCHOR_CONFLICT = 1u << 12
};

/* expected_net_bps is the caller's cost-adjusted expectation. cost_bps is
 * recorded for transparency and validated nonnegative but is not subtracted
 * a second time. observed_at must be within [valid_from, asof]. */
typedef struct {
  unsigned scope;
  tb_strategy single;
  tb_cross_strategy cross;
  uint64_t observed_at;
  double expected_net_bps;
  double uncertainty_bps;
  double cost_bps;
  double confidence;
  unsigned evidence_flags;
} tb_strategy_candidate;

/* Caller-locked evaluation policy. economic lower bound is
 * expected_net_bps - critical_z * uncertainty_bps. */
typedef struct {
  uint64_t asof;
  unsigned anchor_timeframe_minutes;
  double parameter_tolerance;
  double critical_z;
  double min_confidence;
  double min_expected_net_bps;
  double max_uncertainty_bps;
  unsigned require_anchor_alignment;
} tb_strategy_policy;

typedef struct {
  unsigned scope;
  tb_strategy_id strategy_id;
  uint64_t broker_id;
  uint64_t instrument_a;
  uint64_t instrument_b; /* 0 for single-instrument strategies */
  unsigned timeframe_minutes;
  unsigned family;
  unsigned variant_mask;
  int polarity;
  uint64_t valid_from;
  uint64_t valid_until;
  uint64_t observed_at;
  uint64_t evidence_id;
  double expected_net_bps;
  double uncertainty_bps;
  double cost_bps;
  double confidence;
  double lower_bound_bps;
  unsigned eligible;
  unsigned reason;
  unsigned duplicate_of; /* input index or UINT_MAX */
  unsigned rank;         /* 1..ranked_count for admitted candidates, else 0 */
} tb_strategy_assessment;

typedef struct {
  unsigned scope;
  uint64_t broker_id;
  uint64_t instrument_a;
  uint64_t instrument_b;
  unsigned bull_mask;
  unsigned bear_mask;
  unsigned conflict_mask;
  int anchor_polarity;
  unsigned aligned;
  unsigned cross_timeframe_conflict;
  unsigned aligned_frames;
  unsigned opposite_frames;
  unsigned locally_eligible;
  unsigned finally_eligible;
  size_t best_candidate; /* input index or SIZE_MAX */
} tb_strategy_group;

/* Per-group top-ranked mathematical reference proposal. This is evidence for
 * the existing single neural orchestrator (and side-path adaptive learner);
 * it contains no entry/SL/TP/quantity and is not an order instruction. */
typedef struct {
  unsigned available;
  unsigned scope;
  unsigned family;
  unsigned variant_mask;
  unsigned timeframe_minutes;
  int polarity;
  uint64_t broker_id;
  uint64_t instrument_a;
  uint64_t instrument_b;
  uint64_t asof;
  uint64_t valid_from;
  uint64_t valid_until;
  uint64_t evidence_id;
  tb_strategy_id strategy_id;
  double expected_net_bps;
  double uncertainty_bps;
  double cost_bps;
  double lower_bound_bps;
  double confidence;
} tb_strategy_reference;

typedef struct {
  unsigned available; /* at least one structurally valid active candidate */
  size_t candidate_count;
  size_t group_count;
  size_t ranked_count;
  size_t ranked_index[TB_SP_MAX_CANDIDATES]; /* input indices by rank */
  tb_strategy_assessment candidate[TB_SP_MAX_CANDIDATES];
  tb_strategy_group group[TB_SP_MAX_GROUPS];
  tb_strategy_reference reference[TB_SP_MAX_GROUPS];
} tb_strategy_evaluation;

int tb_sp_policy_valid(const tb_strategy_policy *policy);

/* Candidate constructors clear output on failure. Single/cross constructors
 * require valid canonical descriptors, finite economics, confidence in [0,1],
 * and only known evidence flag bits. */
int tb_sp_single_candidate(const tb_strategy *strategy, double expected_net_bps,
                           double uncertainty_bps, double cost_bps,
                           double confidence, uint64_t observed_at,
                           unsigned evidence_flags,
                           tb_strategy_candidate *out);
int tb_sp_cross_candidate(const tb_cross_strategy *strategy,
                          double expected_net_bps, double uncertainty_bps,
                          double cost_bps, double confidence,
                          uint64_t observed_at, unsigned evidence_flags,
                          tb_strategy_candidate *out);

/* Bridge constructors from M02.10/M02.9 results. Cross constructors record
 * CONTRADICTION when known and positive, or CONTRADICTION_UNKNOWN when the
 * cross contradiction evidence is unavailable. */
int tb_sp_candidate_from_correlation(const tb_cross_result *result,
                                     uint64_t evidence_id,
                                     double expected_net_bps,
                                     double uncertainty_bps, double cost_bps,
                                     double confidence, uint64_t observed_at,
                                     tb_strategy_candidate *out);
int tb_sp_candidate_from_cointegration(const tb_cross_result *result,
                                       uint64_t evidence_id,
                                       double expected_net_bps,
                                       double uncertainty_bps, double cost_bps,
                                       double confidence, uint64_t observed_at,
                                       tb_strategy_candidate *out);
int tb_sp_candidate_from_ratio(const tb_cross_result *result,
                               uint64_t evidence_id, double expected_net_bps,
                               double uncertainty_bps, double cost_bps,
                               double confidence, uint64_t observed_at,
                               tb_strategy_candidate *out);
int tb_sp_candidate_from_volatility(const tb_vol_normalized_pattern *pattern,
                                    int polarity, uint64_t broker_id,
                                    uint64_t instrument_id,
                                    uint64_t timeframe_minutes,
                                    uint64_t evidence_id,
                                    double expected_net_bps,
                                    double uncertainty_bps, double cost_bps,
                                    double confidence, uint64_t observed_at,
                                    tb_strategy_candidate *out);

/* Evaluate up to TB_SP_MAX_CANDIDATES. Candidates are validated causally,
 * deduplicated deterministically (keeping the stronger equivalent), grouped
 * by scope/broker/instruments for cross-timeframe reasoning, and ranked by
 * lower_bound_bps with deterministic tie-breakers. Invalid policy, aliasing,
 * or more than the group capacity returns 0 with cleared output. Empty input
 * returns 1 with zero counts/available=0. */
int tb_sp_evaluate(const tb_strategy_candidate *candidates, size_t n,
                   const tb_strategy_policy *policy,
                   tb_strategy_evaluation *out);

/* Read-only support query for an existing single orchestrator directional
 * action (+1 long or -1 short). Returns 1 only when a matching active group
 * reference exists with the same polarity and copies the best supporting
 * reference to out when non-NULL. It never creates a proposal or grants
 * execution authority; HOLD/0 returns 0. */
int tb_sp_orchestrator_support(const tb_strategy_evaluation *evaluation,
                               uint64_t broker_id, uint64_t instrument_id,
                               int action, unsigned *group_index,
                               tb_strategy_reference *out);

#endif
