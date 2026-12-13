#ifndef TB_BEHAVIOR_REPLAY_RECEIPT_H
#define TB_BEHAVIOR_REPLAY_RECEIPT_H
/* Dev-only native settlement export. The caller authenticates and freezes
 * candidate, configuration, parent and segment before invoking this API.
 * No signing, source authentication, training or order authority. */
#include "trading_bot/behavior_stream_replay.h"
#include <float.h>
#include <math.h>
#include <string.h>
#include <openssl/evp.h>

#define TB_MB_RECEIPT_BYTES 312u
typedef struct {
 unsigned char candidate[32], manifest[32], config[32], segment[32];
 uint64_t parent_entry_sequence;
} tb_mb_receipt_binding;

static inline void tb_mb_receipt_u64(unsigned char *dst,uint64_t x){
 for(unsigned i=0;i<8;i++)dst[i]=(unsigned char)(x>>(8*i));
}
static inline int tb_mb_receipt_pin(const unsigned char *p){
 unsigned x=0;for(unsigned i=0;i<32;i++)x|=p[i];return x!=0;
}
/* Hash the complete seekable segment, then reset it for native consumption.
 * Recheck after replay. Caller still must prevent concurrent mutation. */
static inline int tb_mb_receipt_hash(FILE *f,unsigned char hash[32]){
 unsigned char buf[8192];unsigned n=0;size_t got;
 if(!f||fseek(f,0,SEEK_SET))return 0;
 EVP_MD_CTX *ctx=EVP_MD_CTX_new();if(!ctx)return 0;
 int ok=EVP_DigestInit_ex(ctx,EVP_sha256(),0)==1;
 while(ok&&(got=fread(buf,1,sizeof buf,f))!=0)
  ok=EVP_DigestUpdate(ctx,buf,got)==1;
 if(ferror(f))ok=0;
 if(ok)ok=EVP_DigestFinal_ex(ctx,hash,&n)==1&&n==32;
 EVP_MD_CTX_free(ctx);
 return fseek(f,0,SEEK_SET)==0&&ok;
}
/* Canonical little-endian TBMBREC1: 4 SHA256 pins, six uint64 fields,
 * then 4 fixed-order arm records (status, reason, close_ms, net_bps).
 * An incomplete/evidence-missing replay emits no receipt. On short write,
 * caller must discard the entire output. No padding or host struct dumps. */
static inline int tb_mb_stream_run_receipt(FILE *file,const tb_mb_stream_plan *p,
 tb_cal_observer *o,const tb_mb_lifecycle *initial,const tb_qr_policy *k,double qty,
 unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,
 const tb_me_bank *bank,const tb_pc_policy *pc,tb_mb_pair *pair,
 const tb_mb_receipt_binding *bind,FILE *sink){
 _Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,
                "binary64 required");
 if(!file||!sink||file==sink||!p||!initial||!bind||
    !bind->parent_entry_sequence||bind->parent_entry_sequence<p->entry_sequence||
    !tb_mb_receipt_pin(bind->candidate)||!tb_mb_receipt_pin(bind->manifest)||
    !tb_mb_receipt_pin(bind->config)||!tb_mb_receipt_pin(bind->segment))return 0;
 const uint64_t opened=initial->benchmark.binding.opened_ms;
 const uint64_t deadline=initial->benchmark.binding.deadline_ms;
 if(opened>=deadline||p->end>UINT64_MAX/60000||deadline>p->end*60000)return 0;
 unsigned char actual[32];
 if(!tb_mb_receipt_hash(file,actual)||memcmp(actual,bind->segment,32))return 0;
 tb_mb_pair_result r;
 if(!tb_mb_stream_run(file,p,o,initial,k,qty,ack,min,mp,model,bank,pc,pair,&r)||
    !r.complete||!r.evidence_complete||!pair->ended||
    !tb_mb_receipt_hash(file,actual)||memcmp(actual,bind->segment,32))return 0;
 unsigned char wire[TB_MB_RECEIPT_BYTES]={0};
 memcpy(wire,"TBMBREC1",8);
 memcpy(wire+8,bind->candidate,32);memcpy(wire+40,bind->manifest,32);
 memcpy(wire+72,bind->config,32);memcpy(wire+104,bind->segment,32);
 const uint64_t fields[]={bind->parent_entry_sequence,p->entry_sequence,p->source_id,
                          p->instrument_id,opened,deadline};
 for(unsigned i=0;i<6;i++)tb_mb_receipt_u64(wire+136+8*i,fields[i]);
 for(unsigned i=0;i<TB_MB_ARMS;i++){
  const tb_qr_result *a=&r.result[i];uint64_t bits;
  if(!pair->arm[i].settled||a->status!=TB_QR_CLOSED||a->reason<TB_QR_STOP||
     a->reason>TB_QR_CONSULTANT||a->close_ms<opened||a->close_ms>deadline||
     !isfinite(a->net_bps))return 0;
  double net=a->net_bps==0?0:a->net_bps;
  memcpy(&bits,&net,sizeof bits);
  unsigned char *q=wire+184+32*i;
  tb_mb_receipt_u64(q,a->status);tb_mb_receipt_u64(q+8,a->reason);
  tb_mb_receipt_u64(q+16,a->close_ms);tb_mb_receipt_u64(q+24,bits);
 }
 return fwrite(wire,1,sizeof wire,sink)==sizeof wire && fflush(sink)==0;
}
#endif
