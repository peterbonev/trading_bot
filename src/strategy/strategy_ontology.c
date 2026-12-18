#include "trading_bot/strategy_ontology.h"

#include <limits.h>
#include <math.h>
#include <string.h>

_Static_assert(TB_STRATEGY_ONTOLOGY_ABI == 1u && TB_SO_MAX_PARAMS == 8u,
               "strategy ontology ABI");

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
