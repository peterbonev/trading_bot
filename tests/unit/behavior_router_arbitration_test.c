#include "trading_bot/behavior_router.h"
#include <assert.h>
#include <math.h>
static double mean[TB_ME_NUMERIC],scale[TB_ME_NUMERIC],w[TB_ME_EXPERTS][TB_ME_WEIGHTS],cw[TB_PC_WEIGHTS];
static tb_ratio_packet r;static tb_me_bank bank;
static void origin(uint64_t t){
 const unsigned step[]={1,5,15,30,60,240};r.origin=r.trailing.origin=t;
 for(unsigned j=0;j<6;j++)r.frame[j].v[0]=(double)(t%step[j])/step[j];
}
int main(void){
 r.version=1;r.trailing.version=2;r.trailing.window=240;r.trailing.n=1902;bank.generation=3;bank.normalizer=(tb_me_normalizer){mean,scale,TB_ME_NUMERIC,50000,TB_ME_ABI};
 for(unsigned i=0;i<TB_ME_NUMERIC;i++)scale[i]=1;
 for(unsigned j=0;j<6;j++){r.frame[j].mask=3;bank.required[j]=3;}
 for(unsigned j=4;j<6;j++){for(unsigned i=TB_R_MACD;i<=TB_R_DI;i++)r.frame[j].mask|=UINT64_C(1)<<i;r.frame[j].v[TB_R_MACD]=.2;r.frame[j].v[TB_R_RSI]=.4;r.frame[j].v[TB_R_ROC]=.01;r.frame[j].v[TB_R_ADX]=.3;r.frame[j].v[TB_R_REGIME]=r.frame[j].v[TB_R_DI]=1;}
 r.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;r.frame[4].v[TB_R_ATR]=.01;
 for(unsigned i=0;i<TB_ME_EXPERTS;i++)bank.model[i]=(tb_me_model){w[i],TB_ME_WEIGHTS,i,TB_ME_ABI,3,50000};
 cw[TB_PC_WEIGHTS-17*6+17*TB_PC_EXTEND+16]=8;cw[TB_PC_WEIGHTS-17*6+17*5+16]=log(expm1(3.));
 origin(50401);uint64_t now=r.origin*60000+100;
 tb_pc_model m={cw,TB_PC_WEIGHTS,3,50100,TB_PC_ABI};
 tb_pc_position p={17,8,now-300000,now+600000,now-10,1,1,99,98,101};
 tb_pc_market q={{now-20,99.95,100.05},now,r.origin,0,97,103,.01,.05,1,1};
 tb_pc_policy k={500,500,250,.7,3,6,.2};
 tb_mb_forecast f={.capture_id=1,.source_id=2,.instrument_id=3,.generation=3,.fit_end=50100,.origin=50396,.created_ms=50396*UINT64_C(60000),.horizon=15,.ratio_version=1,.reference=100,.entry_digest={1}};
 for(unsigned i=0;i<2;i++){f.knot[i].trading_minutes=f.knot[i].wall_minutes=i?15:5;f.knot[i].price=(tb_mb_interval){-5,0,5};for(unsigned j=0;j<6;j++){f.knot[i].mask[j]=2;f.knot[i].ratio[j][1]=(tb_mb_interval){1,2,3};}}
 tb_mb_binding binding={4,17,8,p.opened_ms,p.deadline_ms,1,p.entry,p.sl,p.tp};tb_mb_benchmark b;assert(tb_mb_seal(&f,&binding,&b));
 tb_mb_observation o={.source_id=2,.instrument_id=3,.node_id=4,.position_id=17,.revision=8,.origin=50401,.observed_ms=50401*UINT64_C(60000),.ratio_version=1,.trading_minutes=5,.wall_minutes=5,.price=99};
 for(unsigned j=0;j<6;j++){o.mask[j]=2;o.ratio[j][1]=4;}
 tb_mb_policy mp={1000,1000,500,20,70,.5,.5,20,2};tb_mb_route z;
 assert(tb_mb_route_position(TB_MB_PC_ONLY,&b,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PC);
 assert(tb_mb_route_position(TB_MB_ONLY,&b,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PROTECT);
 assert(tb_mb_route_position(TB_MB_COMBINED,&b,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PROTECT&&z.pc.action==TB_PC_EXTEND&&z.mbv.valid_until_ms==now+250);
 assert(tb_mb_route_position(TB_MB_COMBINED,&b,0,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP);
 o.mask[5]=0;o.ratio[5][1]=0;assert(tb_mb_route_position(TB_MB_COMBINED,&b,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP&&z.mbv.evidence_status==TB_MB_PARTIAL);
 origin(50402);q.now_ms+=60000;q.quote.timestamp_ms+=60000;q.band_origin++;p.asof_ms+=60000;
 assert(tb_mb_route_position(TB_MB_COMBINED,&b,0,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PC);
 f.ratio_version=2;f.calendar_id=8;assert(tb_mb_seal(&f,&binding,&b));assert(tb_mb_route_position(TB_MB_COMBINED,&b,0,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP&&!z.pc_available);
 q.halted=1;assert(tb_mb_route_position(TB_MB_COMBINED,&b,0,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_CLOSE);
 return 0;
}
