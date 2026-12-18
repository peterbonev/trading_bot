#include "trading_bot/calendar_position.h"
#include <assert.h>
#include <math.h>
static tb_cal_packet r;static tb_me_bank b;static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],w[8][TB_ME2_WEIGHTS],cw[TB_PC2_WEIGHTS];
int main(void){
 const unsigned steps[]={1,5,15,30,60,240};r.ratios.origin=r.ratios.trailing.origin=50400;r.ratios.version=2;r.ratios.trailing.version=2;r.ratios.trailing.window=240;r.ratios.trailing.n=1902;r.calendar_id=7;r.dependency_start=36000;r.run_minutes=14400;
 for(unsigned i=0;i<6;i++){r.ratios.frame[i].mask=3;r.count[i]=14400/steps[i];r.elapsed[i]=steps[i];b.required[i]=3;}
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++)scale[i]=1;
 b.generation=3;b.normalizer=(tb_me_normalizer){mean,scale,TB_ME2_NUMERIC,50000,TB_ME2_ABI};
 for(unsigned i=0;i<8;i++)b.model[i]=(tb_me_model){w[i],TB_ME2_WEIGHTS,i,TB_ME2_ABI,3,50000};
 for(unsigned f=4;f<6;f++){tb_ratio_frame *a=&r.ratios.frame[f];for(unsigned j=TB_R_MACD;j<=TB_R_DI;j++)a->mask|=UINT64_C(1)<<j;a->v[TB_R_MACD]=.2;a->v[TB_R_RSI]=.4;a->v[TB_R_ROC]=.01;a->v[TB_R_ADX]=.3;a->v[TB_R_REGIME]=a->v[TB_R_DI]=1;}
 r.ratios.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;r.ratios.frame[4].v[TB_R_ATR]=.01;
 uint64_t now=r.ratios.origin*60000+100;tb_pc_model m={cw,TB_PC2_WEIGHTS,3,50100,TB_PC2_ABI};tb_pc_position p={17,8,now-300000,now+600000,now-10,1,1,99,98,101};tb_pc_market q={{now-20,99.95,100.05},now,r.ratios.origin,0,97,103,.01,.05,1,1};tb_pc_policy k={500,500,250,.7,3,6,.2};
 tb_pc_decision o;unsigned evaluated=0;
 assert(tb_pc2_consult(&m,&b,&r,&p,&q,&k,&evaluated,&o)&&evaluated&&o.action==TB_PC_KEEP);
 cw[TB_PC2_WEIGHTS-17*6+17*TB_PC_EXTEND+16]=8;cw[TB_PC2_WEIGHTS-17*6+17*5+16]=log(expm1(3.));
 assert(tb_pc2_consult(&m,&b,&r,&p,&q,&k,&evaluated,&o)&&evaluated&&o.action==TB_PC_EXTEND&&o.tp>p.tp&&o.sl==p.sl);
 assert(tb_pc_consult(&m,&b,&r.ratios,&p,&q,&k,&o)&&o.action==TB_PC_KEEP);
 m.abi=1;assert(tb_pc2_consult(&m,&b,&r,&p,&q,&k,&evaluated,&o)&&!evaluated&&o.action==TB_PC_KEEP);m.abi=2;
 r.calendar_id=0;assert(tb_pc2_consult(&m,&b,&r,&p,&q,&k,&evaluated,&o)&&!evaluated&&o.action==TB_PC_KEEP);
 q.halted=1;assert(tb_pc2_consult(0,0,0,&p,&q,&k,&evaluated,&o)&&!evaluated&&o.action==TB_PC_CLOSE&&o.reason==TB_PC_HALT);
 return 0;
}
