#include "nn_internal.h"
#include <math.h>
#include <string.h>
_Static_assert(TB_PC_INPUT==TB_ME_INPUT+2*TB_ME_EXPERTS*TB_ME_OUTPUT+12,"input ABI");
_Static_assert(TB_PC_WEIGHTS==(TB_PC_INPUT+1)*64+65*32+33*32+33*16+17*16+17*TB_PC_OUTPUT,"weight ABI");
static int pos(double x){return isfinite(x)&&x>0;}
static int nonneg(double x){return isfinite(x)&&x>=0;}
static int policy(const tb_pc_policy *k){return k&&k->quote_age_ms&&k->state_age_ms&&k->update_ttl_ms&&pos(k->confidence)&&k->confidence<=1&&pos(k->max_sl_ratio)&&pos(k->max_tp_ratio)&&pos(k->max_spread_ratio);}
static int close_intent(tb_pc_decision *o,unsigned reason){o->action=TB_PC_CLOSE;o->reason=reason;return 1;}
int tb_pc_guard(const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_pc_decision *out){
 if(!out)return 0;
 *out=(tb_pc_decision){0};if(!p||!q||!policy(k)||!p->id||!p->revision||(p->side!=1&&p->side!=-1)||!q->now_ms)return 0;
 *out=(tb_pc_decision){.id=p->id,.revision=p->revision,.asof_ms=q->now_ms,.quote_ms=q->quote.timestamp_ms,.shadow_only=1};
 if(q->halted)return close_intent(out,TB_PC_HALT);
 if(!p->opened_ms||p->opened_ms>q->now_ms||p->deadline_ms<=p->opened_ms||p->asof_ms<p->opened_ms||p->asof_ms>q->now_ms||q->now_ms-p->asof_ms>k->state_age_ms)return close_intent(out,TB_PC_STATE);
 if(q->now_ms>=p->deadline_ms)return close_intent(out,TB_PC_DEADLINE);
 if(!tb_quote_fresh(&q->quote,q->now_ms,k->quote_age_ms))return close_intent(out,TB_PC_QUOTE);
 int d=p->side;double x=d==1?q->quote.bid:q->quote.ask;
 if(p->protected_ack!=1||!pos(p->entry)||!pos(p->sl)||!pos(p->tp)||d*(x-p->sl)<=0||d*(p->tp-x)<=0)return close_intent(out,TB_PC_PROTECTION);
 if(!q->band_origin||q->band_origin!=q->now_ms/60000||!pos(q->lower)||!pos(q->upper)||q->lower>=q->upper||(d==1?x<=q->lower:x>=q->upper))return close_intent(out,TB_PC_BAND);
 return 1;
}
static int run(const double *x,const double *w,unsigned width,double y[6]){
 const unsigned widths[]={width,64,32,32,16,16,6};double buf[2][64];
 for(unsigned l=0;l<6;l++){double *v=buf[l%2];unsigned ni=widths[l],no=widths[l+1];for(unsigned j=0;j<no;j++,w+=ni+1){double z=w[ni];for(unsigned i=0;i<ni;i++)z+=w[i]*x[i];if(!isfinite(z))return 0;v[j]=l<5?fmax(z,0):z;}x=v;}memcpy(y,x,6*sizeof *y);return 1;
}
/* Conservative extension guard: completed H1 and H4 agree with position.
 * No math proposal or teacher needed; the NN may still request CLOSE. */
static int trend(const tb_ratio_packet *r,int d){
 const uint64_t mask=(UINT64_C(1)<<TB_R_MACD)|(UINT64_C(1)<<TB_R_RSI)|(UINT64_C(1)<<TB_R_ROC)|(UINT64_C(1)<<TB_R_ADX)|(UINT64_C(1)<<TB_R_REGIME)|(UINT64_C(1)<<TB_R_DI);
 for(unsigned i=4;i<6;i++){const tb_ratio_frame *f=&r->frame[i];if((f->mask&mask)!=mask||f->v[TB_R_REGIME]!=d||f->v[TB_R_DI]!=d||d*f->v[TB_R_MACD]<=0||d*f->v[TB_R_RSI]<=0||d*f->v[TB_R_ROC]<=0||f->v[TB_R_ADX]<.2)return 0;}return 1;
}
static double sp(double x){return fmax(x,0)+log1p(exp(-fabs(x)));}
static double grid(double x,double tick,int up){double n=x/tick;if(!pos(n)||n>0x1p52)return NAN;return (up?ceil(n):floor(n))*tick;}
int tb_pc_ready(const tb_pc_model *m,const tb_me_bank *b,const tb_ratio_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,unsigned abi,size_t weights,double *scale){
 if(!m||!b||!r||!m->weights||m->n!=weights||m->abi!=abi||!m->generation||m->generation!=b->generation||!m->fit_end||m->fit_end<b->normalizer.fit_end||m->fit_end>=r->origin||r->origin!=q->now_ms/60000||q->quote.timestamp_ms/60000!=r->origin||!(r->frame[4].mask&(UINT64_C(1)<<TB_R_ATR))||!pos(q->tick)||!nonneg(q->min_distance)||!nonneg(q->fee_bps)||!nonneg(q->slip_bps))return 0;
 double spread=q->quote.ask-q->quote.bid;
 *scale=(q->quote.bid+spread*.5)*r->frame[4].v[TB_R_ATR];
 (void)p;
 return pos(*scale)&&nonneg(spread/ *scale)&&spread/ *scale<=k->max_spread_ratio;
}
int tb_pc_prepared(const tb_pc_model *m,const tb_ratio_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,double scale,double *input,unsigned width,const tb_me_result *e,unsigned *evaluated,tb_pc_decision *out){
 int d=p->side;double x=d==1?q->quote.bid:q->quote.ask,spread=q->quote.ask-q->quote.bid;
 unsigned j=width;for(unsigned i=0;i<TB_ME_EXPERTS;i++)for(unsigned a=0;a<TB_ME_OUTPUT;a++)input[j++]=e->expert[i].v[a];
 for(unsigned i=0;i<TB_ME_EXPERTS;i++)for(unsigned a=0;a<TB_ME_OUTPUT;a++)input[j++]=(e->expert[i].valid>>a)&1;
 double c[]={d,d*(x-p->entry)/scale,d*(x-p->sl)/scale,d*(p->tp-x)/scale,spread/scale,fmin(1,(double)(p->deadline_ms-q->now_ms)/3600000),fmin(1,(double)(q->now_ms-p->opened_ms)/3600000),(q->fee_bps+q->slip_bps)/10000,q->min_distance/scale,(x-q->lower)/scale,(q->upper-x)/scale,q->tick/scale};
 for(unsigned i=0;i<12;i++){if(!isfinite(c[i]))return 1;input[j++]=c[i];}
 double y[6];if(!run(input,m->weights,width+268u,y))return 1;
 if(evaluated)*evaluated=1;
 unsigned a=0;for(unsigned i=1;i<4;i++)if(y[i]>y[a])a=i;
 for(unsigned i=0;i<4;i++)if(i!=a&&y[i]==y[a])return 1;
 double sum=0;for(unsigned i=0;i<4;i++)sum+=exp(y[i]-y[a]);double conf=1/sum;
 if(conf<k->confidence)return 1;
 out->generation=m->generation;out->confidence=conf;out->reason=TB_PC_OK;
 if(a==TB_PC_KEEP)return 1;
 if(a==TB_PC_CLOSE)return close_intent(out,TB_PC_NN_CLOSE);
 if(!trend(r,d)){out->reason=TB_PC_NO_TREND;return 1;}
 double s=a==TB_PC_EXTEND?p->sl:grid(x-d*sp(y[4])*scale,q->tick,d<0),t=grid(x+d*sp(y[5])*scale,q->tick,d>0);
 uint64_t ttl=k->update_ttl_ms,remain=k->quote_age_ms-(q->now_ms-q->quote.timestamp_ms),state=k->state_age_ms-(q->now_ms-p->asof_ms),minute=59999-q->now_ms%60000,deadline=p->deadline_ms-q->now_ms-1;
 if(ttl>remain)ttl=remain;
 if(ttl>state)ttl=state;
 if(ttl>minute)ttl=minute;
 if(ttl>deadline)ttl=deadline;
 if(!ttl||!pos(s)||!pos(t)||d*(x-s)<=0||d*(t-x)<=0||d*(x-s)<q->min_distance||d*(t-x)<q->min_distance||d*(t-p->tp)<=0||d*(t-x)/scale>k->max_tp_ratio||(a==TB_PC_PAIR&&(d*(s-p->sl)<=0||d*(x-s)/scale>k->max_sl_ratio))){out->reason=TB_PC_INVALID_UPDATE;return 1;}
 out->action=a;out->sl=s;out->tp=t;out->valid_until_ms=q->now_ms+ttl;return 1;
}
int tb_pc_consult(const tb_pc_model *m,const tb_me_bank *b,const tb_ratio_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_pc_decision *out){
 if(!tb_pc_guard(p,q,k,out))return 0;
 if(out->action==TB_PC_CLOSE)return 1;
 out->reason=TB_PC_UNCERTAIN;
 double scale;if(!tb_pc_ready(m,b,r,p,q,k,TB_PC_ABI,TB_PC_WEIGHTS,&scale))return 1;
 double input[TB_PC_INPUT];tb_me_result e;if(!tb_me_prepare(r,&b->normalizer,b->required,input)||!tb_me_infer(b,r,&e))return 1;
 return tb_pc_prepared(m,r,p,q,k,scale,input,TB_ME_INPUT,&e,0,out);
}
