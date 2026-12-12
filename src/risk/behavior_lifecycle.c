#include "trading_bot/behavior_lifecycle.h"
#include <string.h>
static int same_position(const tb_mb_lifecycle *s,const tb_pc_position *p){
 const tb_mb_benchmark *b=&s->benchmark;
 return p&&(p->side==1||p->side==-1)&&p->revision==s->revision&&p->sl==s->sl&&p->tp==s->tp&&tb_mb_matches(b,b->binding.node_id,p->id,p->revision,b->forecast.source_id,b->forecast.instrument_id,p->opened_ms,p->deadline_ms,p->side==1?1u:2u,p->entry);
}
int tb_mb_life_begin(const tb_mb_forecast_query *q,const tb_mb_analogue *library,size_t n,const tb_mb_analogue_policy *ap,const tb_mb_binding *binding,const tb_cal_observer *observer,unsigned mode,tb_mb_lifecycle *out,tb_mb_analogue_trace *trace){
 if(!q||!binding||!observer||!out||!trace||mode>TB_MB_COMBINED||!q->entry||observer->calendar.index>=observer->calendar.n||!observer->calendar.sessions||q->session_end>UINT64_MAX/60000||binding->deadline_ms>q->session_end*60000)return TB_MB_LIFE_INVALID;
 const tb_open_interval *session=&observer->calendar.sessions[observer->calendar.index];
 uint64_t t=observer->calendar.book.last;
 if(t<=session->start||t>=session->end||q->session_end>session->end||q->entry->ratios.origin!=t||q->reference!=observer->calendar.book.price)return TB_MB_LIFE_INVALID;
 tb_cal_packet p;unsigned char a[TB_CAL_RATIO_BYTES],b[TB_CAL_RATIO_BYTES];
 if(!tb_cal_observer_packet(observer,50,&p)||!tb_cal_pack(&p,a,sizeof a)||!tb_cal_pack(q->entry,b,sizeof b)||memcmp(a,b,sizeof a))return TB_MB_LIFE_INVALID;
 tb_mb_forecast f;tb_mb_analogue_trace z;
 int status=tb_mb_forecast_analogues(q,library,n,ap,&f,&z);
 if(status!=TB_MB_FORECAST_READY)return status==TB_MB_FORECAST_HOLD?TB_MB_LIFE_HOLD:TB_MB_LIFE_INVALID;
 tb_mb_lifecycle s={0};
 if(!tb_mb_seal(&f,binding,&s.benchmark)||!tb_mb_replay_start(&s.benchmark,observer,&s.clock))return TB_MB_LIFE_INVALID;
 s.revision=binding->initial_revision;s.sl=binding->sl;s.tp=binding->tp;s.mode=mode;s.ready=1;s.last_event=binding->opened_ms;
 *out=s;*trace=z;return TB_MB_LIFE_READY;
}
int tb_mb_life_fork(const tb_mb_lifecycle *initial,unsigned mode,tb_mb_lifecycle *out){
 if(!initial||!out||initial==out||mode>TB_MB_COMBINED||!initial->ready||initial->finished||initial->pending||initial->reconcile||initial->exit_requested||initial->evidence_gap||initial->accepted_updates||initial->last_compared||initial->clock.held||initial->clock.last!=initial->clock.origin||initial->clock.origin!=initial->benchmark.forecast.origin||initial->last_event!=initial->benchmark.binding.opened_ms||initial->revision!=initial->benchmark.binding.initial_revision||initial->sl!=initial->benchmark.binding.sl||initial->tp!=initial->benchmark.binding.tp)return 0;
 *out=*initial;out->mode=mode;return 1;
}
int tb_mb_life_step(tb_mb_lifecycle *s,const tb_cal_observer *observer,uint64_t observed_ms,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_mb_route *out){
 if(!s||!s->ready||s->finished||s->pending||s->reconcile||s->exit_requested||!q||!out||!observer||min<50||!same_position(s,p)||q->now_ms<=s->last_event||observed_ms>q->now_ms||observed_ms/60000!=q->now_ms/60000||observer->calendar.book.last!=observed_ms/60000||observer->calendar.book.last<=s->clock.last)return 0;
 tb_mb_route z={.mode=s->mode,.shadow_only=1};
 if(!tb_pc_guard(p,q,k,&z.guard))return 0;
 if(z.guard.action==TB_PC_CLOSE){
  z.action=TB_MB_ROUTE_CLOSE;s->exit_requested=1;s->last_event=q->now_ms;*out=z;return 1;
 }
 /* State is staged until all component calls succeed. */
 tb_mb_replay_clock clock=s->clock;
 tb_mb_observation obs;tb_cal_packet packet;
 int rs=clock.held?TB_MB_REPLAY_DATA_HOLD:tb_mb_replay_step(&clock,observer,&s->benchmark,p->revision,observed_ms,min,&obs);
 if(rs==TB_MB_REPLAY_INVALID)return 0;
 unsigned gap=s->evidence_gap;
 uint64_t compared=s->last_compared;
 if(rs==TB_MB_REPLAY_DATA_HOLD||rs==TB_MB_REPLAY_CLOSURE_HOLD){
  gap=1;
 }else{
  int have=tb_cal_observer_packet(observer,min,&packet);
  const tb_mb_observation *o=rs==TB_MB_REPLAY_OBSERVATION?&obs:0;
  if(!tb_mb_route_calendar(s->mode,&s->benchmark,&clock,o,compared,mp,model,bank,have?&packet:0,p,q,k,&z))return 0;
  if(rs==TB_MB_REPLAY_NO_PACKET||!have)gap=1;
  if(rs==TB_MB_REPLAY_OBSERVATION&&(s->mode==TB_MB_ONLY||s->mode==TB_MB_COMBINED)){
   if(z.mbv_available&&z.mbv.evidence_status==TB_MB_COMPARED)compared=obs.origin;
   else gap=1;
  }
  /* A later good knot cannot erase a previous missing checkpoint. */
  if(gap&&s->mode==TB_MB_COMBINED&&z.action==TB_MB_ROUTE_PC)z.action=TB_MB_ROUTE_KEEP;
 }
 s->clock=clock;s->evidence_gap=gap;s->last_compared=compared;s->last_event=q->now_ms;
 if(z.action==TB_MB_ROUTE_CLOSE)s->exit_requested=1;
 if(z.action==TB_MB_ROUTE_PROTECT||z.action==TB_MB_ROUTE_PC){s->pending=1;s->proposal=z;}
 *out=z;return 1;
}
int tb_mb_life_ack(tb_mb_lifecycle *s,unsigned ack,uint64_t at,uint64_t revision,double sl,double tp){
 if(!s||!s->ready||!s->pending||s->finished||s->reconcile||ack<TB_MB_ACK_ACCEPT||ack>TB_MB_ACK_UNKNOWN||at<s->last_event)return 0;
 const tb_mb_route *z=&s->proposal;
 uint64_t until=z->action==TB_MB_ROUTE_PROTECT?z->mbv.valid_until_ms:z->pc.valid_until_ms;
 double a=z->action==TB_MB_ROUTE_PROTECT?z->mbv.sl:z->pc.sl,b=z->action==TB_MB_ROUTE_PROTECT?z->mbv.tp:z->pc.tp;
 if(ack==TB_MB_ACK_ACCEPT){
  if(at>until||s->revision==UINT64_MAX||revision!=s->revision+1||sl!=a||tp!=b)return 0;
  s->revision=revision;s->sl=sl;s->tp=tp;s->accepted_updates++;
 }else if(ack==TB_MB_ACK_REJECT){
  if(revision!=s->revision||sl!=s->sl||tp!=s->tp)return 0;
 }else s->reconcile=1;
 s->pending=0;s->last_event=at;return 1;
}
int tb_mb_life_finish(tb_mb_lifecycle *s,const tb_mb_execution *e,tb_mb_settlement *out,unsigned char *wire,size_t n){
 if(!s||!s->ready||s->pending||s->reconcile||s->finished||!e||!out||!wire||n!=TB_MB_SETTLEMENT_BYTES||e->kind!=TB_MB_EXEC_REPLAY||e->reconciled||e->revision!=s->revision||e->accepted_updates!=s->accepted_updates||e->closed_ms<s->last_event)return 0;
 tb_mb_settlement z;if(!tb_mb_settle_plan(&s->benchmark,e,&z)||!tb_mb_settle_pack(&s->benchmark,e,wire,n))return 0;
 s->finished=1;*out=z;return 1;
}
