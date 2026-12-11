#include "trading_bot/adaptive_observer.h"
#include <float.h>
#include <math.h>
#include <string.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
static int pos(double x){return isfinite(x)&&x>0;}
static int nonneg(double x){return isfinite(x)&&x>=0;}
static int key_ok(const tb_ad_key *k){return k&&k->id&&k->source&&k->instrument&&k->lookup_policy&&k->execution_policy;}
static int horizon(unsigned h){for(unsigned i=0;i<TB_ME_HORIZONS;i++)if(h==tb_me_horizons[i])return 1;return 0;}
static int geometry(unsigned action,unsigned h,double e,double s,double t){
 if(action==TB_TC_HOLD)return !h&&e==0&&s==0&&t==0;
 return horizon(h)&&pos(e)&&pos(s)&&pos(t)&&((action==TB_TC_BUY&&s<e&&e<t)||(action==TB_TC_SELL&&t<e&&e<s));
}
static int market_ok(const tb_tc_market *m,uint64_t origin){return m&&tb_quote_valid(&m->quote)&&m->quote.timestamp_ms<=m->now_ms&&m->now_ms/60000==origin&&m->quote.timestamp_ms/60000==origin&&m->session_end_ms>m->now_ms&&pos(m->tick)&&nonneg(m->min_distance)&&nonneg(m->fee_bps)&&nonneg(m->slip_bps);}
static int policy_ok(const tb_tc_policy *p){return p&&p->max_quote_age_ms&&p->entry_ttl_ms&&pos(p->min_stop)&&p->max_stop>=p->min_stop&&isfinite(p->max_stop)&&pos(p->min_target)&&p->max_target>=p->min_target&&isfinite(p->max_target)&&pos(p->min_net_rr)&&nonneg(p->min_profit_p)&&p->min_profit_p<=1&&pos(p->max_spread_ratio);}
HRStatus tb_ad_observe(HRNodeForest *f,const tb_ad_key *key,const tb_match_policy *match,const tb_tc_model *m,const tb_me_bank *bank,const tb_ratio_packet *p,const tb_tc_market *market,const tb_tc_policy *policy,tb_ad_observation *out){
 if(!out)return HR_ERR_NULL;
 memset(out,0,sizeof *out);if(!f||!key||!match||!m||!bank||!p||!market||!policy)return HR_ERR_NULL;
 if(!key_ok(key)||!market_ok(market,p->origin)||!policy_ok(policy)||!m->generation||m->generation!=bank->generation||!bank->normalizer.fit_end||bank->normalizer.fit_end>m->fit_end||m->fit_end>=p->origin||m->abi!=TB_TC_ABI||bank->normalizer.abi!=TB_ME_ABI)return HR_ERR_INVALID;
 tb_ad_observation z={.key=*key,.origin=p->origin,.generation=m->generation,.fit_end=m->fit_end,.normalizer_end=bank->normalizer.fit_end,.market=*market,.policy=*policy};
 if(!tb_ratio_pack(p,z.ratios,sizeof z.ratios))return HR_ERR_INVALID;
 HRStatus st=hr_nf_state(f,&z.forest);if(st!=HR_OK)return st;
 st=tb_forest_search(f,p,match,&z.match);if(st!=HR_OK)return st;
 if(z.match.kind!=TB_MATCH_UNKNOWN){HRForestEvidence e;st=hr_nf_evidence(f,z.match.ref.identity.node_id,&e);if(st!=HR_OK)return st;if(e.state!=HR_NF_ATTACHED||!e.count||!pos(e.min_net)||e.attached_at!=z.match.attached_at)return HR_ERR_INVARIANT;z.positive_count=e.count;z.min_positive=e.min_net;}
 z.proposal_ok=(unsigned)tb_tc_propose_trace(m,bank,p,market,policy,&z.proposal,&z.trace);*out=z;return HR_OK;
}
static int base_ok(const tb_ad_observation *o){return o&&key_ok(&o->key)&&o->origin&&o->generation&&o->normalizer_end&&o->normalizer_end<=o->fit_end&&o->fit_end<o->origin&&market_ok(&o->market,o->origin)&&policy_ok(&o->policy)&&o->proposal_ok<=1&&o->trace.stage<=2&&(!o->proposal_ok||(o->trace.stage==2&&o->proposal.origin==o->origin&&o->proposal.generation==o->generation&&o->proposal.quote_ms==o->market.quote.timestamp_ms&&o->proposal.shadow_only==1&&geometry(o->proposal.action,o->proposal.horizon,o->proposal.entry,o->proposal.sl,o->proposal.tp)));}
int tb_ad_compare(const tb_ad_observation *o,const tb_ad_reference *r,tb_ad_fidelity *out){
 if(!out)return 0;
 *out=(tb_ad_fidelity){0};if(!base_ok(o)||!r||r->id!=o->key.id||r->asof_ms!=o->market.now_ms||!r->math_version||r->available>1||r->verdict>TB_AD_ACCEPT||(!r->available&&!r->verdict))return 0;
 if(r->available){if(!geometry(r->action,r->horizon,r->entry,r->sl,r->tp))return 0;}else if(r->action||r->horizon||r->entry!=0||r->sl!=0||r->tp!=0)return 0;
 if(r->verdict&&(!o->proposal_ok||o->proposal.action==TB_TC_HOLD))return 0;
 tb_ad_fidelity z={0};const tb_tc_proposal *p=&o->proposal;
 if(r->available&&o->proposal_ok){z.action_valid=1;z.action_equal=r->action==p->action;if(z.action_equal&&p->action!=TB_TC_HOLD){z.horizon_valid=1;z.horizon_equal=r->horizon==p->horizon;z.geometry_valid=1;z.entry_error_bps=1e4*fabs(p->entry/r->entry-1);z.stop_error_bps=1e4*fabs(fabs(p->entry-p->sl)/p->entry-fabs(r->entry-r->sl)/r->entry);z.target_error_bps=1e4*fabs(fabs(p->tp-p->entry)/p->entry-fabs(r->tp-r->entry)/r->entry);if(!isfinite(z.entry_error_bps)||!isfinite(z.stop_error_bps)||!isfinite(z.target_error_bps))return 0;}}
 *out=z;return 1;
}
int tb_ad_settled(const tb_ad_observation *o,const tb_ad_execution *e,tb_ad_economics *out){
 if(!out)return 0;
 *out=(tb_ad_economics){0};if(!base_ok(o)||!e||e->id!=o->key.id||e->source>TB_AD_OTHER||e->gate>TB_AD_GATE_ADMIT)return 0;
 if(e->source==TB_AD_NO_EXECUTION)return !e->trade_id&&!e->node_id&&!e->fill_ms&&!e->close_ms&&!e->action&&!e->reconciled&&e->entry==0&&e->exit==0&&e->qty==0&&e->cost_per_unit==0&&!e->protected_ack&&e->initial_sl==0&&e->initial_tp==0;
 if(!e->trade_id||!e->node_id||e->reconciled!=1||(e->action!=TB_TC_BUY&&e->action!=TB_TC_SELL)||e->fill_ms<o->market.now_ms||e->close_ms<=e->fill_ms||!pos(e->entry)||!pos(e->exit)||!pos(e->qty)||!nonneg(e->cost_per_unit)||e->protected_ack>1||!nonneg(e->initial_sl)||!nonneg(e->initial_tp))return 0;
 double net=1e4*((e->action==TB_TC_BUY?e->exit-e->entry:e->entry-e->exit)-e->cost_per_unit)/e->entry;if(!isfinite(net))return 0;
 tb_ad_economics z={.observed=1,.positive=net>0,.net_bps=net};
 const tb_tc_proposal *p=&o->proposal;z.consultant_trade=e->source==TB_AD_CONSULTANT&&o->proposal_ok&&e->action==p->action;
 if(!z.consultant_trade)z.violations|=TB_AD_OFF_ACTION;
 if(z.consultant_trade&&e->fill_ms>p->valid_until_ms)z.violations|=TB_AD_OFF_EXPIRY;
 if((z.consultant_trade&&e->close_ms>p->deadline_ms)||e->close_ms>o->market.session_end_ms)z.violations|=TB_AD_OFF_DEADLINE;
 if(e->gate!=TB_AD_GATE_ADMIT)z.violations|=TB_AD_OFF_GATE;
 if(o->forest.pending||o->forest.halted)z.violations|=TB_AD_OFF_FOREST;
 if(!e->protected_ack||!geometry(e->action,5,e->entry,e->initial_sl,e->initial_tp)||(z.consultant_trade&&(e->initial_sl!=p->sl||e->initial_tp!=p->tp)))z.violations|=TB_AD_OFF_PROTECTION;
 *out=z;return 1;
}
static void u(unsigned char **p,uint64_t x){for(unsigned i=0;i<8;i++)(*p)[i]=(unsigned char)(x>>(8*i));*p+=8;}
static void d(unsigned char **p,double x){uint64_t b;x=x==0?0:x;memcpy(&b,&x,8);u(p,b);}
static int trace_ok(const tb_ad_observation *o){
 const tb_tc_trace *t=&o->trace;
 if(t->stage){if(t->experts.origin!=o->origin||t->experts.generation!=o->generation||t->experts.abi!=TB_ME_ABI)return 0;}
 for(unsigned e=0;e<TB_ME_EXPERTS;e++){const tb_me_output *r=t->experts.expert+e;if(r->valid>>TB_ME_OUTPUT||(!t->stage&&r->valid))return 0;for(unsigned i=0;i<TB_ME_OUTPUT;i++)if(!isfinite(r->v[i])||(!(r->valid&(1u<<i))&&r->v[i]!=0))return 0;}
 for(unsigned i=0;i<TB_TC_OUTPUT;i++)if(!isfinite(t->logits[i])||(t->stage<2&&t->logits[i]!=0))return 0;
 return 1;
}
int tb_ad_pack_input(const tb_ad_observation *o,unsigned char *out,size_t n){
 if(!out||n!=TB_AD_INPUT_BYTES||!base_ok(o)||!trace_ok(o))return 0;
 tb_ratio_packet packet;if(!tb_ratio_unpack(o->ratios,sizeof o->ratios,&packet)||packet.origin!=o->origin)return 0;
 const tb_match_result *r=&o->match;const tb_tc_market *m=&o->market;const tb_tc_policy *k=&o->policy;const tb_tc_proposal *v=&o->proposal;
 if(r->kind>TB_MATCH_EXACT||!nonneg(r->score)||r->score>1||r->matched>r->examined||!nonneg(o->min_positive)||o->forest.halted>1||o->forest.last_time>=o->origin)return 0;
 if(r->kind){if(!r->ref.identity.node_id||!r->ref.identity.root_id||!r->attached_at||r->attached_at>=o->origin||!o->positive_count||!pos(o->min_positive)||!r->matched||(r->kind==TB_MATCH_EXACT&&r->score!=0))return 0;}else if(r->ref.identity.node_id||r->ref.identity.root_id||r->attached_at||o->positive_count||o->min_positive||r->score||r->matched)return 0;
 const double pv[]={v->entry,v->sl,v->tp,v->stop_ratio,v->target_ratio,v->profit_p,v->expected_net_bps,v->net_rr};for(unsigned i=0;i<8;i++)if(!isfinite(pv[i]))return 0;
 if(!o->proposal_ok){if(v->origin||v->generation||v->quote_ms||v->valid_until_ms||v->deadline_ms||v->action||v->horizon||v->shadow_only)return 0;for(unsigned i=0;i<8;i++)if(pv[i]!=0)return 0;}
 else if(v->action==TB_TC_HOLD){if(v->valid_until_ms||v->deadline_ms)return 0;for(unsigned i=0;i<8;i++)if(pv[i]!=0)return 0;}
 else if(v->valid_until_ms<=m->now_ms||v->deadline_ms<=v->valid_until_ms||v->deadline_ms>m->session_end_ms||!pos(v->stop_ratio)||!pos(v->target_ratio)||!nonneg(v->profit_p)||v->profit_p>1||!pos(v->expected_net_bps)||!pos(v->net_rr))return 0;
 memcpy(out,"TBADOBS1",8);memcpy(out+8,o->ratios,TB_RATIO_WIRE_BYTES);unsigned char *p=out+8+TB_RATIO_WIRE_BYTES;
 u(&p,o->key.id);u(&p,o->key.source);u(&p,o->key.instrument);u(&p,o->key.lookup_policy);u(&p,o->key.execution_policy);
 u(&p,o->origin);u(&p,o->generation);u(&p,o->fit_end);u(&p,o->normalizer_end);
 u(&p,o->forest.events);u(&p,o->forest.settlements);u(&p,o->forest.pending);u(&p,o->forest.losses);u(&p,o->forest.halted);u(&p,r->kind);u(&p,r->ref.identity.node_id);u(&p,r->ref.identity.root_id);u(&p,r->attached_at);u(&p,o->positive_count);u(&p,r->matched);u(&p,r->examined);d(&p,r->score);d(&p,o->min_positive);
 u(&p,m->now_ms);u(&p,m->session_end_ms);u(&p,m->quote.timestamp_ms);d(&p,m->quote.bid);d(&p,m->quote.ask);d(&p,m->tick);d(&p,m->min_distance);d(&p,m->fee_bps);d(&p,m->slip_bps);
 u(&p,k->max_quote_age_ms);u(&p,k->entry_ttl_ms);d(&p,k->min_stop);d(&p,k->max_stop);d(&p,k->min_target);d(&p,k->max_target);d(&p,k->min_net_rr);d(&p,k->min_profit_p);d(&p,k->max_spread_ratio);
 u(&p,o->proposal_ok);u(&p,o->trace.stage);
 for(unsigned e=0;e<TB_ME_EXPERTS;e++)u(&p,o->trace.experts.expert[e].valid);
 for(unsigned e=0;e<TB_ME_EXPERTS;e++)for(unsigned i=0;i<TB_ME_OUTPUT;i++)d(&p,o->trace.experts.expert[e].v[i]);
 for(unsigned i=0;i<TB_TC_OUTPUT;i++)d(&p,o->trace.logits[i]);
 u(&p,v->origin);u(&p,v->generation);u(&p,v->quote_ms);u(&p,v->valid_until_ms);u(&p,v->deadline_ms);u(&p,v->action);u(&p,v->horizon);u(&p,v->shadow_only);for(unsigned i=0;i<8;i++)d(&p,pv[i]);
 return (size_t)(p-out)==n;
}
int tb_ad_pack_reference(const tb_ad_observation *o,const tb_ad_reference *r,unsigned char *out,size_t n){
 tb_ad_fidelity f;if(!out||n!=TB_AD_REFERENCE_BYTES||!tb_ad_compare(o,r,&f))return 0;
 memcpy(out,"TBADREF1",8);unsigned char *p=out+8;
 u(&p,r->id);u(&p,r->asof_ms);u(&p,r->math_version);u(&p,r->reason_bits);u(&p,r->available);u(&p,r->action);u(&p,r->horizon);u(&p,r->verdict);d(&p,r->entry);d(&p,r->sl);d(&p,r->tp);
 u(&p,f.action_valid);u(&p,f.action_equal);u(&p,f.horizon_valid);u(&p,f.horizon_equal);u(&p,f.geometry_valid);d(&p,f.entry_error_bps);d(&p,f.stop_error_bps);d(&p,f.target_error_bps);u(&p,o->key.source);
 return (size_t)(p-out)==n;
}
int tb_ad_pack_outcome(const tb_ad_observation *o,const tb_ad_execution *e,unsigned char *out,size_t n){
 tb_ad_economics z;if(!out||n!=TB_AD_OUTCOME_BYTES||!tb_ad_settled(o,e,&z))return 0;
 memcpy(out,"TBADOUT1",8);unsigned char *p=out+8;
 u(&p,e->id);u(&p,e->trade_id);u(&p,e->node_id);u(&p,e->fill_ms);u(&p,e->close_ms);u(&p,e->source);u(&p,e->action);u(&p,e->gate);u(&p,e->reconciled);u(&p,e->protected_ack);d(&p,e->entry);d(&p,e->exit);d(&p,e->qty);d(&p,e->cost_per_unit);d(&p,e->initial_sl);d(&p,e->initial_tp);
 u(&p,z.observed);u(&p,z.positive);u(&p,z.consultant_trade);u(&p,z.violations);d(&p,z.net_bps);return (size_t)(p-out)==n;
}
