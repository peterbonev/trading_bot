#ifndef TB_OBSERVED_SHADOW_H
#define TB_OBSERVED_SHADOW_H
#include "shadow_runtime.h"
#include "trading_bot/observation.h"
/* Builds the existing v1 strategy snapshot from completed native indicators. */
int tb_observed_snapshot(const tb_observer *o,unsigned min_contiguous,a4b_snapshot *out);
/* Legacy H1-only inference. Rolling V2 features are not passed to V1 weights. */
int tb_shadow_evaluate_observed(const tb_observer *o,unsigned min_contiguous,const tb_shadow_request *request,tb_shadow_result *out);
#endif
