#include "trading_bot/consultant.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_ratio_packet p;static tb_me_bank bank;static tb_tc_proposal a;
static double mean[TB_ME_NUMERIC],scale[TB_ME_NUMERIC],w[TB_ME_EXPERTS][TB_ME_WEIGHTS],c[TB_TC_WEIGHTS];
static void bias(unsigned i,double x){c[TB_TC_WEIGHTS-17*TB_TC_OUTPUT+17*i+16]=x;}
static void expect_bad(const tb_tc_model *m,const tb_tc_market *q,const tb_tc_policy *k){assert(!tb_tc_propose(m,&bank,&p,q,k,&a)&&!a.origin&&!a.entry&&!a.shadow_only);}
int main(void){
 const unsigned step[]={1,5,15,30,60,240};p.origin=p.trailing.origin=50401;p.version=1;p.trailing.version=2;p.trailing.window=240;p.trailing.n=1902;
 bank.generation=3;bank.normalizer=(tb_me_normalizer){mean,scale,TB_ME_NUMERIC,50000,TB_ME_ABI};for(unsigned i=0;i<TB_ME_NUMERIC;i++)scale[i]=1;
 for(unsigned f=0;f<6;f++){p.frame[f].mask=3;p.frame[f].v[0]=(double)(p.origin%step[f])/step[f];p.frame[f].v[1]=.5;bank.required[f]=3;}
 p.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;p.frame[4].v[TB_R_ATR]=.002;
 for(unsigned e=0;e<TB_ME_EXPERTS;e++)bank.model[e]=(tb_me_model){w[e],TB_ME_WEIGHTS,e,TB_ME_ABI,3,50000};
 tb_tc_model m={c,TB_TC_WEIGHTS,3,50100,TB_TC_ABI};uint64_t now=p.origin*60000+100;
 tb_tc_market q={{now-50,2499.9,2500.1},now,now+3600000,.01,.2,1,1};
 tb_tc_policy k={500,300,.5,3,1,5,1.1,.6,.1};
 assert(tb_tc_propose(&m,&bank,&p,&q,&k,&a)&&a.action==TB_TC_HOLD&&a.origin==p.origin&&a.shadow_only&&a.entry==0);
 bias(1,2);bias(4,3);bias(7,log(expm1(1.2)));bias(8,log(expm1(2.4)));bias(9,2);bias(10,12);
 assert(tb_tc_propose(&m,&bank,&p,&q,&k,&a)&&a.action==TB_TC_BUY&&a.horizon==15&&a.entry==q.quote.ask&&a.sl<q.quote.bid&&a.tp>a.entry&&fabs(a.sl-2494.1)<.011&&fabs(a.tp-2512.1)<.011&&a.net_rr>1.1&&a.deadline_ms==now+900000&&a.valid_until_ms==now+300);
 double long_sl=a.sl,long_tp=a.tp;bias(2,3);assert(tb_tc_propose(&m,&bank,&p,&q,&k,&a)&&a.action==TB_TC_SELL&&a.entry==q.quote.bid&&a.sl>q.quote.ask&&a.tp<a.entry&&fabs(a.sl-2505.9)<.011&&fabs(a.tp-2487.9)<.011);
 bias(2,2);assert(tb_tc_propose(&m,&bank,&p,&q,&k,&a)&&a.action==TB_TC_HOLD);bias(2,0);
 tb_tc_market bad=q;bad.quote.timestamp_ms=now+1;expect_bad(&m,&bad,&k);bad=q;bad.quote.timestamp_ms=now-501;expect_bad(&m,&bad,&k);bad=q;bad.session_end_ms=now+899999;expect_bad(&m,&bad,&k);bad=q;bad.min_distance=10;expect_bad(&m,&bad,&k);bad=q;bad.fee_bps=100;expect_bad(&m,&bad,&k);bad=q;bad.quote.ask=2501;expect_bad(&m,&bad,&k);bad=q;bad.tick=0;expect_bad(&m,&bad,&k);
 tb_tc_policy strict=k;strict.min_profit_p=.99;expect_bad(&m,&q,&strict);strict=k;strict.min_net_rr=3;expect_bad(&m,&q,&strict);
 bias(10,-1);expect_bad(&m,&q,&k);bias(10,12);bias(7,-100);expect_bad(&m,&q,&k);bias(7,log(expm1(1.2)));
 m.generation++;expect_bad(&m,&q,&k);m.generation--;m.fit_end=p.origin;expect_bad(&m,&q,&k);m.fit_end=50100;
 p.frame[4].mask&=~(UINT64_C(1)<<TB_R_ATR);p.frame[4].v[TB_R_ATR]=0;expect_bad(&m,&q,&k);p.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;p.frame[4].v[TB_R_ATR]=.002;
 w[7][0]=NAN;expect_bad(&m,&q,&k);w[7][0]=0;c[0]=NAN;expect_bad(&m,&q,&k);c[0]=0;
 /* Connect first expert's first prediction through all six layers to BUY logit.
  * Expert output is 1/3 at zero weights; changing its bias changes action. */
 memset(c,0,sizeof c);bias(0,.5);bias(4,3);bias(7,log(expm1(1.2)));bias(8,log(expm1(2.4)));bias(9,2);bias(10,12);
 const unsigned widths[]={TB_TC_INPUT,64,32,32,16,16,11};size_t off=0;for(unsigned l=0;l<6;l++){c[off+(l==0?TB_ME_INPUT:l==5?17:0)]=1;off+=(widths[l]+1)*widths[l+1];}assert(off==TB_TC_WEIGHTS);
 assert(tb_tc_propose(&m,&bank,&p,&q,&k,&a)&&a.action==TB_TC_HOLD);w[0][TB_ME_WEIGHTS-17*16+16]=3;assert(tb_tc_propose(&m,&bank,&p,&q,&k,&a)&&a.action==TB_TC_BUY);
 /* Same market scaled 1000x; tick and broker distance scale too. */
 bad=q;bad.quote.bid*=1000;bad.quote.ask*=1000;bad.tick*=1000;bad.min_distance*=1000;assert(tb_tc_propose(&m,&bank,&p,&bad,&k,&a)&&a.action==TB_TC_BUY&&fabs(a.sl/1000-long_sl)<.011&&fabs(a.tp/1000-long_tp)<.011);
 puts("consultant PASS: atomic BUY/SELL/HOLD, expert signal path, scale invariance, cost/quote/geometry/cutoff guards");return 0;
}
