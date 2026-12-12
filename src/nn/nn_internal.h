#ifndef TB_NN_INTERNAL_H
#define TB_NN_INTERNAL_H
#include "trading_bot/math_experts.h"
/* Private shared kernel. Callers must validate the appropriate packet wire
 * and normalizer ABI before entering; not an external admission API. */
int tb_me_values(const tb_ratio_packet *p,const tb_me_normalizer *n,const uint64_t required[TB_FRAMES],double out[TB_ME_INPUT]);
int tb_me_prepared(const tb_me_bank *b,const tb_ratio_packet *p,const double *x,unsigned width,unsigned abi,size_t weights,tb_me_result *out);
#endif
