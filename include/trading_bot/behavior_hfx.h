#ifndef TB_BEHAVIOR_HFX_H
#define TB_BEHAVIOR_HFX_H
#include "trading_bot/behavior_settlement.h"
#include "trading_bot/ratio_forest.h"
/* Research adapter for existing V1 forest only. Trusted caller verifies the
 * forecast digest, actual trace and durable settlement before invocation.
 * This never changes the benchmark or creates a new Node. No V2 coercion.
 * Native net is fractional return, not bps. Exact native retry is idempotent. */
HRStatus tb_mb_hfx_settle_v1(HRNodeForest *f,const tb_mb_benchmark *b,const tb_mb_execution *e,const tb_ratio_packet *original,const unsigned char verified_digest[32]);
#endif
