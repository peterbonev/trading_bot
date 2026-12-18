#ifndef TB_BEHAVIOR_PAIRED_REPLAY_H
#define TB_BEHAVIOR_PAIRED_REPLAY_H
#include "trading_bot/behavior_lifecycle.h"
#include "trading_bot/behavior_quote_replay.h"
#define TB_MB_ARMS 4u
typedef struct {uint64_t pc_evaluated,pc_unavailable,mbv_compared,mbv_missing;} tb_mb_coverage;
typedef struct {tb_mb_lifecycle life;tb_qr_state execution;tb_mb_settlement settlement;unsigned settled;tb_mb_coverage coverage;unsigned char wire[TB_MB_SETTLEMENT_BYTES];} tb_mb_arm;
typedef struct {tb_mb_arm arm[TB_MB_ARMS];uint64_t last_ms,last_sequence;unsigned ready,ended,sequence_mode;} tb_mb_pair;
typedef struct {tb_qr_result result[TB_MB_ARMS];unsigned complete,evidence_complete;tb_mb_coverage coverage[TB_MB_ARMS];double delta_bps[TB_MB_ARMS];} tb_mb_pair_result;
/* A single entry/benchmark/quantity and cost policy, no entry regeneration.
 * Source and quote coverage remain caller-authenticated. All buffers owned
 * by caller. Research only; no actual fills or native HF-X writes. */
int tb_mb_pair_begin(tb_mb_pair *s,const tb_mb_lifecycle *initial,const tb_qr_policy *policy,double qty);
/* Bind the same verified entry ordinal to all four newly opened arms. */
int tb_mb_pair_anchor(tb_mb_pair *s,uint64_t entry_sequence);
/* One shared event; band computed from the current native completed M1.
 * Existing protection evaluated on EVERY quote; native decisions at most
 * once per newly completed M1. Immediate simulated ack shared across arms,
 * but only applies when that arm proposes. No future quote visible. */
int tb_mb_pair_step(tb_mb_pair *s,const tb_cal_observer *observer,const tb_quote *quote,uint64_t session_id,unsigned halted,unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_policy *pc);
int tb_mb_pair_step_seq(tb_mb_pair *s,const tb_cal_observer *observer,const tb_quote *quote,uint64_t sequence,uint64_t session_id,unsigned halted,unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,const tb_me_bank *bank,const tb_pc_policy *pc);
/* Mark remaining open arms incomplete at end of source. Only all-four
 * settled rows produce paired deltas. Evidence completeness is separate:
 * every due decision while open must have valid native evidence. No claim
 * of economic qualification; unresolved rows have no net label. */
int tb_mb_pair_end(tb_mb_pair *s,tb_mb_pair_result *out);
#endif
