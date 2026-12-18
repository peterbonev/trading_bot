#include "trading_bot/behavior_calendar_router.h"
#include <assert.h>
#include <math.h>
static tb_cal_packet r;static tb_me_bank bank;static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],w[8][TB_ME2_WEIGHTS],cw[TB_PC2_WEIGHTS];
static void origin(uint64_t t){
 const unsigned steps[]={1,5,15,30,60,240};r.ratios.origin=r.ratios.trailing.origin=t;r.run_minutes=t-r.dependency_start;
 for(unsigned j=0;j<6;j++){r.ratios.frame[j].v[0]=(double)(t%steps[j])/steps[j];r.count[j]=(t/steps[j]*steps[j]-r.dependency_start)/steps[j];r.elapsed[j]=steps[j];}
}
int main(void){
 r.ratios.version=2;r.ratios.trailing.version=2;r.ratios.trailing.window=240;r.ratios.trailing.n=1902;r.calendar_id=7;r.dependency_start=36000;
 for(unsigned i=0;i<6;i++){r.ratios.frame[i].mask=3;r.ratios.frame[i].v[1]=4;bank.required[i]=3;}
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++)scale[i]=1;
 bank.generation=3;bank.normalizer=(tb_me_normalizer){mean,scale,TB_ME2_NUMERIC,50000,TB_ME2_ABI};
 for(unsigned i=0;i<8;i++)bank.model[i]=(tb_me_model){w[i],TB_ME2_WEIGHTS,i,TB_ME2_ABI,3,50000};
 for(unsigned f=4;f<6;f++){tb_ratio_frame *a=&r.ratios.frame[f];for(unsigned j=TB_R_MACD;j<=TB_R_DI;j++)a->mask|=UINT64_C(1)<<j;a->v[TB_R_MACD]=.2;a->v[TB_R_RSI]=.4;a->v[TB_R_ROC]=.01;a->v[TB_R_ADX]=.3;a->v[TB_R_REGIME]=a->v[TB_R_DI]=1;}
 r.ratios.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;r.ratios.frame[4].v[TB_R_ATR]=.01;
 origin(50400);uint64_t now=r.ratios.origin*60000+100;
 tb_pc_model m={cw,TB_PC2_WEIGHTS,3,50100,TB_PC2_ABI};tb_pc_position p={17,8,now-300000,now+600000,now-10,1,1,99,98,101};tb_pc_market q={{now-20,99.95,100.05},now,r.ratios.origin,0,97,103,.01,.05,1,1};tb_pc_policy k={500,500,250,.7,3,6,.2};
 cw[TB_PC2_WEIGHTS-17*6+17*TB_PC_EXTEND+16]=8;cw[TB_PC2_WEIGHTS-17*6+17*5+16]=log(expm1(3.));
 tb_mb_forecast f={.capture_id=1,.source_id=2,.instrument_id=3,.generation=3,.fit_end=50100,.origin=50395,.created_ms=50395*UINT64_C(60000),.horizon=15,.ratio_version=2,.calendar_id=7,.reference=100,.entry_digest={1}};
 for(unsigned i=0;i<2;i++){f.knot[i].trading_minutes=f.knot[i].wall_minutes=i?15:5;f.knot[i].price=(tb_mb_interval){-5,0,5};for(unsigned j=0;j<6;j++){f.knot[i].mask[j]=2;f.knot[i].ratio[j][1]=(tb_mb_interval){1,2,3};}}
 tb_mb_binding binding={4,17,8,p.opened_ms,p.deadline_ms,1,p.entry,p.sl,p.tp};tb_mb_benchmark b;assert(tb_mb_seal(&f,&binding,&b));
 tb_mb_replay_clock s={.origin=50395,.last=50400,.calendar_id=7,.source_id=2,.instrument_id=3,.node_id=4,.position_id=17,.capture_id=1,.trading_minutes=5,.initial_price=100,.last_price=99};
 tb_mb_observation o={.source_id=2,.instrument_id=3,.node_id=4,.position_id=17,.revision=8,.origin=50400,.observed_ms=50400*UINT64_C(60000),.ratio_version=2,.calendar_id=7,.trading_minutes=5,.wall_minutes=5,.price=99};
 for(unsigned j=0;j<6;j++){o.mask[j]=r.ratios.frame[j].mask;for(unsigned i=0;i<55;i++)o.ratio[j][i]=r.ratios.frame[j].v[i];}
 tb_mb_policy mp={1000,1000,500,20,70,.5,.5,20,2};tb_mb_route z;
 assert(tb_mb_route_calendar(TB_MB_FIXED,&b,&s,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP);
 assert(tb_mb_route_calendar(TB_MB_PC_ONLY,&b,&s,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.pc_available&&z.action==TB_MB_ROUTE_PC);
 assert(tb_mb_route_calendar(TB_MB_ONLY,&b,&s,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PROTECT);
 assert(tb_mb_route_calendar(TB_MB_COMBINED,&b,&s,&o,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PROTECT&&z.pc_available&&z.mbv_available);
 assert(tb_mb_route_calendar(TB_MB_COMBINED,&b,&s,0,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP);
 origin(50401);q.now_ms+=60000;q.quote.timestamp_ms+=60000;q.band_origin++;p.asof_ms+=60000;s.last++;s.trading_minutes++;
 assert(tb_mb_route_calendar(TB_MB_COMBINED,&b,&s,0,0,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP);
 assert(tb_mb_route_calendar(TB_MB_COMBINED,&b,&s,0,50400,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_PC);
 s.held=1;assert(tb_mb_route_calendar(TB_MB_COMBINED,&b,&s,0,50400,&mp,&m,&bank,&r,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_KEEP);
 q.halted=1;assert(tb_mb_route_calendar(TB_MB_COMBINED,0,0,0,0,0,0,0,0,&p,&q,&k,&z)&&z.action==TB_MB_ROUTE_CLOSE);
 return 0;
}
