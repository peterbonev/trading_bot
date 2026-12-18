#include "trading_bot/calendar_position.h"
#include "nn_internal.h"
_Static_assert(TB_PC2_INPUT==TB_ME2_INPUT+2*TB_ME_EXPERTS*TB_ME_OUTPUT+12,"position input ABI");
_Static_assert(TB_PC2_WEIGHTS==(TB_PC2_INPUT+1)*64+65*32+33*32+33*16+17*16+17*TB_PC_OUTPUT,"position weights ABI");
int tb_pc2_consult(const tb_pc_model *m,const tb_me_bank *b,const tb_cal_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,unsigned *evaluated,tb_pc_decision *out){
 if(evaluated)*evaluated=0;
 if(!tb_pc_guard(p,q,k,out))return 0;
 if(out->action==TB_PC_CLOSE)return 1;
 out->reason=TB_PC_UNCERTAIN;
 double scale;if(!r||!tb_pc_ready(m,b,&r->ratios,p,q,k,TB_PC2_ABI,TB_PC2_WEIGHTS,&scale))return 1;
 double input[TB_PC2_INPUT];tb_me_result e;
 if(!tb_me2_prepare(r,&b->normalizer,b->required,input)||!tb_me_prepared(b,&r->ratios,input,TB_ME2_INPUT,TB_ME2_ABI,TB_ME2_WEIGHTS,&e))return 1;
 return tb_pc_prepared(m,&r->ratios,p,q,k,scale,input,TB_ME2_INPUT,&e,evaluated,out);
}
