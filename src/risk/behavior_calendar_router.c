#include "trading_bot/behavior_calendar_router.h"
#include <math.h>
static int clock_ok(const tb_mb_benchmark *b,const tb_mb_replay_clock *s,const tb_cal_packet *r,uint64_t now){
 if(!b||!s||!r||s->held||s->closures||s->closed_minutes||s->origin!=b->forecast.origin||s->last!=now||now<s->origin||s->trading_minutes!=now-s->origin||s->capture_id!=b->forecast.capture_id||s->node_id!=b->binding.node_id||s->position_id!=b->binding.position_id||s->source_id!=b->forecast.source_id||s->instrument_id!=b->forecast.instrument_id||s->calendar_id!=b->forecast.calendar_id||s->calendar_id!=r->calendar_id||r->ratios.origin!=now||s->initial_price!=b->forecast.reference||!isfinite(s->last_price)||s->last_price<=0||s->initial_closures!=r->closures||s->initial_resets!=r->resets)return 0;
 unsigned char wire[TB_CAL_RATIO_BYTES];return tb_cal_pack(r,wire,sizeof wire);
}
static int observation_ok(const tb_mb_observation *o,const tb_cal_packet *r,const tb_mb_replay_clock *s){
 if(!o||o->price!=s->last_price||o->origin!=r->ratios.origin||o->calendar_id!=r->calendar_id||o->ratio_version!=TB_CAL_RATIO_VERSION||o->trading_minutes!=s->trading_minutes||o->wall_minutes!=s->last-s->origin||o->closures!=s->closures)return 0;
 for(unsigned j=0;j<TB_MB_FRAMES;j++){if(o->mask[j]!=r->ratios.frame[j].mask)return 0;for(unsigned i=0;i<TB_MB_WIDTH;i++)if(o->ratio[j][i]!=r->ratios.frame[j].v[i])return 0;}
 return 1;
}
int tb_mb_route_calendar(unsigned mode,const tb_mb_benchmark *b,const tb_mb_replay_clock *s,const tb_mb_observation *o,uint64_t last_origin,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_cal_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_mb_route *out){
 if(!out||mode>TB_MB_COMBINED)return 0;
 tb_mb_route z={.mode=mode,.shadow_only=1};
 if(!tb_pc_guard(p,q,k,&z.guard))return 0;
 if(z.guard.action==TB_PC_CLOSE){z.action=TB_MB_ROUTE_CLOSE;*out=z;return 1;}
 if(mode==TB_MB_FIXED){*out=z;return 1;}
 uint64_t now=q->now_ms/60000;
 int identity=b&&b->forecast.ratio_version==TB_CAL_RATIO_VERSION&&tb_mb_matches(b,b->binding.node_id,p->id,p->revision,b->forecast.source_id,b->forecast.instrument_id,p->opened_ms,p->deadline_ms,p->side==1?1u:2u,p->entry);
 int valid=identity&&clock_ok(b,s,r,now);
 int have=valid&&observation_ok(o,r,s);
 if((mode==TB_MB_ONLY||mode==TB_MB_COMBINED)&&have){
  if(!tb_mb_route_position(TB_MB_ONLY,b,o,last_origin,mp,0,0,0,p,q,k,&z))return 0;
  z.mode=mode;
 }
 if((mode==TB_MB_PC_ONLY||mode==TB_MB_COMBINED)&&identity&&r&&r->calendar_id==b->forecast.calendar_id){
  if(!tb_pc2_consult(model,bank,r,p,q,k,&z.pc_available,&z.pc))return 0;
 }
 int allow=mode==TB_MB_PC_ONLY;
 if(mode==TB_MB_COMBINED&&valid){
  uint64_t prior=0;unsigned due=0;
  for(unsigned i=0;i<TB_MB_KNOTS;i++)if(b->forecast.knot[i].wall_minutes){
   uint64_t t=b->forecast.origin+b->forecast.knot[i].wall_minutes;
   if(t<now)prior=t;
   if(t==now)due=1;
  }
  allow=last_origin==prior&&(!due?(!o||(have&&z.mbv_available&&z.mbv.evidence_status==TB_MB_NOT_DUE)):(have&&z.mbv_available&&z.mbv.evidence_status==TB_MB_COMPARED));
 }
 if(z.pc_available&&z.pc.action==TB_PC_CLOSE)z.action=TB_MB_ROUTE_CLOSE;
 else if(z.action!=TB_MB_ROUTE_PROTECT&&z.pc_available&&allow&&(z.pc.action==TB_PC_PAIR||z.pc.action==TB_PC_EXTEND))z.action=TB_MB_ROUTE_PC;
 *out=z;return 1;
}
