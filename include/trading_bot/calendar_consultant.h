#ifndef TB_CALENDAR_CONSULTANT_H
#define TB_CALENDAR_CONSULTANT_H
#include "trading_bot/consultant.h"
#include "trading_bot/calendar_experts.h"
#define TB_TC2_ABI 2u
#define TB_TC2_INPUT (TB_TC_INPUT+TB_ME2_CALENDAR)
#define TB_TC2_WEIGHTS (TB_TC_WEIGHTS+64u*TB_ME2_CALENDAR)
/* Calendar-aware shadow entry; identical protection policy to V1. */
int tb_tc2_propose(const tb_tc_model *,const tb_me_bank *,const tb_cal_packet *,const tb_tc_market *,const tb_tc_policy *,tb_tc_proposal *);
int tb_tc2_propose_trace(const tb_tc_model *,const tb_me_bank *,const tb_cal_packet *,const tb_tc_market *,const tb_tc_policy *,tb_tc_proposal *,tb_tc_trace *);
#endif
