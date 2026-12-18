#include "trading_bot/behavior_quote_replay.h"
#include <math.h>
static int pos(double x){return isfinite(x)&&x>0;}
static int nonneg(double x){return isfinite(x)&&x>=0;}
static int bps(double x){return nonneg(x)&&x<10000;}
static double liquidation(const tb_qr_state *s){return s->position.side==1?s->last.quote.bid:s->last.quote.ask;}
static int grid(double x,double tick){double n=x/tick;return pos(n)&&n<=0x1p52&&fabs(n-round(n))<=1e-7;}
int tb_qr_begin(const tb_qr_position *p,const tb_qr_policy *k,tb_qr_state *out){
 if(!p||!k||!out||!p->id||!p->revision||!p->opened_ms||p->deadline_ms<=p->opened_ms||p->deadline_ms>k->session_end_ms||(p->side!=1&&p->side!=-1)||!pos(p->entry)||!pos(p->sl)||!pos(p->tp)||!pos(p->qty)||p->side*(p->entry-p->sl)<=0||p->side*(p->tp-p->entry)<=0||!k->session_id||!k->max_gap_ms||!pos(k->tick)||!nonneg(k->min_distance)||!bps(k->round_trip_bps)||!bps(k->adverse_exit_bps)||!bps(k->amendment_bps))return 0;
 *out=(tb_qr_state){.position=*p,.policy=*k,.last_ms=p->opened_ms,.ready=1};return 1;
}
int tb_qr_unresolve(tb_qr_state *s,unsigned reason){
 if(!s||!s->ready||s->result.status!=TB_QR_ACTIVE||reason<TB_QR_GAP||reason>TB_QR_NATIVE_ERROR)return 0;
 s->result.status=TB_QR_UNRESOLVED;s->result.reason=reason;return 1;
}
static int finish(tb_qr_state *s,unsigned reason,double base){
 const tb_qr_position *p=&s->position;const tb_qr_policy *k=&s->policy;
 double fill=base*(1-p->side*k->adverse_exit_bps/10000),cost=p->entry*(k->round_trip_bps+(double)s->result.updates*k->amendment_bps)/10000;
 double unit=p->side*(fill-p->entry)-cost,net=10000*(unit/p->entry),currency=unit*p->qty;
 if(!pos(fill)||!nonneg(cost)||!isfinite(net)||!isfinite(currency))return tb_qr_unresolve(s,TB_QR_NATIVE_ERROR);
 s->result.status=TB_QR_CLOSED;s->result.reason=reason;s->result.close_ms=s->last_ms;s->result.fill=fill;s->result.cost_per_unit=cost;s->result.net_bps=net;s->result.net_currency=currency;return 1;
}
static int step(tb_qr_state *s,const tb_qr_event *e,uint64_t seq,unsigned mode){
 if(!s||!s->ready||s->result.status!=TB_QR_ACTIVE||!e||!tb_quote_valid(&e->quote)||e->quote.timestamp_ms<s->last_ms||e->halted>1||(s->sequence_mode&&s->sequence_mode!=mode)||(!s->sequence_mode&&e->quote.timestamp_ms==s->last_ms)||(mode==1&&e->quote.timestamp_ms==s->last_ms))return 0;
 if(mode==2){
  if(!seq||(s->sequence_mode&&seq<=s->last_sequence))return 0;
  if(s->sequence_mode&&seq-s->last_sequence!=1)return tb_qr_unresolve(s,TB_QR_GAP);
 }
 if(e->session_id!=s->policy.session_id||e->quote.timestamp_ms>s->policy.session_end_ms||e->quote.timestamp_ms-s->last_ms>s->policy.max_gap_ms)return tb_qr_unresolve(s,TB_QR_GAP);
 s->last=*e;s->last_ms=e->quote.timestamp_ms;s->amended=0;s->sequence_mode=mode;s->last_sequence=seq;
 const tb_qr_position *p=&s->position;double x=liquidation(s);int d=p->side;
 if(d*(x-p->sl)<=0)return finish(s,TB_QR_STOP,x);
 if(d*(x-p->tp)>=0)return finish(s,TB_QR_TARGET,p->tp);
 if(e->halted)return finish(s,TB_QR_HALT,x);
 if(s->last_ms>=p->deadline_ms)return finish(s,TB_QR_DEADLINE,x);
 if(e->band_origin!=s->last_ms/60000||!pos(e->lower)||!pos(e->upper)||e->lower>=e->upper||(d==1?x<=e->lower:x>=e->upper))return finish(s,TB_QR_BAND,x);
 return 1;
}
int tb_qr_step(tb_qr_state *s,const tb_qr_event *e){return step(s,e,0,1);}
int tb_qr_step_seq(tb_qr_state *s,const tb_qr_event *e,uint64_t sequence){return step(s,e,sequence,2);}
int tb_qr_anchor(tb_qr_state *s,uint64_t seq){
 if(!s||!s->ready||!seq||seq==UINT64_MAX||s->sequence_mode||s->result.status!=TB_QR_ACTIVE||s->last_ms!=s->position.opened_ms||s->last.quote.timestamp_ms)return 0;
 s->sequence_mode=2;s->last_sequence=seq;return 1;
}
int tb_qr_amend(tb_qr_state *s,uint64_t revision,uint64_t until,double sl,double tp,unsigned ack){
 if(!s||!s->ready||s->result.status!=TB_QR_ACTIVE||!s->last.quote.timestamp_ms||s->amended||ack<TB_QR_ACCEPT||ack>TB_QR_UNKNOWN)return 0;
 tb_qr_position *p=&s->position;double x=liquidation(s);int d=p->side;
 if(revision!=p->revision||revision==UINT64_MAX||until<=s->last_ms||until>=p->deadline_ms||until/60000!=s->last_ms/60000||!pos(sl)||!pos(tp)||(sl==p->sl&&tp==p->tp)||d*(sl-p->sl)<0||d*(x-sl)<=0||d*(tp-x)<=0||d*(x-sl)<s->policy.min_distance||d*(tp-x)<s->policy.min_distance||(sl!=p->sl&&!grid(sl,s->policy.tick))||(tp!=p->tp&&!grid(tp,s->policy.tick)))return 0;
 s->amended=1;
 if(ack==TB_QR_UNKNOWN)return tb_qr_unresolve(s,TB_QR_ACK_UNKNOWN);
 if(ack==TB_QR_REJECT){s->result.rejected++;return 1;}
 p->sl=sl;p->tp=tp;p->revision++;s->result.updates++;return 1;
}
int tb_qr_close(tb_qr_state *s){
 if(!s||!s->ready||s->result.status!=TB_QR_ACTIVE||!s->last.quote.timestamp_ms)return 0;
 return finish(s,TB_QR_CONSULTANT,liquidation(s));
}
