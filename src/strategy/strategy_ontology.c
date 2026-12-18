#include "trading_bot/strategy_ontology.h"

#include <limits.h>
#include <math.h>
#include <string.h>

_Static_assert(TB_STRATEGY_ONTOLOGY_ABI == 1u && TB_SO_MAX_PARAMS == 8u,
               "strategy ontology ABI");
_Static_assert(TB_STRATEGY_CROSS_ABI == 1u && TB_SO_CROSS_MAX_PARAMS == 6u,
               "cross strategy ABI");

static const char *const family_names[] = {
  NULL, "fibonacci", "harmonic", "elliott", "ma", "macd", "rsi", "momentum",
  "bollinger", "atr_ewma", "trend", "reversal", "breakout", "mean_reversion",
  "correlation", "cointegration"
};

const char *tb_so_family_name(unsigned family) {
  if (family == TB_SF_NONE || family > TB_SF_COINTEGRATION) return NULL;
  return family_names[family];
}

unsigned tb_so_frame_index(unsigned timeframe_minutes) {
  switch (timeframe_minutes) {
    case 1: return 0;
    case 5: return 1;
    case 15: return 2;
    case 30: return 3;
    case 60: return 4;
    case 240: return 5;
    default: return UINT_MAX;
  }
}

static int valid_time(const tb_strategy *strategy) {
  return strategy->valid_from > 0 &&
         strategy->valid_from < strategy->valid_until;
}

static int family_variant_ok(const tb_strategy *strategy) {
  switch (strategy->family) {
    case TB_SF_FIBONACCI:
      return strategy->variant_mask == TB_SO_FIB_RETRACEMENT ||
             strategy->variant_mask == TB_SO_FIB_EXTENSION;
    case TB_SF_HARMONIC:
      return strategy->variant_mask != 0 &&
             !(strategy->variant_mask & ~TB_SO_HARMONIC_ALL);
    case TB_SF_ELLIOTT:
      return strategy->variant_mask == TB_SO_ELLIOTT_IMPULSE;
    default:
      return 1;
  }
}

int tb_so_validate(const tb_strategy *strategy) {
  if (!strategy || strategy->family == TB_SF_NONE ||
      strategy->family > TB_SF_COINTEGRATION) return 0;
  if (!strategy->broker_id || !strategy->instrument_id ||
      !strategy->evidence_id) return 0;
  if (tb_so_frame_index(strategy->timeframe_minutes) == UINT_MAX) return 0;
  if (strategy->polarity < -1 || strategy->polarity > 1) return 0;
  if ((strategy->family == TB_SF_HARMONIC ||
       strategy->family == TB_SF_ELLIOTT) && strategy->polarity == 0) return 0;
  if (!family_variant_ok(strategy)) return 0;
  if (strategy->parameter_count > TB_SO_MAX_PARAMS || !valid_time(strategy)) return 0;
  for (unsigned i = 0; i < strategy->parameter_count; i++) {
    if (!isfinite(strategy->parameter[i])) return 0;
  }
  for (unsigned i = strategy->parameter_count; i < TB_SO_MAX_PARAMS; i++) {
    if (strategy->parameter[i] != 0.0) return 0;
  }
  return 1;
}

int tb_so_active(const tb_strategy *strategy, uint64_t asof) {
  return tb_so_validate(strategy) &&
         asof >= strategy->valid_from && asof < strategy->valid_until;
}

int tb_so_intersects(const tb_strategy *a, const tb_strategy *b) {
  if (!tb_so_validate(a) || !tb_so_validate(b)) return 0;
  return a->valid_from < b->valid_until && b->valid_from < a->valid_until;
}

int tb_so_equivalent(const tb_strategy *a, const tb_strategy *b,
                     double parameter_tolerance) {
  if (!tb_so_validate(a) || !tb_so_validate(b) ||
      !isfinite(parameter_tolerance) || parameter_tolerance < 0 ||
      parameter_tolerance > .25) return 0;
  if (a->family != b->family || a->variant_mask != b->variant_mask ||
      a->broker_id != b->broker_id || a->instrument_id != b->instrument_id ||
      a->timeframe_minutes != b->timeframe_minutes ||
      a->polarity != b->polarity ||
      a->parameter_count != b->parameter_count) return 0;
  for (unsigned i = 0; i < a->parameter_count; i++) {
    if (fabs(a->parameter[i] - b->parameter[i]) > parameter_tolerance) return 0;
  }
  return 1;
}

static void put_u64(unsigned char *out, uint64_t value) {
  for (unsigned i = 0; i < 8; i++) out[i] = (unsigned char)(value >> (8 * i));
}

static uint64_t double_bits(double value) {
  if (value == 0.0) return 0u;
  uint64_t bits = 0;
  memcpy(&bits, &value, sizeof bits);
  return bits;
}

static uint64_t fnv1a_forward(const unsigned char *data, size_t n, uint64_t basis) {
  uint64_t hash = basis;
  for (size_t i = 0; i < n; i++) {
    hash ^= data[i];
    hash *= UINT64_C(1099511628211);
  }
  return hash;
}

static uint64_t fnv1a_reverse(const unsigned char *data, size_t n, uint64_t basis) {
  uint64_t hash = basis;
  for (size_t i = n; i > 0; i--) {
    hash ^= data[i - 1];
    hash *= UINT64_C(1099511628211);
  }
  return hash;
}

int tb_so_identity(const tb_strategy *strategy, tb_strategy_id *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!tb_so_validate(strategy)) return 0;
  const uint64_t fields[8] = {
    (uint64_t)TB_STRATEGY_ONTOLOGY_ABI,
    (uint64_t)strategy->family, (uint64_t)strategy->variant_mask,
    strategy->broker_id, strategy->instrument_id,
    (uint64_t)strategy->timeframe_minutes, (uint64_t)(int64_t)strategy->polarity,
    (uint64_t)strategy->parameter_count
  };
  unsigned char canonical[(8u + TB_SO_MAX_PARAMS) * 8u];
  unsigned char *cursor = canonical;
  for (unsigned i = 0; i < 8; i++, cursor += 8) put_u64(cursor, fields[i]);
  for (unsigned i = 0; i < TB_SO_MAX_PARAMS; i++, cursor += 8) {
    put_u64(cursor, i < strategy->parameter_count ? double_bits(strategy->parameter[i]) : 0u);
  }
  out->part0 = fnv1a_forward(canonical, sizeof canonical, UINT64_C(14695981039346656037));
  out->part1 = fnv1a_reverse(canonical, sizeof canonical, UINT64_C(0x9e3779b97f4a7c15));
  return 1;
}

static int overlaps_memory(const void *a, size_t an, const void *b, size_t bn) {
  if (!a || !b || !an || !bn) return 0;
  uintptr_t a0 = (uintptr_t)a, b0 = (uintptr_t)b;
  return a0 < b0 + bn && b0 < a0 + an;
}

int tb_so_deduplicate(const tb_strategy *strategies, size_t n, uint64_t asof,
                      double parameter_tolerance, tb_strategy *out, size_t cap,
                      size_t *required) {
  if (!required) return 0;
  *required = 0;
  if (!isfinite(parameter_tolerance) || parameter_tolerance < 0 ||
      parameter_tolerance > .25) return 0;
  if (!n) return 1;
  if (!strategies || n > TB_SO_DEDUP_MAX) return 0;
  if (out && overlaps_memory(strategies, n * sizeof *strategies,
                             out, cap * sizeof *out)) return 0;
  for (size_t i = 0; i < n; i++) {
    if (!tb_so_active(&strategies[i], asof)) return 0;
  }
  size_t representatives[TB_SO_DEDUP_MAX];
  size_t unique = 0;
  for (size_t i = 0; i < n; i++) {
    int duplicate = 0;
    for (size_t r = 0; r < unique; r++) {
      if (tb_so_equivalent(&strategies[i], &strategies[representatives[r]],
                           parameter_tolerance)) {
        duplicate = 1;
        break;
      }
    }
    if (!duplicate) representatives[unique++] = i;
  }
  *required = unique;
  if (!out || cap < unique) return 0;
  for (size_t r = 0; r < unique; r++) out[r] = strategies[representatives[r]];
  return 1;
}

static int common_inputs(uint64_t broker_id, uint64_t instrument_id,
                         uint64_t timeframe_minutes, uint64_t evidence_id) {
  return broker_id && instrument_id && evidence_id &&
         timeframe_minutes <= UINT_MAX &&
         tb_so_frame_index((unsigned)timeframe_minutes) != UINT_MAX;
}

int tb_so_from_fib(const tb_fib_level *level, uint64_t broker_id,
                   uint64_t instrument_id, uint64_t timeframe_minutes,
                   uint64_t evidence_id, tb_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!level || level->direction < -1 || level->direction > 1 ||
      !level->direction || !isfinite(level->ratio) || !isfinite(level->level) ||
      level->level <= 0 || level->valid_from == 0 ||
      level->valid_from >= level->valid_until ||
      !common_inputs(broker_id, instrument_id, timeframe_minutes, evidence_id)) return 0;
  if ((level->kind == TB_FIB_RETRACEMENT && (level->ratio < 0 || level->ratio > 1)) ||
      (level->kind == TB_FIB_EXTENSION && level->ratio < 1) ||
      (level->kind != TB_FIB_RETRACEMENT && level->kind != TB_FIB_EXTENSION)) return 0;
  out->broker_id = broker_id;
  out->instrument_id = instrument_id;
  out->family = TB_SF_FIBONACCI;
  out->variant_mask = level->kind == TB_FIB_RETRACEMENT ?
                      TB_SO_FIB_RETRACEMENT : TB_SO_FIB_EXTENSION;
  out->timeframe_minutes = (unsigned)timeframe_minutes;
  out->polarity = level->direction;
  out->parameter_count = 1;
  out->parameter[0] = level->ratio;
  out->valid_from = level->valid_from;
  out->valid_until = level->valid_until;
  out->evidence_id = evidence_id;
  return tb_so_validate(out);
}

int tb_so_from_harmonic(const tb_harmonic_match *match, uint64_t broker_id,
                        uint64_t instrument_id, uint64_t timeframe_minutes,
                        uint64_t evidence_id, tb_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!match || !match->pattern_mask ||
      (match->pattern_mask & ~TB_SO_HARMONIC_ALL) ||
      (match->direction != -1 && match->direction != 1) ||
      match->valid_from == 0 || match->valid_from >= match->valid_until ||
      !common_inputs(broker_id, instrument_id, timeframe_minutes, evidence_id)) return 0;
  for (unsigned i = 0; i < 4; i++) {
    if (!isfinite(match->ratio[i]) || match->ratio[i] <= 0) return 0;
  }
  out->broker_id = broker_id;
  out->instrument_id = instrument_id;
  out->family = TB_SF_HARMONIC;
  out->variant_mask = match->pattern_mask;
  out->timeframe_minutes = (unsigned)timeframe_minutes;
  out->polarity = match->direction;
  out->parameter_count = 4;
  for (unsigned i = 0; i < 4; i++) out->parameter[i] = match->ratio[i];
  out->valid_from = match->valid_from;
  out->valid_until = match->valid_until;
  out->evidence_id = evidence_id;
  return tb_so_validate(out);
}

int tb_so_from_elliott(const tb_elliott_match *match, uint64_t broker_id,
                       uint64_t instrument_id, uint64_t timeframe_minutes,
                       uint64_t evidence_id, tb_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!match || (match->direction != -1 && match->direction != 1) ||
      match->valid_from == 0 || match->valid_from >= match->valid_until ||
      !common_inputs(broker_id, instrument_id, timeframe_minutes, evidence_id)) return 0;
  for (unsigned i = 0; i < 4; i++) {
    if (!isfinite(match->ratio[i]) || match->ratio[i] <= 0) return 0;
  }
  out->broker_id = broker_id;
  out->instrument_id = instrument_id;
  out->family = TB_SF_ELLIOTT;
  out->variant_mask = TB_SO_ELLIOTT_IMPULSE;
  out->timeframe_minutes = (unsigned)timeframe_minutes;
  out->polarity = match->direction;
  out->parameter_count = 4;
  for (unsigned i = 0; i < 4; i++) out->parameter[i] = match->ratio[i];
  out->valid_from = match->valid_from;
  out->valid_until = match->valid_until;
  out->evidence_id = evidence_id;
  return tb_so_validate(out);
}

static int sign_of(double value) {
  return (value > 0.0) - (value < 0.0);
}

static int cross_family_ok(const tb_cross_strategy *strategy,
                           unsigned *expected_count) {
  switch (strategy->family) {
    case TB_SF_CORRELATION:
      if (strategy->variant_mask != TB_SO_CORR_RELATION) return 0;
      *expected_count = 3u;
      return 1;
    case TB_SF_COINTEGRATION:
      if (strategy->variant_mask != TB_SO_COINT_MEAN_REVERSION) return 0;
      *expected_count = 5u;
      return 1;
    case TB_SF_ATR_EWMA:
      if (strategy->variant_mask != TB_SO_CROSS_RATIO) return 0;
      *expected_count = 4u;
      return 1;
    default:
      return 0;
  }
}

int tb_so_cross_validate(const tb_cross_strategy *strategy) {
  if (!strategy || !strategy->broker_id || !strategy->instrument_a ||
      !strategy->instrument_b ||
      strategy->instrument_a == strategy->instrument_b ||
      !strategy->evidence_id) return 0;
  if (tb_so_frame_index(strategy->timeframe_minutes) == UINT_MAX) return 0;
  if (strategy->polarity < -1 || strategy->polarity > 1) return 0;
  if (!strategy->valid_from || strategy->valid_from >= strategy->valid_until)
    return 0;
  unsigned expected_count = 0;
  if (!cross_family_ok(strategy, &expected_count) ||
      strategy->parameter_count != expected_count) return 0;
  for (unsigned i = 0; i < strategy->parameter_count; i++) {
    if (!isfinite(strategy->parameter[i])) return 0;
  }
  for (unsigned i = strategy->parameter_count; i < TB_SO_CROSS_MAX_PARAMS; i++) {
    if (strategy->parameter[i] != 0.0) return 0;
  }
  if (strategy->family == TB_SF_CORRELATION) {
    double correlation = strategy->parameter[0];
    double low = strategy->parameter[1];
    double high = strategy->parameter[2];
    if (correlation < -1.0 || correlation > 1.0 || low < -1.0 ||
        low > 1.0 || high < -1.0 || high > 1.0 || low > correlation ||
        correlation > high) return 0;
  } else if (strategy->family == TB_SF_COINTEGRATION) {
    if (strategy->parameter[2] < 0.0 || strategy->parameter[2] > 1.0)
      return 0;
  } else if (!(strategy->parameter[1] > 0.0)) {
    return 0;
  }
  return 1;
}

int tb_so_cross_active(const tb_cross_strategy *strategy, uint64_t asof) {
  return tb_so_cross_validate(strategy) &&
         asof >= strategy->valid_from && asof < strategy->valid_until;
}

int tb_so_cross_equivalent(const tb_cross_strategy *a,
                           const tb_cross_strategy *b,
                           double parameter_tolerance) {
  if (!tb_so_cross_validate(a) || !tb_so_cross_validate(b) ||
      !isfinite(parameter_tolerance) || parameter_tolerance < 0.0 ||
      parameter_tolerance > 0.25) return 0;
  if (a->family != b->family || a->variant_mask != b->variant_mask ||
      a->broker_id != b->broker_id ||
      a->instrument_a != b->instrument_a ||
      a->instrument_b != b->instrument_b ||
      a->timeframe_minutes != b->timeframe_minutes ||
      a->polarity != b->polarity ||
      a->parameter_count != b->parameter_count) return 0;
  for (unsigned i = 0; i < a->parameter_count; i++) {
    if (fabs(a->parameter[i] - b->parameter[i]) > parameter_tolerance)
      return 0;
  }
  return 1;
}

int tb_so_cross_identity(const tb_cross_strategy *strategy,
                         tb_strategy_id *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!tb_so_cross_validate(strategy)) return 0;
  const uint64_t fields[10] = {
    (uint64_t)TB_STRATEGY_CROSS_ABI,
    (uint64_t)TB_SO_CROSS_DOMAIN,
    (uint64_t)strategy->family,
    (uint64_t)strategy->variant_mask,
    strategy->broker_id,
    strategy->instrument_a,
    strategy->instrument_b,
    (uint64_t)strategy->timeframe_minutes,
    (uint64_t)(int64_t)strategy->polarity,
    (uint64_t)strategy->parameter_count
  };
  unsigned char canonical[(10u + TB_SO_CROSS_MAX_PARAMS) * 8u];
  unsigned char *cursor = canonical;
  for (unsigned i = 0; i < 10; i++, cursor += 8) put_u64(cursor, fields[i]);
  for (unsigned i = 0; i < TB_SO_CROSS_MAX_PARAMS; i++, cursor += 8) {
    put_u64(cursor, i < strategy->parameter_count ?
                   double_bits(strategy->parameter[i]) : 0u);
  }
  out->part0 = fnv1a_forward(canonical, sizeof canonical,
                             UINT64_C(14695981039346656037));
  out->part1 = fnv1a_reverse(canonical, sizeof canonical,
                             UINT64_C(0x9e3779b97f4a7c15));
  return 1;
}

int tb_so_cross_deduplicate(const tb_cross_strategy *strategies, size_t n,
                            uint64_t asof, double parameter_tolerance,
                            tb_cross_strategy *out, size_t cap,
                            size_t *required) {
  if (!required) return 0;
  *required = 0;
  if (!isfinite(parameter_tolerance) || parameter_tolerance < 0.0 ||
      parameter_tolerance > 0.25) return 0;
  if (!n) return 1;
  if (!strategies || n > TB_SO_DEDUP_MAX) return 0;
  if (out && overlaps_memory(strategies, n * sizeof *strategies,
                             out, cap * sizeof *out)) return 0;
  for (size_t i = 0; i < n; i++) {
    if (!tb_so_cross_active(&strategies[i], asof)) return 0;
  }
  size_t representatives[TB_SO_DEDUP_MAX];
  size_t unique = 0;
  for (size_t i = 0; i < n; i++) {
    int duplicate = 0;
    for (size_t r = 0; r < unique; r++) {
      if (tb_so_cross_equivalent(&strategies[i],
                                 &strategies[representatives[r]],
                                 parameter_tolerance)) {
        duplicate = 1;
        break;
      }
    }
    if (!duplicate) representatives[unique++] = i;
  }
  *required = unique;
  if (!out || cap < unique) return 0;
  for (size_t r = 0; r < unique; r++) out[r] = strategies[representatives[r]];
  return 1;
}

int tb_so_from_volatility(const tb_vol_normalized_pattern *pattern,
                          uint64_t broker_id, uint64_t instrument_id,
                          uint64_t timeframe_minutes, int polarity,
                          uint64_t evidence_id, tb_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!pattern || !tb_vol_normalized_pattern_validate(pattern) ||
      pattern->feature_count > TB_SO_MAX_PARAMS ||
      polarity < -1 || polarity > 1 ||
      !common_inputs(broker_id, instrument_id, timeframe_minutes, evidence_id))
    return 0;
  unsigned variant = 0;
  if (pattern->regime == TB_VOL_REGIME_LOW) variant = TB_SO_VOL_LOW;
  else if (pattern->regime == TB_VOL_REGIME_NORMAL) variant = TB_SO_VOL_NORMAL;
  else if (pattern->regime == TB_VOL_REGIME_HIGH) variant = TB_SO_VOL_HIGH;
  else return 0;
  out->broker_id = broker_id;
  out->instrument_id = instrument_id;
  out->family = TB_SF_ATR_EWMA;
  out->variant_mask = variant;
  out->timeframe_minutes = (unsigned)timeframe_minutes;
  out->polarity = polarity;
  out->parameter_count = pattern->feature_count;
  for (unsigned i = 0; i < pattern->feature_count; i++)
    out->parameter[i] = pattern->feature[i];
  out->valid_from = pattern->valid_from;
  out->valid_until = pattern->valid_until;
  out->evidence_id = evidence_id;
  if (!tb_so_validate(out)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  return 1;
}

static int cross_result_identity_ok(const tb_cross_result *result,
                                    uint64_t evidence_id) {
  return result && result->available && evidence_id && result->broker_id &&
         result->instrument_a && result->instrument_b &&
         result->instrument_a != result->instrument_b &&
         tb_so_frame_index(result->timeframe_minutes) != UINT_MAX &&
         result->valid_from > 0 && result->valid_from < result->valid_until;
}

int tb_so_cross_from_correlation(const tb_cross_result *result,
                                 uint64_t evidence_id,
                                 tb_cross_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!cross_result_identity_ok(result, evidence_id) ||
      !result->correlation.available ||
      !isfinite(result->correlation.correlation) ||
      !isfinite(result->correlation.interval_low) ||
      !isfinite(result->correlation.interval_high)) return 0;
  out->broker_id = result->broker_id;
  out->instrument_a = result->instrument_a;
  out->instrument_b = result->instrument_b;
  out->family = TB_SF_CORRELATION;
  out->variant_mask = TB_SO_CORR_RELATION;
  out->timeframe_minutes = result->timeframe_minutes;
  out->polarity = sign_of(result->correlation.correlation);
  out->parameter_count = 3u;
  out->parameter[0] = result->correlation.correlation;
  out->parameter[1] = result->correlation.interval_low;
  out->parameter[2] = result->correlation.interval_high;
  out->valid_from = result->valid_from;
  out->valid_until = result->valid_until;
  out->evidence_id = evidence_id;
  if (!tb_so_cross_validate(out)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  return 1;
}

int tb_so_cross_from_cointegration(const tb_cross_result *result,
                                   uint64_t evidence_id,
                                   tb_cross_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!cross_result_identity_ok(result, evidence_id) ||
      !result->cointegration.available ||
      !result->cointegration.cointegrated ||
      !result->mean_reversion_available ||
      !isfinite(result->cointegration.beta) ||
      !isfinite(result->cointegration.spread_z) ||
      !isfinite(result->cointegration.r2) ||
      !isfinite(result->cointegration.adf_residual) ||
      !isfinite(result->mean_reversion_z)) return 0;
  out->broker_id = result->broker_id;
  out->instrument_a = result->instrument_a;
  out->instrument_b = result->instrument_b;
  out->family = TB_SF_COINTEGRATION;
  out->variant_mask = TB_SO_COINT_MEAN_REVERSION;
  out->timeframe_minutes = result->timeframe_minutes;
  out->polarity = sign_of(result->mean_reversion_z);
  out->parameter_count = 5u;
  out->parameter[0] = result->cointegration.beta;
  out->parameter[1] = result->cointegration.spread_z;
  out->parameter[2] = result->cointegration.r2;
  out->parameter[3] = result->cointegration.adf_residual;
  out->parameter[4] = result->mean_reversion_z;
  out->valid_from = result->valid_from;
  out->valid_until = result->valid_until;
  out->evidence_id = evidence_id;
  if (!tb_so_cross_validate(out)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  return 1;
}

int tb_so_cross_from_ratio(const tb_cross_result *result,
                           uint64_t evidence_id,
                           tb_cross_strategy *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!cross_result_identity_ok(result, evidence_id) ||
      !result->divergence_available || !result->momentum_available ||
      !isfinite(result->log_normalized_price_ratio) ||
      !isfinite(result->ratio_sd) || !(result->ratio_sd > 0.0) ||
      !isfinite(result->volatility_scaled_divergence) ||
      !isfinite(result->relative_momentum)) return 0;
  out->broker_id = result->broker_id;
  out->instrument_a = result->instrument_a;
  out->instrument_b = result->instrument_b;
  out->family = TB_SF_ATR_EWMA;
  out->variant_mask = TB_SO_CROSS_RATIO;
  out->timeframe_minutes = result->timeframe_minutes;
  out->polarity = sign_of(result->relative_momentum);
  out->parameter_count = 4u;
  out->parameter[0] = result->log_normalized_price_ratio;
  out->parameter[1] = result->ratio_sd;
  out->parameter[2] = result->volatility_scaled_divergence;
  out->parameter[3] = result->relative_momentum;
  out->valid_from = result->valid_from;
  out->valid_until = result->valid_until;
  out->evidence_id = evidence_id;
  if (!tb_so_cross_validate(out)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  return 1;
}
