#include "trading_bot/indicators.h"

#include <stdio.h>

static tb_indicator_book book;

int main(void) {
  unsigned long long t;
  double o, h, l, c;
  while (scanf("%llu %lf %lf %lf %lf", &t, &o, &h, &l, &c) == 5) {
    tb_bar bar = {(uint64_t)t, o, h, l, c};
    if (!tb_indicator_push(&book, bar, bar.t)) return 2;
    for (unsigned frame = 0; frame < TB_FRAMES; frame++) {
      uint64_t step = tb_frame_minutes[frame];
      if (!step || bar.t % step) continue;
      const tb_frame_state *state = &book.frame[frame];
      if (!state->used) continue;
      const tb_bar *last = &state->bars[state->used - 1];
      if (last->t != bar.t) continue;
      printf("%llu %u %.17g %.17g %.17g %.17g %llu %llu\n",
             (unsigned long long)last->t, frame, last->o, last->h, last->l,
             last->c, (unsigned long long)state->last.count,
             (unsigned long long)state->last.consecutive);
    }
  }
  return ferror(stdin) || fflush(stdout) ? 3 : 0;
}
