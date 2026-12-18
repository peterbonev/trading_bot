#include "trading_bot/behavior_protection.h"
#include <assert.h>
int main(void){
 tb_mb_forecast f={.capture_id=1,.source_id=2,.instrument_id=3,.generation=1,.fit_end=99,.origin=100,.created_ms=6000000,.horizon=15,.ratio_version=2,.calendar_id=8,.reference=100,.entry_digest={1}};
 for(unsigned k=0;k<2;k++){f.knot[k].trading_minutes=f.knot[k].wall_minutes=k?15:5;f.knot[k].price=(tb_mb_interval){-5,0,5};for(unsigned j=0;j<6;j++){f.knot[k].mask[j]=2;f.knot[k].ratio[j][1]=(tb_mb_interval){1,2,3};}}
 tb_mb_binding p={.node_id=4,.position_id=5,.initial_revision=1,.opened_ms=6000000,.deadline_ms=6900000,.side=1,.entry=100,.sl=90,.tp=110};
 tb_mb_benchmark b;assert(tb_mb_seal(&f,&p,&b));
 tb_mb_observation o={.source_id=2,.instrument_id=3,.node_id=4,.position_id=5,.revision=1,.origin=105,.observed_ms=6300000,.ratio_version=2,.calendar_id=8,.trading_minutes=5,.wall_minutes=5,.price=99};
 for(unsigned j=0;j<6;j++){o.mask[j]=2;o.ratio[j][1]=4;}
 tb_mb_live l={.revision=1,.now_ms=6300000,.quote_ms=6300000,.state_ms=6300000,.acknowledged=1,.bid=99,.ask=99.01,.sl=90,.tp=110,.tick=.01,.min_distance=.1};
 tb_mb_policy k={.max_quote_age_ms=1000,.max_state_age_ms=1000,.ttl_ms=500,.adverse_bps=20,.emergency_bps=70,.sl_fraction=.5,.tp_fraction=.5,.max_spread_bps=5,.min_deviating_frames=2};
 tb_mb_intent a;assert(tb_mb_protect(&b,&o,0,&l,&k,&a)&&a.action==TB_MB_TIGHTEN_PAIR&&a.sl>90&&a.tp<110&&a.valid_until_ms==6300500);
 for(unsigned j=0;j<6;j++)o.ratio[j][1]=2;
 assert(tb_mb_protect(&b,&o,0,&l,&k,&a)&&a.action==TB_MB_EMERGENCY_SL&&a.tp==110);
 o.price=100;assert(tb_mb_protect(&b,&o,0,&l,&k,&a)&&a.action==TB_MB_KEEP);
 o.price=99;o.mask[5]=0;o.ratio[5][1]=0;assert(tb_mb_protect(&b,&o,0,&l,&k,&a)&&a.action==TB_MB_KEEP);
 o.mask[5]=2;o.ratio[5][1]=2;l.revision=2;assert(!tb_mb_protect(&b,&o,0,&l,&k,&a));l.revision=1;
 p.side=2;p.sl=110;p.tp=90;assert(tb_mb_seal(&f,&p,&b));o.price=101;l.bid=100.99;l.ask=101;l.sl=110;l.tp=90;for(unsigned j=0;j<6;j++)o.ratio[j][1]=4;
 assert(tb_mb_protect(&b,&o,0,&l,&k,&a)&&a.action==TB_MB_TIGHTEN_PAIR&&a.sl<110&&a.tp>90);
 return 0;
}
