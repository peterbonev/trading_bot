#include "trading_bot/calendar_consultant.h"
#include <assert.h>
#include <math.h>
static tb_cal_packet p;
static tb_me_bank b;
static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],w[8][TB_ME2_WEIGHTS],c[TB_TC2_WEIGHTS];
static void bias(unsigned i,double x){c[TB_TC2_WEIGHTS-17*TB_TC_OUTPUT+17*i+16]=x;}
int main(void){
 const unsigned steps[]={1,5,15,30,60,240};
 p.ratios.origin=p.ratios.trailing.origin=50400;p.ratios.version=2;p.ratios.trailing.version=2;p.ratios.trailing.window=240;p.ratios.trailing.n=1902;p.calendar_id=7;p.dependency_start=36000;p.run_minutes=14400;
 for(unsigned i=0;i<6;i++){p.ratios.frame[i].mask=3;p.ratios.frame[i].v[1]=.5;p.count[i]=14400/steps[i];p.elapsed[i]=steps[i];b.required[i]=3;}
 p.ratios.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;p.ratios.frame[4].v[TB_R_ATR]=.002;
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++)scale[i]=1;
 b.generation=3;b.normalizer=(tb_me_normalizer){mean,scale,TB_ME2_NUMERIC,50000,TB_ME2_ABI};
 for(unsigned i=0;i<8;i++)b.model[i]=(tb_me_model){w[i],TB_ME2_WEIGHTS,i,TB_ME2_ABI,3,50000};
 tb_tc_model m={c,TB_TC2_WEIGHTS,3,50100,TB_TC2_ABI};
 uint64_t now=p.ratios.origin*60000+100;
 tb_tc_market q={{now-50,2499.9,2500.1},now,now+3600000,.01,.2,1,1};
 tb_tc_policy k={500,300,.5,3,1,5,1.1,.6,.1};
 tb_tc_proposal a;
 assert(tb_tc2_propose(&m,&b,&p,&q,&k,&a)&&a.action==TB_TC_HOLD);
 bias(1,2);bias(4,3);bias(7,log(expm1(1.2)));bias(8,log(expm1(2.4)));
 assert(!tb_tc2_propose(&m,&b,&p,&q,&k,&a)&&!a.entry);
 bias(9,2);bias(10,12);
 assert(tb_tc2_propose(&m,&b,&p,&q,&k,&a)&&a.action==TB_TC_BUY&&a.horizon==15&&a.shadow_only);
 bias(2,3);
 assert(tb_tc2_propose(&m,&b,&p,&q,&k,&a)&&a.action==TB_TC_SELL);
 m.abi=1;assert(!tb_tc2_propose(&m,&b,&p,&q,&k,&a));m.abi=2;
 p.calendar_id=0;assert(!tb_tc2_propose(&m,&b,&p,&q,&k,&a));
 return 0;
}
