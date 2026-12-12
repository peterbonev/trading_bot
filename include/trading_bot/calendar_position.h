#ifndef TB_CALENDAR_POSITION_H
#define TB_CALENDAR_POSITION_H
#include "trading_bot/calendar_experts.h"
#include "trading_bot/position_consultant.h"
#define TB_PC2_ABI 2u
#define TB_PC2_INPUT (TB_PC_INPUT+TB_ME2_CALENDAR)
#define TB_PC2_WEIGHTS (TB_PC_WEIGHTS+64u*TB_ME2_CALENDAR)
/* Separate calendar-aware shadow inference. evaluated=1 only if all expert
 * and position layers ran successfully, even when confidence selects KEEP.
 * Hard guard is independent of model, packet and evaluated flag. */
int tb_pc2_consult(const tb_pc_model *m,const tb_me_bank *b,const tb_cal_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,unsigned *evaluated,tb_pc_decision *out);
#endif
