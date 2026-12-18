#include "trading_bot/strategy_ontology.h"

#include <assert.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static tb_strategy fib_strategy(uint64_t broker, uint64_t instrument,
                                uint64_t evidence, uint64_t until) {
  tb_swing_point origin = {100., 100}, terminus = {120., 200};
  tb_fib_level level;
  assert(tb_fib_retracement(&origin, &terminus, .618, until, &level));
  tb_strategy out;
  assert(tb_so_from_fib(&level, broker, instrument, 15, evidence, &out));
  return out;
}

static tb_strategy harmonic_strategy(uint64_t broker, uint64_t instrument,
                                     unsigned timeframe, uint64_t evidence,
                                     uint64_t until, double delta) {
  const double prices[5] = {200., 300., 238.2, 287.64, 221.4};
  tb_swing_point points[5];
  for (unsigned i = 0; i < 5; i++) points[i] = (tb_swing_point){prices[i], 1000u + i * 10u};
  tb_harmonic_match match;
  assert(tb_harmonic_evaluate(points, .01, until, &match));
  match.ratio[0] += delta;
  tb_strategy out;
  assert(tb_so_from_harmonic(&match, broker, instrument, timeframe, evidence, &out));
  return out;
}

static tb_strategy elliott_strategy(uint64_t broker, uint64_t instrument,
                                    uint64_t evidence, uint64_t until) {
  const double prices[6] = {200., 210., 208., 224., 220.8, 232.8};
  tb_confirmed_pivot points[6];
  for (unsigned i = 0; i < 6; i++) {
    points[i] = (tb_confirmed_pivot){
      prices[i], 1000u + i * 10u, 1005u + i * 10u, i & 1u ? 1 : -1
    };
  }
  tb_elliott_match match;
  assert(tb_elliott_evaluate(points, 1100, until, &match));
  tb_strategy out;
  assert(tb_so_from_elliott(&match, broker, instrument, 60, evidence, &out));
  return out;
}

static void catalog_and_constructors(void) {
  assert(!tb_so_family_name(TB_SF_NONE));
  assert(!strcmp(tb_so_family_name(TB_SF_FIBONACCI), "fibonacci"));
  assert(!strcmp(tb_so_family_name(TB_SF_HARMONIC), "harmonic"));
  assert(!strcmp(tb_so_family_name(TB_SF_COINTEGRATION), "cointegration"));
  assert(!tb_so_family_name(TB_SF_COINTEGRATION + 1));
  assert(tb_so_frame_index(1) == 0 && tb_so_frame_index(5) == 1);
  assert(tb_so_frame_index(15) == 2 && tb_so_frame_index(30) == 3);
  assert(tb_so_frame_index(60) == 4 && tb_so_frame_index(240) == 5);
  assert(tb_so_frame_index(7) == UINT_MAX);

  tb_strategy fib = fib_strategy(11, 22, 33, 300);
  assert(tb_so_validate(&fib));
  assert(fib.family == TB_SF_FIBONACCI && fib.variant_mask == TB_SO_FIB_RETRACEMENT);
  assert(fib.polarity == 1 && fib.parameter_count == 1);
  assert(fabs(fib.parameter[0] - .618) < 1e-12);
  assert(fib.valid_from == 200 && fib.valid_until == 300);

  tb_strategy harmonic = harmonic_strategy(11, 22, 15, 44, 2000, 0.0);
  assert(tb_so_validate(&harmonic) && harmonic.family == TB_SF_HARMONIC);
  assert(harmonic.variant_mask == TB_HP_GARTLEY && harmonic.parameter_count == 4);

  tb_strategy elliott = elliott_strategy(11, 22, 55, 2000);
  assert(tb_so_validate(&elliott) && elliott.family == TB_SF_ELLIOTT);
  assert(elliott.variant_mask == TB_SO_ELLIOTT_IMPULSE);
  assert(elliott.parameter_count == 4 && elliott.polarity == 1);

  tb_strategy rejected = {0};
  tb_fib_level level = {.level = -1};
  assert(!tb_so_from_fib(&level, 1, 2, 15, 3, &rejected));
  assert(rejected.family == TB_SF_NONE);
  tb_harmonic_match bad_match = {.pattern_mask = 1u << 9, .direction = 1,
                                 .valid_from = 1, .valid_until = 2};
  assert(!tb_so_from_harmonic(&bad_match, 1, 2, 15, 3, &rejected));
  tb_elliott_match bad_wave = {.direction = 0, .valid_from = 1, .valid_until = 2};
  assert(!tb_so_from_elliott(&bad_wave, 1, 2, 60, 3, &rejected));
  assert(!tb_so_from_fib(NULL, 1, 2, 15, 3, &rejected));
  assert(!tb_so_from_harmonic(NULL, 1, 2, 15, 3, &rejected));
  assert(!tb_so_from_elliott(NULL, 1, 2, 60, 3, &rejected));
}

static void validity_and_equivalence(void) {
  tb_strategy a = harmonic_strategy(11, 22, 15, 44, 2000, 0.0);
  assert(tb_so_active(&a, 1040) && tb_so_active(&a, 1999));
  assert(!tb_so_active(&a, 1039) && !tb_so_active(&a, 2000));
  tb_strategy b = a;
  b.valid_from = 1500;
  b.valid_until = 2500;
  b.evidence_id = 999;
  assert(tb_so_intersects(&a, &b));
  b.valid_from = 2000;
  assert(!tb_so_intersects(&a, &b));
  b.valid_until = b.valid_from;
  assert(!tb_so_validate(&b) && !tb_so_intersects(&a, &b));

  tb_strategy duplicate = a;
  duplicate.valid_from = 1100;
  duplicate.valid_until = 2200;
  duplicate.evidence_id = 777;
  tb_strategy_id id_a, id_duplicate, id_changed;
  assert(tb_so_identity(&a, &id_a) && tb_so_identity(&duplicate, &id_duplicate));
  assert(id_a.part0 != 0 && id_a.part1 != 0);
  assert(id_a.part0 == id_duplicate.part0 && id_a.part1 == id_duplicate.part1);
  assert(tb_so_equivalent(&a, &duplicate, 0.0));

  tb_strategy changed = duplicate;
  changed.broker_id++;
  assert(!tb_so_equivalent(&a, &changed, .25));
  assert(tb_so_identity(&changed, &id_changed));
  assert(id_changed.part0 != id_a.part0 || id_changed.part1 != id_a.part1);
  changed = duplicate;
  changed.instrument_id++;
  assert(!tb_so_equivalent(&a, &changed, .25));
  changed = duplicate;
  changed.timeframe_minutes = 30;
  assert(!tb_so_equivalent(&a, &changed, .25));
  changed = duplicate;
  changed.polarity = -1;
  assert(!tb_so_equivalent(&a, &changed, .25));
  changed = duplicate;
  changed.parameter[0] += .001;
  assert(!tb_so_equivalent(&a, &changed, 0.0));
  assert(tb_so_equivalent(&a, &changed, .01));
  assert(!tb_so_equivalent(&a, &duplicate, -.01));
  assert(!tb_so_equivalent(&a, &duplicate, .251));
  assert(!tb_so_equivalent(&a, &duplicate, NAN));

  tb_strategy zero_a = a, zero_b = a;
  zero_a.family = zero_b.family = TB_SF_MA;
  zero_a.variant_mask = zero_b.variant_mask = 0;
  zero_a.polarity = zero_b.polarity = 0;
  zero_a.parameter_count = zero_b.parameter_count = 1;
  memset(zero_a.parameter, 0, sizeof zero_a.parameter);
  memset(zero_b.parameter, 0, sizeof zero_b.parameter);
  zero_a.parameter[0] = 0.0;
  zero_b.parameter[0] = -0.0;
  assert(tb_so_validate(&zero_a) && tb_so_validate(&zero_b));
  tb_strategy_id zero_id_a, zero_id_b;
  assert(tb_so_identity(&zero_a, &zero_id_a) && tb_so_identity(&zero_b, &zero_id_b));
  assert(zero_id_a.part0 == zero_id_b.part0 && zero_id_a.part1 == zero_id_b.part1);
  assert(tb_so_equivalent(&zero_a, &zero_b, 0.0));
  assert(!tb_so_identity(NULL, &zero_id_a) && !tb_so_identity(&zero_a, NULL));
}

static void validation_rejections(void) {
  tb_strategy base = fib_strategy(1, 2, 3, 500);
  tb_strategy bad = base;
  bad.broker_id = 0; assert(!tb_so_validate(&bad)); bad = base;
  bad.instrument_id = 0; assert(!tb_so_validate(&bad)); bad = base;
  bad.evidence_id = 0; assert(!tb_so_validate(&bad)); bad = base;
  bad.family = TB_SF_NONE; assert(!tb_so_validate(&bad)); bad = base;
  bad.family = TB_SF_COINTEGRATION + 1; assert(!tb_so_validate(&bad)); bad = base;
  bad.timeframe_minutes = 7; assert(!tb_so_validate(&bad)); bad = base;
  bad.polarity = 2; assert(!tb_so_validate(&bad)); bad = base;
  bad.valid_from = 0; assert(!tb_so_validate(&bad)); bad = base;
  bad.valid_until = bad.valid_from; assert(!tb_so_validate(&bad)); bad = base;
  bad.parameter_count = TB_SO_MAX_PARAMS + 1; assert(!tb_so_validate(&bad)); bad = base;
  bad.parameter[0] = NAN; assert(!tb_so_validate(&bad)); bad = base;
  bad.parameter[1] = .25; assert(!tb_so_validate(&bad)); bad = base;
  bad.variant_mask = TB_SO_FIB_RETRACEMENT | TB_SO_FIB_EXTENSION;
  assert(!tb_so_validate(&bad)); bad = base;
  bad.family = TB_SF_HARMONIC; bad.variant_mask = 0;
  assert(!tb_so_validate(&bad)); bad = base;
  bad.family = TB_SF_HARMONIC; bad.variant_mask = 1u << 9;
  assert(!tb_so_validate(&bad)); bad = base;
  bad.family = TB_SF_HARMONIC; bad.variant_mask = 1; bad.polarity = 0;
  assert(!tb_so_validate(&bad)); bad = base;
  bad.family = TB_SF_ELLIOTT; bad.variant_mask = 0;
  assert(!tb_so_validate(&bad));
  assert(!tb_so_validate(NULL));
}

static void deduplication_contracts(void) {
  tb_strategy input[7];
  input[0] = fib_strategy(11, 22, 100, 2000);
  input[1] = fib_strategy(11, 22, 101, 1800);
  input[1].valid_from = 300;
  input[2] = harmonic_strategy(11, 22, 15, 102, 2000, 0.0);
  input[3] = harmonic_strategy(11, 22, 15, 103, 1800, .001);
  input[3].valid_from = 1100;
  input[4] = harmonic_strategy(11, 22, 30, 104, 2000, 0.0);
  input[5] = elliott_strategy(11, 22, 105, 2000);
  input[6] = fib_strategy(11, 23, 106, 2000);
  for (unsigned i = 0; i < 7; i++) assert(tb_so_active(&input[i], 1150));

  tb_strategy out[7];
  memset(out, 0x5a, sizeof out);
  tb_strategy preserve[7];
  memcpy(preserve, out, sizeof out);
  size_t required = 99;
  assert(!tb_so_deduplicate(input, 7, 1150, .01, out, 4, &required));
  assert(required == 5 && !memcmp(out, preserve, sizeof out));
  assert(tb_so_deduplicate(input, 7, 1150, .01, out, 7, &required));
  assert(required == 5);
  assert(out[0].evidence_id == 100 && out[1].evidence_id == 102);
  assert(out[2].evidence_id == 104 && out[3].evidence_id == 105);
  assert(out[4].evidence_id == 106);
  for (size_t i = 0; i < required; i++) {
    for (size_t j = i + 1; j < required; j++) {
      assert(!tb_so_equivalent(&out[i], &out[j], .01));
    }
  }

  /* Non-transitive tolerance chains compare against retained representatives. */
  tb_strategy chain[3];
  chain[0] = fib_strategy(11, 22, 200, 2000);
  chain[0].parameter[0] = .500;
  chain[1] = chain[0];
  chain[1].parameter[0] = .505;
  chain[2] = chain[0];
  chain[2].parameter[0] = .511;
  tb_strategy chain_out[3];
  assert(tb_so_deduplicate(chain, 3, 1150, .01, chain_out, 3, &required));
  assert(required == 2);
  assert(fabs(chain_out[0].parameter[0] - .500) < 1e-12);
  assert(fabs(chain_out[1].parameter[0] - .511) < 1e-12);

  assert(!tb_so_deduplicate(input, 7, 1150, .01, input, 7, &required));
  assert(!tb_so_deduplicate(input, 7, 2500, .01, out, 7, &required));
  tb_strategy invalid = input[0];
  invalid.parameter[0] = NAN;
  input[6] = invalid;
  assert(!tb_so_deduplicate(input, 7, 1150, .01, out, 7, &required));
  assert(!tb_so_deduplicate(input, 7, 1150, -.01, out, 7, &required));
  assert(!tb_so_deduplicate(input, 7, 1150, .01, out, 7, NULL));
  assert(!tb_so_deduplicate(input, TB_SO_DEDUP_MAX + 1, 1150, .01, out, 7, &required));
  required = 99;
  assert(tb_so_deduplicate(NULL, 0, 1150, .01, NULL, 0, &required) && required == 0);
}

int main(void) {
  catalog_and_constructors();
  validity_and_equivalence();
  validation_rejections();
  deduplication_contracts();
  puts("M02.7 strategy ontology PASS: stable families, constructors, validity, equivalence, identity and deterministic dedup");
  return 0;
}
