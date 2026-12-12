#ifndef TB_BEHAVIOR_STREAM_REPLAY_H
#define TB_BEHAVIOR_STREAM_REPLAY_H
#include "trading_bot/behavior_paired_replay.h"
#include "trading_bot/quote_stream.h"
typedef struct {
 uint64_t start,end,entry_sequence,expected_rows,source_id,instrument_id;
 unsigned basis;
} tb_mb_stream_plan;
/* Offline single-session replay. Caller independently verifies immutable stream
 * digest, source/instrument/calendar identities, expected_rows and coverage
 * watermark end, including warmup bars and matching basis. The binary stream
 * starts at minute start (ordinal one); prewarmed observer ends at start.
 * Entry is reconciled to the exact ask (long) or bid (short) at entry_sequence.
 * Fixed immediate-ack scenario, no synthetic halt or end-of-file fill.
 * All rows, including after settlement, must pass validation. Failure leaves
 * out unchanged; discard the mutable pair and observer workspaces. No native
 * HF-X writes. Success is structural replay only, never economic qualification. */
int tb_mb_stream_run(FILE *file,const tb_mb_stream_plan *plan,tb_cal_observer *observer,
 const tb_mb_lifecycle *initial,const tb_qr_policy *policy,double qty,
 unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,
 const tb_me_bank *bank,const tb_pc_policy *pc,tb_mb_pair *pair,tb_mb_pair_result *out);
#endif
