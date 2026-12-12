#include "trading_bot/behavior_settlement.h"
#include <assert.h>
#include <string.h>
int main(void){
 tb_mb_forecast f={.capture_id=1,.source_id=2,.instrument_id=3,.generation=1,.fit_end=99,.origin=100,.created_ms=6000000,.horizon=15,.ratio_version=2,.calendar_id=8,.reference=100,.entry_digest={1}};
 for(unsigned k=0;k<2;k++){f.knot[k].trading_minutes=f.knot[k].wall_minutes=k?15:5;for(unsigned j=0;j<6;j++)f.knot[k].mask[j]=2;}
 tb_mb_binding p={.node_id=4,.position_id=5,.initial_revision=1,.opened_ms=6000000,.deadline_ms=6900000,.side=1,.entry=100,.sl=90,.tp=110};
 tb_mb_benchmark b;assert(tb_mb_seal(&f,&p,&b));
 tb_mb_execution e={.capture_id=1,.node_id=4,.position_id=5,.source_id=2,.instrument_id=3,.sequence=1,.opened_ms=6000000,.closed_ms=6300000,.revision=2,.accepted_updates=1,.kind=TB_MB_EXEC_ACTUAL,.reconciled=1,.trace_verified=1,.durable=1,.side=1,.entry=100,.exit=101,.qty=2,.cost_per_unit=.5};
 tb_mb_settlement z;assert(tb_mb_settle_plan(&b,&e,&z)&&z.net_bps==50&&z.net_currency==1&&!z.native_eligible&&z.learning_candidate&&z.disposition==TB_MB_SETTLE_POSITIVE);
 unsigned char wire[TB_MB_SETTLEMENT_BYTES];assert(tb_mb_settle_pack(&b,&e,wire,sizeof wire)&&!memcmp(wire,"TBMBSET1",8));
 f.ratio_version=1;f.calendar_id=0;assert(tb_mb_seal(&f,&p,&b));
 assert(tb_mb_settle_plan(&b,&e,&z)&&z.native_eligible);
 e.exit=100;assert(tb_mb_settle_plan(&b,&e,&z)&&z.disposition==TB_MB_SETTLE_REJECT&&z.native_eligible&&z.learning_candidate);
 e.kind=TB_MB_EXEC_REPLAY;e.reconciled=0;assert(tb_mb_settle_plan(&b,&e,&z)&&!z.native_eligible&&!z.learning_candidate);
 e.kind=TB_MB_EXEC_ACTUAL;e.reconciled=1;e.closed_ms=7000000;assert(tb_mb_settle_plan(&b,&e,&z)&&z.late&&z.native_eligible&&!z.learning_candidate);
 e.exit=101;assert(tb_mb_settle_plan(&b,&e,&z)&&!z.native_eligible);
 e.capture_id=2;assert(!tb_mb_settle_plan(&b,&e,&z));
 return 0;
}
