#ifndef TB_CAUSAL_PIVOT_H
#define TB_CAUSAL_PIVOT_H

#include <stddef.h>
#include <stdint.h>

#include "trading_bot/elliott_wave.h"
#include "trading_bot/indicators.h"
#include "trading_bot/strategy_geometry.h"

/* M02 causal pivot discovery and confirmation. No order or execution authority. */
#define TB_CAUSAL_PIVOT_ABI 1u
#define TB_PIVOT_WINDOW 5u
#define TB_PIVOT_MAX_HISTORY 32u

/* Update flags. A pivot is confirmed only at the close of the fifth bar in a
 * strictly contiguous five-bar window; the centre bar is index two. */
enum {
  TB_PIVOT_CONFIRMED = 1u,
  TB_PIVOT_ALTERNATING = 2u,
  TB_PIVOT_REPLACED = 4u,
  TB_PIVOT_GAP_RESET = 8u,
  TB_PIVOT_EVICTED = 16u,
  TB_PIVOT_IGNORED = 32u
};

typedef struct {
  uint64_t step;       /* expected bar-close interval in the caller's time unit */
  uint64_t last_at;    /* last accepted bar close */
  struct {
    uint64_t at;
    double high, low;
  } bars[TB_PIVOT_WINDOW];
  unsigned used;
  unsigned resets;
  unsigned confirmations;
  unsigned replacements;
  tb_confirmed_pivot pivots[TB_PIVOT_MAX_HISTORY]; /* alternating chronological */
  unsigned pivot_count;
  uint64_t series_id;  /* 1 initially; increments on every confirmed gap reset */
} tb_pivot_state;

typedef struct {
  unsigned flags;
  tb_confirmed_pivot pivot;      /* accepted pivot when TB_PIVOT_CONFIRMED */
  tb_confirmed_pivot previous;   /* superseded or window-evicted pivot */
  uint64_t previous_valid_from;  /* previous.confirmed_at */
  uint64_t previous_valid_until; /* gap/replacement time; 0 for window eviction */
  uint64_t series_valid_from;    /* earliest active pivot confirmation, or 0 */
  uint64_t series_valid_until;   /* reset detection time; 0 while series is open */
  uint64_t event_at;             /* accepted bar close */
  unsigned pivot_count;
  uint64_t series_id;
} tb_pivot_update;

/* Initialise an empty state. step must be positive and match the bar spacing
 * of one declared timeframe (for example 1, 5, 15, 30, 60 or 240 minutes). */
int tb_pivot_state_init(tb_pivot_state *state, uint64_t step);

/* Push one completed bar with asof >= bar.t. Invalid/unordered/duplicate bars
 * return 0. On any return, out (when non-NULL) is zeroed first and filled only
 * for the accepted update. A non-contiguous bar resets all stored structure,
 * emits TB_PIVOT_GAP_RESET and never fabricates missing bars. */
int tb_pivot_push(tb_pivot_state *state, tb_bar bar, uint64_t asof,
                  tb_pivot_update *out);

/* Copy the active alternating pivots in chronological order. The caller must
 * provide asof >= last accepted bar close so a future state cannot be replayed
 * as past evidence. Returns 1 and copies all pivots only when they fit cap;
 * otherwise returns 0, writes required, and leaves out unchanged. */
int tb_pivot_copy(const tb_pivot_state *state, uint64_t asof,
                  tb_confirmed_pivot *out, size_t cap, size_t *required);

/* Convert the same active pivot set to the M02.4 swing-point ABI. */
int tb_pivot_copy_swings(const tb_pivot_state *state, uint64_t asof,
                         tb_swing_point *out, size_t cap, size_t *required);

#endif

