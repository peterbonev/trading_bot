#ifndef TB_ADAPTIVE_OBSERVER_H
#define TB_ADAPTIVE_OBSERVER_H
#include "trading_bot/consultant.h"
#include "trading_bot/ratio_forest.h"
#define TB_AD_INPUT_BYTES (8u+TB_RATIO_WIRE_BYTES+206u*8u)
#define TB_AD_REFERENCE_BYTES (8u+20u*8u)
#define TB_AD_OUTCOME_BYTES (8u+21u*8u)
/* Globally unique capture ID and independently versioned policy/source IDs.
 * Instrument is audit metadata, never a method-expert selector. */
typedef struct {uint64_t id,source,instrument,lookup_policy,execution_policy;} tb_ad_key;
typedef struct {
 tb_ad_key key;unsigned char ratios[TB_RATIO_WIRE_BYTES];
 uint64_t origin,generation,fit_end,normalizer_end;
 HRForestState forest;tb_match_result match;uint64_t positive_count;double min_positive;
 tb_tc_market market;tb_tc_policy policy;unsigned proposal_ok;
 tb_tc_trace trace;tb_tc_proposal proposal;
} tb_ad_observation;
/* Read-only serialized capture. HF-X lookup first. UNKNOWN is a valid result,
 * error is not. Successful capture may include inference failure or HOLD.
 * Never submits a trade, creates a Node, or authorizes bypass. */
HRStatus tb_ad_observe(HRNodeForest *f,const tb_ad_key *key,const tb_match_policy *match,const tb_tc_model *m,const tb_me_bank *bank,const tb_ratio_packet *p,const tb_tc_market *market,const tb_tc_policy *policy,tb_ad_observation *out);
/* Reference and execution labels attach to the same causal capture, NOT to NN
 * inputs. A trusted caller supplies original-snapshot math result and actual
 * externally reconciled fills. No counterfactual profit invented. */
enum {TB_AD_NO_VERDICT,TB_AD_REJECT,TB_AD_ACCEPT};
typedef struct {uint64_t id,asof_ms,math_version,reason_bits;unsigned available,action,horizon,verdict;double entry,sl,tp;} tb_ad_reference;
typedef struct {unsigned action_valid,action_equal,horizon_valid,horizon_equal,geometry_valid;double entry_error_bps,stop_error_bps,target_error_bps;} tb_ad_fidelity;
enum {TB_AD_NO_EXECUTION,TB_AD_CONSULTANT,TB_AD_ORACLE,TB_AD_OTHER};
enum {TB_AD_GATE_NONE,TB_AD_GATE_REJECT,TB_AD_GATE_ADMIT};
enum {TB_AD_OFF_ACTION=1,TB_AD_OFF_EXPIRY=2,TB_AD_OFF_DEADLINE=4,TB_AD_OFF_GATE=8,TB_AD_OFF_FOREST=16,TB_AD_OFF_PROTECTION=32};
typedef struct {uint64_t id,trade_id,node_id,fill_ms,close_ms;unsigned source,action,gate,reconciled,protected_ack;double entry,exit,qty,cost_per_unit,initial_sl,initial_tp;} tb_ad_execution;
typedef struct {unsigned observed,positive,consultant_trade,violations;double net_bps;} tb_ad_economics;
int tb_ad_compare(const tb_ad_observation *o,const tb_ad_reference *r,tb_ad_fidelity *out);
int tb_ad_settled(const tb_ad_observation *o,const tb_ad_execution *e,tb_ad_economics *out);
/* Canonical separate LE64 records; exact length, no native struct dump.
 * Observation export is for a trusted unmodified capture. Caller persists
 * and joins by capture ID. These functions do not write files or train. */
int tb_ad_pack_input(const tb_ad_observation *o,unsigned char *out,size_t n);
int tb_ad_pack_reference(const tb_ad_observation *o,const tb_ad_reference *r,unsigned char *out,size_t n);
int tb_ad_pack_outcome(const tb_ad_observation *o,const tb_ad_execution *e,unsigned char *out,size_t n);
#endif
