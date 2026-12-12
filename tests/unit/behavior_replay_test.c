#include "trading_bot/behavior_replay.h"
#include <assert.h>
int main(void){
 tb_mb_forecast f={.capture_id=1,.source_id=2,.instrument_id=3,.generation=1,.fit_end=99,.origin=100,.created_ms=6000000,.horizon=15,.ratio_version=2,.calendar_id=8,.reference=100,.entry_digest={1}};
 for(unsigned k=0;k<2;k++){f.knot[k].trading_minutes=f.knot[k].wall_minutes=k?15:5;for(unsigned j=0;j<6;j++)f.knot[k].mask[j]=2;}
 tb_mb_binding p={.node_id=4,.position_id=5,.initial_revision=1,.opened_ms=6000000,.deadline_ms=6900000,.side=1,.entry=100,.sl=90,.tp=110};
 tb_mb_benchmark b;assert(tb_mb_seal(&f,&p,&b));
 tb_cal_observer o={0};o.calendar.calendar_id=8;o.calendar.book.last=100;o.calendar.book.price=100;
 tb_mb_replay_clock s={.origin=100,.last=100,.calendar_id=8,.source_id=2,.instrument_id=3,.node_id=4,.position_id=5,.capture_id=1,.initial_price=100,.last_price=100};
 tb_mb_observation x={0};assert(!tb_mb_replay_start(&b,&o,&s)); /* no ready packet */
 o.calendar.transition=TB_CAL_CONTIGUOUS;
 for(unsigned i=101;i<=105;i++){o.calendar.book.last=i;assert(tb_mb_replay_step(&s,&o,&b,1,i*60000,50,&x)==(i==105?TB_MB_REPLAY_NO_PACKET:TB_MB_REPLAY_ADVANCED));}
 assert(s.trading_minutes==5&&s.last==105);
 o.calendar.book.last=110;o.calendar.transition=TB_CAL_CLOSURE;o.calendar.closures=1;o.reopened=110;o.closed_minutes=4;o.closure_jump_bps=20;
 assert(tb_mb_replay_step(&s,&o,&b,1,6600000,50,&x)==TB_MB_REPLAY_CLOSURE_HOLD);assert(s.trading_minutes==6&&s.closed_minutes==4&&s.held&&s.last_jump_bps==20);
 assert(tb_mb_replay_step(&s,&o,&b,1,6600000,50,&x)==TB_MB_REPLAY_INVALID);
 return 0;
}
