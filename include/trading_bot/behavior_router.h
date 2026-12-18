#ifndef TB_BEHAVIOR_ROUTER_H
#define TB_BEHAVIOR_ROUTER_H
#include "trading_bot/behavior_protection.h"
#include "trading_bot/position_consultant.h"
enum {TB_MB_FIXED,TB_MB_PC_ONLY,TB_MB_ONLY,TB_MB_COMBINED};
enum {TB_MB_ROUTE_KEEP,TB_MB_ROUTE_CLOSE,TB_MB_ROUTE_PC,TB_MB_ROUTE_PROTECT};
typedef struct {
 unsigned action,mode,shadow_only,mbv_available,pc_available;
 tb_pc_decision guard,pc;
 tb_mb_intent mbv;
} tb_mb_route;
/* Guard always runs, including fixed-SL/TP controls. MBV amendments have
 * priority over PC extensions; no combining levels from different proposals.
 * No broker writes. Existing PC is V1-only; never coerce V2 input into V1. */
int tb_mb_route_position(unsigned mode,const tb_mb_benchmark *b,const tb_mb_observation *o,uint64_t last_origin,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_ratio_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_mb_route *out);
#endif
