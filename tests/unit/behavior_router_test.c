#include "trading_bot/behavior_router.h"
#include <assert.h>
int main(void){
 tb_pc_position p={.id=1,.revision=1,.opened_ms=6000000,.deadline_ms=6900000,.asof_ms=6300000,.side=1,.protected_ack=1,.entry=100,.sl=90,.tp=110};
 tb_pc_market q={.quote={6300000,99,99.01},.now_ms=6300000,.band_origin=105,.lower=80,.upper=120,.tick=.01,.min_distance=.1};
 tb_pc_policy k={.quote_age_ms=1000,.state_age_ms=1000,.update_ttl_ms=500,.confidence=.5,.max_sl_ratio=2,.max_tp_ratio=2,.max_spread_ratio=.1};
 tb_mb_route z;assert(tb_mb_route_position(TB_MB_FIXED,0,0,0,0,0,0,0,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP);
 assert(tb_mb_route_position(TB_MB_COMBINED,0,0,0,0,0,0,0,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP&&!z.mbv_available&&!z.pc_available);
 q.halted=1;for(unsigned i=0;i<4;i++)assert(tb_mb_route_position(i,0,0,0,0,0,0,0,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_CLOSE&&z.guard.reason==TB_PC_HALT);
 assert(!tb_mb_route_position(4,0,0,0,0,0,0,0,&p,&q,&k,&z));return 0;
}
