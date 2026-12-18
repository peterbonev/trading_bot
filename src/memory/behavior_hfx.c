#include "trading_bot/behavior_hfx.h"
#include <string.h>
HRStatus tb_mb_hfx_settle_v1(HRNodeForest *f,const tb_mb_benchmark *b,const tb_mb_execution *e,const tb_ratio_packet *original,const unsigned char digest[32]){
 if(!f||!b||!e||!original||!digest)return HR_ERR_NULL;
 tb_mb_settlement z;
 if(b->forecast.ratio_version!=TB_RATIO_VERSION||original->version!=TB_RATIO_VERSION||original->origin!=b->forecast.origin||memcmp(digest,b->forecast.entry_digest,32)||!tb_mb_settle_plan(b,e,&z)||!z.native_eligible||e->closed_ms/60000<=b->forecast.origin)return HR_ERR_INVALID;
 unsigned char wire[TB_RATIO_WIRE_BYTES];if(!tb_ratio_pack(original,wire,sizeof wire))return HR_ERR_INVALID;
 HRForestState s;HRStatus st=hr_nf_state(f,&s);if(st!=HR_OK)return st;
 HRForestEvidence ev;st=hr_nf_evidence(f,e->node_id,&ev);if(st!=HR_OK)return st;
 if(ev.origin!=b->forecast.origin||ev.generation!=b->forecast.generation||ev.ref.identity.node_id!=e->node_id)return HR_ERR_INVALID;
 const HRNodeStore *store;HRNodeMembership view;st=hr_nf_view(f,s.last_time,&store,&view);if(st!=HR_OK)return st;
 const unsigned char *raw;size_t n;st=hr_node_store_read(store,&ev.ref,&raw,&n);if(st!=HR_OK)return st;
 if(n!=sizeof wire||memcmp(raw,wire,n))return HR_ERR_INVALID;
 return hr_nf_settle(f,e->node_id,e->sequence,e->closed_ms/60000,z.net_bps/10000);
}
