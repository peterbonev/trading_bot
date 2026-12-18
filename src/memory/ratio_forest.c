#include "trading_bot/ratio_forest.h"
HRStatus tb_forest_search(HRNodeForest *f,const tb_ratio_packet *q,const tb_match_policy *p,tb_match_result *out){
 if(!out)return HR_ERR_NULL;
 *out=(tb_match_result){0};if(!f||!q||!p)return HR_ERR_NULL;if(q->origin<2)return HR_ERR_INVALID;
 const HRNodeStore *s;HRNodeMembership v;HRStatus st=hr_nf_view(f,q->origin-1,&s,&v);if(st!=HR_OK)return st;
 return tb_ratio_search(s,&v,q,p,out);
}
HRStatus tb_forest_begin(HRNodeForest *f,const tb_ratio_packet *q,const uint64_t required[6],uint64_t gen,HRNodeRef *out){
 if(!out)return HR_ERR_NULL;
 *out=(HRNodeRef){0};if(!f||!q||!required)return HR_ERR_NULL;
 HRForestState state;HRStatus st=hr_nf_state(f,&state);if(st!=HR_OK)return st;if(state.pending||state.halted||!gen)return HR_ERR_STATE;
 tb_match_policy exact={.max_age=UINT64_MAX};for(unsigned i=0;i<6;i++)exact.required[i]=required[i];
 tb_match_result m;st=tb_forest_search(f,q,&exact,&m);if(st!=HR_OK)return st;if(m.matched>1)return HR_ERR_INVARIANT;
 unsigned char bytes[TB_RATIO_WIRE_BYTES];if(!tb_ratio_pack(q,bytes,sizeof bytes))return HR_ERR_INVALID;
 return hr_nf_begin(f,bytes,sizeof bytes,q->origin,gen,m.kind==TB_MATCH_EXACT?m.ref.identity.node_id:0,out);
}
