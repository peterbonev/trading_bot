#include "trading_bot/calendar_consultant.h"
#include <math.h>
#include <string.h>
_Static_assert(TB_TC2_INPUT==TB_ME2_INPUT+2*TB_ME_EXPERTS*TB_ME_OUTPUT+4,"input ABI");
_Static_assert(TB_TC2_WEIGHTS==(TB_TC2_INPUT+1)*64+65*32+33*32+33*16+17*16+17*TB_TC_OUTPUT,"weight ABI");
static int pos(double x){return isfinite(x)&&x>0;}
static int nonneg(double x){return isfinite(x)&&x>=0;}
static double sigmoid(double x){if(x>=0)return 1/(1+exp(-x));double z=exp(x);return z/(1+z);}
static double softplus(double x){return fmax(x,0)+log1p(exp(-fabs(x)));}
static int policy_ok(const tb_tc_policy *k){return k&&k->max_quote_age_ms&&k->entry_ttl_ms&&pos(k->min_stop)&&pos(k->max_stop)&&k->max_stop>=k->min_stop&&pos(k->min_target)&&pos(k->max_target)&&k->max_target>=k->min_target&&pos(k->min_net_rr)&&nonneg(k->min_profit_p)&&k->min_profit_p<=1&&pos(k->max_spread_ratio);}
static int run(const double *x,const double *w,double y[TB_TC_OUTPUT]){
 const unsigned widths[]={TB_TC2_INPUT,64,32,32,16,16,TB_TC_OUTPUT};double buf[2][64];
 for(unsigned l=0;l<6;l++){double *v=buf[l%2];unsigned ni=widths[l],no=widths[l+1];for(unsigned j=0;j<no;j++,w+=ni+1){double z=w[ni];for(unsigned i=0;i<ni;i++)z+=w[i]*x[i];if(!isfinite(z))return 0;v[j]=l<5?fmax(z,0):z;}x=v;}
 memcpy(y,x,TB_TC_OUTPUT*sizeof *y);return 1;
}
static double grid(double x,double tick,int up){double n=x/tick;if(!pos(n)||n>0x1p52)return NAN;return (up?ceil(n):floor(n))*tick;}
int tb_tc2_propose_trace(const tb_tc_model *m,const tb_me_bank *bank,const tb_cal_packet *calendar,const tb_tc_market *q,const tb_tc_policy *k,tb_tc_proposal *out,tb_tc_trace *trace){
 if(trace)memset(trace,0,sizeof *trace);
 if(!out)return 0;
 memset(out,0,sizeof *out);
 const tb_ratio_packet *p=calendar?&calendar->ratios:0;
 if(!m||!bank||!p||!q||!policy_ok(k)||!m->weights||m->n!=TB_TC2_WEIGHTS||m->abi!=TB_TC2_ABI||!m->generation||m->generation!=bank->generation||m->fit_end<bank->normalizer.fit_end||!m->fit_end||m->fit_end>=p->origin)return 0;
 if(!tb_quote_fresh(&q->quote,q->now_ms,k->max_quote_age_ms)||q->now_ms/60000!=p->origin||q->quote.timestamp_ms/60000!=p->origin||q->session_end_ms<=q->now_ms||!pos(q->tick)||!nonneg(q->min_distance)||!nonneg(q->fee_bps)||!nonneg(q->slip_bps)||!(p->frame[4].mask&(UINT64_C(1)<<TB_R_ATR)))return 0;
 double mid=q->quote.bid+(q->quote.ask-q->quote.bid)*.5,scale=mid*p->frame[4].v[TB_R_ATR],spread=q->quote.ask-q->quote.bid,cost=(q->fee_bps+q->slip_bps)/10000;
 if(!pos(mid)||!pos(scale)||!nonneg(cost)||!nonneg(spread/scale)||spread/scale>k->max_spread_ratio)return 0;
 double x[TB_TC2_INPUT];tb_me_result r;if(!tb_me2_prepare(calendar,&bank->normalizer,bank->required,x)||!tb_me2_infer(bank,calendar,&r))return 0;
 if(trace){trace->experts=r;trace->stage=1;}
 unsigned j=TB_ME2_INPUT;for(unsigned e=0;e<TB_ME_EXPERTS;e++)for(unsigned i=0;i<TB_ME_OUTPUT;i++)x[j++]=r.expert[e].v[i];
 for(unsigned e=0;e<TB_ME_EXPERTS;e++)for(unsigned i=0;i<TB_ME_OUTPUT;i++)x[j++]=(r.expert[e].valid>>i)&1;
 x[j++]=spread/scale;x[j++]=cost;x[j++]=q->min_distance/scale;x[j++]=fmin(1,(double)(q->session_end_ms-q->now_ms)/3600000);
 for(unsigned i=TB_ME2_INPUT;i<TB_TC2_INPUT;i++)if(!isfinite(x[i]))return 0;
 double y[TB_TC_OUTPUT];if(!run(x,m->weights,y))return 0;
 if(trace){memcpy(trace->logits,y,sizeof y);trace->stage=2;}
 tb_tc_proposal z={.origin=p->origin,.generation=m->generation,.quote_ms=q->quote.timestamp_ms,.shadow_only=1};
 unsigned action=y[1]>y[0]&&y[1]>y[2]?TB_TC_BUY:y[2]>y[0]&&y[2]>y[1]?TB_TC_SELL:TB_TC_HOLD;
 if(action==TB_TC_HOLD){*out=z;return 1;}
 unsigned h=0;for(unsigned i=1;i<4;i++)if(y[3+i]>y[3+h])h=i;
 unsigned horizon=tb_me_horizons[h];uint64_t duration=(uint64_t)horizon*60000;
 if(duration>q->session_end_ms-q->now_ms)return 0;
 double a=softplus(y[7]),b=softplus(y[8]),prob=sigmoid(y[9]),net=y[10];
 if(!isfinite(a)||!isfinite(b)||a<k->min_stop||a>k->max_stop||b<k->min_target||b>k->max_target||prob<k->min_profit_p||net<=0)return 0;
 int d=action==TB_TC_BUY?1:-1;double entry=d==1?q->quote.ask:q->quote.bid,exit=d==1?q->quote.bid:q->quote.ask;
 double sl=grid(entry-d*a*scale,q->tick,d<0),tp=grid(entry+d*b*scale,q->tick,d>0);
 if(!pos(sl)||!pos(tp)||d*(exit-sl)<=0||d*(tp-exit)<=0||d*(exit-sl)<q->min_distance||d*(tp-exit)<q->min_distance)return 0;
 double risk=d*(entry-sl),gain=d*(tp-entry),fee=entry*cost,rr=(gain-fee)/(risk+fee);
 if(!pos(risk)||!pos(gain)||!nonneg(fee)||!isfinite(rr)||rr<k->min_net_rr||risk/scale<k->min_stop||risk/scale>k->max_stop||gain/scale<k->min_target||gain/scale>k->max_target)return 0;
 uint64_t ttl=k->entry_ttl_ms,age=q->now_ms-q->quote.timestamp_ms,remain=k->max_quote_age_ms-age,minute=59999-q->now_ms%60000;
 if(ttl>remain)ttl=remain;
 if(ttl>minute)ttl=minute;
 if(!ttl)return 0;
 z.action=action;z.horizon=horizon;z.valid_until_ms=q->now_ms+ttl;z.deadline_ms=q->now_ms+duration;z.entry=entry;z.sl=sl;z.tp=tp;z.stop_ratio=risk/scale;z.target_ratio=gain/scale;z.profit_p=prob;z.expected_net_bps=net;z.net_rr=rr;
 *out=z;return 1;
}
int tb_tc2_propose(const tb_tc_model *m,const tb_me_bank *bank,const tb_cal_packet *calendar,const tb_tc_market *q,const tb_tc_policy *k,tb_tc_proposal *out){
 return tb_tc2_propose_trace(m,bank,calendar,q,k,out,NULL);
}
