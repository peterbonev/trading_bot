#ifndef TB_RATIO_FOREST_H
#define TB_RATIO_FOREST_H
#include "trading_bot/ratio_match.h"
#include "hr_node_forest.h"
/* Diagnostic lookup uses committed native membership, never an external list. */
HRStatus tb_forest_search(HRNodeForest *f,const tb_ratio_packet *q,const tb_match_policy *p,tb_match_result *out);
/* Exact full-ratio identity, independent of evidence TTL, for native absorption
 * and invalidation. Approximate matches never merge or invalidate. Caller
 * supplies required feature masks; this is not broker admission authority. */
HRStatus tb_forest_begin(HRNodeForest *f,const tb_ratio_packet *q,const uint64_t required[6],uint64_t generation,HRNodeRef *out);
#endif
