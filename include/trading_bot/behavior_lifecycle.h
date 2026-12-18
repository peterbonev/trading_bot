#ifndef TB_BEHAVIOR_LIFECYCLE_H
#define TB_BEHAVIOR_LIFECYCLE_H
#include "trading_bot/behavior_forecast.h"
#include "trading_bot/behavior_calendar_router.h"
#include "trading_bot/behavior_settlement.h"
/* Research replay, single position, one event per completed M1. Caller owns
 * authenticated feed, forecast library, original wire digest and position.
 * Do not mutate this state directly. Copy the initial state for paired arms.
 * This is neither a broker adapter nor a durable HF-X Node allocation. */
enum {TB_MB_LIFE_INVALID,TB_MB_LIFE_HOLD,TB_MB_LIFE_READY};
enum {TB_MB_ACK_ACCEPT=1,TB_MB_ACK_REJECT,TB_MB_ACK_UNKNOWN};
typedef struct {
 tb_mb_benchmark benchmark;
 tb_mb_replay_clock clock;
 uint64_t revision,last_event,last_compared,accepted_updates;
 double sl,tp;
 unsigned mode,ready,evidence_gap,pending,reconcile,exit_requested,finished;
 tb_mb_route proposal;
} tb_mb_lifecycle;
int tb_mb_life_begin(const tb_mb_forecast_query *q,const tb_mb_analogue *library,size_t n,const tb_mb_analogue_policy *ap,const tb_mb_binding *binding,const tb_cal_observer *observer,unsigned mode,tb_mb_lifecycle *out,tb_mb_analogue_trace *trace);
/* Fork pristine entry state, changing only experimental arm. No forecast
 * regeneration, no rebinding and no mid-trade fork. */
int tb_mb_life_fork(const tb_mb_lifecycle *initial,unsigned mode,tb_mb_lifecycle *out);
/* Observer has already accepted the bar; guard precedes optional decisions.
 * Invalid/repeated events fail; pending/unknown ack blocks further replay.
 * Caller must run independent hard guard on every executable quote in a
 * real execution engine; this bar-driven component cannot replace it. */
int tb_mb_life_step(tb_mb_lifecycle *s,const tb_cal_observer *observer,uint64_t observed_ms,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_mb_route *out);
/* Simulated atomic acknowledgement, separate from proposal. ACCEPT requires
 * exact levels, next revision and in-TTL timestamp. REJECT retains levels;
 * UNKNOWN latches reconciliation; no subsequent action or outcome label. */
int tb_mb_life_ack(tb_mb_lifecycle *s,unsigned ack,uint64_t at,uint64_t revision,double sl,double tp);
/* Replay-only settlement. No live fill, learning admission or HF-X mutation.
 * Caller supplies externally modeled fill and cost; no result invented. */
int tb_mb_life_finish(tb_mb_lifecycle *s,const tb_mb_execution *e,tb_mb_settlement *out,unsigned char *wire,size_t n);
#endif
