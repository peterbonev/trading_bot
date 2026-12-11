#ifndef TB_REGISTRY_ROUTER_H
#define TB_REGISTRY_ROUTER_H
#include "profit_registry.h"
/* Independent calibration must include positive AND nonpositive outcomes.
 * verified is a caller assertion, not an authentication mechanism. */
typedef struct { a4n_key key; uint64_t generation,asof,all_outcomes; double min_p; unsigned verified; } tb_pr_calibration;
/* Exact profitable evidence only. No fallback approval, no order authority. */
int tb_pr_nn_route(const tb_pr *p,const a4g_model *m,a4n_key k,const a4t_tensor *t,uint64_t ttl,double margin,const tb_pr_calibration *cal);
#endif
