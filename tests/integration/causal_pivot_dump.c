#include "trading_bot/causal_pivot.h"

#include <stdio.h>

static int read_u64(unsigned long long *value) {
  return scanf("%llu", value) == 1;
}

static int read_bar(tb_bar *bar) {
  unsigned long long at;
  if (!read_u64(&at) ||
      scanf("%lf %lf %lf %lf", &bar->o, &bar->h, &bar->l, &bar->c) != 4) return 0;
  bar->t = (uint64_t)at;
  return 1;
}

int main(void) {
  tb_pivot_state state = {0};
  char command;
  while (scanf(" %c", &command) == 1) {
    if (command == 'I') {
      unsigned long long step = 0;
      if (!read_u64(&step)) return 2;
      int ok = tb_pivot_state_init(&state, (uint64_t)step);
      printf("I %d\n", ok);
    } else if (command == 'P') {
      unsigned long long asof = 0;
      tb_bar bar = {0};
      if (!read_u64(&asof) || !read_bar(&bar)) return 3;
      tb_pivot_update update = {0};
      int ok = tb_pivot_push(&state, bar, (uint64_t)asof, &update);
      printf("P %d %u %.17g %llu %llu %d %.17g %llu %llu %d %llu %llu %llu %llu %llu %u %llu\n",
             ok, update.flags,
             update.pivot.price, (unsigned long long)update.pivot.at,
             (unsigned long long)update.pivot.confirmed_at, update.pivot.polarity,
             update.previous.price, (unsigned long long)update.previous.at,
             (unsigned long long)update.previous.confirmed_at, update.previous.polarity,
             (unsigned long long)update.previous_valid_from,
             (unsigned long long)update.previous_valid_until,
             (unsigned long long)update.series_valid_from,
             (unsigned long long)update.series_valid_until,
             (unsigned long long)update.event_at,
             update.pivot_count, (unsigned long long)update.series_id);
    } else if (command == 'C' || command == 'S') {
      unsigned long long asof = 0;
      unsigned cap = 0;
      if (!read_u64(&asof) || scanf("%u", &cap) != 1) return 4;
      tb_confirmed_pivot pivots[TB_PIVOT_MAX_HISTORY];
      tb_swing_point swings[TB_PIVOT_MAX_HISTORY];
      size_t required = 0;
      int ok;
      if (command == 'C') {
        ok = tb_pivot_copy(&state, (uint64_t)asof, pivots, cap, &required);
        printf("C %d %zu\n", ok, required);
        if (ok) for (size_t i = 0; i < required; i++) {
          printf("V %.17g %llu %llu %d\n",
                 pivots[i].price, (unsigned long long)pivots[i].at,
                 (unsigned long long)pivots[i].confirmed_at, pivots[i].polarity);
        }
      } else {
        ok = tb_pivot_copy_swings(&state, (uint64_t)asof, swings, cap, &required);
        printf("S %d %zu\n", ok, required);
        if (ok) for (size_t i = 0; i < required; i++) {
          printf("W %.17g %llu\n",
                 swings[i].price, (unsigned long long)swings[i].at);
        }
      }
    } else {
      return 5;
    }
  }
  return ferror(stdin) || fflush(stdout) ? 6 : 0;
}

