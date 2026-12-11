#define _POSIX_C_SOURCE 200809L
#include "trading_bot/adaptive_observer.h"
#include <assert.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static tb_ratio_packet p;static tb_me_bank bank;static tb_ad_observation o,bad;
static double mean[TB_ME_NUMERIC],scale[TB_ME_NUMERIC],w[TB_ME_EXPERTS][TB_ME_WEIGHTS],c[TB_TC_WEIGHTS];
static unsigned char obs[TB_AD_INPUT_BYTES],copy[TB_AD_INPUT_BYTES],ref[TB_AD_REFERENCE_BYTES],result[TB_AD_OUTCOME_BYTES];
static void bias(unsigned i,double x){c[TB_TC_WEIGHTS-17*TB_TC_OUTPUT+17*i+16]=x;}
static uint64_t word(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static void time_at(uint64_t t,tb_tc_market *m){p.origin=p.trailing.origin=t;const unsigned step[]={1,5,15,30,60,240};for(unsigned f=0;f<6;f++)p.frame[f].v[0]=(double)(t%step[f])/step[f];m->now_ms=t*60000+100;m->quote.timestamp_ms=m->now_ms-50;m->session_end_ms=m->now_ms+3600000;}
int main(void){
 char dir[]="/tmp/tbadapt-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);
 HRIdentityAllocator seed;hr_identity_allocator_init(&seed);HRRootID root;HRArenaID aid;HRDescriptorID desc;assert(hr_identity_alloc_root(&seed,&root)==HR_OK&&hr_identity_alloc_arena(&seed,&aid)==HR_OK&&hr_identity_alloc_descriptor(&seed,&desc)==HR_OK);
 HRNodeBackingSpec spec={aid,root,TB_RATIO_SCHEMA,TB_RATIO_WIRE_BYTES,131072,15};HRNodeForest *forest=hr_nf_open(fd,1,&spec,desc,&seed,4,0,0);assert(forest);
 p.version=1;p.trailing.version=2;p.trailing.window=240;p.trailing.n=1902;bank.generation=3;bank.normalizer=(tb_me_normalizer){mean,scale,TB_ME_NUMERIC,50000,TB_ME_ABI};
 for(unsigned i=0;i<TB_ME_NUMERIC;i++)scale[i]=1;
 tb_match_policy match={.max_age=5000};for(unsigned f=0;f<6;f++){p.frame[f].mask=3;p.frame[f].v[1]=.5;bank.required[f]=match.required[f]=3;}
 p.frame[4].mask|=UINT64_C(1)<<TB_R_ATR;p.frame[4].v[TB_R_ATR]=.002;
 for(unsigned i=0;i<TB_ME_EXPERTS;i++)bank.model[i]=(tb_me_model){w[i],TB_ME_WEIGHTS,i,TB_ME_ABI,3,50000};
 tb_tc_model m={c,TB_TC_WEIGHTS,3,50100,TB_TC_ABI};tb_tc_market market={{0,2499.9,2500.1},0,0,.01,.2,1,1};tb_tc_policy policy={500,300,.5,3,1,5,1.1,.6,.1};tb_ad_key key={101,2,3,4,5};
 time_at(50401,&market);assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&policy,&o)==HR_OK&&o.match.kind==TB_MATCH_UNKNOWN&&o.proposal_ok&&o.proposal.action==TB_TC_HOLD&&o.trace.stage==2);
 assert(tb_ad_pack_input(&o,obs,sizeof obs)&&!memcmp(obs,"TBADOBS1",8)&&word(obs+8+TB_RATIO_WIRE_BYTES)==key.id);
 tb_ad_reference teacher={.id=key.id,.asof_ms=market.now_ms,.math_version=7,.available=1};tb_ad_fidelity fidelity;assert(tb_ad_compare(&o,&teacher,&fidelity)&&fidelity.action_valid&&fidelity.action_equal&&!fidelity.geometry_valid);
 tb_ad_execution ex={.id=key.id};tb_ad_economics econ;assert(tb_ad_settled(&o,&ex,&econ)&&!econ.observed&&!econ.positive);assert(tb_ad_pack_outcome(&o,&ex,result,sizeof result)&&!memcmp(result,"TBADOUT1",8)&&word(result+8+16*8)==0);
 HRForestState state;assert(hr_nf_state(forest,&state)==HR_OK&&!state.nodes&&!state.events);
 /* The existing forest learns one synthetic exact condition; capture is read-only. */
 HRNodeRef node;assert(tb_forest_begin(forest,&p,match.required,3,&node)==HR_OK&&hr_nf_settle(forest,node.identity.node_id,1,50416,.01)==HR_OK);
 time_at(50641,&market);key.id++;bias(1,2);bias(4,3);bias(7,log(expm1(1.2)));bias(8,log(expm1(2.4)));bias(9,2);bias(10,12);
 assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&policy,&o)==HR_OK&&o.match.kind==TB_MATCH_EXACT&&o.positive_count==1&&o.min_positive==.01&&o.proposal_ok&&o.proposal.action==TB_TC_BUY&&o.trace.stage==2&&o.trace.logits[1]==2);
 tb_me_result experts;assert(tb_me_infer(&bank,&p,&experts));for(unsigned i=0;i<TB_ME_EXPERTS;i++){assert(experts.expert[i].valid==o.trace.experts.expert[i].valid);for(unsigned j=0;j<TB_ME_OUTPUT;j++)assert(experts.expert[i].v[j]==o.trace.experts.expert[i].v[j]);}
 assert(tb_ad_pack_input(&o,obs,sizeof obs));const tb_tc_proposal *v=&o.proposal;
 teacher=(tb_ad_reference){.id=key.id,.asof_ms=market.now_ms,.math_version=7,.available=1,.action=v->action,.horizon=v->horizon,.verdict=TB_AD_ACCEPT,.entry=v->entry,.sl=v->sl,.tp=v->tp};
 assert(tb_ad_compare(&o,&teacher,&fidelity)&&fidelity.action_equal&&fidelity.horizon_equal&&fidelity.geometry_valid&&fidelity.entry_error_bps==0&&fidelity.stop_error_bps==0&&fidelity.target_error_bps==0);
 assert(tb_ad_pack_reference(&o,&teacher,ref,sizeof ref)&&!memcmp(ref,"TBADREF1",8));teacher.verdict=TB_AD_REJECT;teacher.reason_bits=1;teacher.sl-=1;assert(tb_ad_compare(&o,&teacher,&fidelity)&&fidelity.action_equal&&fidelity.stop_error_bps>3.9);assert(tb_ad_pack_reference(&o,&teacher,ref,sizeof ref));
 assert(tb_ad_pack_input(&o,copy,sizeof copy)&&!memcmp(obs,copy,sizeof obs));teacher.asof_ms++;assert(!tb_ad_compare(&o,&teacher,&fidelity)&&!fidelity.action_valid);teacher.asof_ms--;teacher.id++;assert(!tb_ad_compare(&o,&teacher,&fidelity));teacher.id--;
 teacher.available=0;teacher.action=0;teacher.horizon=0;teacher.entry=teacher.sl=teacher.tp=0;assert(tb_ad_compare(&o,&teacher,&fidelity)&&!fidelity.action_valid);teacher.verdict=0;assert(!tb_ad_compare(&o,&teacher,&fidelity));
 ex=(tb_ad_execution){.id=key.id,.trade_id=88,.node_id=2,.fill_ms=market.now_ms+10,.close_ms=market.now_ms+120000,.source=TB_AD_CONSULTANT,.action=TB_TC_BUY,.gate=TB_AD_GATE_ADMIT,.reconciled=1,.protected_ack=1,.entry=2500,.exit=2505,.qty=2,.cost_per_unit=1,.initial_sl=v->sl,.initial_tp=v->tp};
 assert(tb_ad_settled(&o,&ex,&econ)&&econ.observed&&econ.positive&&econ.consultant_trade&&!econ.violations&&fabs(econ.net_bps-16)<1e-12);assert(tb_ad_pack_outcome(&o,&ex,result,sizeof result)&&word(result+8+16*8)==1);
 ex.exit=2499;assert(tb_ad_settled(&o,&ex,&econ)&&econ.observed&&!econ.positive&&fabs(econ.net_bps+8)<1e-12);
 ex.protected_ack=0;assert(tb_ad_settled(&o,&ex,&econ)&&econ.observed&&!econ.positive&&(econ.violations&TB_AD_OFF_PROTECTION));ex.protected_ack=1;
 ex.source=TB_AD_ORACLE;ex.action=TB_TC_SELL;ex.exit=2505;assert(tb_ad_settled(&o,&ex,&econ)&&econ.observed&&!econ.positive&&!econ.consultant_trade&&(econ.violations&TB_AD_OFF_ACTION)&&fabs(econ.net_bps+24)<1e-12);
 ex.source=TB_AD_CONSULTANT;ex.action=TB_TC_BUY;ex.exit=2499;ex.fill_ms=v->valid_until_ms+1;ex.close_ms=v->deadline_ms+1;ex.gate=TB_AD_GATE_REJECT;assert(tb_ad_settled(&o,&ex,&econ)&&econ.observed&&!econ.positive&&econ.violations==(TB_AD_OFF_EXPIRY|TB_AD_OFF_DEADLINE|TB_AD_OFF_GATE));ex.reconciled=0;assert(!tb_ad_settled(&o,&ex,&econ)&&!econ.observed);ex.reconciled=1;ex.id++;assert(!tb_ad_settled(&o,&ex,&econ));
 assert(tb_ad_pack_input(&o,copy,sizeof copy)&&!memcmp(obs,copy,sizeof obs));assert(!tb_ad_pack_input(&o,copy,sizeof copy-1));bad=o;bad.trace.experts.expert[0].v[0]=NAN;assert(!tb_ad_pack_input(&bad,copy,sizeof copy));
 /* Geometry rejection preserves all actual inference results, not a fake HOLD. */
 tb_tc_policy reject=policy;reject.min_profit_p=.99;key.id++;assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&reject,&o)==HR_OK&&!o.proposal_ok&&o.trace.stage==2&&o.trace.logits[1]==2&&!o.proposal.origin&&tb_ad_pack_input(&o,obs,sizeof obs));
 c[0]=NAN;assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&policy,&o)==HR_OK&&!o.proposal_ok&&o.trace.stage==1&&tb_ad_pack_input(&o,obs,sizeof obs));c[0]=0;
 w[7][0]=NAN;assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&policy,&o)==HR_OK&&!o.proposal_ok&&!o.trace.stage&&tb_ad_pack_input(&o,obs,sizeof obs));w[7][0]=0;
 match.required[0]|=UINT64_C(1)<<4;assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&policy,&o)==HR_ERR_INVALID&&!o.key.id);match.required[0]=3;
 time_at(50401,&market);assert(tb_ad_observe(forest,&key,&match,&m,&bank,&p,&market,&policy,&o)!=HR_OK&&!o.key.id);
 assert(hr_nf_state(forest,&state)==HR_OK&&state.nodes==1&&state.events==2&&state.settlements==1);hr_nf_close(forest);assert(!unlinkat(fd,"membership.hr",0)&&!unlinkat(fd,"nodes.hr",0));close(fd);assert(!rmdir(dir));
 puts("adaptive observer PASS: lookup first, exact same inference trace, independent teacher, signed net outcomes, missing/failed/late labels, portable separation and no forest mutations");return 0;
}
