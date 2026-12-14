/* Offline four-arm cost reconciliation; no execution or training authority. */
#include "native_fill_cost.h"
#include <math.h>

typedef struct {
    tb_fill_anchor exit;
    uint64_t updates;
    double legacy_unit_cost;
} tb_funding_arm;
typedef struct {
    double gross, commission, amendment, funding, net, net_bps;
} tb_funding_result;

int tb_funding_arms(const tb_fill_quote *quotes, size_t count,
    tb_fill_anchor entry, const tb_funding_arm arms[4], int direction, double qty,
    double entry_fee, double exit_fee, double legacy_bps, double amendment_bps,
    uint64_t start, uint64_t end, const uint64_t *schedule, size_t events,
    const tb_funding_event *funding, size_t funding_count, tb_funding_result out[4])
{
    if (!arms || !out || !isfinite(legacy_bps) || legacy_bps < 0 || legacy_bps >= 10000 ||
        !isfinite(amendment_bps) || amendment_bps < 0 || amendment_bps >= 10000 || arms[0].updates) return 0;
    tb_funding_result result[4];
    for (unsigned i=0; i<4; ++i) {
        const tb_funding_arm *a=arms+i;
        if (a->exit.ordinal <= entry.ordinal || a->updates > a->exit.ordinal-entry.ordinal ||
            !isfinite(a->legacy_unit_cost) || a->legacy_unit_cost < 0) return 0;
        double expected=entry.price*(legacy_bps+(double)a->updates*amendment_bps)/10000;
        if (!isfinite(expected) || fabs(expected-a->legacy_unit_cost)>1e-10+fabs(expected)*1e-12) return 0;
        tb_fill_cost base;
        if (!tb_native_fill_cost(quotes,count,entry,a->exit,direction,qty,entry_fee,exit_fee,
                                 start,end,schedule,events,funding,funding_count,&base)) return 0;
        long double notional=(long double)qty*entry.price;
        long double amend=notional*a->updates*amendment_bps/10000.L;
        long double net=(long double)base.net-amend;
        result[i]=(tb_funding_result){base.gross,base.fees,(double)amend,base.funding,(double)net,(double)(10000.L*net/notional)};
        if (!isfinite(result[i].amendment)||!isfinite(result[i].net)||!isfinite(result[i].net_bps)) return 0;
    }
    for (unsigned i=0; i<4; ++i) out[i]=result[i];
    return 1;
}
