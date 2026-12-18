#ifndef TB_BEHAVIOR_DISCREPANCY_H
#define TB_BEHAVIOR_DISCREPANCY_H
#include "trading_bot/behavior_benchmark.h"
/* Completed-bar observation, same price basis as the sealed forecast.
 * Calendar counters are relative to forecast origin, not session start.
 * Caller authenticates source, calendar, latest position and last origin. */
typedef struct {
 uint64_t source_id,instrument_id,node_id,position_id,revision,origin,observed_ms,ratio_version,calendar_id,trading_minutes,wall_minutes,closures;
 double price;
 uint64_t mask[TB_MB_FRAMES];
 double ratio[TB_MB_FRAMES][TB_MB_WIDTH];
} tb_mb_observation;
enum {TB_MB_INVALID,TB_MB_NOT_DUE,TB_MB_CLOCK_HOLD,TB_MB_PARTIAL,TB_MB_COMPARED};
typedef struct {
 uint64_t node_id,position_id,revision,origin,observed_ms,capture_id;
 unsigned knot,status;
 uint64_t matched[TB_MB_FRAMES],missing[TB_MB_FRAMES];
 unsigned count[TB_MB_FRAMES],outside[TB_MB_FRAMES];
 /* Signed raw residuals outside interval; zero inside. Not z scores. */
 double price_bps,price_delta,price_mid_delta,ratio_delta[TB_MB_FRAMES][TB_MB_WIDTH];
} tb_mb_discrepancy;
/* No interpolation, no imputation, no prediction recalibration.
 * last_origin is the last consumed checkpoint (0 before first). */
int tb_mb_compare(const tb_mb_benchmark *b,const tb_mb_observation *o,uint64_t last_origin,tb_mb_discrepancy *out);
#endif
