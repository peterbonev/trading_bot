#ifndef TB_STRATEGY_ONTOLOGY_H
#define TB_STRATEGY_ONTOLOGY_H

#include <stddef.h>
#include <stdint.h>

#include "trading_bot/cross_instrument.h"
#include "trading_bot/elliott_wave.h"
#include "trading_bot/strategy_geometry.h"

/* M02.7 canonical strategy identity, validity and deterministic deduplication.
 * Descriptors carry no order, sizing or execution authority. */
#define TB_STRATEGY_ONTOLOGY_ABI 1u
#define TB_SO_MAX_PARAMS 8u
#define TB_SO_DEDUP_MAX 128u

enum tb_strategy_family {
  TB_SF_NONE = 0,
  TB_SF_FIBONACCI = 1,
  TB_SF_HARMONIC = 2,
  TB_SF_ELLIOTT = 3,
  TB_SF_MA = 4,
  TB_SF_MACD = 5,
  TB_SF_RSI = 6,
  TB_SF_MOMENTUM = 7,
  TB_SF_BOLLINGER = 8,
  TB_SF_ATR_EWMA = 9,
  TB_SF_TREND = 10,
  TB_SF_REVERSAL = 11,
  TB_SF_BREAKOUT = 12,
  TB_SF_MEAN_REVERSION = 13,
  TB_SF_CORRELATION = 14,
  TB_SF_COINTEGRATION = 15
};

#define TB_SO_FIB_RETRACEMENT 1u
#define TB_SO_FIB_EXTENSION 2u
#define TB_SO_ELLIOTT_IMPULSE 1u
#define TB_SO_HARMONIC_ALL ((1u << TB_HARMONIC_PATTERNS) - 1u)

/* M02.11 ontology extensions. Volatility-normalized single-instrument
 * descriptors use family ATR_EWMA and one regime variant bit. Cross-instrument
 * descriptors preserve both independent instrument identities and exact
 * partner identities in their own canonical 128-bit dedup tag. */
#define TB_STRATEGY_CROSS_ABI 1u
#define TB_SO_CROSS_DOMAIN 2u
#define TB_SO_CROSS_MAX_PARAMS 6u
#define TB_SO_VOL_LOW 1u
#define TB_SO_VOL_NORMAL 2u
#define TB_SO_VOL_HIGH 4u
#define TB_SO_CORR_RELATION 1u
#define TB_SO_COINT_MEAN_REVERSION 1u
#define TB_SO_CROSS_RATIO 1u

/* A scale-free strategy description bound to one broker, instrument and
 * timeframe. Valid interval is [valid_from, valid_until) in the caller's
 * native time unit. Unused parameter slots must be +0.0; used values remain
 * in the caller's declared canonical order for that family/variant. */
typedef struct {
  uint64_t broker_id;
  uint64_t instrument_id;
  unsigned family;
  unsigned variant_mask;
  unsigned timeframe_minutes;
  int polarity;                 /* -1 short/low, 0 neutral, +1 long/high */
  unsigned parameter_count;
  double parameter[TB_SO_MAX_PARAMS];
  uint64_t valid_from;
  uint64_t valid_until;
  uint64_t evidence_id;         /* non-zero provenance reference, not identity */
} tb_strategy;

/* Deterministic non-cryptographic 128-bit dedup tag; never an authorization. */
typedef struct {
  uint64_t part0;
  uint64_t part1;
} tb_strategy_id;

/* Paired cross-instrument strategy descriptor. Both instruments are part of
 * identity and equivalence; parameters are dimensionless strategy values.
 * Unused parameter slots must be +0.0. Descriptors carry no order authority. */
typedef struct {
  uint64_t broker_id;
  uint64_t instrument_a;
  uint64_t instrument_b;
  unsigned family; /* CORRELATION, COINTEGRATION or ATR_EWMA cross ratio */
  unsigned variant_mask; /* TB_SO_CORR_RELATION/COINT_MEAN_REVERSION/CROSS_RATIO */
  unsigned timeframe_minutes;
  int polarity; /* -1 short/low, 0 neutral, +1 long/high */
  unsigned parameter_count; /* exact 3, 5 or 4 respectively */
  double parameter[TB_SO_CROSS_MAX_PARAMS];
  uint64_t valid_from;
  uint64_t valid_until;
  uint64_t evidence_id;
} tb_cross_strategy;

const char *tb_so_family_name(unsigned family);
/* Returns 0..5 for M1/M5/M15/M30/H1/H4, or UINT_MAX for an unsupported value. */
unsigned tb_so_frame_index(unsigned timeframe_minutes);

int tb_so_validate(const tb_strategy *strategy);
int tb_so_active(const tb_strategy *strategy, uint64_t asof);
int tb_so_intersects(const tb_strategy *a, const tb_strategy *b);
/* Mathematical equivalence ignores provenance and absolute validity dates.
 * Both descriptors must be valid; tolerance is in [0,.25]. */
int tb_so_equivalent(const tb_strategy *a, const tb_strategy *b,
                     double parameter_tolerance);
/* Identity excludes evidence_id and validity dates, canonicalizes -0.0 and
 * includes ABI version, broker, instrument, timeframe, family, variant,
 * polarity and every declared parameter value. */
int tb_so_identity(const tb_strategy *strategy, tb_strategy_id *out);

/* Deduplicate strategies active at asof. Input order is deterministic and the
 * first representative of each equivalence class is retained; comparisons
 * use retained representatives so tolerance grouping is deterministic. At
 * most TB_SO_DEDUP_MAX inputs are accepted. All inputs
 * must be valid and active; an inactive/invalid input fails the call. Output
 * may not alias input. On capacity failure returns 0, writes required and
 * leaves out unchanged. */
int tb_so_deduplicate(const tb_strategy *strategies, size_t n, uint64_t asof,
                      double parameter_tolerance, tb_strategy *out, size_t cap,
                      size_t *required);

/* Constructors preserve the existing M02.4/M02.6 geometry and M02.5 Elliott
 * ratios without recomputing them. */
int tb_so_from_fib(const tb_fib_level *level, uint64_t broker_id,
                   uint64_t instrument_id, uint64_t timeframe_minutes,
                   uint64_t evidence_id, tb_strategy *out);
int tb_so_from_harmonic(const tb_harmonic_match *match, uint64_t broker_id,
                        uint64_t instrument_id, uint64_t timeframe_minutes,
                        uint64_t evidence_id, tb_strategy *out);
int tb_so_from_elliott(const tb_elliott_match *match, uint64_t broker_id,
                       uint64_t instrument_id, uint64_t timeframe_minutes,
                       uint64_t evidence_id, tb_strategy *out);

/* Construct an ATR_EWMA volatility-normalized descriptor from M02.9. The
 * pattern regime selects TB_SO_VOL_LOW/NORMAL/HIGH and the 1..8 dimensionless
 * features fill the ordered parameter slots. Caller supplies polarity. */
int tb_so_from_volatility(const tb_vol_normalized_pattern *pattern,
                          uint64_t broker_id, uint64_t instrument_id,
                          uint64_t timeframe_minutes, int polarity,
                          uint64_t evidence_id, tb_strategy *out);

/* Cross-instrument descriptor validation, activity, equivalence, identity and
 * deterministic first-representative deduplication. Equivalence ignores
 * evidence_id and absolute validity dates while comparing both instruments,
 * family, variant, timeframe, polarity, parameter count and parameters within
 * tolerance in [0,.25]. */
int tb_so_cross_validate(const tb_cross_strategy *strategy);
int tb_so_cross_active(const tb_cross_strategy *strategy, uint64_t asof);
int tb_so_cross_equivalent(const tb_cross_strategy *a,
                           const tb_cross_strategy *b,
                           double parameter_tolerance);
int tb_so_cross_identity(const tb_cross_strategy *strategy,
                         tb_strategy_id *out);
int tb_so_cross_deduplicate(const tb_cross_strategy *strategies, size_t n,
                            uint64_t asof, double parameter_tolerance,
                            tb_cross_strategy *out, size_t cap,
                            size_t *required);

/* Construct canonical paired descriptors from M02.10 evidence. Correlation
 * requires an available correlation result and stores
 * [correlation, interval_low, interval_high]. Cointegration requires an
 * available cointegrated policy with mean-reversion evidence and stores
 * [beta, spread_z, r2, adf_residual, mean_reversion_z]. Cross ratio requires
 * available divergence and momentum and stores
 * [log_normalized_price_ratio, ratio_sd, volatility_scaled_divergence,
 * relative_momentum]. Each rejects missing/contradictory prerequisites without
 * granting order authority. */
int tb_so_cross_from_correlation(const tb_cross_result *result,
                                 uint64_t evidence_id,
                                 tb_cross_strategy *out);
int tb_so_cross_from_cointegration(const tb_cross_result *result,
                                   uint64_t evidence_id,
                                   tb_cross_strategy *out);
int tb_so_cross_from_ratio(const tb_cross_result *result,
                           uint64_t evidence_id,
                           tb_cross_strategy *out);

#endif
