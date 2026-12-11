#ifndef TB_CONSULTANT_H
#define TB_CONSULTANT_H
#include "trading_bot/math_experts.h"
#include "trading_bot/quote.h"
#define TB_TC_ABI 1u
#define TB_TC_INPUT 2822u
#define TB_TC_OUTPUT 11u
#define TB_TC_WEIGHTS 184795u
/* Full normalized observation, 128 expert values, 128 masks, four execution
 * ratios. Six affine layers 2822-64-32-32-16-16-11; market entry only. */
enum {TB_TC_HOLD=0,TB_TC_BUY=1,TB_TC_SELL=2};
typedef struct {const double *weights;size_t n;uint64_t generation,fit_end;unsigned abi;} tb_tc_model;
typedef struct {tb_quote quote;uint64_t now_ms,session_end_ms;double tick,min_distance,fee_bps,slip_bps;} tb_tc_market;
typedef struct {uint64_t max_quote_age_ms,entry_ttl_ms;double min_stop,max_stop,min_target,max_target,min_net_rr,min_profit_p,max_spread_ratio;} tb_tc_policy;
typedef struct {uint64_t origin,generation,quote_ms,valid_until_ms,deadline_ms;unsigned action,horizon,shadow_only;double entry,sl,tp,stop_ratio,target_ratio,profit_p,expected_net_bps,net_rr;} tb_tc_proposal;
/* On failure zero the entire output. Valid HOLD is distinct from failure.
 * No sizing, order authority, or HF-X mutation. All buffers immutable. */
int tb_tc_propose(const tb_tc_model *m,const tb_me_bank *bank,const tb_ratio_packet *p,const tb_tc_market *market,const tb_tc_policy *policy,tb_tc_proposal *out);
/* Optional side-path trace: stage 0=no expert bank result, 1=experts ready,
 * 2=raw consultant outputs ready. Failed protection checks preserve trace,
 * but never publish a partial trade proposal. No teacher input. */
typedef struct {unsigned stage;tb_me_result experts;double logits[TB_TC_OUTPUT];} tb_tc_trace;
int tb_tc_propose_trace(const tb_tc_model *m,const tb_me_bank *bank,const tb_ratio_packet *p,const tb_tc_market *market,const tb_tc_policy *policy,tb_tc_proposal *out,tb_tc_trace *trace);
#endif
