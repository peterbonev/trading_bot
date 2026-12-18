#include "native_fill_cost.h"
#include <math.h>

static int pos(double x) { return isfinite(x) && x > 0; }
static int fee(double x) { return isfinite(x) && x >= 0 && x <= 1; }

int tb_native_fill_cost(const tb_fill_quote *quotes, size_t count,
    tb_fill_anchor entry, tb_fill_anchor exit, int direction, double qty,
    double entry_fee, double exit_fee, uint64_t coverage_start,
    uint64_t coverage_end, const uint64_t *schedule, size_t events,
    const tb_funding_event *funding, size_t funding_count, tb_fill_cost *out)
{
    if (!out || !quotes || !count || (direction != 1 && direction != -1) ||
        !pos(qty) || !fee(entry_fee) || !fee(exit_fee) ||
        !entry.ordinal || entry.ordinal >= exit.ordinal || exit.ordinal > count ||
        !entry.ms || entry.ms > exit.ms || !pos(entry.price) || !pos(exit.price) ||
        !coverage_start || coverage_start > entry.ms || exit.ms > coverage_end ||
        events != funding_count || (events && (!schedule || !funding))) return 0;
    for (size_t i = 0; i < count; ++i) {
        const tb_fill_quote *q = quotes+i;
        if (q->ordinal != i+1 || !q->ms || (i && q->ms < quotes[i-1].ms) ||
            !pos(q->bid) || !pos(q->ask) || q->bid > q->ask ||
            !pos(q->bid_qty) || !pos(q->ask_qty)) return 0;
    }
    const tb_fill_quote *a = quotes+(entry.ordinal-1), *b = quotes+(exit.ordinal-1);
    if (a->ms != entry.ms || b->ms != exit.ms) return 0;
    if (direction == 1) {
        if (qty > a->ask_qty || qty > b->bid_qty || entry.price < a->ask || exit.price > b->bid) return 0;
    } else {
        if (qty > a->bid_qty || qty > b->ask_qty || entry.price > a->bid || exit.price < b->ask) return 0;
    }
    long double cash = 0;
    for (size_t i = 0; i < events; ++i) {
        uint64_t t = schedule[i];
        if (t < coverage_start || t > coverage_end || (i && t <= schedule[i-1]) ||
            funding[i].ms != t || !isfinite(funding[i].rate) || !pos(funding[i].mark) ||
            t == entry.ms || t == exit.ms) return 0;
        if (entry.ms < t && t < exit.ms)
            cash -= (long double)direction * qty * funding[i].mark * funding[i].rate;
    }
    long double notional = (long double)qty * entry.price;
    long double gross = (long double)direction * qty * ((long double)exit.price - entry.price);
    long double fees = notional * entry_fee + (long double)qty * exit.price * exit_fee;
    long double net = gross - fees + cash;
    tb_fill_cost result = {(double)gross, (double)fees, (double)cash, (double)net,
                           (double)(10000.L * net / notional)};
    if (!pos((double)notional) || !isfinite(result.gross) || !isfinite(result.fees) ||
        !isfinite(result.funding) || !isfinite(result.net) || !isfinite(result.net_bps)) return 0;
    *out = result;
    return 1;
}
