#include "trading_bot/behavior_paired_replay.h"
#include <math.h>
#include <string.h>
_Static_assert(TB_MB_FIXED==0&&TB_MB_PC_ONLY==1&&TB_MB_ONLY==2&&TB_MB_COMBINED==3,"arm order");
_Static_assert((int)TB_QR_ACCEPT==(int)TB_MB_ACK_ACCEPT&&(int)TB_QR_REJECT==(int)TB_MB_ACK_REJECT&&(int)TB_QR_UNKNOWN==(int)TB_MB_ACK_UNKNOWN,"ack ABI");
static void fail(tb_mb_arm *a){
 uint64_t updates=a->execution.result.updates,rejected=a->execution.result.rejected;
 a->execution.result=(tb_qr_result){.status=TB_QR_UNRESOLVED,.reason=TB_QR_NATIVE_ERROR,.updates=updates,.rejected=rejected};
 a->settled=0;memset(&a->settlement,0,sizeof a->settlement);memset(a->wire,0,sizeof a->wire);
}
static void settle(tb_mb_arm *a){
 const tb_qr_position *p=&a->execution.position;const tb_qr_result *r=&a->execution.result;
 const tb_mb_benchmark *b=&a->life.benchmark;
 if(r->status!=TB_QR_CLOSED)return;
 tb_mb_execution e={.capture_id=b->forecast.capture_id,.node_id=b->binding.node_id,.position_id=p->id,.source_id=b->forecast.source_id,.instrument_id=b->forecast.instrument_id,.sequence=1,.opened_ms=p->opened_ms,.closed_ms=r->close_ms,.revision=p->revision,.accepted_updates=r->updates,.kind=TB_MB_EXEC_REPLAY,.side=p->side==1?1u:2u,.entry=p->entry,.exit=r->fill,.qty=p->qty,.cost_per_unit=r->cost_per_unit};
 if(!tb_mb_life_finish(&a->life,&e,&a->settlement,a->wire,sizeof a->wire)||a->settlement.native_eligible||a->settlement.learning_candidate||a->settlement.net_bps!=r->net_bps||a->settlement.net_currency!=r->net_currency){fail(a);return;}
 a->settled=1;
}
int tb_mb_pair_begin(tb_mb_pair *s,const tb_mb_lifecycle *initial,const tb_qr_policy *policy,double qty){
 if(!s||!initial||!policy)return 0;
 const tb_mb_binding *b=&initial->benchmark.binding;
 if(b->side!=1&&b->side!=2)return 0;
 tb_qr_position p={.id=b->position_id,.revision=b->initial_revision,.opened_ms=b->opened_ms,.deadline_ms=b->deadline_ms,.side=b->side==1?1:-1,.entry=b->entry,.sl=b->sl,.tp=b->tp,.qty=qty};
 tb_qr_state q;if(!tb_qr_begin(&p,policy,&q))return 0;
 s->ready=0;s->ended=0;
 for(unsigned i=0;i<TB_MB_ARMS;i++){
  tb_mb_arm *a=&s->arm[i];
  if(!tb_mb_life_fork(initial,i,&a->life))return 0;
  a->execution=q;a->settled=0;a->coverage=(tb_mb_coverage){0};memset(&a->settlement,0,sizeof a->settlement);memset(a->wire,0,sizeof a->wire);
 }
 s->last_ms=p.opened_ms;s->last_sequence=0;s->sequence_mode=0;s->ready=1;return 1;
}
int tb_mb_pair_anchor(tb_mb_pair *s,uint64_t seq){
 if(!s||!s->ready||s->ended||s->sequence_mode||!seq||seq==UINT64_MAX)return 0;
 tb_qr_state q[TB_MB_ARMS];
 for(unsigned i=0;i<TB_MB_ARMS;i++){q[i]=s->arm[i].execution;if(!tb_qr_anchor(&q[i],seq))return 0;}
 for(unsigned i=0;i<TB_MB_ARMS;i++)s->arm[i].execution=q[i];
 s->sequence_mode=2;s->last_sequence=seq;return 1;
}
static void decide(tb_mb_arm *a,const tb_cal_observer *observer,const tb_qr_event *event,unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_policy *pc){
 tb_qr_state *s=&a->execution;
 const tb_qr_position *p=&s->position;const tb_qr_policy *k=&s->policy;
 uint64_t now=event->quote.timestamp_ms;
 if(a->life.mode==TB_MB_FIXED||observer->calendar.book.last<=a->life.clock.last)return;
 tb_pc_position pos={.id=p->id,.revision=p->revision,.opened_ms=p->opened_ms,.deadline_ms=p->deadline_ms,.asof_ms=now,.side=p->side,.protected_ack=1,.entry=p->entry,.sl=p->sl,.tp=p->tp};
 tb_pc_market m={.quote=event->quote,.now_ms=now,.band_origin=event->band_origin,.halted=event->halted,.lower=event->lower,.upper=event->upper,.tick=k->tick,.min_distance=k->min_distance,.fee_bps=k->round_trip_bps,.slip_bps=k->adverse_exit_bps};
 tb_mb_route z;
 if(!tb_mb_life_step(&a->life,observer,now,min,mp,model,bank,&pos,&m,pc,&z)){fail(a);return;}
 if(a->life.mode==TB_MB_PC_ONLY||a->life.mode==TB_MB_COMBINED){
  if(z.pc_available)a->coverage.pc_evaluated++;
  else a->coverage.pc_unavailable++;
 }
 if(a->life.mode==TB_MB_ONLY||a->life.mode==TB_MB_COMBINED){
  uint64_t t=now/60000;
  for(unsigned j=0;j<TB_MB_KNOTS;j++){
   uint64_t d=a->life.benchmark.forecast.knot[j].wall_minutes;
   if(d&&a->life.benchmark.forecast.origin+d==t){
    if(z.mbv_available&&z.mbv.evidence_status==TB_MB_COMPARED)a->coverage.mbv_compared++;
    else a->coverage.mbv_missing++;
   }
  }
 }
 if(z.action==TB_MB_ROUTE_KEEP)return;
 if(z.action==TB_MB_ROUTE_CLOSE){if(!tb_qr_close(s)){fail(a);return;}settle(a);return;}
 if(z.action!=TB_MB_ROUTE_PC&&z.action!=TB_MB_ROUTE_PROTECT){fail(a);return;}
 double sl=z.action==TB_MB_ROUTE_PC?z.pc.sl:z.mbv.sl,tp=z.action==TB_MB_ROUTE_PC?z.pc.tp:z.mbv.tp;
 uint64_t revision=z.action==TB_MB_ROUTE_PC?z.pc.revision:z.mbv.revision;
 uint64_t until=z.action==TB_MB_ROUTE_PC?z.pc.valid_until_ms:z.mbv.valid_until_ms;
 /* Adapter tightens the expiry to the current minute and deadline. It
  * cannot extend a native proposal's validity. Atomic ack at now only. */
 uint64_t remaining=59999-now%60000,deadline=p->deadline_ms-now-1;
 if(remaining>deadline)remaining=deadline;
 if(until>now&&until-now>remaining)until=now+remaining;
 if(!tb_qr_amend(s,revision,until,sl,tp,ack)){
  /* An execution guard rejection is an explicit rejected amendment, not
   * an invented successful ack. Keep original levels in both states. */
  s->result.rejected++;s->amended=1;
  if(!tb_mb_life_ack(&a->life,TB_MB_ACK_REJECT,now,p->revision,p->sl,p->tp))fail(a);
  return;
 }
 if(!tb_mb_life_ack(&a->life,ack,now,p->revision,p->sl,p->tp))fail(a);
}
static int pair_step(tb_mb_pair *s,const tb_cal_observer *observer,const tb_quote *quote,uint64_t sequence,unsigned mode,uint64_t session_id,unsigned halted,unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_policy *pc){
 if(!s||!s->ready||s->ended||!observer||!tb_quote_valid(quote)||quote->timestamp_ms<s->last_ms||(!s->sequence_mode&&quote->timestamp_ms==s->last_ms)||(mode==1&&quote->timestamp_ms==s->last_ms)||(s->sequence_mode&&mode!=s->sequence_mode)||(mode==2&&(!sequence||(s->sequence_mode&&sequence<=s->last_sequence)))||halted>1||ack<TB_QR_ACCEPT||ack>TB_QR_UNKNOWN||min<50||!pc||!mp||observer->calendar.calendar_id!=s->arm[0].life.benchmark.forecast.calendar_id||observer->calendar.book.last>quote->timestamp_ms/60000)return 0;
 tb_qr_event event={.quote=*quote,.session_id=session_id,.halted=halted};
 tb_indicators band;
 if(tb_calendar_snapshot(&observer->calendar,0,&band)){event.band_origin=band.at;event.lower=band.lower;event.upper=band.upper;}
 for(unsigned i=0;i<TB_MB_ARMS;i++){
  tb_mb_arm *a=&s->arm[i];
  if(a->execution.result.status!=TB_QR_ACTIVE)continue;
  if(!(mode==2?tb_qr_step_seq(&a->execution,&event,sequence):tb_qr_step(&a->execution,&event))){fail(a);continue;}
  if(a->execution.result.status==TB_QR_CLOSED){settle(a);continue;}
  if(a->execution.result.status==TB_QR_ACTIVE)decide(a,observer,&event,ack,min,mp,model,bank,pc);
 }
 s->last_ms=quote->timestamp_ms;s->last_sequence=sequence;s->sequence_mode=mode;return 1;
}
int tb_mb_pair_step(tb_mb_pair *s,const tb_cal_observer *observer,const tb_quote *quote,uint64_t session_id,unsigned halted,unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_policy *pc){
 return pair_step(s,observer,quote,0,1,session_id,halted,ack,min,mp,model,bank,pc);
}
int tb_mb_pair_step_seq(tb_mb_pair *s,const tb_cal_observer *observer,const tb_quote *quote,uint64_t sequence,uint64_t session_id,unsigned halted,unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_policy *pc){
 return pair_step(s,observer,quote,sequence,2,session_id,halted,ack,min,mp,model,bank,pc);
}
int tb_mb_pair_end(tb_mb_pair *s,tb_mb_pair_result *out){
 if(!s||!s->ready||s->ended||!out)return 0;
 tb_mb_pair_result z={.complete=1,.evidence_complete=1};
 for(unsigned i=0;i<TB_MB_ARMS;i++){
  tb_mb_arm *a=&s->arm[i];
  if(a->execution.result.status==TB_QR_ACTIVE)tb_qr_unresolve(&a->execution,TB_QR_INCOMPLETE);
  z.result[i]=a->execution.result;z.coverage[i]=a->coverage;
  if(a->coverage.pc_unavailable||a->coverage.mbv_missing||a->life.evidence_gap)z.evidence_complete=0;
  if(!a->settled||z.result[i].status!=TB_QR_CLOSED)z.complete=0;
 }
 if(z.complete)for(unsigned i=0;i<TB_MB_ARMS;i++){z.delta_bps[i]=z.result[i].net_bps-z.result[0].net_bps;if(!isfinite(z.delta_bps[i])){z.complete=0;break;}}
 if(!z.complete){memset(z.delta_bps,0,sizeof z.delta_bps);z.evidence_complete=0;}
 s->ended=1;*out=z;return 1;
}
