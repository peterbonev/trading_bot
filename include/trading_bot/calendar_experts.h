#ifndef TB_CALENDAR_EXPERTS_H
#define TB_CALENDAR_EXPERTS_H
#include "trading_bot/calendar_observation.h"
#include "trading_bot/math_experts.h"
#define TB_ME2_ABI 2u
#define TB_ME2_CALENDAR 18u
#define TB_ME2_NUMERIC (TB_ME_NUMERIC+TB_ME2_CALENDAR)
#define TB_ME2_INPUT (TB_ME_INPUT+TB_ME2_CALENDAR)
#define TB_ME2_WEIGHTS (TB_ME_WEIGHTS+64u*TB_ME2_CALENDAR)
/* V1 numeric and mask layout retained as prefix, calendar context appended.
 * Normalizer layout: base numeric then calendar context. No source, asset,
 * calendar identity, absolute timestamps or cumulative counters as features.
 * Missing reopen age/duration/jump normalized to zero, presence bit raw. */
int tb_me2_prepare(const tb_cal_packet *p,const tb_me_normalizer *n,const uint64_t required[TB_FRAMES],double out[TB_ME2_INPUT]);
int tb_me2_infer(const tb_me_bank *b,const tb_cal_packet *p,tb_me_result *out);
#endif
