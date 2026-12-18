#ifndef TB_BEHAVIOR_SETTLEMENT_H
#define TB_BEHAVIOR_SETTLEMENT_H
#include "trading_bot/behavior_benchmark.h"
#define TB_MB_SETTLEMENT_BYTES (8u+24u*8u)
enum {TB_MB_EXEC_ACTUAL=1,TB_MB_EXEC_REPLAY=2};
enum {TB_MB_SETTLE_REJECT=1,TB_MB_SETTLE_POSITIVE=2};
/* Actual and replay outcomes are deliberately separate. Costs are all-in
 * nonnegative currency per unit, excluding spread already in actual fills.
 * Authentication, original benchmark and append-only traces are caller-owned. */
typedef struct {
 uint64_t capture_id,node_id,position_id,source_id,instrument_id,sequence,opened_ms,closed_ms,revision,accepted_updates;
 unsigned kind,reconciled,trace_verified,durable,side;
 double entry,exit,qty,cost_per_unit;
} tb_mb_execution;
typedef struct {unsigned disposition,native_eligible,late,learning_candidate;double net_bps,net_currency;} tb_mb_settlement;
int tb_mb_settle_plan(const tb_mb_benchmark *b,const tb_mb_execution *e,tb_mb_settlement *out);
/* Canonical independent outcome record; no write, no attachment, no
 * counterfactual profit attribution. Includes losing examples. */
int tb_mb_settle_pack(const tb_mb_benchmark *b,const tb_mb_execution *e,unsigned char *out,size_t n);
#endif
