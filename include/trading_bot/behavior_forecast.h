#ifndef TB_BEHAVIOR_FORECAST_H
#define TB_BEHAVIOR_FORECAST_H
#include "trading_bot/behavior_benchmark.h"
#include "trading_bot/calendar_observation.h"
#define TB_MB_ANALOGUE_MAX 64u
enum {TB_MB_FORECAST_INVALID,TB_MB_FORECAST_HOLD,TB_MB_FORECAST_READY};
/* Borrowed, chronologically ordered historical entry/future observations.
 * Same authenticated feed, instrument, calendar and completed M1 price basis.
 * Future packets are actual historical targets, never synthetic predictions. */
typedef struct {
 uint64_t source_id,instrument_id,session_end;
 const tb_cal_packet *entry,*future[TB_MB_KNOTS];
 double reference,price[TB_MB_KNOTS];
} tb_mb_analogue;
typedef struct {
 uint64_t capture_id,source_id,instrument_id,generation,fit_end,created_ms,horizon,session_end;
 unsigned char entry_digest[32];
 const tb_cal_packet *entry;double reference;
} tb_mb_forecast_query;
typedef struct {
 uint64_t required[TB_MB_FRAMES]; /* non-phase fields required at all knots */
 double ratio_scale[TB_MB_WIDTH],trailing_scale[6],calendar_scale[18],max_distance;
 unsigned neighbors;
} tb_mb_analogue_policy;
typedef struct {unsigned count;uint64_t origin[TB_MB_ANALOGUE_MAX];double distance[TB_MB_ANALOGUE_MAX];} tb_mb_analogue_trace;
/* Deterministic empirical 10/50/90 nearest-rank intervals, not calibrated
 * coverage probabilities. No extrapolation or future query data. Exact phase,
 * entry masks, categorical fields and reopening presence; maximum scaled
 * absolute distance on remaining fields. Caller authenticates historical
 * packet/price/calendar provenance and the immutable train-only policy.
 * No allocation, no inference or trade authority. Outputs unchanged on HOLD/error. */
int tb_mb_forecast_analogues(const tb_mb_forecast_query *q,const tb_mb_analogue *library,size_t n,const tb_mb_analogue_policy *p,tb_mb_forecast *out,tb_mb_analogue_trace *trace);
#endif
