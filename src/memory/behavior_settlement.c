#include "trading_bot/behavior_settlement.h"
#include <math.h>
#include <float.h>
#include <string.h>
_Static_assert(sizeof(double)==8&&DBL_MANT_DIG==53&&DBL_MAX_EXP==1024,"binary64 required");
static int pos(double x){return isfinite(x)&&x>0;}
int tb_mb_settle_plan(const tb_mb_benchmark *b,const tb_mb_execution *e,tb_mb_settlement *out){
 if(!b||!e||!out||e->capture_id!=b->forecast.capture_id||!e->sequence||e->closed_ms<=e->opened_ms||e->accepted_updates>e->revision||!tb_mb_matches(b,e->node_id,e->position_id,e->revision,e->source_id,e->instrument_id,e->opened_ms,b->binding.deadline_ms,e->side,e->entry)||e->accepted_updates>e->revision-b->binding.initial_revision||(e->kind!=TB_MB_EXEC_ACTUAL&&e->kind!=TB_MB_EXEC_REPLAY)||e->reconciled>1||e->trace_verified>1||e->durable>1||(e->kind==TB_MB_EXEC_ACTUAL&&e->reconciled!=1)||(e->kind==TB_MB_EXEC_REPLAY&&e->reconciled)||!pos(e->exit)||!pos(e->qty)||!isfinite(e->cost_per_unit)||e->cost_per_unit<0)return 0;
 double unit=(e->side==1?e->exit-e->entry:e->entry-e->exit)-e->cost_per_unit;
 tb_mb_settlement z={.net_bps=10000*(unit/e->entry),.net_currency=unit*e->qty,.late=e->closed_ms>b->binding.deadline_ms};
 if(!isfinite(z.net_bps)||!isfinite(z.net_currency))return 0;
 z.disposition=z.net_bps>0?TB_MB_SETTLE_POSITIVE:TB_MB_SETTLE_REJECT;
 z.learning_candidate=e->kind==TB_MB_EXEC_ACTUAL&&e->trace_verified&&e->durable&&!z.late;
 z.native_eligible=b->forecast.ratio_version==1&&e->kind==TB_MB_EXEC_ACTUAL&&e->trace_verified&&e->durable&&(!z.late||z.disposition==TB_MB_SETTLE_REJECT);
 *out=z;return 1;
}
static void u(unsigned char **p,uint64_t x){for(unsigned i=0;i<8;i++)(*p)[i]=(unsigned char)(x>>(8*i));*p+=8;}
static void d(unsigned char **p,double x){uint64_t v;x=x==0?0:x;memcpy(&v,&x,8);u(p,v);}
int tb_mb_settle_pack(const tb_mb_benchmark *b,const tb_mb_execution *e,unsigned char *out,size_t n){
 tb_mb_settlement z;if(!out||n!=TB_MB_SETTLEMENT_BYTES||!tb_mb_settle_plan(b,e,&z))return 0;
 memcpy(out,"TBMBSET1",8);unsigned char *p=out+8;
 const uint64_t v[]={e->capture_id,e->node_id,e->position_id,e->source_id,e->instrument_id,e->sequence,e->opened_ms,e->closed_ms,e->revision,e->accepted_updates,e->kind,e->reconciled,e->trace_verified,e->durable,e->side,z.disposition,z.native_eligible,z.late,z.learning_candidate};
 for(unsigned i=0;i<19;i++)u(&p,v[i]);
 d(&p,e->entry);d(&p,e->exit);d(&p,e->qty);d(&p,e->cost_per_unit);d(&p,z.net_bps);
 return (size_t)(p-out)==n;
}
