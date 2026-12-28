#include "trading_bot/gap_fill.h"

int tb_gap_detect(uint64_t last_bar_close_ms, uint64_t first_tick_ms,
                  tb_granularity granularity, tb_gap *out) {
    uint64_t g, first_bucket;
    if (!out) return TB_BROKER_ERR_ARG;
    g = tb_granularity_ms(granularity);
    if (g == 0) return TB_BROKER_ERR_ARG;

    if (last_bar_close_ms == 0 || first_tick_ms <= last_bar_close_ms) {
        return 0;
    }
    first_bucket = first_tick_ms - (first_tick_ms % g);
    if (first_bucket <= last_bar_close_ms) {
        return 0;
    }

    out->gap_start_ms = last_bar_close_ms;
    out->gap_end_ms = first_bucket;
    out->missing_bars = (first_bucket - last_bar_close_ms) / g;
    out->granularity = granularity;
    return 1;
}
