#include "trading_bot/behavior_discrepancy.h"
#include <assert.h>
#include <math.h>
#include <string.h>
int main(void){
 tb_mb_forecast f={.capture_id=1,.source_id=2,.instrument_id=3,.generation=1,.fit_end=99,.origin=100,.created_ms=6000000,.horizon=5,.ratio_version=2,.calendar_id=8,.reference=100,.entry_digest={1}};
 f.knot[0].trading_minutes=f.knot[0].wall_minutes=5;f.knot[0].price=(tb_mb_interval){-5,0,5};
 for(unsigned j=0;j<6;j++){f.knot[0].mask[j]=2;f.knot[0].ratio[j][1]=(tb_mb_interval){1,2,3};}
 tb_mb_binding p={.node_id=4,.position_id=5,.initial_revision=1,.opened_ms=6000000,.deadline_ms=6300000,.side=1,.entry=100,.sl=90,.tp=110};
 tb_mb_benchmark b;assert(tb_mb_seal(&f,&p,&b));
 tb_mb_observation o={.source_id=2,.instrument_id=3,.node_id=4,.position_id=5,.revision=1,.origin=105,.observed_ms=6300000,.ratio_version=2,.calendar_id=8,.trading_minutes=5,.wall_minutes=5,.price=100};
 for(unsigned j=0;j<6;j++){o.mask[j]=2;o.ratio[j][1]=2;}
 tb_mb_discrepancy d={0};assert(tb_mb_compare(&b,&o,0,&d)==TB_MB_COMPARED);assert(d.price_delta==0&&d.count[5]==1);
 o.price=99;o.ratio[0][1]=0;o.ratio[5][1]=4;assert(tb_mb_compare(&b,&o,0,&d)==TB_MB_COMPARED);assert(d.price_delta<0&&d.ratio_delta[0][1]==-1&&d.ratio_delta[5][1]==1);
 o.mask[5]=0;o.ratio[5][1]=0;assert(tb_mb_compare(&b,&o,0,&d)==TB_MB_PARTIAL);assert(d.missing[5]==2&&d.count[5]==0);
 o.closures=1;assert(tb_mb_compare(&b,&o,0,&d)==TB_MB_CLOCK_HOLD);o.closures=0;
 assert(tb_mb_compare(&b,&o,105,&d)==TB_MB_INVALID);o.origin=104;o.observed_ms=6240000;o.trading_minutes=o.wall_minutes=4;assert(tb_mb_compare(&b,&o,0,&d)==TB_MB_NOT_DUE);
 o.origin=105;o.observed_ms=6300000;o.trading_minutes=o.wall_minutes=5;o.ratio[0][1]=NAN;assert(tb_mb_compare(&b,&o,0,&d)==TB_MB_INVALID);
 return 0;
}
