#ifndef TB_RATIO_MATCH_H
#define TB_RATIO_MATCH_H
#include "trading_bot/ratio_wire.h"
#include "hr_node_membership.h"
/* Engineering tolerance policy; not market-calibrated. Absolute tolerances
 * in each field's existing units; exact age, trend, DI, crossing and pattern
 * flags. Required masks must include age. Full candidate/query masks match. */
typedef struct {double ratio[55],trailing[6];uint64_t required[6],max_age;} tb_match_policy;
enum {TB_MATCH_UNKNOWN=0,TB_MATCH_APPROX=1,TB_MATCH_EXACT=2};
typedef struct {unsigned kind;HRNodeRef ref;double score;uint64_t attached_at;size_t examined,matched;} tb_match_result;
/* HR_OK + UNKNOWN means valid search with no qualifying member; error is not
 * UNKNOWN. Exact means equal values/masks (excluding origin), not same bytes.
 * Score is max normalized absolute difference, lower is better. Membership
 * asof must precede query origin. This is diagnostic only, never order authority. */
HRStatus tb_ratio_search(const HRNodeStore *store,const HRNodeMembership *view,const tb_ratio_packet *query,const tb_match_policy *policy,tb_match_result *out);
#endif
