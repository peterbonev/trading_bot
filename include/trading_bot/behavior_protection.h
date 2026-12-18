#ifndef TB_BEHAVIOR_PROTECTION_H
#define TB_BEHAVIOR_PROTECTION_H
#include "trading_bot/behavior_discrepancy.h"
enum {TB_MB_KEEP,TB_MB_REDUCE_TP,TB_MB_TIGHTEN_PAIR,TB_MB_EMERGENCY_SL};
typedef struct {
 uint64_t revision,now_ms,quote_ms,state_ms;
 unsigned acknowledged;
 double bid,ask,sl,tp,tick,min_distance;
} tb_mb_live;
typedef struct {
 uint64_t max_quote_age_ms,max_state_age_ms,ttl_ms;
 double adverse_bps,emergency_bps,sl_fraction,tp_fraction,max_spread_bps;
 unsigned min_deviating_frames;
} tb_mb_policy;
typedef struct {
 uint64_t position_id,revision,capture_id,origin,asof_ms,quote_ms,valid_until_ms;
 unsigned action,shadow_only,evidence_status;
 double sl,tp;
} tb_mb_intent;
/* Research-only. Price direction is side-aware; raw ratio residual counts
 * are corroboration, not directional votes. No SL widening or TP extension.
 * Emergency-only tightening is explicitly separate from trailing. */
int tb_mb_protect(const tb_mb_benchmark *b,const tb_mb_observation *o,uint64_t last_origin,const tb_mb_live *l,const tb_mb_policy *p,tb_mb_intent *out);
#endif
