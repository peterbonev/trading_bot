#ifndef TB_BEHAVIOR_REPLAY_RECEIPT_V2_H
#define TB_BEHAVIOR_REPLAY_RECEIPT_V2_H
#include "trading_bot/behavior_replay_receipt.h"
#define TB_MB_RECEIPT_V2_BYTES 472u
/* Research-only versioned export. V1 ABI and old labels remain unchanged.
 * Costs and net are the original replay values, NOT funding-adjusted labels.
 * Caller discards output on error and authenticates immutable inputs. */
static inline int tb_mb_stream_run_receipt_v2(FILE *file,const tb_mb_stream_plan *p,
 tb_cal_observer *o,const tb_mb_lifecycle *initial,const tb_qr_policy *k,double qty,
 unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,
 const tb_me_bank *bank,const tb_pc_policy *pc,tb_mb_pair *pair,
 const tb_mb_receipt_binding *bind,FILE *sink){
 _Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
 if(!file||!sink||file==sink||!p||!initial||!bind||!pair||
    !p->entry_sequence||p->entry_sequence>=p->expected_rows||
    bind->parent_entry_sequence<p->entry_sequence||
    !tb_mb_receipt_pin(bind->candidate)||!tb_mb_receipt_pin(bind->manifest)||
    !tb_mb_receipt_pin(bind->config)||!tb_mb_receipt_pin(bind->segment))return 0;
 uint64_t offset=bind->parent_entry_sequence-p->entry_sequence;
 if(offset>UINT64_MAX-p->expected_rows)return 0;
 uint64_t opened=initial->benchmark.binding.opened_ms,deadline=initial->benchmark.binding.deadline_ms;
 if(opened>=deadline||p->end>UINT64_MAX/60000||deadline>p->end*60000)return 0;
 unsigned char actual[32];
 if(!tb_mb_receipt_hash(file,actual)||memcmp(actual,bind->segment,32))return 0;
 tb_mb_pair_result r;
 if(!tb_mb_stream_run(file,p,o,initial,k,qty,ack,min,mp,model,bank,pc,pair,&r)||
    !r.complete||!r.evidence_complete||!pair->ended||
    !tb_mb_receipt_hash(file,actual)||memcmp(actual,bind->segment,32))return 0;
 unsigned char wire[TB_MB_RECEIPT_V2_BYTES]={0};
 memcpy(wire,"TBMBREC2",8);
 memcpy(wire+8,bind->candidate,32);memcpy(wire+40,bind->manifest,32);
 memcpy(wire+72,bind->config,32);memcpy(wire+104,bind->segment,32);
 const uint64_t fields[]={bind->parent_entry_sequence,p->entry_sequence,p->source_id,p->instrument_id,opened,deadline};
 for(unsigned i=0;i<6;i++)tb_mb_receipt_u64(wire+136+8*i,fields[i]);
 for(unsigned i=0;i<TB_MB_ARMS;i++){
  const tb_qr_result *a=&r.result[i];const tb_qr_state *s=&pair->arm[i].execution;
  uint64_t seq=s->last_sequence;
  if(!pair->arm[i].settled||a->status!=TB_QR_CLOSED||a->reason<TB_QR_STOP||a->reason>TB_QR_CONSULTANT||
     s->result.status!=TB_QR_CLOSED||s->sequence_mode!=2||seq<=p->entry_sequence||seq>p->expected_rows||
     s->last_ms!=a->close_ms||s->last.quote.timestamp_ms!=a->close_ms||
     a->close_ms<opened||a->close_ms>deadline||!isfinite(a->fill)||a->fill<=0||
     !isfinite(a->cost_per_unit)||a->cost_per_unit<0||!isfinite(a->net_bps))return 0;
  unsigned char *q=wire+184+72*i;
  const uint64_t u[]={a->status,a->reason,a->close_ms,seq,offset+seq,a->updates};
  for(unsigned j=0;j<6;j++)tb_mb_receipt_u64(q+8*j,u[j]);
  const double v[]={a->fill,a->cost_per_unit==0?0:a->cost_per_unit,a->net_bps==0?0:a->net_bps};
  for(unsigned j=0;j<3;j++){uint64_t bits;memcpy(&bits,&v[j],8);tb_mb_receipt_u64(q+48+8*j,bits);}
 }
 return fwrite(wire,1,sizeof wire,sink)==sizeof wire&&fflush(sink)==0;
}
#endif
