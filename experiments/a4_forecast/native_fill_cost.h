#ifndef TB_NATIVE_FILL_COST_H
#define TB_NATIVE_FILL_COST_H
#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint64_t ordinal, ms;
    double bid, ask, bid_qty, ask_qty;
} tb_fill_quote;
typedef struct {
    uint64_t ms;
    double rate, mark;
} tb_funding_event;
typedef struct {
    uint64_t ordinal, ms;
    double price;
} tb_fill_anchor;
typedef struct {
    double gross, fees, funding, net, net_bps;
} tb_fill_cost;
/* Component only: caller must bind immutable native receipt and quote evidence,
 * independent fee/funding schedule, instrument and currency before calling.
 * direction: +1 long, -1 short. Fees are nonnegative notional fractions.
 * Modeled execution prices may be adverse, never better than observed BBO.
 * Funding schedule is strictly sorted and exact-matched; boundaries ambiguous.
 * No execution authority, margin or liquidity guarantee is returned. */
int tb_native_fill_cost(const tb_fill_quote *quotes, size_t count,
    tb_fill_anchor entry, tb_fill_anchor exit, int direction, double qty,
    double entry_fee, double exit_fee, uint64_t coverage_start,
    uint64_t coverage_end, const uint64_t *schedule, size_t events,
    const tb_funding_event *funding, size_t funding_count, tb_fill_cost *out);
#endif
