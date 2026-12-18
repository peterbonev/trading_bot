#ifndef TB_BEHAVIOR_REPLAY_H
#define TB_BEHAVIOR_REPLAY_H
#include "trading_bot/behavior_discrepancy.h"
#include "trading_bot/calendar_observation.h"
enum {TB_MB_REPLAY_INVALID,TB_MB_REPLAY_ADVANCED,TB_MB_REPLAY_OBSERVATION,TB_MB_REPLAY_NO_PACKET,TB_MB_REPLAY_CLOSURE_HOLD,TB_MB_REPLAY_DATA_HOLD};
typedef struct {
 uint64_t origin,last,calendar_id,source_id,instrument_id,node_id,position_id,capture_id;
 uint64_t trading_minutes,closures,initial_closures,initial_resets,closed_minutes;
 double initial_price,last_price,last_jump_bps;
 unsigned held;
} tb_mb_replay_clock;
/* Completed M1 close price basis only. Start at the authenticated forecast
 * origin, with the same observer used to produce the original V2 packet.
 * Step exactly once for each accepted actual M1 bar; no synthetic candles.
 * Held data/closure states cannot restart this clock for the same forecast. */
int tb_mb_replay_start(const tb_mb_benchmark *b,const tb_cal_observer *o,tb_mb_replay_clock *out);
int tb_mb_replay_step(tb_mb_replay_clock *s,const tb_cal_observer *o,const tb_mb_benchmark *b,uint64_t revision,uint64_t observed_ms,unsigned min,tb_mb_observation *out);
#endif
