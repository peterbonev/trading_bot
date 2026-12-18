#include "trading_bot/causal_pivot.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static tb_bar bar(uint64_t at, double high, double low) {
  double mid = (high + low) / 2.0;
  return (tb_bar){at, mid, high, low, mid};
}

static tb_pivot_update push(tb_pivot_state *state, tb_bar value) {
  tb_pivot_update update;
  assert(tb_pivot_push(state, value, value.t, &update));
  return update;
}

static void discovery_contracts(void) {
  tb_pivot_state state;
  assert(!tb_pivot_state_init(NULL, 1));
  assert(!tb_pivot_state_init(&state, 0));
  assert(tb_pivot_state_init(&state, 1));
  assert(state.series_id == 1u && state.pivot_count == 0);

  const double high[5] = {102, 102, 102, 102, 103};
  const double low[5] = {99, 98, 90, 98, 98};
  for (unsigned i = 0; i < 4; i++) {
    tb_pivot_update update = push(&state, bar(i + 1, high[i], low[i]));
    assert(update.flags == 0 && update.pivot_count == 0 && update.event_at == i + 1);
  }
  tb_pivot_update low_pivot = push(&state, bar(5, high[4], low[4]));
  assert(low_pivot.flags == (TB_PIVOT_CONFIRMED | TB_PIVOT_ALTERNATING));
  assert(low_pivot.pivot.polarity == -1 && low_pivot.pivot.price == 90);
  assert(low_pivot.pivot.at == 3 && low_pivot.pivot.confirmed_at == 5);
  assert(low_pivot.series_valid_from == 5 && low_pivot.series_valid_until == 0);
  assert(low_pivot.pivot_count == 1 && low_pivot.series_id == 1);

  assert(push(&state, bar(6, 120, 101)).flags == 0);
  assert(push(&state, bar(7, 105, 102)).flags == 0);
  tb_pivot_update high_pivot = push(&state, bar(8, 104, 102));
  assert(high_pivot.flags == (TB_PIVOT_CONFIRMED | TB_PIVOT_ALTERNATING));
  assert(high_pivot.pivot.polarity == 1 && high_pivot.pivot.price == 120);
  assert(high_pivot.pivot.at == 6 && high_pivot.pivot.confirmed_at == 8);
  assert(high_pivot.pivot_count == 2 && high_pivot.series_valid_from == 5);

  assert(push(&state, bar(9, 125, 103)).flags == 0);
  assert(push(&state, bar(10, 106, 103)).flags == 0);
  tb_pivot_update replacement = push(&state, bar(11, 105, 103));
  assert(replacement.flags == (TB_PIVOT_CONFIRMED | TB_PIVOT_REPLACED));
  assert(replacement.pivot.polarity == 1 && replacement.pivot.price == 125);
  assert(replacement.pivot.at == 9 && replacement.pivot.confirmed_at == 11);
  assert(replacement.previous.polarity == 1 && replacement.previous.price == 120);
  assert(replacement.previous_valid_from == 8 && replacement.previous_valid_until == 11);
  assert(replacement.pivot_count == 2 && state.replacements == 1);

  assert(push(&state, bar(12, 110, 103)).flags == 0);
  assert(push(&state, bar(13, 107, 103)).flags == 0);
  tb_pivot_update ignored = push(&state, bar(14, 106, 103));
  assert(ignored.flags == TB_PIVOT_IGNORED);
  assert(ignored.pivot.price == 0 && ignored.pivot_count == 2);
  assert(state.pivots[1].price == 125);

  tb_confirmed_pivot copied[TB_PIVOT_MAX_HISTORY], preserve[TB_PIVOT_MAX_HISTORY];
  size_t required = 99;
  memset(copied, 0x3c, sizeof copied);
  memset(preserve, 0x5a, sizeof preserve);
  memcpy(preserve, copied, sizeof copied);
  assert(!tb_pivot_copy(&state, 14, copied, 1, &required) && required == 2);
  assert(!memcmp(copied, preserve, sizeof copied));
  assert(tb_pivot_copy(&state, 14, copied, 2, &required) && required == 2);
  assert(copied[0].price == 90 && copied[1].price == 125);
  tb_swing_point swings[2];
  assert(tb_pivot_copy_swings(&state, 14, swings, 2, &required) && required == 2);
  assert(swings[0].price == 90 && swings[0].at == 3);
  assert(swings[1].price == 125 && swings[1].at == 9);
  assert(!tb_pivot_copy(&state, 13, copied, 2, &required));
  assert(!tb_pivot_copy_swings(&state, 14, swings, 1, &required));
  assert(!tb_pivot_copy(NULL, 14, copied, 2, &required));
  assert(!tb_pivot_copy(&state, 14, copied, 2, NULL));

  tb_pivot_state before = state;
  tb_pivot_update invalid = {.flags = 77};
  assert(!tb_pivot_push(&state, bar(14, 104, 102), 14, &invalid));
  assert(invalid.flags == 0 && !memcmp(&state, &before, sizeof state));
  invalid.flags = 77;
  assert(!tb_pivot_push(&state, bar(15, 104, 102), 14, &invalid));
  assert(invalid.flags == 0 && !memcmp(&state, &before, sizeof state));
  assert(!tb_pivot_push(&state, (tb_bar){15, 105, 104, 106, 105}, 15, &invalid));
  assert(!tb_pivot_push(&state, (tb_bar){15, NAN, 105, 101, 104}, 15, &invalid));
  assert(!memcmp(&state, &before, sizeof state));

  tb_pivot_update gap = push(&state, bar(20, 104, 102));
  assert(gap.flags == TB_PIVOT_GAP_RESET);
  assert(gap.series_valid_from == 5 && gap.series_valid_until == 20);
  assert(gap.pivot_count == 0 && gap.series_id == 2);
  assert(state.resets == 1 && state.pivot_count == 0 && state.used == 1);
  assert(tb_pivot_copy(&state, 20, copied, TB_PIVOT_MAX_HISTORY, &required));
  assert(required == 0);

  tb_pivot_state outside;
  assert(tb_pivot_state_init(&outside, 1));
  for (unsigned i = 0; i < 5; i++) {
    tb_bar value = i == 2 ? bar(i + 1, 130, 70) : bar(i + 1, 105, 95);
    tb_pivot_update update = push(&outside, value);
    assert(!(update.flags & TB_PIVOT_CONFIRMED));
  }
  assert(outside.pivot_count == 0);
}

static void capacity_contracts(void) {
  tb_pivot_state state;
  assert(tb_pivot_state_init(&state, 1));
  unsigned accepted = 0, evicted = 0;
  for (unsigned i = 0; i < 200; i++) {
    unsigned phase = i % 8u, cycle = i / 8u;
    double high = 103, low = 97;
    if (phase == 3) {
      high = 120 + cycle;
      low = 98;
    } else if (phase == 7) {
      high = 102;
      low = 80 - cycle;
    }
    tb_pivot_update update = push(&state, bar(i + 1, high, low));
    if (update.flags & TB_PIVOT_CONFIRMED) accepted++;
    if (update.flags & TB_PIVOT_EVICTED) {
      evicted++;
      assert(update.previous_valid_until == 0);
      assert(update.flags & TB_PIVOT_CONFIRMED);
    }
  }
  assert(accepted > TB_PIVOT_MAX_HISTORY);
  assert(state.confirmations == accepted && state.pivot_count == TB_PIVOT_MAX_HISTORY);
  assert(evicted == accepted - TB_PIVOT_MAX_HISTORY);
  assert(state.pivots[0].confirmed_at < state.pivots[TB_PIVOT_MAX_HISTORY - 1].confirmed_at);

  tb_confirmed_pivot copied[TB_PIVOT_MAX_HISTORY];
  size_t required = 0;
  assert(!tb_pivot_copy(&state, 200, copied, TB_PIVOT_MAX_HISTORY - 1, &required));
  assert(required == TB_PIVOT_MAX_HISTORY);
  assert(tb_pivot_copy(&state, 200, copied, TB_PIVOT_MAX_HISTORY, &required));
  for (unsigned i = 1; i < TB_PIVOT_MAX_HISTORY; i++) {
    assert(copied[i].at > copied[i - 1].at);
    assert(copied[i].polarity == -copied[i - 1].polarity);
  }
  assert(copied[0].confirmed_at == state.pivots[0].confirmed_at);
}

static void timeframe_and_prefix_contracts(void) {
  tb_pivot_state state;
  assert(tb_pivot_state_init(&state, 5));
  for (unsigned i = 0; i < 5; i++) {
    double high = i == 2 ? 99 : 103;
    double low = i == 2 ? 89 : 97;
    tb_pivot_update update = push(&state, bar((i + 1) * 5, high, low));
    if (i == 4) {
      assert(update.flags == (TB_PIVOT_CONFIRMED | TB_PIVOT_ALTERNATING));
      assert(update.pivot.price == 89 && update.pivot.at == 15);
      assert(update.pivot.confirmed_at == 25);
    } else {
      assert(update.flags == 0);
    }
  }

  tb_pivot_state first = state, second = state;
  tb_pivot_update one, two;
  assert(tb_pivot_push(&first, bar(30, 101, 95), 30, &one));
  assert(tb_pivot_push(&second, bar(30, 110, 90), 30, &two));
  tb_confirmed_pivot copied[TB_PIVOT_MAX_HISTORY];
  size_t required = 0;
  assert(tb_pivot_copy(&first, 30, copied, TB_PIVOT_MAX_HISTORY, &required));
  assert(required == 1 && copied[0].price == 89 && copied[0].confirmed_at == 25);
  assert(tb_pivot_copy(&second, 30, copied, TB_PIVOT_MAX_HISTORY, &required));
  assert(required == 1 && copied[0].price == 89 && copied[0].confirmed_at == 25);

  tb_pivot_update gap = push(&state, bar(40, 101, 95));
  assert(gap.flags == TB_PIVOT_GAP_RESET);
  assert(gap.series_valid_from == 25 && gap.series_valid_until == 40);
  assert(gap.series_id == 2 && gap.pivot_count == 0);

  tb_pivot_state wrong_step;
  assert(tb_pivot_state_init(&wrong_step, 5));
  for (unsigned t = 1; t <= 5; t++) {
    tb_pivot_update update = push(&wrong_step, bar(t, 103, 97));
    assert(update.flags == (t == 1 ? 0u : TB_PIVOT_GAP_RESET));
  }
  assert(wrong_step.resets == 4 && wrong_step.used == 1);
}

static void integration_contracts(void) {
  tb_pivot_state state;
  assert(tb_pivot_state_init(&state, 1));
  const double pivots[6] = {200, 210, 208, 224, 220.8, 232.8};
  for (unsigned i = 0; i < 30; i++) {
    unsigned window = i / 5u;
    double high, low;
    switch (window) {
      case 0: high = 205; low = 201; break;
      case 1: high = 209; low = 205; break;
      case 2: high = 209; low = 209; break;
      case 3: high = 223; low = 221; break;
      case 4: high = 223; low = 222; break;
      default: high = 231; low = 225; break;
    }
    if (i == 2 || i == 7 || i == 12 || i == 17 || i == 22 || i == 27) {
      unsigned k = i == 2 ? 0 : i == 7 ? 1 : i == 12 ? 2 : i == 17 ? 3 : i == 22 ? 4 : 5;
      if (k & 1u) {
        high = pivots[k];
        low = pivots[k] - 0.8;
      } else {
        high = pivots[k] + 1.0;
        low = pivots[k];
      }
    }
    push(&state, bar(i + 1, high, low));
  }
  tb_confirmed_pivot confirmed[6];
  size_t required = 0;
  assert(tb_pivot_copy(&state, 30, confirmed, 6, &required) && required == 6);
  for (unsigned i = 0; i < 6; i++) {
    assert(fabs(confirmed[i].price - pivots[i]) < 1e-12);
    assert(confirmed[i].polarity == (i & 1u ? 1 : -1));
  }
  tb_elliott_hypothesis hypothesis[TB_ELLIOTT_MAX_HYPOTHESES];
  assert(tb_elliott_decompose(confirmed, 6, 30, 40, 0, 1e-12,
                              hypothesis, TB_ELLIOTT_MAX_HYPOTHESES, &required));
  assert(required == 1 && hypothesis[0].geometry.direction == 1);
  const double ratios[4] = {.2, 1.6, .2, 1.2};
  for (unsigned i = 0; i < 4; i++) {
    assert(fabs(hypothesis[0].geometry.ratio[i] - ratios[i]) < 1e-12);
  }
  tb_swing_point swings[6];
  assert(tb_pivot_copy_swings(&state, 30, swings, 6, &required) && required == 6);
  tb_fib_level level;
  assert(tb_fib_retracement(&swings[1], &swings[2], .5, 40, &level));
  assert(level.direction == -1 && fabs(level.level - 209.0) < 1e-12);
}

int main(void) {
  discovery_contracts();
  capacity_contracts();
  timeframe_and_prefix_contracts();
  integration_contracts();
  puts("M02.6 causal pivots PASS: strict confirmation, replacement, gaps, validity, bounded history and geometry/Elliott interfaces");
  return 0;
}

