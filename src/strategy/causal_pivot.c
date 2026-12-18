#include "trading_bot/causal_pivot.h"

#include <math.h>
#include <string.h>

_Static_assert(TB_CAUSAL_PIVOT_ABI == 1u && TB_PIVOT_WINDOW == 5u,
               "causal pivot ABI");

static int valid_price(double value) {
  return isfinite(value) && value >= 1e-100 && value <= 1e100;
}

static int valid_bar(const tb_bar *bar, uint64_t asof) {
  if (!bar || !bar->t || bar->t > asof) return 0;
  if (!valid_price(bar->o) || !valid_price(bar->h) ||
      !valid_price(bar->l) || !valid_price(bar->c)) return 0;
  return bar->l <= fmin(bar->o, bar->c) &&
         bar->h >= fmax(bar->o, bar->c);
}

int tb_pivot_state_init(tb_pivot_state *state, uint64_t step) {
  if (!state || !step) return 0;
  memset(state, 0, sizeof *state);
  state->step = step;
  state->series_id = 1u;
  return 1;
}

static uint64_t series_start(const tb_pivot_state *state) {
  return state->pivot_count ? state->pivots[0].confirmed_at : 0u;
}

int tb_pivot_push(tb_pivot_state *state, tb_bar bar, uint64_t asof,
                  tb_pivot_update *out) {
  if (out) memset(out, 0, sizeof *out);
  if (!state || !state->step || !valid_bar(&bar, asof)) return 0;
  if (state->last_at && bar.t <= state->last_at) return 0;

  int gap = state->last_at && bar.t - state->last_at != state->step;
  if (gap && state->series_id == UINT64_MAX) return 0;

  tb_pivot_update update = {0};
  update.event_at = bar.t;
  uint64_t old_start = series_start(state);
  unsigned old_count = state->pivot_count;

  if (gap) {
    state->pivot_count = 0;
    state->used = 0;
    state->series_id++;
    state->resets++;
    update.flags |= TB_PIVOT_GAP_RESET;
    update.series_valid_from = old_start;
    update.series_valid_until = old_count ? bar.t : 0u;
  }

  state->last_at = bar.t;
  if (state->used == TB_PIVOT_WINDOW) {
    memmove(state->bars, state->bars + 1,
            (TB_PIVOT_WINDOW - 1) * sizeof state->bars[0]);
    state->used--;
  }
  state->bars[state->used].at = bar.t;
  state->bars[state->used].high = bar.h;
  state->bars[state->used].low = bar.l;
  state->used++;

  if (state->used == TB_PIVOT_WINDOW) {
    const unsigned center = 2u;
    int high = 1, low = 1;
    for (unsigned i = 0; i < TB_PIVOT_WINDOW; i++) {
      if (i == center) continue;
      if (state->bars[i].high >= state->bars[center].high) high = 0;
      if (state->bars[i].low <= state->bars[center].low) low = 0;
    }
    /* Equal/inside bars are not pivots; an outside bar is ambiguous and is
     * rejected rather than assigned an arbitrary polarity. */
    if (high != low) {
      int polarity = high ? 1 : -1;
      tb_confirmed_pivot candidate = {
        .price = high ? state->bars[center].high : state->bars[center].low,
        .at = state->bars[center].at,
        .confirmed_at = bar.t,
        .polarity = polarity
      };
      unsigned count = state->pivot_count;
      if (!count || state->pivots[count - 1].polarity != polarity) {
        if (count == TB_PIVOT_MAX_HISTORY) {
          update.flags |= TB_PIVOT_EVICTED;
          update.previous = state->pivots[0];
          update.previous_valid_from = state->pivots[0].confirmed_at;
          update.previous_valid_until = 0u;
          memmove(state->pivots, state->pivots + 1,
                  (TB_PIVOT_MAX_HISTORY - 1) * sizeof state->pivots[0]);
          count--;
        }
        state->pivots[count++] = candidate;
        state->pivot_count = count;
        state->confirmations++;
        update.flags |= TB_PIVOT_CONFIRMED | TB_PIVOT_ALTERNATING;
        update.pivot = candidate;
      } else {
        const tb_confirmed_pivot *last = &state->pivots[count - 1];
        double advance = (double)polarity * (candidate.price - last->price);
        if (advance > 0) {
          update.flags |= TB_PIVOT_CONFIRMED | TB_PIVOT_REPLACED;
          update.previous = *last;
          update.previous_valid_from = last->confirmed_at;
          update.previous_valid_until = bar.t;
          update.pivot = candidate;
          state->pivots[count - 1] = candidate;
          state->confirmations++;
          state->replacements++;
        } else {
          update.flags |= TB_PIVOT_IGNORED;
        }
      }
    }
  }

  if (!(update.flags & TB_PIVOT_GAP_RESET)) {
    update.series_valid_from = series_start(state);
  }
  update.pivot_count = state->pivot_count;
  update.series_id = state->series_id;
  if (out) *out = update;
  return 1;
}

static int copy_ready(const tb_pivot_state *state, uint64_t asof,
                      size_t *required) {
  if (!required) return 0;
  *required = 0;
  if (!state || !state->step || state->pivot_count > TB_PIVOT_MAX_HISTORY) return 0;
  if (state->last_at && asof < state->last_at) return 0;
  *required = state->pivot_count;
  return 1;
}

int tb_pivot_copy(const tb_pivot_state *state, uint64_t asof,
                  tb_confirmed_pivot *out, size_t cap, size_t *required) {
  if (!copy_ready(state, asof, required)) return 0;
  size_t count = *required;
  if (!count) return 1;
  if (!out || cap < count) return 0;
  memcpy(out, state->pivots, count * sizeof *out);
  return 1;
}

int tb_pivot_copy_swings(const tb_pivot_state *state, uint64_t asof,
                         tb_swing_point *out, size_t cap, size_t *required) {
  if (!copy_ready(state, asof, required)) return 0;
  size_t count = *required;
  if (!count) return 1;
  if (!out || cap < count) return 0;
  for (size_t i = 0; i < count; i++) {
    out[i] = (tb_swing_point){state->pivots[i].price, state->pivots[i].at};
  }
  return 1;
}

