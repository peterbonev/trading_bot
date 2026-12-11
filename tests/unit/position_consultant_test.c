#include "trading_bot/position_consultant.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static double mean[2232],scale[2232],w[8][TB_ME_WEIGHTS],cw[TB_PC_WEIGHTS];
static tb_ratio_packet r;static tb_me_bank b;static tb_pc_decision o;
static void bias(unsigned i,double x){cw[TB_PC_WEIGHTS-17*6+17*i+16]=x;}
static void action(unsigned a){for(unsigned i=0;i<4;i++)bias(i,i==a?8:0);}
static void trend(int d){for(unsigned f=4;f<6;f++){for(unsigned i=TB_R_MACD;i<=TB_R_DI;i++)r.frame[f].mask|=UINT64_C(1)<<i;r.frame[f].v[TB_R_MACD]=.2*d;r.frame[f].v[TB_R_RSI]=.4*d;r.frame[f].v[TB_R_ROC]=.01*d;r.frame[f].v[TB_R_ADX]=.3;r.frame[f].v[TB_R_REGIME]=r.frame[f].v[TB_R_DI]=d;}}
int main(void){
 r.origin=r.trailing.origin=50401;r.version=1;r.trailing.version=2;r.trailing.window=240;r.trailing.n=1902;b.generation=3;b.normalizer=(tb_me_normalizer){mean,scale,2232,50000,TB_ME_ABI};
 for(unsigned i=0;i<2232;i++)scale[i]=1;
 const unsigned step[]={1,5,15,30,60,240};for(unsigned f=0;f<6;f++){r.frame[f].mask=3;r.frame[f].v[0]=(double)(r.origin%step[f])/step[f];b.required[f]=3;}
 r.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;r.frame[4].v[TB_R_ATR]=.01;trend(1);
 for(unsigned i=0;i<8;i++)b.model[i]=(tb_me_model){w[i],TB_ME_WEIGHTS,i,TB_ME_ABI,3,50000};
 uint64_t now=r.origin*60000+100;tb_pc_model m={cw,TB_PC_WEIGHTS,3,50100,TB_PC_ABI};tb_pc_position p={17,8,now-300000,now+600000,now-10,1,1,99,98,101};tb_pc_market q={{now-20,99.95,100.05},now,r.origin,0,97,103,.01,.05,1,1};tb_pc_policy k={500,500,250,.7,3,6,.2};
 assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_UNCERTAIN);action(TB_PC_EXTEND);bias(5,log(expm1(3.)));assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_EXTEND&&o.sl==p.sl&&o.tp>p.tp&&o.id==17&&o.revision==8&&o.valid_until_ms==now+250);
 action(TB_PC_PAIR);bias(4,log(expm1(.5)));assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_PAIR&&o.sl>p.entry&&o.sl<q.quote.bid&&o.tp>p.tp);double sl=o.sl,tp=o.tp;
 tb_pc_position big=p;tb_pc_market z=q;big.entry*=1000;big.sl*=1000;big.tp*=1000;z.quote.bid*=1000;z.quote.ask*=1000;z.lower*=1000;z.upper*=1000;z.tick*=1000;z.min_distance*=1000;assert(tb_pc_consult(&m,&b,&r,&big,&z,&k,&o)&&o.action==TB_PC_PAIR&&fabs(o.sl/1000-sl)<.011&&fabs(o.tp/1000-tp)<.011);
 bias(4,log(expm1(2.5)));assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_INVALID_UPDATE&&!o.sl&&!o.tp);bias(4,log(expm1(.5)));bias(5,log(expm1(.5)));assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_INVALID_UPDATE);bias(5,log(expm1(3.)));
 trend(-1);assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_NO_TREND);tb_pc_position sh=p;sh.side=-1;sh.entry=101;sh.sl=102;sh.tp=99;assert(tb_pc_consult(&m,&b,&r,&sh,&q,&k,&o)&&o.action==TB_PC_PAIR&&o.sl<sh.entry&&o.sl>q.quote.ask&&o.tp<sh.tp);trend(1);
 action(TB_PC_CLOSE);assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_CLOSE&&o.reason==TB_PC_NN_CLOSE);action(TB_PC_KEEP);assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_OK);
 z=q;z.halted=1;assert(tb_pc_consult(NULL,NULL,NULL,&p,&z,&k,&o)&&o.action==TB_PC_CLOSE&&o.reason==TB_PC_HALT);z=q;z.lower=100;assert(tb_pc_guard(&p,&z,&k,&o)&&o.reason==TB_PC_BAND&&o.action==TB_PC_CLOSE);z=q;z.upper=100;assert(tb_pc_guard(&sh,&z,&k,&o)&&o.reason==TB_PC_BAND);z=q;z.band_origin--;assert(tb_pc_guard(&p,&z,&k,&o)&&o.reason==TB_PC_BAND);z=q;z.quote.timestamp_ms=now-501;assert(tb_pc_guard(&p,&z,&k,&o)&&o.reason==TB_PC_QUOTE);
 big=p;big.protected_ack=0;assert(tb_pc_guard(&big,&q,&k,&o)&&o.reason==TB_PC_PROTECTION);big=p;big.sl=100;assert(tb_pc_guard(&big,&q,&k,&o)&&o.reason==TB_PC_PROTECTION);big=p;big.deadline_ms=now;assert(tb_pc_guard(&big,&q,&k,&o)&&o.reason==TB_PC_DEADLINE);big=p;big.asof_ms=now-501;assert(tb_pc_guard(&big,&q,&k,&o)&&o.reason==TB_PC_STATE);big=p;big.id=0;assert(!tb_pc_guard(&big,&q,&k,&o)&&!o.id);
 action(TB_PC_PAIR);z=q;z.min_distance=2;assert(tb_pc_consult(&m,&b,&r,&p,&z,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_INVALID_UPDATE);z=q;z.quote.ask=100.5;assert(tb_pc_consult(&m,&b,&r,&p,&z,&k,&o)&&o.reason==TB_PC_UNCERTAIN);z=q;z.quote.timestamp_ms=now+1;assert(tb_pc_guard(&p,&z,&k,&o)&&o.reason==TB_PC_QUOTE);assert(tb_pc_consult(NULL,NULL,NULL,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_UNCERTAIN);
 big=p;big.asof_ms=now-500;assert(tb_pc_consult(&m,&b,&r,&big,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_INVALID_UPDATE);m.generation++;assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.reason==TB_PC_UNCERTAIN);m.generation--;cw[0]=NAN;assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_KEEP&&o.reason==TB_PC_UNCERTAIN);cw[0]=0;
 /* Position context can drive the final action without a math decision input. */
 memset(cw,0,sizeof cw);bias(0,.5);bias(4,log(expm1(.5)));bias(5,log(expm1(3.)));const unsigned widths[]={TB_PC_INPUT,64,32,32,16,16,6};size_t off=0;for(unsigned l=0;l<6;l++){cw[off+(l==0?TB_ME_INPUT+256:l==5?17:0)]=1;off+=(widths[l]+1)*widths[l+1];}assert(off==TB_PC_WEIGHTS);k.confidence=.3;assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o)&&o.action==TB_PC_EXTEND);assert(tb_pc_consult(&m,&b,&r,&sh,&q,&k,&o)&&o.action==TB_PC_KEEP);
 puts("position consultant PASS: four actions, both directions, scale, paired tightening, revision/TTL, independent emergency, safe fallback and position input");return 0;
}
