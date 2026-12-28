#ifndef TRADING_BOT_GAP_FILL_H
#define TRADING_BOT_GAP_FILL_H

#include "trading_bot/bar.h"

typedef struct {
    uint64_t gap_start_ms;   /* inclusive, equals last known bar close */
    uint64_t gap_end_ms;     /* exclusive, equals first tick's bucket start */
    uint64_t missing_bars;
    tb_granularity granularity;
} tb_gap;

/* Detect whether a gap exists between the last known bar close and the first
 * tick after reconnect. Returns 1 if a gap exists (out filled), 0 if no gap,
 * negative on argument error. */
int tb_gap_detect(uint64_t last_bar_close_ms, uint64_t first_tick_ms,
                  tb_granularity granularity, tb_gap *out);

#endif
