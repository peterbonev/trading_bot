#ifndef TB_BEHAVIOR_CALENDAR_ROUTER_H
#define TB_BEHAVIOR_CALENDAR_ROUTER_H
#include "trading_bot/behavior_router.h"
#include "trading_bot/behavior_replay.h"
#include "trading_bot/calendar_position.h"
/* V2 only. The caller owns an authenticated benchmark and clock, advances
 * once per accepted M1, and records the last fully compared knot. An absent
 * or incomplete prior knot blocks consultant extension in combined mode.
 * No broker writes. pc_available means actual V2 inference, not safe KEEP. */
int tb_mb_route_calendar(unsigned mode,const tb_mb_benchmark *b,const tb_mb_replay_clock *clock,const tb_mb_observation *o,uint64_t last_origin,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_cal_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_mb_route *out);
#endif
