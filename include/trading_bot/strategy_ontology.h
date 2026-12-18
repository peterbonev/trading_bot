#ifndef TB_STRATEGY_ONTOLOGY_H
#define TB_STRATEGY_ONTOLOGY_H

#include <stddef.h>
#include <stdint.h>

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

#endif
