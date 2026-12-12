#include "trading_bot/behavior_router.h"
int tb_mb_route_position(unsigned mode,const tb_mb_benchmark *b,const tb_mb_observation *o,uint64_t last_origin,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_ratio_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_mb_route *out){
 if(!out||mode>TB_MB_COMBINED)return 0;
 tb_mb_route z={.mode=mode,.shadow_only=1};
 if(!tb_pc_guard(p,q,k,&z.guard))return 0;
 if(z.guard.action==TB_PC_CLOSE){z.action=TB_MB_ROUTE_CLOSE;*out=z;return 1;}
 if(mode==TB_MB_ONLY||mode==TB_MB_COMBINED){
  if(b&&o&&q->quote.timestamp_ms>=o->observed_ms&&tb_mb_matches(b,o->node_id,p->id,p->revision,o->source_id,o->instrument_id,p->opened_ms,p->deadline_ms,p->side==1?1u:2u,p->entry)){
   tb_mb_live l={.revision=p->revision,.now_ms=q->now_ms,.quote_ms=q->quote.timestamp_ms,.state_ms=p->asof_ms,.acknowledged=p->protected_ack,.bid=q->quote.bid,.ask=q->quote.ask,.sl=p->sl,.tp=p->tp,.tick=q->tick,.min_distance=q->min_distance};
   z.mbv_available=(unsigned)tb_mb_protect(b,o,last_origin,&l,mp,&z.mbv);
  }
  /* Invalid or absent MBV evidence is explicit; do not extend protection
   * using a different mechanism on the combined route in that state. */
 }
 if((mode==TB_MB_PC_ONLY||mode==TB_MB_COMBINED)&&r&&r->version==TB_RATIO_VERSION&&model&&bank){
  z.pc_available=(unsigned)tb_pc_consult(model,bank,r,p,q,k,&z.pc);
 }
 if(z.pc_available&&z.pc.action==TB_PC_CLOSE)z.action=TB_MB_ROUTE_CLOSE;
 else if(z.mbv_available&&z.mbv.action!=TB_MB_KEEP)z.action=TB_MB_ROUTE_PROTECT;
 else if(z.pc_available&&(mode==TB_MB_PC_ONLY||z.mbv_available)&&(z.pc.action==TB_PC_PAIR||z.pc.action==TB_PC_EXTEND))z.action=TB_MB_ROUTE_PC;
 *out=z;return 1;
}
