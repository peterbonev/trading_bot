#ifndef TB_POSITION_CONSULTANT_H
#define TB_POSITION_CONSULTANT_H
#include "trading_bot/math_experts.h"
#include "trading_bot/quote.h"
#define TB_PC_ABI 1u
#define TB_PC_INPUT 2830u
#define TB_PC_OUTPUT 6u
#define TB_PC_WEIGHTS 185222u
enum {TB_PC_KEEP,TB_PC_EXTEND,TB_PC_PAIR,TB_PC_CLOSE};
enum {TB_PC_OK,TB_PC_HALT,TB_PC_STATE,TB_PC_DEADLINE,TB_PC_QUOTE,TB_PC_PROTECTION,TB_PC_BAND,TB_PC_UNCERTAIN,TB_PC_INVALID_UPDATE,TB_PC_NN_CLOSE,TB_PC_NO_TREND};
typedef struct {uint64_t id,revision,opened_ms,deadline_ms,asof_ms;int side;unsigned protected_ack;double entry,sl,tp;} tb_pc_position;
typedef struct {tb_quote quote;uint64_t now_ms,band_origin;unsigned halted;double lower,upper,tick,min_distance,fee_bps,slip_bps;} tb_pc_market;
typedef struct {uint64_t quote_age_ms,state_age_ms,update_ttl_ms;double confidence,max_sl_ratio,max_tp_ratio,max_spread_ratio;} tb_pc_policy;
typedef struct {const double *weights;size_t n;uint64_t generation,fit_end;unsigned abi;} tb_pc_model;
typedef struct {uint64_t id,revision,asof_ms,quote_ms,generation,valid_until_ms;unsigned action,reason,shadow_only;double sl,tp,confidence;} tb_pc_decision;
/* Independent deterministic exit intent. No NN or HF-X required. Failure means
 * unidentifiable position or invalid policy; caller must reconcile, not trade. */
int tb_pc_guard(const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_pc_decision *out);
/* Read-only proposal. Invalid/uncertain NN retains existing protection. CLOSE
 * is an intent, not a fill. Updates require same revision and fresh broker
 * state, atomic broker acknowledgement or reconciliation by future adapter. */
int tb_pc_consult(const tb_pc_model *m,const tb_me_bank *bank,const tb_ratio_packet *r,const tb_pc_position *p,const tb_pc_market *q,const tb_pc_policy *k,tb_pc_decision *out);
#endif
